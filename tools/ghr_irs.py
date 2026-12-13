"""GHR cabs for the JOYO Cab Box: 20 impulse responses (1024 samples, 48 kHz) made from scratch, no recordings.

Every IR is built from the same few parts:
  speaker(...)  a loudspeaker's own response: a low resonance, a top-end roll-off, cone breakup peaks
  modes(...)    decaying sine modes (the ringing of a can, a bucket, a pipe, a bin)
  comb(...)     reflections (a tube, a box, a wall)
  rattle(...)   short filtered noise bursts (torn paper, loose screws, a dented cone)
and a few filters. The pedal only does linear filtering, so "destroyed" here means the sound of a broken
speaker's frequency response: holes, honks, rattling resonances, fizz - not distortion.
"""
import numpy as np
from scipy import signal

SR = 48000
N = 1024
RNG = np.random.default_rng(12121)


def impulse(n=N):
    x = np.zeros(n); x[0] = 1.0; return x


def biquad(kind, f, q=0.707, gain_db=0.0):
    A = 10 ** (gain_db / 40); w = 2 * np.pi * f / SR; c, s = np.cos(w), np.sin(w); al = s / (2 * q)
    if kind == 'lp':
        b = [(1 - c) / 2, 1 - c, (1 - c) / 2]; a = [1 + al, -2 * c, 1 - al]
    elif kind == 'hp':
        b = [(1 + c) / 2, -(1 + c), (1 + c) / 2]; a = [1 + al, -2 * c, 1 - al]
    elif kind == 'bp':
        b = [al, 0, -al]; a = [1 + al, -2 * c, 1 - al]
    elif kind == 'peak':
        b = [1 + al * A, -2 * c, 1 - al * A]; a = [1 + al / A, -2 * c, 1 - al / A]
    elif kind == 'notch':
        b = [1, -2 * c, 1]; a = [1 + al, -2 * c, 1 - al]
    elif kind == 'lowshelf':
        sq = 2 * np.sqrt(A) * al
        b = [A * ((A + 1) - (A - 1) * c + sq), 2 * A * ((A - 1) - (A + 1) * c), A * ((A + 1) - (A - 1) * c - sq)]
        a = [(A + 1) + (A - 1) * c + sq, -2 * ((A - 1) + (A + 1) * c), (A + 1) + (A - 1) * c - sq]
    elif kind == 'highshelf':
        sq = 2 * np.sqrt(A) * al
        b = [A * ((A + 1) + (A - 1) * c + sq), -2 * A * ((A - 1) + (A + 1) * c), A * ((A + 1) + (A - 1) * c - sq)]
        a = [(A + 1) - (A - 1) * c + sq, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - sq]
    else:
        raise ValueError(kind)
    return np.array(b) / a[0], np.array(a) / a[0]


def filt(x, *stages):
    for st in stages:
        b, a = biquad(*st); x = signal.lfilter(b, a, x)
    return x


def speaker(low=90, lowq=1.1, top=5000, topq=0.8, order=2, breakup=(), x=None):
    """A speaker: a resonant low end, a top-end roll-off, breakup peaks [(freq, q, dB)]."""
    x = impulse() if x is None else x
    st = [('hp', low, lowq)] + [('lp', top, topq)] * order + [('peak', f, q, g) for f, q, g in breakup]
    return filt(x, *st)


def modes(freqs, decays, amps, phases=None, start=0):
    """Decaying sine modes: decays in seconds (time to -60 dB)."""
    t = np.arange(N) / SR; y = np.zeros(N)
    phases = phases if phases is not None else RNG.uniform(0, 2 * np.pi, len(freqs))
    for f, d, a, p in zip(freqs, decays, amps, phases):
        env = np.exp(-6.9 * t / d)
        y += a * env * np.sin(2 * np.pi * f * t + p)
    if start:
        y = np.concatenate([np.zeros(start), y[:N - start]])
    return y


def comb(x, delays_ms, gains):
    y = x.copy()
    for d, g in zip(delays_ms, gains):
        k = int(round(d * SR / 1000))
        if k < N:
            y[k:] += g * x[:N - k]
    return y


def feedback_comb(x, delay_ms, g, damp=0.3):
    """A tube or a slapback between two walls: y[n] = x[n] + g * lowpassed y[n-k]."""
    k = max(1, int(round(delay_ms * SR / 1000))); y = np.zeros(N); lp = 0.0
    buf = np.zeros(N)
    for n in range(N):
        fb = buf[n - k] if n >= k else 0.0
        lp = (1 - damp) * fb + damp * lp
        y[n] = x[n] + g * lp; buf[n] = y[n]
    return y


def rattle(count, at=(0.0, 0.015), length_ms=(0.6, 3.0), band=(1500, 6000), level=0.15):
    y = np.zeros(N)
    for _ in range(count):
        s = int(RNG.uniform(*at) * SR); L = int(RNG.uniform(*length_ms) * SR / 1000)
        if s + L >= N: continue
        burst = RNG.standard_normal(L) * np.hanning(L)
        y[s:s + L] += burst * RNG.uniform(0.4, 1.0)
    return filt(y, ('hp', band[0], 0.7), ('lp', band[1], 0.7)) * level


def tail_fade(x, start=0.7):
    s = int(start * N); w = np.ones(N); w[s:] = 0.5 * (1 + np.cos(np.linspace(0, np.pi, N - s))); return x * w


_RIFF = None


def loudness(x):
    """How loud a distorted riff comes out through this IR (K-weighted RMS), the same test for JOYO's cabs."""
    global _RIFF
    if _RIFF is None:
        import os
        from testsig import riff
        p = os.path.join(os.path.dirname(__file__), '..', 'work', 'riff.npy')
        _RIFF = np.load(p) if os.path.exists(p) else riff()
    y = signal.fftconvolve(_RIFF, x)
    b1, a1 = biquad('hp', 100, 0.5); b2, a2 = biquad('highshelf', 1500, 0.7, 4)
    y = signal.lfilter(b2, a2, signal.lfilter(b1, a1, y))
    return np.sqrt(np.mean(y ** 2))


TARGET = None   # set from JOYO's own cabs by match_level(); default from measuring them
DEFAULT_TARGET = 0.37


def normalise(x, max_gain_db=14.0):
    """Same loudness as JOYO's cabs on a riff, but never more than +14 dB at any one frequency."""
    x = tail_fade(x)
    sp = np.abs(np.fft.rfft(x, 8192)); g1 = 10 ** (max_gain_db / 20) / sp.max()
    g2 = (TARGET or DEFAULT_TARGET) / loudness(x)
    return x * min(g1, g2), g2 > g1


def pipe_modes(length_m, n=10, open_ends=True, decay=0.05, bright=0.7):
    c = 343.0
    f0 = c / (2 * length_m) if open_ends else c / (4 * length_m)
    ks = np.arange(1, n + 1) if open_ends else np.arange(1, 2 * n, 2)
    fr = f0 * ks
    return modes(fr, [decay / (1 + 0.15 * k) for k in range(n)], [bright ** k for k in range(n)])


def box_modes(lx, ly, lz, count=24, decay=0.03, lo=120):
    c = 343.0; fr = []
    for i in range(0, 4):
        for j in range(0, 4):
            for k in range(0, 4):
                if i + j + k == 0: continue
                fr.append(c / 2 * np.sqrt((i / lx) ** 2 + (j / ly) ** 2 + (k / lz) ** 2))
    fr = sorted(f for f in fr if f > lo)[:count]
    return modes(fr, [decay * RNG.uniform(0.6, 1.2) for _ in fr], [RNG.uniform(0.3, 1.0) / (1 + i * 0.08) for i in range(len(fr))])


# ---------------------------------------------------------------- the 20 GHR cabs
# (0.4: three honest cabs to start from, and the rest pushed much further)

def clicks(count, at=(0.0005, 0.016), level=0.08, band=(300, 7000)):
    """Sparse random impulses: the grit of a speaker that's coming apart."""
    y = np.zeros(N)
    for _ in range(count):
        y[int(RNG.uniform(*at) * SR)] += RNG.choice([-1, 1]) * RNG.uniform(0.3, 1.0)
    return filt(y, ('hp', band[0], 0.7), ('lp', band[1], 0.7)) * level


def honest():
    # a modern closed-back 4x12 with a dynamic mic near the cap edge: tight low end, a scooped low-mid,
    # the upper-mid bite, everything past 5.5k gone
    # (filters fitted by fit_cab.py to a hand-drawn target curve)
    x = filt(impulse(), *[('hp', 86.51, 1.64), ('lp', 6119.82, 1.51), ('lp', 11999.67, 0.51), ('peak', 127.31, 1.33, 2.48), ('peak', 235.28, 0.69, 5.28), ('peak', 476.54, 0.94, 2.26), ('peak', 797.91, 1.55, 1.25), ('peak', 8998.32, 0.59, -16.79), ('peak', 2561.02, 1.37, 7.93), ('peak', 4244.62, 2.54, 5.1)])
    return x


def sunday_best():
    # an older British 4x12: rounder, more low-mid and middle, a softer top
    # (filters fitted by fit_cab.py to a hand-drawn target curve)
    x = filt(impulse(), *[('hp', 84.6, 1.52), ('lp', 6309.92, 0.5), ('lp', 11999.25, 0.5), ('peak', 2777.83, 0.71, 8.18), ('peak', 5114.18, 0.98, 5.14), ('peak', 140.96, 0.9, 2.01), ('peak', 338.61, 0.42, 5.48), ('peak', 1089.64, 0.92, 2.07), ('peak', 2188.19, 5.28, 0.61), ('peak', 9000.0, 0.48, -18.0)])
    return comb(x, [0.3], [0.1])


def back_porch():
    # an open-back 2x12 on the porch: less boom (the back's open), chime up top, the wall behind it
    # (filters fitted by fit_cab.py to a hand-drawn target curve)
    x = filt(impulse(), *[('hp', 76.06, 2.08), ('lp', 8632.41, 0.5), ('lp', 11997.7, 0.5), ('peak', 76.0, 2.57, -3.59), ('peak', 1050.72, 0.4, 12.01), ('peak', 187.29, 0.4, 18.0), ('peak', 199.24, 1.7, -2.17), ('peak', 4271.92, 1.32, 10.43), ('peak', 2790.32, 0.8, 10.83), ('peak', 6302.87, 2.18, 6.41)])
    return comb(x, [2.2, 4.9], [0.14, 0.05])


def tin_can():
    # a speaker taped inside a soup can: nothing below 700, rings like a bell
    x = speaker(700, 1.4, 5000, 1.2, 2)
    m = modes([1180, 1740, 2890, 3950, 5210, 6630], [0.14, 0.12, 0.1, 0.08, 0.06, 0.05], [0.9, 0.7, 0.6, 0.45, 0.3, 0.2])
    return x + filt(m, ('hp', 500, 0.7)) * 0.8


def moldy():
    # ROT, as a cab: a 1x12 under a wet tarp for a year. muffled, with a fungal honk
    x = speaker(110, 1.0, 2400, 1.0, 3, [(520, 6, 11), (1500, 2, -12)])
    return comb(x, [0.8, 2.3], [0.45, 0.25]) + rattle(8, (0.002, 0.012), (1, 4), (300, 1500), 0.04)


def tv_speaker():
    # the speaker in the back of a 1987 console TV: boxy, nasal, cheap
    x = speaker(450, 1.6, 4000, 1.4, 2, [(1000, 2, 9), (2400, 4, 6)])
    return comb(x, [0.5, 1.3], [-0.7, 0.3]) + clicks(10, level=0.04)


def charred():
    # a 2x12 that caught fire: the lows burned off, a crispy crust, crackling
    x = speaker(400, 1.5, 6000, 0.7, 2, [(700, 1.3, -10), (2200, 3, 12), (4300, 4, 6)])
    return x + clicks(40, level=0.12, band=(1500, 9000))


def party_line():
    # the old shared phone line: 450 Hz to 2.6 kHz, a carbon-mic honk, and an echo down the wire
    x = filt(impulse(), ('hp', 450, 1.2), ('hp', 450, 0.7), ('lp', 2600, 1.2), ('lp', 2800, 0.7), ('peak', 1100, 2, 10))
    return comb(x, [6.5, 13.0, 19.5], [0.35, 0.18, 0.08]) + clicks(12, level=0.03, band=(800, 3000))


def mailbox():
    # the rural mailbox at the end of the road, buckshot holes and all
    x = speaker(250, 1.0, 5000, 0.8, 2)
    return x + box_modes(0.48, 0.17, 0.22, 24, 0.08) * 0.7


def torn_412():
    # a 4x12 whose cones got kicked through: a hole in the middle, a nasal honk, buzzing paper everywhere
    x = speaker(85, 1.6, 4600, 1.2, 2, [(700, 4, 10), (1300, 2, -18), (2800, 9, 12), (4200, 12, 9)])
    x += modes([2800, 3420, 4210], [0.03, 0.025, 0.02], [0.08, 0.06, 0.05], start=3)
    return x + rattle(28, (0.001, 0.016), (0.3, 1.6), (1800, 7500), 0.1) + clicks(30, level=0.08, band=(2000, 8000))


def waterlogged():
    # a 4x12 left out in a Kansas storm: everything over 1.2k drowned, a slosh in the bottom
    x = speaker(70, 0.9, 1200, 1.2, 3, [(300, 3, 8), (650, 4, -8)])
    return comb(x, [1.7, 3.1, 4.6, 6.4], [0.45, -0.3, 0.2, -0.12])


def pillow_fort():
    # the 4x12 the neighbors made you put pillows on
    return speaker(75, 1.0, 800, 0.9, 3, [(160, 2, 4)])


def next_room():
    # the band practising through the wall: boom and nothing else
    x = speaker(60, 1.0, 600, 0.8, 2, [(110, 1.5, 2)])
    return comb(x, [2.0, 4.4], [0.3, 0.15])


def bucket():
    # a 5-gallon bucket over the speaker: hollow, plasticky, a pitched boom at 210
    x = speaker(120, 1.0, 3400, 0.8, 2, [(210, 8, 13), (1900, 3, -8)])
    return feedback_comb(x, 1.15, 0.7, 0.45)


def ghost():
    # an empty slanted 4x12 with no speakers at all and something inside anyway
    x = speaker(100, 1.0, 2600, 0.9, 2)
    y = comb(x, [0.21, 0.43, 0.67, 0.89], [-0.95, 0.8, -0.6, 0.4])
    return y + rattle(30, (0.002, 0.018), (0.5, 5), (300, 2200), 0.1)


def drainpipe():
    # playing down a 1.6 m drainpipe: a stack of tube notes
    x = speaker(150, 0.9, 4500, 0.8, 2)
    p = pipe_modes(1.6, 16, True, 0.08, 0.8)
    return x * 0.5 + filt(p, ('hp', 90, 0.7)) * 0.5 + comb(x, [9.3, 18.6], [0.45, 0.2])


def glass_jar():
    # a mason jar on the cone
    x = speaker(250, 0.9, 6000, 0.8, 1)
    m = modes([1630, 2450, 3720, 4980, 6400, 8100], [0.16, 0.13, 0.11, 0.09, 0.07, 0.06], [0.25, 0.2, 0.15, 0.12, 0.08, 0.06])
    return x + m * 0.4


def grain_bin():
    # the big corrugated steel bin out past the barn: metal ring and a slapback off the far wall
    x = speaker(90, 1.0, 5200, 0.8, 2)
    m = modes(np.geomspace(240, 5200, 26) * RNG.uniform(0.97, 1.03, 26), [0.2] * 26, [0.14] * 26)
    return feedback_comb(x + m * 0.9, 7.8, 0.75, 0.3)


def storm_cellar():
    # where you go when the sirens go off: concrete, low ceiling, everything ringing at 130
    x = speaker(80, 0.9, 3200, 0.8, 2, [(130, 2.5, 5), (900, 1.5, 4)])
    return feedback_comb(x + box_modes(2.4, 2.1, 1.9, 30, 0.025) * 0.02, 5.6, 0.6, 0.65)


def gutted():
    # an 8x10 with every speaker but one pulled out: thin, honking, buzzing, metallic. atrocious on purpose
    x = speaker(180, 2.0, 3800, 1.4, 2, [(900, 8, 14), (1400, 3, -20), (2200, 10, 12)])
    x = feedback_comb(x, 2.9, -0.78, 0.15)
    return x + rattle(30, (0.001, 0.018), (0.4, 3), (600, 6000), 0.14) + clicks(40, level=0.1, band=(400, 8000))


# ---- the distant family (0.5): the band, from somewhere else

def upstairs():
    # the band's in the basement and you're in the kitchen: the floor joists boom, the rest is gone
    x = speaker(45, 0.9, 400, 1.1, 3, [(70, 2.2, 7), (140, 2, 4)])
    return comb(x, [3.1, 7.4], [0.35, -0.2]) + rattle(5, (0.003, 0.016), (1, 4), (150, 600), 0.02)


def parking_lot():
    # outside the venue: the door leaks the low-mids, the gap under it leaks a sliver of top, a car beside you
    x = speaker(90, 0.8, 1400, 1.0, 3, [(160, 2, 4), (700, 1.5, 3)])
    gap = filt(impulse(), ('bp', 3200, 4.0)) * 0.25
    return comb(x + gap, [2.6, 5.9, 11.3], [0.4, 0.25, 0.15])


def closet():
    # in the closet with the winter coats: muffled but close, a small boxy room
    x = speaker(70, 1.0, 1300, 0.9, 2, [(300, 1.5, 3), (2500, 2, -8)])
    return x + filt(box_modes(1.0, 0.65, 2.4, 20, 0.02), ('lp', 1600, 0.7)) * 0.08


def next_lane():
    # a car stereo in the next lane at a red light: two windows of glass, the trunk booming, the mirror buzzing
    x = speaker(35, 0.9, 260, 1.3, 3, [(62, 5, 12), (110, 3, 4)])
    return x + rattle(10, (0.002, 0.018), (0.6, 2.5), (900, 3000), 0.03)


def bathroom():
    # the venue bathroom during the set: the main room through the door, the tiles flutter
    x = speaker(110, 0.9, 1900, 1.0, 2, [(500, 1.2, 3)])
    return feedback_comb(x, 4.3, 0.62, 0.15) + filt(feedback_comb(impulse(), 2.9, 0.5, 0.05), ('hp', 1500, 0.7)) * 0.05


def motel_wall():
    # the band in the next room of the motel: thin wall, a hum of the AC unit's panel
    x = speaker(140, 1.2, 560, 1.2, 3, [(220, 2.5, 7), (380, 3, -5)])
    return x + modes([220, 440, 660], [0.05, 0.04, 0.03], [0.03, 0.02, 0.012])


def block_party():
    # the block party, half a mile off: the air ate the top, the street bounces it back
    x = speaker(70, 0.8, 650, 0.8, 3, [(120, 1.5, 3)])
    return comb(x, [0.9, 6.2, 12.8, 17.5], [-0.6, 0.3, 0.2, 0.12])


def the_bus():
    # somebody's headphones three seats back: no bass, all tin
    x = speaker(900, 1.2, 6500, 1.2, 2, [(2800, 3, 10), (4600, 4, 6)])
    return comb(x, [0.18, 3.4], [0.5, 0.2])


def piano():
    # a speaker inside an upright piano with the sustain pedal down: every string rings along
    x = speaker(80, 0.9, 5200, 0.8, 2)
    notes = 55 * 2 ** (np.arange(0, 48, 2.5) / 12)
    fr = np.concatenate([notes * k for k in (1, 2, 3, 4)])
    fr = fr[(fr > 60) & (fr < 5000)]; fr = fr * RNG.uniform(0.998, 1.002, len(fr))
    m = modes(fr, [0.22] * len(fr), [0.1 / (1 + f / 800) for f in fr])
    return x + m * 0.7


def snare():
    # a speaker under the snare drum: the heads ring, the wires buzz on everything
    x = speaker(120, 1.0, 6000, 0.8, 2, [(190, 3, 6), (330, 3, 4)])
    x += modes([190, 332, 455, 570], [0.04, 0.035, 0.03, 0.025], [0.12, 0.09, 0.06, 0.05])
    return x + rattle(40, (0.0005, 0.018), (0.5, 2.5), (2500, 9000), 0.12)


CABS = [
    # (the 4 characters the home screen shows above the name where JOYO shows the size, the name, the builder)
    # slots 1-3: honest cabs
    ('4x12', 'HONEST', honest),
    ('BRIT', 'SUNDAY BEST', sunday_best),
    ('2x12', 'BACK PORCH', back_porch),
    # 4-13: the band, from somewhere else
    ('wall', 'NEXT ROOM', next_room),
    ('shh!', 'PILLOW FORT', pillow_fort),
    ('flr!', 'UPSTAIRS', upstairs),
    ('lot!', 'PARKING LOT', parking_lot),
    ('coat', 'CLOSET', closet),
    ('beep', 'NEXT LANE', next_lane),
    ('tile', 'BATHROOM', bathroom),
    ('zzz!', 'MOTEL WALL', motel_wall),
    ('far!', 'BLOCK PARTY', block_party),
    ('bus!', 'THE BUS', the_bus),
    # 14-30: wrecked, or never a cab (21-30 are JOYO's user-IR slots: load your own over them any time)
    ('soup', 'TIN CAN', tin_can),
    ('rot!', 'MOLDY', moldy),
    ('snow', 'TV SPEAKER', tv_speaker),
    ('hot!', 'CHARRED', charred),
    ('ring', 'PARTY LINE', party_line),
    ('rfd1', 'MAILBOX', mailbox),
    ('rip!', 'TORN', torn_412),
    ('wet!', 'FLOODED', waterlogged),
    ('5gal', 'BUCKET', bucket),
    ('boo!', 'GHOST', ghost),
    ('pipe', 'DRAINPIPE', drainpipe),
    ('jar!', 'GLASS JAR', glass_jar),
    ('bin!', 'GRAIN BIN', grain_bin),
    ('run!', 'CELLAR', storm_cellar),
    ('jam!', 'PIANO', piano),
    ('bzzz', 'SNARE', snare),
    ('gone', 'GUTTED', gutted),
]


def build_all():
    out = []
    global RNG
    for size, name, fn in CABS:
        RNG = np.random.default_rng(12121 + sum(name.encode()))   # each cab's randomness is its own, so reordering changes nothing
        x, capped = normalise(fn()); out.append((size, name, x, capped))
    return out


def to_jo_bytes(x):
    """24-bit big-endian signed, 1024 samples = 3072 bytes, as the Cab Box stores its factory cabs."""
    v = np.clip(np.round(x * 2 ** 23), -2 ** 23, 2 ** 23 - 1).astype(np.int64) & 0xFFFFFF
    return bytes(b for s in v for b in ((s >> 16) & 255, (s >> 8) & 255, s & 255))


if __name__ == '__main__':
    import sys, demo
    if len(sys.argv) < 2:
        sys.exit('usage: python3 ghr_irs.py JOYO_CAB_BOX_V1.1.0.jo   (your own copy of JOYO\'s firmware: its 20 factory cabs are the yardstick)')
    F = demo.irs(open(sys.argv[1], 'rb').read(), 20)
    fl = [loudness(ir) for ir in F]; TARGET = float(np.mean(fl))
    print('JOYO cabs: loudness', round(TARGET, 4), 'spread dB', round(float(np.std(20 * np.log10(fl))), 2))
    for size, name, x, capped in build_all():
        sp = np.abs(np.fft.rfft(x, 8192))
        print(f'{name:14s} {size:5s} peak {np.abs(x).max():.3f}  loud {20*np.log10(loudness(x)/TARGET):+5.1f} dB  max gain {20*np.log10(sp.max()):5.1f} dB', 'CAPPED' if capped else '')
