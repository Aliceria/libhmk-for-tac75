"""Check one exact TAC75 HE build against its corresponding package."""
import argparse
import hashlib
from pathlib import Path
import struct
import zlib

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / ".pio/build/tac75he/firmware.bin"
PACKAGES = {
    "probe_ryflash.bin": (
        31528, 0x0800AFB9,
        "25bfee2bedaf514336b198844ee312813972287cec6fc93589ed23f9c03b85df",
        "ea42f098c65829e3ee8c6f09c4a21b51bcff816c6ffe2d9537d70622c3a6b357",
    ),
    "probe_usb_rest.bin": (
        31756, 0x0800B09D,
        "9f3bdc21aa56ba260385e897b31cfe8c20fd077dd8f2ba5ae21fb3b322d15617",
        "df56ebdd05ea31d8bf302f9fb59d226a47f0be3efe3ef1d333194702ee33a581",
    ),
}
HEADER = b"AT32F405 8KMKB  ".ljust(512, b"\0")


def check(ok, what):
    if not ok:
        raise ValueError(what)


def package(blob, name="probe_usb_rest.bin"):
    size, reset, app_hash, image_hash = PACKAGES[name]
    check(len(blob) == size + 16, "Unexpected build size for " + name)
    check(blob[-8:-4] == b"UFD\x10", "Expected the 16-byte DFU suffix from this build")
    check((zlib.crc32(blob[:-4]) ^ 0xffffffff) == int.from_bytes(blob[-4:], "little"),
          "DFU suffix CRC mismatch")
    app = blob[:-16]
    check(struct.unpack_from("<II", app) == (0x200197FC, reset), "Wrong application vectors")
    check(hashlib.sha256(app).hexdigest() == app_hash, "Application differs from " + name)
    image = HEADER + app
    check(hashlib.sha256(image).hexdigest() == image_hash, "Image differs from " + name)
    return image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, default=BUILD)
    parser.add_argument("--package", choices=PACKAGES, default="probe_usb_rest.bin")
    args = parser.parse_args()
    image = package(args.build.read_bytes(), args.package)
    check(image == Path(__file__).with_name(args.package).read_bytes(),
          "The committed image differs from the build")
    print("Exact match.", args.package, len(image), hashlib.sha256(image).hexdigest())
    print("Verified offline. No keyboard accessed.")


if __name__ == "__main__":
    main()
