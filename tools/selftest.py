"""Build GHR Cab Box from your own copy of JOYO's firmware and check it, the way we check every version before it
goes near a pedal.

    python3 tools/selftest.py JOYO_CAB_BOX_V1.1.0.jo

1. builds work/JOYO_CAB_BOX_V1.1.0.jo (the file you'd flash) and prints its MD5;
2. the screen side: runs the patched STM32 picture/lights/door code in an emulator (emulate_blit.py): every preset's
   picture pixel for pixel, the IR monitor, the hamster door, all 30 light patterns;
3. the sound side: runs our DSP code (assembled, then disassembled back, so what runs is what's in the file) in an
   interpreter against a plain Python version of the same thing, sample for sample, on a hot, dense test signal,
   for the cabs with the most going on.
Takes a few minutes. Needs the packages in requirements.txt (unicorn for step 2).
"""
import hashlib, os, struct, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np
from scipy import signal
import ghr_paths, ghr_cabbox, ghr_irs, ghr_dsp as G, emulate_dsp as E, testsig

EXPECTED = {'184c49e6097adae4219912f9280915d4': '0.8.2'}     # with the bundled fonts and the packages we used


def main(stock):
    os.makedirs(ghr_paths.WORK, exist_ok=True)
    out = os.path.join(ghr_paths.WORK, 'JOYO_CAB_BOX_V1.1.0.jo')
    print('1. building', out)
    for line in ghr_cabbox.build(stock, out, os.path.join(ghr_paths.ART, 'boot_0.8.png')):
        print('   ' + line)
    md5 = hashlib.md5(open(out, 'rb').read()).hexdigest()
    print(f'   MD5 {md5}', f'= GHR Cab Box {EXPECTED[md5]}, exactly' if md5 in EXPECTED else
          '(not the one we flashed: different Pillow/numpy versions can draw the pictures a hair differently; '
          'the checks below still apply to YOUR file)')
    print('2. the screen side, in an emulator')
    r = subprocess.run([sys.executable, os.path.join(HERE, 'emulate_blit.py'), out, ghr_paths.WORK])
    if r.returncode: sys.exit('   FAILED: do not flash this file')
    print('3. the sound side: our DSP code against the plain Python version')
    built = ghr_irs.build_all()
    irs24 = [np.round(np.clip(b[2], -1, 1 - 2 ** -23) * 2 ** 23).astype(np.int64) for b in built]
    tbl = G.table(ghr_irs.CABS, irs24); ir1s = [tbl[k * 16] for k in range(G.N_ENTRIES)]
    f2i = lambda v: struct.unpack('<I', struct.pack('<f', float(np.float32(v))))[0]
    irs_mem = {G.IRS + 1024 * c + 1: f2i(irs24[c][1] / 2 ** 23) for c in range(30)}
    riff = testsig.riff()
    dense = sum(np.roll(riff, k * 3371) for k in range(4))           # four riffs on top of each other: dense
    names = {n: i for i, (_, n, _) in enumerate(ghr_irs.CABS)}
    for name in ['GRAIN BIN', 'PIANO', 'CELLAR', 'BATHROOM', 'SNARE', 'TV SPEAKER', 'GUTTED', 'FLOODED', 'HONEST']:
        cab = names[name]; t = time.time()
        x = signal.fftconvolve(dense, built[cab][2])[:len(dense)]; x = x / np.abs(x).max() * 0.7
        x = x[48000:48000 + 8000]
        ref = E.reference(x, [cab] * len(x), tbl, ir1s); got = E.run(x, [cab] * len(x), tbl, irs_mem)
        err = float(np.abs(ref - got).max())
        print(f'   {name:11s} {len(x)} samples: largest difference {err:.1e}, peak out {np.abs(got).max():.2f} ({time.time() - t:.0f} s)')
        if err > 1e-6: sys.exit('   FAILED: do not flash this file')
    # the hamster wheel: rock P128 <-> P001 four times inside 3 s, land on P128
    cabs = []
    for c in [29, 0, 29, 0, 29]: cabs += [c] * 2400
    cabs += [29] * 6000
    y = signal.fftconvolve(riff, built[29][2])[30000:30000 + len(cabs)]
    ref = E.reference(y, cabs, tbl, ir1s); got = E.run(y, cabs, tbl, irs_mem)
    err = float(np.abs(ref - got).max()); print(f'   the wheel   {len(y)} samples: largest difference {err:.1e}')
    if err > 1e-6: sys.exit('   FAILED: do not flash this file')
    print('all good:', out)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
