"""The GHR boot screen for a Cab Box version: boot_0.3.png with a new line of small print at the bottom."""
import sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter

def make(base, text, out):
    im = Image.open(base).convert('RGB')
    clean = im.crop((0, 208, 320, 224))                      # empty screen just above the small print
    im.paste(clean, (0, 224))
    layer = Image.new('RGB', im.size, (0, 0, 0)); d = ImageDraw.Draw(layer)
    f = ImageFont.truetype(__import__('ghr_paths').font('DejaVuSansMono.ttf'), 10)
    d.text((8, 231), text, fill=(70, 125, 92), font=f, anchor='lm')
    glow = layer.filter(ImageFilter.GaussianBlur(1.2))
    from PIL import ImageChops
    im = ImageChops.add(ImageChops.add(im, glow.point(lambda v: v // 2)), layer)
    im.save(out)

if __name__ == '__main__':
    make(sys.argv[1], sys.argv[2], sys.argv[3])
