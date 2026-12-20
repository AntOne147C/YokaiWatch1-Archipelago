"""Read the story state the tracker follows: chapter, night, and the Watch rank.

ANT, 2026-11-21: "The chapters do not update automatically with the game in
PopTracker, and the same goes for the Watch ranks and the night unlock."

THE CHAPTER IS NOT A NUMBER IN MEMORY, which is why looking for one got nowhere.
It is read off the game's own event flags instead, and that turns out to be
better than an offset: the flags are named, the names resolve through a static
table the game loads from the archive, and the phase scripts say in plain sight
which ones each chapter sets.

So the rule is: a chapter is finished when the flag its LAST flag-setting phase
sets is on, and the player is in the chapter after the highest finished one.
Measured against ANT's chapter 5 save on 2026-11-21:

    c01 #366, #114 = 1      c05 #204 = 0
    c02 #137       = 1      c06 #221 = 0
    c03 #164       = 1      ... every later chapter clear
    c04 #570, #189 = 1

Four finished, five in progress. Those numbers are in `research/state_flags.json`
rather than here, because they are data read out of the scripts.

NIGHT COMES FROM THE SAME PLACE. ANT: "night ... is unlocked during chapter 4's
progression: Lucky Undies Finale, after Find the Watch Parts!" — and the Lucky Undies Finale is c04's Phase27/28, the Sproink fight,
whose flags are exactly the chapter-4-finished pair above. So night is on once
chapter 4 is finished. If the game in fact opens night a little earlier inside
chapter 4 — Phase14/15 shows a `system_night_act` notice and sets no flag — then
this is late rather than early, which costs a tracker dot staying dark slightly
longer and never the other way round.

THE WATCH RANK IS AN OFFSET, and the only one left: byte +0x58 of the player's
status block, the one the game's own GetWatchRank (0x29F42C) reads, through a
pointer. It used to be read at a fixed distance from the inventory (+0x2FC8,
measured on 2026-11-21), and that was the bug of 2026-12-20 (ANT: "the watch
rank does not come at once, I generally have to leave the save and come
back"): loading a save makes the status block anew, at one address or another,
while the inventory never moves. The rank was then written in the block the
game had left behind. See `research/state_offsets.json`.

The flag banks sit at a measured distance from the first inventory container,
the same anchor flags.py uses, so they survive a restart.
"""

import json
import os
import struct

RESEARCH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                        "research")
OFFSETS = os.path.join(RESEARCH, "state_offsets.json")
FLAGS = os.path.join(RESEARCH, "state_flags.json")

# first inventory container -> the bit-flag values, and the byte flags after
# them. flags.py owns the byte bank's 0x2ADC; this is the bank before it, found
# on 2026-11-21 by asking which region has chapters 1-4 set and 6-11 clear. One
# region in the whole heap answered.
CONTAINER_TO_BITS = 0x299C
BITS_SIZE = 0x140
# the name table the chapter flags live in: a flag manager whose lookup hangs
# off +0x10 as (crc32(name), number) pairs.
MANAGER_VTABLE = 0x005B3150
MANAGER_SIZE = 0x24
# Where the save block hangs: *(*(SAVE_ROOT) + 0x10). Read off the native
# GetChapter on 2026-11-27.
SAVE_ROOT = 0x005C69F8
# Two more blocks of the save, held the same way. The status block (Watch rank,
# quests done, position) is made anew on every load like the one above; the
# flags' is not, but is asked for its address all the same.
STATUS_ROOT = 0x005C6A08
FLAGS_ROOT = 0x005C6A00


def block(rpc, root):
    """Where the game keeps this block of the save now, None for nowhere."""
    for at in (0, 0x10):
        root = int.from_bytes(rpc.read(root + at, 4), "little")
        if not 0x08000000 <= root < 0x0C000000:
            return None
    return root


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return {k: v for k, v in json.load(f).items()
                    if not k.startswith("_")}
    except Exception:
        return default


class Story:
    """Chapter, night and Watch rank, each None when it cannot be read."""

    def __init__(self, rpc, container):
        self.rpc = rpc
        self.container = container
        self.bits = container + CONTAINER_TO_BITS
        self.config = load(OFFSETS, {})
        self.ends = {int(k): v for k, v in
                     load(FLAGS, {}).get("chapter_ends", {}).items()}

    def __repr__(self):
        return (f"<story: flags {self.bits:#010x}, "
                f"{len(self.ends)} chapter(s) known, "
                f"rank {'measured' if self._rank_offset() else 'not measured'}>")

    def _rank_offset(self):
        return (self.config.get("rank") or {}).get("offset")

    def _flags(self):
        raw = self.rpc.read(self.bits, BITS_SIZE)
        # A save with real progress has some bits set and most clear. All zero
        # means no save is loaded; mostly set means this is not the bank.
        on = sum(bin(byte).count("1") for byte in raw)
        if not 0 < on < BITS_SIZE * 8 // 2:
            return None
        return raw

    def chapter(self):
        """The chapter in progress: one past the highest finished one."""
        raw = self._flags()
        if raw is None or not self.ends:
            return None
        done = 0
        for chapter in sorted(self.ends):
            numbers = self.ends[chapter]
            if not numbers:
                continue
            if all(number // 8 < len(raw)
                   and raw[number // 8] >> (number % 8) & 1
                   for number in numbers):
                done = chapter
            else:
                break
        return done + 1

    def night(self):
        """Night is open once chapter 4 is finished. See the module docstring."""
        chapter = self.chapter()
        return None if chapter is None else chapter > 4

    def rank_value(self):
        """The stored Watch rank, 0 (E) .. 5 (S), or None if unreadable."""
        spec = self.config.get("rank") or {}
        offset = spec.get("offset")
        status = None if offset is None else block(self.rpc, STATUS_ROOT)
        if status is None:
            return None
        width = spec.get("width", 1)
        value = int.from_bytes(self.rpc.read(status + offset, width), "little")
        low, high = spec.get("range", (0, 5))
        if not low <= value <= high:
            return None
        return value

    def rank(self):
        value = self.rank_value()
        if value is None:
            return None
        spec = self.config.get("rank") or {}
        return (spec.get("ranks") or {}).get(str(value))

    def native_chapter(self):
        """The game's own chapter number: a u16 at save block + 4.

        Found 2026-11-27 through the native GetChapter: the save block is
        *(*(0x5C69F8) + 0x10), and the flag bank read here sits at its +0x50.
        1..11 for the story; 89 and 99 are special sequences of their own.
        """
        root = int.from_bytes(self.rpc.read(SAVE_ROOT, 4), "little")
        if not root:
            return None
        save = int.from_bytes(self.rpc.read(root + 0x10, 4), "little")
        if not save:
            return None
        return int.from_bytes(self.rpc.read(save + 4, 2), "little")

    def phase(self):
        """GetPhase(): chapter * 10000 + the u16 at save block + 6 (the
        native 0x2AED34, read 2026-12-20). The phase follows the story's
        flags through phase_set_cNN; it is shown, never written."""
        root = int.from_bytes(self.rpc.read(SAVE_ROOT, 4), "little")
        save = root and int.from_bytes(self.rpc.read(root + 0x10, 4),
                                       "little")
        if not save:
            return None
        chapter, phase = struct.unpack("<2H", self.rpc.read(save + 4, 4))
        return chapter * 10000 + phase

    def flag(self, number):
        byte = self.rpc.read(self.bits + number // 8, 1)[0]
        return bool(byte >> (number % 8) & 1)

    def set_flag(self, number, on):
        address = self.bits + number // 8
        byte = self.rpc.read(address, 1)[0]
        bit = 1 << (number % 8)
        self.rpc.write(address, bytes([byte | bit if on else byte & ~bit]))

    def write_rank(self, value):
        """Set the Watch rank, as the game's own rank-up does.

        Progressive Watch: the mod no longer raises the rank, the client does.
        That one byte and no other, as the game's SetWatchRank (0x370868)
        does: the byte three further on, written beside it until 2026-12-20,
        is the number of quests done (GetQuestCompNum), which the measured
        rank-up had moved because it was a quest.
        Returns False when there is nowhere to write and nothing was written.
        """
        spec = self.config.get("rank") or {}
        offset = spec.get("offset")
        if offset is None or spec.get("width", 1) != 1:
            return False
        status = block(self.rpc, STATUS_ROOT)
        if status is None:
            return False
        low, high = spec.get("range", (0, 5))
        value = max(low, min(high, int(value)))
        self.rpc.write(status + offset, bytes([value]))
        return True

    def read(self):
        """{chapter, night, rank}, leaving out whatever cannot be read."""
        out = {}
        for name, value in (("chapter", self.chapter()),
                            ("night", self.night()),
                            ("rank", self.rank())):
            if value is not None:
                out[name] = value
        return out


def names(rpc, heap_base, heap_size, chunk):
    """crc32(flag name) -> number, from every flag manager's lookup table."""
    needle = struct.pack("<I", MANAGER_VTABLE)
    out = {}
    for offset in range(0, heap_size, chunk):
        try:
            blob = rpc.read(heap_base + offset, min(chunk, heap_size - offset))
        except Exception:
            continue
        at = blob.find(needle)
        while at >= 0:
            address = heap_base + offset + at
            if address % 4 == 0:
                try:
                    header = rpc.read(address, MANAGER_SIZE)
                    count = struct.unpack_from("<H", header, 8)[0]
                    table = struct.unpack_from("<I", header, 0x10)[0]
                    if table and count:
                        rows = rpc.read(table, count * 8)
                        for i in range(count):
                            crc, number = struct.unpack_from("<2I", rows, i * 8)
                            out.setdefault(crc, number)
                except Exception:
                    pass
            at = blob.find(needle, at + 4)
    return out


def locate(rpc, containers):
    """A Story over the save's flag banks, or None if no save is loaded."""
    if not containers:
        return None
    story = Story(rpc, min(c.address for c in containers))
    try:
        if story._flags() is None:
            return None
    except Exception:
        return None
    return story
