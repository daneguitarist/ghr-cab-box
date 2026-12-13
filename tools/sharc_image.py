#!/usr/bin/env python3
"""
sharc_image.py - turn a SHARC ADSP-214xx SPI boot image into an editable text listing, and build it back.

  sharc_image.py dump  FLASH.bin  LISTING.sx     boot stream -> listing (one line per instruction)
  sharc_image.py build LISTING.sx OUT.bin        listing -> boot stream, bit-reversed for the SPI flash
  sharc_image.py check FLASH.bin                 dump + build in memory, compare byte for byte

Listing format (';' starts a comment):
  .kernel                      then 256 ISA instructions (the boot kernel, loaded at the IVT)
  .block NAME ADDR COUNT       NAME = INIT_L48 / ZERO_L48 / INIT_L16 / INIT_L32 / ZERO_L32 / INIT_L64 / ...
                               INIT_L48: COUNT ISA instructions follow; INIT_L16: VISA instructions totalling
                               COUNT 16-bit parcels; INIT_L32: .word32 lines; INIT_L64: .word64 lines
  .final ADDR                  then 256 ISA instructions (the program's IVT; last block)
  .word48 / .parcel            raw values where something isn't an instruction
Written by GerbilHamster Records. Not affiliated with Analog Devices, JOYO or Mooer.
"""
import sys, os, struct
sys.path.insert(0, os.path.dirname(__file__))
import ldr, sharc_dis as D, sharc_asm as A

TAGS = {v: k for k, v in ldr.NAMES.items()}


def isa_line(w, pc):
    t = D.dis(w, pc).text
    if not t.startswith('.'):
        try:
            if A.assemble(t) == (w, 3): return t
        except A.AsmError:
            pass
    return '.word48 0x%012X%s' % (w, ('  ; ' + t) if not t.startswith('.') else '')


def visa_lines(par, addr):
    out, i = [], 0
    while i < len(par):
        ins, n = D.dis_visa(par[i:i + 3], addr + i)
        if i + n > len(par) or ins.kind == 'bad':
            out.append((addr + i, '.parcel 0x%04X' % par[i])); i += 1; continue
        val = par[i] << 32 | ((par[i + 1] << 16) if n > 1 else 0) | (par[i + 2] if n > 2 else 0)
        t = ins.text
        line = None
        try:
            c = A.candidates(t, True)
            if c[0] == (val, n): line = t
            elif (val, n) in c and A.assemble('[%d] %s' % (16 * n, t), True) == (val, n): line = '[%d] %s' % (16 * n, t)
        except A.AsmError:
            pass
        if line is None:
            line = '.parcel ' + ' '.join('0x%04X' % p for p in par[i:i + n]) + '  ; ' + t
        out.append((addr + i, line))
        i += n
    return out


def dump(flash):
    kernel, blocks, end = ldr.parse(flash)
    L = ['; SHARC boot image listing made by sharc_image.py', '.kernel']
    for k in range(256):
        w = int.from_bytes(kernel[k * 6:k * 6 + 6], 'little')
        L.append('    %-56s ; %06X' % (isa_line(w, 0x8C000 + k), 0x8C000 + k))
    for b in blocks:
        t, c, a, d = b['tag'], b['count'], b['addr'], b['data']
        if t == 0:
            L.append('.final 0x%X' % a)
            for k in range(256):
                w = int.from_bytes(d[k * 6:k * 6 + 6], 'little')
                L.append('    %-56s ; %06X' % (isa_line(w, 0x8C000 + k), 0x8C000 + k))
            continue
        L.append('.block %s 0x%X %d' % (b['name'], a, c))
        if t == 5:
            for k, w in enumerate(ldr.l48_words(d, c)):
                L.append('    %-56s ; %06X' % (isa_line(w, a + k), a + k))
        elif t == 3:
            par = [struct.unpack_from('<H', d, i * 2)[0] for i in range(c)]
            pad = struct.unpack_from('<H', d, c * 2)[0] if c & 1 else None
            for pc, line in visa_lines(par, a):
                L.append('    %-56s ; %06X' % (line, pc))
            if pad: L.append('    .pad16 0x%04X' % pad)
        elif t in (4, 9, 10):
            ws = struct.unpack_from('<%dI' % c, d)
            for i in range(0, c, 8):
                L.append('    .word32 ' + ' '.join('0x%08X' % x for x in ws[i:i + 8]))
        elif t == 6:
            ws = struct.unpack_from('<%dQ' % c, d)
            for i in range(0, c, 4):
                L.append('    .word64 ' + ' '.join('0x%016X' % x for x in ws[i:i + 4]))
    return '\n'.join(L) + '\n'


def build(text):
    out = bytearray()
    cur = None   # (tag, count, addr, items)

    def flush():
        if cur is None: return
        tag, count, addr, items = cur
        if tag == 'kernel':
            assert len(items) == 256, 'kernel needs 256 instructions'
            for w, n in items: out.extend(w.to_bytes(6, 'little'))
            return
        out.extend(struct.pack('<3I', tag, count, addr))
        if tag == 0:
            assert len(items) == 256, 'final block needs 256 instructions'
            for w, n in items: out.extend(w.to_bytes(6, 'little'))
        elif tag == 5:
            assert len(items) == count
            for k in range(0, count, 2):
                pair = items[k:k + 2]
                bb = b''.join(w.to_bytes(6, 'little') for w, n in pair)
                out.extend(bb.ljust(12, b'\0'))
        elif tag == 3:
            par = []
            pad = 0
            for w, n in items:
                if n == 'pad': pad = w; continue
                for k in range(n): par.append((w >> (32 - 16 * k)) & 0xFFFF)
            assert len(par) == count, 'INIT_L16 at 0x%X: %d parcels, header says %d' % (addr, len(par), count)
            if count & 1: par.append(pad)
            out.extend(struct.pack('<%dH' % len(par), *par))
        elif tag in (4, 9, 10):
            assert len(items) == count
            out.extend(struct.pack('<%dI' % count, *[w for w, n in items]))
        elif tag == 6:
            assert len(items) == count
            out.extend(struct.pack('<%dQ' % count, *[w for w, n in items]))

    for ln, raw in enumerate(text.splitlines(), 1):
        line = raw.split(';')[0].strip()
        if not line: continue
        try:
            if line == '.kernel':
                flush(); cur = ('kernel', 256, 0, [])
            elif line.startswith('.final'):
                flush(); cur = (0, 0, int(line.split()[1], 0), [])
            elif line.startswith('.block'):
                flush()
                _, name, addr, count = line.split()
                cur = (TAGS[name], int(count), int(addr, 0), [])
            elif line.startswith('.word48'):
                cur[3].append((int(line.split()[1], 0), 3))
            elif line.startswith('.word32'):
                cur[3].extend((int(x, 0), 1) for x in line.split()[1:])
            elif line.startswith('.word64'):
                cur[3].extend((int(x, 0), 1) for x in line.split()[1:])
            elif line.startswith('.parcel'):
                ps = [int(x, 0) for x in line.split()[1:]]
                for p in ps: cur[3].append((p << 32, 1))
            elif line.startswith('.pad16'):
                cur[3].append((int(line.split()[1], 0), 'pad'))
            else:
                visa = cur[0] == 3
                cur[3].append(A.assemble(line, visa))
        except (A.AsmError, KeyError, ValueError, IndexError) as e:
            raise SystemExit('line %d: %s\n  %s' % (ln, e, raw))
    flush()
    return bytes(out).translate(ldr.REV)


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'dump':
        open(sys.argv[3], 'w').write(dump(open(sys.argv[2], 'rb').read()))
    elif cmd == 'build':
        open(sys.argv[3], 'wb').write(build(open(sys.argv[2]).read()))
    elif cmd == 'check':
        fl = open(sys.argv[2], 'rb').read()
        lst = dump(fl)
        img = build(lst)
        same = fl[:len(img)] == img
        raw = sum(1 for l in lst.splitlines() if l.strip().startswith(('.word48', '.parcel')))
        forced = sum(1 for l in lst.splitlines() if l.strip().startswith('['))
        print('listing: %d lines, %d raw (.word48/.parcel), %d with a forced size' % (len(lst.splitlines()), raw, forced))
        print('rebuilt %d bytes: %s' % (len(img), 'IDENTICAL to the original' if same else 'DIFFERENT'))
        if not same:
            k = next(i for i in range(len(img)) if img[i] != fl[i])
            print('first difference at 0x%X' % k)
