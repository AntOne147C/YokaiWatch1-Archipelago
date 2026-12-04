"""All Befriending Possibilities: the native patch, all of it in the game.

How the game picks who befriends you (2026-11-30, from the code): after a won
battle the function at 0x00401730 walks the six enemy actors (battle +
0x10B0, stride 0x2C8) and asks each one whether it wants to befriend
(0x004879CC rolls the dice itself). Of those that say yes it keeps only the
ones with the LOWEST base chance, picks one of them at random (0x0028F5F4)
and writes it into the battle result: +0x194 the Yo-kai's param id, +0x198
its battle slot (halfword actor + 0x1A8), +0x199 its level (the actor's first
byte). Every other yes is dropped right there.

How the game shows it: the AddMember menu (seq/menu/AddMemberMenu.xq), in
its "from battle" mode, reads the result through sub15533 (native 0x003F7398,
the result from 0x002915E0 = *(*(0x005C69E8) + 0x10) + 0x34): the Yo-kai, the
model "Btl%02d" of its battle slot that walks in, its level... then asks Yes
or No and plays the medal.

What the patch does:

    0x00401754  mov fp, #0          -> bl reset    a new result
    0x004017E0  vcmpe.f32 s16, s18  -> bl record   this actor said yes
    0x0040183C  cmp r6, #0          -> bl chosen   the one the game keeps
    0x003F73C4  ldr r2, [r4,#0x194] -> bl lend     sub15533 reads the result

The first three keep every yes in a buffer. The fourth turns sub15533 into
the way to the next one: the mod's AddMember menu (make_death_hook.py) calls
it with ONE argument after each from-battle scene - that call loads the next
Yo-kai of the buffer into the result (or 0 there when none is left) and the
menu plays the very same scene again; a call with THREE arguments, at the
end, puts the game's own Yo-kai back. The scene itself calls it with six and
BattleMenu with two, which the patch leaves alone (no script of the game
calls it with one or three). 2026-12-01: a first version went through the client
with flags, and the menu never saw them - during a battle the scripts work on
a copy of the flags, written back only afterwards.

Each hook does the instruction it replaced, so the game goes on as before.
The code sits in the padding after the text segment (0x004BFCA0, text size
0x3BFCA0 in a 0x3C0000 mapping), the buffer past the end of .bss
(0x006A50DC) in the same last page:

    BUFFER + 0x00  'APBF' (written on every reset: the patch is in)
           + 0x04  seq, + 1 each time the game builds a result
           + 0x08  count (0..6)
           + 0x0C  the actor the game kept (0: none)
           + 0x10  count x 16 bytes: actor, param id, level, battle slot
           + 0x70  the result (r5)
           + 0x74  the next entry the menu gets
           + 0x7C  1 once the game's own Yo-kai is saved, at
           + 0x80  its +0x194 and + 0x84 its +0x198..+0x19B
"""

import json
import os
import struct

CODE_BASE = 0x00100000                # code.bin's first byte in memory
CAVE = 0x004BFCA0
CAVE_END = 0x004C0000
BUFFER = 0x006A5F00
MAGIC = 0x46425041                    # b"APBF" little-endian
SLOTS = 6
ENTRY = 16
RESULT_AT = 0x10 + SLOTS * ENTRY      # 0x70
NEXT_AT, SAVED_AT, SAVED_ID, SAVED_REST = 0x74, 0x7C, 0x80, 0x84
BUFFER_SIZE = 0x88
RESULT_ID, RESULT_SLOT, RESULT_LEVEL = 0x194, 0x198, 0x199
MEDALLIUM = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                         "research", "medallium.json")

RESET_AT, RECORD_AT, CHOSEN_AT = 0x00401754, 0x004017E0, 0x0040183C
LEND_AT = 0x003F73C4                  # in sub15533, r4 = result, r6 = argc
# What the four sites hold in the game: the tests check them on a dump.
ORIGINAL = {RESET_AT: 0xE3A0B000,     # mov fp, #0
            RECORD_AT: 0xEEB48AC9,    # vcmpe.f32 s16, s18
            CHOSEN_AT: 0xE3560000,    # cmp r6, #0
            LEND_AT: 0xE5942194}      # ldr r2, [r4, #0x194]
LOOKUP = 0x0029EF34                   # actor id -> record, [record] = param id

# Snartle's four battle forms: the game itself turns them into the one
# Snartle at a fixed level (0x00401898..0x004018FC); `lend` does the same.
SNARTLE = 0xFCF8E405
SNARTLE_FORMS = {0x99860887: 5, 0x008F593D: 10, 0x778869AB: 20,
                 0xE9ECFC08: 40}

AL, EQ, NE, HS = 0xE, 0x0, 0x1, 0x2
R0, R1, R2, R3, R4, R5, R6 = 0, 1, 2, 3, 4, 5, 6
FP, IP, SP, LR, PC = 11, 12, 13, 14, 15


def _cond(word, cond):
    return (word & 0x0FFFFFFF) | (cond << 28)


def _imm(value):
    """ARM's rotated 8-bit immediate."""
    for rot in range(16):
        v = ((value << (2 * rot)) | (value >> (32 - 2 * rot))) & 0xFFFFFFFF
        if v < 0x100:
            return (rot << 8) | v
    raise ValueError(f"{value:#x} is not an ARM immediate")


def ldr(rd, rn, off=0, cond=AL):
    return _cond(0xE5900000 | rn << 16 | rd << 12 | off, cond)


def str_(rd, rn, off=0, cond=AL):
    return _cond(0xE5800000 | rn << 16 | rd << 12 | off, cond)


def ldrb(rd, rn, off):
    return 0xE5D00000 | rn << 16 | rd << 12 | off


def strb(rd, rn, off):
    return 0xE5C00000 | rn << 16 | rd << 12 | off


def ldrh(rd, rn, off):
    return 0xE1D000B0 | rn << 16 | rd << 12 | (off >> 4) << 8 | (off & 0xF)


def add(rd, rn, value):
    return 0xE2800000 | rn << 16 | rd << 12 | _imm(value)


def add_lsl(rd, rn, rm, shift):
    return 0xE0800000 | rn << 16 | rd << 12 | shift << 7 | rm


def mov(rd, value, cond=AL):
    return _cond(0xE3A00000 | rd << 12 | _imm(value), cond)


def cmp(rn, value):
    return 0xE3500000 | rn << 16 | _imm(value)


def cmp_r(rn, rm):
    return 0xE1500000 | rn << 16 | rm


def tst(rn, value):
    return 0xE3100000 | rn << 16 | _imm(value)


def push(*regs):
    return 0xE92D0000 | sum(1 << r for r in regs)


def pop(*regs):
    return 0xE8BD0000 | sum(1 << r for r in regs)


BX_LR = 0xE12FFF1E


def branch(at, target, link=True, cond=AL):
    delta = (target - (at + 8)) >> 2
    if not -(1 << 23) <= delta < (1 << 23):
        raise ValueError("branch out of range")
    return _cond((0xEB000000 if link else 0xEA000000) | (delta & 0xFFFFFF),
                 cond)


class _Asm:
    """Words at `base`, with labels, branches to them and a literal pool."""

    def __init__(self, base=None, end=None):
        self.words, self.labels = [], {}
        self.base = CAVE if base is None else base
        self.end = CAVE_END if end is None else end

    def here(self):
        return self.base + 4 * len(self.words)

    def label(self, name):
        self.labels[name] = len(self.words)

    def emit(self, *words):
        self.words += list(words)

    def lit(self, rd, value, cond=AL):
        self.words.append(("lit", rd, value, cond))

    def b(self, name, cond=AL, link=False):
        self.words.append(("b", name, cond, link))

    def call(self, target):
        self.words.append(("call", target))

    def finish(self):
        pool = []
        for w in self.words:
            if isinstance(w, tuple) and w[0] == "lit" and w[2] not in pool:
                pool.append(w[2])
        pool_at = len(self.words)
        out = []
        for i, w in enumerate(self.words):
            at = self.base + 4 * i
            if not isinstance(w, tuple):
                out.append(w)
            elif w[0] == "lit":
                _k, rd, value, cond = w
                target = self.base + 4 * (pool_at + pool.index(value))
                out.append(_cond(0xE59F0000 | rd << 12 | (target - (at + 8)),
                                 cond))
            elif w[0] == "b":
                _k, name, cond, link = w
                out.append(branch(at, self.base + 4 * self.labels[name], link,
                                  cond))
            elif w[0] == "jump":
                out.append(branch(at, w[1], link=False))
            else:
                out.append(branch(at, w[1]))
        out += pool
        if self.base + 4 * len(out) > self.end:
            raise ValueError("cave too small")
        marks = {k: self.base + 4 * v for k, v in self.labels.items()}
        return marks, out

    def jump(self, target):
        self.words.append(("jump", target))


def cave():
    """(entry points, code words) of the four routines and their literals."""
    a = _Asm()

    # reset: a new result (r5, kept). r0 is live; r1, ip free.
    a.label("reset")
    a.lit(IP, BUFFER)
    a.emit(ldr(R1, IP, 4), add(R1, R1, 1), str_(R1, IP, 4),
           mov(R1, 0), str_(R1, IP, 8), str_(R1, IP, 0xC),
           str_(R1, IP, NEXT_AT), str_(R1, IP, SAVED_AT),
           str_(R5, IP, RESULT_AT))
    a.lit(R1, MAGIC)
    a.emit(str_(R1, IP, 0), mov(FP, 0), BX_LR)

    # chosen: r6 is the actor the game keeps (or 0). r1, ip free.
    a.label("chosen")
    a.lit(IP, BUFFER)
    a.emit(str_(R6, IP, 0xC), cmp(R6, 0), BX_LR)

    # record: r6 said yes. r0-r3, ip free; s16-s18 survive calls.
    a.label("record")
    a.emit(push(R4, LR))
    a.lit(IP, BUFFER)
    a.emit(ldr(R1, IP, 8), cmp(R1, SLOTS))
    a.b("record_done", HS)
    a.emit(ldr(R1, R6, 0x1A0))
    a.call(LOOKUP)
    a.lit(IP, BUFFER)
    a.emit(ldr(R1, IP, 8), add_lsl(R2, IP, R1, 4),
           str_(R6, R2, 0x10), cmp(R0, 0), ldr(R0, R0, 0, NE),
           str_(R0, R2, 0x14), ldrb(R3, R6, 0), str_(R3, R2, 0x18),
           add(R3, R6, 0x100), ldrh(R3, R3, 0xA8), str_(R3, R2, 0x1C),
           add(R1, R1, 1), str_(R1, IP, 8))
    a.label("record_done")
    a.emit(ORIGINAL[RECORD_AT], pop(R4, PC))

    # lend: sub15533 is about to read the result (r4) for r6 arguments.
    # r0-r3, ip free; r4-r8 must survive; ends with the replaced load.
    a.label("lend")
    a.emit(cmp(R6, 1))
    a.b("lend_next", EQ)
    a.emit(cmp(R6, 3))                    # (BattleMenu itself uses 2)
    a.b("lend_back", EQ)
    a.b("lend_out")

    a.label("lend_next")                  # one argument: the next Yo-kai
    a.lit(IP, BUFFER)
    a.emit(ldr(R0, IP, SAVED_AT), cmp(R0, 0))
    a.b("lend_loop", NE)
    a.emit(ldr(R0, R4, RESULT_ID), str_(R0, IP, SAVED_ID),
           ldr(R0, R4, RESULT_SLOT), str_(R0, IP, SAVED_REST),
           mov(R0, 1), str_(R0, IP, SAVED_AT))
    a.label("lend_loop")
    a.emit(ldr(R1, IP, NEXT_AT), ldr(R0, IP, 8), cmp_r(R1, R0))
    a.b("lend_none", HS)
    a.emit(add_lsl(R2, IP, R1, 4), add(R1, R1, 1), str_(R1, IP, NEXT_AT),
           ldr(R0, R2, 0x10), ldr(R3, IP, 0xC), cmp_r(R0, R3))
    a.b("lend_loop", EQ)                  # the game's own: already shown
    a.emit(ldr(R0, R2, 0x14), cmp(R0, 0))
    a.b("lend_loop", EQ)
    a.emit(str_(R0, R4, RESULT_ID), ldr(R3, R2, 0x1C),
           strb(R3, R4, RESULT_SLOT), ldr(R3, R2, 0x18),
           strb(R3, R4, RESULT_LEVEL))
    for form, level in SNARTLE_FORMS.items():
        a.lit(R3, form)
        a.emit(cmp_r(R0, R3), mov(R3, level, EQ))
        a.b("lend_snartle", EQ)
    a.b("lend_out")
    a.label("lend_snartle")
    a.emit(strb(R3, R4, RESULT_LEVEL))
    a.lit(R0, SNARTLE)
    a.emit(str_(R0, R4, RESULT_ID))
    a.b("lend_out")
    a.label("lend_none")                  # none left: 0 tells the menu
    a.emit(mov(R0, 0), str_(R0, R4, RESULT_ID))
    a.b("lend_out")

    a.label("lend_back")                  # three arguments: the game's own
    a.lit(IP, BUFFER)
    a.emit(ldr(R0, IP, SAVED_AT), cmp(R0, 0))
    a.b("lend_out", EQ)
    a.emit(ldr(R0, IP, SAVED_ID), str_(R0, R4, RESULT_ID),
           ldr(R0, IP, SAVED_REST), str_(R0, R4, RESULT_SLOT),
           mov(R0, 0), str_(R0, IP, SAVED_AT))

    a.label("lend_out")
    a.emit(ORIGINAL[LEND_AT], BX_LR)
    return a.finish()


HOOKS = ((RESET_AT, "reset"), (RECORD_AT, "record"), (CHOSEN_AT, "chosen"),
         (LEND_AT, "lend"))


def records():
    """IPS records (offset in code.bin, bytes): the cave, then the hooks."""
    marks, words = cave()
    out = [(CAVE - CODE_BASE, struct.pack(f"<{len(words)}I", *words))]
    for at, name in HOOKS:
        out.append((at - CODE_BASE, struct.pack("<I", branch(at, marks[name]))))
    return out


OFFSETS = {at for at, _b in records()}


def parse(raw):
    """The buffer's bytes -> (seq, chosen actor, [(actor, id, level, slot)],
    result address) or None when the patch has never written it."""
    if len(raw) < BUFFER_SIZE:
        return None
    magic, seq, count, chosen = struct.unpack_from("<4I", raw, 0)
    if magic != MAGIC or count > SLOTS:
        return None
    rows = [struct.unpack_from("<4I", raw, 0x10 + i * ENTRY)
            for i in range(count)]
    result = struct.unpack_from("<I", raw, RESULT_AT)[0]
    return seq, chosen, rows, result


def extras(raw):
    """(seq, result address, [(param id, level, battle slot)]) the game did
    NOT keep: every yes but its own, Snartle's forms made Snartle as the game
    does."""
    got = parse(raw)
    if got is None:
        return None
    seq, chosen, rows, result = got
    out = []
    for actor, yokai, level, slot in rows:
        if actor == chosen or not yokai:
            continue
        if yokai in SNARTLE_FORMS:
            yokai, level = SNARTLE, SNARTLE_FORMS[yokai]
        out.append((yokai, max(1, min(99, level & 0xFF)), slot & 0xFF))
    return seq, result, out


def names(path=MEDALLIUM):
    """param id -> the Yo-kai's name, from the Medallium table."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    out = {}
    for entry in data.get("befriended") or ():
        for script in entry.get("scripts") or ():
            out[int(script)] = entry.get("name") or "?"
    return out
