"""How much room is left where the game keeps its scripts.

2026-12-05 (ANT: "let us measure the limit of prog_common"). prog_common has
no slot of its own. Read live at the title screen: the scripts are blocks in
one heap of 0x470000 bytes (4.4 MB) starting at 0x084F2C74, next to the
archive buffers. prog_common is held decompressed there (263 368 bytes for
86 620 compiled, Test71), then the other scripts, then the free space (565 KB
at the title screen). So the 94.9 KB prog_common of 2026-11-28, about 25 KB
more once decompressed, plus the quest hooks of that time, most likely ran
this heap out when a new game loaded its own scripts - the limit is the
heap's free space at its fullest, not a size of its own.

A block: 0x20-byte header {vtable 0x5FE96C, prev, next, 0, ?, size, size,
flags} then its data; the space between a block's end and the next header is
free. Read only.
"""

import struct

HEAP_FIRST = 0x084F2C74
VTABLE = 0x005FE96C
HEADER = 0x20
MAX_BLOCKS = 4000


def free_space(rpc, first=HEAP_FIRST):
    """(total free, largest free run, blocks), or None if the heap is not
    where it was measured."""
    a, blocks, total, largest = first, 0, 0, 0
    vt, prev = struct.unpack("<2I", rpc.read(a, 8))
    if vt != VTABLE or prev != 0:
        return None
    while blocks < MAX_BLOCKS:
        vt, _prev, nxt, _z, _p, size, _s2, _fl = struct.unpack(
            "<8I", rpc.read(a, HEADER))
        if vt != VTABLE:
            return None
        blocks += 1
        if not nxt:
            break
        if nxt <= a:
            return None
        gap = nxt - (a + HEADER + size)
        if gap > 0:
            total += gap
            largest = max(largest, gap)
        a = nxt
    return total, largest, blocks
