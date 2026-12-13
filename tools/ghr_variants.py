"""All the pictures for 0.5: 31 cab pictures and the 128 presets' pictures, in 8 bits a pixel on one shared
256-colour palette, and each preset's picture stored as the small patch where it differs from its cab's."""
import numpy as np
from PIL import Image

import ghr_art
import ghr_props
import ghr_glitch

BG565 = ghr_art.BG565


def rgb_to_565(a):
    a = a.astype(np.uint16)
    return ((a[..., 0] >> 3) << 11) | ((a[..., 1] >> 2) << 5) | (a[..., 2] >> 3)


def from565(v):
    v = np.asarray(v).astype(np.uint32)
    return np.stack([((v >> 11) & 31) * 255 // 31, ((v >> 5) & 63) * 255 // 63, (v & 31) * 255 // 31], -1).astype(np.uint8)


def render(presets):
    bases = [ghr_glitch.destroy(b, 300 + i, ghr_glitch.AMOUNT) if ghr_glitch.AMOUNT > 0 else b
             for i, b in enumerate(ghr_art.build_all())]
    variants = []
    for i, (ci, pl, _) in enumerate(presets):
        if not pl:
            variants.append(None); continue
        v = ghr_props.compose(bases[ci], 1000 + i, pl)
        variants.append(ghr_glitch.damage_props(bases[ci], v, 2000 + i))
    return bases, variants


def palette(images):
    """One 256-colour palette for everything; the screen's own background colour is in it exactly."""
    strip = np.concatenate([np.asarray(im.convert('RGB')) for im in images], 0)
    q = Image.fromarray(strip).quantize(255, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    pal = np.array(q.getpalette()[:255 * 3]).reshape(-1, 3)
    out = [BG565]
    for c in rgb_to_565(pal):
        if int(c) not in out:
            out.append(int(c))
    out = out[:256]
    return out + [0] * (256 - len(out))


def index(im, pal565):
    """Pick the nearest palette colour for every pixel (in 565, as the screen will show it)."""
    pr = from565(pal565).astype(np.int32)
    a = np.asarray(im.convert('RGB')).astype(np.int32)
    flat = a.reshape(-1, 3)
    out = np.empty(len(flat), np.uint8)
    for s in range(0, len(flat), 4096):
        d = ((flat[s:s + 4096, None, :] - pr[None]) ** 2).sum(2)
        out[s:s + 4096] = d.argmin(1)
    out = out.reshape(a.shape[:2])
    out[:2] = 0; out[-2:] = 0; out[:, :2] = 0; out[:, -2:] = 0       # the frame is exactly the screen colour
    bg = (np.abs(a - np.array(ghr_art.BG)).sum(2) == 0)
    out[bg] = 0
    return out


def patch(base_idx, var_idx):
    """The rectangle where a preset's picture differs from its cab's: (x, y, w, h, pixels)."""
    diff = base_idx != var_idx
    if not diff.any():
        return None
    ys, xs = np.nonzero(diff)
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    return int(x0), int(y0), int(x1 - x0), int(y1 - y0), var_idx[y0:y1, x0:x1].tobytes()


def build(presets):
    """-> palette, the cab pictures (indexed), each preset's patch, the pictures, the presets' pictures, and the
    secret hamster wheel (indexed; it shares the palette)."""
    bases, variants = render(presets)
    ham = ghr_art.hamster_wheel()
    if ghr_glitch.AMOUNT > 0:
        ham = ghr_glitch.destroy(ham, 299, ghr_glitch.AMOUNT)
    pal = palette(bases + [v for v in variants if v is not None] + [ham])
    base_idx = [index(b, pal) for b in bases]
    patches = []
    for (ci, pl, _), v in zip(presets, variants):
        patches.append(None if v is None else patch(base_idx[ci], index(v, pal)))
    return pal, base_idx, patches, bases, variants, index(ham, pal)


def show(pal, idx):
    return Image.fromarray(from565(np.array(pal)[idx]))
