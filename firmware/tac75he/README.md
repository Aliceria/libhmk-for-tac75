# My TAC75 HE builds

[My wiring and photos](https://github.com/Aliceria/tac75modding/blob/main/photos/README.md) · [How I flashed it](https://github.com/Aliceria/tac75modding/blob/main/docs/recovery.md) · [My keymap](https://github.com/Aliceria/tac75modding/blob/main/docs/keymap.md)

## Why I made a second build

After a restart my TAC75 started typing by itself. All 82 bindings were still there, but the keys were reading about 0.5 mm with my hands off the board. My actuation was 0.20 mm.

I changed two things in `probe_usb_rest.bin`.

* [Startup](../../src/main.c) waits 150 ms after USB connects, then [measures the keys at rest](../../src/matrix.c) for 500 ms. The extra wait only happens at startup. I left the scan loop and Rapid Trigger alone.
* [Saving settings](../../src/wear_leveling.c) used to drop the second byte of some two-byte updates. I saw a noise floor of 2400 come back as 3424. I split those writes and kept the last known value for missing bytes in old entries. Double-check your settings after upgrading.

I flashed this one over USB and checked all 256 KiB against what I expected. I restarted twice with 0.20 mm actuation, 0.20 mm press and 0.10 mm release. All 82 bindings stayed put. The highest reading I saw at rest across those two restarts was about 0.02 mm.

| Package | Size | What I've checked |
|---|---:|---|
| [probe_usb_rest.bin](probe_usb_rest.bin) | 32,268 bytes | The one I'm using now on my wired TAC75 HE. |
| [probe_ryflash.bin](probe_ryflash.bin) | 32,040 bytes | My original hardware build. It has both issues above. [Exact source](https://github.com/Aliceria/libhmk-for-tac75/tree/f30a1cd35dd1f166244a7c8f5fb15995c5484398). |

Both use the same USB name, profile format and 90 positions. I use the file hash to tell them apart. The hash for `probe_usb_rest.bin` is `df56ebdd05ea31d8bf302f9fb59d226a47f0be3efe3ef1d333194702ee33a581`. It leaves 500 bytes at the end of the last sector. Get the updated guide tools before preparing either file.

**Keep your hands off the keys when you plug it in.** [Check the readings after a restart](https://github.com/Aliceria/tac75modding/blob/main/docs/keymap.md#if-it-starts-typing-by-itself) before trying 0.20 mm.

## How I mapped it

I called this thing **PROBE** because I had to figure out where every switch was. The first version could see Esc, 1 and Q, but A, Space and Enter were dead. Esc was typing Z. At one point the board was spamming backslashes so badly I could barely use my PC.

The fix was in the way the rows were being scanned. I was counting in binary on three pins. My board needs six pins, one active at a time. Once that worked I went through the board with the keycaps off, pressed every switch and saved the map separately.

**If you flash this and it shows up in hmkconf but doesn't type, that's expected.** The file starts with a blank keymap. [Put the bindings back over USB](https://github.com/Aliceria/tac75modding/blob/main/docs/keymap.md). Don't bind all 90 boxes just because they're there. Seven had no switch on my board and were reading high even when I wasn't touching anything.

## Check the back of your PCB first

Mine is the wired Akko TAC75 HE. This is what’s printed on it.

```text
FUN75_(5088-1049)-3M-RGB
V0.1-2025_03_03
507-1FU75-000
```

That's the only revision I've tried. If yours is different, don't assume the wiring matches mine.

## The part I'd double-check before flashing

I used an ST-Link V2 for the first install and kept the stock bootloader. I made two matching backups of the whole chip first. [Here's the procedure I used](https://github.com/Aliceria/tac75modding/blob/main/docs/recovery.md), including what to do with the last partial sector.

**The start address for both packages is `0x08005000`.** The first 512 bytes are the board header. The actual app starts at `0x08005200`. If you put the whole file there, it's 512 bytes too far along. Starting at `0x08000000` would overwrite the bootloader.

Here's the SHA-256 I checked against the readback of the **original 32,040-byte build**.

```text
ea42f098c65829e3ee8c6f09c4a21b51bcff816c6ffe2d9537d70622c3a6b357
```

If you've already tried an older 84-key build, [read this first](https://github.com/Aliceria/tac75modding/blob/main/docs/recovery.md#startup-fault-after-a-previous-libhmk-port). Mine crashed on startup because it read an old key assignment as profile 98. There was only one profile.

## What works on mine

I got all 83 switches to register. I use 82 for regular keys. Fn is position 86 and I left it blank because I only have one layer. Stock Fn shortcuts and RGB aren't set up here.

The keyboard shows up as **TAC75 HE PROBE** (`AB50:AB75`). I updated from my first 90-position build using [the chip's USB DFU mode](https://github.com/Aliceria/tac75modding/blob/main/docs/recovery.md#entering-the-bootloader). I didn't have to open the keyboard again.

## If you want to build it yourself

I used Python 3.14.6, Git and PlatformIO 6.2.0. From the root of this fork, in a Python virtual environment, run these one at a time.

```sh
python -m pip install platformio==6.2.0 -r requirements.txt
python setup.py -k tac75he
python -m platformio run -e tac75he
python firmware/tac75he/verify.py
```

The last command checks the new build against `probe_usb_rest.bin` without touching the board. To check an old build, pass `--package probe_ryflash.bin --build path/to/firmware.bin`. PlatformIO adds a 16-byte DFU suffix and leaves out the chip header. That's why I included [the verifier](verify.py). Don't upload the raw PlatformIO output to this board.

To run my offline tests on the compiled ARM code, use Python 3.12 with the following packages.

```sh
python -m pip install unicorn==2.1.4 pyelftools==0.33
python firmware/tac75he/test_firmware.py
```

I simulate the USB startup change, each switch going down and coming back up, and the flash log. The USB timing and sensor readings are simulated, so I still check the actual board after a reboot.

I built from [libhmk 1d2b2e2](https://github.com/peppapighs/libhmk/tree/1d2b2e2101fa4509700a24152d33335ddfda8240) with ArteryTek AT32 2.0.0 (`7313140`), GNU Arm 7.2.1 and TinyUSB 0.20.0. The platform URL can change over time. A different toolchain might give you a different hash.

If you're digging into the code, start with the [six select pins and matrix](../../keyboards/tac75he/keyboard.json), [one-hot scan](../../src/hardware/at32f405xx/analog.c) and [linker script](../../linker/at32f405xc_app.ld). My settings use the last 32 KiB at `0x08038000`. The build uses the same Windows USB interface GUID each time so it can reproduce the original file.

[Source license](../../LICENSE)
