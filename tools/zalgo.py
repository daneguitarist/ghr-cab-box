import random
UP = [chr(c) for c in list(range(0x300, 0x316)) + list(range(0x33D, 0x345)) + [0x346] + list(range(0x34A, 0x34D)) + [0x350, 0x351, 0x352, 0x357, 0x35B] + list(range(0x363, 0x370))]
DOWN = [chr(c) for c in list(range(0x316, 0x31A)) + list(range(0x31C, 0x334)) + list(range(0x339, 0x33D)) + [0x345, 0x347, 0x348, 0x349, 0x34D, 0x34E, 0x353, 0x354, 0x355, 0x356, 0x359, 0x35A]]
MID = [chr(c) for c in range(0x334, 0x339)]
from fontTools.ttLib import TTFont as _T
_CM = set(_T(__import__('ghr_paths').font('DejaVuSans.ttf')).getBestCmap()) & set(_T(__import__('ghr_paths').font('DejaVuSansMono.ttf')).getBestCmap())
UP = [c for c in UP if ord(c) in _CM]; DOWN = [c for c in DOWN if ord(c) in _CM]; MID = [c for c in MID if ord(c) in _CM]
def zalgo(s, up=(0, 4), down=(6, 22), mid=(0, 1), seed=1):
    r = random.Random(seed); out = ''
    for ch in s:
        out += ch
        if ch == ' ': continue
        out += ''.join(r.choice(UP) for _ in range(r.randint(*up)))
        out += ''.join(r.choice(MID) for _ in range(r.randint(*mid)))
        out += ''.join(r.choice(DOWN) for _ in range(r.randint(*down)))
    return out
