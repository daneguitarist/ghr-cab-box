"""GHR Cab Box 0.8: the pictures, destroyed. Tears, datamosh blocks, crushed macroblocks, a bigger RGB split, and
bright pixels dripping down like zalgo text, over the 0.7 pictures. The 2-pixel frame stays exactly the screen
colour, so the pictures still sit in JOYO's home screen without a seam. Same seed, same damage, every build."""
import random
import numpy as np
from PIL import Image

import ghr_art
W, H = ghr_art.W, ghr_art.H
BG = np.array(ghr_art.BG, np.int16)
AMOUNT = 1.6                    # Dane picked the heaviest of the three mockups ("more destroyed")


def destroy(im, seed, amt=1.0):
    r = random.Random(seed)
    a = np.asarray(im.convert('RGB')).astype(np.int16)
    isbg = lambda x: np.abs(x - BG).sum(-1) <= 18
    m = ~isbg(a)
    o = a.copy()
    # 1. a bigger RGB split
    s = 1 + int(round(amt))
    o[:, :-s, 0] = np.where(m[:, :-s] | m[:, s:], a[:, s:, 0], o[:, :-s, 0])
    o[:, s:, 2] = np.where(m[:, s:] | m[:, :-s], a[:, :-s, 2], o[:, s:, 2])
    # 2. crushed macroblocks (like a bad video frame)
    for _ in range(int(r.uniform(3, 7) * amt)):
        bs = r.choice([4, 4, 8]); x = r.randrange(2, W - bs - 2, bs); y = r.randrange(2, H - bs - 2, bs)
        blk = o[y:y + bs, x:x + bs]
        if (~isbg(blk)).mean() > 0.3: o[y:y + bs, x:x + bs] = blk.reshape(-1, 3).mean(0).astype(np.int16)
    # 3. datamosh: blocks copied from a little way off
    for _ in range(int(r.uniform(3, 6) * amt)):
        w, h = r.choice([8, 12, 16, 24]), r.choice([3, 4, 6, 8]); x, y = r.randint(2, W - w - 2), r.randint(2, H - h - 2)
        sx = min(W - w - 2, max(2, x + r.randint(-14, 14))); sy = min(H - h - 2, max(2, y + r.randint(-8, 8)))
        o[y:y + h, x:x + w] = o[sy:sy + h, sx:sx + w].copy()
    # 4. tears: bands slid sideways, the gap filled with screen colour
    for _ in range(int(r.uniform(4, 8) * amt)):
        h = r.randint(1, 5); y = r.randint(3, H - h - 3); dx = r.choice([-1, 1]) * r.randint(3, int(6 + 10 * amt))
        band = o[y:y + h, 2:W - 2].copy(); moved = np.roll(band, dx, axis=1)
        if dx > 0: moved[:, :dx] = BG
        else: moved[:, dx:] = BG
        o[y:y + h, 2:W - 2] = moved
        if r.random() < 0.35: o[y:y + h, 2:W - 2, r.choice([0, 1, 2])] += 40
    # 5. drips: bright pixels smear down like the zalgo text
    mm = ~isbg(o)
    lum = o.sum(-1)
    for _ in range(int(r.uniform(5, 10) * amt)):
        xs = np.nonzero(mm.any(0))[0]
        if not len(xs): break
        x = int(r.choice(xs)); ys = np.nonzero(mm[:, x])[0]
        y = int(ys[np.argmax(lum[ys, x])]) if r.random() < 0.6 else int(r.choice(ys))
        L = r.randint(6, int(10 + 22 * amt)); c = o[y, x].copy()
        for k in range(1, L):
            yy = y + k
            if yy >= H - 2: break
            if r.random() < 0.18: continue                          # broken, like stacked marks
            f = 1 - k / L
            o[yy, x] = np.clip(o[yy, x] * (1 - f) + c * f, 0, 255)
    # 6. a dead row or two, and a row of garbage pixels
    for _ in range(r.randint(0, 2)):
        y = r.randint(4, H - 5); x0 = r.randint(2, 60); x1 = r.randint(x0 + 10, W - 2); o[y, x0:x1] = (8, 8, 12)
    if r.random() < 0.7 * amt:
        y = r.randint(4, H - 5); x0 = r.randint(2, 50); x1 = r.randint(x0 + 15, W - 2)
        g = np.array([r.choice([(255, 60, 200), (60, 255, 230), (250, 250, 250), (20, 20, 20), (120, 255, 120)]) for _ in range(x1 - x0)])
        o[y, x0:x1] = g
    # 7. scanlines over everything that isn't screen colour
    m2 = ~isbg(o); o = o.astype(np.float32); o[1::2][m2[1::2]] *= 0.8
    o = np.clip(o, 0, 255).astype(np.uint8)
    o[:2] = BG; o[-2:] = BG; o[:, :2] = BG; o[:, -2:] = BG
    return Image.fromarray(o)



def damage_props(base, var, seed, amt=AMOUNT):
    """A preset's own things (the cat, the cone...) get the same weather, but only where they are, so the preset's
    patch stays small and the picture around it is exactly its cab's."""
    if amt <= 0:
        return var
    r = random.Random(seed)
    b = np.asarray(base.convert('RGB')).astype(np.int16); v = np.asarray(var.convert('RGB')).astype(np.int16)
    diff = np.abs(b - v).sum(-1) > 0
    if not diff.any():
        return var
    ys, xs = np.nonzero(diff)
    y0, y1, x0, x1 = max(2, ys.min() - 1), min(H - 2, ys.max() + 2), max(2, xs.min() - 2), min(W - 2, xs.max() + 3)
    o = v.copy()
    box = (slice(y0, y1), slice(x0, x1))
    m = np.zeros_like(diff); m[box] = diff[box]
    # rgb split, only off the prop's own pixels
    s = 1 + int(round(amt))
    sh = np.zeros_like(m); sh[:, :-s] = m[:, s:]; sh2 = np.zeros_like(m); sh2[:, s:] = m[:, :-s]
    o[:, :-s, 0] = np.where(m[:, s:] & (sh | m)[:, :-s], v[:, s:, 0], o[:, :-s, 0])
    o[:, s:, 2] = np.where(m[:, :-s] & (sh2 | m)[:, s:], v[:, :-s, 2], o[:, s:, 2])
    # a tear or two inside the prop's box
    for _ in range(r.randint(0, 2)):
        if y1 - y0 < 3: break
        h = r.randint(1, 2); y = r.randint(y0, y1 - h); dx = r.choice([-1, 1]) * r.randint(1, 4)
        o[y:y + h, x0:x1] = np.roll(o[y:y + h, x0:x1], dx, axis=1)
    o = o.astype(np.float32)
    rows = np.zeros(H, bool); rows[1::2] = True
    sc = m & rows[:, None]
    o[sc] *= 0.82
    o = np.clip(o, 0, 255).astype(np.uint8)
    out = np.asarray(var.convert('RGB')).copy()
    out[box] = o[box]
    return Image.fromarray(out)
