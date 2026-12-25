"""Offline regression checks on the actual TAC75 ARM ELF. No USB access."""
import argparse
from pathlib import Path
import struct
import zlib

from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_SP, UC_ARM_REG_PC, UC_ARM_REG_R0

FLASH = 0x08000000
RAM = 0x20000000
STORE = FLASH + 0x38000
LOG = STORE + 16384 + 4
RETURN = RAM + 0x16000
UNUSED = {58, 62, 77, 80, 81, 83, 84}
# Synthetic step on USB startup. Integer EMA truncation absorbs part of it.
USB_STEP = 36
ELF = Path(__file__).resolve().parents[2] / ".pio/build/tac75he/firmware.elf"


class Board:
    def __init__(self, path):
        self.cpu = c = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        c.mem_map(FLASH, 0x40000)
        c.mem_map(RAM, 0x1a000)
        c.mem_write(FLASH, b"\xff" * 0x40000)
        with path.open("rb") as f:
            elf = ELFFile(f)
            for seg in elf.iter_segments():
                if seg["p_type"] == "PT_LOAD":
                    c.mem_write(seg["p_vaddr"], seg.data())
            self.sym = {sym.name: sym["st_value"] for sym in
                        elf.get_section_by_name(".symtab").iter_symbols()}
        self.time = 0

    def intercept(self, name, fn):
        addr = self.sym[name] & ~1

        def hook(c, pc, size, user):
            result = fn()
            if result is not None:
                c.reg_write(UC_ARM_REG_R0, result)
            c.reg_write(UC_ARM_REG_PC, c.reg_read(UC_ARM_REG_LR))
        self.cpu.hook_add(UC_HOOK_CODE, hook, begin=addr, end=addr)

    def call(self, name, *args, stop=RETURN):
        c = self.cpu
        c.reg_write(UC_ARM_REG_SP, RAM + 0x197f8)
        c.reg_write(UC_ARM_REG_LR, RETURN | 1)
        for i, arg in enumerate(args):
            c.reg_write(UC_ARM_REG_R0 + i, arg)
        c.emu_start(self.sym[name] | 1, stop, count=12000000)
        assert c.reg_read(UC_ARM_REG_PC) == stop, name
        return c.reg_read(UC_ARM_REG_R0)

    def write_word(self):
        c = self.cpu
        addr, buf, count = (c.reg_read(UC_ARM_REG_R0 + i) for i in range(3))
        assert 0x38000 <= addr <= 0x40000 - count * 4
        assert c.mem_read(FLASH + addr, count * 4) == b"\xff" * (4 * count)
        c.mem_write(FLASH + addr, bytes(c.mem_read(buf, 4 * count)))
        return 1

    def tick(self):
        self.time += 1
        return self.time

    def sensors(self, shift):
        self.cpu.mem_write(self.sym["adc_values"], struct.pack(
            "<90H", *(4095 - (3600 if i in UNUSED else 1480 + 3*i + shift)
                      for i in range(1, 91))))

    def boot(self, floor):
        c = self.cpu
        for name in ("board_init", "timer_init", "crc32_init", "flash_init",
                     "wear_leveling_init", "eeconfig_init", "analog_init",
                     "tud_rhport_init", "command_task"):
            self.intercept(name, lambda: None)
        self.intercept("timer_read", self.tick)
        self.intercept("tud_task_ext", lambda: self.sensors(USB_STEP))
        if "tud_mounted" in self.sym:
            self.intercept("tud_mounted", lambda: 1)
        self.intercept("tud_suspended", lambda: 0)
        config = self.sym["wl_cache"]
        c.mem_write(self.sym["eeconfig"], struct.pack("<I", config))
        c.mem_write(config + 6, struct.pack("<HH", floor, 650))
        c.mem_write(config + 284, bytes([13, 13, 6, 1]) * 90)
        self.sensors(0)
        self.call("main", stop=self.sym["layout_task"] & ~1)
        self.scan(60)
        return self.pressed()

    def scan(self, count):
        for _ in range(count):
            self.call("matrix_scan")

    def pressed(self):
        states = self.cpu.mem_read(self.sym["key_matrix"], 900)
        return {i for i in range(1, 91) if i not in UNUSED and states[i*10-1]}


def storage(path):
    b = Board(path)
    c = b.cpu
    b.intercept("flash_write", b.write_word)
    b.intercept("crc32_compute", lambda: zlib.crc32(c.mem_read(b.sym["wl_cache"], 16384)))
    image = bytearray(16384)
    image[6:10] = struct.pack("<HH", 2400, 650)
    c.mem_write(STORE, bytes(image) + struct.pack("<I", zlib.crc32(image)))
    # A truncated legacy record for 0x0794, then an unrelated one-byte edit.
    c.mem_write(LOG, struct.pack("<II", (0x94 << 24) | (2 << 14) | 6,
                                 (4 << 24) | (1 << 14) | 190))
    b.call("wear_leveling_init")
    cache = b.sym["wl_cache"]
    image[6], image[190] = 0x94, 4
    assert c.mem_read(cache, 16384) == image, "lost sync after legacy length 2"
    for offset, data in [(6, bytes([0x60, 8])), (6, bytes([0x94, 7])),
                         (6, bytes([0x60, 9])), (190, bytes([0])), (190, bytes([4]))] + [
            (500 + 100*n, bytes(range(1, n + 1))) for n in range(1, 61)]:
        c.mem_write(RAM + 0x11000, data)
        assert b.call("wear_leveling_write", offset, RAM + 0x11000, len(data))
        image[offset:offset+len(data)] = data
    c.mem_write(cache, bytes(16384))
    b.call("wear_leveling_init")
    assert c.mem_read(cache, 16384) == image, "log replay changed stored data"
    print("Passed legacy replay, calibration, polling and writes of 1-60 bytes.")


def main():
    if not __debug__:
        raise RuntimeError("Run without -O so assertions are enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--elf", type=Path, default=ELF)
    args = parser.parse_args()
    for floor in [2400, 148]:
        b = Board(args.elf)
        active = b.boot(floor)
        print("Rest seed", floor, "pressed physical switches after USB shift", len(active))
        assert not active
        for i in range(1, 91):
            if i in UNUSED:
                continue
            b.cpu.mem_write(b.sym["adc_values"] + 2*(i-1), struct.pack("<H", 4095-2350))
            b.scan(70)  # Let the 1/16 EMA settle before reversing direction.
            assert b.pressed() == {i}, i
            # Reverse direction without returning to rest. A full release
            # alone would also pass this test with Rapid Trigger turned off.
            b.cpu.mem_write(b.sym["adc_values"] + 2*(i-1), struct.pack("<H", 4095-2010))
            b.scan(30)
            assert not b.pressed(), ("partial release", i)
            b.cpu.mem_write(b.sym["adc_values"] + 2*(i-1), struct.pack("<H", 4095-2350))
            b.scan(20)
            assert b.pressed() == {i}, ("retrigger", i)
            b.sensors(USB_STEP)
            b.scan(85)
            assert not b.pressed(), i
        print("Passed 83 individual presses and releases at 13/13/6 with continuous RT.")
    storage(args.elf)


if __name__ == "__main__":
    main()
