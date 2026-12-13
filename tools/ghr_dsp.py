"""GHR WOBBLE: the warble and dropouts, added to the Cab Box's own DSP program (ADSP-21478 SHARC).

Where it goes (found by reading JOYO's DSP program with our disassembler):
  - Once a sample, JOYO's audio function at 0x128531 ends with  DM(0x95004) = R0  at 0x12861C (the finished
    sample, after the cab), then copies it to the output buffer. We replace that one instruction with a CALL to
    our routine, which reads R0, does its thing, stores DM(0x95004) itself and returns.
  - The current cab number is DM(0xC37CD) (0-29; 1000 = cab off), what JOYO passes to its convolution.
    JOYO keeps all 30 IRs in DSP memory at 0xB2000 + 1024 n as floats (24-bit value / 2^23, exactly).
  - JOYO's program carries a test-tone generator nobody calls (0x1299EE / 0x129A3A) with a 4000-word sine
    table at 0x9500F. That table's memory becomes our delay line, state and per-cab settings. Our code goes in
    the free program memory right after JOYO's (short-word 0x129D00-0x129FFF).

Per sample:
  write the sample into a 2048-sample delay line; read it back with a delay that moves:
    wow (slow sine-ish LFO) + flutter (fast LFO) + drift (smoothed random wander) on top of a base delay,
    read with linear interpolation, so the pitch bends instead of stepping;
  multiply by a gain that falls to a "floor" for a while now and then (dropouts) and comes back, always through
    a one-pole smoother, so nothing clicks;
  a cab only wobbles while its slot still holds the GHR IR (checked against one sample of it), so your own IRs
  in the user slots are left alone. Cab off, or any cab without settings: the delay glides to 0 and the gain to 1.
"""
import math
import re
import struct
import sys

import numpy as np

sys.path.insert(0, __import__('os').path.dirname(__import__('os').path.abspath(__file__)))
import sharc_asm as A
import sharc_dis as D

SR = 48000.0
CALL_AT = 0x12861C                 # DM(0x95004) = R0  (48-bit)
CAB = 0xC37CD                      # the cab number JOYO passes to its convolution (0x12454A -> 0x1244BB)
IRS = 0xB2000
OUT = 0x95004
BUF, BUFLEN = 0x95010, 1024        # the dead test-tone table's memory
ST = BUF + BUFLEN                  # 0x95810: state (24 words) + register save area
N_CABS = 30
SINE_BLOCK = (0x95010, 3999)       # JOYO's INIT_L32 block we replace
FREE_END = 0x95FAF

# state words
(W, RNG, GAIN, HOLD, DCUR, CTL, GTARGET, GCOEF_S, MIX, MIXT, CNT1, TGT1, V11, V12, CNT2, TGT2, V21, V22, LASTCNT,
 HOLDOFF, FXMIX, FXMIXT) = range(22)
FXA, FXP1, FXP2, FXP3 = 38, 39, 40, 41            # the cab's extra effect: which one is running, its settings
CTRL = 8                           # the wobble's controls move every 8 samples; the sound moves every sample
# the hamster wheel: the secret door (rocking between two cabs), then the wheel itself
LASTCAB, GCOUNT, GTIME, HAM, HENV, HSPD, HC, HS, SQA, SQE, SQC, SQS = range(22, 34)
TMP = 56                           # scratch
CLR, CLRPTR = 62, 63               # clearing the effects' memory after a switch (16 words a sample)
SAVE = ST + 64
TBL = ST + 80                      # 0x95460
N_ENTRIES = N_CABS + 4             # + "not our IR", "cab number 30+", "cab off", the hamster wheel
HAM_ENTRY = N_CABS + 3
# table words: two random movers (wander, nerves): mean steps between new targets, +-depth (samples), smoothing;
# dropouts: chance per step, level, mean length (steps), fade; the extra effect and its 3 settings
SIG, EN, PER1, DEP1, COEF1, PER2, DEP2, COEF2, DPROB, DFLOOR, DLEN, GCOEF, FX, P1, P2, P3 = range(16)
FX_STRINGS, FX_TV, FX_REVERB, FX_RATTLE, FX_HAMSTER = 1, 3, 4, 5, 6
# The door: P001 and P128 sit next to each other (the presets wrap), on these two cabs. Rocking between them
# 4 times within GWIN seconds, landing on DOOR[1], opens it; any other cab change closes it.
DOOR = (0, 29)
GWIN = 3.0
# The wheel: it spins up when you play (harder = faster) and coasts down when you stop; the sound rides round
# on it (pitch from the delay swinging, volume from facing you or not), and it squeaks once a turn.
HAM_REV_MAX = 5.0                  # turns a second at full tilt
HAM_W_MAX = 2 * math.pi * HAM_REV_MAX * CTRL / SR
HAM_ENV_FULL = 0.25                # how loud counts as full tilt
HAM_ENV_DEC = math.exp(-1 / (0.3 * SR / CTRL))
HAM_UP, HAM_DOWN = 1 - math.exp(-1 / (0.6 * SR / CTRL)), 1 - math.exp(-1 / (2.5 * SR / CTRL))
HAM_DEPTH = 24.0                   # samples the delay swings: ~25 cents of pitch at full tilt
HAM_TREM = 0.5                     # how far the volume dips when the sound faces away
SQ_HZ, SQ_SPREAD, SQ_END_HZ, SQ_LEN, SQ_DECAY, SQ_MAX = 2700.0, 0.35, 1950.0, 0.06, 0.04, 1e-30   # 0.8.1: no squeak (Dane); 1e-30, not 0, so the code keeps 0.8's exact layout
# PIANO's strings: 8 sympathetic strings (an upright with the pedal held down), each a delay line one period
# long that feeds back through a damping filter, so the notes you play set them ringing for seconds
STRINGS_HZ = [174.61, 207.65, 246.94, 277.18, 329.63, 392.0, 466.16, 587.33]   # F3 G#3 B3 C#4 E4 G4 A#4 D5
STR_LEN = [int(round(SR / f)) for f in STRINGS_HZ]
STR_SEND, STR_FEEDBACK, STR_DAMP, STR_LEVEL, STR_CLIP = 0.012, 0.997, 0.5, 4.0, 0.6
REV_LEN = [229, 317, 409, 523]     # reverb: four feedback lines, mixed (Householder) every sample
REV_SEND, REV_LEVEL, REV_LFO_HZ = 0.35, 0.8, 0.7
# 0.8.2, the ducker: dense playing could pile the room / the strings up past full scale (Dane: GRAIN BIN, PIANO).
# When dry + effect would go over DUCK_T, the effect (only) is turned down just enough, fast; then it comes
# back over ~0.4 s. Below DUCK_T nothing changes. Then the sum is held inside +-0.999.
DUCK = 42                          # state word: how far the effect is ducked (0 = not at all)
DUCK_T = 0.94
DUCK_ATT = 1 - math.exp(-1 / (0.0003 * SR))
DUCK_REL = math.exp(-1 / (0.4 * SR))
TV_HZ = (60.0, 15734.0)            # mains hum, and the line whine of an old TV tube
# the effects' memory (only one effect runs at a time): 32 words of state, then the delay lines; all of it is
# wiped (16 words a sample, while no effect runs) whenever the effect changes
FXS_WORDS = 16
CLR_CHUNKS = -(-(FXS_WORDS + max(sum(STR_LEN), sum(REV_LEN))) // 16)
FXS = FREE_END - 16 * CLR_CHUNKS
PTR, LP = 0, 8                     # strings: write positions, damping filters
RPTR, RLP, LC, LS = 0, 4, 8, 9     # reverb: write positions, damping filters, its slow LFO
OSC = 0                            # TV: the two oscillators
RL, RB, PK, ENV, NF, O2 = range(6) # rattle: filter, loudest lately, envelope, noise, output
STR_BASE = FXS + FXS_WORDS
STR_ADDR = [STR_BASE + sum(STR_LEN[:i]) for i in range(len(STR_LEN))]
REV_ADDR = [STR_BASE + sum(REV_LEN[:i]) for i in range(4)]
# after the per-cab table: the strings' line addresses and lengths, then the rattle settings blocks
STRC = TBL + 16 * N_ENTRIES
RVC = STRC + 16                   # reverb lines: address, length, length - 10 (float), LFO share, length (float), end address
REV_K = [1.0, -1.0, 0.6, -0.6]
RATTLE_NAMES = ['torn', 'gutted', 'snare']
RATTLE_AT = {n: RVC + 24 + 16 * i for i, n in enumerate(RATTLE_NAMES)}
CODE_NW = RVC + 24 + 16 * len(RATTLE_NAMES)
CODE = 2 * CODE_NW
# rattle settings block words
(R_F, R_Q, R_PL, R_PB, R_TWO, R_PKDEC, R_FLOOR, R_RATIO, R_K, R_DEC, R_NC, R_NL, R_NH, R_SQ, R_OC, R_G) = range(16)
BASE_DELAY = 400.0                 # samples: every wobbling cab sits on the same delay, so changing between
                                   # them never glides; to and from a still cab it crossfades instead
INCOUNT = 0x9500E                  # JOYO's input-sample counter: if it jumped, JOYO skipped us (muted)

F = lambda v: '0x%08X' % struct.unpack('<I', struct.pack('<f', v))[0]


def _rand():
    """xorshift32 on R2; leaves a uniform [0,1) float in F4 (uses R4, R5, R8; F3 = 1.0 must survive)."""
    return """
    R5 = LSHIFT R2 BY 13
    R2 = R2 XOR R5
    R5 = LSHIFT R2 BY -17
    R2 = R2 XOR R5
    R5 = LSHIFT R2 BY 5
    R2 = R2 XOR R5
    R4 = LSHIFT R2 BY -8
    R8 = -24
    F4 = FLOAT R4 BY R8"""


def _mover(n, cnt, tgt, v1, v2, per, dep, coef):
    """A random mover: every so often (random gap around PER steps) pick a new target in +-DEP, and follow it
    through two smoothing poles, so the pitch bends smoothly, never in steps. Adds its value to F7."""
    return f"""
    R6 = DM({ST + cnt:#x})
    R6 = R6 - 1
    [48] IF GT JUMP keep{n}""" + _rand() + f"""
    F4 = F4 + F4
    F4 = F4 - F3
    F5 = DM({dep}, I4)
    F4 = F4 * F5
    DM({ST + tgt:#x}) = R4""" + _rand() + f"""
    F5 = {F(0.5)}
    F4 = F4 + F5
    F5 = DM({per}, I4)
    F4 = F4 * F5
    R6 = TRUNC F4
    R6 = R6 + 1
keep{n}:
    DM({ST + cnt:#x}) = R6
    F6 = DM({coef}, I4)
    F4 = DM({ST + tgt:#x})
    F5 = DM({ST + v1:#x})
    F4 = F4 - F5
    F4 = F4 * F6
    F5 = F5 + F4
    DM({ST + v1:#x}) = R5
    F4 = DM({ST + v2:#x})
    F5 = F5 - F4
    F5 = F5 * F6
    F4 = F4 + F5
    DM({ST + v2:#x}) = R4
    F7 = F7 + F4"""


ASM = (f"""
wobble:
    DM({SAVE + 8:#x}) = I4
    I4 = {SAVE:#x}
    DM(I4, M6) = R1
    DM(I4, M6) = R2
    DM(I4, M6) = R3
    DM(I4, M6) = R4
    DM(I4, M6) = R5
    DM(I4, M6) = R6
    DM(I4, M6) = R7
    DM(I4, M6) = R8
    R1 = DM({ST + CTL:#x})
    R1 = R1 - 1
    DM({ST + CTL:#x}) = R1
    [48] IF GE JUMP sample
    R1 = {CTRL - 1}
    DM({ST + CTL:#x}) = R1
    R2 = DM({ST + RNG:#x})
    R3 = PASS R2
    R4 = 0x2545F491
    IF EQ R2 = R4
    ; ---- which settings: the cab's own, or "cab off" / "cab number 30+" / "not our IR"
    R4 = DM({CAB:#x})
    ; ---- the secret door: rocking between DOOR[0] and DOOR[1] 4 times within GWIN, landing on DOOR[1]
    R5 = DM({ST + LASTCAB:#x})
    COMP(R4, R5)
    [48] IF EQ JUMP g_same
    DM({ST + LASTCAB:#x}) = R4
    R3 = M5
    DM({ST + HAM:#x}) = R3
    R6 = R4 + R5
    R7 = {DOOR[0] + DOOR[1]}
    COMP(R6, R7)
    [48] IF NE JUMP g_reset
    R7 = {DOOR[0]}
    COMP(R4, R7)
    [48] IF EQ JUMP g_step
    R7 = {DOOR[1]}
    COMP(R4, R7)
    [48] IF NE JUMP g_reset
g_step:
    R6 = DM({ST + GCOUNT:#x})
    R6 = PASS R6
    [48] IF NE JUMP g_count
    R7 = {int(GWIN * SR / CTRL)}
    DM({ST + GTIME:#x}) = R7
g_count:
    R6 = R6 + 1
    DM({ST + GCOUNT:#x}) = R6
    R7 = 4
    COMP(R6, R7)
    [48] IF LT JUMP g_same
    R7 = {DOOR[1]}
    COMP(R4, R7)
    [48] IF NE JUMP g_same
    R7 = 1
    DM({ST + HAM:#x}) = R7
    R7 = M5
    DM({ST + HSPD:#x}) = R7
g_reset:
    R6 = M5
    DM({ST + GCOUNT:#x}) = R6
g_same:
    R6 = DM({ST + GTIME:#x})
    R6 = R6 - 1
    [48] IF GT JUMP g_tick
    R6 = M5
    DM({ST + GCOUNT:#x}) = R6
g_tick:
    DM({ST + GTIME:#x}) = R6
    R5 = {TBL + 16 * (N_CABS + 2):#x}
    R3 = 1000
    COMP(R4, R3)
    [48] IF EQ JUMP have_entry
    R5 = {TBL + 16 * (N_CABS + 1):#x}
    R3 = {N_CABS}
    COMPU(R4, R3)
    [48] IF GE JUMP have_entry
    R6 = LSHIFT R4 BY 10
    R7 = {IRS + 1:#x}
    R6 = R6 + R7
    I4 = R6
    R7 = DM(M5, I4)
    R5 = {TBL + 16 * N_CABS:#x}
    R6 = LSHIFT R4 BY 4
    R8 = {TBL:#x}
    R6 = R6 + R8
    I4 = R6
    R8 = DM({SIG}, I4)
    COMP(R7, R8)
    IF EQ R5 = R6
have_entry:
    R6 = DM({ST + HAM:#x})
    R6 = PASS R6
    R7 = {TBL + 16 * HAM_ENTRY:#x}
    IF NE R5 = R7
    I4 = R5
    F3 = {F(1.0)}
    R4 = DM({EN}, I4)
    F4 = FLOAT R4
    DM({ST + MIXT:#x}) = R4
    F7 = {F(BASE_DELAY)}""" + _mover(1, CNT1, TGT1, V11, V12, PER1, DEP1, COEF1) + _mover(2, CNT2, TGT2, V21, V22, PER2, DEP2, COEF2) + f"""
    ; ---- the hamster wheel (door open): speed from how hard you play, the turn, the Doppler (0.8.2: no squeak)
    R6 = DM({ST + HAM:#x})
    R6 = PASS R6
    [48] IF EQ JUMP no_wheel
    F4 = ABS F0
    F6 = DM({ST + HENV:#x})
    F5 = {F(HAM_ENV_DEC)}
    F6 = F6 * F5
    F6 = MAX(F6, F4)
    DM({ST + HENV:#x}) = R6
    F5 = {F(HAM_W_MAX / HAM_ENV_FULL)}
    F6 = F6 * F5
    F5 = {F(HAM_W_MAX)}
    F6 = MIN(F6, F5)
    F8 = DM({ST + HSPD:#x})
    F6 = F6 - F8
    F5 = {F(HAM_UP)}
    F4 = {F(HAM_DOWN)}
    R1 = M5
    COMP(F6, F1)
    IF LT F5 = F4
    F6 = F6 * F5
    F8 = F8 + F6
    DM({ST + HSPD:#x}) = R8
    F5 = DM({ST + HC:#x})
    F6 = DM({ST + HS:#x})
    F4 = PASS F5
    IF EQ F5 = F3
    F4 = F6 * F8
    F5 = F5 + F4
    F4 = F5 * F8
    F4 = F6 - F4
    DM({ST + HC:#x}) = R5
    DM({ST + HS:#x}) = R4
    F1 = {F(HAM_DEPTH)}
    F1 = F4 * F1
    F7 = F7 + F1
no_wheel:
    R4 = M5
    COMP(F7, F4)
    IF LT F7 = F4
    F4 = {F(1000.0)}
    COMP(F7, F4)
    IF GE F7 = F4
    DM({ST + DCUR:#x}) = R7
    ; ---- dropouts: random chance, random length (0-2x the mean), faded in and out
    F4 = DM({GCOEF}, I4)
    DM({ST + GCOEF_S:#x}) = R4
    F5 = DM({DFLOOR}, I4)
    R6 = DM({ST + HOLD:#x})
    R6 = R6 - 1
    [48] IF GE JUMP stored
    R6 = M5""" + _rand() + f"""
    F8 = DM({DPROB}, I4)
    COMP(F4, F8)
    F5 = F3
    [48] IF GE JUMP stored""" + _rand() + f"""
    F4 = F4 + F4
    F8 = DM({DLEN}, I4)
    F4 = F4 * F8
    R6 = TRUNC F4
    R6 = R6 + 1
    F5 = DM({DFLOOR}, I4)
stored:
    DM({ST + HOLD:#x}) = R6
    DM({ST + GTARGET:#x}) = R5
    ; ---- the cab's extra effect: fade the old one out before switching to the new one
    R4 = DM({FX}, I4)
    R5 = DM({ST + FXA:#x})
    R6 = M5
    COMP(R4, R5)
    [48] IF EQ JUMP fx_same
    F7 = DM({ST + FXMIX:#x})
    F7 = PASS F7
    [48] IF NE JUMP fx_target
    DM({ST + FXA:#x}) = R4
    R5 = {CLR_CHUNKS}
    DM({ST + CLR:#x}) = R5
    R5 = {FXS:#x}
    DM({ST + CLRPTR:#x}) = R5
    R5 = R4
fx_same:
    F4 = DM({P1}, I4)
    DM({ST + FXP1:#x}) = R4
    F4 = DM({P2}, I4)
    DM({ST + FXP2:#x}) = R4
    F4 = DM({P3}, I4)
    DM({ST + FXP3:#x}) = R4
    R5 = PASS R5
    [48] IF EQ JUMP fx_target
    R7 = DM({ST + CLR:#x})
    R7 = PASS R7
    [48] IF GT JUMP fx_target
    R6 = {F(1.0)}
fx_target:
    DM({ST + FXMIXT:#x}) = R6
    DM({ST + RNG:#x}) = R2
    ; ---- every sample: crossfade between straight and wobbling
sample:
    R1 = DM({INCOUNT:#x})
    R2 = DM({ST + LASTCNT:#x})
    DM({ST + LASTCNT:#x}) = R1
    R2 = R2 + 1
    COMP(R1, R2)
    R3 = DM({ST + HOLDOFF:#x})
    R4 = {int(BASE_DELAY) + 16}
    IF NE R3 = R4
    R3 = R3 - 1
    R4 = M5
    IF LT R3 = R4
    DM({ST + HOLDOFF:#x}) = R3
    F1 = DM({ST + MIX:#x})
    F2 = DM({ST + MIXT:#x})
    F2 = F2 - F1
    F3 = {F(0.002)}
    F2 = F2 * F3
    F1 = F1 + F2
    F3 = {F(0.0001)}
    COMP(F1, F3)
    R3 = M5
    IF LT R1 = R3
    DM({ST + MIX:#x}) = R1
    R4 = DM({ST + W:#x})
    R5 = {BUF:#x}
    R6 = R4 + R5
    I4 = R6
    DM(M5, I4) = R0
    R2 = {BUFLEN - 1:#010x}
    F1 = PASS F1
    [48] IF EQ JUMP advance
    F3 = DM({ST + GAIN:#x})
    F7 = DM({ST + GTARGET:#x})
    F7 = F7 - F3
    F8 = DM({ST + GCOEF_S:#x})
    F7 = F7 * F8
    F3 = F3 + F7
    DM({ST + GAIN:#x}) = R3
    R7 = DM({ST + HOLDOFF:#x})
    R7 = PASS R7
    R8 = M5
    IF GT R3 = R8
    F7 = DM({ST + DCUR:#x})
    F6 = FLOAT R4
    F6 = F6 - F7
    R8 = M5
    COMP(F6, F8)
    F8 = {F(float(BUFLEN))}
    IF LT F6 = F6 + F8
    R7 = TRUNC F6
    F8 = FLOAT R7
    F8 = F6 - F8
    R7 = R7 AND R2
    R6 = R7 + 1
    R6 = R6 AND R2
    R6 = R6 + R5
    I4 = R6
    F6 = DM(M5, I4)
    R7 = R7 + R5
    I4 = R7
    F7 = DM(M5, I4)
    F6 = F6 - F7
    F6 = F6 * F8
    F6 = F7 + F6
    F6 = F6 * F3
    F6 = F6 - F0
    F6 = F6 * F1
    F0 = F0 + F6
advance:
    R4 = R4 + 1
    R4 = R4 AND R2
    DM({ST + W:#x}) = R4
    ; ---- after a switch, clear the shared memory, 16 words a sample
    R3 = DM({ST + CLR:#x})
    R3 = R3 - 1
    [48] IF LT JUMP cleared
    DM({ST + CLR:#x}) = R3
    I4 = DM({ST + CLRPTR:#x})
    R3 = M5
    DM(I4, M6) = R3
    DM(I4, M6) = R3
    DM(I4, M6) = R3
    DM(I4, M6) = R3
    DM(I4, M6) = R3
    DM(I4, M6) = R3
    DM(I4, M6) = R3
    DM(I4, M6) = R3
    DM(I4, M6) = R3
    DM(I4, M6) = R3
    DM(I4, M6) = R3
    DM(I4, M6) = R3
    DM(I4, M6) = R3
    DM(I4, M6) = R3
    DM(I4, M6) = R3
    DM(I4, M6) = R3
    DM({ST + CLRPTR:#x}) = I4
cleared:
    ; ---- the cab's extra effect (faded in and out; F1 = how much)
    F1 = DM({ST + FXMIX:#x})
    F2 = DM({ST + FXMIXT:#x})
    F2 = F2 - F1
    F3 = {F(0.002)}
    F2 = F2 * F3
    F1 = F1 + F2
    F3 = {F(0.0001)}
    COMP(F1, F3)
    R3 = M5
    IF LT R1 = R3
    DM({ST + FXMIX:#x}) = R1
    F1 = PASS F1
    [48] IF EQ JUMP done
    R4 = DM({ST + FXA:#x})
    R5 = {FX_TV}
    COMP(R4, R5)
    [48] IF EQ JUMP fx_tv
    R5 = {FX_REVERB}
    COMP(R4, R5)
    [48] IF EQ JUMP fx_reverb
    R5 = {FX_RATTLE}
    COMP(R4, R5)
    [48] IF EQ JUMP fx_rattle
    R5 = {FX_HAMSTER}
    COMP(R4, R5)
    [48] IF EQ JUMP fx_hamster
    R5 = {FX_STRINGS}
    COMP(R4, R5)
    [48] IF NE JUMP done
    ; ---- PIANO's strings: 8 delay lines, each fed back through a damping filter
    F8 = {F(STR_SEND)}
    F8 = F0 * F8
    R5 = M5
    R4 = {STRC:#x}
strings:
    I4 = R4
    R1 = DM({FXS + PTR - STRC}, I4)
    R7 = DM(M5, I4)
    R7 = R1 + R7
    F2 = DM({FXS + LP - STRC}, I4)
    I4 = R7
    F6 = DM(M5, I4)
    F6 = F6 - F2
    F3 = {F(STR_DAMP)}
    F6 = F6 * F3
    F2 = F2 + F6
    F3 = {F(STR_FEEDBACK)}
    F6 = F2 * F3
    F6 = F6 + F8
    DM(M5, I4) = R6
    F5 = F5 + F6
    I4 = R4
    DM({FXS + LP - STRC}, I4) = R2
    R1 = R1 + 1
    R7 = DM(8, I4)
    COMP(R1, R7)
    R7 = M5
    IF GE R1 = R7
    DM({FXS + PTR - STRC}, I4) = R1
    R4 = R4 + 1
    R7 = {STRC + 8:#x}
    COMP(R4, R7)
    [48] IF LT JUMP strings
    F6 = {F(STR_LEVEL)}
    F5 = F5 * F6
    F6 = {F(STR_CLIP)}
    COMP(F5, F6)
    IF GT F5 = F6
    F6 = {F(-STR_CLIP)}
    COMP(F5, F6)
    IF LT F5 = F6
    [48] JUMP fx_add
fx_rattle:
    ; ---- a torn speaker / snare wires: a filter "hears" the cone (or the drum head) move; past a share of the
    ; loudest it has moved lately, it slaps: a pulse, held by an envelope, roughened with filtered noise
    R4 = DM({ST + FXP1:#x})
    I4 = R4
    F2 = DM({FXS + RL:#x})
    F3 = DM({FXS + RB:#x})
    F6 = DM({R_F}, I4)
    F7 = F3 * F6
    F2 = F2 + F7
    F7 = DM({R_Q}, I4)
    F7 = F3 * F7
    F4 = F0 - F2
    F4 = F4 - F7
    F4 = F4 * F6
    F3 = F3 + F4
    DM({FXS + RL:#x}) = R2
    DM({FXS + RB:#x}) = R3
    F6 = DM({R_PL}, I4)
    F2 = F2 * F6
    F6 = DM({R_PB}, I4)
    F3 = F3 * F6
    F2 = F2 + F3
    F3 = ABS F2
    F6 = DM({R_TWO}, I4)
    F3 = F3 * F6
    F2 = MAX(F2, F3)
    F3 = DM({FXS + PK:#x})
    F6 = DM({R_PKDEC}, I4)
    F3 = F3 * F6
    F3 = MAX(F3, F2)
    F6 = DM({R_FLOOR}, I4)
    F3 = MAX(F3, F6)
    DM({FXS + PK:#x}) = R3
    F6 = DM({R_RATIO}, I4)
    F7 = F3 * F6
    F2 = F2 - F7
    R6 = M5
    F2 = MAX(F2, F6)
    F6 = DM({R_K}, I4)
    F2 = F2 * F6
    F2 = MIN(F2, F3)
    F3 = DM({FXS + ENV:#x})
    F6 = DM({R_DEC}, I4)
    F3 = F3 * F6
    F3 = MAX(F3, F2)
    DM({FXS + ENV:#x}) = R3
    R2 = DM({ST + RNG:#x})@RAND@
    DM({ST + RNG:#x}) = R2
    F4 = F4 + F4
    F6 = {F(1.0)}
    F4 = F4 - F6
    F7 = DM({FXS + NF:#x})
    F6 = F4 - F7
    F2 = DM({R_NC}, I4)
    F6 = F6 * F2
    F7 = F7 + F6
    DM({FXS + NF:#x}) = R7
    F4 = F4 - F7
    F6 = DM({R_NH}, I4)
    F4 = F4 * F6
    F6 = DM({R_NL}, I4)
    F7 = F7 * F6
    F4 = F4 + F7
    F6 = DM({R_SQ}, I4)
    F4 = F4 + F6
    F4 = F4 * F3
    F7 = DM({FXS + O2:#x})
    F4 = F4 - F7
    F6 = DM({R_OC}, I4)
    F4 = F4 * F6
    F7 = F7 + F4
    DM({FXS + O2:#x}) = R7
    F6 = DM({R_G}, I4)
    F5 = F7 * F6
    [48] JUMP fx_add
fx_hamster:
    ; ---- the wheel, every sample: the volume dips as the sound faces away
    F5 = DM({ST + HC:#x})
    F6 = {F(1.0)}
    F5 = F5 - F6
    F6 = {F(HAM_TREM / 2)}
    F5 = F5 * F6
    F5 = F5 * F0
    [48] JUMP fx_add
fx_tv:
    F2 = DM({FXS + OSC + 0:#x})
    F3 = DM({FXS + OSC + 1:#x})
    F4 = F2
    F4 = PASS F4
    R5 = {F(1.0)}
    IF EQ R2 = R5
    F5 = {F(0.007853961447611999)}
    F4 = F3 * F5
    F2 = F2 + F4
    F4 = F2 * F5
    F3 = F3 - F4
    DM({FXS + OSC + 0:#x}) = R2
    DM({FXS + OSC + 1:#x}) = R3
    F6 = F3 * F3
    F6 = F6 * F3
    F7 = {F(0.5)}
    F6 = F6 * F7
    F6 = F6 + F3
    F7 = DM({ST + FXP1:#x})
    F8 = F6 * F7
    F2 = DM({FXS + OSC + 2:#x})
    F3 = DM({FXS + OSC + 3:#x})
    F4 = F2
    F4 = PASS F4
    R5 = {F(1.0)}
    IF EQ R2 = R5
    F5 = {F(1.7143795453231863)}
    F4 = F3 * F5
    F2 = F2 + F4
    F4 = F2 * F5
    F3 = F3 - F4
    DM({FXS + OSC + 2:#x}) = R2
    DM({FXS + OSC + 3:#x}) = R3
    F7 = DM({ST + FXP2:#x})
    F6 = F3 * F7
    F5 = F8 + F6
    [48] JUMP fx_add
fx_reverb:
    F8 = {F(REV_SEND)}
    F8 = F0 * F8
    F2 = DM({FXS + LC:#x})
    F3 = DM({FXS + LS:#x})
    F4 = F2
    F4 = PASS F4
    R5 = {F(1.0)}
    IF EQ R2 = R5
    F5 = {F(9.162978569764708e-05)}
    F4 = F3 * F5
    F2 = F2 + F4
    F4 = F2 * F5
    F3 = F3 - F4
    DM({FXS + LC:#x}) = R2
    DM({FXS + LS:#x}) = R3
    F4 = DM({ST + FXP3:#x})
    F2 = F3 * F4
    F3 = DM({ST + FXP2:#x})
    R5 = M5
    R4 = {RVC:#x}
rev_read:
    ; each line read a little behind its write position, that distance swayed by the LFO (linear interpolation)
    I4 = R4
    R1 = DM({FXS + RPTR - RVC}, I4)
    F6 = FLOAT R1
    F7 = DM(8, I4)
    F6 = F6 - F7
    F7 = DM(12, I4)
    F7 = F7 * F2
    F6 = F6 + F7
    R7 = M5
    COMP(F6, F7)
    F7 = DM(16, I4)
    IF LT F6 = F6 + F7
    COMP(F6, F7)
    IF GE F6 = F6 - F7
    R7 = TRUNC F6
    F1 = FLOAT R7
    F6 = F6 - F1
    DM({ST + TMP + 5:#x}) = R6
    R1 = DM(M5, I4)
    R7 = R7 + R1
    R1 = R7 + 1
    R6 = DM(20, I4)
    COMP(R1, R6)
    R6 = DM(M5, I4)
    IF GE R1 = R6
    I4 = R1
    F1 = DM(M5, I4)
    I4 = R7
    F7 = DM(M5, I4)
    F1 = F1 - F7
    F6 = DM({ST + TMP + 5:#x})
    F1 = F1 * F6
    F6 = F7 + F1
    I4 = R4
    F7 = DM({FXS + RLP - RVC}, I4)
    F6 = F6 - F7
    F6 = F6 * F3
    F7 = F7 + F6
    DM({FXS + RLP - RVC}, I4) = R7
    DM({ST + TMP - RVC}, I4) = R7
    F5 = F5 + F7
    R4 = R4 + 1
    R7 = {RVC + 4:#x}
    COMP(R4, R7)
    [48] IF LT JUMP rev_read
    F4 = {F(0.5)}
    F5 = F5 * F4
    F2 = DM({ST + FXP1:#x})
    R4 = {RVC:#x}
rev_write:
    ; each line takes its own output minus half the sum (Householder), times the feedback, plus the input
    I4 = R4
    F6 = DM({ST + TMP - RVC}, I4)
    F6 = F6 - F5
    F6 = F6 * F2
    F6 = F6 + F8
    R1 = DM({FXS + RPTR - RVC}, I4)
    R7 = DM(M5, I4)
    R7 = R1 + R7
    I4 = R7
    DM(M5, I4) = R6
    R1 = R1 + 1
    I4 = R4
    R7 = DM(4, I4)
    COMP(R1, R7)
    R7 = M5
    IF GE R1 = R7
    DM({FXS + RPTR - RVC}, I4) = R1
    R4 = R4 + 1
    R7 = {RVC + 4:#x}
    COMP(R4, R7)
    [48] IF LT JUMP rev_write
    F6 = {F(REV_LEVEL)}
    F5 = F5 * F6
fx_add:
    F1 = DM({ST + FXMIX:#x})
    F5 = F5 * F1
    ; the ducker: only the effect gets turned down, only when dry + effect would go past DUCK_T
    F6 = DM({ST + DUCK:#x})
    F1 = {F(1.0)}
    F1 = F1 - F6
    F5 = F5 * F1
    F7 = F0 + F5
    F7 = ABS F7
    F2 = {F(DUCK_REL)}
    F3 = F6 * F2
    F2 = {F(DUCK_ATT)}
    F1 = F1 * F2
    F2 = F6 + F1
    F4 = {F(DUCK_T)}
    COMP(F7, F4)
    IF GT R3 = R2
    DM({ST + DUCK:#x}) = R3
    F0 = F0 + F5
    F4 = {F(0.999)}
    F0 = MIN(F0, F4)
    F4 = {F(-0.999)}
    F0 = MAX(F0, F4)
done:
    DM({OUT:#x}) = R0
    I4 = {SAVE:#x}
    R1 = DM(I4, M6)
    R2 = DM(I4, M6)
    R3 = DM(I4, M6)
    R4 = DM(I4, M6)
    R5 = DM(I4, M6)
    R6 = DM(I4, M6)
    R7 = DM(I4, M6)
    R8 = DM(I4, M6)
    I4 = DM({SAVE + 8:#x})
    RTS
""").replace("@RAND@", _rand())

def f2i(f):
    return struct.unpack('<I', struct.pack('<f', f))[0]


def fix_floats(src):
    """F-register immediates are written as their IEEE bits; allow 'Fn = 1.0' style by hand above (we use hex)."""
    return src


def assemble(src=None, at=CODE):
    src = src or source()
    """Two passes: labels -> addresses. Branches are forced to 48 bits so pass 1 sizes hold."""
    lines = [l.split(';')[0].rstrip() for l in src.splitlines()]
    def pass_(labels):
        pc, out, addrs = at, [], {}
        for l in lines:
            s = l.strip()
            if not s:
                continue
            if s.endswith(':'):
                addrs[s[:-1]] = pc; continue
            t = s
            for name, v in labels.items():
                t = re.sub(r'\b%s\b' % name, '0x%X' % v, t)
            if re.search(r'\bJUMP\b|\bCALL\b', t) and not t.startswith('['):
                t = '[48] ' + t
            if re.search(r'\bJUMP [a-z_]+', t):           # pass 1: label not known yet
                t = re.sub(r'JUMP [a-z_]+', 'JUMP 0x%X' % at, t)
            w, n = A.assemble(t, True)
            out.append((pc, t, w, n)); pc += n
        return out, addrs
    _, labels = pass_({})
    out, labels2 = pass_(labels)
    assert labels == labels2
    return out, labels


def parcels(ins):
    par = []
    for pc, t, w, n in ins:
        for k in range(n):
            par.append((w >> (32 - 16 * k)) & 0xFFFF)
    return par


# ------------------------------------------------------------------ the per-cab settings

def settings(spec, ir1):
    """spec -> 16 table words. wander / nerves: (new targets a second, cents): random pitch bends, slow and
    jittery; drop: (dropouts a second, level it falls to (0 = silence), mean length ms (each one 0-2x), fade ms).
    ir1: the cab's IR sample 1 (24-bit int), to recognise it in the DSP's memory."""
    ms = SR / 1000
    def mover(rate, cents):
        if not rate:
            return [f2i(1.0), f2i(0.0), f2i(0.0)]
        tau = SR / rate / 8                               # samples; each of the two smoothing poles
        depth = (2 ** (cents / 1200) - 1) * math.e * tau * 1.5   # target swing whose smoothed slope bends ~cents
        return [f2i(SR / rate / CTRL), f2i(depth), f2i(1 - math.exp(-CTRL / tau))]
    wa, ne = spec.get('wander', (0, 0)), spec.get('nerves', (0, 0))
    drop = spec.get('drop', (0, 1.0, 0, 20))
    en = 1 if (wa[1] or ne[1] or drop[0]) else 0
    m1, m2 = mover(*wa), mover(*ne)
    assert struct.unpack('<f', struct.pack('<I', m1[1]))[0] + struct.unpack('<f', struct.pack('<I', m2[1]))[0] < BASE_DELAY - 4, spec
    sig = f2i(float(np.float32(ir1 / 2 ** 23)))
    return [sig, en] + m1 + m2 + [
            f2i(CTRL * drop[0] / SR), f2i(drop[1]), f2i(drop[2] * ms / CTRL if drop[0] else 0.0),
            f2i(1 - math.exp(-1 / (drop[3] * ms)))] + fx_words(spec)


def fx_words(spec):
    if spec.get('strings'):
        return [FX_STRINGS, 0, 0, 0]
    if 'tv' in spec:
        hum, whine = spec['tv']
        return [FX_TV, f2i(hum), f2i(whine), 0]
    if spec.get('hamster'):
        return [FX_HAMSTER, 0, 0, 0]
    if 'rattle' in spec:
        return [FX_RATTLE, RATTLE_AT[spec['rattle']], 0, 0]
    if 'reverb' in spec:
        rt60, damp, mod = spec['reverb']                    # seconds, damping (0 dark - 1 bright), samples
        g = 10 ** (-3 * (sum(REV_LEN) / 4) / (rt60 * SR))
        return [FX_REVERB, f2i(g), f2i(damp), f2i(mod)]
    return [0, 0, 0, 0]


# Rattles. fc/Q: the filter that "hears" the cone or the drum head (lowpass for a cone, bandpass for a head);
# two: both directions (a head) or one (a torn cone: it slaps one way); half: seconds for "the loudest lately" to
# halve; floor: the least that counts as loud (1.0 = full scale); ratio: past this share of the loudest, it slaps;
# k: how hard the slap squares up; tau: how long it rings on (s); noise: lowpass Hz, lowpassed/highpassed share;
# sq: the plain pulse's share; out: final lowpass Hz (None: none); gain.
RATTLE = {
    'torn':   dict(fc=180, Q=0.8, lp=1, bp=0, two=0, half=8, floor=0.22, ratio=0.45, k=5, tau=0.0004,
                   noise=(900, 1.2, 0.0), sq=1.0, out=1800, gain=0.8),
    'gutted': dict(fc=150, Q=0.8, lp=1, bp=0, two=0, half=8, floor=0.18, ratio=0.35, k=8, tau=0.0006,
                   noise=(700, 1.8, 0.0), sq=1.0, out=1200, gain=1.0),
    'snare':  dict(fc=190, Q=3.0, lp=0, bp=1, two=1, half=8, floor=0.4, ratio=0.35, k=3, tau=0.07,
                   noise=(2200, 0.55, 0.3), sq=0.0, out=2400, gain=0.5),     # 0.8.1: a snare in the next room, not static
}


def rattle_words(r):
    w = [0.0] * 16
    w[R_F] = 2 * math.sin(math.pi * r['fc'] / SR)
    w[R_Q] = 1 / r['Q']
    w[R_PL], w[R_PB], w[R_TWO] = r['lp'], r['bp'], r['two']
    w[R_PKDEC] = 2 ** (-1 / (r['half'] * SR))
    w[R_FLOOR], w[R_RATIO], w[R_K] = r['floor'], r['ratio'], r['k']
    w[R_DEC] = math.exp(-1 / (r['tau'] * SR))
    w[R_NC] = 1 - math.exp(-2 * math.pi * r['noise'][0] / SR)
    w[R_NL], w[R_NH], w[R_SQ] = r['noise'][1], r['noise'][2], r['sq']
    w[R_OC] = 1.0 if r['out'] is None else 1 - math.exp(-2 * math.pi * r['out'] / SR)
    w[R_G] = r['gain']
    return [f2i(v) for v in w]


def extras():
    """After the cab table: the strings' line addresses and lengths, then each rattle's settings."""
    out = STR_ADDR + STR_LEN
    out += REV_ADDR + REV_LEN + [f2i(n - 10.0) for n in REV_LEN] + [f2i(k) for k in REV_K] + [f2i(float(n)) for n in REV_LEN] + \
           [a + n for a, n in zip(REV_ADDR, REV_LEN)]
    for n in RATTLE_NAMES:
        out += rattle_words(RATTLE[n])
    assert STRC + len(out) == CODE_NW
    return out


# The wobble for each cab, by name. wow/flutter: (Hz, ms of delay swing); drift: (smoothing ms, ms of wander);
# drop: (dropouts a second, how far the level falls (0 = silence), how long (ms), fade in/out (ms)).
WOBBLE = {
    'NEXT ROOM': {'wander': (1.0, 10)},
    'PILLOW FORT': {'wander': (0.8, 6)},
    'UPSTAIRS': {'wander': (0.8, 8)},
    'PARKING LOT': {'wander': (1.0, 10), 'drop': (0.8, 0.4, 120, 10)},
    'CLOSET': {'wander': (0.8, 6)},
    'NEXT LANE': {'wander': (1.5, 15), 'nerves': (10, 6)},
    'BATHROOM': {'wander': (0.8, 6), 'reverb': (1.8, 0.45, 3)},
    'MOTEL WALL': {'wander': (1.0, 5), 'nerves': (8, 8)},
    'BLOCK PARTY': {'wander': (1.0, 15), 'drop': (1.2, 0.35, 100, 12)},
    'THE BUS': {'nerves': (6, 10), 'drop': (0.8, 0.15, 40, 3)},
    'TIN CAN': {'nerves': (5, 10)},
    'MOLDY': {'wander': (1.2, 25), 'nerves': (6, 8)},
    'TV SPEAKER': {'wander': (1.5, 8), 'nerves': (14, 10), 'drop': (0.6, 0.12, 50, 4), 'tv': (0.01, 0.003)},
    'CHARRED': {'drop': (4.0, 0.3, 10, 1.5)},
    'PARTY LINE': {'nerves': (9, 8), 'drop': (0.8, 0.05, 80, 5)},
    'MAILBOX': {'wander': (0.8, 6)},
    'TORN': {'nerves': (12, 10), 'rattle': 'torn'},
    'FLOODED': {'wander': (1.5, 30), 'nerves': (9, 12)},
    'GHOST': {'wander': (0.6, 15), 'drop': (0.15, 0.0, 400, 80)},
    'DRAINPIPE': {'wander': (0.8, 12)},
    'GRAIN BIN': {'wander': (1.0, 10), 'drop': (1.0, 0.45, 90, 10), 'reverb': (6.0, 0.55, 4)},
    'CELLAR': {'wander': (1.0, 12), 'drop': (2.5, 0.08, 60, 4), 'reverb': (3.5, 0.3, 6)},
    'PIANO': {'wander': (0.6, 8), 'strings': True},
    'GUTTED': {'nerves': (11, 10), 'drop': (5.0, 0.0, 12, 1), 'rattle': 'gutted'},
    'SNARE': {'rattle': 'snare'},
}


HAMSTER = {'wander': (0.7, 4), 'hamster': True}             # a rickety cage, and the wheel


DEBUG_NOT_OURS = {'wander': (2.0, 40)}                         # seasick: unmistakable
DEBUG_ODD_CAB = {'drop': (3.0, 0.0, 80, 2)}                 # stutter: unmistakable


def table(cabs, irs24, debug=False):
    """cabs: ghr_irs.CABS; irs24: list of each slot's IR as signed 24-bit ints. Two more entries after the
    30 cabs: what a cab whose IR isn't ours does, and what a cab number of 30 or more does. Normally both are
    "nothing"; a debug build makes them seasick / stuttering so they can be heard on the pedal."""
    out = []
    for i, (_, name, _) in enumerate(cabs):
        out += settings(WOBBLE.get(name, {}), int(irs24[i][1]))
    for spec in (DEBUG_NOT_OURS, DEBUG_ODD_CAB) if debug else ({}, {}):
        out += settings(spec, 0)
    out += settings({}, 0)                                       # cab off
    out += settings(HAMSTER, 0)                                  # the hamster wheel
    assert len(out) == 16 * N_ENTRIES
    return out + extras()


def source(debug=False):
    """The routine; debug: cabs that don't match go to the debug entries instead of straight through."""
    return ASM


def patch_listing(text, tbl, call=True, src=None, keep_sine=False):
    """JOYO's DSP boot listing (sharc_image.dump) -> the same with GHR WOBBLE in it.

    Everything of ours lives in the memory of JOYO's dead test-tone table (normal word 0x95010-0x95FAE):
    delay line + state (zeroed), the per-cab table, then the code (as VISA, at the short-word alias).
    Two things learned on the pedal (2026-12-12): code put after JOYO's own (short-word 0x129D00) stopped the
    DSP booting / ran garbage, and the stream's last (FINAL) block sat on an odd word; so: no memory outside the
    test-tone table, and the FINAL block's data kept on the same 16-byte alignment as in JOYO's stream."""
    code, labels = assemble(src or source(), CODE)
    par = parcels(code)
    end_nw = CODE_NW + (len(par) + 1) // 2
    assert end_nw + 8 <= FXS and FXS + 16 * CLR_CHUNKS <= FREE_END and TBL + len(tbl) == CODE_NW
    assert max(STR_ADDR[-1] + STR_LEN[-1], REV_ADDR[-1] + REV_LEN[-1]) <= FXS + 16 * CLR_CHUNKS
    lines = text.split('\n')
    out, skip, hit = [], False, 0
    for l in lines:
        if skip:
            if l.startswith('.'):
                skip = False
            else:
                if keep_sine:
                    out.append(l)
                continue
        if call and l.strip().endswith('; %06X' % CALL_AT):
            assert l.split(';')[0].strip() == 'DM(0x95004) = R0', l
            l = '    %-56s ; %06X' % ('[48] CALL 0x%X' % CODE, CALL_AT); hit += 1
        if l.startswith('.block INIT_L32 0x%X %d' % SINE_BLOCK):
            hit += 1
            if keep_sine:
                out.append(l); continue
            skip = True
            out.append('.block ZERO_L32 0x%X %d' % (BUF, TBL - BUF))
            out.append('.block INIT_L32 0x%X %d' % (TBL, len(tbl)))
            for i in range(0, len(tbl), 8):
                out.append('    .word32 ' + ' '.join('0x%08X' % w for w in tbl[i:i + 8]))
            if TBL + len(tbl) < CODE_NW:
                out.append('.block ZERO_L32 0x%X %d' % (TBL + len(tbl), CODE_NW - TBL - len(tbl)))
            out.append('@CODE@')
            out.append('@ZEROREST@')
            continue
        out.append(l)
    assert hit == (2 if call else 1), hit
    if keep_sine:                          # code goes over part of the sine table, loaded after it
        i = out.index('.block INIT_L32 0x%X %d' % SINE_BLOCK) + 1
        while not out[i].startswith('.'):
            i += 1
        out.insert(i, '@CODE@')
    return out, par


def finish(out, par, build, final_mod=(85984 % 16)):
    """Put the code block in, padded with NOPs so the FINAL block's data lands as it did in JOYO's stream."""
    for pad in range(0, 16):
        p = par + [0x0001] * pad                      # NOP16, after the RTS: never run
        blk = ['.block INIT_L16 0x%X %d' % (CODE, len(p))] + \
              ['    .parcel ' + ' '.join('0x%04X' % x for x in p[i:i + 8]) for i in range(0, len(p), 8)]
        end_nw = CODE_NW + (len(p) + 1) // 2
        rest = ['.block ZERO_L32 0x%X %d' % (end_nw, FREE_END - end_nw)]
        text = '\n'.join(sum([blk if l == '@CODE@' else rest if l == '@ZEROREST@' else [l] for l in out], []))
        stream = build(text)
        final_data = len(stream) - 1536
        if final_data % 16 == final_mod:
            return stream, pad
    raise AssertionError('could not align the FINAL block')


MINIMAL = f"""
wobble:
    DM({OUT:#x}) = R0
    RTS
"""
