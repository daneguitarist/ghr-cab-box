"""The light strip, per cab (GHR Cab Box 0.7.1).

The strip on the side of the Cab Box is one green light on one pin (PC2). JOYO's SysTick handler sets it every
millisecond from the 3-way switch: OFF, SYNC (on unless bypassed), ALWAYS. We leave OFF and ALWAYS alone. In SYNC,
whenever JOYO has the light on, the cab's own pattern plays instead: dimmed by switching it on and off every
millisecond (the average is the brightness, like a dimmer), made of

    level   the resting brightness (0-255)
    sway    a slow triangle wave on top: how far (0-255) and how long a swing (ms, a power of two)
    jitter  every so often (ms, a power of two) pull it down by a random amount up to this much
    events  now and then (per second) jump to a level for a while (ms): a blink off, a flash, a firefly
    smooth  how slowly the light follows all that (a power of two, in ms; 0 = at once)

Each cab's pattern is 8 bytes in the STM32 program; stm32_patch.py has the code that plays them, and model()
below is the same thing in Python, to check the code against.
"""
import math

STEADY = dict(level=255)

LIGHTS = {
    'HONEST': STEADY,
    'SUNDAY BEST': STEADY,
    'BACK PORCH': dict(level=210, event=(110, 30, 3.0)),                                    # porch light, moths
    'NEXT ROOM': dict(level=50, event=(6, 400, 0.15)),                                      # under the door; someone walks past
    'PILLOW FORT': dict(level=60, sway=(60, 4096), smooth=16),                              # a flashlight under the blanket
    'UPSTAIRS': dict(level=100, event=(35, 80, 0.6), smooth=4),                             # footsteps shake the bulb
    'PARKING LOT': dict(level=180, jitter=(60, 8), event=(30, 120, 0.8), smooth=4),         # a buzzing sodium lamp
    'CLOSET': dict(level=35),                                                               # a crack of light
    'NEXT LANE': dict(level=130, event=(255, 150, 0.25)),                                   # somebody bowled a strike
    'BATHROOM': dict(level=235, event=(0, 40, 0.6)),                                        # a fluorescent tube
    'MOTEL WALL': dict(level=210, jitter=(30, 4), event=(0, 60, 1.2)),                      # the VACANCY sign
    'BLOCK PARTY': dict(level=25, sway=(230, 512), event=(0, 100, 1.2)),                    # party lights, ~117 bpm
    'THE BUS': dict(level=40, sway=(210, 2048), event=(0, 40, 0.8), smooth=8),              # streetlights going by
    'TIN CAN': STEADY,
    'MOLDY': dict(level=45, sway=(50, 4096), jitter=(20, 64), smooth=32),                   # a sickly glow
    'TV SPEAKER': dict(level=235, jitter=(190, 64), event=(0, 50, 0.6), smooth=2),          # TV light on the wall
    'CHARRED': dict(level=160, jitter=(140, 32), event=(255, 20, 1.5), smooth=64),          # embers, the odd pop
    'PARTY LINE': dict(level=50, jitter=(50, 8), event=(255, 1000, 0.2)),                   # it's ringing
    'MAILBOX': dict(level=200),
    'TORN': dict(level=225, event=(0, 16, 6.0)),                                            # stuttering
    'FLOODED': dict(level=60, sway=(60, 4096), jitter=(120, 32), smooth=32),                # light through water
    'BUCKET': STEADY,
    'GHOST': dict(level=10, sway=(225, 4096), event=(0, 400, 0.15), smooth=8),              # breathing; now and then gone
    'DRAINPIPE': dict(level=25, event=(230, 24, 0.7)),                                      # drips catching the light
    'GLASS JAR': dict(level=0, event=(255, 300, 0.4), smooth=128),                          # a firefly in a jar
    'GRAIN BIN': dict(level=70, sway=(60, 8192), event=(10, 90, 1.0), smooth=4),            # dust and wind
    'CELLAR': dict(level=80, sway=(175, 2048), event=(0, 60, 2.5), smooth=4),               # a bare bulb, swinging
    'PIANO': dict(level=150, sway=(50, 8192), smooth=16),                                   # a warm lamp
    'SNARE': dict(level=200, jitter=(70, 4)),                                               # rattling
    'GUTTED': dict(level=20, event=(255, 12, 5.0)),                                         # sparks
}

L, D, PJ, J, S, EV, ED, EC = range(8)       # the 8 bytes: level, sway depth, sway/jitter periods, jitter, smooth,
EVENT_ONE = 16384                           # event level, event length (4 ms units), event chance (per ms, /16384)


def lg2(ms):
    k = int(round(math.log2(ms)))
    assert 2 ** k == ms, ms
    return k


def encode(p):
    b = [0] * 8
    b[L] = p.get('level', 255)
    if 'sway' in p:
        b[D] = p['sway'][0]; b[PJ] |= lg2(p['sway'][1])
        assert 8 <= b[PJ] <= 15
    if 'jitter' in p:
        b[J] = p['jitter'][0]; b[PJ] |= lg2(p['jitter'][1]) << 4
    if p.get('smooth'):
        b[S] = lg2(p['smooth'])
    if 'event' in p:
        lvl, ms, rate = p['event']
        b[EV] = lvl; b[ED] = round(ms / 4); b[EC] = max(1, round(rate / 1000 * EVENT_ONE))
        assert 1 <= b[ED] <= 255 and b[EC] <= 255, p
    assert all(0 <= v <= 255 for v in b) and b[S] <= 15
    return bytes(b)


def table(cabs):
    """cabs: ghr_irs.CABS -> 30 x 8 bytes, in cab order."""
    names = [n for _, n, _ in cabs]
    assert set(LIGHTS) == set(names), set(LIGHTS) ^ set(names)
    return b''.join(encode(LIGHTS[n]) for n in names)


class Model:
    """The light engine, exactly as the STM32 code does it (integer for integer). step() -> light on?"""
    def __init__(self):
        self.rng, self.out, self.acc, self.jt, self.evt = 0x2545F491, 0, 0, 0, 0

    def step(self, tick, pat):
        r = self.rng
        r ^= (r << 13) & 0xFFFFFFFF; r ^= r >> 17; r ^= (r << 5) & 0xFFFFFFFF
        self.rng = r
        b = pat[L]
        p = pat[PJ] & 15
        if p:
            t = ((tick << (32 - p)) & 0xFFFFFFFF) >> 23
            if t >= 256: t = 511 - t
            b += (pat[D] * t) >> 8
        ji = pat[PJ] >> 4
        if tick & ((1 << ji) - 1) == 0:
            self.jt = ((r & 0xFF) * pat[J]) >> 8
        b -= self.jt
        if self.evt:
            self.evt -= 1; b = pat[EV]
        elif ((r >> 16) & 0x3FFF) < pat[EC]:
            self.evt = pat[ED] * 4; b = pat[EV]
        b = min(max(b, 0), 255)
        self.out += ((b << 8) - self.out) >> pat[S]
        self.acc = (self.acc & 0xFF) + (self.out >> 8)
        return self.acc >= 256
