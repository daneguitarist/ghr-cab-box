#!/usr/bin/env python3
"""analyze.py - load a SHARC boot stream, then sweep/trace its VISA code and report how cleanly it decodes."""
import sys, struct, collections
sys.path.insert(0, __import__('os').path.dirname(__file__))
import ldr, sharc_dis as sd


def load(flash):
    k, blocks, end = ldr.parse(flash)
    sw = {}      # short-word space: addr -> 16-bit
    nw32 = {}    # normal-word 32-bit data
    l48 = {}     # 48-bit words
    for b in blocks:
        t, c, a, d = b['tag'], b['count'], b['addr'], b['data']
        if t == 3:
            for i in range(c):
                sw[a + i] = struct.unpack_from('<H', d, i * 2)[0]
        elif t in (1, 7, 8):
            if a >= 0x100000:
                for i in range(c): sw[a + i] = 0
            else:
                for i in range(c): nw32[a + i] = 0
        elif t in (4, 9, 10):
            for i in range(c):
                v = struct.unpack_from('<I', d, i * 4)[0]
                if a >= 0x100000: sw[a + i] = v & 0xFFFF
                else: nw32[a + i] = v
        elif t == 5:
            for i, w in enumerate(ldr.l48_words(d, c)): l48[a + i] = w
        elif t == 2:
            for i in range(c): l48[a + i] = 0
        elif t == 0:
            for i in range(256): l48[0x8C000 + i] = int.from_bytes(d[i * 6:i * 6 + 6], 'little')
    return sw, nw32, l48, blocks


def parcels(sw, pc):
    return [sw.get(pc + i, 0) for i in range(3)]


def sweep(sw, lo, hi):
    pc, out = lo, []
    while pc < hi:
        ins, n = sd.dis_visa(parcels(sw, pc), pc)
        out.append((pc, n, ins))
        pc += n
    return out


def trace(sw, l48, entries):
    """Recursive descent over VISA code (short-word addresses) from entry points."""
    seen, starts, bad, xref = set(), {}, [], collections.Counter()
    todo = list(entries)
    while todo:
        pc = todo.pop()
        while pc in sw and pc not in starts:
            ins, n = sd.dis_visa(parcels(sw, pc), pc)
            starts[pc] = (n, ins)
            if ins.kind == 'bad': bad.append(pc); break
            if ins.target is not None and ins.kind in ('jump', 'call', 'loop'):
                todo.append(ins.target); xref[ins.target] += 1
            if ins.ends:
                if ins.delayed:  # the two delay slots still run
                    p2 = pc + n
                    for _ in range(2):
                        if p2 in sw and p2 not in starts:
                            i2, n2 = sd.dis_visa(parcels(sw, p2), p2)
                            starts[p2] = (n2, i2)
                            if i2.target is not None and i2.kind in ('jump', 'call', 'loop'):
                                todo.append(i2.target); xref[i2.target] += 1
                            p2 += n2
                break
            pc += n
    return starts, bad, xref


if __name__ == '__main__':
    fl = open(sys.argv[1], 'rb').read()
    sw, nw32, l48, blocks = load(fl)
    lo, hi = min(sw), max(sw) + 1
    print('short-word code %06X-%06X (%d parcels); 32-bit data %d words; 48-bit %d words' % (lo, hi, len(sw), len(nw32), len(l48)))
    # entry points: every absolute VISA-range target in the 48-bit IVT/code
    ent = set()
    for a, w in l48.items():
        ins = sd.dis(w, a)
        if ins.target is not None and ins.target in sw: ent.add(ins.target)
    print('entries from 48-bit code:', ' '.join('%X' % e for e in sorted(ent)))
    starts, bad, xref = trace(sw, l48, ent)
    covered = sum(n for n, _ in starts.values())
    print('traced: %d instructions, %d parcels (%.1f%% of code), %d bad' % (len(starts), covered, 100.0 * covered / len(sw), len(bad)))
    # do traced instructions overlap each other? (a sign of a wrong length rule)
    cover = {}
    clash = 0
    for pc, (n, ins) in starts.items():
        for i in range(n):
            if pc + i in cover and cover[pc + i] != pc: clash += 1
            cover[pc + i] = pc
    print('overlapping parcels between traced instructions:', clash)
    for b in bad[:20]:
        print('  bad at %X: %s' % (b, starts[b][1].text))
    sw_list = sweep(sw, lo, hi)
    nb = sum(1 for _, _, i in sw_list if i.kind == 'bad')
    print('linear sweep: %d instructions, %d undecodable' % (len(sw_list), nb))
    kinds = collections.Counter(i.text.split()[0] for _, _, i in sw_list)
    print(kinds.most_common(25))
