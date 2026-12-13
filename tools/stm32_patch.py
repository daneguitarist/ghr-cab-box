"""The new code in GHR Cab Box: paint a picture per preset on the home screen, from the SPI flash.

JOYO draws the cab on the home screen live, out of rectangles and circles, with one routine per size
(" 1x8", "1x10", ... picked by the last 4 characters of the cab's name). Those 8 routines sit back to back at
0x08013134-0x08013848 and are only ever called from the two places that pick one (18 calls in all, the IR one
at 0x08013848 included). We point those 18 calls at blit() and put blit(), its colour palette and a small
table where JOYO's 8 routines were. Nothing else in the program jumps into, loads from or points at that
range (checked when patching).

blit():
  - reads the current cab (0-29) and the current preset (0-127) from the variables JOYO's home screen uses
  - a user-IR slot (21-30) only gets its GHR picture while it still holds the GHR cab (its name still ends in
    our 4 characters); once you load your own IR there it shows the smashed IR monitor instead
  - paints the cab's picture, then, if the preset is using the cab it was made with, that preset's own
    variation (a cat on the TV, a lamp, ...) as a small patch over it
  - pictures are 8 bits a pixel; the colour of each pixel comes from a 256-colour palette in the program
  - no buffer: pixels stream from the SPI flash straight to the LCD; 8 bytes of stack for the preset's entry

preset_changed(): JOYO's home screen only repaints the picture when the cab's 4 characters change. Two presets
on the same cab would keep the same picture, so when the preset changes we forget the old 4 characters.

JOYO's routines used:
    0x0800DD74  set_window(x0, y0, x1, y1)       LCD column/page window, then "memory write"
    0x0800B270  HAL_GPIO_WritePin(GPIOB, 0x400, state)   SPI flash chip select (PB10)
    0x0801DCD0  delay(n)                          the short spin JOYO uses after chip select
    0x08015C34  spi_xfer(SPI2, byte) -> byte      one byte in and out of the SPI flash
    0x08004EE4  lcd_data(byte)                    one byte to the LCD
    0x08019ABC  spi_read(buf, addr, len)          read from the SPI flash into memory
    0x08007A84  (called when the preset changes; we call it first, as JOYO did)
"""
import struct

import capstone
import keystone

BASE = 0x08004000
CUR_CAB = 0x20000350          # +2: the current cab index (halfword), as JOYO's home screen reads it
PRESET = 0x200003AA           # the current preset (byte, 0-127)
PREV_TAG = 0x20000843         # the 4 characters the home screen last painted a cab for
NAMES = 0x200000EC            # 30 cab names, 20 bytes each
N_CABS, N_PRESETS = 30, 128
MONITOR = 30                  # picture 30: the IR monitor, for a user slot holding someone's own IR
PIC_W, PIC_H = 120, 124
PIC_BYTES = PIC_W * PIC_H     # 8 bits a pixel
X0, Y0 = 162, 37              # where the picture goes (centred on where JOYO draws its cabs)

FREE_FROM, FREE_TO = 0x08013134, 0x08013848   # JOYO's 8 size drawings, back to back
CALL_SITES = [0x0801064E, 0x0801065E, 0x0801066E, 0x0801067E, 0x0801068E, 0x0801069E, 0x080106AE, 0x080106BE,
              0x080106C4, 0x08013C5E, 0x08013C6E, 0x08013C7E, 0x08013C8E, 0x08013C9E, 0x08013CAE, 0x08013CBE,
              0x08013CCE, 0x08013CD4]
CALL_TARGETS = {0x080132F0, 0x08013134, 0x080131C8, 0x08013384, 0x08013460, 0x080135A0, 0x0801325C, 0x080136E0,
                0x08013848}
PRESET_HOOK = 0x080138E4      # bl 0x08007A84, run when the home screen sees a new preset
PRESET_HOOK_WAS = 0x08007A84
LED_HOOK = 0x080164EE         # bl 0x08004B88 in the SysTick handler: sets the light strip (PC2) every millisecond
LED_HOOK_WAS = 0x08004B88     # from the 3-way switch (PA1 off / PA2 sync / PA3 always) and the bypass state
TICK = 0x20000808             # HAL's millisecond counter
GPIOC_ODR, GPIOC_BRR = 0x4001100C, 0x40011014
GPIOA_IDR = 0x40010808        # PA2 low = the light switch on SYNC
LIGHTS_MAGIC = 0x4C494748     # the light engine's memory (VARS+32 on) is set up once, when this isn't there

# The hamster wheel. Its door: P128 and P001 sit side by side (the presets wrap round); rocking toe-heel between
# them 4 times within DOOR_MS, landing on P128 while it's on cab DOOR_CAB, opens it (the DSP spots the same rocking
# from the cab numbers and starts the wheel). Any other preset change shuts it. Our few bytes of memory sit above
# the top of JOYO's stack (nothing in the program goes there); at power-up they hold whatever, so "open" is a
# 32-bit magic number, never a flag.
VARS = 0x20007F00             # +0 magic, +4 steps so far, +5 last preset, +8 first step's tick, +12 the saved name
MAGIC = 0x48414D53
DOOR_PRESETS = (0, 127)
DOOR_CAB = 29
DOOR_MS = 3000
HAM_NAME = b'31.HAMSTER eek!'    # the name and its 4-character line ("HAMSTER WHEEL" is too wide)
HAM_PIC = 0xF4400             # in the SPI flash, at the end of region B (0.8: moved up so the glitched patches fit)
LED_PATTERN = 0x1515          # 32 ms steps: blink-blink-blink, rest, blink-blink-blink, rest (little feet)

# Where things go in the SPI flash. Region A: free after the DSP program (zeros in JOYO's file).
# Region B: JOYO's 8 unused 130x140 pictures (nothing in the program reads them).
REGION_A = (0x16000, 0x60000)
REGION_B = (0xA8000, 0xF8000)
N_A = 20                      # pictures 0-19 in region A, 20-30 in region B, then the preset table
TABLE = REGION_B[0] + (N_CABS + 1 - N_A) * PIC_BYTES
TABLE_ENTRY = 8               # cab, x, y, w, h, address (3 bytes, big-endian) of the preset's patch


def pic_address(i):
    return REGION_A[0] + i * PIC_BYTES if i < N_A else REGION_B[0] + (i - N_A) * PIC_BYTES


def asm_source(user_tags, lights=bytes(240)):
    """user_tags: 10 x (length of the GHR name in user slot n, its last 4 characters as bytes)."""
    assert len(lights) == 8 * N_CABS
    light_rows = '\n'.join('    .byte ' + ', '.join(str(v) for v in lights[i:i + 8]) for i in range(0, len(lights), 8))
    tags = '\n'.join(f'    .byte {ln}, 0, 0, 0\n    .word 0x{struct.unpack("<I", t)[0]:08x}' for ln, t in user_tags)
    return f"""
blit:
    push {{r3, r4, r5, r6, r7, r8, r9, r10, r11, lr}}
    sub sp, #8
    ldr r0, ={CUR_CAB:#x}
    ldrh r4, [r0, #2]
    ldr r0, ={VARS:#x}
    ldr r0, [r0]
    ldr r1, ={MAGIC:#x}
    cmp r0, r1
    bne not_ham
    cmp r4, #{DOOR_CAB}
    bne not_ham
    ldr r0, ={PRESET:#x}
    ldrb r0, [r0]
    cmp r0, #{DOOR_PRESETS[1]}
    bne not_ham
    ldr r0, ={HAM_PIC:#x}
    movs r1, #{X0}
    movs r2, #{Y0}
    movs r3, #{PIC_W}
    movs r7, #{PIC_H}
    bl draw
    b done
not_ham:
    cmp r4, #{MONITOR}
    it hs
    movhs r4, #{MONITOR}
    cmp r4, #20
    blo have_cab
    cmp r4, #{MONITOR}
    beq have_cab
    ldr r0, ={NAMES:#x}
    movs r1, #20
    mla r0, r4, r1, r0
    adr r1, user_tags
    sub.w r2, r4, #20
    add.w r1, r1, r2, lsl #3
    ldrb r2, [r1]
    ldrb r3, [r0, r2]
    cbnz r3, not_ours
    add r0, r2
    subs r0, #4
    ldr r1, [r1, #4]
    ldrb r3, [r0, #3]
    ldrb r2, [r0, #2]
    orr.w r3, r2, r3, lsl #8
    ldrb r2, [r0, #1]
    orr.w r3, r2, r3, lsl #8
    ldrb r2, [r0]
    orr.w r3, r2, r3, lsl #8
    cmp r3, r1
    beq have_cab
not_ours:
    movs r4, #{MONITOR}
have_cab:
    cmp r4, #{N_A}
    ite lo
    movlo.w r0, #{REGION_A[0]:#x}
    ldrhs r0, =0x{REGION_B[0] - N_A * PIC_BYTES:x}
    movw r1, #{PIC_BYTES}
    mla r0, r4, r1, r0
    movs r1, #{X0}
    movs r2, #{Y0}
    movs r3, #{PIC_W}
    movs r7, #{PIC_H}
    bl draw
    ldr r0, ={PRESET:#x}
    ldrb r0, [r0]
    cmp r0, #{N_PRESETS - 1}
    it hi
    movhi r0, #{N_PRESETS - 1}
    ldr r1, ={TABLE:#x}
    add.w r1, r1, r0, lsl #3
    mov r0, sp
    movs r2, #{TABLE_ENTRY}
    bl #0x08019ABC
    ldrb r0, [sp]
    cmp r0, r4
    bne done
    ldrb r3, [sp, #3]
    cbz r3, done
    ldrb r1, [sp, #1]
    adds r1, #{X0}
    ldrb r2, [sp, #2]
    adds r2, #{Y0}
    ldrb r7, [sp, #4]
    ldrb r0, [sp, #5]
    ldrb r5, [sp, #6]
    orr.w r0, r5, r0, lsl #8
    ldrb r5, [sp, #7]
    orr.w r0, r5, r0, lsl #8
    bl draw
done:
    movs r0, #0
    movs r1, #0
    movw r2, #319
    movs r3, #239
    bl #0x0800DD74
    add sp, #8
    pop {{r3, r4, r5, r6, r7, r8, r9, r10, r11, pc}}

draw:
    push {{r4, r5, r6, r7, r8, lr}}
    mov r4, r0
    mul r8, r3, r7
    mov r0, r1
    mov r1, r2
    add r2, r0, r3
    subs r2, #1
    add r3, r1, r7
    subs r3, #1
    bl #0x0800DD74
    ldr r7, =0x40010C00
    mov r0, r7
    mov.w r1, #0x400
    movs r2, #0
    bl #0x0800B270
    movs r0, #1
    bl #0x0801DCD0
    ldr r5, =0x40003800
    orr r4, r4, #0x03000000
    movs r6, #24
send_addr:
    lsr.w r1, r4, r6
    uxtb r1, r1
    mov r0, r5
    bl #0x08015C34
    subs r6, #8
    bpl send_addr
    adr r6, palette
pixels:
    mov r0, r5
    movs r1, #0xff
    bl #0x08015C34
    uxtb r0, r0
    ldrh.w r4, [r6, r0, lsl #1]
    lsrs r0, r4, #8
    bl #0x08004EE4
    uxtb r0, r4
    bl #0x08004EE4
    subs.w r8, r8, #1
    bne pixels
    mov r0, r7
    mov.w r1, #0x400
    movs r2, #1
    bl #0x0800B270
    pop {{r4, r5, r6, r7, r8, pc}}

preset_changed:
    push {{r4, r5, r6, lr}}
    bl #0x{PRESET_HOOK_WAS:08x}
    ldr r1, ={PREV_TAG:#x}
    movs r2, #0
    strb r2, [r1]
    ldr r4, ={VARS:#x}
    ldr r0, ={PRESET:#x}
    ldrb r0, [r0]
    ldrb r1, [r4, #5]
    strb r0, [r4, #5]
    ldr r2, [r4]
    ldr r3, ={MAGIC:#x}
    cmp r2, r3
    bne door_shut
    movs r2, #0
    str r2, [r4]
    ldr r5, ={NAMES + 20 * DOOR_CAB:#x}
    add r6, r4, #12
    movs r2, #20
name_back:
    ldrb r3, [r6], #1
    strb r3, [r5], #1
    subs r2, #1
    bne name_back
door_shut:
    adds r2, r0, r1
    cmp r2, #{DOOR_PRESETS[0] + DOOR_PRESETS[1]}
    bne g_reset
    cmp r0, #{DOOR_PRESETS[0]}
    beq g_step
    cmp r0, #{DOOR_PRESETS[1]}
    bne g_reset
g_step:
    ldr r3, ={TICK:#x}
    ldr r3, [r3]
    ldrb r2, [r4, #4]
    cbz r2, g_first
    ldr r5, [r4, #8]
    subs r5, r3, r5
    movw r6, #{DOOR_MS}
    cmp r5, r6
    bhi g_first
    adds r2, #1
    b g_have
g_first:
    movs r2, #1
    str r3, [r4, #8]
g_have:
    strb r2, [r4, #4]
    cmp r2, #4
    blo g_out
    cmp r0, #{DOOR_PRESETS[1]}
    bne g_out
    ldr r3, ={CUR_CAB:#x}
    ldrh r3, [r3, #2]
    cmp r3, #{DOOR_CAB}
    bne g_reset
    ldr r5, ={NAMES + 20 * DOOR_CAB:#x}
    add r6, r4, #12
    adr r1, ham_name
    movs r2, #20
name_swap:
    ldrb r3, [r5]
    strb r3, [r6], #1
    ldrb r3, [r1], #1
    strb r3, [r5], #1
    subs r2, #1
    bne name_swap
    ldr r3, ={MAGIC:#x}
    str r3, [r4]
g_reset:
    movs r2, #0
    strb r2, [r4, #4]
g_out:
    pop {{r4, r5, r6, pc}}

led:
    push {{r3, r4, r5, r6, r7, lr}}
    bl #0x{LED_HOOK_WAS:08x}
    ldr r0, ={GPIOC_ODR:#x}
    ldr r0, [r0]
    tst r0, #4
    beq led_out
    ldr r0, ={GPIOA_IDR:#x}
    ldr r0, [r0]
    tst r0, #4
    bne led_out
    ldr r4, ={VARS:#x}
    ldr r5, ={TICK:#x}
    ldr r5, [r5]
    ldr r0, [r4]
    ldr r1, ={MAGIC:#x}
    cmp r0, r1
    bne lights
    ldr r0, ={PRESET:#x}
    ldrb r0, [r0]
    cmp r0, #{DOOR_PRESETS[1]}
    bne lights
    lsrs r1, r5, #5
    and r1, r1, #15
    movw r2, #{LED_PATTERN:#x}
    lsrs r2, r1
    tst r2, #1
    bne led_out
    b led_off
lights:
    ldr r0, [r4, #32]
    ldr r1, ={LIGHTS_MAGIC:#x}
    cmp r0, r1
    beq lights_ok
    str r1, [r4, #32]
    ldr r1, =0x2545F491
    str r1, [r4, #36]
    movs r1, #0
    str r1, [r4, #40]
    str r1, [r4, #44]
    str r1, [r4, #48]
    str r1, [r4, #52]
lights_ok:
    ldr r0, ={CUR_CAB:#x}
    ldrh r0, [r0, #2]
    cmp r0, #{N_CABS}
    bhs led_out
    adr r6, light_table
    add.w r6, r6, r0, lsl #3
    ldr r7, [r4, #36]
    eor r7, r7, r7, lsl #13
    eor r7, r7, r7, lsr #17
    eor r7, r7, r7, lsl #5
    str r7, [r4, #36]
    ldrb r0, [r6]
    ldrb r1, [r6, #2]
    ands r2, r1, #15
    beq no_sway
    rsb r2, r2, #32
    lsl.w r3, r5, r2
    lsrs r3, r3, #23
    sbfx r2, r3, #8, #1
    eors r3, r2
    uxtb r3, r3
    ldrb r2, [r6, #1]
    muls r3, r2, r3
    add.w r0, r0, r3, lsr #8
no_sway:
    lsrs r1, r1, #4
    movs r2, #1
    lsls r2, r1
    subs r2, #1
    tst r5, r2
    bne keep_jitter
    ldrb r2, [r6, #3]
    uxtb r3, r7
    muls r3, r2, r3
    lsrs r3, r3, #8
    str r3, [r4, #48]
keep_jitter:
    ldr r3, [r4, #48]
    subs r0, r0, r3
    ldr r3, [r4, #52]
    cbz r3, no_event
    subs r3, #1
    str r3, [r4, #52]
    ldrb r0, [r6, #5]
    b clamp
no_event:
    ubfx r2, r7, #16, #14
    ldrb r3, [r6, #7]
    cmp r2, r3
    bhs clamp
    ldrb r3, [r6, #6]
    lsls r3, r3, #2
    str r3, [r4, #52]
    ldrb r0, [r6, #5]
clamp:
    usat r0, #8, r0
    ldr r1, [r4, #40]
    rsb r0, r1, r0, lsl #8
    ldrb r2, [r6, #4]
    asrs r0, r2
    add r1, r0
    str r1, [r4, #40]
    lsrs r1, r1, #8
    ldrb r0, [r4, #44]
    add r0, r1
    str r0, [r4, #44]
    cmp r0, #256
    bhs led_out
led_off:
    ldr r0, ={GPIOC_BRR:#x}
    movs r1, #4
    str r1, [r0]
led_out:
    pop {{r3, r4, r5, r6, r7, pc}}

    .ltorg
    .align 2
light_table:
{light_rows}
ham_name:
    .ascii "{HAM_NAME.decode().ljust(20, chr(0)).replace(chr(0), chr(92) + '0')}"
user_tags:
{tags}
    .align 2
palette:
"""


def thumb_bl(frm, to):
    """BL from frm to to (Thumb-2, encoding T1). Our own: keystone gets a BL to a fixed address 2 bytes off when
    it sits at an address that is 2 past a multiple of 4 inside a longer piece of code (seen 2026-12-12)."""
    off = to - (frm + 4)
    assert -(1 << 24) <= off < (1 << 24) and off % 2 == 0
    v = off & 0x1FFFFFF
    s, i1, i2, imm10, imm11 = v >> 24, (v >> 23) & 1, (v >> 22) & 1, (v >> 12) & 0x3FF, (v >> 1) & 0x7FF
    j1, j2 = (1 - i1) ^ s, (1 - i2) ^ s
    hw1, hw2 = 0xF000 | s << 10 | imm10, 0xD000 | j1 << 13 | j2 << 11 | imm11
    out = struct.pack('<HH', hw1, hw2)
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB + capstone.CS_MODE_MCLASS)
    ins = next(md.disasm(out, frm))
    assert ins.mnemonic == 'bl' and int(ins.op_str.lstrip('#'), 16) == to, (hex(frm), hex(to), ins.op_str)
    return out


def assemble(at, user_tags, palette565, lights=bytes(240)):
    import re
    ks = keystone.Ks(keystone.KS_ARCH_ARM, keystone.KS_MODE_THUMB)
    src = asm_source(user_tags, lights)
    # calls to JOYO's routines: assembled as a placeholder BL (to the next instruction), then encoded by us
    targets = [int(t, 16) for t in re.findall(r'^\s*bl #0x([0-9a-fA-F]+)\s*$', src, re.M)]
    src = re.sub(r'^(\s*)bl #0x[0-9a-fA-F]+\s*$', r'\1.short 0xf000\n\1.short 0xf800', src, flags=re.M)
    enc, _ = ks.asm(src, at)
    code = bytearray(enc)
    mdp = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB + capstone.CS_MODE_MCLASS)
    holes = [i.address for i in mdp.disasm(bytes(code), at)
             if i.mnemonic == 'bl' and int(i.op_str.lstrip('#'), 16) == i.address + 4]
    assert len(holes) == len(targets), (len(holes), len(targets))
    for a, t in zip(holes, targets):
        code[a - at:a - at + 4] = thumb_bl(a, t)
    code = bytes(code)
    # keystone doesn't hand back symbol addresses: find them, and check each one by what's there
    tag_bytes = b''.join(bytes([ln, 0, 0, 0]) + t for ln, t in user_tags)
    labels = {'blit': at, 'palette': at + len(code), 'user_tags': at + len(code) - len(tag_bytes)}
    assert code.endswith(tag_bytes) and labels['palette'] % 4 == 0
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB + capstone.CS_MODE_MCLASS)
    md2 = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB + capstone.CS_MODE_MCLASS)
    for ins in md.disasm(code[:len(code) - len(tag_bytes)], at):
        if ins.mnemonic == 'push.w' and ins.op_str == '{r4, r5, r6, r7, r8, lr}':
            labels.setdefault('draw', ins.address)
        if ins.mnemonic == 'push' and ins.op_str in ('{r4, lr}', '{r4, r5, r6, lr}', '{r3, r4, r5, r6, r7, lr}'):
            nxt = next(md2.disasm(code[ins.address - at + 2:ins.address - at + 6], ins.address + 2))
            if nxt.mnemonic == 'bl' and int(nxt.op_str.lstrip('#'), 16) == PRESET_HOOK_WAS:
                labels['preset_changed'] = ins.address
            if nxt.mnemonic == 'bl' and int(nxt.op_str.lstrip('#'), 16) == LED_HOOK_WAS:
                labels['led'] = ins.address
    assert {'draw', 'preset_changed', 'led'} <= labels.keys(), labels
    name = HAM_NAME.ljust(20, b'\0')
    labels['ham_name'] = labels['user_tags'] - 20
    assert code[labels['ham_name'] - at:labels['ham_name'] - at + 20] == name
    labels['light_table'] = labels['ham_name'] - len(lights)
    assert code[labels['light_table'] - at:labels['ham_name'] - at] == lights
    pal = b''.join(struct.pack('<H', c) for c in palette565)
    assert len(pal) == 512
    return code + pal, labels


def bl(frm, to):
    return thumb_bl(frm, to)


def disasm(code, at):
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB + capstone.CS_MODE_MCLASS)
    return [f'{i.address:08x}  {i.bytes.hex():12s} {i.mnemonic} {i.op_str}' for i in md.disasm(code, at)]


def check_free_range(stm):
    """Nothing outside FREE_FROM..FREE_TO may branch into, load from or point at it, except the 18 calls."""
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB + capstone.CS_MODE_MCLASS)
    md.skipdata = True
    for i in range(0, len(stm) - 3, 2):
        v = struct.unpack_from('<I', stm, i)[0] & ~1
        if FREE_FROM <= v < FREE_TO:
            raise AssertionError(f'a stored address points into the free range at 0x{BASE + i:08x}')
    import re
    br = re.compile(r'^(b|bl|blx|cbz|cbnz)(eq|ne|cs|cc|hs|lo|mi|pl|vs|vc|hi|ls|ge|lt|gt|le|al)?(\.w|\.n)?$')
    lit = re.compile(r'\[pc, #(-?0x[0-9a-f]+|-?\d+)\]')
    for ins in md.disasm(bytes(stm), BASE):
        if FREE_FROM <= ins.address < FREE_TO:
            continue
        ops = ins.op_str
        m = re.search(r'#(0x[0-9a-f]+)$', ops)
        if br.match(ins.mnemonic) and m:
            t = int(m.group(1), 16)
            if FREE_FROM <= t < FREE_TO and not (ins.address in CALL_SITES and t in CALL_TARGETS):
                raise AssertionError(f'{ins.address:#x} {ins.mnemonic} {ops}')
        m = lit.search(ops)
        if m and ins.mnemonic.startswith(('ldr', 'vldr', 'adr')):
            t = ((ins.address + 4) & ~3) + int(m.group(1), 0)
            if FREE_FROM <= t < FREE_TO:
                raise AssertionError(f'{ins.address:#x} {ins.mnemonic} {ops}')


def patch(stm, user_tags, palette565, lights=bytes(240)):
    """stm: the STM32 program (bytearray, loaded at BASE)."""
    for s in CALL_SITES:
        md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB + capstone.CS_MODE_MCLASS)
        ins = next(md.disasm(bytes(stm[s - BASE:s - BASE + 4]), s))
        assert ins.mnemonic == 'bl' and int(ins.op_str.lstrip('#'), 16) in CALL_TARGETS, hex(s)
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB + capstone.CS_MODE_MCLASS)
    ins = next(md.disasm(bytes(stm[PRESET_HOOK - BASE:PRESET_HOOK - BASE + 4]), PRESET_HOOK))
    assert ins.mnemonic == 'bl' and int(ins.op_str.lstrip('#'), 16) == PRESET_HOOK_WAS
    ins = next(md.disasm(bytes(stm[LED_HOOK - BASE:LED_HOOK - BASE + 4]), LED_HOOK))
    assert ins.mnemonic == 'bl' and int(ins.op_str.lstrip('#'), 16) == LED_HOOK_WAS
    check_free_range(stm)

    blob, labels = assemble(FREE_FROM, user_tags, palette565, lights)
    assert FREE_FROM + len(blob) <= FREE_TO, (len(blob), FREE_TO - FREE_FROM)
    o = FREE_FROM - BASE
    stm[o:FREE_TO - BASE] = blob + bytes.fromhex('00bf') * ((FREE_TO - FREE_FROM - len(blob)) // 2)
    for s in CALL_SITES:
        stm[s - BASE:s - BASE + 4] = bl(s, labels['blit'])
    stm[PRESET_HOOK - BASE:PRESET_HOOK - BASE + 4] = bl(PRESET_HOOK, labels['preset_changed'])
    stm[LED_HOOK - BASE:LED_HOOK - BASE + 4] = bl(LED_HOOK, labels['led'])
    return labels, len(blob)


if __name__ == '__main__':
    code, labels = assemble(FREE_FROM, [(16, b'abcd')] * 10, list(range(256)), bytes(range(240)))
    print(len(code), 'bytes of', FREE_TO - FREE_FROM, {k: hex(v) for k, v in labels.items()})
    print('\n'.join(disasm(code[:labels['user_tags'] - FREE_FROM], FREE_FROM)))
