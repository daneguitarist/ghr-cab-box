"""What the home screen should look like for each GHR cab (a picture, not a screenshot)."""
import sys
from PIL import Image, ImageDraw, ImageFont
import ghr_art, ghr_irs, stm32_patch as P

SAL = (236, 170, 150); BAR = (31, 34, 61); WHITE = (240, 240, 245)
fb = lambda s: ImageFont.truetype(__import__('ghr_paths').font('DejaVuSans-Bold.ttf'), s)
fr = lambda s: ImageFont.truetype(__import__('ghr_paths').font('DejaVuSans.ttf'), s)


def screen(i, tag, name, pic):
    im = Image.new('RGB', (320, 240), ghr_art.BG); d = ImageDraw.Draw(im)
    d.text((82, 50), f'P{i + 1:03d}', fill=SAL, font=fr(30), anchor='mm')
    d.text((82, 85), tag, fill=WHITE, font=fb(12), anchor='mm')
    d.text((82, 110), name, fill=WHITE, font=fb(12), anchor='mm')
    im.paste(pic, (P.X0, P.Y0))
    d.rectangle([0, 182, 320, 240], fill=BAR)
    for x0, x1, t in [(4, 141, 'POWER AMP'), (147, 239, 'CAB/MIC'), (245, 316, 'EQ/HZ')]:
        d.rectangle([x0, 196, x1, 232], fill=SAL); d.text(((x0 + x1) / 2, 214), t, fill=WHITE, font=fb(12), anchor='mm')
    return im


if __name__ == '__main__':
    pics = ghr_art.build_all()
    tiles = [screen(i, t, n, pics[i]) for i, (t, n, _) in enumerate(ghr_irs.CABS)]
    sheet = Image.new('RGB', (4 * 326 + 6, 5 * 246 + 6), (10, 10, 14))
    for i, t in enumerate(tiles):
        sheet.paste(t, (6 + (i % 4) * 326, 6 + (i // 4) * 246))
    sheet.save(sys.argv[1], quality=90)
