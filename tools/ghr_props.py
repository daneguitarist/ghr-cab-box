"""The little things that make each of the 128 presets its own picture: a cat on the TV, a lamp, a moth...

Every prop is drawn with its bottom centre at (x, y), in the pictures' own coordinates (120 x 124), scale s.
"""
import math

from ghr_art import (Pic, W, H, SS, BG, WHITE, DIM, NAVY, RING, DARK, RUST, MOLD, MOLD2, WATER, WATER2, FIRE, FIRE2,
                     CARD, CARD2, WOOD, WOOD2, STEEL, STEEL2, GREEN, RED, YELLOW, GLASS)
from PIL import Image, ImageDraw

SCALE = 1.5               # every prop a bit bigger than drawn, so they read on a 2.4" screen
ORANGE = (230, 140, 60)
PINK = (240, 160, 190)
GREY = (150, 150, 160)
BLACKCAT = (30, 30, 36)
CREAM = (236, 226, 200)


def cat_loaf(p, x, y, s=1.0, col=ORANGE):
    w, h = 22 * s, 11 * s
    p.d.rounded_rectangle([p.s(x - w / 2), p.s(y - h), p.s(x + w / 2), p.s(y)], radius=p.s(5 * s), fill=col, outline=WHITE, width=SS // 2)
    hx = x + w / 2 - 4 * s
    p.ell(hx, y - h + 1 * s, 5 * s, 4.4 * s, col, WHITE, 0.5)
    p.poly([(hx - 4 * s, y - h - 1 * s), (hx - 3 * s, y - h - 5 * s), (hx - 0.5 * s, y - h - 2 * s)], col)
    p.poly([(hx + 0.5 * s, y - h - 2 * s), (hx + 3 * s, y - h - 5 * s), (hx + 4 * s, y - h - 1 * s)], col)
    p.line([(hx - 2.6 * s, y - h + 1 * s), (hx - 1 * s, y - h + 1 * s)], DARK, 0.5)       # asleep
    p.line([(hx + 1 * s, y - h + 1 * s), (hx + 2.6 * s, y - h + 1 * s)], DARK, 0.5)
    p.line([(x - w / 2, y - 2 * s), (x - w / 2 - 5 * s, y - 1 * s), (x - w / 2 - 6 * s, y + 2 * s)], col, 1.6 * s)


def cat_sit(p, x, y, s=1.0, col=BLACKCAT):
    p.ell(x, y - 7 * s, 6 * s, 7.5 * s, col, DIM, 0.5)
    p.ell(x, y - 17 * s, 5 * s, 4.6 * s, col, DIM, 0.5)
    p.poly([(x - 5 * s, y - 19 * s), (x - 4 * s, y - 25 * s), (x - 1 * s, y - 21 * s)], col)
    p.poly([(x + 1 * s, y - 21 * s), (x + 4 * s, y - 25 * s), (x + 5 * s, y - 19 * s)], col)
    p.ell(x - 2 * s, y - 17.5 * s, 1.1 * s, 1.3 * s, YELLOW); p.ell(x + 2 * s, y - 17.5 * s, 1.1 * s, 1.3 * s, YELLOW)
    p.line([(x + 5 * s, y - 1 * s), (x + 10 * s, y - 4 * s), (x + 10 * s, y - 10 * s)], col, 1.4 * s)


def plant(p, x, y, s=1.0):
    p.poly([(x - 5 * s, y - 9 * s), (x + 5 * s, y - 9 * s), (x + 4 * s, y), (x - 4 * s, y)], RUST, WHITE, 0.5)
    for a, l in [(-1.2, 12), (-0.6, 16), (0, 18), (0.6, 15), (1.1, 11)]:
        ex, ey = x + math.sin(a) * l * s, y - 9 * s - math.cos(a) * l * s
        p.line([(x, y - 9 * s), (ex, ey)], MOLD, 0.8)
        p.ell(ex, ey, 2.4 * s, 1.4 * s, MOLD2)


def cactus(p, x, y, s=1.0):
    p.poly([(x - 4 * s, y - 7 * s), (x + 4 * s, y - 7 * s), (x + 3 * s, y), (x - 3 * s, y)], RUST, WHITE, 0.5)
    p.d.rounded_rectangle([p.s(x - 2.5 * s), p.s(y - 22 * s), p.s(x + 2.5 * s), p.s(y - 7 * s)], radius=p.s(2.5 * s), fill=(70, 150, 80))
    p.d.rounded_rectangle([p.s(x + 2 * s), p.s(y - 17 * s), p.s(x + 6 * s), p.s(y - 14 * s)], radius=p.s(1.5 * s), fill=(70, 150, 80))
    p.d.rounded_rectangle([p.s(x + 4 * s), p.s(y - 21 * s), p.s(x + 6.5 * s), p.s(y - 14 * s)], radius=p.s(1.2 * s), fill=(70, 150, 80))
    p.ell(x, y - 22 * s, 1.6 * s, 1.6 * s, PINK)


def mug(p, x, y, s=1.0, col=WHITE):
    p.rect(x - 4 * s, y - 9 * s, x + 4 * s, y, col, DIM, 0.5)
    p.d.arc([p.s(x + 3 * s), p.s(y - 7 * s), p.s(x + 7 * s), p.s(y - 2 * s)], -90, 90, fill=col, width=SS)
    p.text(x, y - 4.5 * s, 'GHR', GREEN, 2.6 * s)
    for dx in (-1.5, 1.5):
        p.line([(x + dx * s, y - 11 * s), (x + dx * s + 1.5 * s, y - 14 * s), (x + dx * s, y - 17 * s)], DIM, 0.5)


def beer(p, x, y, s=1.0):
    p.rect(x - 3 * s, y - 10 * s, x + 3 * s, y, (200, 40, 40), WHITE, 0.5)
    p.rect(x - 3 * s, y - 6 * s, x + 3 * s, y - 4 * s, WHITE)
    p.ell(x, y - 10 * s, 3 * s, 1 * s, STEEL)


def candle(p, x, y, s=1.0):
    p.rect(x - 2.5 * s, y - 12 * s, x + 2.5 * s, y, CREAM, DIM, 0.5)
    p.poly([(x - 1.6 * s, y - 13 * s), (x, y - 19 * s), (x + 1.6 * s, y - 13 * s)], FIRE)
    p.poly([(x - 0.7 * s, y - 13 * s), (x, y - 16 * s), (x + 0.7 * s, y - 13 * s)], FIRE2)
    p.line([(x + 2.5 * s, y - 9 * s), (x + 3 * s, y - 5 * s)], CREAM, 0.8)


def lamp(p, x, y, s=1.0):
    p.rect(x - 5 * s, y - 2 * s, x + 5 * s, y, STEEL2)
    p.line([(x, y - 2 * s), (x - 4 * s, y - 14 * s), (x + 3 * s, y - 20 * s)], STEEL, 1.0)
    p.poly([(x - 1 * s, y - 24 * s), (x + 8 * s, y - 22 * s), (x + 6 * s, y - 15 * s)], YELLOW, WHITE, 0.5)


def note(p, x, y, s=1.0, txt='?', col=YELLOW):
    p.poly([(x - 7 * s, y - 14 * s), (x + 7 * s, y - 15 * s), (x + 7.5 * s, y - 1 * s), (x - 6.5 * s, y)], col, None)
    p.text(x, y - 7 * s, txt, DARK, 5 * s)


def web(p, x, y, s=1.0, flip=False):
    d = -1 if flip else 1
    for a in range(0, 91, 22):
        r = math.radians(a)
        p.line([(x, y), (x + d * math.cos(r) * 18 * s, y + math.sin(r) * 18 * s)], (210, 210, 220), 0.4)
    for rr in (5, 10, 15):
        pts = [(x + d * math.cos(math.radians(a)) * rr * s, y + math.sin(math.radians(a)) * rr * s) for a in range(0, 91, 22)]
        p.line(pts, (210, 210, 220), 0.4)
    p.ell(x + d * 9 * s, y + 11 * s, 1.6 * s, 1.6 * s, DARK)


def mushroom(p, x, y, s=1.0):
    for dx, sc in [(0, 1.0), (6, 0.7)]:
        xx = x + dx * s; ss = s * sc
        p.rect(xx - 1.6 * ss, y - 7 * ss, xx + 1.6 * ss, y, CREAM)
        p.d.pieslice([p.s(xx - 6 * ss), p.s(y - 12 * ss), p.s(xx + 6 * ss), p.s(y - 3 * ss)], 180, 360, fill=RED)
        p.ell(xx - 2 * ss, y - 9 * ss, 0.9 * ss, 0.9 * ss, WHITE); p.ell(xx + 2.5 * ss, y - 10 * ss, 0.8 * ss, 0.8 * ss, WHITE)


def frog(p, x, y, s=1.0):
    p.ell(x, y - 4 * s, 7 * s, 4.5 * s, (90, 170, 80), WHITE, 0.5)
    p.ell(x - 3.5 * s, y - 8.5 * s, 2.2 * s, 2.2 * s, (90, 170, 80)); p.ell(x + 3.5 * s, y - 8.5 * s, 2.2 * s, 2.2 * s, (90, 170, 80))
    p.ell(x - 3.5 * s, y - 8.5 * s, 1 * s, 1 * s, DARK); p.ell(x + 3.5 * s, y - 8.5 * s, 1 * s, 1 * s, DARK)
    p.line([(x - 3 * s, y - 3 * s), (x + 3 * s, y - 3 * s)], DARK, 0.4)


def duck(p, x, y, s=1.0):
    p.ell(x, y - 4 * s, 7 * s, 4 * s, YELLOW, WHITE, 0.5)
    p.ell(x + 4 * s, y - 10 * s, 3.6 * s, 3.4 * s, YELLOW, WHITE, 0.5)
    p.poly([(x + 7 * s, y - 10.5 * s), (x + 10.5 * s, y - 9.5 * s), (x + 7 * s, y - 8.5 * s)], ORANGE)
    p.ell(x + 4.8 * s, y - 11 * s, 0.7 * s, 0.7 * s, DARK)


def bird(p, x, y, s=1.0, col=(90, 120, 200)):
    p.ell(x, y - 4 * s, 5 * s, 3.6 * s, col, WHITE, 0.4)
    p.ell(x + 4 * s, y - 7 * s, 2.6 * s, 2.4 * s, col)
    p.poly([(x + 6 * s, y - 7.5 * s), (x + 9 * s, y - 7 * s), (x + 6 * s, y - 6 * s)], ORANGE)
    p.poly([(x - 4 * s, y - 5 * s), (x - 9 * s, y - 7 * s), (x - 5 * s, y - 2 * s)], col)
    p.ell(x + 4.5 * s, y - 7.6 * s, 0.6 * s, 0.6 * s, DARK)
    p.line([(x - 1 * s, y - 1 * s), (x - 1 * s, y + 1 * s)], ORANGE, 0.4); p.line([(x + 1 * s, y - 1 * s), (x + 1 * s, y + 1 * s)], ORANGE, 0.4)


def moon(p, x, y, s=1.0):
    p.ell(x, y - 7 * s, 7 * s, 7 * s, (240, 236, 200))
    p.ell(x + 3 * s, y - 9 * s, 6 * s, 6 * s, BG)
    for dx, dy in [(-12, -2), (10, -12), (-6, -14)]:
        p.ell(x + dx * s, y + dy * s, 0.6 * s, 0.6 * s, WHITE)


def lights(p, x, y, s=1.0, span=70):
    pts = [(x - span / 2 + i * span / 20, y + math.sin(i * 0.8) * 2 * s) for i in range(21)]
    p.line(pts, DIM, 0.4)
    for i, (px, py) in enumerate(pts[::2]):
        p.ell(px, py + 1.6 * s, 1.2 * s, 1.5 * s, [RED, YELLOW, GREEN, WATER2][i % 4])


def pizza(p, x, y, s=1.0):
    p.poly([(x - 8 * s, y - 2 * s), (x + 8 * s, y - 2 * s), (x, y - 16 * s)], (240, 200, 90), WHITE, 0.5)
    p.line([(x - 8 * s, y - 2 * s), (x + 8 * s, y - 2 * s)], (190, 120, 50), 1.6)
    for dx, dy in [(-2, -6), (2, -9), (0, -12)]:
        p.ell(x + dx * s, y + dy * s, 1.3 * s, 1.3 * s, RED)


def sock(p, x, y, s=1.0):
    p.poly([(x - 3 * s, y - 16 * s), (x + 3 * s, y - 16 * s), (x + 3 * s, y - 5 * s), (x + 9 * s, y - 4 * s),
            (x + 9 * s, y), (x - 3 * s, y)], (220, 220, 230), DIM, 0.5)
    p.line([(x - 3 * s, y - 13 * s), (x + 3 * s, y - 13 * s)], RED, 0.8)


def hat(p, x, y, s=1.0):
    p.ell(x, y - 1.5 * s, 14 * s, 2.6 * s, WOOD, WHITE, 0.5)
    p.d.rounded_rectangle([p.s(x - 7 * s), p.s(y - 11 * s), p.s(x + 7 * s), p.s(y - 1 * s)], radius=p.s(3 * s), fill=WOOD, outline=WHITE, width=SS // 2)
    p.line([(x - 7 * s, y - 4 * s), (x + 7 * s, y - 4 * s)], WOOD2, 1.0)


def shades(p, x, y, s=1.0):
    p.ell(x - 5 * s, y - 3 * s, 4.5 * s, 3.4 * s, DARK, WHITE, 0.5)
    p.ell(x + 5 * s, y - 3 * s, 4.5 * s, 3.4 * s, DARK, WHITE, 0.5)
    p.line([(x - 1 * s, y - 4 * s), (x + 1 * s, y - 4 * s)], WHITE, 0.6)
    p.line([(x - 7 * s, y - 5 * s), (x - 5 * s, y - 4 * s)], WATER2, 0.5)


def cassette(p, x, y, s=1.0):
    p.rect(x - 9 * s, y - 11 * s, x + 9 * s, y, (40, 40, 46), WHITE, 0.6)
    p.rect(x - 7 * s, y - 9 * s, x + 7 * s, y - 5 * s, CREAM)
    p.ell(x - 4 * s, y - 5 * s, 1.6 * s, 1.6 * s, WHITE); p.ell(x + 4 * s, y - 5 * s, 1.6 * s, 1.6 * s, WHITE)
    p.text(x, y - 8 * s, 'GHR', RED, 2.4 * s)


def hamster(p, x, y, s=1.0):
    p.ell(x, y - 5 * s, 8 * s, 5.5 * s, (220, 170, 110), WHITE, 0.5)
    p.ell(x + 5 * s, y - 7 * s, 4.4 * s, 4 * s, (220, 170, 110))
    p.ell(x + 3 * s, y - 11 * s, 1.6 * s, 1.6 * s, PINK); p.ell(x + 7 * s, y - 10.5 * s, 1.4 * s, 1.4 * s, PINK)
    p.ell(x + 6.5 * s, y - 7.5 * s, 0.8 * s, 0.8 * s, DARK); p.ell(x + 9 * s, y - 6 * s, 0.6 * s, 0.6 * s, PINK)
    p.ell(x - 2 * s, y - 4 * s, 3 * s, 2 * s, CREAM)


def flies(p, x, y, s=1.0):
    for dx, dy in [(-6, -10), (3, -16), (8, -8), (-2, -4)]:
        p.ell(x + dx * s, y + dy * s, 1 * s, 0.8 * s, DARK)
        p.ell(x + dx * s - 0.8 * s, y + dy * s - 1 * s, 0.8 * s, 0.5 * s, (200, 210, 230))
    p.line([(x - 9 * s, y - 12 * s), (x - 7 * s, y - 13 * s), (x - 5 * s, y - 11 * s)], DIM, 0.3)


def smoke(p, x, y, s=1.0):
    for i in range(4):
        p.ell(x + math.sin(i * 1.7) * 3 * s, y - 4 * s - i * 5 * s, (3 + i) * s, (2.4 + i * 0.6) * s, (110 + i * 12, 110 + i * 12, 120 + i * 12))


def bolt(p, x, y, s=1.0):
    p.poly([(x + 2 * s, y - 24 * s), (x - 5 * s, y - 10 * s), (x, y - 10 * s), (x - 3 * s, y), (x + 6 * s, y - 14 * s),
            (x + 1 * s, y - 14 * s)], YELLOW, WHITE, 0.5)


def moth(p, x, y, s=1.0):
    p.poly([(x, y - 4 * s), (x - 6 * s, y - 8 * s), (x - 5 * s, y - 1 * s)], CREAM, DIM, 0.4)
    p.poly([(x, y - 4 * s), (x + 6 * s, y - 8 * s), (x + 5 * s, y - 1 * s)], CREAM, DIM, 0.4)
    p.line([(x, y - 7 * s), (x, y - 1 * s)], WOOD2, 0.6)


def flowers(p, x, y, s=1.0):
    p.poly([(x - 3 * s, y - 9 * s), (x + 3 * s, y - 9 * s), (x + 2 * s, y), (x - 2 * s, y)], (110, 150, 200), WHITE, 0.4)
    for dx, h, col in [(-4, 9, YELLOW), (0, 12, PINK), (4, 8, WHITE)]:
        p.line([(x, y - 9 * s), (x + dx * s, y - (9 + h) * s)], MOLD, 0.5)
        p.ell(x + dx * s, y - (9 + h) * s, 2 * s, 2 * s, col)


def bubbles(p, x, y, s=1.0):
    for dx, dy, r in [(0, -4, 2.2), (4, -11, 1.6), (-3, -17, 1.2), (2, -23, 0.9)]:
        p.ell(x + dx * s, y + dy * s, r * s, r * s, None, WATER2, 0.5)


def fish(p, x, y, s=1.0, col=ORANGE):
    p.ell(x, y - 4 * s, 6 * s, 3.4 * s, col)
    p.poly([(x - 5 * s, y - 4 * s), (x - 10 * s, y - 8 * s), (x - 10 * s, y)], col)
    p.ell(x + 3 * s, y - 5 * s, 0.7 * s, 0.7 * s, DARK)


def ghostie(p, x, y, s=1.0):
    p.poly([(x - 6 * s, y), (x - 6 * s, y - 12 * s), (x - 3 * s, y - 17 * s), (x + 3 * s, y - 17 * s), (x + 6 * s, y - 12 * s),
            (x + 6 * s, y), (x + 3 * s, y - 3 * s), (x, y), (x - 3 * s, y - 3 * s)], (226, 230, 240), WHITE, 0.4)
    p.ell(x - 2 * s, y - 11 * s, 1 * s, 1.5 * s, DARK); p.ell(x + 2 * s, y - 11 * s, 1 * s, 1.5 * s, DARK)


def cone(p, x, y, s=1.0):
    p.poly([(x - 7 * s, y), (x + 7 * s, y), (x + 1.5 * s, y - 18 * s), (x - 1.5 * s, y - 18 * s)], ORANGE, WHITE, 0.4)
    p.poly([(x - 4.5 * s, y - 6 * s), (x + 4.5 * s, y - 6 * s), (x + 3.3 * s, y - 10 * s), (x - 3.3 * s, y - 10 * s)], WHITE)


def sign(p, x, y, s=1.0, txt='OPEN', col=RED):
    p.rect(x - 10 * s, y - 9 * s, x + 10 * s, y, col, WHITE, 0.5)
    p.text(x, y - 4.5 * s, txt, WHITE, 4 * s)
    p.line([(x - 6 * s, y - 9 * s), (x, y - 14 * s), (x + 6 * s, y - 9 * s)], DIM, 0.4)


def clock(p, x, y, s=1.0):
    p.ell(x, y - 8 * s, 7 * s, 7 * s, CREAM, WHITE, 0.6)
    p.line([(x, y - 8 * s), (x, y - 13 * s)], DARK, 0.6); p.line([(x, y - 8 * s), (x + 3.5 * s, y - 6 * s)], DARK, 0.6)


def radio(p, x, y, s=1.0):
    p.d.rounded_rectangle([p.s(x - 9 * s), p.s(y - 11 * s), p.s(x + 9 * s), p.s(y)], radius=p.s(2 * s), fill=(150, 60, 50), outline=WHITE, width=SS // 2)
    p.ell(x - 4 * s, y - 5.5 * s, 3.4 * s, 3.4 * s, CREAM); p.rect(x + 2 * s, y - 8 * s, x + 7 * s, y - 4 * s, YELLOW)
    p.line([(x + 6 * s, y - 11 * s), (x + 11 * s, y - 20 * s)], STEEL, 0.5)


def boot(p, x, y, s=1.0):
    p.poly([(x - 4 * s, y - 16 * s), (x + 3 * s, y - 16 * s), (x + 3 * s, y - 5 * s), (x + 10 * s, y - 3 * s), (x + 10 * s, y),
            (x - 4 * s, y)], (110, 70, 40), WHITE, 0.5)


def banana(p, x, y, s=1.0):
    p.d.arc([p.s(x - 9 * s), p.s(y - 14 * s), p.s(x + 9 * s), p.s(y + 2 * s)], 20, 160, fill=YELLOW, width=int(3 * s * SS))


def trophy(p, x, y, s=1.0):
    p.rect(x - 5 * s, y - 3 * s, x + 5 * s, y, WOOD2)
    p.line([(x, y - 3 * s), (x, y - 8 * s)], YELLOW, 1.2)
    p.d.pieslice([p.s(x - 6 * s), p.s(y - 20 * s), p.s(x + 6 * s), p.s(y - 6 * s)], 0, 180, fill=YELLOW)
    p.rect(x - 6 * s, y - 16 * s, x + 6 * s, y - 13 * s, YELLOW)


def pumpkin(p, x, y, s=1.0):
    p.ell(x, y - 6 * s, 9 * s, 6.5 * s, ORANGE, WHITE, 0.5)
    p.line([(x, y - 12 * s), (x + 1 * s, y - 15 * s)], MOLD, 1.0)
    p.poly([(x - 5 * s, y - 8 * s), (x - 2 * s, y - 8 * s), (x - 3.5 * s, y - 10 * s)], DARK)
    p.poly([(x + 2 * s, y - 8 * s), (x + 5 * s, y - 8 * s), (x + 3.5 * s, y - 10 * s)], DARK)
    p.line([(x - 4 * s, y - 4 * s), (x - 1 * s, y - 3 * s), (x + 1 * s, y - 4 * s), (x + 4 * s, y - 3 * s)], DARK, 0.6)


def bow(p, x, y, s=1.0):
    p.poly([(x, y - 4 * s), (x - 8 * s, y - 9 * s), (x - 8 * s, y + 1 * s)], RED, WHITE, 0.4)
    p.poly([(x, y - 4 * s), (x + 8 * s, y - 9 * s), (x + 8 * s, y + 1 * s)], RED, WHITE, 0.4)
    p.ell(x, y - 4 * s, 2 * s, 2 * s, RED)


def egg(p, x, y, s=1.0):
    p.ell(x, y - 2 * s, 7 * s, 2.4 * s, WHITE)
    p.ell(x + 1 * s, y - 2.5 * s, 2.4 * s, 2 * s, YELLOW)


def tape_x(p, x, y, s=1.0):
    p.line([(x - 8 * s, y - 16 * s), (x + 8 * s, y)], (200, 200, 188), 2.6 * s)
    p.line([(x + 8 * s, y - 16 * s), (x - 8 * s, y)], (200, 200, 188), 2.6 * s)


def stars(p, x, y, s=1.0):
    for dx, dy, r in [(-14, -4, 1.2), (-4, -14, 0.8), (6, -6, 1.4), (14, -16, 0.8), (0, -24, 1.0), (-12, -20, 0.7)]:
        p.ell(x + dx * s, y + dy * s, r * s, r * s, WHITE)


def rain(p, x, y, s=1.0, span=40):
    for i in range(14):
        xx = x - span / 2 + (i * 37 % span); yy = y - (i * 13 % 30) * s
        p.line([(xx, yy - 4 * s), (xx - 1.2 * s, yy)], WATER2, 0.5)


def snowfall(p, x, y, s=1.0, span=40):
    for i in range(14):
        xx = x - span / 2 + (i * 37 % span); yy = y - (i * 13 % 30) * s
        p.ell(xx, yy, 0.9 * s, 0.9 * s, WHITE)


def music(p, x, y, s=1.0, col=WHITE):
    for dx, dy in [(0, 0), (7, -8)]:
        p.ell(x + dx * s, y + dy * s - 1 * s, 1.8 * s, 1.3 * s, col)
        p.line([(x + dx * s + 1.6 * s, y + dy * s - 1 * s), (x + dx * s + 1.6 * s, y + dy * s - 8 * s)], col, 0.6)
    p.line([(x + 1.6 * s, y - 8 * s), (x + 8.6 * s, y - 16 * s)], col, 0.8)


PROPS = {f.__name__: f for f in (cat_loaf, cat_sit, plant, cactus, mug, beer, candle, lamp, note, web, mushroom, frog,
                                 duck, bird, moon, lights, pizza, sock, hat, shades, cassette, hamster, flies, smoke,
                                 bolt, moth, flowers, bubbles, fish, ghostie, cone, sign, clock, radio, boot, banana,
                                 trophy, pumpkin, bow, egg, tape_x, stars, rain, snowfall, music)}


def compose(base, seed, placements):
    """base: the finished 120x124 picture. placements: [(prop name, x, y, scale, kwargs)]. Returns a new picture,
    identical to base everywhere the props don't touch."""
    import numpy as np
    p = Pic(seed)
    p.im = base.resize((W * SS, H * SS), Image.NEAREST)
    p.d = ImageDraw.Draw(p.im)
    for name, x, y, s, kw in placements:
        PROPS[name](p, x, y, s * SCALE, **kw)
    im = p.im.resize((W, H), Image.BOX)
    a = np.asarray(im).astype(np.int16); b = np.asarray(base).astype(np.int16)
    changed = np.abs(a - b).sum(2) > 0
    # the same weather as the rest of the picture, on the new bits: scanlines, a little grain, a colour fringe
    out = a.copy()
    out[::2][changed[::2]] = (out[::2][changed[::2]] * 0.88).astype(np.int16)
    rng = np.random.default_rng(seed)
    out[changed] = np.clip(out[changed] + rng.integers(-10, 11, (changed.sum(), 1)), 0, 255)
    sh = out.copy(); sh[:, :-1, 0] = np.where(changed[:, 1:], a[:, 1:, 0], sh[:, :-1, 0])
    out = np.where(changed[..., None] | np.roll(changed, -1, 1)[..., None], sh, out)
    out[:2] = b[:2]; out[-2:] = b[-2:]; out[:, :2] = b[:, :2]; out[:, -2:] = b[:, -2:]
    return Image.fromarray(np.clip(out, 0, 255).astype('uint8'))
