"""Run the patched STM32 program's new picture code in an emulator (unicorn) and check what reaches the LCD.

The program's own start-up data (with our cab names) is unpacked into RAM, the current cab and preset are
set, and blit() is run the way JOYO's home screen calls it. JOYO's routines it uses are stood in for:
set_window records the window, the SPI flash is served from the .jo's own flash image, lcd_data paints a
320x240 frame. The painted picture must equal the one made for that preset/cab, pixel for pixel.

Also checks: all 18 of JOYO's calls now go to blit(), a user slot whose name was changed (someone loaded their
own IR) shows the IR monitor, and preset_changed() calls JOYO's routine and forgets the last painted tag.
"""
import struct
import sys

import numpy as np
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP, \
    UC_ARM_REG_LR, UC_ARM_REG_PC
import capstone

sys.path.insert(0, __file__.rsplit('/', 1)[0])
import armlz
import ghr_cabbox as C
import ghr_presets
import ghr_variants
import stm32_patch as P

STM32_OFF, STM32_LEN, FLASH_OFF, FLASH_LEN = 0x280, 0x2A400, 0x2A880, 0xF8000
RET = 0x08000100


SYNC, ALWAYS = 0x0B, 0x07      # GPIOA input bits: PA1 high (not OFF), and PA2 low = SYNC / PA3 low = ALWAYS


class Pedal:
    def __init__(self, jo):
        self.stm = jo[STM32_OFF:STM32_OFF + STM32_LEN]; self.fl = jo[FLASH_OFF:FLASH_OFF + FLASH_LEN]
        self.rw, _ = armlz.decompress(self.stm[C.RW_SRC:], C.RW_LEN)
        md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB + capstone.CS_MODE_MCLASS)
        targets = set()
        for s in P.CALL_SITES:
            ins = next(md.disasm(self.stm[s - P.BASE:s - P.BASE + 4], s))
            assert ins.mnemonic == 'bl'; targets.add(int(ins.op_str.lstrip('#'), 16))
        assert len(targets) == 1, targets
        self.blit = targets.pop()
        ins = next(md.disasm(self.stm[P.PRESET_HOOK - P.BASE:P.PRESET_HOOK - P.BASE + 4], P.PRESET_HOOK))
        self.preset_changed = int(ins.op_str.lstrip('#'), 16)
        ins = next(md.disasm(self.stm[P.LED_HOOK - P.BASE:P.LED_HOOK - P.BASE + 4], P.LED_HOOK))
        self.led = int(ins.op_str.lstrip('#'), 16)

    def run(self, fn, cab=0, preset=0, names=None, prev_tag=b'xxxx', ram=None, tick=0, odr=0, idr=0x0B):
        mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        mu.mem_map(0x08000000, 0x40000); mu.mem_write(P.BASE, self.stm); mu.mem_write(RET, b'\x00\xbf\x00\xbf')
        mu.mem_map(0x20000000, 0x10000); mu.mem_write(0x20000000, ram if ram is not None else self.rw)
        mu.mem_write(P.TICK, struct.pack('<I', tick))
        mu.mem_map(0x40010000, 0x2000); mu.mem_write(P.GPIOC_ODR, struct.pack('<I', odr))
        mu.mem_write(P.GPIOA_IDR, struct.pack('<I', idr))
        if names:
            for i, s in names.items():
                mu.mem_write(P.NAMES + i * 20, s.encode().ljust(20, b'\0'))
        mu.mem_write(P.CUR_CAB + 2, struct.pack('<H', cab)); mu.mem_write(P.PRESET, bytes([preset]))
        mu.mem_write(P.PREV_TAG, prev_tag)
        fb = np.zeros((240, 320), np.uint16)
        st = {'win': None, 'cur': 0, 'hi': None, 'cs': [], 'spi': [], 'pos': None, 'windows': [], 'calls': []}

        def stub(uc, addr, size, _):
            r0, r1, r2, r3 = (uc.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3))
            ret = 0
            if addr == 0x0800DD74:
                st['win'] = (r0, r1, r2, r3); st['cur'] = 0; st['windows'].append(st['win'])
            elif addr == 0x0800B270:
                assert (r0, r1) == (0x40010C00, 0x400); st['cs'].append(r2)
                if r2 == 0: st['spi'] = []; st['pos'] = None
            elif addr == 0x08015C34:
                assert r0 == 0x40003800 and st['cs'][-1] == 0
                if len(st['spi']) < 4:
                    st['spi'].append(r1 & 0xFF)
                    if len(st['spi']) == 4:
                        assert st['spi'][0] == 3; st['pos'] = st['spi'][1] << 16 | st['spi'][2] << 8 | st['spi'][3]
                else:
                    ret = self.fl[st['pos']]; st['pos'] += 1
            elif addr == 0x08004EE4:
                if st['hi'] is None:
                    st['hi'] = r0 & 0xFF
                else:
                    x0, y0, x1, y1 = st['win']; w = x1 - x0 + 1
                    y, x = divmod(st['cur'], w)
                    assert y0 + y <= y1, 'wrote past the window'
                    fb[y0 + y, x0 + x] = st['hi'] << 8 | (r0 & 0xFF); st['cur'] += 1; st['hi'] = None
            elif addr == 0x08019ABC:
                uc.mem_write(r0, self.fl[r1:r1 + r2]); st['calls'].append(('spi_read', r1, r2))
            elif addr == 0x08007A84:
                st['calls'].append(('joyo_preset',))
            elif addr == P.LED_HOOK_WAS:
                st['calls'].append(('joyo_led',))
            uc.reg_write(UC_ARM_REG_R0, ret)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
        for a in (0x0800DD74, 0x0800B270, 0x0801DCD0, 0x08015C34, 0x08004EE4, 0x08019ABC, 0x08007A84, P.LED_HOOK_WAS):
            mu.hook_add(UC_HOOK_CODE, stub, begin=a, end=a)
        sp = 0x20008000
        mu.reg_write(UC_ARM_REG_SP, sp); mu.reg_write(UC_ARM_REG_LR, RET | 1)
        mu.emu_start(fn | 1, RET, count=5_000_000)
        assert mu.reg_read(UC_ARM_REG_SP) == sp, 'stack not balanced'
        assert st['hi'] is None
        st['fb'] = fb; st['prev_tag'] = bytes(mu.mem_read(P.PREV_TAG, 4))
        st['ram'] = bytes(mu.mem_read(0x20000000, 0x10000))
        st['brr'] = struct.unpack('<I', mu.mem_read(P.GPIOC_BRR, 4))[0]
        return st


    def lights(self, cab, preset, ms, idr=SYNC, odr=4, ram=None, tick0=0):
        """Call the SysTick light hook once a millisecond; -> [light on?] per millisecond, and the memory after."""
        mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        mu.mem_map(0x08000000, 0x40000); mu.mem_write(P.BASE, self.stm); mu.mem_write(RET, b'\x00\xbf\x00\xbf')
        mu.mem_map(0x20000000, 0x10000); mu.mem_write(0x20000000, ram if ram is not None else self.rw)
        mu.mem_map(0x40010000, 0x2000); mu.mem_write(P.GPIOA_IDR, struct.pack('<I', idr))
        mu.mem_write(P.CUR_CAB + 2, struct.pack('<H', cab)); mu.mem_write(P.PRESET, bytes([preset]))
        def stub(uc, addr, size, _):
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
        mu.hook_add(UC_HOOK_CODE, stub, begin=P.LED_HOOK_WAS, end=P.LED_HOOK_WAS)
        out = []
        for t in range(tick0, tick0 + ms):
            mu.mem_write(P.TICK, struct.pack('<I', t)); mu.mem_write(P.GPIOC_ODR, struct.pack('<I', odr))
            mu.mem_write(P.GPIOC_BRR, bytes(4))
            mu.reg_write(UC_ARM_REG_SP, 0x20008000); mu.reg_write(UC_ARM_REG_LR, RET | 1)
            mu.emu_start(self.led | 1, RET, count=2000)
            assert mu.reg_read(UC_ARM_REG_SP) == 0x20008000
            out.append(odr & 4 and struct.unpack('<I', mu.mem_read(P.GPIOC_BRR, 4))[0] != 4)
        return out, bytes(mu.mem_read(0x20000000, 0x10000))


def expected(pal, base_idx, patches, presets, cab, preset, monitor=False):
    pic = P.MONITOR if monitor else min(cab, P.MONITOR)
    idx = base_idx[pic].copy()
    if not monitor and presets[preset][0] == cab and patches[preset]:
        x, y, w, h, px = patches[preset]; idx[y:y + h, x:x + w] = np.frombuffer(px, np.uint8).reshape(h, w)
    return np.array(pal, np.uint16)[idx]


if __name__ == '__main__':
    jo = open(sys.argv[1], 'rb').read()
    out = sys.argv[2] if len(sys.argv) > 2 else __import__('tempfile').gettempdir()
    ped = Pedal(jo)
    presets = ghr_presets.build(ghr_presets.joyo_presets(ped.stm, C.PRESETS_AT))
    pal, base_idx, patches, _, _, ham_idx = ghr_variants.build(presets)
    region = lambda fb: fb[P.Y0:P.Y0 + P.PIC_H, P.X0:P.X0 + P.PIC_W]
    n = 0
    # every preset on its own cab, then some presets on other cabs
    cases = [(presets[p][0], p) for p in range(128)] + [(c, p) for c, p in [(0, 69), (15, 0), (29, 127), (20, 5), (3, 3)]]
    for cab, preset in cases:
        st = ped.run(ped.blit, cab, preset)
        assert st['windows'][0] == (P.X0, P.Y0, P.X0 + P.PIC_W - 1, P.Y0 + P.PIC_H - 1), st['windows']
        assert st['windows'][-1] == (0, 0, 319, 239)
        assert st['cs'] == [0, 1] * (len(st['windows']) - 1)
        assert (region(st['fb']) == expected(pal, base_idx, patches, presets, cab, preset)).all(), (cab, preset)
        n += 1
        if preset in (0, 69, 127) or cab == 20:
            from ghr_variants import from565
            from PIL import Image
            Image.fromarray(from565(st['fb'])).save(f'{out}/emu_P{preset + 1:03d}_cab{cab + 1:02d}.png')
    print(f'{n} preset/cab cases: the LCD got exactly the right picture')
    # a user slot holding someone's own IR -> the IR monitor
    st = ped.run(ped.blit, 22, 90, names={22: '23.My Fancy IR'})
    assert (region(st['fb']) == expected(pal, base_idx, patches, presets, 22, 90, monitor=True)).all()
    st = ped.run(ped.blit, 25, 3, names={25: '26.NULL      '})
    assert (region(st['fb']) == expected(pal, base_idx, patches, presets, 25, 3, monitor=True)).all()
    print('user slots with someone else\'s IR: IR monitor, ok')
    # cab number out of range -> monitor, no crash
    st = ped.run(ped.blit, 31, 0)
    assert (region(st['fb']) == expected(pal, base_idx, patches, presets, 30, 0, monitor=True)).all()
    st = ped.run(ped.preset_changed)
    assert st['calls'] == [('joyo_preset',)] and st['prev_tag'][0] == 0, st
    print('preset_changed: JOYO\'s routine called, last tag forgotten, ok')
    # ---- the hamster wheel
    import random
    rnd = random.Random(5)
    name = lambda ram: ram[P.NAMES + 20 * P.DOOR_CAB - 0x20000000:][:20]
    magic = lambda ram: struct.unpack_from('<I', ram, P.VARS - 0x20000000)[0] == P.MAGIC
    cab_of = lambda p: presets[p][0]
    def rock(steps, start=127, t0=5000, dt=180, cab128=None, garbage=True):
        ram = bytearray(ped.run(ped.blit)['ram'])
        if garbage:
            ram[P.VARS - 0x20000000:P.VARS - 0x20000000 + 64] = bytes(rnd.randrange(256) for _ in range(64))
        ram = bytes(ram); t = t0; p = start
        st = ped.run(ped.preset_changed, cab_of(p), p, ram=ram, tick=t)
        for _ in range(steps):
            p = 0 if p == 127 else 127; t += dt
            cab = cab128 if (p == 127 and cab128 is not None) else cab_of(p)
            st = ped.run(ped.preset_changed, cab, p, ram=st['ram'], tick=t)
        return st
    gutted = name(ped.run(ped.blit)['ram'])
    for trial in range(20):                          # whatever was in memory at power-up
        st = rock(4)
        assert magic(st['ram']) and name(st['ram']) == P.HAM_NAME.ljust(20, b'\0'), trial
    st2 = ped.run(ped.blit, P.DOOR_CAB, 127, ram=st['ram'])
    assert (region(st2['fb']) == np.array(pal, np.uint16)[ham_idx]).all()
    from PIL import Image
    Image.fromarray(ghr_variants.from565(st2['fb'])).save(f'{out}/emu_hamster.png')
    print('door: 4 quick rocks from P128 opens it (20 power-ups of junk memory); HAMSTER WHEEL name; wheel picture, ok')
    on = [ped.run(ped.led, P.DOOR_CAB, 127, ram=st['ram'], tick=t, odr=4)['brr'] == 0 for t in range(0, 512, 32)]
    assert on == [bool(P.LED_PATTERN >> k & 1) for k in range(16)], on
    assert ped.run(ped.led, P.DOOR_CAB, 127, ram=st['ram'], tick=32, odr=0)['brr'] == 0          # light off: left off
    assert ped.run(ped.led, P.DOOR_CAB, 127, ram=st['ram'], tick=32, odr=4, idr=ALWAYS)['brr'] == 0   # ALWAYS: steady
    assert ped.run(ped.led, P.DOOR_CAB, 127, ram=st['ram'], tick=32, odr=4)['calls'] == [('joyo_led',)]
    st3 = ped.run(ped.preset_changed, cab_of(126), 126, ram=st['ram'], tick=9000)
    assert not magic(st3['ram']) and name(st3['ram']) == gutted
    print('light strip does little feet while the wheel is open (SYNC only), ok')
    print('leaving the wheel: door shut, GUTTED\'s name back, ok')
    for label, kw in [('3 rocks', dict(steps=3)), ('slow rocks', dict(steps=4, dt=1100)),
                      ('P128 edited to another cab', dict(steps=4, cab128=5)), ('5 rocks, ends on P001', dict(steps=5))]:
        st = rock(**kw)
        assert not magic(st['ram']) and name(st['ram']) == gutted, label
    st = rock(6)                                     # rocking on: 4 opens it, 5 shuts it, 6 doesn't open it again
    assert not magic(st['ram'])
    st = rock(8)
    assert magic(st['ram'])
    print('door stays shut for 3 rocks, slow rocks, an edited P128, ending on P001; 8 rocks opens it again, ok')
    # ---- the light strip, per cab: the program against the model, millisecond for millisecond
    import ghr_irs, ghr_lights
    table = ghr_lights.table(ghr_irs.CABS)
    junk = bytearray(ped.run(ped.blit)['ram'])
    junk[P.VARS - 0x20000000 + 32:P.VARS - 0x20000000 + 64] = bytes(rnd.randrange(256) for _ in range(32))
    MS = 6000
    rows = []
    for c in range(P.N_CABS):
        got, _ = ped.lights(c, 5, MS, ram=bytes(junk))
        m = ghr_lights.Model(); want = [m.step(t, table[8 * c:8 * c + 8]) for t in range(MS)]
        assert got == want, (c, next(i for i in range(MS) if got[i] != want[i]))
        rows.append(np.array(got, float))
    print(f'light strip: all {P.N_CABS} cabs match the model for {MS} ms each (power-up junk in memory), ok')
    for idr, label in ((ALWAYS, 'ALWAYS'),):
        got, _ = ped.lights(15, 5, 500, idr=idr)
        assert all(got), label
    got, _ = ped.lights(15, 5, 500, odr=0)
    assert not any(got)
    got, _ = ped.lights(31, 5, 500)
    assert all(got)
    print('ALWAYS: steady; switch OFF / bypassed in SYNC: off; a cab number past 30: steady, ok')
    # a picture of it: each cab's light over 6 seconds (brightness = the on-time over 16 ms)
    from PIL import Image
    k = np.ones(16) / 16
    img = np.zeros((P.N_CABS * 14, MS // 8, 3), np.uint8)
    for c, r in enumerate(rows):
        lvl = np.convolve(r, k, 'same')[::8]
        img[c * 14 + 2:c * 14 + 12, :, 1] = (lvl * 235).astype(np.uint8)
        img[c * 14 + 2:c * 14 + 12, :, 0] = (lvl * 70).astype(np.uint8)
        img[c * 14 + 2:c * 14 + 12, :, 2] = (lvl * 110).astype(np.uint8)
    Image.fromarray(img).save(f'{out}/lights_6s.png')
    print('all good')
