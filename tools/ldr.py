#!/usr/bin/env python3
"""
ldr.py - read a SHARC ADSP-214xx SPI boot stream (as stored in the SPI flash) into memory blocks.

The SHARC boots from SPI flash with the SPI shifting LSB first, so every byte in the flash is bit-reversed
compared with the 32-bit words the DSP sees. After un-reversing, the stream is:
  0x000-0x5FF  boot kernel: 0x180 32-bit words = 256 48-bit instructions, loaded at the IVT
  then blocks: TAG, COUNT, ADDRESS (32-bit each) + payload, handled exactly as the kernel's
  dispatch table does (we read the kernel itself to get these):
     0 FINAL_INIT  : 0x180 words = 256 instructions that replace the kernel/IVT, then the program starts
     1,7,8 zero COUNT 32-bit words at ADDRESS
     2 ZERO_L48    : zero COUNT 48-bit words
     3 INIT_L16    : COUNT 16-bit values, two per 32-bit word (low half first)
     4,9,10 INIT_L32 : COUNT 32-bit words
     5 INIT_L48    : COUNT 48-bit words, packed 2 per 3 words (an odd last one still takes 3 words)
     6 INIT_L64    : COUNT 64-bit words (2 words each)
Written by GerbilHamster Records. Not affiliated with Analog Devices, JOYO or Mooer.
"""
import struct, sys, json

REV = bytes(int('{:08b}'.format(i)[::-1], 2) for i in range(256))
NAMES = {0: 'FINAL_INIT', 1: 'ZERO_L32', 2: 'ZERO_L48', 3: 'INIT_L16', 4: 'INIT_L32', 5: 'INIT_L48',
         6: 'INIT_L64', 7: 'ZERO_7', 8: 'ZERO_8', 9: 'INIT_9', 10: 'INIT_10'}


def unrev(b):
    return b.translate(REV)


def parse(flash, start=0):
    """flash: bytes of the boot stream as stored (bit-reversed). Returns (kernel_bytes, blocks, end)."""
    d = unrev(flash[start:])
    kernel = d[:0x600]
    pos = 0x600
    blocks = []
    while True:
        tag, count, addr = struct.unpack_from('<3I', d, pos)
        hdr = pos
        pos += 12
        b = {'off': hdr, 'tag': tag, 'name': NAMES.get(tag, '?%d' % tag), 'count': count, 'addr': addr}
        if tag == 0:
            b['data'] = d[pos:pos + 0x600]; pos += 0x600
            blocks.append(b)
            break
        if tag in (1, 2, 7, 8):
            b['data'] = None
        elif tag == 3:
            nw = (count + 1) // 2
            b['data'] = d[pos:pos + nw * 4]; pos += nw * 4
        elif tag in (4, 9, 10):
            b['data'] = d[pos:pos + count * 4]; pos += count * 4
        elif tag == 5:
            nw = (count // 2) * 3 + (3 if count & 1 else 0)
            b['data'] = d[pos:pos + nw * 4]; pos += nw * 4
        elif tag == 6:
            b['data'] = d[pos:pos + count * 8]; pos += count * 8
        else:
            raise ValueError('unknown tag %d at 0x%X' % (tag, hdr))
        blocks.append(b)
    return kernel, blocks, pos


def l48_words(data, count):
    """INIT_L48 payload -> list of 48-bit instruction words."""
    out = []
    for k in range(count):
        o = (k // 2) * 12 + (k & 1) * 6
        out.append(int.from_bytes(data[o:o + 6], 'little'))
    return out


if __name__ == '__main__':
    fl = open(sys.argv[1], 'rb').read()
    k, blocks, end = parse(fl)
    tot = {}
    for b in blocks:
        print('%06X %-10s count=%-6d addr=0x%06X' % (b['off'], b['name'], b['count'], b['addr']))
        tot[b['name']] = tot.get(b['name'], 0) + b['count']
    print('stream ends at 0x%X' % end, tot)
