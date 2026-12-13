"""Build GHR Cab Box firmware from JOYO's own Cab Box 1.1.0 file.

    python3 ghr_cabbox.py JOYO_CAB_BOX_V1.1.0.jo out.jo [--boot ghr_boot.png] [--no-cabs] [--no-names]

What it changes (data only - no code):
  * the 20 factory cabs: replaced by the 20 GHR cabs from ghr_irs.py
  * their names on the screen (kept in the STM32 program's compressed start-up data; see armlz.py). The last
    4 characters of each name pick the cab drawing (" 1x8", "1x10", "1x12", "2x12", "4x10", "4x12", "1x15",
    "8x10"), so every GHR cab keeps one of those
  * the cab pictures on the home screen: 21 GHR pictures in the SPI flash, and one small new routine in the
    STM32 program that paints them in place of JOYO's line drawings (stm32_patch.py)
  * optionally the boot screen (320x240)
It refuses any input that isn't JOYO's untouched 1.1.0 (checked by MD5), so it can't stack on itself.
"""
import hashlib
import struct
import sys

import numpy as np

import armlz
import ghr_art
import ghr_irs
import ghr_lights
import ghr_dsp
import ghr_presets
import ghr_variants
import stm32_patch

JOYO_110_MD5 = '4c6a3a892ddac1be0d8b283cb36ba229'

STM32_OFF, STM32_LEN, STM32_BASE = 0x280, 0x2A400, 0x08004000
FLASH_OFF, FLASH_LEN = 0x2A880, 0xF8000          # SPI flash image; offsets in it = the addresses the code uses
RW_SRC, RW_LEN, RW_ROOM = 0x29DC8, 0xD54, 0x2A400 - 0x29DC8   # compressed RW data + the zero padding after it
REGION_TABLE = 0x29DA8                           # (load, exec, size, unpacker) x2, checked below
NAMES_AT, NAME_LEN, N_FACTORY = 0xEC, 20, 20     # in the unpacked RW data
N_SLOTS = 30                                     # 20 factory cabs + JOYO's 10 user-IR slots
PRESETS_AT, N_PRESETS = 0x1A394, 128             # JOYO's factory presets: 128 x 51 halfwords, in the program
IR_BASE, IR_STRIDE, IR_BYTES = 0x60000, 0x1000, 3072
DSP_END = 0x155E0                                # JOYO's DSP boot stream: flash 0 to here
BOOT_AT, BOOT_W, BOOT_H = 0x80000, 320, 240
# The last 4 characters of a cab's name are the small line the home screen shows under the name (JOYO's "4x12").
# They also pick which of JOYO's 9 drawings is used, and the screen only repaints the drawing when those 4
# characters change from one cab to the next. Every GHR cab has its own picture, so every GHR cab gets its own
# 4 characters (JOYO's user slots all end in spaces, so those are off limits too).


FONT = 0x08026D2C         # the emWin font the home screen draws the name and the tag in (full ASCII, proportional)
TAG_MAX_W = 49            # JOYO's widest tag ("4x12"); the screen only clears that much around it
NAME_MAX_W = 150          # the name is centred at x=82 and the screen clears x 0-150 before redrawing it


def text_width(stm, s):
    """Pixel width of s in the home screen's font, read from the font tables in the program itself."""
    pprop = struct.unpack_from('<I', stm, FONT + 28 - STM32_BASE)[0]
    first, last, ci = struct.unpack_from('<HHI', stm, pprop - STM32_BASE)
    assert (first, last) == (0x20, 0x7E)
    return sum(stm[ci - STM32_BASE + (ord(c) - first) * 8 + 1] for c in s)


def cab_name(n, name, tag):
    assert len(tag) == 4 and tag.strip() and tag.isascii(), tag
    s = f'{n}.{name} {tag}'
    assert len(s) <= NAME_LEN - 1, (s, len(s))
    assert s.isascii()
    return s.encode().ljust(NAME_LEN, b'\0')


def rgb565(png):
    from PIL import Image
    im = Image.open(png).convert('RGB')
    assert im.size == (BOOT_W, BOOT_H), im.size
    a = np.asarray(im).astype(np.uint16)
    v = ((a[..., 0] >> 3) << 11) | ((a[..., 1] >> 2) << 5) | (a[..., 2] >> 3)
    return v.astype('<u2').tobytes()


def build(src, dst, boot=None, cabs=True, names=True, pics=True, dsp=True, dsp_call=True, dsp_src=None, keep_sine=False, dsp_debug=False):
    jo = bytearray(open(src, 'rb').read())
    md5 = hashlib.md5(jo).hexdigest()
    if md5 != JOYO_110_MD5:
        sys.exit(f'{src} is not JOYO Cab Box 1.1.0 as JOYO ships it (md5 {md5}).')
    stm = bytearray(jo[STM32_OFF:STM32_OFF + STM32_LEN])
    fl = bytearray(jo[FLASH_OFF:FLASH_OFF + FLASH_LEN])

    load, exe, size, fn = struct.unpack_from('<4I', stm, REGION_TABLE)
    assert (load - STM32_BASE, exe, size) == (RW_SRC, 0x20000000, RW_LEN), 'region table moved?'

    report = []
    if names or cabs:
        # level the GHR cabs to JOYO's own, measured from the factory cabs in this very file
        joyo = []
        for i in range(N_FACTORY):
            raw = np.frombuffer(bytes(fl[IR_BASE + i * IR_STRIDE:][:IR_BYTES]), np.uint8).reshape(-1, 3).astype(np.int64)
            v = raw[:, 0] << 16 | raw[:, 1] << 8 | raw[:, 2]
            joyo.append(np.where(v & 0x800000, v - 0x1000000, v) / 2 ** 23)
        ghr_irs.TARGET = float(np.mean([ghr_irs.loudness(x) for x in joyo]))
        built = ghr_irs.build_all()
    if names:
        rw, used = armlz.decompress(bytes(stm[RW_SRC:]), RW_LEN)
        rw = bytearray(rw)
        tags = [t for t, *_ in built]
        assert len(set(tags)) == len(tags), 'every cab needs its own 4-character tag, or its picture will not repaint'
        for t, name, *_ in built:
            assert text_width(stm, t) <= TAG_MAX_W, (t, text_width(stm, t))
            assert text_width(stm, name + ' ') <= NAME_MAX_W, (name, text_width(stm, name + ' '))
        for i, (size_, name, x, capped) in enumerate(built):
            old = bytes(rw[NAMES_AT + i * NAME_LEN:NAMES_AT + (i + 1) * NAME_LEN])
            assert old.startswith(f'{i + 1}.'.encode()), old          # still JOYO's name table
            rw[NAMES_AT + i * NAME_LEN:NAMES_AT + (i + 1) * NAME_LEN] = cab_name(i + 1, name, size_)
        packed = armlz.compress(bytes(rw))
        assert len(packed) <= RW_ROOM, (len(packed), RW_ROOM)
        stm[RW_SRC:RW_SRC + RW_ROOM] = packed.ljust(RW_ROOM, b'\0')
        assert armlz.decompress(bytes(stm[RW_SRC:]), RW_LEN)[0] == bytes(rw)
        report.append(f'names: start-up data {used} -> {len(packed)} bytes packed (room {RW_ROOM})')
    if pics:
        joyo = ghr_presets.joyo_presets(stm, PRESETS_AT)
        presets = ghr_presets.build(joyo)
        pal, base_idx, patches, _, _, ham_idx = ghr_variants.build(presets)
        # the hamster wheel's door is P001 <-> P128: the screen side knows it by preset, the DSP side by cab
        assert (presets[0][0], presets[127][0]) == ghr_dsp.DOOR and stm32_patch.DOOR_CAB == ghr_dsp.DOOR[1]
        assert stm32_patch.DOOR_PRESETS == (0, 127) and abs(stm32_patch.DOOR_MS / 1000 - ghr_dsp.GWIN) < 1e-9
        user_tags = []
        for i in range(N_FACTORY, N_SLOTS):
            t, name, *_ = built[i]
            s_ = f'{i + 1}.{name} {t}'
            user_tags.append((len(s_), t.encode()))
        labels, n = stm32_patch.patch(stm, user_tags, pal, ghr_lights.table(ghr_irs.CABS))
        report.append(f'pictures: blit() + palette at 0x{labels["blit"]:08x} ({n} bytes, where JOYO\'s size drawings were); '
                      f'18 calls pointed at it; preset change hook at 0x{stm32_patch.PRESET_HOOK:08x}')
        for i, idx in enumerate(base_idx):
            a = stm32_patch.pic_address(i); b = idx.tobytes()
            assert len(b) == stm32_patch.PIC_BYTES
            if i < stm32_patch.N_A:
                assert not any(fl[a:a + len(b)])          # region A is empty in JOYO's file
            fl[a:a + len(b)] = b
        assert stm32_patch.pic_address(len(base_idx) - 1) + stm32_patch.PIC_BYTES <= stm32_patch.TABLE
        # the preset table, then each preset's patch, packed after it
        table = bytearray(); at = stm32_patch.TABLE + N_PRESETS * stm32_patch.TABLE_ENTRY
        for (ci, _, rec), p in zip(presets, patches):
            if p is None:
                table += bytes([ci, 0, 0, 0, 0, 0, 0, 0])
                continue
            x, y, w, h, px = p
            assert at + len(px) <= stm32_patch.REGION_B[1]
            table += bytes([ci, x, y, w, h]) + at.to_bytes(3, 'big')
            fl[at:at + len(px)] = px; at += len(px)
        fl[stm32_patch.TABLE:stm32_patch.TABLE + len(table)] = table
        assert at <= stm32_patch.HAM_PIC and stm32_patch.HAM_PIC + stm32_patch.PIC_BYTES <= stm32_patch.REGION_B[1]
        fl[stm32_patch.HAM_PIC:stm32_patch.HAM_PIC + stm32_patch.PIC_BYTES] = ham_idx.tobytes()
        assert text_width(stm, stm32_patch.HAM_NAME.decode()[:-4]) <= NAME_MAX_W and \
            text_width(stm, stm32_patch.HAM_NAME.decode()[-4:]) <= TAG_MAX_W
        report.append(f'hamster wheel: picture at 0x{stm32_patch.HAM_PIC:06x}; door P128 <-> P001')
        report.append('light strip: a pattern per cab when its switch is on SYNC')
        report.append(f'pictures: {len(base_idx)} cab pictures + {sum(p is not None for p in patches)} preset patches '
                      f'({at - stm32_patch.TABLE - len(table)} bytes), SPI flash used to 0x{at:06x} of 0x{stm32_patch.REGION_B[1]:06x}')
        # the presets themselves
        for i, (ci, _, rec) in enumerate(presets):
            assert len(rec) == ghr_presets.FIELDS
            struct.pack_into(f'<{ghr_presets.FIELDS}H', stm, PRESETS_AT + i * ghr_presets.FIELDS * 2, *rec)
        report.append(f'presets: {N_PRESETS} GHR presets (cab + one of JOYO\'s own power amp / mic / EQ setups each)')
    if cabs:
        for i, (size_, name, x, capped) in enumerate(built):
            b = ghr_irs.to_jo_bytes(x); assert len(b) == IR_BYTES
            a = IR_BASE + i * IR_STRIDE
            assert not any(fl[a + IR_BYTES:a + IR_STRIDE])     # the rest of each slot is empty in JOYO's file
            if i >= N_FACTORY:
                assert not any(fl[a:a + IR_STRIDE])               # JOYO's user slots are empty in its file
            fl[a:a + IR_BYTES] = b
        report.append(f'cabs: {len(built)} GHR IRs in slots 1-{len(built)}')
    if dsp and cabs:
        # GHR WOBBLE in the DSP program (see ghr_dsp.py): the boot stream at the start of the SPI flash
        sys.path.insert(0, __import__('os').path.dirname(__import__('os').path.abspath(__file__)))
        import sharc_image
        irs24 = []
        for i in range(len(built)):
            raw = np.frombuffer(bytes(fl[IR_BASE + i * IR_STRIDE:][:IR_BYTES]), np.uint8).reshape(-1, 3).astype(np.int64)
            v = raw[:, 0] << 16 | raw[:, 1] << 8 | raw[:, 2]
            irs24.append(np.where(v & 0x800000, v - 0x1000000, v))
        old_len = DSP_END
        text = sharc_image.dump(bytes(fl[:0x16000]))
        assert sharc_image.build(text) == bytes(fl[:old_len]), 'not the DSP program we know'
        out, par = ghr_dsp.patch_listing(text, ghr_dsp.table(ghr_irs.CABS, irs24, dsp_debug), dsp_call, dsp_src or ghr_dsp.source(dsp_debug), keep_sine)
        stream, pad = ghr_dsp.finish(out, par, sharc_image.build)
        assert len(stream) <= 0x16000, hex(len(stream))
        fl[:0x16000] = stream.ljust(0x16000, b'\0')
        report.append(f'DSP: GHR WOBBLE added (boot stream {old_len} -> {len(stream)} bytes)')
    if boot:
        px = rgb565(boot); fl[BOOT_AT:BOOT_AT + len(px)] = px
        report.append(f'boot screen: {boot}')
    jo[STM32_OFF:STM32_OFF + STM32_LEN] = stm
    jo[FLASH_OFF:FLASH_OFF + FLASH_LEN] = fl
    open(dst, 'wb').write(jo)
    return report


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('src'); ap.add_argument('dst'); ap.add_argument('--boot')
    ap.add_argument('--no-cabs', action='store_true'); ap.add_argument('--no-names', action='store_true')
    ap.add_argument('--no-pics', action='store_true')
    a = ap.parse_args()
    for line in build(a.src, a.dst, a.boot, not a.no_cabs, not a.no_names, not a.no_pics):
        print(line)
