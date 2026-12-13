"""Listen to a built .jo: the test riff through JOYO's 1960A 4x12 (for reference), then through every cab in
the file, read back out of the file exactly as the pedal will load it."""
import sys
import numpy as np
from scipy import signal
from scipy.io import wavfile
import ghr_irs

IR_BASE, IR_STRIDE, IR_BYTES, FLASH_OFF = 0x60000, 0x1000, 3072, 0x2A880


def irs(jo, n=30):
    out = []
    for i in range(n):
        a = FLASH_OFF + IR_BASE + i * IR_STRIDE
        raw = np.frombuffer(jo[a:a + IR_BYTES], np.uint8).reshape(-1, 3).astype(np.int64)
        v = raw[:, 0] << 16 | raw[:, 1] << 8 | raw[:, 2]
        out.append(np.where(v & 0x800000, v - 0x1000000, v) / 2 ** 23)
    return out


if __name__ == '__main__':
    stock, built, wav = sys.argv[1:4]
    joyo = irs(open(stock, 'rb').read(), 20); ghr = irs(open(built, 'rb').read(), len(ghr_irs.CABS))
    import os, ghr_paths
    rp = os.path.join(ghr_paths.WORK, 'riff.npy')
    if not os.path.exists(rp):
        import testsig; os.makedirs(ghr_paths.WORK, exist_ok=True); np.save(rp, testsig.riff())
    riff = np.load(rp)
    gap = np.zeros(int(0.7 * ghr_irs.SR))
    parts, t, marks = [], 0.0, []
    names = ['JOYO 1960A 4x12 (stock, for reference)'] + [f'{i + 1}. {n}' for i, (_, n, _) in enumerate(ghr_irs.CABS)]
    for name, ir in zip(names, [joyo[9]] + ghr):
        y = signal.fftconvolve(riff, ir)[:len(riff) + 2400]
        marks.append((t, name)); parts += [y, gap]; t += (len(y) + len(gap)) / ghr_irs.SR
    x = np.concatenate(parts)
    x = x / np.abs(x).max() * 0.89
    wavfile.write(wav, ghr_irs.SR, (x * 32767).astype(np.int16))
    for t, n in marks:
        print(f'{int(t // 60)}:{t % 60:04.1f}  {n}')
