"""The GHR Cab Box boot screen (0.8): the GHR torn up, zalgo drips leaking out of the letters, the line under the
name turned into half-corrupted code. Built on art/boot_0.3.png; needs Pillow with raqm (for the stacked marks)."""
import random, numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops
from zalgo import zalgo
import os, ghr_paths
SANS = ghr_paths.font('DejaVuSans.ttf'); MONO = ghr_paths.font('DejaVuSansMono.ttf')
F = lambda p, s: ImageFont.truetype(p, s)
base = Image.open(os.path.join(ghr_paths.ART, 'boot_0.3.png')).convert('RGB')
BLOCKS = '░▒▓█▌▐▀▄■□▪▫'

def corrupt(s, r, p):
    return ''.join(r.choice(BLOCKS) if c != ' ' and r.random() < p else c for c in s)

def hexline(r, n):
    return ' '.join('%02x' % r.randint(0, 255) for _ in range(n))

def slices(a, r, n, rows, maxdx, tint=0):
    for _ in range(n):
        h = r.randint(1, 4); y = r.randint(rows[0], rows[1] - h); dx = r.choice([-1, 1]) * r.randint(2, maxdx)
        a[y:y + h] = np.roll(a[y:y + h], dx, axis=1)
        if tint and r.random() < 0.5:
            c = r.choice([0, 2]); a[y:y + h, :, c] = np.clip(a[y:y + h, :, c] + tint, 0, 255)
    return a

def make(seed, heavy=0, look='green', drip=1.0):
    r = random.Random(seed)
    a = np.asarray(base).astype(np.int16).copy()
    a = slices(a, r, 8 + 8 * heavy, (30, 120), 5 + 6 * heavy, tint=45)          # tears through the GHR
    bg = np.asarray(base)[128:148]
    for y in range(150, 240): a[y] = bg[(y - 150) % 20]                           # clear the lower part
    col = (120, 255, 160); dim = (45, 120, 75); white = (215, 255, 225)
    layer = Image.new('RGB', (320, 240)); d = ImageDraw.Draw(layer)
    # drips out of the bottom of the letters (dotless i's hidden inside the letters' feet)
    for x0, x1 in [(36, 104), (124, 196), (208, 290)]:
        for k in range(r.randint(1, 2 + heavy)):
            x = r.randint(x0, x1 - 20)
            n = r.randint(2, 4 + 2 * heavy)
            z = zalgo('ı' * n, up=(0, 0), down=(int(8 * drip), int((22 + 14 * heavy) * drip)), mid=(0, 0), seed=r.randint(0, 9999))
            xy = (x, 98 + r.randint(0, 6))
            d.text(xy, z, font=F(SANS, 11), fill=col)
            d.text(xy, 'ı' * n, font=F(SANS, 11), fill=(0, 0, 0))     # the i's go: only the drips stay
    # the name, spaced like before, a few marks hanging off it
    name = 'G E R B I L H A M S T E R   R E C O R D S'
    d.text((160, 163), zalgo(name, up=(0, 1), down=(0, 1 + heavy), mid=(0, 0), seed=seed), font=F(SANS, 9), fill=(150, 225, 180), anchor='mm')
    # the line: now a line of the pedal's own code, half corrupted
    d.text((5, 178), corrupt('0x08013134  ' + hexline(r, 15), r, 0.08 + 0.1 * heavy), font=F(MONO, 9), fill=dim)
    d.text((160, 199), zalgo('cab box, rewired', up=(0, heavy), down=(0, heavy), mid=(0, 0), seed=seed + 7), font=F(SANS, 12), fill=white, anchor='mm')
    d.text((5, 217), corrupt('0x000E0000  ' + hexline(r, 15), r, 0.08 + 0.1 * heavy), font=F(MONO, 9), fill=(30, 85, 55))
    d.text((5, 230), corrupt('cab box 0.8 . wobble, strings, reverb, rattle, lights, eek', r, 0.03 + 0.05 * heavy), font=F(MONO, 9), fill=(70, 125, 92))
    la = np.asarray(ImageChops.add(layer, layer.filter(ImageFilter.GaussianBlur(1.2)).point(lambda v: int(v * 0.55)))).astype(np.int16)
    la = slices(la, r, 3 + 4 * heavy, (170, 236), 5 + 8 * heavy)
    a = np.clip(a + la, 0, 255)
    # rgb split
    o = a.copy(); s = 1 + heavy; o[..., 0] = np.roll(a[..., 0], -s, 1); o[..., 2] = np.roll(a[..., 2], s, 1); a = o
    if heavy:   # datamosh: blocks copied from nearby
        for _ in range(6 + 4 * heavy):
            w, h = r.choice([8, 16, 24, 32]), r.choice([4, 8]); x, y = r.randint(0, 320 - w), r.randint(24, 232 - h)
            sx = min(320 - w, max(0, x + r.randint(-28, 28))); sy = min(240 - h, max(0, y + r.randint(-10, 10)))
            a[y:y + h, x:x + w] = a[sy:sy + h, sx:sx + w]
    a = a.astype(np.float32); a[1::2] *= 0.84
    if look == 'vapor':
        g = a.mean(2)
        a = np.dstack([np.clip(g * 1.25 + 18, 0, 255), np.clip(a[..., 1] * 0.35 + 6, 0, 255), np.clip(g * 1.1 + 34, 0, 255)])
        a[..., 1] += np.where(a[..., 0] > 160, 60, 0)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))

if __name__ == '__main__':
    # python3 ghr_boot_glitch.py            -> art/boot_0.8.png (the one in the firmware: "B")
    # python3 ghr_boot_glitch.py --mocks    -> the three mockups Dane picked from (A light, B heavy, C vaporwave)
    import sys
    if '--mocks' in sys.argv:
        ims = {'A': make(3, 0), 'B': make(5, 1), 'C': make(5, 1, 'vapor')}
        for k, im in ims.items(): im.save(f'boot_mock_{k}.png')
    else:
        make(5, 1).save(os.path.join(ghr_paths.ART, 'boot_0.8.png'))
