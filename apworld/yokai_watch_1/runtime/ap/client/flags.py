"""Read the game's byte flags, which is how a shop purchase is recorded.

A shop line with a stock remembers what has been bought in a flag named after the
line id, `crc32("<shop>_<NN>")`. `flag_config` gives that name a number, and the
value lives in the player block:

    GlobalByteFlag values   one byte per flag number

Found by buying three lines and watching one byte move each time; all three gave
the same base. Each write is `0 -> 1`, so the value is a boolean "taken".

The base is **not** hard-coded. The inventory containers are already located by
their vtable, and the flag array sits at a fixed distance from the first of them,
so that distance is the anchor. `locate` checks the result before returning it:
a flag array is nearly all zeros with a few small counts, and anything else means
the layout moved and the offset needs measuring again rather than trusting.

The lookup tables at 0x085Exxxx are a different thing entirely — static config
loaded from the archive, mapping a name's crc32 to its number. They do not hold
values, which cost several days of searching to establish.
"""

import struct

# first inventory container -> the byte-flag values
CONTAINER_TO_FLAGS = 0x2ADC
# From the same base, +1232 holds a map id as a NUL-terminated string. It is
# **not** the map the player is on: it read `t101i23` for a long stretch while
# ANT was nowhere near the Uptown Everymart, and he pointed out why — that is
# where he had last *saved*. So it is the save point, and anything built on it
# as a live position is wrong. A client guard was, briefly, and it blocked every
# delivery for as long as the save point happened to be a shop.
SAVE_POINT_NAME = 1232
SAVE_POINT_SIZE = 16
# Vanilla's byte-bank numbers run 0..631, but that is not where the array stops:
# flag 640 was registered, written, saved and reloaded on 2026-11-12, and the
# memory from +632 to +700 reads as zero with the next live structure at +704.
# So this is a floor, not a limit — the client passes the seed's own highest
# number, and anything beyond 704 would need measuring first.
BANK_SIZE = 632
SAFE_LIMIT = 704


class ByteFlags:
    """The byte-flag array, read in one go and indexed by flag number."""

    def __init__(self, rpc, base, size=BANK_SIZE):
        self.rpc = rpc
        self.base = base
        self.size = size

    def __repr__(self):
        return f"<byte flags at {self.base:#010x}, {self.size} slots>"

    def read(self):
        return self.rpc.read(self.base, self.size)

    def get(self, number):
        if not 0 <= number < self.size:
            raise ValueError(f"flag {number} is outside 0..{self.size - 1}")
        return self.rpc.read_u8(self.base + number)

    def set_numbers(self, raw=None):
        """Every flag number whose value is not zero."""
        raw = self.read() if raw is None else raw
        return {i for i, value in enumerate(raw) if value}


def save_point(rpc, containers):
    """The map the game was last saved on. Not where the player is now."""
    if not containers:
        return None
    base = min(c.address for c in containers) + CONTAINER_TO_FLAGS
    raw = rpc.read(base + SAVE_POINT_NAME, SAVE_POINT_SIZE).split(b"\0")[0]
    if not raw or not all(32 <= c < 127 for c in raw):
        return None
    return raw.decode("ascii")


def anchored(rpc, containers):
    """Is a map id ("t101i23", "e105d411") where the save point belongs?
    Only a block in its measured place has one there."""
    import re
    name = save_point(rpc, containers)
    return bool(name and re.fullmatch(r"[a-z]\d{3}[a-z]\d{2,4}", name))


def plausible(raw):
    """Does this look like a flag array rather than arbitrary heap?

    Mostly zero is the test. A run of pointers or of text fails it easily — heap
    pointers here all start 0x08 and text is dense — while a flag array is sparse
    by nature.

    It used to also require every value to be at most 64, on the evidence of an
    almost-empty early save. That was wrong: measured on a save with real story
    progress, the bank holds 255 at flags 131, 146, 150 and 423, and 68, 15 and
    11 elsewhere. Those are counters, not booleans. The ceiling only ever fired
    as a false alarm, and while it did the client stopped reading shop flags
    entirely and silently lost every purchase.
    """
    if len(raw) < 64:
        return False
    nonzero = sum(1 for value in raw if value)
    return nonzero <= len(raw) // 4


def locate(rpc, containers, size=BANK_SIZE):
    """The byte-flag array, anchored on the inventory containers."""
    if not containers:
        raise RuntimeError("no inventory containers, cannot anchor the flags")
    if size > SAFE_LIMIT:
        raise ValueError(f"{size} is past {SAFE_LIMIT}: the first live "
                         f"structure after the table starts there")
    base = min(c.address for c in containers) + CONTAINER_TO_FLAGS
    flags = ByteFlags(rpc, base, max(size, BANK_SIZE))
    # The save point's map id, in the same block, says the block is where it
    # should be (2026-12-10): a beta tester's save at chapter 5 failed the
    # sparseness test on the right address, every flag read was refused, and
    # with no purchase seen the client took a coin out under a shop menu.
    if not plausible(flags.read()) and not anchored(rpc, containers):
        raise RuntimeError(
            f"{base:#010x} does not look like the flag array — the player "
            f"block has moved, re-measure CONTAINER_TO_FLAGS")
    return flags
