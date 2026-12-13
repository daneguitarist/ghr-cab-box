"""The 21 GHR cab pictures for the Cab Box home screen (120 x 124, RGB565).

Same line language as JOYO's own drawings (white double outlines, navy speakers on the home screen's
blue-grey), three good, clean cabs to start from, then every cab is wrecked or is something that was never a cab. Drawn at 4x and scaled down.
Picture n is shown for factory cab n+1; picture 20 is shown for every user IR slot.
"""
import math
import random

from PIL import Image, ImageDraw, ImageFilter

W, H, SS = 120, 124, 4
BG = (51, 54, 79)          # JOYO's home screen colour 0x4F3633 (emWin's 0xBBGGRR)
BG565 = ((BG[0] >> 3) << 11) | ((BG[1] >> 2) << 5) | (BG[2] >> 3)
WHITE = (236, 239, 247)
DIM = (150, 156, 190)
NAVY = (27, 31, 59)
RING = (66, 72, 118)
DARK = (20, 22, 38)
RUST = (190, 96, 42)
MOLD = (112, 168, 74)
MOLD2 = (160, 200, 96)
WATER = (64, 122, 204)
WATER2 = (120, 176, 236)
FIRE = (255, 138, 40)
FIRE2 = (255, 214, 96)
CHAR = (24, 21, 24)
CARD = (190, 148, 92)
CARD2 = (150, 112, 66)
WOOD = (128, 84, 50)
WOOD2 = (92, 58, 34)
STEEL = (170, 176, 190)
STEEL2 = (120, 126, 140)
GREEN = (92, 255, 150)      # GHR green, sparingly
RED = (220, 64, 64)
YELLOW = (240, 210, 80)
GLASS = (150, 200, 210)


class Pic:
    def __init__(self, seed):
        self.im = Image.new('RGB', (W * SS, H * SS), BG)
        self.d = ImageDraw.Draw(self.im)
        self.r = random.Random(seed)

    @staticmethod
    def s(v):
        return v * SS

    def P(self, pts):
        return [(x * SS, y * SS) for x, y in pts]

    def line(self, pts, col=WHITE, w=1.6):
        self.d.line(self.P(pts), fill=col, width=max(1, int(w * SS)), joint='curve')

    def poly(self, pts, fill=None, outline=None, w=1.4):
        self.d.polygon(self.P(pts), fill=fill)
        if outline:
            self.line(list(pts) + [pts[0]], outline, w)

    def rect(self, x0, y0, x1, y1, fill=None, outline=None, w=1.4):
        self.poly([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], fill, outline, w)

    def ell(self, cx, cy, rx, ry, fill=None, outline=None, w=1.2):
        self.d.ellipse([self.s(cx - rx), self.s(cy - ry), self.s(cx + rx), self.s(cy + ry)], fill=fill,
                       outline=outline, width=int(w * SS) if outline else 0)

    def cab(self, x0, y0, x1, y1, slant=0, gap=3):
        """JOYO's cabinet: a double white outline, the top corners cut when slant."""
        if slant:
            self.line([(x0, y0 + slant), (x0 + slant, y0), (x1 - slant, y0), (x1, y0 + slant), (x1, y1), (x0, y1),
                       (x0, y0 + slant)], WHITE, 1.8)
        else:
            self.rect(x0, y0, x1, y1, None, WHITE, 1.8)
        self.rect(x0 + gap, y0 + gap + (slant and 2), x1 - gap, y1 - gap, None, WHITE, 1.0)

    def speaker(self, cx, cy, r, state='ok'):
        if state == 'gone':
            self.jag_hole(cx, cy, r * 0.95, DARK)
            return
        self.ell(cx, cy, r, r, NAVY, RING, 1.0)
        self.ell(cx, cy, r * 0.78, r * 0.78, None, RING, 0.8)
        self.ell(cx, cy, r * 0.28, r * 0.28, (40, 46, 84), RING, 0.8)
        if state == 'torn':
            self.jag_hole(cx + r * 0.1, cy - r * 0.05, r * 0.55, DARK, spikes=9)
        if state == 'burnt':
            self.ell(cx, cy, r, r, CHAR)
            self.jag_hole(cx, cy, r * 0.6, (8, 6, 8), spikes=11)
            for _ in range(5):
                a = self.r.uniform(0, 6.28); rr = self.r.uniform(0.6, 0.95) * r
                self.ell(cx + math.cos(a) * rr, cy + math.sin(a) * rr, 0.9, 0.9, FIRE if self.r.random() < .6 else FIRE2)
        if state == 'moldy':
            for _ in range(7):
                a = self.r.uniform(0, 6.28); rr = self.r.uniform(0, 0.85) * r
                self.fuzz(cx + math.cos(a) * rr, cy + math.sin(a) * rr, self.r.uniform(1.4, 3.2))

    def jag_hole(self, cx, cy, r, col, spikes=12, rough=0.35):
        pts = []
        for i in range(spikes * 2):
            a = i * math.pi / spikes + self.r.uniform(-0.1, 0.1)
            rr = r * (1 - rough * (i % 2) * self.r.uniform(0.5, 1.2))
            pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr))
        self.poly(pts, col)

    def fuzz(self, cx, cy, r):
        for _ in range(int(6 + r * 4)):
            a = self.r.uniform(0, 6.28); rr = self.r.uniform(0, r)
            self.ell(cx + math.cos(a) * rr, cy + math.sin(a) * rr, self.r.uniform(0.4, 1.0), self.r.uniform(0.4, 1.0),
                     MOLD if self.r.random() < 0.6 else MOLD2)

    def crack(self, x, y, length, angle, col=DARK, w=1.0, branch=True):
        pts = [(x, y)]
        for _ in range(int(length / 3)):
            angle += self.r.uniform(-0.6, 0.6)
            x += math.cos(angle) * 3; y += math.sin(angle) * 3; pts.append((x, y))
            if branch and self.r.random() < 0.12:
                self.crack(x, y, length * 0.3, angle + self.r.choice([-1, 1]) * 0.9, col, w * 0.7, False)
        self.line(pts, col, w)

    def wire(self, pts, col=RED, w=0.9):
        """A dangling wire through the given points (a smooth sag)."""
        out = []
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            for t in range(9):
                u = t / 8; sag = math.sin(u * math.pi) * 3
                out.append((ax + (bx - ax) * u, ay + (by - ay) * u + sag))
        self.line(out, col, w)

    def debris(self, n, x0=6, x1=114, y0=104, y1=120, cols=(DIM, WHITE, DARK)):
        for _ in range(n):
            x = self.r.uniform(x0, x1); y = self.r.uniform(y0, y1); s = self.r.uniform(0.6, 1.8)
            self.poly([(x, y - s), (x + s * 1.2, y + s * 0.4), (x - s, y + s * 0.8)], self.r.choice(cols))

    def floor(self, y=112, x0=10, x1=110):
        self.line([(x0, y), (x1, y)], DIM, 0.8)

    def text(self, x, y, s, col=WHITE, size=7):
        from PIL import ImageFont
        f = ImageFont.truetype(__import__('ghr_paths').font('DejaVuSans-Bold.ttf'), int(size * SS))
        self.d.text((x * SS, y * SS), s, fill=col, font=f, anchor='mm')

    def done(self, rot=1.0):
        im = degrade(self.im.resize((W, H), Image.LANCZOS), self.r, rot)
        # the outer frame stays exactly the screen colour so the picture sits in the home screen without a seam
        px = im.load()
        for x in range(W):
            for y in (0, 1, H - 2, H - 1):
                px[x, y] = BG
        for y in range(H):
            for x in (0, 1, W - 2, W - 1):
                px[x, y] = BG
        return im


def degrade(im, r, amount=1.0):
    """Make it look like it went through the same weather as the cabs: RGB split, glitch slices, scanlines,
    grain, dead pixels. Only touches the drawing; the screen-colour background stays exactly the screen colour."""
    import numpy as np
    a = np.asarray(im).astype(np.int16)
    bg = np.array(BG, np.int16)
    content = np.abs(a - bg).sum(2) > 18
    # grow the mask a pixel so the fringes have somewhere to go
    m = content.copy(); m[1:] |= content[:-1]; m[:-1] |= content[1:]; m[:, 1:] |= content[:, :-1]; m[:, :-1] |= content[:, 1:]
    out = a.copy()
    # RGB split: red one pixel left, blue one pixel right
    out[:, :-1, 0] = np.where(m[:, :-1], a[:, 1:, 0], out[:, :-1, 0])
    out[:, 1:, 2] = np.where(m[:, 1:], a[:, :-1, 2], out[:, 1:, 2])
    # glitch slices: a few bands of rows slid sideways
    ys, xs = np.nonzero(content)
    if len(ys):
        y0, y1 = ys.min(), ys.max(); x0, x1 = max(2, xs.min() - 6), min(W - 2, xs.max() + 7)
        for _ in range(int(r.uniform(2, 5) * amount)):
            h = r.randint(1, 4); y = r.randint(y0, max(y0, y1 - h)); dx = r.choice([-1, 1]) * r.randint(2, 6)
            band = out[y:y + h, x0:x1].copy()
            moved = np.roll(band, dx, axis=1)
            keep = np.abs(moved - bg).sum(2) > 18
            out[y:y + h, x0:x1] = np.where(keep[..., None], moved, bg)
            if r.random() < 0.4:
                sl = out[y:y + h, x0:x1]; k = np.abs(sl - bg).sum(2) > 18
                sl[..., 1] = np.where(k, np.clip(sl[..., 1] + 30, 0, 255), sl[..., 1])
    m2 = np.abs(out - bg).sum(2) > 18
    # scanlines and grain on the drawing only
    out[::2][m2[::2]] = (out[::2][m2[::2]] * 0.86).astype(np.int16)
    noise = np.random.default_rng(r.randint(0, 1 << 30)).integers(-14, 15, out.shape[:2])
    out[m2] = np.clip(out[m2] + noise[m2][:, None], 0, 255)
    # dead pixels: a few holes punched out, a couple stuck green
    for _ in range(int(14 * amount)):
        yy, xx = r.randint(2, H - 3), r.randint(2, W - 3)
        if m2[yy, xx]: out[yy, xx] = bg
    for _ in range(int(3 * amount)):
        yy, xx = r.randint(2, H - 3), r.randint(2, W - 3)
        if m2[yy, xx]: out[yy, xx] = GREEN
    return Image.fromarray(np.clip(out, 0, 255).astype('uint8'))


# ---------------------------------------------------------------- the pictures

# the three good ones: clean, only a little weathered

def honest():
    p = Pic(31)
    p.floor(116)
    p.cab(12, 12, 108, 110, slant=6)
    for cx, cy in [(37, 37), (83, 37), (37, 85), (83, 85)]:
        p.speaker(cx, cy, 19)
    p.rect(52, 58, 68, 64, DARK, DIM, 0.6)                                          # the badge
    p.text(60, 61, 'GHR', GREEN, 4)
    # a cable plugged in round the side, coiled on the floor
    p.line([(108, 96), (113, 100), (113, 112)], DIM, 1.0)
    for i in range(3):
        p.ell(100 - i * 3, 116, 10 - i, 3, None, DIM, 0.7)
    return p.done(0.3)


def sunday_best():
    p = Pic(32)
    p.floor(118)
    x0, y0, x1, y1 = 12, 30, 108, 116
    p.cab(x0, y0, x1, y1, slant=6)
    for cx, cy in [(37, 53), (83, 53), (37, 95), (83, 95)]:
        p.speaker(cx, cy, 17)
    # the basketweave grille cloth over the speakers
    tan = (196, 176, 132)
    for k in range(-90, 100, 4):
        p.line([(x0 + 4 + max(0, -k), y0 + 6 + max(0, k)), (x0 + 4 + min(88, 82 - k), y0 + 6 + min(82, 88 + k))], tan, 0.35)
        p.line([(x1 - 4 - max(0, -k), y0 + 6 + max(0, k)), (x1 - 4 - min(88, 82 - k), y0 + 6 + min(82, 88 + k))], tan, 0.35)
    p.rect(x0 + 3, y0 + 5, x1 - 3, y1 - 3, None, (230, 220, 190), 1.0)                # the piping
    p.rect(46, 40, 74, 46, (230, 220, 190), None)                                     # the script plate
    p.line([(49, 44), (52, 41), (55, 44), (58, 41), (62, 44), (66, 41), (71, 43)], DARK, 0.6)
    # dressed up for church: a bow tie on the front, a vase of flowers on top
    p.poly([(48, 108), (60, 112), (48, 116)], RED, WHITE, 0.6)
    p.poly([(72, 108), (60, 112), (72, 116)], RED, WHITE, 0.6)
    p.ell(60, 112, 2, 2, RED, WHITE, 0.5)
    p.poly([(82, 30), (96, 30), (93, 18), (85, 18)], (110, 150, 200), WHITE, 0.8)
    for dx, h, col in [(-6, 14, YELLOW), (0, 18, (240, 150, 190)), (5, 12, (250, 250, 250)), (9, 16, YELLOW)]:
        p.line([(89, 18), (89 + dx, 18 - h)], MOLD, 0.7)
        p.ell(89 + dx, 18 - h, 2.4, 2.4, col, None)
        p.ell(89 + dx, 18 - h, 0.8, 0.8, (200, 120, 40))
    p.ell(30, 28, 12, 2.5, (240, 240, 244), DIM, 0.5)                                 # a doily
    return p.done(0.3)


def back_porch():
    p = Pic(33)
    siding = (66, 70, 96)
    for y in range(6, 58, 6):                                                         # the house
        p.line([(0, y), (120, y)], siding, 0.8)
    p.rect(70, 4, 106, 58, (44, 46, 66), DIM, 1.0)                                    # the screen door
    p.rect(74, 8, 102, 30, None, (80, 84, 108), 0.6); p.rect(74, 34, 102, 54, None, (80, 84, 108), 0.6)
    for x in range(76, 102, 3):
        p.line([(x, 9), (x, 29)], (58, 60, 82), 0.4)
    p.ell(99, 32, 1.4, 1.4, STEEL)
    for r, col in ((17, (60, 62, 82)), (12, (72, 72, 84)), (8, (92, 88, 84))):          # the porch light, glowing
        p.ell(19, 14, r, r, col)
    p.rect(14, 10, 24, 18, YELLOW, WHITE, 0.8)
    p.ell(34, 10, 1.6, 1, DIM); p.line([(32, 9), (36, 11)], WHITE, 0.4)               # a moth
    p.ell(28, 24, 1.4, 0.9, DIM)
    # the porch boards
    p.rect(0, 100, 120, 124, WOOD2)
    for y in (100, 108, 116):
        p.line([(0, y), (120, y)], WOOD, 0.8)
    for x in (18, 54, 90):
        p.line([(x, 100), (x, 108)], WOOD, 0.6)
    p.line([(4, 58), (4, 100)], WHITE, 2.4); p.line([(116, 58), (116, 100)], WHITE, 2.4)   # railing posts
    # the open-back 2x12, a little sun-faded
    p.rect(12, 52, 108, 102, BG)
    p.cab(12, 52, 108, 102)
    p.speaker(37, 77, 19); p.speaker(83, 77, 19)
    p.line([(12, 104), (28, 110), (34, 106)], DIM, 0.8)
    return p.done(0.35)


# the rest: wrecked, or never a cab in the first place

def tin_can():
    p = Pic(1)
    p.floor(112)
    # the can, a speaker cone punched through its side, held together with duct tape
    p.rect(30, 30, 90, 104, STEEL2, None)
    p.line([(30, 30), (30, 104)], WHITE, 1.6); p.line([(90, 30), (90, 104)], WHITE, 1.6)
    p.d.arc([p.s(30), p.s(97), p.s(90), p.s(111)], 0, 180, fill=WHITE, width=int(1.6 * SS))
    p.ell(60, 30, 30, 7, STEEL, WHITE, 1.6)
    p.ell(60, 30, 25, 5, None, STEEL2, 0.8)
    p.rect(31, 40, 89, 60, RED)
    p.text(60, 50, 'SOUP', WHITE, 9)
    p.jag_hole(58, 80, 16, DARK, 10, 0.4)
    p.speaker(58, 80, 10)
    p.rect(30, 92, 90, 98, (200, 200, 190))          # duct tape
    p.wire([(84, 96), (100, 106), (112, 100)], RED)
    p.debris(8, 20, 100, 108, 120)
    return p.done()


def walkman():
    p = Pic(2)
    p.rect(18, 40, 74, 104, (70, 74, 96), WHITE, 1.6)
    p.rect(24, 50, 68, 74, DARK, WHITE, 1.0)
    for cx in (36, 56):
        p.ell(cx, 62, 6, 6, None, WHITE, 1.0); p.ell(cx, 62, 2, 2, WHITE)
    p.line([(26, 70), (66, 70)], DIM, 0.6)
    p.text(46, 88, 'PLAY', DIM, 6)
    p.rect(30, 94, 62, 98, None, DIM, 0.8)
    # headphones: one foam ear torn off and hanging by its wire
    p.line([(72, 30), (84, 18), (104, 22), (110, 36)], WHITE, 1.8)
    p.ell(74, 36, 8, 9, (230, 140, 60), WHITE, 1.0)
    p.ell(96, 82, 8, 9, (230, 140, 60), WHITE, 1.0)
    p.wire([(110, 36), (104, 60), (96, 74)], WHITE, 0.8)
    p.wire([(70, 92), (88, 106), (106, 100), (112, 112)], DIM, 0.8)
    p.crack(26, 56, 20, 0.4, WHITE, 0.6)
    return p.done()


def moldy():
    p = Pic(3)
    p.floor(112)
    # a 1x12 sagging into the floor, mould growing through it
    p.line([(18, 28), (100, 24), (104, 110), (16, 112), (18, 28)], WHITE, 1.8)
    p.line([(22, 32), (96, 29), (99, 106), (21, 108), (22, 32)], WHITE, 1.0)
    p.speaker(60, 68, 26, 'moldy')
    for xy in [(24, 40), (92, 34), (30, 100), (88, 98), (60, 30), (98, 70)]:
        p.fuzz(*xy, p.r.uniform(3, 6))
    for x in (34, 52, 80):
        p.line([(x, 110), (x - 2, 116), (x + 1, 120)], MOLD, 1.0)
    return p.done()


def tv_speaker():
    p = Pic(4)
    p.floor(114)
    p.rect(12, 26, 108, 104, WOOD, WHITE, 1.6)
    p.rect(18, 32, 78, 80, (60, 64, 70), WHITE, 1.2)
    p.rect(22, 36, 74, 76, (30, 32, 36))
    for y in range(37, 76, 2):                                         # static
        for x in range(23, 74, 2):
            if p.r.random() < 0.45:
                p.rect(x, y, x + 1, y + 1, p.r.choice([(200, 200, 205), (120, 124, 130), GREEN if p.r.random() < .03 else (60, 62, 66)]))
    for y in range(36, 78, 5):                                          # the speaker grille
        p.line([(84, y), (102, y)], WOOD2, 1.6)
    p.ell(90, 88, 4, 4, DIM, WHITE, 0.8); p.ell(102, 88, 4, 4, DIM, WHITE, 0.8)
    p.line([(30, 104), (26, 114)], WOOD2, 2); p.line([(90, 104), (94, 114)], WOOD2, 2)
    p.crack(40, 36, 28, 1.1, (230, 230, 235), 0.7)
    p.line([(60, 18), (48, 6)], DIM, 1.0); p.line([(60, 18), (76, 4)], DIM, 1.0)      # rabbit ears
    p.line([(56, 26), (60, 18), (64, 26)], DIM, 1.2)
    return p.done()


def charred():
    p = Pic(5)
    p.floor(112)
    p.cab(10, 34, 110, 104)
    p.rect(13, 37, 107, 101, (36, 32, 38))
    p.speaker(36, 70, 19, 'burnt'); p.speaker(84, 70, 19, 'burnt')
    for _ in range(9):
        p.crack(p.r.uniform(14, 106), p.r.uniform(38, 100), 14, p.r.uniform(0, 6), (60, 50, 50), 0.7, False)
    # flames off the top
    for x, h in [(24, 22), (40, 30), (58, 18), (76, 34), (94, 24)]:
        p.poly([(x - 7, 36), (x - 2, 36 - h * 0.6), (x, 36 - h), (x + 3, 36 - h * 0.55), (x + 7, 36)], FIRE)
        p.poly([(x - 3, 36), (x, 36 - h * 0.5), (x + 3, 36)], FIRE2)
    for _ in range(14):
        p.ell(p.r.uniform(14, 106), p.r.uniform(4, 30), 0.8, 0.8, FIRE2)
    p.debris(10, 14, 106, 106, 120, (CHAR, (70, 60, 60), FIRE))
    return p.done()


def glovebox():
    p = Pic(6)
    # dashboard, glovebox door hanging open, a phone and a map spilling out
    p.poly([(4, 20), (116, 20), (116, 56), (4, 56)], (58, 60, 72))
    p.line([(4, 56), (116, 56)], WHITE, 1.2)
    p.rect(24, 30, 96, 56, DARK, WHITE, 1.4)
    p.poly([(24, 56), (96, 56), (104, 92), (16, 92)], (74, 76, 90), WHITE, 1.4)    # the door
    p.rect(54, 62, 66, 68, DIM)
    p.rect(34, 34, 52, 54, (30, 30, 34), WHITE, 1.0)                               # the phone
    p.ell(43, 46, 4, 4, NAVY, RING, 0.8)
    p.poly([(56, 40), (90, 34), (96, 54), (62, 58)], (226, 214, 170), DIM, 0.8)    # the map
    p.line([(66, 40), (72, 56)], (200, 120, 90), 0.8); p.line([(78, 38), (84, 54)], (90, 150, 210), 0.8)
    p.debris(14, 18, 102, 94, 118, (DIM, WHITE, YELLOW))
    p.line([(42, 100), (58, 112)], WHITE, 1); p.text(80, 106, 'rattle', DIM, 7)
    return p.done()


def party_line():
    p = Pic(7)
    # a rotary phone, the receiver off the hook and dangling, the cord running up the pole
    p.poly([(18, 110), (98, 110), (86, 76), (30, 76)], (40, 42, 50), WHITE, 1.6)
    p.line([(36, 76), (40, 70), (80, 70), (84, 76)], WHITE, 1.2)
    p.ell(58, 92, 14, 12, (24, 24, 28), WHITE, 1.0)
    for i in range(10):
        a = -2.3 + i * 0.42
        p.ell(58 + math.cos(a) * 9, 92 + math.sin(a) * 8, 1.6, 1.6, None, WHITE, 0.6)
    p.ell(58, 92, 3, 3, WHITE)
    # the handset, hanging: ear end up, mouth end down
    hx, hy = 22, 20
    p.ell(hx + 5, hy + 7, 9, 6.5, WHITE)
    p.ell(hx + 11, hy + 44, 9, 6.5, WHITE)
    p.line([(hx + 5, hy + 8), (hx + 8, hy + 26), (hx + 11, hy + 43)], WHITE, 8)
    p.ell(hx + 5, hy + 7, 7.6, 5.2, (40, 42, 50))
    p.ell(hx + 11, hy + 44, 7.6, 5.2, (40, 42, 50))
    p.line([(hx + 5, hy + 8), (hx + 8, hy + 26), (hx + 11, hy + 43)], (40, 42, 50), 5.4)
    for dx, dy in ((-2, -1), (1, -1), (-1, 1), (2, 1)):
        p.ell(hx + 5 + dx * 1.8, hy + 7 + dy * 1.4, 0.7, 0.7, DIM)
    coil = [(hx + 16 + i * 1.6 + math.sin(i * 1.7) * 2.2, hy + 46 + i * 0.6 + math.cos(i * 1.7) * 2.2) for i in range(18)]
    p.line(coil, WHITE, 0.7)
    p.line([coil[-1], (52, 76)], WHITE, 0.7)
    pts = [(96 + (i / 29) * 14 + math.sin(i * 1.6) * 2.5, 80 - (i / 29) * 66) for i in range(30)]
    p.line([(90, 96)] + pts, WHITE, 0.8)
    p.line([(110, 2), (110, 120)], WOOD, 3)
    p.line([(102, 10), (118, 10)], WOOD, 2)
    p.text(64, 18, 'hello?', DIM, 7)
    p.text(66, 30, 'is someone on', DIM, 5)
    return p.done()


def cardboard():
    p = Pic(8)
    p.floor(112)
    p.poly([(16, 46), (92, 46), (104, 34), (28, 34)], CARD2, WHITE, 1.2)          # top
    p.rect(16, 46, 92, 110, CARD, WHITE, 1.4)
    p.poly([(92, 46), (104, 34), (104, 98), (92, 110)], CARD2, WHITE, 1.4)
    p.poly([(16, 46), (4, 30), (24, 26), (28, 34)], CARD, WHITE, 1.0)             # flaps
    p.poly([(92, 46), (110, 14), (114, 22), (104, 34)], CARD, WHITE, 1.0)
    p.text(54, 60, 'THIS SIDE UP', (110, 74, 40), 6)
    p.line([(54, 98), (54, 72)], (110, 74, 40), 1.4); p.poly([(49, 92), (59, 92), (54, 100)], (110, 74, 40))   # upside down
    p.jag_hole(40, 86, 13, DARK, 9, 0.3); p.speaker(40, 86, 9)
    p.rect(24, 64, 34, 104, (200, 200, 188))
    p.debris(8, 10, 110, 112, 120, (CARD, CARD2, WHITE))
    return p.done()


def mailbox():
    p = Pic(9)
    p.line([(60, 70), (60, 120)], WOOD, 6)
    p.line([(50, 120), (70, 120)], WOOD2, 2)
    p.poly([(16, 34), (90, 34), (90, 72), (16, 72)], STEEL2, None)
    p.d.pieslice([p.s(16), p.s(18), p.s(90), p.s(50)], 180, 360, fill=STEEL2)
    p.line([(16, 72), (16, 34)], WHITE, 1.4); p.line([(90, 72), (90, 34)], WHITE, 1.4); p.line([(16, 72), (90, 72)], WHITE, 1.4)
    p.d.arc([p.s(16), p.s(18), p.s(90), p.s(50)], 180, 360, fill=WHITE, width=int(1.4 * SS))
    p.poly([(90, 34), (106, 60), (106, 98), (90, 72)], STEEL, WHITE, 1.2)          # the door, fallen open
    p.speaker(32, 54, 11)
    p.line([(84, 38), (84, 18)], RED, 2); p.rect(84, 18, 96, 26, RED)               # the flag is up
    for _ in range(5):
        p.crack(p.r.uniform(30, 80), p.r.uniform(36, 70), 10, p.r.uniform(0, 6), RUST, 1.2, False)
    p.ell(70, 48, 3, 2, DARK); p.ell(52, 62, 2, 2, DARK)                           # buckshot
    return p.done()


def torn():
    p = Pic(10)
    p.floor(116)
    p.cab(12, 12, 108, 110, slant=6)
    p.speaker(37, 37, 19, 'torn'); p.speaker(83, 37, 19, 'gone')
    p.speaker(37, 85, 19, 'gone'); p.speaker(83, 85, 19, 'torn')
    p.ell(70, 112, 13, 7, NAVY, RING, 1)                                           # a cone on the floor
    p.wire([(83, 76), (80, 96), (72, 106)], RED)
    p.wire([(37, 76), (44, 98), (56, 104)], WHITE, 0.6)
    p.poly([(62, 54), (68, 60), (64, 68), (58, 66)], DARK)                          # boot print
    p.crack(60, 14, 40, 1.4, DARK, 1.0)
    p.debris(14, 12, 108, 112, 122, (DIM, NAVY, WHITE))
    return p.done()


def waterlogged():
    p = Pic(11)
    p.cab(14, 14, 106, 108, slant=6)
    for cx, cy in [(38, 38), (82, 38), (38, 84), (82, 84)]:
        p.speaker(cx, cy, 18)
    # the water line: everything under it drowned
    y0 = 60
    pts = [(2, y0)] + [(x, y0 + math.sin(x * 0.25) * 1.6) for x in range(2, 119, 3)] + [(118, 122), (2, 122)]
    overlay = Image.new('RGB', p.im.size, WATER); mask = Image.new('L', p.im.size, 0)
    ImageDraw.Draw(mask).polygon(p.P(pts), fill=150)
    p.im.paste(overlay, (0, 0), mask)
    p.line([(x, y0 + math.sin(x * 0.25) * 1.6) for x in range(2, 119, 2)], WATER2, 1.2)
    for _ in range(9):
        x = p.r.uniform(10, 110); y = p.r.uniform(66, 118); r = p.r.uniform(0.8, 2.2)
        p.ell(x, y, r, r, None, WATER2, 0.6)
    for x in (30, 70, 96):
        p.line([(x, 16), (x, 22)], WATER2, 1); p.ell(x, 24, 1.4, 1.8, WATER2)
    p.poly([(56, 98), (66, 94), (72, 98), (66, 102)], (240, 160, 60))               # a fish
    p.poly([(72, 98), (76, 94), (76, 102)], (240, 160, 60))
    return p.done()


def pillow_fort():
    p = Pic(12)
    p.floor(116)
    p.cab(18, 30, 102, 112, slant=5)
    for cx, cy in [(42, 52), (78, 52), (42, 90), (78, 90)]:
        p.speaker(cx, cy, 15)
    for (x, y, w, h, c) in [(8, 46, 54, 22, (220, 222, 236)), (54, 40, 60, 24, (214, 186, 222)), (14, 74, 46, 26, (200, 220, 236)),
                            (60, 70, 54, 28, (226, 210, 180)), (30, 18, 62, 20, (236, 200, 200))]:
        p.d.rounded_rectangle([p.s(x), p.s(y), p.s(x + w), p.s(y + h)], radius=p.s(8), fill=c, outline=WHITE, width=SS)
        p.line([(x + w / 2, y + 3), (x + w / 2, y + h - 3)], DIM, 0.6)
    p.text(60, 8, 'shh', DIM, 7)
    return p.done()


def next_room():
    p = Pic(13)
    # a wall, a door open a crack, the cab glowing on the other side; the sound comes through the cracks
    p.rect(0, 0, 120, 124, (60, 62, 84))
    for y in range(8, 124, 10):
        off = 0 if (y // 10) % 2 else 12
        for x in range(-12 + off, 124, 24):
            p.rect(x, y - 8, x + 22, y, None, (80, 84, 108), 0.6)
    p.rect(30, 22, 90, 118, DARK, WHITE, 1.4)
    p.poly([(30, 22), (64, 30), (64, 112), (30, 118)], WOOD, WHITE, 1.2)
    p.ell(58, 72, 2, 2, YELLOW)
    p.rect(70, 66, 86, 110, None, DIM, 0.8)                                         # the cab, in the dark
    p.ell(78, 78, 5, 5, None, RING, 0.8); p.ell(78, 96, 5, 5, None, RING, 0.8)
    for r in (6, 10, 14):
        p.d.arc([p.s(96 - r), p.s(60 - r), p.s(96 + r), p.s(60 + r)], -60, 60, fill=DIM, width=SS)
    p.crack(100, 10, 30, 1.6, DARK, 1)
    return p.done()


def bucket():
    p = Pic(14)
    p.floor(112)
    # an upside-down 5-gallon bucket over a speaker, the speaker's edge showing underneath
    p.poly([(26, 108), (94, 108), (84, 28), (36, 28)], (226, 120, 50), WHITE, 1.6)
    p.ell(60, 108, 34, 6, (190, 96, 40), WHITE, 1.4)
    p.ell(60, 28, 24, 4, (200, 104, 44), WHITE, 1.2)
    for y in (40, 52):
        p.line([(36 - (y - 28) * 0.12, y), (84 + (y - 28) * 0.12, y)], (190, 96, 40), 1.4)
    p.d.arc([p.s(22), p.s(44), p.s(98), p.s(100)], 200, 340, fill=STEEL, width=int(1.4 * SS))
    p.text(60, 76, 'GHR', WHITE, 11)
    p.ell(60, 112, 26, 3, NAVY)
    p.speaker(102, 104, 6, 'torn')
    p.wire([(40, 112), (20, 116), (8, 106)], RED)
    return p.done()


def ghost():
    p = Pic(15)
    p.cab(12, 12, 108, 110, slant=6)
    for cx, cy in [(37, 37), (83, 37), (37, 85), (83, 85)]:
        p.speaker(cx, cy, 19, 'gone')
    # something in the bottom right hole
    p.ell(77, 82, 2.4, 3.2, GREEN); p.ell(89, 82, 2.4, 3.2, GREEN)
    # a sheet ghost leaning out of the top left one
    p.poly([(26, 46), (24, 26), (30, 16), (42, 14), (50, 22), (50, 42), (46, 48), (42, 44), (38, 50), (34, 44), (30, 50)],
           (226, 230, 240), WHITE, 1.0)
    p.ell(33, 26, 2, 3, DARK); p.ell(42, 26, 2, 3, DARK); p.ell(38, 35, 2.5, 2, DARK)
    p.text(86, 116, 'boo.', DIM, 7)
    return p.done()


def drainpipe():
    p = Pic(16)
    # a corrugated drainpipe running down the page, the speaker shoved in the top end
    x0, y0, x1, y1 = 22, 26, 98, 108
    for i in range(18):
        u = i / 17; cx = x0 + (x1 - x0) * u; cy = y0 + (y1 - y0) * u
        p.ell(cx, cy, 14, 16, STEEL2 if i % 2 else STEEL, WHITE if i in (0, 17) else STEEL2, 0.8)
    p.ell(x0, y0, 14, 16, DARK, WHITE, 1.4)
    p.speaker(x0, y0, 10)
    p.ell(x1, y1, 14, 16, DARK, WHITE, 1.4)
    for i in range(5):
        p.ell(x1 + 6 + i * 3, y1 + 6 + i * 2, 1, 1, WATER2)
    p.text(80, 22, 'hellooo', DIM, 6)
    return p.done()


def glass_jar():
    p = Pic(17)
    p.floor(114)
    p.d.rounded_rectangle([p.s(28), p.s(34), p.s(92), p.s(112)], radius=p.s(10), fill=(84, 104, 126), outline=WHITE, width=int(1.6 * SS))
    p.rect(34, 22, 86, 34, (170, 150, 70), WHITE, 1.2)
    for y in (25, 28, 31):
        p.line([(35, y), (85, y)], (130, 112, 50), 0.6)
    p.speaker(60, 76, 20)
    p.line([(36, 44), (36, 100)], GLASS, 1.2); p.line([(40, 48), (40, 60)], GLASS, 0.8)    # shine
    p.crack(80, 40, 30, 1.9, WHITE, 0.7)
    p.text(60, 106, 'KEEP', DIM, 6)
    return p.done()


def grain_bin():
    p = Pic(18)
    p.floor(116)
    p.poly([(18, 44), (60, 14), (102, 44)], STEEL, WHITE, 1.4)
    p.rect(18, 44, 102, 114, STEEL2, WHITE, 1.6)
    for x in range(22, 102, 4):
        p.line([(x, 46), (x, 112)], STEEL if (x // 4) % 2 else (100, 106, 120), 1.0)
    for y in (66, 88):
        p.line([(18, y), (102, y)], WHITE, 0.8)
    p.rect(54, 10, 66, 16, STEEL, WHITE, 0.8)
    p.line([(96, 30), (96, 114)], WHITE, 0.8); p.line([(100, 34), (100, 114)], WHITE, 0.8)       # ladder
    for y in range(36, 112, 6):
        p.line([(96, y), (100, y)], WHITE, 0.6)
    p.rect(34, 94, 52, 114, DARK, WHITE, 1)                                         # the hatch, with the cab in it
    p.ell(43, 104, 5, 5, NAVY, RING, 0.8)
    for _ in range(6):
        p.ell(p.r.uniform(22, 92), p.r.uniform(50, 110), 1.2, 1.2, RUST)
    return p.done()


def cellar():
    p = Pic(19)
    # the storm cellar doors in the yard, and what's coming across the field
    p.rect(0, 70, 120, 124, (70, 90, 56))
    p.poly([(14, 112), (58, 112), (58, 84), (22, 90)], WOOD, WHITE, 1.4)
    p.poly([(62, 112), (106, 112), (98, 90), (62, 84)], WOOD, WHITE, 1.4)
    for x in (24, 34, 46): p.line([(x, 90 - (x - 22) * 0.15), (x, 112)], WOOD2, 0.8)
    for x in (74, 86, 96): p.line([(x, 85 + (x - 62) * 0.2), (x, 112)], WOOD2, 0.8)
    p.ell(54, 98, 1.6, 1.6, STEEL); p.ell(66, 98, 1.6, 1.6, STEEL)
    pts = []                                                                        # the funnel
    for i in range(40):
        u = i / 39; y = 6 + u * 62; x = 86 + math.sin(u * 7) * 4 * u
        w = 20 * (1 - u) + 1.5
        pts.append((x, y, w))
    for x, y, w in pts:
        p.line([(x - w, y), (x + w, y)], (130, 136, 160), 1.2)
    for _ in range(10):
        p.ell(p.r.uniform(70, 110), p.r.uniform(20, 70), 1, 1, (90, 70, 50))
    p.text(30, 20, 'GO', RED, 10)
    p.line([(10, 70), (110, 70)], DIM, 0.8)
    return p.done()


def gutted():
    p = Pic(20)
    p.floor(120)
    p.cab(32, 2, 88, 118, slant=4, gap=2)
    rows = [(46, 74), ] * 4
    for row in range(4):
        for col, cx in enumerate((46, 74)):
            cy = 18 + row * 26
            if row == 2 and col == 1:
                p.speaker(cx, cy, 10)
            else:
                p.speaker(cx, cy, 10, 'gone')
    for i, (x, y) in enumerate([(46, 26), (74, 44), (46, 70), (46, 96), (74, 98)]):
        p.wire([(x, y), (x + p.r.uniform(-8, 8), y + 12), (x + p.r.uniform(-14, 14), y + 18)], RED if i % 2 else WHITE, 0.7)
    p.ell(14, 112, 9, 6, NAVY, RING, 0.8); p.ell(104, 114, 9, 5, NAVY, RING, 0.8)
    p.ell(18, 98, 8, 5, NAVY, RING, 0.8)
    return p.done()


def user_ir():
    p = Pic(21)
    # JOYO's IR monitor, after the band got to it
    p.rect(10, 26, 110, 86, DARK, WHITE, 1.8)
    p.text(60, 56, 'IR', WHITE, 26)
    p.crack(52, 30, 50, 1.2, WHITE, 0.9)
    p.crack(70, 60, 30, 3.6, WHITE, 0.7)
    p.jag_hole(80, 44, 8, BG, 8, 0.5)
    p.line([(60, 86), (56, 102)], WHITE, 1.4)
    p.line([(36, 108), (60, 102), (90, 110)], WHITE, 1.4)
    p.text(60, 118, 'your IR', DIM, 6)
    return p.done()


# the distant family (0.5)

def notes(p, pts, col=DIM, size=6):
    for x, y in pts:
        p.ell(x, y, size * 0.32, size * 0.24, col); p.line([(x + size * 0.28, y), (x + size * 0.28, y - size)], col, 0.7)


def upstairs():
    p = Pic(41)
    p.rect(0, 0, 120, 62, (58, 60, 82))                                               # the kitchen
    p.rect(14, 30, 60, 34, WOOD, WHITE, 0.8); p.line([(18, 34), (18, 60)], WOOD, 2); p.line([(56, 34), (56, 60)], WOOD, 2)
    p.poly([(36, 30), (40, 22), (46, 22), (48, 30)], (110, 150, 200), WHITE, 0.6)        # a glass on the table, rippling
    p.line([(37, 26), (47, 26)], WATER2, 0.6)
    p.rect(80, 10, 108, 40, (44, 46, 66), DIM, 0.8); p.line([(94, 10), (94, 40)], DIM, 0.6)   # window
    p.ell(100, 18, 3, 3, (230, 230, 200))
    p.rect(0, 62, 120, 70, WOOD2)                                                     # the floor
    for x in range(0, 120, 12):
        p.line([(x, 62), (x, 70)], WOOD, 0.6)
    p.rect(0, 70, 120, 124, (24, 24, 34))                                             # the basement
    p.cab(38, 84, 82, 120, gap=2); p.ell(60, 102, 11, 11, NAVY, RING, 0.8)
    for r in (10, 18, 26):
        p.d.arc([p.s(60 - r), p.s(84 - r), p.s(60 + r), p.s(84 + r)], 200, 340, fill=DIM, width=SS)
    for x in (20, 44, 76, 100):
        p.line([(x - 2, 58), (x, 55), (x + 2, 58)], DIM, 0.6)
    return p.done(0.8)


def parking_lot():
    p = Pic(42)
    p.rect(0, 0, 120, 70, (62, 58, 70))                                               # the venue wall
    for y in range(6, 70, 8):
        p.line([(0, y), (120, y)], (74, 70, 84), 0.6)
    p.rect(40, 22, 80, 70, (40, 40, 48), WHITE, 1.2)                                  # the door
    p.line([(60, 22), (60, 70)], DIM, 0.6); p.rect(70, 44, 76, 48, STEEL)
    p.rect(48, 10, 72, 18, RED, None); p.text(60, 14, 'EXIT', WHITE, 5)
    p.rect(40, 69, 80, 72, YELLOW)                                                    # light under the door
    p.poly([(40, 72), (80, 72), (96, 92), (24, 92)], (96, 92, 70))
    p.rect(0, 72, 120, 124, (46, 48, 56))                                             # the lot
    for x in (12, 52, 92):
        p.line([(x, 96), (x - 10, 124)], WHITE, 1.0)
    p.poly([(88, 82), (120, 80), (120, 112), (94, 112)], (120, 40, 40), WHITE, 1.0)   # a car's back end
    p.ell(102, 112, 6, 6, DARK, DIM, 0.6); p.rect(112, 88, 118, 94, RED)
    notes(p, [(30, 64), (90, 60)])
    return p.done(0.8)


def closet():
    p = Pic(43)
    p.rect(14, 6, 106, 118, (30, 30, 42), WHITE, 1.4)
    p.line([(16, 20), (104, 20)], STEEL, 1.4)                                         # the rail
    for x, c, w in [(22, CARD2, 18), (40, (90, 60, 110), 20), (62, (60, 90, 70), 18), (82, (140, 60, 50), 20)]:
        p.line([(x + w / 2, 20), (x + w / 2 - 3, 24), (x + w / 2 + 3, 24)], STEEL, 0.6)
        p.d.rounded_rectangle([p.s(x), p.s(24), p.s(x + w), p.s(92)], radius=p.s(4), fill=c, outline=WHITE, width=SS // 2)
    p.cab(46, 94, 76, 116, gap=2); p.ell(61, 105, 6, 6, NAVY, RING, 0.6)
    p.poly([(106, 6), (118, 2), (118, 122), (106, 118)], WOOD, WHITE, 1.0)            # the door, open a crack
    p.text(26, 104, 'shh', DIM, 6)
    return p.done(0.8)


def next_lane():
    p = Pic(44)
    p.rect(0, 92, 120, 124, (46, 48, 56))
    for x in range(4, 120, 20):
        p.line([(x, 108), (x + 10, 108)], YELLOW, 1.2)
    p.poly([(8, 90), (16, 66), (38, 52), (80, 52), (98, 66), (114, 72), (114, 90)], (90, 110, 150), WHITE, 1.4)  # the car
    p.poly([(22, 66), (40, 56), (56, 56), (56, 66)], (40, 44, 64), WHITE, 0.8)
    p.poly([(60, 66), (60, 56), (78, 56), (92, 66)], (40, 44, 64), WHITE, 0.8)
    p.ell(32, 92, 9, 9, DARK, DIM, 0.8); p.ell(92, 92, 9, 9, DARK, DIM, 0.8)
    p.ell(76, 80, 7, 7, NAVY, RING, 0.8)                                                # the sub, through the door
    for r in (11, 16, 21):
        p.d.arc([p.s(76 - r), p.s(80 - r), p.s(76 + r), p.s(80 + r)], 280, 80, fill=DIM, width=SS)
    p.rect(98, 6, 110, 34, DARK, WHITE, 0.8)                                            # the light
    p.ell(104, 12, 3.5, 3.5, RED); p.ell(104, 20, 3.5, 3.5, (60, 50, 20)); p.ell(104, 28, 3.5, 3.5, (20, 50, 30))
    p.line([(104, 34), (104, 52)], STEEL, 1.4)
    return p.done(0.8)


def bathroom():
    p = Pic(45)
    p.rect(0, 0, 120, 124, (200, 210, 214))
    for x in range(0, 121, 10):
        p.line([(x, 0), (x, 124)], (160, 170, 176), 0.6)
    for y in range(0, 125, 10):
        p.line([(0, y), (120, y)], (160, 170, 176), 0.6)
    p.rect(60, 10, 112, 112, (110, 120, 140), WHITE, 1.2)                               # the stall
    p.rect(64, 16, 108, 106, (90, 100, 124), WHITE, 0.8)
    p.ell(100, 62, 2, 2, STEEL)
    p.text(86, 40, 'NO', DARK, 6); p.text(86, 50, 'SOLOS', DARK, 5)
    p.rect(8, 40, 44, 56, WHITE, DIM, 0.8); p.ell(26, 48, 12, 5, (220, 226, 230), DIM, 0.6)   # the sink
    p.line([(26, 40), (26, 34), (30, 34)], STEEL, 1.4)
    p.rect(8, 8, 44, 32, (150, 176, 196), DIM, 0.8); p.crack(12, 12, 20, 0.6, WHITE, 0.6)
    notes(p, [(70, 116), (90, 118)], DARK)
    return p.done(0.6)


def motel_wall():
    p = Pic(46)
    p.rect(0, 0, 120, 124, (120, 104, 80))
    for x in range(0, 120, 6):
        p.line([(x, 0), (x, 124)], (128, 112, 88), 0.6)
    p.poly([(30, 18), (86, 14), (88, 52), (32, 56)], (90, 120, 150), WOOD2, 2.4)          # the painting, knocked crooked
    p.poly([(34, 46), (50, 30), (62, 42), (72, 34), (84, 48)], None, (70, 110, 70), 1.2)
    p.ell(74, 24, 4, 4, YELLOW)
    p.rect(10, 76, 110, 92, WOOD, WHITE, 1.2)                                             # the headboard
    p.rect(6, 92, 114, 124, (170, 70, 60), WHITE, 1.0)
    p.d.rounded_rectangle([p.s(18), p.s(86), p.s(50), p.s(100)], radius=p.s(5), fill=(236, 236, 240))
    p.d.rounded_rectangle([p.s(70), p.s(86), p.s(102), p.s(100)], radius=p.s(5), fill=(236, 236, 240))
    for x in (10, 60, 110):
        p.line([(x - 3, 66), (x, 62), (x + 3, 66)], DARK, 0.6)
    p.text(96, 64, 'zzz?', DARK, 6)
    return p.done(0.8)


def block_party():
    p = Pic(47)
    p.rect(0, 0, 120, 124, (24, 26, 46))
    p.ell(98, 18, 8, 8, (236, 232, 200))
    for _ in range(16):
        p.ell(p.r.uniform(4, 116), p.r.uniform(4, 56), 0.5, 0.5, WHITE)
    for x, h in [(4, 22), (26, 30), (48, 18), (70, 26), (92, 20)]:                          # the houses, far off
        p.rect(x, 86 - h, x + 20, 86, (40, 42, 62), DIM, 0.6); p.poly([(x - 2, 86 - h), (x + 10, 78 - h), (x + 22, 86 - h)], (50, 52, 74))
        p.rect(x + 7, 78, x + 12, 86, YELLOW if x % 44 == 4 else (60, 60, 80))
    pts = [(x, 66 + math.sin(x * 0.2) * 2) for x in range(0, 121, 3)]
    p.line(pts, DIM, 0.4)
    for i, (x, y) in enumerate(pts[::2]):
        p.ell(x, y + 1.6, 1.0, 1.0, [RED, YELLOW, GREEN, WATER2][i % 4])
    p.rect(0, 86, 120, 124, (34, 36, 50))
    p.rect(56, 80, 62, 86, DIM)                                                            # the PA, tiny
    p.line([(0, 104), (120, 98)], (60, 62, 76), 1.0)
    notes(p, [(64, 74)], DIM, 4)
    return p.done(0.7)


def the_bus():
    p = Pic(48)
    p.rect(0, 0, 120, 124, (70, 76, 92))
    for x in (6, 104):
        p.rect(x, 8, x + 10, 40, (150, 190, 220), WHITE, 0.8)                              # windows
    for i, (x, y, s) in enumerate([(60, 60, 1.0), (60, 34, 0.7), (60, 18, 0.5)]):           # rows of seats
        w = 70 * s; h = 40 * s
        p.d.rounded_rectangle([p.s(x - w / 2), p.s(y - h / 2), p.s(x + w / 2), p.s(y + h / 2)], radius=p.s(6 * s),
                              fill=(40, 70, 140), outline=WHITE, width=SS // 2)
    p.rect(0, 96, 120, 124, (40, 42, 50))
    p.line([(46, 40), (52, 30), (68, 30), (74, 40)], WHITE, 1.2)                           # the headphones on the seat
    p.ell(46, 44, 4, 6, DARK, WHITE, 0.8); p.ell(74, 44, 4, 6, DARK, WHITE, 0.8)
    p.wire([(74, 50), (80, 70), (70, 84)], WHITE, 0.6)
    notes(p, [(36, 26), (86, 22)], WHITE, 5)
    return p.done(0.8)


def piano():
    p = Pic(49)
    p.floor(118)
    p.rect(10, 14, 110, 112, WOOD2, WHITE, 1.4)
    p.rect(16, 20, 104, 70, (60, 40, 26), WHITE, 0.8)                                     # front off: the strings
    for i in range(24):
        x = 20 + i * 3.6
        p.line([(x, 24), (x + 6, 66)], (200, 180, 120), 0.4)
    p.ell(60, 48, 12, 12, NAVY, RING, 1.0); p.ell(60, 48, 4, 4, (40, 46, 84))                # the speaker, in there
    p.rect(10, 70, 110, 80, WOOD, WHITE, 0.8)
    for i in range(26):                                                                    # keys
        x = 12 + i * 3.7
        p.rect(x, 80, x + 3.2, 96, (236, 236, 230))
        if i % 7 not in (2, 6):
            p.rect(x + 2.2, 80, x + 4.4, 89, DARK)
    p.line([(56, 112), (56, 118)], STEEL, 1.6); p.rect(52, 116, 60, 118, STEEL)              # the pedal, held down
    p.rect(54, 110, 62, 114, (90, 60, 40))                                                 # by a brick
    return p.done(0.8)


def snare():
    p = Pic(50)
    p.floor(116)
    for x in (30, 90):
        p.line([(x, 70), (x - 8, 114)], STEEL, 1.4); p.line([(x, 70), (x + 8, 114)], STEEL, 1.4)
    p.ell(60, 36, 46, 10, (230, 230, 226), WHITE, 1.2)                                     # top head
    p.rect(14, 36, 106, 62, STEEL2)
    p.ell(60, 62, 46, 10, STEEL2, WHITE, 1.2)
    p.line([(14, 36), (14, 62)], WHITE, 1.2); p.line([(106, 36), (106, 62)], WHITE, 1.2)
    for x in range(20, 104, 10):
        p.line([(x, 38), (x, 60)], STEEL, 1.0)
    for x in range(28, 94, 3):                                                             # the wires, rattling
        p.line([(x, 64 + (x % 2)), (x + 2, 70 + (x % 3))], (220, 220, 200), 0.4)
    p.ell(60, 88, 14, 14, NAVY, RING, 1.0); p.ell(60, 88, 4, 4, (40, 46, 84))                # the speaker, face up underneath
    for x in (40, 80):
        p.text(x, 78, 'bz', DIM, 5)
    return p.done(0.8)


def hamster_wheel():
    """The secret one (cab "31"): a wire wheel on a stand, the speaker for its hub, and someone running in it."""
    p = Pic(77)
    p.floor(116)
    p.debris(40, 6, 114, 110, 120, ((214, 186, 120), (190, 160, 100), (236, 214, 160)))   # wood shavings
    cx, cy, R = 62, 56, 44
    p.line([(cx, cy), (cx - 26, 114)], STEEL, 2.0); p.line([(cx, cy), (cx + 26, 114)], STEEL, 2.0)  # the stand
    p.line([(cx - 34, 114), (cx + 34, 114)], STEEL2, 1.6)
    for k in range(10):                                                                   # spokes
        a = k * math.pi / 5 + 0.2
        p.line([(cx + math.cos(a) * 9, cy + math.sin(a) * 9), (cx + math.cos(a) * (R - 5), cy + math.sin(a) * (R - 5))], DIM, 0.6)
    p.ell(cx, cy, R, R, None, WHITE, 1.8)                                                 # the rim, doubled like a cab
    p.ell(cx, cy, R - 5, R - 5, None, WHITE, 1.0)
    for k in range(36):                                                                   # the rungs
        a = k * math.pi / 18
        p.line([(cx + math.cos(a) * (R - 5), cy + math.sin(a) * (R - 5)), (cx + math.cos(a) * R, cy + math.sin(a) * R)], STEEL, 0.6)
    p.ell(cx, cy, 10, 10, NAVY, RING, 1.0)                                                # the hub is the speaker
    p.ell(cx, cy, 7, 7, None, RING, 0.7); p.ell(cx, cy, 3, 3, (40, 46, 84), RING, 0.6)
    for r in (R + 4, R + 8):                                                              # it's going
        p.d.arc([p.s(cx - r), p.s(cy - r), p.s(cx + r), p.s(cy + r)], -80, -20, fill=DIM, width=SS)
    # the runner, at the bottom of the wheel
    fur, belly, pink = (214, 150, 84), (244, 222, 186), (240, 150, 170)
    hx, hy = cx + 2, cy + R - 14
    for i in range(3):                                                                    # speed lines
        p.line([(hx - 26 - i * 3, hy - 4 + i * 4), (hx - 16 - i * 3, hy - 4 + i * 4)], DIM, 0.6)
    p.ell(hx, hy, 13, 9, fur, WHITE, 0.9)                                                 # body
    p.ell(hx + 1, hy + 4, 8, 4, belly)
    p.ell(hx + 12, hy - 3, 7.5, 6.5, fur, WHITE, 0.9)                                     # head
    p.ell(hx + 15, hy - 1, 3.2, 2.6, belly)                                               # cheek
    p.ell(hx + 9, hy - 9, 2.6, 2.6, fur, WHITE, 0.6); p.ell(hx + 9, hy - 9, 1.2, 1.2, pink)   # ear
    p.ell(hx + 14, hy - 5, 1.3, 1.5, DARK); p.ell(hx + 14.4, hy - 5.5, 0.4, 0.4, WHITE)  # eye
    p.ell(hx + 19.2, hy - 2, 1.1, 1.0, pink)                                              # nose
    for fx, fy in ((-8, 8), (-3, 9), (5, 8), (9, 7)):                                     # feet, mid-stride
        p.ell(hx + fx, hy + fy, 1.6, 1.1, pink)
    p.line([(hx - 13, hy - 1), (hx - 16, hy - 3)], pink, 0.8)                             # tail
    # the water bottle, clipped to the cage
    p.rect(8, 10, 18, 40, (150, 200, 210), WHITE, 0.9); p.rect(9, 22, 17, 39, WATER)
    p.line([(13, 40), (15, 50)], STEEL, 1.0); p.ell(15.5, 51, 1, 1, WATER2)
    p.text(104, 88, 'eek!', WHITE, 7)
    return p.done(0.6)


# (walkman, glovebox and cardboard were cut in 0.4 to make room for the three good cabs; kept here in case)
PICTURES = [honest, sunday_best, back_porch,
            next_room, pillow_fort, upstairs, parking_lot, closet, next_lane, bathroom, motel_wall, block_party,
            the_bus,
            tin_can, moldy, tv_speaker, charred, party_line, mailbox, torn, waterlogged, bucket, ghost, drainpipe,
            glass_jar, grain_bin, cellar, piano, snare, gutted,
            user_ir]


def to565be(im):
    """RGB565, high byte first (the order the pedal streams to the LCD)."""
    import numpy as np
    a = np.asarray(im.convert('RGB')).astype(np.uint16)
    v = ((a[..., 0] >> 3) << 11) | ((a[..., 1] >> 2) << 5) | (a[..., 2] >> 3)
    return v.astype('>u2').tobytes()


def from565be(b):
    import numpy as np
    v = np.frombuffer(b, '>u2').reshape(H, W).astype(np.uint32)
    r = ((v >> 11) & 31) * 255 // 31; g = ((v >> 5) & 63) * 255 // 63; bl = (v & 31) * 255 // 31
    return Image.fromarray(np.dstack([r, g, bl]).astype('uint8'))


def build_all():
    return [f() for f in PICTURES]


if __name__ == '__main__':
    import sys
    out = sys.argv[1] if len(sys.argv) > 1 else __import__('ghr_paths').ART
    ims = build_all()
    sheet = Image.new('RGB', (7 * (W + 6) + 6, 3 * (H + 6) + 6), (10, 10, 14))
    for i, im in enumerate(ims):
        im = from565be(to565be(im))
        im.save(f'{out}/pic{i:02d}.png')
        sheet.paste(im, (6 + (i % 7) * (W + 6), 6 + (i // 7) * (H + 6)))
    sheet.resize((sheet.width * 2, sheet.height * 2), Image.NEAREST).save(f'{out}/pics_sheet.png')
    print('ok', BG565 == 0x31A9)
