"""Run GHR WOBBLE's SHARC code in a small interpreter and compare it with a plain Python version.

The code is assembled, then each instruction is disassembled back (so what runs is what's in the binary) and
interpreted: just the instruction forms this routine uses, with SHARC semantics (32-bit registers that are
also floats, AZ/AN flags, IF conditions, DM direct / indexed, LSHIFT, FLOAT/TRUNC, CALL/RTS).
"""
import math
import re
import struct
import sys

import numpy as np

sys.path.insert(0, __import__('os').path.dirname(__import__('os').path.abspath(__file__)))
import sharc_dis as D
import ghr_dsp as G

f32 = lambda i: struct.unpack('<f', struct.pack('<I', i & 0xFFFFFFFF))[0]
i32 = lambda f: struct.unpack('<I', struct.pack('<f', float(np.float32(f))))[0]
s32 = lambda i: i - (1 << 32) if i & 0x80000000 else i


class SH:
    def __init__(self, code):
        self.code = {}
        for pc, t, w, n in code:
            par = [(w >> (32 - 16 * k)) & 0xFFFF for k in range(n)] + [0, 0]
            ins, m = D.dis_visa(par[:3], pc)
            assert m == n, (hex(pc), t, ins.text)
            self.code[pc] = (ins.text, n)
        self.R = [0] * 16; self.I4 = 0; self.mem = {}; self.AZ = self.AN = 0

    def rd(self, a): return self.mem.get(a, 0)

    def flags(self, v, f=False):
        if f: self.AZ, self.AN = int(v == 0), int(v < 0)
        else: v = s32(v & 0xFFFFFFFF); self.AZ, self.AN = int(v == 0), int(v < 0)

    def cond(self, c):
        return {'EQ': self.AZ, 'NE': not self.AZ, 'LT': self.AN and not self.AZ, 'LE': self.AN or self.AZ,
                'GT': not (self.AN or self.AZ), 'GE': (not self.AN) or self.AZ}[c]

    def run(self, pc, steps=10000):
        for _ in range(steps):
            t, n = self.code[pc]; nxt = pc + n
            m = re.match(r'IF (\w+) (.*)', t)
            if m:
                if not self.cond(m.group(1)):
                    pc = nxt; continue
                t = m.group(2)
            r = self.exe(t)
            if r == 'RTS': return
            pc = r if isinstance(r, int) else nxt
        raise RuntimeError('ran away')

    def exe(self, t):
        R = self.R; F = lambda k: f32(R[k])
        def setf(k, v): R[k] = i32(v); self.flags(np.float32(v), True)
        def seti(k, v, fl=True):
            R[k] = v & 0xFFFFFFFF
            if fl: self.flags(R[k])
        n = lambda s: int(s, 0)
        if t == 'RTS': return 'RTS'
        if m := re.fullmatch(r'JUMP (0x[0-9A-F]+)', t): return n(m.group(1))
        if m := re.fullmatch(r'DM\((0x[0-9A-F]+)\) = ([RI])(\d+)', t):
            self.mem[n(m.group(1))] = R[int(m.group(3))] if m.group(2) == 'R' else self.I4; return
        if m := re.fullmatch(r'([RI])(\d+) = DM\((0x[0-9A-F]+)\)', t):
            v = self.rd(n(m.group(3)))
            if m.group(1) == 'R': R[int(m.group(2))] = v
            else: self.I4 = v
            return
        if m := re.fullmatch(r'R(\d+) = DM\((M5|-?\d+|-?0x[0-9A-F]+), I4\)', t):
            R[int(m.group(1))] = self.rd(self.I4 + (0 if m.group(2) == 'M5' else int(m.group(2), 0))); return
        if m := re.fullmatch(r'DM\((-?\d+|-?0x[0-9A-F]+), I4\) = R(\d+)', t):
            self.mem[self.I4 + int(m.group(1), 0)] = R[int(m.group(2))]; return
        if m := re.fullmatch(r'F(\d+) = (MAX|MIN)\(F(\d+), F(\d+)\)', t):
            a, b = F(int(m.group(3))), F(int(m.group(4)))
            setf(int(m.group(1)), max(a, b) if m.group(2) == 'MAX' else min(a, b)); return
        if m := re.fullmatch(r'DM\(M5, I4\) = R(\d+)', t): self.mem[self.I4] = R[int(m.group(1))]; return
        if m := re.fullmatch(r'I4 = R(\d+)', t): self.I4 = R[int(m.group(1))]; return
        if m := re.fullmatch(r'I4 = (0x[0-9A-F]+)', t): self.I4 = int(m.group(1), 16); return
        if m := re.fullmatch(r'R(\d+) = DM\(I4, M6\)', t): R[int(m.group(1))] = self.rd(self.I4); self.I4 += 1; return
        if m := re.fullmatch(r'DM\(I4, M6\) = R(\d+)', t): self.mem[self.I4] = R[int(m.group(1))]; self.I4 += 1; return
        if m := re.fullmatch(r'R(\d+) = M5', t): R[int(m.group(1))] = 0; return
        if m := re.fullmatch(r'R(\d+) = (-?0x[0-9A-F]+|-?\d+)', t): R[int(m.group(1))] = n(m.group(2)) & 0xFFFFFFFF; return
        if m := re.fullmatch(r'R(\d+) = R(\d+)', t): R[int(m.group(1))] = R[int(m.group(2))]; return
        if m := re.fullmatch(r'COMPU\(R(\d+), R(\d+)\)', t):
            a, b = R[int(m.group(1))], R[int(m.group(2))]; self.AZ, self.AN = int(a == b), int(a < b); return
        if m := re.fullmatch(r'COMP\(R(\d+), R(\d+)\)', t):
            a, b = s32(R[int(m.group(1))]), s32(R[int(m.group(2))]); self.AZ, self.AN = int(a == b), int(a < b); return
        if m := re.fullmatch(r'COMP\(F(\d+), F(\d+)\)', t):
            a, b = F(int(m.group(1))), F(int(m.group(2))); self.AZ, self.AN = int(a == b), int(a < b); return
        if m := re.fullmatch(r'R(\d+) = PASS R(\d+)', t): seti(int(m.group(1)), R[int(m.group(2))]); return
        if m := re.fullmatch(r'R(\d+) = LSHIFT R(\d+) BY (-?\d+)', t):
            v, s = R[int(m.group(2))], int(m.group(3)); seti(int(m.group(1)), (v << s) if s >= 0 else (v >> -s)); return
        if m := re.fullmatch(r'R(\d+) = R(\d+) (XOR|AND|\+|-) R(\d+)', t):
            a, b = R[int(m.group(2))], R[int(m.group(4))]
            seti(int(m.group(1)), {'XOR': a ^ b, 'AND': a & b, '+': a + b, '-': a - b}[m.group(3)]); return
        if m := re.fullmatch(r'R(\d+) = R(\d+) (\+|-) 1', t):
            a = R[int(m.group(2))]; seti(int(m.group(1)), a + 1 if m.group(3) == '+' else a - 1); return
        if m := re.fullmatch(r'F(\d+) = F(\d+) (\+|-|\*) F(\d+)', t):
            a, b = np.float32(F(int(m.group(2)))), np.float32(F(int(m.group(4))))
            setf(int(m.group(1)), {'+': a + b, '-': a - b, '*': a * b}[m.group(3)]); return
        if m := re.fullmatch(r'F(\d+) = PASS F(\d+)', t): setf(int(m.group(1)), F(int(m.group(2)))); return
        if m := re.fullmatch(r'F(\d+) = ABS F(\d+)', t): setf(int(m.group(1)), abs(F(int(m.group(2))))); return
        if m := re.fullmatch(r'F(\d+) = FLOAT R(\d+) BY R(\d+)', t):
            setf(int(m.group(1)), s32(R[int(m.group(2))]) * 2.0 ** s32(R[int(m.group(3))])); return
        if m := re.fullmatch(r'F(\d+) = FLOAT R(\d+)', t): setf(int(m.group(1)), s32(R[int(m.group(2))])); return
        if m := re.fullmatch(r'R(\d+) = TRUNC F(\d+)', t): seti(int(m.group(1)), int(math.trunc(F(int(m.group(2)))))); return
        raise NotImplementedError(t)


def reference(x, cab_seq, tbl, ir1s, debug=False, ir1s_mem=None, incount=None):
    """The same algorithm in plain Python (float32 where it matters). incount: JOYO's input counter per call."""
    ir1s_mem = ir1s_mem or ir1s
    f = np.float32
    st = dict(w=0, rng=0, gain=f(0), hold=0, dcur=f(0), ctl=0, gt=f(0), gc=f(0), mix=f(0), mixt=f(0),
              cnt=[0, 0], tgt=[f(0), f(0)], v1=[f(0), f(0)], v2=[f(0), f(0)], last=0, holdoff=0,
              fxmix=f(0), fxmixt=f(0), fxa=0, fxp=[f(0)] * 3, ptr=[0] * 8, lp=[f(0)] * 8, lc=f(0), ls=f(0),
              rptr=[0] * 4, rlp=[f(0)] * 4, osc=[f(0)] * 4, clr=0, rat=[f(0)] * 6,
              lastcab=0, gcount=0, gtime=0, ham=0, henv=f(0), hspd=f(0), hc=f(0), hs=f(0),
              sqa=f(0), sqe=f(0), sqc=f(0), sqs=f(0), duck=f(0))
    rbuf = [np.zeros(n, np.float32) for n in G.REV_LEN]
    sbuf = [np.zeros(n, np.float32) for n in G.STR_LEN]
    buf = np.zeros(G.BUFLEN, np.float32); out = []
    E = lambda k: tbl[k * 16:k * 16 + 16]
    def rnd():
        r = st['rng']
        r ^= (r << 13) & 0xFFFFFFFF; r ^= r >> 17; r ^= (r << 5) & 0xFFFFFFFF; st['rng'] = r
        return f((r >> 8) / 2 ** 24)
    for n, (xi, cab) in enumerate(zip(x, cab_seq)):
        xi = f(xi)
        st['ctl'] -= 1
        if st['ctl'] < 0:
            st['ctl'] = G.CTRL - 1
            st['rng'] = st['rng'] or 0x2545F491
            if cab != st['lastcab']:
                old = st['lastcab']; st['lastcab'] = cab; st['ham'] = 0
                if cab + old == sum(G.DOOR) and cab in G.DOOR:
                    if st['gcount'] == 0: st['gtime'] = int(G.GWIN * G.SR / G.CTRL)
                    st['gcount'] += 1
                    if st['gcount'] >= 4 and cab == G.DOOR[1]:
                        st['ham'] = 1; st['hspd'] = f(0); st['gcount'] = 0
                else:
                    st['gcount'] = 0
            g = st['gtime'] - 1
            if g > 0: st['gtime'] = g
            else: st['gcount'] = 0; st['gtime'] = 0
            if cab == 1000: p = E(32)
            elif cab >= 30: p = E(31)
            elif tbl[cab * 16] == ir1s_mem[cab]: p = E(cab)
            else: p = E(30)
            if st['ham']: p = E(G.HAM_ENTRY)
            P = lambda k: f(f32(p[k]))
            st['mixt'] = f(p[1])
            d = f(G.BASE_DELAY)
            for k, (per, dep, coef) in enumerate(((G.PER1, G.DEP1, G.COEF1), (G.PER2, G.DEP2, G.COEF2))):
                c = st['cnt'][k] - 1
                if c <= 0:
                    st['tgt'][k] = (rnd() + rnd() - f(1)) if False else ((lambda u: (u + u - f(1)) * P(dep))(rnd()))
                    c = int(math.trunc(float((rnd() + f(0.5)) * P(per)))) + 1
                st['cnt'][k] = c
                st['v1'][k] = st['v1'][k] + (st['tgt'][k] - st['v1'][k]) * P(coef)
                st['v2'][k] = st['v2'][k] + (st['v1'][k] - st['v2'][k]) * P(coef)
                d = d + st['v2'][k]
            if st['ham']:
                henv = max(st['henv'] * f(G.HAM_ENV_DEC), abs(xi)); st['henv'] = henv
                tgt = min(henv * f(G.HAM_W_MAX / G.HAM_ENV_FULL), f(G.HAM_W_MAX))
                diff = tgt - st['hspd']
                spd = st['hspd'] + diff * (f(G.HAM_DOWN) if diff < 0 else f(G.HAM_UP)); st['hspd'] = spd
                c, s0 = st['hc'], st['hs']
                if c == 0: c = f(1)
                c = c + s0 * spd; s2 = s0 - c * spd; st['hc'], st['hs'] = c, s2
                d = d + s2 * f(G.HAM_DEPTH)
            st['dcur'] = min(max(d, f(0)), f(1000))
            st['gc'] = P(G.GCOEF); h = st['hold'] - 1
            if h >= 0: st['hold'] = h; st['gt'] = P(G.DFLOOR)
            else:
                st['hold'] = 0; st['gt'] = f(1)
                if rnd() < P(G.DPROB):
                    st['hold'] = int(math.trunc(float((lambda u: (u + u) * P(G.DLEN))(rnd())))) + 1; st['gt'] = P(G.DFLOOR)
            fx = p[G.FX]; tgt = f(0); same = fx == st['fxa']
            if not same and st['fxmix'] == 0:
                st['fxa'] = fx; same = True; st['clr'] = G.CLR_CHUNKS
                for bb in sbuf + rbuf: bb[:] = 0
                st['lp'] = [f(0)] * 8; st['rlp'] = [f(0)] * 4; st['osc'] = [f(0)] * 4; st['lc'] = st['ls'] = f(0)
                st['ptr'] = [0] * 8; st['rptr'] = [0] * 4; st['rat'] = [f(0)] * 6
            if same:
                st['fxp'] = [P(G.P1), P(G.P2), P(G.P3)]; st['fxp_raw'] = [p[G.P1], p[G.P2], p[G.P3]]
                if st['fxa'] and st['clr'] <= 0: tgt = f(1)
            st['fxmixt'] = tgt
        ic = n + 1 if incount is None else incount[n]
        if ic != st['last'] + 1: st['holdoff'] = int(G.BASE_DELAY) + 16
        st['last'] = ic
        st['holdoff'] = max(st['holdoff'] - 1, 0)
        st['mix'] = st['mix'] + (st['mixt'] - st['mix']) * f(0.002)
        if st['mix'] < f(0.0001): st['mix'] = f(0)
        buf[st['w']] = xi
        y = xi
        if st['mix'] != 0:
            st['gain'] = st['gain'] + (st['gt'] - st['gain']) * st['gc']
            g = f(0) if st['holdoff'] > 0 else st['gain']
            rp = f(st['w']) - st['dcur']; rp = rp + f(G.BUFLEN) if rp < 0 else rp
            i0 = int(rp); fr = rp - f(i0); i0 &= G.BUFLEN - 1; i1 = (i0 + 1) & (G.BUFLEN - 1)
            yd = (buf[i0] + (buf[i1] - buf[i0]) * fr) * g
            y = xi + (yd - xi) * st['mix']
        st['w'] = (st['w'] + 1) & (G.BUFLEN - 1)
        if st['clr'] - 1 >= 0: st['clr'] -= 1
        st['fxmix'] = st['fxmix'] + (st['fxmixt'] - st['fxmix']) * f(0.002)
        if st['fxmix'] < f(0.0001): st['fxmix'] = f(0)
        if st['fxmix'] != 0 and st['fxa'] in (1, 3, 4, 5, 6):
            if st['fxa'] == 6:
                t = ((st['hc'] - f(1)) * f(G.HAM_TREM / 2)) * y
                wet = t
            elif st['fxa'] == 5:
                a0 = int(st['fxp_raw'][0]) - G.TBL
                rp = [f(f32(tbl[a0 + k])) for k in range(16)]
                low, band, pk, env, nf, o2 = st['rat']
                low = low + band * rp[G.R_F]
                qb = band * rp[G.R_Q]
                hi = (y - low) - qb
                band = band + hi * rp[G.R_F]
                dd = low * rp[G.R_PL] + band * rp[G.R_PB]
                e = max(dd, abs(dd) * rp[G.R_TWO])
                pk = max(max(pk * rp[G.R_PKDEC], e), rp[G.R_FLOOR])
                c = pk * rp[G.R_RATIO]
                over = max(e - c, f(0))
                pulse = min(over * rp[G.R_K], pk)
                env = max(env * rp[G.R_DEC], pulse)
                nn = (lambda u: u + u - f(1))(rnd())
                nf = nf + (nn - nf) * rp[G.R_NC]
                nz = (nn - nf) * rp[G.R_NH] + nf * rp[G.R_NL]
                sv = (nz + rp[G.R_SQ]) * env
                o2 = o2 + (sv - o2) * rp[G.R_OC]
                st['rat'] = [low, band, pk, env, nf, o2]
                wet = o2 * rp[G.R_G]
            elif st['fxa'] == 1:
                inp = y * f(G.STR_SEND); acc = f(0)
                for i in range(8):
                    old = sbuf[i][st['ptr'][i]]
                    st['lp'][i] = st['lp'][i] + (old - st['lp'][i]) * f(G.STR_DAMP)
                    v = st['lp'][i] * f(G.STR_FEEDBACK) + inp
                    sbuf[i][st['ptr'][i]] = v; acc = acc + v
                    st['ptr'][i] = (st['ptr'][i] + 1) % G.STR_LEN[i]
                wet = min(max(acc * f(G.STR_LEVEL), f(-G.STR_CLIP)), f(G.STR_CLIP))
            elif st['fxa'] == 3:
                def osc(k, e):
                    c, sn = st['osc'][2 * k], st['osc'][2 * k + 1]
                    if c == 0: c = f(1)
                    c = c + sn * f(e); sn = sn - c * f(e)
                    st['osc'][2 * k], st['osc'][2 * k + 1] = c, sn
                    return sn
                s1 = osc(0, 2 * math.sin(math.pi * 60.0 / 48000))
                hum = (s1 * s1 * s1 * f(0.5) + s1) * st['fxp'][0]
                s2 = osc(1, 2 * math.sin(math.pi * 15734.0 / 48000))
                wet = hum + s2 * st['fxp'][1]
            else:
                inp = y * f(G.REV_SEND)
                c, sn = st['lc'], st['ls']
                if c == 0: c = f(1)
                el = f(2 * math.sin(math.pi * 0.7 / 48000))
                c = c + sn * el; sn = sn - c * el; st['lc'], st['ls'] = c, sn
                m = sn * st['fxp'][2]; damp = st['fxp'][1]; g = st['fxp'][0]
                vs = []; tot = f(0)
                for i, (N, k) in enumerate(zip(G.REV_LEN, (1.0, -1.0, 0.6, -0.6))):
                    r = f(st['rptr'][i]) - f(N - 10.0) + f(k) * m
                    if r < 0: r = r + f(N)
                    if r >= f(N): r = r - f(N)
                    i0 = int(r); fr = r - f(i0); i1 = i0 + 1 if i0 + 1 < N else 0
                    v = rbuf[i][i0] + (rbuf[i][i1] - rbuf[i][i0]) * fr
                    st['rlp'][i] = st['rlp'][i] + (v - st['rlp'][i]) * damp
                    vs.append(st['rlp'][i]); tot = tot + st['rlp'][i]
                sh = tot * f(0.5)
                for i, N in enumerate(G.REV_LEN):
                    rbuf[i][st['rptr'][i]] = (vs[i] - sh) * g + inp
                    st['rptr'][i] = st['rptr'][i] + 1 if st['rptr'][i] + 1 < N else 0
                wet = sh * f(G.REV_LEVEL)
            w = wet * st['fxmix']
            d = st['duck']; od = f(1) - d; w = w * od
            t = abs(y + w)
            st['duck'] = (d + od * f(G.DUCK_ATT)) if t > f(G.DUCK_T) else d * f(G.DUCK_REL)
            y = min(max(y + w, f(-0.999)), f(0.999))
        out.append(y)
    return np.array(out)


def run(x, cab_seq, tbl, irs_mem, debug=False, incount=None):
    code, labels = G.assemble()
    sh = SH(code)
    for k, v in enumerate(tbl): sh.mem[G.TBL + k] = v
    sh.mem.update(irs_mem)
    out = []
    for xi, cab in zip(x, cab_seq):
        sh.mem[G.CAB] = cab
        sh.mem[G.INCOUNT] = len(out) + 1 if incount is None else incount[len(out)]
        keep = [i32(0.123 * k) for k in range(16)]
        sh.R = keep[:]; sh.R[0] = i32(xi); sh.I4 = 0xABCDE
        sh.run(G.CODE)
        assert sh.R[1:] == keep[1:] and sh.I4 == 0xABCDE, 'registers not restored'
        assert sh.mem[G.OUT] == sh.R[0]
        out.append(f32(sh.R[0]))
    return np.array(out)
