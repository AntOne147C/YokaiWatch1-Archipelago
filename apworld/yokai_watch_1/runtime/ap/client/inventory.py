"""Add items to Yo-kai Watch 1's inventory the way the game itself does.

The inventory is four containers, one per item category, all sharing the vtable
0x005B466C and laid out consecutively:

    +0x00  u32  vtable 0x005B466C
    +0x04  u32  array A, the records
    +0x08  u32  array B, an occupancy bitmap (one bit per slot)
    +0x0c  u32  how many slots are used
    +0x10  u32  that count plus one
    +0x14  u16  capacity, u16 record stride
    +0x18  u32  array B again
    +0x1c  u32  capacity

Record layouts differ per category:

    stride 16  [vtable 0x005B461C, packed slot, item id, quantity]   stackables
    stride 20  [vtable 0x005B48A8, packed slot, item id, quantity, 0] equipment
    stride 12  [vtable 0x005B48D0, packed slot, item id]             key items

Read off a Frost Charm the game itself dropped on 2026-11-13, which was the first
equipment record anything had written: before that both stride-20 containers were
empty, and an empty container has no vtable and no tag to copy. The fourth
container is also stride 20 and still empty; by the pattern its tag is 0x3000,
but nothing has filled it, so that is a guess and it is not used.

The tag is the low half of a record's packed slot, and it identifies the
container: 0x0000 stackables, 0x1000 equipment, 0x2000 key items. Note that the
high half is **not** the array index - a 22-item stackable container has 22 in
its first record - so it is assigned on insertion and never renumbered, and the
array gets reordered for display. Appending with (count + 1) << 16 is consistent
with that and is what the game leaves behind on a fresh container.

The packed slot is handle << 16 | (tag + index), where the tag identifies the
category and is read back from the container's first record. The low half does
carry the index; the high half is a handle handed out on insertion and never
renumbered, so it drifts away from index+1 as items come and go.

Appending a record and bumping the count is **not** enough: the matching bit in
array B has to be set too, or the game faults while walking the inventory.

**The game walks array B, not the count, and it tolerates holes.** Read off
ANT's bag on 2026-11-20, mid-run: 22 live records at slots 0..14, 16..21 and
23, count 22, and slot 22 zeroed with its bit clear. So the records are not
contiguous, a count of 22 does not mean "slots 0..21", and the one state the
game cannot survive is a slot whose **bit is set over a zeroed record** — it
walks the bit, calls through a vtable of zero, and dies at PC 0x00000000.

Which is what this module used to produce. The old `remove` took the last
record to be at `count - 1`; once the game had left a hole below the top, that
address held zeros, and the swap copied those zeros over the record being kept,
leaving a null vtable with its bit still set. `add` had the mirror of the same
bug: it wrote at `count`, which is a live slot whenever a hole sits below.

So both now go through the bitmap. Removal is done in place — zero the record,
clear the bit — which is exactly the hole the game itself leaves, and needs no
swap and no handle juggling.
"""

import struct

CONTAINER_VTABLE = 0x005B466C

# What a record of each stride looks like when the container is empty and there
# is nothing to copy from. Measured, not guessed — see the module docstring.
RECORD_VTABLE = {16: 0x005B461C, 20: 0x005B48A8, 12: 0x005B48D0}
CONTAINER_TAG = {16: 0x0000, 20: 0x1000, 12: 0x2000}
EQUIPMENT_TAG = 0x1000
# How many of one item a stack holds: item_config field 6 - 99 in vanilla for
# every consumable, piece of equipment, bug and fish, 255 in the mod
# (make_markers.ITEM_STACK_CAP). Key items do not stack.
#
# 255, not 999 (2026-12-21, ANT: "the real limit of the Getaway Plush is 231,
# and when I used one the whole stack disappeared"). The record holds a u32,
# but the game's own add and use compute the new total in 8 bits (notes,
# 2026-11-07: 235 + 234 gave 213): a stack above 255 wraps the moment the game
# touches it - one used out of 256 leaves 255, out of 257 nothing at all. And
# 999 read as a byte is 231. 255 is the most a stack can hold and survive.
STACK_CAP = 255
SEARCH_BASE = 0x08600000


class InventoryFull(RuntimeError):
    """No stack of this item has room and no slot is free."""
SEARCH_SIZE = 0x00400000
CHUNK = 0x8000


class Container:
    def __init__(self, rpc, address):
        fields = struct.unpack("<8I", rpc.read(address, 32))
        self.rpc = rpc
        self.address = address
        self.records = fields[1]
        self.bitmap = fields[2]
        self.count = fields[3]
        self.capacity = fields[5] & 0xFFFF
        self.stride = fields[5] >> 16
        self._words = (self.capacity + 31) // 32

    def __repr__(self):
        return (f"<container {self.address:#010x} count={self.count} "
                f"stride={self.stride} cap={self.capacity}>")

    # -- the bitmap, which is what the game actually walks -------------------

    def _bitmap_words(self):
        return struct.unpack(f"<{self._words}I",
                             self.rpc.read(self.bitmap, self._words * 4))

    def occupied(self):
        """Every slot whose bit is set, in order."""
        words = self._bitmap_words()
        return [slot for slot in range(self.capacity)
                if (words[slot // 32] >> (slot % 32)) & 1]

    def _set_bit(self, slot, on):
        address = self.bitmap + (slot // 32) * 4
        word = self.rpc.read_u32(address)
        bit = 1 << (slot % 32)
        self.rpc.write_u32(address, word | bit if on else word & ~bit)

    def _record(self, slot):
        """(vtable, handle, tag, item, quantity) at this slot."""
        raw = self.rpc.read(self.records + slot * self.stride, self.stride)
        vtable, packed, item = struct.unpack_from("<3I", raw, 0)
        quantity = (struct.unpack_from("<I", raw, 12)[0]
                    if self.stride >= 16 else 1)
        return vtable, packed >> 16, packed & 0xFFFF, item, quantity

    def scan(self):
        """[(slot, vtable, handle, item, quantity)] for every occupied bit.

        Occupied, not live: a slot whose bit is set over a zeroed record comes
        back here with a vtable of zero, which is the whole point of looking.
        """
        out = []
        for slot in self.occupied():
            vtable, handle, _tag, item, quantity = self._record(slot)
            out.append((slot, vtable, handle, item, quantity))
        return out

    def items(self):
        """[(slot, item id, quantity)] for the live records, in slot order.

        Keyed by slot, because the slots are not contiguous: `remove` takes a
        slot number, and handing it a position in this list is what wrote a
        hole into ANT's bag.
        """
        return [(slot, item, quantity)
                for slot, vtable, _handle, item, quantity in self.scan()
                if vtable and item]

    def holes(self):
        """Slots the game would walk and die on: bit set, record zeroed."""
        return [slot for slot, vtable, _h, item, _q in self.scan()
                if not vtable or not item]

    def _tag(self):
        live = self.occupied()
        if not live:
            return 0
        slot = live[0]
        return self._record(slot)[2] - slot  # low half is tag + index

    def _set_count(self, count):
        self.rpc.write_u32(self.address + 0x0C, count)
        self.rpc.write_u32(self.address + 0x10, count + 1)
        self.count = count

    def add(self, item_id, quantity=1, cap=STACK_CAP):
        """Put the item on its own stack first, then in the lowest free slot.

        Stack first, 2026-11-27: this used to open a new slot for every item
        the server sent, so ANT's bag held fifteen "A Serious Life x1" side by
        side and reached 256 of 256 - the game merges them only when a save is
        loaded ("you have to restart azahar for the items to stack").
        Topping up a stack is a write of its quantity word, which is what the
        game does itself; no slot, bit or count moves. Key items (stride 12)
        have no quantity and never stack.
        """
        if self.stride >= 16:
            stacks = [(slot, held) for slot, item, held in self.items()
                      if item == item_id]
            for slot, held in stacks:
                # a stack over the cap (given before 2026-12-21, up to 999)
                # is brought down before the game wraps it to nothing
                if held > cap:
                    self.rpc.write_u32(self.records + slot * self.stride + 12,
                                       cap)
                    held = cap
                if held >= cap:
                    continue
                room = min(cap - held, quantity)
                self.rpc.write_u32(self.records + slot * self.stride + 12,
                                   held + room)
                quantity -= room
                if quantity <= 0:
                    return slot
            if stacks:
                # every stack of it full: the rest is lost, as when the game
                # hands over more than fits. A second stack is no way out -
                # the game adds them up in 8 bits when the save loads.
                return stacks[0][0]
        taken = set(self.occupied())
        if self.count >= self.capacity or len(taken) >= self.capacity:
            raise InventoryFull(f"{self} is full")
        slot = next((s for s in range(self.capacity) if s not in taken), None)
        if slot is None:
            raise InventoryFull(f"{self} has no free slot")

        # Copy the vtable and tag off a live record when there is one; fall back
        # to the measured constants, which is what makes writing into an empty
        # container possible at all.
        live = self.scan()
        if live:
            vtable = live[0][1]
            tag = self._tag()
            handle = max(record[2] for record in live) + 1
        else:
            vtable = RECORD_VTABLE.get(self.stride)
            tag = CONTAINER_TAG.get(self.stride)
            handle = 1
            if vtable is None or tag is None:
                raise RuntimeError(f"{self} is empty and stride {self.stride} "
                                   f"has no measured record layout")
        packed = (handle << 16) | ((tag + slot) & 0xFFFF)

        record = struct.pack("<3I", vtable, packed, item_id)
        if self.stride >= 16:
            record += struct.pack("<I", quantity)
        record += b"\0" * (self.stride - len(record))

        # Record first, bit second: between the two writes the game sees a slot
        # it does not walk, never a bit over a half-written record.
        self.rpc.write(self.records + slot * self.stride, record)
        self._set_bit(slot, True)
        self._set_count(self.count + 1)
        return slot

    def remove(self, slot):
        """Clear this slot in place, the way the game's own removals do.

        No swap. The game walks the bitmap and is content with gaps — ANT's bag
        carried one at slot 22 for most of a run — so emptying a slot where it
        lies is both simpler and the only removal that cannot reach another
        record. Bit first, then the record: the reverse order leaves a set bit
        over zeroes, and that is the state that kills the game.
        """
        if not 0 <= slot < self.capacity:
            raise IndexError(f"slot {slot} outside 0..{self.capacity - 1}")
        if slot not in set(self.occupied()):
            raise IndexError(f"slot {slot} is already free")
        self._set_bit(slot, False)
        self.rpc.write(self.records + slot * self.stride, b"\0" * self.stride)
        self._set_count(max(self.count - 1, 0))

    def repair(self):
        """Close every hole, and make the count agree with the bitmap.

        Returns the slots it freed. A hole is a set bit over a zeroed record;
        clearing the bit is enough to make the bag safe to open, and it loses
        nothing, since there was no item there to lose.
        """
        freed = self.holes()
        for slot in freed:
            self._set_bit(slot, False)
            self.rpc.write(self.records + slot * self.stride,
                           b"\0" * self.stride)
        live = len(self.items())
        if live != self.count or freed:
            self._set_count(live)
        return freed


def find_containers(rpc):
    """The four inventory containers, in memory order."""
    needle = struct.pack("<I", CONTAINER_VTABLE)
    found = []
    for offset in range(0, SEARCH_SIZE, CHUNK):
        block = rpc.read(SEARCH_BASE + offset, CHUNK)
        position = block.find(needle)
        while position != -1:
            address = SEARCH_BASE + offset + position
            if address % 4 == 0:
                fields = struct.unpack("<8I", rpc.read(address, 32))
                stride = fields[5] >> 16
                capacity = fields[5] & 0xFFFF
                if (0x08000000 < fields[1] < 0x09000000
                        and stride in (12, 16, 20) and 0 < capacity <= 1000
                        and fields[3] <= capacity):
                    found.append(Container(rpc, address))
            position = block.find(needle, position + 1)
    return found


def container_for(containers, stride):
    for container in containers:
        if container.stride == stride:
            return container
    raise RuntimeError(f"no container with stride {stride}")


def equipment_container(containers):
    """The stride-20 container equipment goes in, or None if it cannot be told.

    Told apart by its tag, 0x1000, once it holds anything. There are two of
    them and while both are empty there is nothing to tell them apart by.

    This used to fall back to the first in address order, on the strength of
    one observation — a Frost Charm had landed there. On 2026-11-20 ANT's game
    took a Pretty Ring at chapter 3 and died on an undefined instruction with
    PC at 0x00000000: a jump through a pointer that was never a pointer. One
    sample was not a rule.

    **And the tag test alone does not save you**, which is the part worth
    remembering: `add` stamps 0x1000 on whatever container it writes into, so
    one bad guess makes that container answer this test for ever afterwards.

    2026-11-28: with both empty, the container's place in the layout decides
    (by_position below) - the tags themselves follow it.
    """
    wide = [c for c in containers if c.stride == 20]
    if not wide:
        raise RuntimeError("no stride-20 container")
    for container in wide:
        if container.count and container._tag() == EQUIPMENT_TAG:
            return container
    return by_position(containers)


# The four containers, in memory order, and the tag each one's records carry.
# Measured on every session of 2026-11-28 (one save after another, same
# addresses each time: 0x086906F4, +0x2C, +0x58, +0x84) and on the tags the
# game itself writes: a container's tag is its POSITION x 0x1000 - 0x0000 the
# stackables, 0x1000 equipment (the Frost Charm the game put in 0x08690720,
# the second, on 2026-11-13), 0x2000 key items. So equipment is the
# stride-20 container right after the stackables, before the key items,
# whether it holds anything or not - the "both empty, cannot tell" case that
# turned every piece of equipment into Black Syrup (ANT, 2026-11-28: "the
# equipment that is currently overwritten by black syrup").
LAYOUT = (16, 20, 12, 20)


def by_position(containers):
    """The equipment container by the layout, or None if it is not that."""
    ordered = sorted(containers, key=lambda c: c.address)
    if tuple(c.stride for c in ordered) != LAYOUT:
        return None
    steps = {b.address - a.address for a, b in zip(ordered, ordered[1:])}
    if len(steps) != 1:
        return None
    other = ordered[3]
    if other.count and other._tag() == EQUIPMENT_TAG:
        return None            # the layout would be lying: do not guess
    return ordered[1]
