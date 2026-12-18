"""The shop list shows a doll's sell price past $655.35 (ANT, 2026-12-18).

item_config holds a doll from 0x8000 cents on as 0x8000 | dollars (install.py
sell_stored), the game keeping prices as u16. The shop menu's script decodes
it for the selection window and the sale (make_sell_price.py); the LIST is
drawn by the game's code, which showed the Silver Doll at $334.68 (0x8000 |
700 read as cents).

Two list-drawing functions read a row's sell price twice each - once for the
cents, once for the dollars, the /100 being the 0x51EB851F multiply right
after - with `ldrhne rX, [r0, #0x1a]` (the row's sell price; the row is r0,
NE when it exists):

    0x00385E10  ldrhne r6, [r0, #0x1A]
    0x00385E94  ldrhne r6, [r0, #0x1A]
    0x00386D88  ldrhne fp, [r0, #0x1A]
    0x00386E0C  ldrhne fp, [r0, #0x1A]

Each becomes `blne` to a routine that does the same load and, from 0x8000 on,
turns it into (value - 0x8000) * 100; the flags are free there (the next
instructions set nothing they read) and lr is dead (both functions call out
right after). The routines sit between befriend.py's cave (ends 0x004BFE78)
and fieldpoll.py's (0x004BFF00).
"""

import struct

from befriend import BX_LR, CODE_BASE, NE, R0, R1, R6, FP, _Asm, branch, \
    cmp, ldrh, mov, pop, push

SELL_CAVE = 0x004BFE80
SELL_END = 0x004BFF00
LO = 0x3
MARK, UNIT = 0x8000, 100
HOOKS = {0x00385E10: R6, 0x00385E94: R6, 0x00386D88: FP, 0x00386E0C: FP}
ORIGINAL = {0x00385E10: 0x11D061BA, 0x00385E94: 0x11D061BA,
            0x00386D88: 0x11D0B1BA, 0x00386E0C: 0x11D0B1BA}


def _sub(rd, rn, value):
    from befriend import _imm
    return 0xE2400000 | rn << 16 | rd << 12 | _imm(value)


def _mul(rd, rm, rs):
    return 0xE0000090 | rd << 16 | rs << 8 | rm


def cave():
    a = _Asm(SELL_CAVE, SELL_END)
    for reg in sorted(set(HOOKS.values())):
        a.label(f"r{reg}")
        a.emit(ldrh(reg, R0, 0x1A),
               cmp(reg, MARK),
               (BX_LR & 0x0FFFFFFF) | (LO << 28),
               _sub(reg, reg, MARK),
               push(R1),
               mov(R1, UNIT),
               _mul(reg, reg, R1),
               pop(R1),
               BX_LR)
    return a.finish()


def records():
    """IPS records (offset in code.bin, bytes): the routines, then the hooks."""
    marks, words = cave()
    out = [(SELL_CAVE - CODE_BASE, struct.pack(f"<{len(words)}I", *words))]
    for at, reg in sorted(HOOKS.items()):
        out.append((at - CODE_BASE, struct.pack(
            "<I", branch(at, marks[f"r{reg}"], link=True, cond=NE))))
    return out


OFFSETS = {at for at, _b in records()}
