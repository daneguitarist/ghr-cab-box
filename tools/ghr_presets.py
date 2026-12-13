"""The 128 GHR presets: which cab each one uses, what's different about its picture, and its settings.

Presets go cab by cab, in cab order. The first preset on each cab is the plain picture; the rest each add
something (a cat on the TV, a moth in the jar...). Settings come from JOYO's own factory presets (only
combinations JOYO ships), so every preset is a valid one; we only change the cab and pick which of JOYO's
power-amp / mic / EQ setups goes with it, so presets on the same cab sound a little different from each other.
"""
import struct

import ghr_irs

# cab name -> the variations after the plain one: (prop, x, y, scale, extra)
V = {
    'HONEST': [('mug', 98, 120, 1.0, {}), ('plant', 20, 120, 1.0, {}), ('lamp', 96, 120, 1.0, {}),
               ('cat_sit', 20, 120, 1.0, {}), ('hamster', 96, 120, 1.0, {})],
    'SUNDAY BEST': [('candle', 40, 30, 1.0, {}), ('bird', 42, 30, 1.0, {}), ('hat', 44, 30, 1.0, {}),
                    ('trophy', 104, 120, 0.9, {}), ('note', 16, 120, 0.9, {'txt': 'amen'})],
    'BACK PORCH': [('cat_sit', 40, 52, 1.0, {}), ('beer', 84, 52, 1.0, {}), ('radio', 70, 52, 1.0, {}),
                   ('moon', 56, 24, 1.0, {}), ('frog', 96, 119, 1.0, {})],
    'NEXT ROOM': [('note', 106, 60, 0.9, {'txt': '!!'}), ('clock', 14, 40, 1.0, {}), ('cat_sit', 16, 120, 1.0, {}),
                  ('boot', 100, 120, 1.0, {})],
    'PILLOW FORT': [('cat_loaf', 60, 18, 0.8, {}), ('duck', 98, 120, 1.0, {}), ('candle', 14, 120, 1.0, {}),
                    ('lights', 60, 10, 1.0, {})],
    'UPSTAIRS': [('cat_sit', 96, 62, 1.0, {}), ('mug', 26, 30, 0.9, {}), ('moth', 90, 30, 1.0, {})],
    'PARKING LOT': [('cone', 20, 120, 1.0, {}), ('cat_sit', 28, 98, 1.0, {}), ('beer', 70, 120, 1.0, {})],
    'CLOSET': [('boot', 28, 117, 1.0, {}), ('moth', 60, 52, 1.0, {}), ('sock', 88, 117, 1.0, {})],
    'NEXT LANE': [('cone', 12, 120, 0.9, {}), ('bird', 56, 52, 1.0, {}), ('moon', 30, 26, 1.0, {})],
    'BATHROOM': [('duck', 24, 46, 0.8, {}), ('candle', 40, 40, 0.9, {}), ('flies', 30, 104, 1.0, {})],
    'MOTEL WALL': [('lamp', 98, 76, 0.9, {}), ('cat_loaf', 40, 98, 1.0, {}), ('moth', 58, 66, 1.0, {})],
    'BLOCK PARTY': [('cat_sit', 104, 118, 1.0, {}), ('cone', 20, 120, 1.0, {}), ('smoke', 30, 88, 1.0, {})],
    'THE BUS': [('pizza', 60, 82, 1.0, {}), ('hamster', 22, 120, 1.0, {}), ('note', 96, 90, 0.9, {'txt': 'lost'})],
    'TIN CAN': [('flies', 60, 22, 1.0, {}), ('fish', 102, 120, 1.0, {}), ('cat_sit', 14, 120, 1.0, {})],
    'MOLDY': [('mushroom', 28, 114, 1.0, {}), ('frog', 92, 114, 1.0, {}), ('flies', 60, 22, 1.0, {})],
    'TV SPEAKER': [('cat_loaf', 60, 26, 1.0, {}), ('plant', 96, 26, 0.9, {}), ('cassette', 18, 121, 0.9, {})],
    'CHARRED': [('egg', 60, 40, 1.2, {}), ('sign', 22, 120, 1.0, {'txt': 'HOT'}), ('boot', 98, 121, 1.0, {})],
    'PARTY LINE': [('bird', 100, 24, 0.8, {}), ('mug', 12, 120, 1.0, {}), ('clock', 90, 40, 1.0, {})],
    'MAILBOX': [('bird', 46, 19, 1.0, {}), ('snowfall', 60, 34, 1.0, {'span': 90}), ('cat_sit', 90, 121, 1.0, {})],
    'TORN': [('boot', 94, 121, 1.0, {}), ('tape_x', 37, 48, 1.0, {}), ('cat_sit', 18, 121, 1.0, {})],
    'FLOODED': [('duck', 40, 62, 1.0, {}), ('frog', 96, 62, 1.0, {}), ('bubbles', 84, 112, 1.0, {})],
    'BUCKET': [('cat_loaf', 60, 28, 0.7, {}), ('frog', 14, 120, 1.0, {}), ('hamster', 104, 120, 0.9, {})],
    'GHOST': [('candle', 20, 121, 1.0, {}), ('pumpkin', 100, 121, 1.0, {}), ('web', 106, 14, 1.0, {'flip': True})],
    'DRAINPIPE': [('frog', 82, 121, 1.0, {}), ('rain', 70, 40, 1.0, {'span': 60}), ('bubbles', 108, 106, 1.0, {})],
    'GLASS JAR': [('moth', 50, 62, 1.0, {}), ('flies', 60, 20, 1.0, {}), ('flowers', 102, 114, 1.0, {})],
    'GRAIN BIN': [('bird', 36, 31, 0.8, {}), ('cat_sit', 12, 118, 1.0, {}), ('moon', 22, 24, 1.0, {})],
    'CELLAR': [('bolt', 44, 56, 1.0, {}), ('cat_sit', 10, 112, 0.9, {}), ('sign', 60, 84, 0.9, {'txt': 'OPEN'})],
    'PIANO': [('candle', 22, 70, 0.9, {}), ('flowers', 98, 70, 0.9, {}), ('cat_loaf', 60, 70, 0.8, {})],
    'SNARE': [('beer', 14, 118, 1.0, {}), ('music', 20, 44, 1.0, {}), ('trophy', 104, 118, 0.9, {})],
    'GUTTED': [('web', 34, 4, 1.0, {}), ('smoke', 12, 118, 1.0, {}), ('ghostie', 106, 118, 1.0, {})],
}

FIELDS = 51                   # halfwords per preset
CAB_FIELD = 7


def joyo_presets(stm, table_off):
    return [list(struct.unpack_from(f'<{FIELDS}H', stm, table_off + i * FIELDS * 2)) for i in range(128)]


def settings_pool(joyo):
    """JOYO's presets, one per distinct power-amp / mic / EQ setup, the plainest first."""
    seen, pool = set(), []
    plain = joyo[0]
    for r in [plain] + joyo:
        key = tuple(r[:CAB_FIELD] + r[CAB_FIELD + 1:])
        if key not in seen:
            seen.add(key); pool.append(r)
    return pool


def build(joyo):
    """-> list of 128 (cab index, placements, preset record)"""
    pool = settings_pool(joyo)
    out, k = [], 0
    for ci, (_, name, _) in enumerate(ghr_irs.CABS):
        for vi, var in enumerate([None] + V[name]):
            rec = list(pool[0] if vi == 0 else pool[1 + (k % (len(pool) - 1))])
            if vi:
                k += 7                              # stride through the pool so neighbours differ
            rec[CAB_FIELD] = ci
            out.append((ci, [] if var is None else [var], rec))
    assert len(out) == 128, len(out)
    return out
