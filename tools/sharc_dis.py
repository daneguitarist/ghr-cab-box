#!/usr/bin/env python3
"""
sharc_dis.py - disassembler for Analog Devices SHARC (ADSP-2136x/2137x/214xx) 48-bit ISA instructions.

Written from scratch by GerbilHamster Records from the bit-field diagrams and opcode tables in ADI's public
"SHARC Processor Programming Reference" (rev 2.4), chapters 10 and 12. Not affiliated with Analog Devices.

Usage:
  sharc_dis.py FILE [--offset N] [--count N] [--addr A] [--packing raw|spi]
    raw : instructions are 6 bytes each, little-endian (bits 7..0 first)
    spi : as raw, but every byte is bit-reversed (how an LSB-first SPI flash image looks)
"""
import sys, argparse

# ---------------------------------------------------------------- registers / conditions
UREG_G6 = ['FADDR', 'DADDR', 'UREG_0x62', 'PC', 'PCSTK', 'PCSTKP', 'LADDR', 'CURLCNTR',
           'LCNTR', 'EMUCLK', 'EMUCLK2', 'PX', 'PX1', 'PX2', 'TPERIOD', 'TCOUNT']
SREG = ['USTAT1', 'USTAT2', 'MODE1', 'MMASK', 'MODE2', 'FLAGS', 'ASTATX', 'ASTATY',
        'STKYX', 'STKYY', 'IRPTL', 'IMASK', 'IMASKP', 'LRPTL', 'USTAT3', 'USTAT4']


def ureg(c):
    g, r = (c >> 4) & 7, c & 15
    if g == 0: return 'R%d' % r
    if g == 1: return 'I%d' % r
    if g == 2: return 'M%d' % r
    if g == 3: return 'L%d' % r
    if g == 4: return 'B%d' % r
    if g == 5: return 'S%d' % r
    if g == 6: return UREG_G6[r]
    return SREG[r]


COND = ['EQ', 'LT', 'LE', 'AC', 'AV', 'MV', 'MS', 'SV', 'SZ', 'FLAG0_IN', 'FLAG1_IN', 'FLAG2_IN',
        'FLAG3_IN', 'TF', 'SF', 'NOT LCE',
        'NE', 'GE', 'GT', 'NOT AC', 'NOT AV', 'NOT MV', 'NOT MS', 'NOT SV', 'NOT SZ', 'NOT FLAG0_IN',
        'NOT FLAG1_IN', 'NOT FLAG2_IN', 'NOT FLAG3_IN', 'NOT TF', 'NOT SF', 'TRUE']
TERM = COND[:15] + ['LCE'] + COND[16:31] + ['FOREVER']


def ifc(c):
    return '' if c == 31 else 'IF %s ' % COND[c]


def bits(w, hi, lo):
    return (w >> lo) & ((1 << (hi - lo + 1)) - 1)


def sx(v, n):
    return v - (1 << n) if v & (1 << (n - 1)) else v


# ---------------------------------------------------------------- compute field (23 bits)
ALU_FIX = {
    0x01: 'R{n} = R{x} + R{y}', 0x02: 'R{n} = R{x} - R{y}', 0x05: 'R{n} = R{x} + R{y} + CI',
    0x06: 'R{n} = R{x} - R{y} + CI - 1', 0x09: 'R{n} = (R{x} + R{y})/2', 0x0A: 'COMP(R{x}, R{y})',
    0x0B: 'COMPU(R{x}, R{y})', 0x25: 'R{n} = R{x} + CI', 0x26: 'R{n} = R{x} + CI - 1',
    0x29: 'R{n} = R{x} + 1', 0x2A: 'R{n} = R{x} - 1', 0x22: 'R{n} = -R{x}', 0x30: 'R{n} = ABS R{x}',
    0x21: 'R{n} = PASS R{x}', 0x40: 'R{n} = R{x} AND R{y}', 0x41: 'R{n} = R{x} OR R{y}',
    0x42: 'R{n} = R{x} XOR R{y}', 0x43: 'R{n} = NOT R{x}', 0x61: 'R{n} = MIN(R{x}, R{y})',
    0x62: 'R{n} = MAX(R{x}, R{y})', 0x63: 'R{n} = CLIP R{x} BY R{y}',
}
ALU_FLT = {
    0x81: 'F{n} = F{x} + F{y}', 0x82: 'F{n} = F{x} - F{y}', 0x91: 'F{n} = ABS (F{x} + F{y})',
    0x92: 'F{n} = ABS (F{x} - F{y})', 0x89: 'F{n} = (F{x} + F{y})/2', 0x8A: 'COMP(F{x}, F{y})',
    0xA2: 'F{n} = -F{x}', 0xB0: 'F{n} = ABS F{x}', 0xA1: 'F{n} = PASS F{x}', 0xA5: 'F{n} = RND F{x}',
    0xBD: 'F{n} = SCALB F{x} BY R{y}', 0xAD: 'R{n} = MANT F{x}', 0xC1: 'R{n} = LOGB F{x}',
    0xD9: 'R{n} = FIX F{x} BY R{y}', 0xC9: 'R{n} = FIX F{x}', 0xDD: 'R{n} = TRUNC F{x} BY R{y}',
    0xCD: 'R{n} = TRUNC F{x}', 0xDA: 'F{n} = FLOAT R{x} BY R{y}', 0xCA: 'F{n} = FLOAT R{x}',
    0xC4: 'F{n} = RECIPS F{x}', 0xC5: 'F{n} = RSQRTS F{x}', 0xE0: 'F{n} = F{x} COPYSIGN F{y}',
    0xE1: 'F{n} = MIN(F{x}, F{y})', 0xE2: 'F{n} = MAX(F{x}, F{y})', 0xE3: 'F{n} = CLIP F{x} BY F{y}',
}
# shifter: (template with Ry, immediate kind)
SHIFT = {
    0x00: ('R{n} = LSHIFT R{x} BY {Y}', 's8'), 0x20: ('R{n} = R{n} OR LSHIFT R{x} BY {Y}', 's8'),
    0x04: ('R{n} = ASHIFT R{x} BY {Y}', 's8'), 0x24: ('R{n} = R{n} OR ASHIFT R{x} BY {Y}', 's8'),
    0x08: ('R{n} = ROT R{x} BY {Y}', 's8'), 0xC4: ('R{n} = BCLR R{x} BY {Y}', 'u8'),
    0xC0: ('R{n} = BSET R{x} BY {Y}', 'u8'), 0xC8: ('R{n} = BTGL R{x} BY {Y}', 'u8'),
    0xCC: ('BTST R{x} BY {Y}', 'u8'), 0x44: ('R{n} = FDEP R{x} BY {Y}', 'bl'),
    0x4C: ('R{n} = FDEP R{x} BY {Y} (SE)', 'bl'), 0x64: ('R{n} = R{n} OR FDEP R{x} BY {Y}', 'bl'),
    0x6C: ('R{n} = R{n} OR FDEP R{x} BY {Y} (SE)', 'bl'), 0x40: ('R{n} = FEXT R{x} BY {Y}', 'bl'),
    0x48: ('R{n} = FEXT R{x} BY {Y} (SE)', 'bl'), 0x80: ('R{n} = EXP R{x}', None),
    0x84: ('R{n} = EXP R{x} (EX)', None), 0x88: ('R{n} = LEFTZ R{x}', None),
    0x8C: ('R{n} = LEFTO R{x}', None), 0x90: ('R{n} = FPACK F{x}', None),
    0x94: ('F{n} = FUNPACK R{x}', None), 0x74: ('BITDEP R{x} BY {Y}', 'u12'),
    0x50: ('R{n} = BITEXT {X}', 'u12'), 0x58: ('R{n} = BITEXT {X} (NU)', 'u12'),
    0x7C: ('BFFWRP = {X}', 'u7'), 0x70: ('R{n} = BFFWRP', None),
}
MR = {0: 'MR0F', 1: 'MR1F', 2: 'MR2F', 4: 'MR0B', 5: 'MR1B', 6: 'MR2B'}


def mul_single(op, n, x, y):
    if op == 0x30:
        return 'F%s = F%s * F%s' % (n, x, y)
    top = op >> 6
    if top:
        ys, xs, f, d, r = (op >> 5) & 1, (op >> 4) & 1, (op >> 3) & 1, (op >> 1) & 3, op & 1
        mod = '(%s%s%s%s)' % ('S' if xs else 'U', 'S' if ys else 'U', 'F' if f else 'I', 'R' if r else '')
        prod = 'R%s * R%s %s' % (x, y, mod)
        if top == 1:
            dst = {0: 'R%s' % n, 2: 'MRF', 3: 'MRB'}.get(d)
            return None if dst is None else '%s = %s' % (dst, prod)
        sgn = '+' if top == 2 else '-'
        dst, acc = [('R%s' % n, 'MRF'), ('R%s' % n, 'MRB'), ('MRF', 'MRF'), ('MRB', 'MRB')][d]
        return '%s = %s %s %s' % (dst, acc, sgn, prod)
    hi = op >> 4
    d = (op >> 1) & 3
    dst, src = [('R%s' % n, 'MRF'), ('R%s' % n, 'MRB'), ('MRF', 'MRF'), ('MRB', 'MRB')][d]
    if hi == 0:
        mod = '(%s%s)' % ('S' if op & 1 else 'U', 'F' if op & 8 else 'I')
        return '%s = SAT %s %s' % (dst, src, mod)
    if hi == 1:
        if op & 8:
            return '%s = RND %s (%sF)' % (dst, src, 'S' if op & 1 else 'U')
        if op == 0x14: return 'MRF = 0'
        if op == 0x16: return 'MRB = 0'
    return None


MULALU_MUL = {0: None, 1: 'R{m} = R{xm} * R{ym} (SSFR)', 2: 'MRF = MRF + R{xm} * R{ym} (SSF)',
              3: 'R{m} = MRF + R{xm} * R{ym} (SSFR)', 4: 'MRF = MRF - R{xm} * R{ym} (SSF)',
              5: 'R{m} = MRF - R{xm} * R{ym} (SSFR)'}
MULALU_FALU = ['F{a} = F{xa} + F{ya}', 'F{a} = F{xa} - F{ya}', 'F{a} = FLOAT R{xa} BY R{ya}',
               'R{a} = FIX F{xa} BY R{ya}', 'F{a} = (F{xa} + F{ya})/2', 'F{a} = ABS F{xa}',
               'F{a} = MAX(F{xa}, F{ya})', 'F{a} = MIN(F{xa}, F{ya})']


def compute(c):
    """23-bit compute field -> text, '' for no-op, None if undefined."""
    if c == 0:
        return ''
    if not (c >> 22) & 1:
        cu = bits(c, 21, 20)
        op = bits(c, 19, 12)
        n, x, y = bits(c, 11, 8), bits(c, 7, 4), bits(c, 3, 0)
        if cu == 0:
            if op >> 4 == 0x7:
                return 'R%d = R%d + R%d, R%d = R%d - R%d' % (n, x, y, bits(c, 15, 12), x, y)
            if op >> 4 == 0xF:
                return 'F%d = F%d + F%d, F%d = F%d - F%d' % (n, x, y, bits(c, 15, 12), x, y)
            t = ALU_FIX.get(op) or ALU_FLT.get(op)
            return t.format(n=n, x=x, y=y) if t else None
        if cu == 1:
            return mul_single(op, n, x, y)
        if cu == 2:
            s = SHIFT.get(op)
            if not s: return None
            return s[0].format(n=n, x=x, Y='R%d' % y, X='R%d' % x)
        return None
    if bits(c, 22, 17) == 0b100000:
        d, op, r = bits(c, 16, 16), bits(c, 15, 12), bits(c, 11, 8)
        if op not in MR: return None
        return ('%s = R%d' % (MR[op], r)) if d else ('R%d = %s' % (r, MR[op]))
    f = dict(m=bits(c, 15, 12), a=bits(c, 11, 8), xm=bits(c, 7, 6), ym=4 + bits(c, 5, 4),
             xa=8 + bits(c, 3, 2), ya=12 + bits(c, 1, 0))
    if bits(c, 21, 21):  # multiplier + dual add/subtract
        s = bits(c, 19, 16)
        if bits(c, 20, 20):
            return 'F{m} = F{xm} * F{ym}, F{a} = F{xa} + F{ya}, '.format(**f) + 'F%d = F%d - F%d' % (s, f['xa'], f['ya'])
        return 'R{m} = R{xm} * R{ym} (SSFR), R{a} = R{xa} + R{ya}, '.format(**f) + 'R%d = R%d - R%d' % (s, f['xa'], f['ya'])
    op = bits(c, 21, 16)
    if op >= 0x18:
        return 'F{m} = F{xm} * F{ym}, '.format(**f) + MULALU_FALU[op - 0x18].format(**f)
    mul = MULALU_MUL.get(op >> 2)
    if not mul or (op & 3) == 3: return None
    alu = ['R{a} = R{xa} + R{ya}', 'R{a} = R{xa} - R{ya}', 'R{a} = (R{xa} + R{ya})/2'][op & 3]
    return (mul + ', ' + alu).format(**f)


def shiftimm(c, dataex):
    """Type 6 shift-immediate compute field."""
    op = bits(c, 21, 16) << 2
    data = bits(c, 15, 8)
    n, x = bits(c, 7, 4), bits(c, 3, 0)
    s = SHIFT.get(op)
    if not s or bits(c, 22, 22): return None
    t, kind = s
    v12 = (dataex << 8) | data
    if kind == 's8': Y = str(sx(v12, 12))   # DATAEX carries the sign
    elif kind == 'u8': Y = str(data)
    elif kind == 'bl': Y = '%d:%d' % (v12 & 63, v12 >> 6)
    elif kind == 'u12': Y = str(v12)
    elif kind == 'u7': Y = str(data & 0x7f)
    else: Y = ''
    return t.format(n=n, x=x, Y=Y, X=Y)


def join(*parts):
    return ', '.join(p for p in parts if p)


def mem(g, i, m, post):
    sp = 'PM' if g else 'DM'
    return '%s(I%d, M%d)' % (sp, i, m) if post else '%s(M%d, I%d)' % (sp, m, i)


# ---------------------------------------------------------------- 48-bit instruction decoder
class Ins:
    def __init__(self, text, kind='', target=None, ends=False, delayed=False):
        self.text, self.kind, self.target, self.ends, self.delayed = text, kind, target, ends, delayed


def dis(w, pc=0):
    top3 = bits(w, 47, 45)
    op8 = bits(w, 47, 40)
    c23 = bits(w, 22, 0)

    def cmp():
        r = compute(c23)
        if r is None: raise ValueError('compute')
        return r

    try:
        if top3 == 0b001:  # Type 1a
            dmd, dmi, dmm, pmd = bits(w, 44, 44), bits(w, 43, 41), bits(w, 40, 38), bits(w, 37, 37)
            dmr, pmi, pmm, pmr = bits(w, 36, 33), 8 + bits(w, 32, 30), 8 + bits(w, 29, 27), bits(w, 26, 23)
            a = ('DM(I%d, M%d) = R%d' % (dmi, dmm, dmr)) if dmd else ('R%d = DM(I%d, M%d)' % (dmr, dmi, dmm))
            b = ('PM(I%d, M%d) = R%d' % (pmi, pmm, pmr)) if pmd else ('R%d = PM(I%d, M%d)' % (pmr, pmi, pmm))
            return Ins(join(cmp(), a, b))
        if top3 == 0b010:  # Type 3a
            u, i, m, cond, g, d, l, ur = (bits(w, 44, 44), bits(w, 43, 41), bits(w, 40, 38), bits(w, 37, 33),
                                          bits(w, 32, 32), bits(w, 31, 31), bits(w, 30, 30), bits(w, 29, 23))
            i += 8 * g; m += 8 * g
            ma = mem(g, i, m, u)
            mv = ('%s = %s' % (ma, ureg(ur))) if d else ('%s = %s' % (ureg(ur), ma))
            if l: mv += ' (LW)'
            return Ins(ifc(cond) + join(cmp(), mv))
        if top3 == 0b011:
            if not bits(w, 44, 44):  # Type 4a
                i, g, d, u, cond = bits(w, 43, 41), bits(w, 40, 40), bits(w, 39, 39), bits(w, 38, 38), bits(w, 37, 33)
                data, r = sx(bits(w, 32, 27), 6), bits(w, 26, 23)
                i += 8 * g
                sp = 'PM' if g else 'DM'
                ma = ('%s(I%d, %d)' % (sp, i, data)) if u else ('%s(%d, I%d)' % (sp, data, i))
                mv = ('%s = R%d' % (ma, r)) if d else ('R%d = %s' % (r, ma))
                return Ins(ifc(cond) + join(cmp(), mv))
            cond = bits(w, 37, 33)
            if not bits(w, 43, 43):  # Type 5a ureg = ureg
                src = (bits(w, 42, 38) << 2) | bits(w, 32, 31)
                dst = bits(w, 29, 23)
                return Ins(ifc(cond) + join(cmp(), '%s = %s' % (ureg(dst), ureg(src))))
            return Ins(ifc(cond) + join(cmp(), 'R%d <-> S%d' % (bits(w, 26, 23), bits(w, 41, 38))))
        if top3 == 0b100:
            if not bits(w, 44, 44):  # Type 6a shift immediate + mem move
                i, m, cond, g, d = bits(w, 43, 41), bits(w, 40, 38), bits(w, 37, 33), bits(w, 32, 32), bits(w, 31, 31)
                dataex, r = bits(w, 30, 27), bits(w, 26, 23)
                si = shiftimm(c23, dataex)
                if si is None: raise ValueError('shiftimm')
                i += 8 * g; m += 8 * g
                ma = mem(g, i, m, 1)
                mv = ('%s = R%d' % (ma, r)) if d else ('R%d = %s' % (r, ma))
                return Ins(ifc(cond) + join(si, mv))
            # Type 16a: DM(Ia, Mb) = data32
            i, m, g = bits(w, 43, 41), bits(w, 40, 38), bits(w, 37, 37)
            if bits(w, 36, 32): raise ValueError('t16 reserved')
            i += 8 * g; m += 8 * g
            return Ins('%s = 0x%08X' % (mem(g, i, m, 1), bits(w, 31, 0)))
        if top3 == 0b101:  # Type 15a: ureg <-> DM(data32, Ia)
            g, i, d, l, ur, data = bits(w, 44, 44), bits(w, 43, 41), bits(w, 40, 40), bits(w, 39, 39), bits(w, 38, 32), bits(w, 31, 0)
            i += 8 * g
            ma = '%s(%s, I%d)' % ('PM' if g else 'DM', ('%d' % sx(data, 32)) if data >= 0xFFFF0000 else ('0x%X' % data), i)
            mv = ('%s = %s' % (ma, ureg(ur))) if d else ('%s = %s' % (ureg(ur), ma))
            return Ins(mv + (' (LW)' if l else ''))
        if top3 in (0b110, 0b111):  # Type 10a
            d, dmi, dmm, cond = bits(w, 44, 44), bits(w, 43, 41), bits(w, 40, 38), bits(w, 37, 33)
            r = bits(w, 26, 23)
            if top3 == 0b110:
                j = 'JUMP (M%d, I%d)' % (8 + bits(w, 29, 27), 8 + bits(w, 32, 30)); tgt = None
            else:
                rel = sx(bits(w, 32, 27), 6); tgt = pc + rel
                j = 'JUMP (PC, %d)' % rel
            ma = 'DM(I%d, M%d)' % (dmi, dmm)
            mv = ('%s = R%d' % (ma, r)) if d else ('R%d = %s' % (r, ma))
            return Ins('%s%s, ELSE %s' % (ifc(cond), j, join(cmp(), mv)), 'jump', tgt)
        # top3 == 000: decode by bits 44-40
        sub = bits(w, 44, 40)
        if sub == 0b00000:
            if w == 0: return Ins('NOP')
            if bits(w, 39, 39) and not bits(w, 38, 0): return Ins('IDLE', ends=False)
            if bits(w, 38, 38) and not bits(w, 37, 0) and not bits(w, 39, 39): return Ins('EMUIDLE')
            raise ValueError('t21/22')
        if sub == 0b00001:  # Type 2a
            if bits(w, 39, 38) or bits(w, 32, 23): raise ValueError('t2 reserved')
            return Ins(ifc(bits(w, 37, 33)) + cmp())
        if sub == 0b00010:  # shift immediate without memory move (diagram in rev 2.4 is ambiguous)
            if bits(w, 39, 38) or bits(w, 32, 31) or bits(w, 26, 23): raise ValueError('t6b reserved')
            si = shiftimm(c23, bits(w, 30, 27))
            if si is None: raise ValueError('shiftimm')
            return Ins(ifc(bits(w, 37, 33)) + si)
        if sub == 0b00100:  # Type 7a
            g, cond, is_, m, idis = bits(w, 38, 38), bits(w, 37, 33), bits(w, 32, 30), bits(w, 29, 27), bits(w, 26, 24)
            i = is_ + 8 * g; m += 8 * g; idr = (is_ ^ idis) + 8 * g
            mo = ('MODIFY(I%d, M%d)' % (i, m)) if not idis else ('I%d = MODIFY(I%d, M%d)' % (idr, i, m))
            return Ins(ifc(cond) + join(cmp(), mo))
        if sub in (0b00110, 0b00111):  # Type 8a
            b, a, cond, j, ci = bits(w, 39, 39), bits(w, 38, 38), bits(w, 37, 33), bits(w, 26, 26), bits(w, 24, 24)
            if sub == 0b00110:
                tgt = bits(w, 23, 0); dst = '0x%X' % tgt
            else:
                rel = sx(bits(w, 23, 0), 24); tgt = pc + rel; dst = '(PC, %d)' % rel
            mods = [x for x, f in (('DB', j), ('LA', a), ('CI', ci)) if f]
            t = '%s%s %s%s' % (ifc(cond), 'CALL' if b else 'JUMP', dst, (' (%s)' % ', '.join(mods)) if mods else '')
            if sub == 0b00111: t += '  ; -> 0x%X' % tgt
            return Ins(t, 'call' if b else 'jump', tgt, ends=(cond == 31 and not b), delayed=bool(j))
        if sub in (0b01000, 0b01001):  # Type 9a
            b, a, cond, j, e, ci = bits(w, 39, 39), bits(w, 38, 38), bits(w, 37, 33), bits(w, 26, 26), bits(w, 25, 25), bits(w, 24, 24)
            if sub == 0b01000:
                dst = '(M%d, I%d)' % (8 + bits(w, 29, 27), 8 + bits(w, 32, 30)); tgt = None
            else:
                rel = sx(bits(w, 32, 27), 6); tgt = pc + rel; dst = '(PC, %d)' % rel
            mods = [x for x, f in (('DB', j), ('LA', a), ('CI', ci)) if f]
            t = '%s%s %s%s' % (ifc(cond), 'CALL' if b else 'JUMP', dst, (' (%s)' % ', '.join(mods)) if mods else '')
            c = cmp()
            if c: t += (', ELSE ' if e else ', ') + c
            return Ins(t, 'call' if b else 'jump', tgt, ends=(cond == 31 and not b), delayed=bool(j))
        if sub in (0b01010, 0b01011):  # Type 11a RTS / RTI
            cond, j, e, lr = bits(w, 37, 33), bits(w, 26, 26), bits(w, 25, 25), bits(w, 24, 24)
            name = 'RTS' if sub == 0b01010 else 'RTI'
            mods = [x for x, f in (('DB', j), ('LR', lr and sub == 0b01010)) if f]
            t = '%s%s%s' % (ifc(cond), name, (' (%s)' % ', '.join(mods)) if mods else '')
            c = cmp()
            if c: t += (', ELSE ' if e else ', ') + c
            return Ins(t, 'ret', None, ends=(cond == 31), delayed=bool(j))
        if sub == 0b01100:  # Type 12a LCNTR = data16, DO
            rel = sx(bits(w, 23, 0), 24)
            return Ins('LCNTR = %d, DO (PC, %d) UNTIL LCE  ; end 0x%X' % (bits(w, 39, 24), rel, pc + rel), 'loop', pc + rel)
        if sub == 0b01101:
            if bits(w, 39, 39) or bits(w, 31, 24): raise ValueError('t12 reserved')
            rel = sx(bits(w, 23, 0), 24)
            return Ins('LCNTR = %s, DO (PC, %d) UNTIL LCE  ; end 0x%X' % (ureg(bits(w, 38, 32)), rel, pc + rel), 'loop', pc + rel)
        if sub == 0b01110:  # Type 13a
            rel = sx(bits(w, 23, 0), 24)
            return Ins('DO (PC, %d) UNTIL %s  ; end 0x%X' % (rel, TERM[bits(w, 37, 33)], pc + rel), 'loop', pc + rel)
        if sub == 0b01111:  # Type 17a
            if bits(w, 39, 39): raise ValueError('t17b')
            return Ins('%s = 0x%08X' % (ureg(bits(w, 38, 32)), bits(w, 31, 0)))
        if (sub >> 2) == 0b100:  # Type 14a: ureg <-> DM/PM(addr32)
            g, d, l, ur, addr = bits(w, 41, 41), bits(w, 40, 40), bits(w, 39, 39), bits(w, 38, 32), bits(w, 31, 0)
            ma = '%s(0x%X)' % ('PM' if g else 'DM', addr)
            mv = ('%s = %s' % (ma, ureg(ur))) if d else ('%s = %s' % (ureg(ur), ma))
            return Ins(mv + (' (LW)' if l else ''))
        if sub == 0b10100:  # Type 18a
            bop = bits(w, 39, 37)
            name = {0: 'SET', 1: 'CLR', 2: 'TGL', 4: 'TST', 5: 'XOR'}.get(bop)
            if name is None or bits(w, 36, 36): raise ValueError('t18')
            return Ins('BIT %s %s 0x%08X' % (name, SREG[bits(w, 35, 32)], bits(w, 31, 0)))
        if sub == 0b10110:  # Type 19a
            br, g, idis, is_ = bits(w, 39, 39), bits(w, 38, 38), bits(w, 37, 35), bits(w, 34, 32)
            i = is_ + 8 * g; idr = (is_ ^ idis) + 8 * g; data = bits(w, 31, 0)
            if br:
                return Ins(('BITREV(I%d, 0x%X)' % (i, data)) if not idis else ('I%d = BITREV(I%d, 0x%X)' % (idr, i, data)))
            v = sx(data, 32)
            return Ins(('MODIFY(I%d, %d)' % (i, v)) if not idis else ('I%d = MODIFY(I%d, %d)' % (idr, i, v)))
        if sub == 0b10111:  # Type 20a
            f = [('PUSH LOOP', 39), ('POP LOOP', 38), ('PUSH STS', 37), ('POP STS', 36),
                 ('PUSH PCSTK', 35), ('POP PCSTK', 34), ('FLUSH CACHE', 33)]
            if bits(w, 32, 0): raise ValueError('t20')
            ops = [n for n, b in f if bits(w, b, b)]
            if not ops: raise ValueError('t20 empty')
            return Ins(', '.join(ops))
        if sub == 0b11000:  # Type 25a CJUMP
            k = bits(w, 39, 24)
            if k == 0x0400:
                return Ins('CJUMP 0x%X (DB)' % bits(w, 23, 0), 'call', bits(w, 23, 0), delayed=True)
            if k == 0x4400:
                rel = sx(bits(w, 23, 0), 24)
                return Ins('CJUMP (PC, %d) (DB)  ; -> 0x%X' % (rel, pc + rel), 'call', pc + rel, delayed=True)
            raise ValueError('t25')
        if sub == 0b11001 and not bits(w, 39, 0):
            return Ins('RFRAME')
        raise ValueError('unknown')
    except ValueError as e:
        return Ins('.word48 0x%012X  ; ?? (%s)' % (w, e), 'bad')


# ---------------------------------------------------------------- VISA (16/32/48-bit, short-word space)
SHORT = ['R{n} = R{n} + R{x}', 'R{n} = R{n} - R{x}', 'R{n} = PASS R{x}', 'COMP(R{n}, R{x})',
         'R{n} = NOT R{x}', 'R{n} = R{x} + 1', 'R{n} = R{x} - 1', 'R{n} = R{n} * R{x} (SSI)',
         'F{n} = F{n} + F{x}', 'F{n} = F{n} - F{x}', 'F{n} = FLOAT R{x}', 'COMP(F{n}, F{x})',
         'R{n} = R{n} AND R{x}', 'R{n} = R{n} OR R{x}', 'R{n} = R{n} XOR R{x}', 'F{n} = F{n} * F{x}']
MARK = 0b0111111   # bits 22-16 of a 32-bit ("b") instruction that has no compute field


def visa_len(p0, p1):
    """Instruction length in 16-bit parcels from its first two parcels (bits 47-32, 31-16)."""
    t4, t3 = p0 >> 12, p0 >> 13
    if t4 == 0b1100: return 1                       # 2c short compute
    if t4 == 0b1001:
        if (p0 >> 4) & 1: return 1                  # 3c
        k = (p0 >> 2) & 7
        if k in (0b010, 0b001): return 2            # 15b / 16b
        if k == 0: return 3                         # 16a (48-bit)
        return 0
    if t3 in (0b110, 0b111): return 0               # type 10 does not exist in VISA
    if t3 in (0b001, 0b010, 0b011):
        return 2 if (p1 & 0x7F) == MARK else 3
    if t3 in (0b100, 0b101): return 3
    sub = (p0 >> 8) & 31
    b39 = (p0 >> 7) & 1
    if sub == 0: return 1 if p0 & 1 else 3          # 21c/22c vs 21a/22a
    if sub == 1: return 2 if b39 else 3             # 2b vs 2a
    if sub in (0b01010, 0b01011): return 1 if b39 else 3
    if sub == 0b01111: return 2 if b39 else 3       # 17b vs 17a
    if sub in (0b00100, 0b01000, 0b01001): return 2 if (p1 & 0x7F) == MARK else 3
    if sub == 0b11001: return 1 if p0 == 0x1901 else 3
    return 3


def dis_visa(par, pc):
    """par: list/tuple of up to 3 parcels starting at pc. Returns (Ins, length)."""
    p0 = par[0]; p1 = par[1] if len(par) > 1 else 0; p2 = par[2] if len(par) > 2 else 0
    n = visa_len(p0, p1)
    if n == 0:
        return Ins('.parcel 0x%04X  ; ??' % p0, 'bad'), 1
    if n == 3:
        return dis((p0 << 32) | (p1 << 16) | p2, pc), 3
    if n == 1:
        t4 = p0 >> 12
        if t4 == 0b1100:
            op, rn, rx = (p0 >> 8) & 15, (p0 >> 4) & 15, p0 & 15
            return Ins(SHORT[op].format(n=rn, x=rx)), 1
        if t4 == 0b1001:
            i, m, d, r = (p0 >> 9) & 7, (p0 >> 6) & 7, (p0 >> 5) & 1, p0 & 15
            ma = 'DM(I%d, M%d)' % (i, m)
            return Ins(('%s = R%d' % (ma, r)) if d else ('R%d = %s' % (r, ma))), 1
        sub = (p0 >> 8) & 31
        if sub == 0:
            if p0 == 0x0001: return Ins('NOP'), 1
            if p0 == 0x0081: return Ins('IDLE'), 1
            if p0 == 0x0041: return Ins('EMUIDLE'), 1
            return Ins('.parcel 0x%04X  ; ?? (t21c)' % p0, 'bad'), 1
        if sub in (0b01010, 0b01011):
            j, cond, lr = (p0 >> 6) & 1, (p0 >> 1) & 31, p0 & 1
            name = 'RTS' if sub == 0b01010 else 'RTI'
            mods = [x for x, f in (('DB', j), ('LR', lr and sub == 0b01010)) if f]
            return Ins('%s%s%s' % (ifc(cond), name, (' (%s)' % ', '.join(mods)) if mods else ''),
                       'ret', None, ends=(cond == 31), delayed=bool(j)), 1
        if p0 == 0x1901: return Ins('RFRAME'), 1
    # n == 2
    w = (p0 << 32) | (p1 << 16)
    t4, t3 = p0 >> 12, p0 >> 13
    if t4 == 0b1001:
        if (p0 >> 2) & 7 == 0b010:  # 15b
            i, d, l, g = (p0 >> 9) & 7, (p0 >> 8) & 1, (p0 >> 7) & 1, (p0 >> 5) & 1
            ur, data = bits(w, 29, 23), sx(bits(w, 22, 16), 7)
            i += 8 * g
            ma = '%s(%d, I%d)' % ('PM' if g else 'DM', data, i)
            mv = ('%s = %s' % (ma, ureg(ur))) if d else ('%s = %s' % (ureg(ur), ma))
            return Ins(mv + (' (LW)' if l else '')), 2
        i, m, g = (p0 >> 9) & 7, (p0 >> 6) & 7, (p0 >> 5) & 1  # 16b
        i += 8 * g; m += 8 * g
        return Ins('%s = 0x%08X' % (mem(g, i, m, 1), sx(p1, 16) & 0xFFFFFFFF)), 2
    if t3 == 0 and ((p0 >> 8) & 31) == 1:  # 2b
        c = compute(bits(w, 38, 16))
        if c is None: return Ins('.parcels 0x%04X 0x%04X ; ?? (2b)' % (p0, p1), 'bad'), 2
        return Ins(c), 2
    if t3 == 0 and ((p0 >> 8) & 31) == 0b01111:  # 17b
        return Ins('%s = 0x%08X' % (ureg(bits(w, 38, 32)), sx(p1, 16) & 0xFFFFFFFF)), 2
    # 1b/3b/4b/5b/7b/9b: same as the 48-bit form with no compute field
    return dis(w & ~(0x7F << 16), pc), 2


def bitrev8(b):
    return int('{:08b}'.format(b)[::-1], 2)


REV = bytes(bitrev8(i) for i in range(256))


def words48(data, spi=False):
    if spi: data = data.translate(REV)
    return [int.from_bytes(data[i:i + 6], 'little') for i in range(0, len(data) - 5, 6)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('file')
    ap.add_argument('--offset', type=lambda s: int(s, 0), default=0)
    ap.add_argument('--count', type=lambda s: int(s, 0), default=None)
    ap.add_argument('--addr', type=lambda s: int(s, 0), default=0)
    ap.add_argument('--packing', choices=['raw', 'spi'], default='raw')
    a = ap.parse_args()
    d = open(a.file, 'rb').read()[a.offset:]
    if a.count: d = d[:a.count * 6]
    for k, w in enumerate(words48(d, a.packing == 'spi')):
        pc = a.addr + k
        print('%06X  %012X  %s' % (pc, w, dis(w, pc).text))


if __name__ == '__main__':
    main()
