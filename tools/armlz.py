"""ARM linker RW-data compression, the variant the Cab Box's STM32 program unpacks at start-up (its
__decompress at 0x08004918, read from the disassembly):

    token t = next byte
    lit = t & 7        (0 -> lit = next byte)       then copy lit - 1 literal bytes
    run = t >> 4       (0 -> run = next byte)
    if t & 8:  off = next byte, copy run + 2 bytes from (output - off)     (a match)
    else:      write run zero bytes                                         (a zero run)
    ... until the output is full.

compress() writes the same format, choosing the cheapest split of the data into tokens (dynamic programming
over every literal run / match length / zero run; offsets 1-255). A zero run of 0 (run byte 0) is a
no-op, which lets a token carry only literals.
"""


def decompress(src, n):
    out = bytearray(); i = 0
    while len(out) < n:
        t = src[i]; i += 1
        lit = t & 7
        if lit == 0: lit = src[i]; i += 1
        run = t >> 4
        if run == 0: run = src[i]; i += 1
        out += src[i:i + lit - 1]; i += lit - 1
        if t & 8:
            off = src[i]; i += 1
            for _ in range(run + 2): out.append(out[-off])
        else:
            out += b'\0' * run
    return bytes(out), i


def _token(lits, match=None, zeros=0):
    L = len(lits) + 1
    assert L <= 255
    t = L if L < 8 else 0
    if match:
        length, off = match; run = length - 2; t |= 8
    else:
        run = zeros
    assert 0 <= run <= 255
    if 1 <= run <= 15: t |= run << 4
    b = bytearray([t])
    if L >= 8: b.append(L)
    if not 1 <= run <= 15: b.append(run)
    b += lits
    if match: b.append(off)
    return b


def compress(data):
    n = len(data); INF = 1 << 30
    rb = lambda r: 0 if 1 <= r <= 15 else 1                  # extra byte when the run doesn't fit the token
    zeros = [0] * (n + 1)
    for j in range(n - 1, -1, -1):
        zeros[j] = zeros[j + 1] + 1 if data[j] == 0 else 0
    mlen, moff = [0] * n, [0] * n
    for j in range(n):
        for off in range(1, min(255, j) + 1):
            l = 0
            while j + l < n and l < 257 and data[j + l - off] == data[j + l]: l += 1
            if l > mlen[j]: mlen[j], moff[j] = l, off
    best = [INF] * (n + 1); best[n] = 0
    C = [INF] * (n + 1); Cp = [INF] * (n + 1); Cchoice = [None] * (n + 1); Cpchoice = [None] * (n + 1)
    choice = [None] * (n + 1)
    C[n] = 1; Cchoice[n] = ('end',)
    Cp[n] = 1; Cpchoice[n] = ('end',)
    for j in range(n - 1, -1, -1):
        c, ch = INF, None
        for l in range(2, min(257, mlen[j]) + 1):
            v = 1 + rb(l - 2) + best[j + l]
            if v < c: c, ch = v, ('m', l, moff[j])
        for z in range(1, min(255, zeros[j]) + 1):
            v = rb(z) + best[j + z]
            if v < c: c, ch = v, ('z', z)
        C[j], Cchoice[j] = c, ch
        bj, bch = 1 + C[j], 0
        for k in range(1, min(253, n - j) + 1):
            v = 1 + (1 if k + 1 >= 8 else 0) + k + Cp[j + k]
            if v < bj: bj, bch = v, k
        best[j], choice[j] = bj, bch
        if 1 + best[j] < C[j]:
            Cp[j], Cpchoice[j] = 1 + best[j], ('lit',)
        else:
            Cp[j], Cpchoice[j] = C[j], Cchoice[j]
    out = bytearray(); i = 0
    while i < n:
        k = choice[i]; lits = data[i:i + k]; j = i + k
        ch = Cchoice[j] if k == 0 else Cpchoice[j]
        if ch[0] == 'm':
            out += _token(lits, match=(ch[1], ch[2])); i = j + ch[1]
        elif ch[0] == 'z':
            out += _token(lits, zeros=ch[1]); i = j + ch[1]
        else:                                                # literals only (mid-stream or at the end)
            out += _token(lits, zeros=0); i = j
    assert decompress(bytes(out), n)[0] == bytes(data)
    return bytes(out)

if __name__ == '__main__':
    import sys
    d = open(sys.argv[1], 'rb').read()
    src = 0x29DC8; size = 0xD54
    rw, used = decompress(d[src:], size)
    c = compress(rw)
    print('JOYO compressed', used, 'ours', len(c))
