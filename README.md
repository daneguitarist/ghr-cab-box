# GHR Cab Box

**Custom firmware for the JOYO R-08 Cab Box, by GerbilHamsterRecords.**

![The GHR Cab Box boot screen](images/boot.png)

The R-08 is a little cab simulator: a pedal with 20 speaker cabinets in it (and 10 slots for your
own), a power amp, mics and an EQ. We kept all of JOYO's sound engine and put our own things on
top: 30 new cabs, most of which were never cabs at all, sound that drifts and falls apart, rooms,
rattles, strings that ring along, a light strip that acts out every cab, and a lot of pictures,
all of them destroyed.

This repo is the **tools**: you bring your own copy of JOYO's firmware (free from JOYO), and they
build GHR Cab Box out of it. No JOYO code or files are in here.

> **Read this first.** This is unofficial firmware. It worked on our pedal, every version, and you
> can always go back (see *Going back*), but you're doing this to your own pedal at your own risk.
> **Never unplug the pedal in the middle of an update.**

---

## What's in it

![All 30 cab pictures, some presets' extras, and the IR monitor](images/pictures.png)

**30 cabs, made from scratch** (math, no recordings), in JOYO's 20 factory slots and its 10 user
slots (you can still load your own IR over any user slot, any time):

| | | | |
|---|---|---|---|
| 1 HONEST | 2 SUNDAY BEST | 3 BACK PORCH | 4 NEXT ROOM |
| 5 PILLOW FORT | 6 UPSTAIRS | 7 PARKING LOT | 8 CLOSET |
| 9 NEXT LANE | 10 BATHROOM | 11 MOTEL WALL | 12 BLOCK PARTY |
| 13 THE BUS | 14 TIN CAN | 15 MOLDY | 16 TV SPEAKER |
| 17 CHARRED | 18 PARTY LINE | 19 MAILBOX | 20 TORN |
| 21 FLOODED | 22 BUCKET | 23 GHOST | 24 DRAINPIPE |
| 25 GLASS JAR | 26 GRAIN BIN | 27 CELLAR | 28 PIANO |
| 29 SNARE | 30 GUTTED | | |

Three good, honest cabs to start from; then the band through the wall, the band upstairs, a car
stereo in the next lane at a red light, a speaker taped inside a soup can, a 2x12 that caught fire,
the old shared phone line, the rural mailbox at the end of the road (buckshot and all), a 4x12
left out in a Kansas storm, the steel grain bin out past the barn, the storm cellar when the sirens
go off, the inside of an upright piano with the sustain pedal jammed down by a brick, under a snare
drum, and an 8x10 with all but one speaker pulled. Each one has its own name and little word on the
screen.

**All 128 presets rewritten**: each is a GHR cab with one of JOYO's own power amp / mic / EQ
setups, and each has its own picture: the cab, plus whatever's going on in that preset (a cat
asleep on the TV, a moth in the jar, a traffic cone in the parking lot...).

**New code in the pedal's DSP**, after the cab:
* **The wobble.** Most cabs drift and warble like old tape or bad wiring (a slow random *wander*,
  fast shaky *nerves*) and some drop out now and then, each in its own way. The clean cabs stay still.
* **Rooms** on BATHROOM (tile), GRAIN BIN (steel, long) and CELLAR (concrete).
* **PIANO**: eight strings inside the piano ring along with whatever you play.
* **TV SPEAKER**: the mains hum and an old picture tube's whine, very faint, under everything.
* **Rattles**: TORN and GUTTED slap like a blown speaker when you dig in; SNARE's wires buzz along
  with the low notes, from the next room.
* **A ducker** on all of the above: when your sound plus the effect would go over the top, only the
  effect is turned down, just enough, so dense playing never clips. Below that it does nothing.

**The light strip** on the side plays each cab's own pattern when its switch is on SYNC: a porch
light with moths, light under a door as someone walks past, a buzzing sodium lamp, a firefly in a
jar, a bare bulb swinging in the cellar, sparks... (switch OFF and ALWAYS work the way JOYO made them).

![The 30 light patterns](images/lights.png)

**The boot screen** and **every picture**, glitched to pieces on purpose.

**And a secret.** It's in the code if you want to spoil it.

---

## Build it

You need **Python 3** (we used 3.13) and the packages in `requirements.txt`:

```
pip install -r requirements.txt
```

1. **Get JOYO's firmware 1.1.0 for the R-08 Cab Box** from JOYO's website (it comes with JOYO's
   own updater app). The file you need is `JOYO_CAB_BOX_V1.1.0.jo` in the app's `Firmware` folder.
   Its MD5 must be `4c6a3a892ddac1be0d8b283cb36ba229`; the builder refuses anything else, so it can
   never stack on top of itself or on a different version.
2. **Build and check it** (a few minutes):
   ```
   python3 tools/selftest.py path/to/JOYO_CAB_BOX_V1.1.0.jo
   ```
   This builds `work/JOYO_CAB_BOX_V1.1.0.jo`, then checks it the way we check every version before
   it goes near a pedal: the new screen code runs in an emulator (every preset's picture, pixel for
   pixel, the light patterns, the secret), and the new DSP code runs in an interpreter against a
   plain Python version of itself, sample for sample. With the bundled fonts and the same package
   versions, the result is byte for byte the 0.8.2 we flash (MD5 `184c49e6097adae4219912f9280915d4`).
   (Just the build, no checks: `python3 tools/ghr_cabbox.py JOYO_CAB_BOX_V1.1.0.jo out.jo --boot art/boot_0.8.png`)
3. **Flash it with JOYO's own app.** Make a copy of JOYO's app folder, put the built
   `JOYO_CAB_BOX_V1.1.0.jo` in its `Firmware` folder (in place of JOYO's), then:
   1. Unplug the pedal's power. Hold **both** footswitches and plug the power back in (update mode).
   2. Connect the USB cable. (Our pedal only talked over one old cable we found at the bottom of a
      box; if the app can't see the pedal, try a different cable before anything else.)
   3. Open the app and click update. **Don't touch anything until the pedal restarts.**

Any firmware update wipes your settings and presets and empties the user IR slots (JOYO's updater
says so too).

## Going back

Same steps, with JOYO's untouched `JOYO_CAB_BOX_V1.1.0.jo` in the app's `Firmware` folder.
If the pedal ever won't start: unplug, hold both footswitches, plug in. The updater lives in a part
of the chip that updates never touch, so update mode always comes up, and from there you go back.

---

## How it works

The short version (the long one, with addresses, is in [HOW-IT-WORKS.md](HOW-IT-WORKS.md)):

* The `.jo` file holds two programs: one for the STM32 microcontroller (the screen, knobs, buttons,
  presets, the light strip) and a boot image for the ADSP-21478 SHARC DSP (the sound), plus the SPI
  flash with the cabs, pictures and boot screen.
* **The sound:** we wrote our own SHARC assembler and disassembler from Analog Devices' public
  Programming Reference (`tools/sharc_asm.py`, `tools/sharc_dis.py`; they rebuild JOYO's DSP program
  byte for byte). JOYO's audio routine ends by storing the finished sample; that one instruction now
  calls our routine first. Our code and memory live where JOYO's program carries a test-tone generator
  nothing ever calls. The routine is generated by `tools/ghr_dsp.py`, which also has the per-cab settings.
* **The pictures:** JOYO drew its cabs live with 8 little routines; those now point at one new routine
  that streams our pictures (8 bits a pixel, one shared 256-colour palette) from the SPI flash straight
  to the LCD, plus a small patch per preset (`tools/stm32_patch.py`, pictures by `tools/ghr_art.py`,
  `tools/ghr_props.py`, `tools/ghr_glitch.py`).
* **The cabs** are minimum-phase IRs built from filters, resonances, noise and damage (`tools/ghr_irs.py`),
  levelled against JOYO's own 20 factory cabs, measured from your firmware file at build time.

Everything was checked off the pedal first (an ARM emulator for the screen side, our interpreter for
the DSP) and then on the pedal, version by version.

## The tools

| | |
|---|---|
| `ghr_cabbox.py` | the builder: JOYO's 1.1.0 in, GHR Cab Box out |
| `selftest.py` | build + every check below |
| `ghr_irs.py` | the 30 cabs; `python3 tools/ghr_irs.py JOYO.jo` compares their loudness with JOYO's |
| `ghr_dsp.py` | the DSP routine (wobble, rooms, strings, hum, rattles, ducker, the secret) and its settings |
| `emulate_dsp.py` | runs that routine in an interpreter, and the plain Python version of it |
| `stm32_patch.py` | the new STM32 code: pictures, preset patches, light strip, the secret |
| `emulate_blit.py` | runs it in an ARM emulator (unicorn) and checks what reaches the LCD |
| `ghr_art.py`, `ghr_props.py`, `ghr_variants.py`, `ghr_glitch.py` | the pictures, the presets' extras, the palette, the damage |
| `ghr_lights.py` | the light patterns |
| `ghr_presets.py` | the 128 presets |
| `ghr_boot_glitch.py`, `zalgo.py`, `make_boot.py` | the boot screen |
| `armlz.py` | the compression JOYO's start-up data uses (the cab names live in it) |
| `sharc_asm.py`, `sharc_dis.py`, `sharc_image.py`, `ldr.py`, `roundtrip.py`, `analyze.py` | our SHARC tools |
| `extract_fields.py` | reads the instruction-field drawings out of ADI's Programming Reference PDF (you supply the PDF) |
| `demo.py`, `testsig.py`, `fit_cab.py`, `mockups.py` | listening and design helpers |

## Credits

* GHR Cab Box: GerbilHamsterRecords, built with Claude. MIT (see `LICENSE`).
* [DejaVu fonts](https://dejavu-fonts.github.io/) (in `fonts/`, their own free license in
  `fonts/LICENSE-DejaVu.txt`), so every computer draws the same pictures.
* Analog Devices' *SHARC Processor Programming Reference*, the public document our SHARC tools are
  written from.

No JOYO code, firmware or files are in this repo. JOYO and SHARC are their owners' trademarks (SHARC is
Analog Devices'); this project has nothing to do with either company.

*GerbilHamsterRecords - Manhattan, Kansas - [gerbilhamsterrecords.com](https://gerbilhamsterrecords.com)*
