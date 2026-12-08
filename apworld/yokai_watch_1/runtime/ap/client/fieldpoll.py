"""The field poll: the mod's hook run by the game itself, everywhere.

The client cannot call the game; it raises a flag and the mod's prog_common
does the work (a Death Link, an item bubble, a trap) from a hook in a
function the game calls by itself. 2026-12-01: the hook in WatchUpdateAura
took a request within a second - but only outdoors (ANT: "only outside").
Counters (Test52) showed why: indoors the field's player update (the
function ending at 0x0042F540) never calls the watch routines at all - not
a flag of the lens, a whole branch.

So that update's single exit, which every one of its paths reaches (twelve
branches), now calls the mod's AP_Poll the way the game calls
WatchUpdateAura: in the script context of the field's MENU button
(RPGMenuBtn, 0x9A200E50, there on every field map), and only while that
context is idle (+0x1DC == 0, the game's own check before such a call - a
bubble's CreateSpeech waits in there). AP_Poll does nothing unless the
client raised a request, which it only does once the player walks.

    0x0042F540  add r0, sp, #0x1C -> bl poll (which does it last)

Counters at COUNTERS (read by the client on each map change, journal):
    +0x00 the update's exit ran      +0x04 the Menu button was busy
    +0x08 ... not found              +0x0C AP_Poll called
    +0x10 its +0x174 last seen       +0x14 its +0x1DC last seen
"""

import struct
import zlib

from befriend import (BX_LR, CODE_BASE, EQ, IP, LR, NE, R0, R1, R4, _Asm,
                      add, cmp, ldr, pop, push, str_, branch)

POLL_CAVE = 0x004BFF00                # after befriend.py's cave
POLL_END = 0x004C0000
EXIT_AT = 0x0042F540                  # the field update's common exit
EXIT_ORIGINAL = 0xE28D001C            # add r0, sp, #0x1C
FIND_OBJECT = 0x003322CC              # (list, name crc) -> object
CALL_SCRIPT = 0x002FCB98              # (object + 0x1B0, function crc)
OBJECTS = 0x005C696C
MENU_BUTTON = 0x9A200E50              # crc32("RPGMenuBtn")
POLL_FUNCTION = "AP_Poll"
COUNTERS = 0x006A5FA0                 # after befriend.py's buffer (0x88)


def _count(a, k):
    a.lit(IP, COUNTERS)
    a.emit(ldr(R1, IP, 4 * k), add(R1, R1, 1), str_(R1, IP, 4 * k))


# Test53 (ANT: "I only got the bubble once out of the tunnel"): AP_Poll ran
# every frame there (1843 calls), so the bubble's CreateSpeech, suspended in
# the Menu button's script, was cut by the next frame's call. The poll now
# reads the request flags first and calls AP_Poll only when one waits - and
# never while a bubble is open (its busy flag).
FLAG_READ = 0x002CA4D8                # flag by crc -> 0/1
# ... and the warp request the Info menu's Help button leaves (#1549,
# make_death_hook.warp_flag, 2026-12-07): the game raises it, not the client.
REQUESTS = (0x3616F6E7, 0x9D29C5DF, 0x7327A4F3,    # death, bubble, trap
            0x21D64F94)                            # warp
BUBBLE_OPEN = 0x04209465              # the bubble's busy flag (#1551)


def cave():
    a = _Asm(POLL_CAVE, POLL_END)
    a.label("poll")                   # r0-r3 free; the caller's lr is saved
    a.emit(push(R4, LR))
    _count(a, 0)
    a.lit(R0, BUBBLE_OPEN)
    a.call(FLAG_READ)
    a.emit(cmp(R0, 0))
    a.b("out", NE)                    # a bubble is open: leave it alone
    for k, crc in enumerate(REQUESTS):
        a.lit(R0, crc)
        a.call(FLAG_READ)
        a.emit(cmp(R0, 0))
        a.b("asked", NE)
    a.b("out")                        # nothing asked: nothing to do
    a.label("asked")
    a.lit(R0, OBJECTS)
    a.lit(R1, MENU_BUTTON)
    a.emit(ldr(R0, R0, 0))
    a.call(FIND_OBJECT)
    a.emit(cmp(R0, 0))
    a.b("missing", EQ)
    # 2026-12-07: the +0x174 / +0x1DC copies into the counters (Test52/53's
    # questions, answered) are gone to make room for the warp request: the
    # cave is 256 bytes. Counters +0x10 and +0x14 now stay 0.
    a.emit(ldr(R1, R0, 0x1DC), cmp(R1, 0))
    a.b("busy", NE)
    _count(a, 3)
    a.lit(R1, zlib.crc32(POLL_FUNCTION.encode()))
    a.emit(add(R0, R0, 0x1B0))
    a.call(CALL_SCRIPT)
    a.b("out")
    a.label("busy")
    _count(a, 1)
    a.b("out")
    a.label("missing")
    _count(a, 2)
    a.label("out")
    a.emit(pop(R4, LR), EXIT_ORIGINAL, BX_LR)
    return a.finish()


def records():
    """IPS records (offset in code.bin, bytes): the cave, then the exit."""
    marks, words = cave()
    return [(POLL_CAVE - CODE_BASE, struct.pack(f"<{len(words)}I", *words)),
            (EXIT_AT - CODE_BASE,
             struct.pack("<I", branch(EXIT_AT, marks["poll"])))]


OFFSETS = {at for at, _b in records()}


def counters(raw):
    """The counters' bytes -> a dict for the journal."""
    keys = ("ran", "menu_busy", "menu_missing", "ap_poll", "plus174",
            "plus1dc")
    return dict(zip(keys, struct.unpack_from("<6I", raw, 0)))
