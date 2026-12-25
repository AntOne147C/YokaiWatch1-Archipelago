"""Read Yo-kai Watch 1 game state over the Azahar RPC bridge.

The inventory is an array of 16-byte records:

    +0x00  u32  0x005B461C   constant, the record's vtable - the signature we scan for
    +0x04  u32  packed slot index
    +0x08  u32  item id (crc32 of the item's internal name)
    +0x0c  u32  quantity

The Archipelago mod repurposes the "Dancing Star" consumable as its sentinel
"Archipelago Item" and grants it with the *location id as the quantity*, so
watching this one record is how checks are detected.

Two further sentinels are declared in `research/sentinels.json`, one per item
class, so a player will eventually see which kind of item a location held. They
are not handed out by anything yet — the archive is one static build for every
seed and cannot know what the seed put where — so the client only recognises them
and says so if one turns up. Only Dancing Star carries a location in its
quantity, and only Dancing Star may be read that way.
"""

import json
import os
import struct

from azahar_rpc import AzaharRPC
from azahar_rpc import describe  # noqa: F401  errors in English, for the clients

YW1_USA_TITLE_ID = 0x0004000000167700
RECORD_VTABLE = 0x005B461C
RECORD_SIZE = 16
ARCHIPELAGO_ITEM = 0xAC952579

HEAP_BASE = 0x08000000
HEAP_SIZE = 0x04000000
CHUNK = 0x8000

_NAMES = None
_SENTINELS = None


def sentinels():
    """item id -> class, for the three stand-in items.

    `ARCHIPELAGO_ITEM` stays the only one with a quantity to read: giving the
    others that meaning would turn an ordinary purchase, which arrives with
    quantity 1, into a check on location 1.
    """
    global _SENTINELS
    if _SENTINELS is None:
        path = os.path.join(os.path.dirname(__file__), "..", "research",
                            "sentinels.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        _SENTINELS = {int(v["item"], 16): kind
                      for kind, v in data.items() if not kind.startswith("_")}
    return _SENTINELS


def item_names():
    global _NAMES
    if _NAMES is None:
        path = os.path.join(os.path.dirname(__file__), "..", "research", "items.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        _NAMES = {int(row["id"], 16): row["name"]
                  for rows in data.values() for row in rows}
    return _NAMES


def connect():
    rpc = AzaharRPC(timeout=2.0, retries=2)
    processes = rpc.process_list()
    game = [pid for pid, (title, _) in processes.items() if title == YW1_USA_TITLE_ID]
    if not game:
        raise RuntimeError("Yo-kai Watch is not running")
    rpc.set_process(game[0])
    return rpc


def find_inventory(rpc, base=HEAP_BASE, size=HEAP_SIZE):
    """Scan the heap for two or more consecutive inventory records."""
    signature = struct.pack("<I", RECORD_VTABLE)
    previous_tail = b""
    for offset in range(0, size, CHUNK):
        block = rpc.read(base + offset, min(CHUNK, size - offset))
        window = previous_tail + block
        window_base = base + offset - len(previous_tail)
        position = window.find(signature)
        while position != -1:
            if (position + RECORD_SIZE * 2 <= len(window)
                    and window[position + RECORD_SIZE:position + RECORD_SIZE + 4]
                    == signature):
                return window_base + position
            position = window.find(signature, position + 1)
        previous_tail = block[-RECORD_SIZE * 2:]
    return None


def read_inventory(rpc, address, limit=256):
    """Return [(item id, name, quantity)] for every record in the array.

    Gaps are skipped, not treated as the end. This used to stop at the first
    record whose vtable was not RECORD_VTABLE, which is wrong twice over: the
    game leaves a slot empty wherever an item is used up or sold, and it keeps
    the records after it. A bag with one gap at slot 15 therefore hid slots 16
    onwards — and with them any sentinel sitting there, so the check it was
    reporting would never have been sent.

    `limit` is the stackable container's capacity, so the read stays inside the
    array. A record past the live area with a plausible vtable would be listed
    here; nothing acts on one, because removal goes through the container's
    bitmap and simply will not find it.
    """
    blob = rpc.read(address, limit * RECORD_SIZE)
    names = item_names()
    out = []
    for i in range(limit):
        vtable, _slot, item, quantity = struct.unpack_from("<4I", blob, i * RECORD_SIZE)
        if vtable != RECORD_VTABLE or not item:
            continue
        out.append((item, names.get(item, f"unknown {item:#010x}"), quantity))
    return out


def archipelago_slot(inventory):
    """The sentinel's quantity, which the mod uses to report a location id."""
    for item, _name, quantity in inventory:
        if item == ARCHIPELAGO_ITEM:
            return struct.unpack("<i", struct.pack("<I", quantity))[0]
    return None
