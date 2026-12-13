"""Fit a chain of filters (high-pass, two low-passes, a handful of peaks) to a target cab curve written by hand
(dB at given frequencies, typical of the kind of cab), so the 'good' GHR cabs come out as minimum-phase IRs."""
import numpy as np
from scipy import optimize, signal
import ghr_irs as G

FR = np.geomspace(50, 14000, 160)


def chain(p, npk):
    st = [('hp', p[0], p[1]), ('lp', p[2], p[3]), ('lp', p[4], p[5])]
    for k in range(npk):
        st.append(('peak', p[6 + 3 * k], p[7 + 3 * k], p[8 + 3 * k]))
    return st


def resp(st):
    h = np.ones(len(FR), complex)
    for s in st:
        b, a = G.biquad(*s)
        _, hh = signal.freqz(b, a, worN=FR, fs=G.SR); h *= hh
    return 20 * np.log10(np.abs(h) + 1e-12)


def fit(target, npk=7, seed=0):
    tf, td = zip(*sorted(target.items()))
    want = np.interp(np.log(FR), np.log(tf), td)
    r = np.random.default_rng(seed)
    pk_f = np.geomspace(120, 5000, npk)
    p0 = [75, 1.0, 5500, 0.8, 7000, 0.7] + [v for f in pk_f for v in (f, 1.5, 0.0)]
    lo = [40, 0.5, 2500, 0.5, 3000, 0.5] + [v for f in pk_f for v in (60, 0.4, -18)]
    hi = [200, 2.5, 9000, 2.0, 12000, 2.0] + [v for f in pk_f for v in (9000, 8, 18)]

    def err(p):
        d = resp(chain(p, npk)); off = np.mean(d - want)
        return d - off - want
    res = optimize.least_squares(err, p0, bounds=(lo, hi), max_nfev=4000)
    st = chain(res.x, npk)
    return st, float(np.sqrt(np.mean(err(res.x) ** 2)))


TARGETS = {
    'honest': {50: -10, 60: -6, 80: 2, 100: 4.5, 120: 5, 180: 4, 250: 3.5, 400: 2, 600: 0.5, 800: -0.5, 1000: -1.5,
               1400: -2.5, 1800: -1, 2200: 1, 2600: 2, 3000: 0.5, 3400: -1.5, 4000: -1, 4500: -2.5, 5000: -6, 6000: -11,
               7000: -17, 8000: -24, 10000: -32, 14000: -40},
    'sunday_best': {50: -9, 60: -5, 80: 2.5, 110: 4.5, 160: 4, 250: 3.5, 400: 3, 700: 2, 1000: 2, 1300: 1.5, 1800: 1,
                    2200: 1.5, 2800: 0, 3400: -2.5, 4000: -5, 5000: -10, 6000: -16, 8000: -28, 10000: -35, 14000: -42},
    'back_porch': {50: -16, 60: -10, 80: -4, 100: -1, 150: 1, 250: 1, 400: 0, 700: 0, 1000: 0.5, 1500: 0.5, 2000: 1.5,
                   2800: 3, 3500: 3.5, 4200: 2, 5000: -1.5, 6000: -6, 7000: -11, 8000: -18, 10000: -28, 14000: -38},
}

if __name__ == '__main__':
    for k, t in TARGETS.items():
        st, e = fit(t)
        print(k, 'rms error dB', round(e, 2))
        print('    ' + repr([tuple(round(float(v), 3) if isinstance(v, (float, np.floating)) else v for v in s) for s in st]))
