# How GHR Cab Box works

Notes for anyone who wants to change it, or do the same to another pedal. Addresses are for JOYO's
R-08 Cab Box firmware **1.1.0** (MD5 `4c6a3a892ddac1be0d8b283cb36ba229`). The tool that does each
part is named next to it; the tools' own comments go deeper.

## The hardware (as far as we know)

* An STM32 (ARM Cortex-M3) runs everything but the sound: the 320x240 colour LCD, knobs, footswitches,
  presets, USB, the light strip.
* An Analog Devices ADSP-21478 SHARC runs the sound: JOYO's 1024-tap cab convolution, power amp, EQ.
  It boots from the start of a 1 MB SPI flash, which also holds the cabs, pictures and boot screen.
* The light strip on the side is one green LED on one pin (PC2), driven by a 3-way switch
  (OFF / SYNC / ALWAYS).

## The `.jo` file (`ghr_cabbox.py`)

| offset | length | what |
|---|---|---|
| `0x280` | `0x2A400` | the STM32 program, linked at `0x08004000` |
| `0x2A880` | `0xF8000` | the SPI flash image (offsets in it = the addresses the code uses) |

Inside the STM32 program: the start-up data (cab names among it) is packed with ARM's linker compression
(`armlz.py`) at `0x29DC8`; the 128 factory presets are 128 x 51 halfwords at `0x1A394`.

In the SPI flash:

| address | what |
|---|---|
| `0x00000-0x155E0` | the DSP boot stream (JOYO's; we rewrite part of it) |
| `0x16000-0x60000` | free in JOYO's file: our cab pictures 1-20 |
| `0x60000 + 0x1000 n` | cab n+1: 1024 samples, 24-bit big-endian signed |
| `0x80000` | the boot screen, 320x240 RGB565 |
| `0xA8000-0xF8000` | JOYO's 8 unused 130x140 pictures (nothing reads them): our pictures 21-31, the preset table and patches, the secret's picture |

## The sound (`ghr_dsp.py`, `sharc_*.py`, `emulate_dsp.py`)

We wrote a SHARC assembler and disassembler from ADI's public *Programming Reference*, including VISA
(variable-length instructions: 16, 32 and 48-bit), plus tools to dump and rebuild the boot stream
(`sharc_image.py`, `ldr.py`). Round-tripping JOYO's DSP program through them is byte for byte.

* JOYO's audio function ends, once a sample, with `DM(0x95004) = R0` at `0x12861C` (the finished
  sample, after the cab). We replace that instruction with a `CALL` to our routine, which reads `R0`,
  does its thing, stores `DM(0x95004)` itself and returns, every register as it found it.
* The current cab number is `DM(0xC37CD)` (0-29; 1000 = cab off). JOYO keeps the 30 IRs in DSP
  memory at `0xB2000 + 1024 n` as floats; our routine reads sample 1 of the current one to tell our
  cabs from an IR someone loaded into a user slot (those are left alone).
* JOYO's program carries a test-tone generator that nothing ever calls (`0x1299EE` / `0x129A3A`) with
  a 4000-word sine table at `0x9500F`. That table's memory holds everything of ours: a 1024-sample
  delay line, state, the per-cab settings table, our code (at its short-word alias) and the effects'
  memory, which is shared, since only one effect runs at a time.
* Per sample: the delay line read at a moving position (wobble: two smoothed random movers, plus
  dropouts through a one-pole gain), then the cab's effect (strings, room, hum, rattle, or the
  secret), then the ducker (only the effect is turned down when dry + effect would pass 0.94), then
  a clamp. Every change of cab glides; the effects' memory is cleared after a switch.
* `emulate_dsp.py` interprets the instructions disassembled back out of the assembled code (so what
  runs is what's in the file) and compares them with a plain Python version, sample for sample.

**Learned on the pedal:** code placed after JOYO's own program memory (short-word `0x129D00`) stopped
the DSP booting, so everything stays inside the test-tone table. The boot stream's last (FINAL) block
must keep JOYO's 16-byte alignment. Keep the code size in mind: as of 0.8.2 there are about 30 words
left before the effects' memory.

## The screen (`stm32_patch.py`, `emulate_blit.py`)

* JOYO draws the cab on the home screen live, with one little routine per size (" 1x8", "1x10", ...),
  picked by the last 4 characters of the cab's name. Those 8 routines sit back to back at
  `0x08013134-0x08013848` and are called from 18 places. All 18 now call `blit()`, which lives
  (with its palette) where those routines were. Nothing else in the program touches that range;
  the patcher checks.
* `blit()` reads the current cab and preset, streams the cab's 120x124 picture from the SPI flash
  straight to the LCD (8 bits a pixel through a 256-colour palette; no frame buffer), then that
  preset's small patch over it if the preset still uses the cab it was made with. A user slot holding
  someone's own IR shows an IR monitor instead.
* JOYO only repaints the picture when the cab's 4 characters change, so a hook on preset change
  (`0x080138E4`) makes it forget them. That's also why every cab needs its own 4-character word.
* The light strip: JOYO's SysTick handler sets PC2 every millisecond from the switch and bypass state
  (`0x080164EE`). In SYNC, whenever JOYO would have it on, ours plays the cab's pattern instead,
  dimmed by switching it on and off every millisecond (`ghr_lights.py`, 8 bytes per cab).
* The secret keeps a few bytes above the top of JOYO's stack (`0x20007F00`); at power-up they hold
  whatever was there, so "open" is a 32-bit magic number, never a flag.
* `emulate_blit.py` runs the patched program's new code in unicorn with JOYO's routines stood in for,
  serving the SPI flash from the built file, and checks every pixel that reaches the "LCD".

## The cabs and pictures

* `ghr_irs.py`: each cab is built from filters, resonances, noise and damage, made minimum-phase and
  levelled against JOYO's own 20 cabs (measured from the firmware file you build from).
* `ghr_art.py`, `ghr_props.py`: the 31 pictures and the presets' extras, drawn at 4x and scaled down;
  `ghr_glitch.py` destroys them; `ghr_variants.py` builds the shared palette and each preset's patch
  (the rectangle where it differs from its cab's picture). Every picture's 2-pixel edge stays exactly
  JOYO's screen colour so it sits in the home screen without a seam.
* The boot screen is a plain 320x240 image (`ghr_boot_glitch.py`).
