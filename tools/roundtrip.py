#!/usr/bin/env python3
"""roundtrip.py - disassemble every instruction of a SHARC boot image, assemble the text again, compare bits."""
import sys, os, collections
sys.path.insert(0, os.path.dirname(__file__))
import analyze as an, ldr, sharc_dis as D, sharc_asm as A


def check(items, visa):
    tot, exact, member, fails = 0, 0, 0, []
    for pc, w, n, text in items:
        tot += 1
        try:
            cands = A.candidates(text, visa)
        except A.AsmError as e:
            fails.append((pc, w, n, text, 'ERR ' + str(e))); continue
        if (w, n) in cands:
            member += 1
            if cands[0] == (w, n): exact += 1
            else: fails.append((pc, w, n, text, 'shorter form chosen: %012X/%d' % cands[0]))
        else:
            fails.append((pc, w, n, text, 'not reproduced; got ' + ' '.join('%012X/%d' % c for c in cands)))
    return tot, member, exact, fails


if __name__ == '__main__':
    fl = open(sys.argv[1], 'rb').read()
    kernel, blocks, end = ldr.parse(fl)
    sw, nw32, l48, _ = an.load(fl)
    isa = []
    for k in range(256):
        w = int.from_bytes(kernel[k * 6:k * 6 + 6], 'little')
        isa.append((0x8C000 + k, w, 3, D.dis(w, 0x8C000 + k).text))
    for a, w in sorted(l48.items()):
        isa.append((a, w, 3, D.dis(w, a).text))
    isa = [x for x in isa if not x[3].startswith('.')]
    visa = []
    for pc, n, ins in an.sweep(sw, min(sw), max(sw) + 1):
        p = an.parcels(sw, pc)
        w = (p[0] << 32) | ((p[1] << 16) if n >= 2 else 0) | (p[2] if n == 3 else 0)
        visa.append((pc, w, n, ins.text))
    for name, items, v in (('ISA (48-bit)', isa, False), ('VISA', visa, True)):
        tot, member, exact, fails = check(items, v)
        print('%-13s %5d instructions: %5d re-assembled to the identical bits, %d more encodable but a different size picked, %d failed'
              % (name, tot, exact, member - exact, tot - member))
        kinds = collections.Counter(f[4].split(':')[0].split(';')[0][:40] for f in fails)
        print('   ', kinds.most_common(8))
        for f in fails[:int(sys.argv[2]) if len(sys.argv) > 2 else 12]:
            print('    %06X %012X/%d  %-60s %s' % f)
