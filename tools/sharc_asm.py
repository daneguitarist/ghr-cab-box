#!/usr/bin/env python3
"""
sharc_asm.py - assembler for Analog Devices SHARC (ADSP-2136x/2137x/214xx), 48-bit ISA and VISA (16/32/48-bit).

Written from scratch by GerbilHamster Records from ADI's public "SHARC Processor Programming Reference" (rev 2.4).
Not affiliated with Analog Devices. It accepts the syntax that sharc_dis.py prints (which follows ADI's manual),
case-insensitive, with free spacing. One instruction per call; a file assembler with labels is built on top.

  candidates(text, visa=False) -> [(word48, parcels), ...]  every valid encoding, shortest first
  assemble(text, visa=False)   -> (word48, parcels)          the first (shortest) one
For VISA, a 2-parcel result keeps its bits in 47..16 and a 1-parcel result in 47..32.
"""
import re, sys, os
sys.path.insert(0, os.path.dirname(__file__))
import sharc_dis as D


class AsmError(Exception):
    pass


# ------------------------------------------------------------------ text normalising
TOK = re.compile(r'<->|0X[0-9A-F]+|[A-Z_][A-Z0-9_]*|\d+|\S')


def canon(s):
    s = s.split(';')[0].split('//')[0].upper().strip()
    out, prev = '', False
    for t in TOK.findall(s):
        w = bool(re.match(r'[A-Z0-9_]', t))
        if out and w and prev: out += ' '
        out += t
        prev = w
    return out


NUM = r'-?(?:0X[0-9A-F]+|\d+)'


def num(t):
    t = t.strip()
    neg = t.startswith('-')
    v = int(t.lstrip('-'), 0) if not t.lstrip('-').startswith('0X') else int(t.lstrip('-')[2:], 16)
    return -v if neg else v


UREG = {}
for c in range(128):
    UREG.setdefault(D.ureg(c), c)
UREG.update({'ASTAT': UREG['ASTATX'], 'STKY': UREG['STKYX']})
for i in range(16):
    UREG['F%d' % i] = i                 # Fn is the same register as Rn
SREG = {n: i for i, n in enumerate(D.SREG)}
SREG.update({'ASTAT': SREG['ASTATX'], 'STKY': SREG['STKYX']})
CONDS = sorted(((n, i) for i, n in enumerate(D.COND) if i != 31), key=lambda x: -len(x[0]))
TERMS = {n: i for i, n in enumerate(D.TERM)}


def ureg(t):
    if t not in UREG: raise AsmError('not a register: %s' % t)
    return UREG[t]


def dreg(t):
    m = re.fullmatch(r'[RF](\d+)', t)
    if not m or int(m.group(1)) > 15: raise AsmError('not a data register: %s' % t)
    return int(m.group(1))


def ireg(t):
    m = re.fullmatch(r'I(\d+)', t)
    if not m or int(m.group(1)) > 15: raise AsmError('not an I register: %s' % t)
    return int(m.group(1))


def mreg(t):
    m = re.fullmatch(r'M(\d+)', t)
    if not m or int(m.group(1)) > 15: raise AsmError('not an M register: %s' % t)
    return int(m.group(1))


def split_top(s):
    parts, depth, cur = [], 0, ''
    for ch in s:
        if ch == '(': depth += 1
        elif ch == ')': depth -= 1
        if ch == ',' and depth == 0:
            parts.append(cur); cur = ''
        else:
            cur += ch
    parts.append(cur)
    return [p for p in parts if p != '']


# ------------------------------------------------------------------ compute patterns
def pattern(tpl, kinds):
    """template with {name} placeholders -> compiled regex on canonical text.
    kinds: name -> 'r' (register number) or 'i' (immediate) or 'bl' (bit:len)."""
    names = re.findall(r'\{(\w+)\}', tpl)
    mark = {n: 'QZ%dQZ' % k for k, n in enumerate(dict.fromkeys(names))}
    t = canon(re.sub(r'\{(\w+)\}', lambda m: mark[m.group(1)], tpl))
    rx, seen = re.escape(t), set()
    for n, mk in mark.items():
        if kinds.get(n) in ('i', 'bl'):
            rx = rx.replace(re.escape(' ' + mk), r'\ ?' + re.escape(mk))
        def rep(_m, n=n):
            if n in seen: return '(?P=%s)' % n
            seen.add(n)
            k = kinds.get(n, 'r')
            return {'r': r'(?P<%s>\d+)' % n, 'i': r'(?P<%s>%s)' % (n, NUM), 'bl': r'(?P<%s>\d+:\d+)' % n}[k]
        rx = re.sub(re.escape(mk), rep, rx)
    return re.compile('^' + rx + '$')


COMPUTE = []    # (regex, fn(groupdict) -> 23-bit)
SHIFTIMM = []   # (regex, fn(gd) -> (c23, dataex))
SHORTC = []     # (regex, fn) for VISA type 2c


def _r(gd, k, lo=0, hi=15):
    v = int(gd.get(k, 0) or 0)
    if not lo <= v <= hi: raise AsmError('register out of range')
    return v


def _build():
    for table in (D.ALU_FIX, D.ALU_FLT):
        for op, t in table.items():
            COMPUTE.append((pattern(t, {}), lambda g, op=op: (op << 12) | (_r(g, 'n') << 8) | (_r(g, 'x') << 4) | _r(g, 'y')))
    seen = set()
    for op in range(256):
        t = D.mul_single(op, '{n}', '{x}', '{y}')
        if t and t not in seen:
            seen.add(t)
            COMPUTE.append((pattern(t, {}), lambda g, op=op: (1 << 20) | (op << 12) | (_r(g, 'n') << 8) | (_r(g, 'x') << 4) | _r(g, 'y')))
    for op, (t, kind) in D.SHIFT.items():
        reg = t.format(n='{n}', x='{x}', Y='R{y}', X='R{x}')
        COMPUTE.append((pattern(reg, {}), lambda g, op=op: (2 << 20) | (op << 12) | (_r(g, 'n') << 8) | (_r(g, 'x') << 4) | _r(g, 'y')))
        if kind:
            imm = t.format(n='{n}', x='{x}', Y='{Y}', X='{Y}')
            SHIFTIMM.append((pattern(imm, {'Y': 'bl' if kind == 'bl' else 'i'}), lambda g, op=op, kind=kind: _shimm(op, kind, g)))
    for op, name in D.MR.items():
        COMPUTE.append((pattern('%s = R{n}' % name, {}), lambda g, op=op: (0b100000 << 17) | (1 << 16) | (op << 12) | (_r(g, 'n') << 8)))
        COMPUTE.append((pattern('R{n} = %s' % name, {}), lambda g, op=op: (0b100000 << 17) | (op << 12) | (_r(g, 'n') << 8)))
    COMPUTE.append((pattern('R{n} = R{x} + R{y}, R{s} = R{x} - R{y}', {}),
                    lambda g: ((0x70 | _r(g, 's')) << 12) | (_r(g, 'n') << 8) | (_r(g, 'x') << 4) | _r(g, 'y')))
    COMPUTE.append((pattern('F{n} = F{x} + F{y}, F{s} = F{x} - F{y}', {}),
                    lambda g: ((0xF0 | _r(g, 's')) << 12) | (_r(g, 'n') << 8) | (_r(g, 'x') << 4) | _r(g, 'y')))

    def mf(g):
        return ((_r(g, 'm') << 12) | (_r(g, 'a') << 8) | (_r(g, 'xm', 0, 3) << 6) | ((_r(g, 'ym', 4, 7) - 4) << 4)
                | ((_r(g, 'xa', 8, 11) - 8) << 2) | (_r(g, 'ya', 12, 15) - 12))
    alu = ['R{a} = R{xa} + R{ya}', 'R{a} = R{xa} - R{ya}', 'R{a} = (R{xa} + R{ya})/2']
    for op6 in range(0x18):
        mul = D.MULALU_MUL.get(op6 >> 2)
        if mul and (op6 & 3) < 3:
            COMPUTE.append((pattern(mul + ', ' + alu[op6 & 3], {}), lambda g, op6=op6: (1 << 22) | (op6 << 16) | mf(g)))
    for k, a in enumerate(D.MULALU_FALU):
        COMPUTE.append((pattern('F{m} = F{xm} * F{ym}, ' + a, {}), lambda g, op6=0x18 + k: (1 << 22) | (op6 << 16) | mf(g)))
    COMPUTE.append((pattern('R{m} = R{xm} * R{ym} (SSFR), R{a} = R{xa} + R{ya}, R{s} = R{xa} - R{ya}', {}),
                    lambda g: (1 << 22) | (1 << 21) | (_r(g, 's') << 16) | mf(g)))
    COMPUTE.append((pattern('F{m} = F{xm} * F{ym}, F{a} = F{xa} + F{ya}, F{s} = F{xa} - F{ya}', {}),
                    lambda g: (1 << 22) | (3 << 20) | (_r(g, 's') << 16) | mf(g)))
    for op, t in enumerate(D.SHORT):
        SHORTC.append((pattern(t, {}), lambda g, op=op: (op << 8) | (_r(g, 'n') << 4) | _r(g, 'x')))


def _shimm(op, kind, g):
    y = g['Y']
    if kind == 'bl':
        b, l = (int(v) for v in y.split(':'))
        if b > 63 or l > 63: raise AsmError('bit:len out of range')
        v12 = (l << 6) | b
    else:
        v = num(y)
        if kind == 's8':
            if not -2048 <= v <= 2047: raise AsmError('shift out of range')
            v12 = v & 0xFFF
        elif kind == 'u8':
            if not 0 <= v <= 255: raise AsmError('bit number out of range')
            v12 = v
        elif kind == 'u7':
            if not 0 <= v <= 127: raise AsmError('data7 out of range')
            v12 = v
        else:
            if not 0 <= v <= 4095: raise AsmError('bitlen12 out of range')
            v12 = v
    c = ((op >> 2) << 16) | ((v12 & 255) << 8) | (_r(g, 'n') << 4) | _r(g, 'x')
    return c, v12 >> 8


_build()


def enc_compute(text):
    """canonical compute text ('' = none) -> 23-bit field, or None if it isn't a compute."""
    if text == '': return 0
    for rx, fn in COMPUTE:
        m = rx.match(text)
        if m:
            try: return fn(m.groupdict())
            except AsmError: continue
    return None


def enc_shiftimm(text):
    for rx, fn in SHIFTIMM:
        m = rx.match(text)
        if m:
            try: return fn(m.groupdict())
            except AsmError: continue
    return None


def enc_short(text):
    for rx, fn in SHORTC:
        m = rx.match(text)
        if m:
            try: return fn(m.groupdict())
            except AsmError: continue
    return None


# ------------------------------------------------------------------ data moves
MEM = re.compile(r'^(DM|PM)\((.+)\)$')


def parse_mem(t):
    """'DM(I0,M1)' -> dict(space, mode, ...) ; mode IM (I,M post) / MI (pre) / IN (I,imm post) / NI (imm,I pre) / A (abs)"""
    m = MEM.match(t)
    if not m: return None
    g = 1 if m.group(1) == 'PM' else 0
    args = split_top(m.group(2))
    if len(args) == 1:
        return dict(g=g, mode='A', addr=num(args[0]))
    if len(args) != 2: raise AsmError('bad address %s' % t)
    a, b = args
    if re.fullmatch(r'I\d+', a) and re.fullmatch(r'M\d+', b): return dict(g=g, mode='IM', i=ireg(a), m=mreg(b))
    if re.fullmatch(r'M\d+', a) and re.fullmatch(r'I\d+', b): return dict(g=g, mode='MI', i=ireg(b), m=mreg(a))
    if re.fullmatch(r'I\d+', a): return dict(g=g, mode='IN', i=ireg(a), n=num(b))
    if re.fullmatch(r'I\d+', b): return dict(g=g, mode='NI', i=ireg(b), n=num(a))
    raise AsmError('bad address %s' % t)


def parse_move(p):
    """one comma-part -> a move dict, or None if it is not a data move."""
    lw = False
    if p.endswith('(LW)'):
        lw, p = True, p[:-4]
    if '<->' in p:
        a, b = p.split('<->')
        sm = re.fullmatch(r'S(\d+)', b)
        if not sm: raise AsmError('swap needs Rn <-> Sn')
        return dict(k='swap', r=dreg(a), s=int(sm.group(1)))
    if '=' not in p: return None
    lhs, rhs = p.split('=', 1)
    ml, mr = MEM.match(lhs), MEM.match(rhs)
    if ml:
        a = parse_mem(lhs)
        if re.fullmatch(NUM, rhs): return dict(k='imm2mem', mem=a, v=num(rhs))
        return dict(k='mem', d=1, mem=a, reg=rhs, lw=lw)
    if mr:
        return dict(k='mem', d=0, mem=parse_mem(rhs), reg=lhs, lw=lw)
    if lhs in UREG and re.fullmatch(NUM, rhs): return dict(k='uimm', reg=lhs, v=num(rhs))
    if lhs in UREG and rhs in UREG and not lw: return dict(k='uu', dst=lhs, src=rhs)
    mm = re.fullmatch(r'(?:(I\d+)=)?(MODIFY|BITREV)\((I\d+),(.+)\)', p)
    if mm: return None
    return None


MOD = re.compile(r'^(?:(I\d+)=)?(MODIFY|BITREV)\((I\d+),(.+)\)$')


# ------------------------------------------------------------------ instruction encoder
def b(v, lo):
    return v << lo


def u32(v):
    if not -(1 << 31) <= v < (1 << 32): raise AsmError('value does not fit 32 bits')
    return v & 0xFFFFFFFF


def fits_s(v, n):
    return -(1 << (n - 1)) <= v < (1 << (n - 1))


MARK = 0b0111111 << 16


def candidates(text, visa=False):
    s = canon(text)
    if not s: raise AsmError('empty')
    out = []

    def add(w, n=3):
        out.append((w, n))

    # ---- no-operand singles
    if s == 'NOP':
        if visa: add(0x0001 << 32, 1)
        add(0); return out
    if s == 'IDLE':
        if visa: add(0x0081 << 32, 1)
        add(b(1, 39)); return out
    if s == 'EMUIDLE':
        if visa: add(0x0041 << 32, 1)
        add(b(1, 38)); return out
    if s == 'RFRAME':
        if visa: add(0x1901 << 32, 1)
        add(b(0b11001, 40)); return out
    m = re.fullmatch(r'BIT (SET|CLR|TGL|TST|XOR) (\w+) (%s)' % NUM, s)
    if m:
        bop = {'SET': 0, 'CLR': 1, 'TGL': 2, 'TST': 4, 'XOR': 5}[m.group(1)]
        if m.group(2) not in SREG: raise AsmError('not a system register')
        add(b(0b10100, 40) | b(bop, 37) | b(SREG[m.group(2)], 32) | u32(num(m.group(3)))); return out
    if re.fullmatch(r'((PUSH|POP) (LOOP|STS|PCSTK)|FLUSH CACHE)(,((PUSH|POP) (LOOP|STS|PCSTK)|FLUSH CACHE))*', s):
        bitn = {'PUSH LOOP': 39, 'POP LOOP': 38, 'PUSH STS': 37, 'POP STS': 36, 'PUSH PCSTK': 35, 'POP PCSTK': 34, 'FLUSH CACHE': 33}
        w = b(0b10111, 40)
        for p in s.split(','): w |= b(1, bitn[p])
        add(w); return out
    m = re.fullmatch(r'CJUMP (?:(%s)|\(PC,(%s)\))\(DB\)' % (NUM, NUM), s)
    if m:
        if m.group(1) is not None: add(b(0x18, 40) | b(0x0400, 24) | (num(m.group(1)) & 0xFFFFFF))
        else: add(b(0x18, 40) | b(0x4400, 24) | (num(m.group(2)) & 0xFFFFFF))
        return out
    m = re.fullmatch(r'LCNTR=(.+),DO\(PC,(%s)\)UNTIL LCE' % NUM, s)
    if m:
        rel = num(m.group(2))
        if not fits_s(rel, 24): raise AsmError('loop too far')
        if re.fullmatch(NUM, m.group(1)):
            v = num(m.group(1))
            if not 0 <= v <= 0xFFFF: raise AsmError('LCNTR immediate is 16 bits')
            add(b(0b01100, 40) | b(v, 24) | (rel & 0xFFFFFF))
        else:
            add(b(0b01101, 40) | b(ureg(m.group(1)), 32) | (rel & 0xFFFFFF))
        return out
    m = re.fullmatch(r'DO\(PC,(%s)\)UNTIL (.+)' % NUM, s)
    if m:
        if m.group(2) not in TERMS: raise AsmError('bad termination')
        add(b(0b01110, 40) | b(TERMS[m.group(2)], 33) | (num(m.group(1)) & 0xFFFFFF)); return out

    # ---- condition prefix
    cond = 31
    if s.startswith('IF '):
        r = s[3:]
        for n, i in CONDS:
            if r.startswith(n + ' '):
                cond, s = i, r[len(n) + 1:]
                break
        else:
            raise AsmError('unknown condition')
    parts = split_top(s)

    # ---- program flow
    head = parts[0]
    m = re.fullmatch(r'(JUMP|CALL)(?: (%s)|\((M\d+),(I\d+)\)|\(PC,(%s)\))(?:\(([A-Z,]+)\))?' % (NUM, NUM), head)
    if m:
        bb = 1 if m.group(1) == 'CALL' else 0
        mods = set((m.group(6) or '').split(',')) - {''}
        if mods - {'DB', 'LA', 'CI'}: raise AsmError('bad branch modifier')
        j, a, ci = int('DB' in mods), int('LA' in mods), int('CI' in mods)
        rest, els = parts[1:], 0
        if rest and rest[0].startswith('ELSE '):
            els, rest = 1, [rest[0][5:]] + rest[1:]
        # type 10: IF cond JUMP ..., ELSE [compute,] DM move
        mv = parse_move(rest[-1]) if rest else None
        if mv and mv['k'] == 'mem':
            if not els or bb or mods or cond == 31: raise AsmError('type 10 needs IF cond JUMP ..., ELSE')
            mm = mv['mem']
            if mm['g'] or mm['mode'] != 'IM' or mm['i'] > 7 or mm['m'] > 7 or mv['lw']: raise AsmError('type 10 move is DM(Ia,Mb)')
            c = enc_compute(','.join(rest[:-1]))
            if c is None: raise AsmError('bad compute')
            r = dreg(mv['reg'])
            w = b(mv['d'], 44) | b(mm['i'], 41) | b(mm['m'], 38) | b(cond, 33) | b(r, 23) | c
            if m.group(3):
                pmm, pmi = mreg(m.group(3)), ireg(m.group(4))
                if pmi < 8 or pmm < 8: raise AsmError('type 10 jump uses DAG2')
                w |= b(0b110, 45) | b(pmi & 7, 30) | b(pmm & 7, 27)
            elif m.group(5) is not None:
                rel = num(m.group(5))
                if not fits_s(rel, 6): raise AsmError('reladdr6 out of range')
                w |= b(0b111, 45) | b(rel & 63, 27)
            else:
                raise AsmError('type 10 has no absolute form')
            if not visa: add(w)
            return out
        c = enc_compute(','.join(rest))
        if c is None: raise AsmError('bad compute: %s' % ','.join(rest))
        if m.group(2) is not None:  # absolute: type 8
            if c or els: raise AsmError('absolute JUMP/CALL takes no compute')
            add(b(0b00110, 40) | b(bb, 39) | b(a, 38) | b(cond, 33) | b(j, 26) | b(ci, 24) | (num(m.group(2)) & 0xFFFFFF))
            return out
        base = b(bb, 39) | b(a, 38) | b(cond, 33) | b(j, 26) | b(els, 25) | b(ci, 24)
        if m.group(3):  # indirect: type 9
            pmm, pmi = mreg(m.group(3)), ireg(m.group(4))
            if pmi < 8 or pmm < 8: raise AsmError('indirect jump uses DAG2 (M8-15, I8-15)')
            w = b(0b01000, 40) | base | b(pmi & 7, 30) | b(pmm & 7, 27)
            if visa and not c and not els: add(w | MARK, 2)
            add(w | c)
            return out
        rel = num(m.group(5))
        if not c and not els and fits_s(rel, 24):
            add(b(0b00111, 40) | b(bb, 39) | b(a, 38) | b(cond, 33) | b(j, 26) | b(ci, 24) | (rel & 0xFFFFFF))
        if fits_s(rel, 6):
            w = b(0b01001, 40) | base | b(rel & 63, 27)
            if visa and not c and not els: add(w | MARK, 2)
            add(w | c)
        if not out: raise AsmError('relative branch out of range')
        return out
    m = re.fullmatch(r'(RTS|RTI)(?:\(([A-Z,]+)\))?', head)
    if m:
        rti = int(m.group(1) == 'RTI')
        mods = set((m.group(2) or '').split(',')) - {''}
        if mods - {'DB', 'LR'} or (rti and 'LR' in mods): raise AsmError('bad return modifier')
        j, lr = int('DB' in mods), int('LR' in mods)
        rest, els = parts[1:], 0
        if rest and rest[0].startswith('ELSE '):
            els, rest = 1, [rest[0][5:]] + rest[1:]
        c = enc_compute(','.join(rest))
        if c is None: raise AsmError('bad compute')
        if visa and not c and not els:
            add(b((0b01010 | rti) << 8 | 1 << 7 | j << 6 | cond << 1 | lr, 32), 1)
        add(b(0b01010 | rti, 40) | b(cond, 33) | b(j, 26) | b(els, 25) | b(lr, 24) | c)
        return out

    # ---- everything else: optional compute parts + at most two move/modify parts
    moves, comp = [], []
    for p in parts:
        mv = parse_move(p)
        md = MOD.match(p)
        if mv: moves.append(mv)
        elif md: moves.append(dict(k='mod', dst=md.group(1), op=md.group(2), i=ireg(md.group(3)), arg=md.group(4)))
        else: comp.append(p)
    ctext = ','.join(comp)

    if not moves:
        c = enc_compute(ctext)
        if c is not None:
            if c == 0: raise AsmError('nothing to do')
            if visa and cond == 31:
                sc = enc_short(ctext)
                if sc is not None: add(b(0b1100, 44) | b(sc, 32), 1)
                add(b(0b00001, 40) | b(1, 39) | b(c, 16), 2)
            add(b(0b00001, 40) | b(cond, 33) | c)
            return out
        si = enc_shiftimm(ctext)
        if si is not None:
            c, dx = si
            add(b(0b00010, 40) | b(cond, 33) | b(dx, 27) | c)
            return out
        raise AsmError('not understood: %s' % ctext)

    if len(moves) == 2:  # type 1: dual DM + PM
        if cond != 31: raise AsmError('dual memory moves cannot be conditional')
        dm = [x for x in moves if x['k'] == 'mem' and x['mem']['g'] == 0]
        pm = [x for x in moves if x['k'] == 'mem' and x['mem']['g'] == 1]
        if len(dm) != 1 or len(pm) != 1: raise AsmError('need one DM and one PM move')
        dm, pm = dm[0], pm[0]
        for x, lo in ((dm, 0), (pm, 8)):
            if x['mem']['mode'] != 'IM' or x['lw'] or not lo <= x['mem']['i'] < lo + 8 or not lo <= x['mem']['m'] < lo + 8:
                raise AsmError('dual moves are DM(I0-7,M0-7) and PM(I8-15,M8-15)')
        c = enc_compute(ctext)
        if c is None: raise AsmError('bad compute')
        w = (b(0b001, 45) | b(dm['d'], 44) | b(dm['mem']['i'], 41) | b(dm['mem']['m'], 38) | b(pm['d'], 37)
             | b(dreg(dm['reg']), 33) | b(pm['mem']['i'] - 8, 30) | b(pm['mem']['m'] - 8, 27) | b(dreg(pm['reg']), 23))
        if visa and not c: add(w | MARK, 2)
        add(w | c)
        return out
    if len(moves) != 1: raise AsmError('too many moves')
    mv = moves[0]
    k = mv['k']

    if k == 'mem':
        mm = mv['mem']
        g, d, lw = mm['g'], mv['d'], int(mv['lw'])
        if mm['mode'] == 'A':  # type 14
            if cond != 31 or ctext: raise AsmError('DM(addr) move takes no condition/compute')
            add(b(0b100, 42) | b(g, 41) | b(d, 40) | b(lw, 39) | b(ureg(mv['reg']), 32) | u32(mm['addr']))
            return out
        if mm['mode'] in ('IM', 'MI'):
            i, mr = mm['i'], mm['m']
            if (i >> 3) != g or (mr >> 3) != g: raise AsmError('DM uses I0-7/M0-7, PM uses I8-15/M8-15')
            post = int(mm['mode'] == 'IM')
            si = enc_shiftimm(ctext) if ctext else None
            c = enc_compute(ctext)
            if c is not None:
                r = ureg(mv['reg'])
                if visa and not ctext and cond == 31 and g == 0 and post and not lw and r < 16:
                    add(b(0b1001, 44) | b(i, 41) | b(mr, 38) | b(d, 37) | b(1, 36) | b(r, 32), 1)  # 3c
                w = (b(0b010, 45) | b(post, 44) | b(i & 7, 41) | b(mr & 7, 38) | b(cond, 33) | b(g, 32) | b(d, 31)
                     | b(lw, 30) | b(r, 23))
                if visa and not c: add(w | MARK, 2)
                add(w | c)
                return out
            if si is not None and post and not lw:  # type 6 with move
                c6, dx = si
                add(b(0b100, 45) | b(i & 7, 41) | b(mr & 7, 38) | b(cond, 33) | b(g, 32) | b(d, 31) | b(dx, 27)
                    | b(dreg(mv['reg']), 23) | c6)
                return out
            raise AsmError('bad compute: %s' % ctext)
        if mm['mode'] in ('IN', 'NI'):
            i, n = mm['i'], mm['n']
            if (i >> 3) != g: raise AsmError('DM uses I0-7, PM uses I8-15')
            post = int(mm['mode'] == 'IN')
            c = enc_compute(ctext)
            if c is None: raise AsmError('bad compute')
            isd = re.fullmatch(r'[RF]\d+', mv['reg']) is not None
            t15 = not post and cond == 31 and not ctext
            if t15 and visa and fits_s(n, 7):  # type 15b
                r = ureg(mv['reg'])
                p0 = (0b1001 << 12) | ((i & 7) << 9) | (d << 8) | (lw << 7) | (g << 5) | (0b010 << 2)
                add(b(p0, 32) | b((r << 7) | (n & 127), 16), 2)
            w4 = None
            if isd and fits_s(n, 6) and not lw:  # type 4
                w4 = (b(0b011, 45) | b(i & 7, 41) | b(g, 40) | b(d, 39) | b(post, 38) | b(cond, 33) | b(n & 63, 27)
                      | b(dreg(mv['reg']), 23))
                if visa and not c: add(w4 | MARK, 2)
            if t15:  # type 15a
                add(b(0b101, 45) | b(g, 44) | b(i & 7, 41) | b(d, 40) | b(lw, 39) | b(ureg(mv['reg']), 32) | u32(n))
            if w4 is not None: add(w4 | c)
            if not out: raise AsmError('no encoding for this move')
            return out
    if k == 'imm2mem':  # type 16
        mm = mv['mem']
        if cond != 31 or ctext or mm['mode'] != 'IM': raise AsmError('DM(I,M) = data needs post-modify, no cond/compute')
        g, i, mr = mm['g'], mm['i'], mm['m']
        if (i >> 3) != g or (mr >> 3) != g: raise AsmError('DAG mismatch')
        v = u32(mv['v'])
        sv = D.sx(v, 32)
        if visa and fits_s(sv, 16):
            p0 = (0b1001 << 12) | ((i & 7) << 9) | ((mr & 7) << 6) | (g << 5) | (0b001 << 2)
            add(b(p0, 32) | b(sv & 0xFFFF, 16), 2)
        add(b(0b1001, 44) | b(i & 7, 41) | b(mr & 7, 38) | b(g, 37) | v)
        return out
    if k == 'uimm':  # type 17
        if cond != 31 or ctext: raise AsmError('ureg = data takes no cond/compute')
        r = ureg(mv['reg']); v = u32(mv['v']); sv = D.sx(v, 32)
        if visa and fits_s(sv, 16):
            add(b(0b01111, 40) | b(1, 39) | b(r, 32) | b(sv & 0xFFFF, 16), 2)
        add(b(0b01111, 40) | b(r, 32) | v)
        return out
    if k in ('uu', 'swap'):  # type 5
        c = enc_compute(ctext)
        if c is None: raise AsmError('bad compute')
        if k == 'uu':
            src, dst = ureg(mv['src']), ureg(mv['dst'])
            w = b(0b011, 45) | b(1, 44) | b(src >> 2, 38) | b(cond, 33) | b(src & 3, 31) | b(dst, 23)
        else:
            w = b(0b011, 45) | b(1, 44) | b(1, 43) | b(mv['s'], 38) | b(cond, 33) | b(mv['r'], 23)
        if visa and not c: add(w | MARK, 2)
        add(w | c)
        return out
    if k == 'mod':
        i = mv['i']; g = i >> 3
        dst = ireg(mv['dst']) if mv['dst'] else i
        if dst >> 3 != g: raise AsmError('destination I must be in the same DAG')
        idis = (dst ^ i) & 7
        if re.fullmatch(r'M\d+', mv['arg']):  # type 7
            if mv['op'] != 'MODIFY': raise AsmError('BITREV takes an immediate')
            mr = mreg(mv['arg'])
            if mr >> 3 != g: raise AsmError('DAG mismatch')
            c = enc_compute(ctext)
            if c is None: raise AsmError('bad compute')
            w = b(0b00100, 40) | b(g, 38) | b(cond, 33) | b(i & 7, 30) | b(mr & 7, 27) | b(idis, 24)
            if visa and not c: add(w | MARK, 2)
            add(w | c)
            return out
        if cond != 31 or ctext: raise AsmError('MODIFY with data takes no cond/compute')
        add(b(0b10110, 40) | b(int(mv['op'] == 'BITREV'), 39) | b(g, 38) | b(idis, 35) | b(i & 7, 32) | u32(num(mv['arg'])))
        return out
    raise AsmError('not understood')


def assemble(text, visa=False):
    """The preferred encoding: the shortest, except that branches use the 24-bit form like ADI's tools.
    A leading [16], [32] or [48] forces that size (VISA), e.g. '[48] NOP'."""
    m = re.match(r'^\s*\[(16|32|48)\]\s*', text)
    c = candidates(text[m.end():] if m else text, visa)
    if m:
        want = int(m.group(1)) // 16
        c = [x for x in c if x[1] == want]
        if not c: raise AsmError('no %s-bit form of this instruction' % m.group(1))
    return c[0]


if __name__ == '__main__':
    for line in sys.stdin:
        line = line.rstrip('\n')
        if not line.strip(): continue
        try:
            w, n = assemble(line, visa='--visa' in sys.argv)
            print('%012X/%d  %s' % (w, n, line))
        except AsmError as e:
            print('ERROR %s: %s' % (e, line))
