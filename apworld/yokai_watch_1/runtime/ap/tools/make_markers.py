"""Give every location its own item, so a check no longer rides on a quantity.

The game's add path computes a stack total in **8 bits**: opening two chests gave
235 + 234 = 469, and the inventory held 213. So an id above 255 cannot survive,
and two unconsumed sentinels wrap onto a different valid id — a check the player
never found. The quantity channel is therefore unusable beyond 255 locations.

An item id is a u32 everywhere, in the record and in the save, so carrying the
location in the *identity* of the item removes the ceiling completely. Each
location gets one marker item, granted one at a time, and the client maps item ->
location with no arithmetic at all.

Marker rows are clones of the sentinel's `ITEM_CONSUME` row with a new id and a
stack cap of 1, plus an `ITEM_INDEX` row carrying the next ordinal. They point at
the sentinel's **existing** text keys: adding a `TEXT_INFO` row is known to render
an empty string (see notes), and nothing here needs a new name.

  make_markers.py [--limit N]
"""

import json
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(__file__))
from cfgbin import CfgBin  # noqa: E402
from cfgbin_edit import encode_entry, insert  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
ROMFS = os.path.join(ROOT, "research", "romfs")
SOURCE = os.path.join(ROMFS, "data", "res", "item", "item_config_0.05d.cfg.bin")
STAGE = os.path.join(ROOT, "research", "mod_build")
CHESTS = os.path.join(ROOT, "research", "chest_locations.json")
SHOPS = os.path.join(ROOT, "research", "shop_locations.json")
QUESTS = os.path.join(ROOT, "research", "quest_rewards.json")
OUT = os.path.join(ROOT, "research", "markers.json")

SENTINEL = 0xAC952579
STACK_CAP_FIELD = 6
ID_FIELD = 0
SENTINELS = os.path.join(ROOT, "research", "sentinels.json")
SCRIPTS = os.path.join(ROOT, "research", "locations.json")

# Script locations moved off the quantity channel onto a marker of their own.
#
# The quantity channel is why a story reward reads "Archipelago Item x171": the
# sentinel carries the location id as its stack size. A marker carries the
# location in the item's identity instead, with a stack cap of 1, so the message
# says x1 — which is what the chests already do and what ANT asked for.
#
# One location first. Switching all 165 would add 165 items, taking the catalogue
# from 595 to 760, and 595 is the only size known to work; an overlong
# ITEM_INDEX is what blanked every shop menu the first time. There is also
# something unproven here: a chest hands its marker over through the `tbox`
# table, while a script calls `call(0x1EAA684Eh, item, quantity)`, and nothing
# yet says that path accepts an added item.
#
# Tested on 171 — Plum Rice Ball x3 from Whisper, c02_trigger phase 5 — and it
# does not work. **A script grant cannot hand over an added item.** The message
# read "Obtained" with no item name and no sprite where one belongs, the client
# never saw the item arrive at all, and opening the inventory crashed the game.
#
# So the x1 display ANT asked for cannot be had this way, and the quantity
# channel stays for the 165 script locations. Note what the failure also implies:
# a marker is only safe in the inventory *transiently*. The chests work because
# the client removes the marker within a poll or two; nobody had ever looked at
# one in the inventory until a settle delay made it linger, and that is what the
# crash was. Worth remembering before anything makes markers persist.
#
# Same wall as the shop menus, in other words: added items resolve by id, but not
# through every path the game uses to name and draw them.
SCRIPT_MARKERS = ()

# The sentinel's own stack cap, raised from vanilla's 99.
#
# This file used to be `patch_item_cap.py`'s to write; make_markers took it over
# and, reading from a clean romfs each time, quietly put the cap back to 99. ANT
# hit it in play — "I can't get any more Archipelago items, I have 99" — with
# every shop line handing one over. Whoever writes item_config owns the cap.
#
# All three sentinels get the raised cap, not just Dancing Star. The other two
# are not handed out by anything yet — see sentinels.json — but a cap of 99 is
# exactly the trap that was fallen into once already, and raising it costs
# nothing while nothing uses them.
# 255, not 999 (2026-12-21): the game adds and uses in 8 bits, so a stack
# above 255 wraps (ANT lost a whole stack of Getaway Plush using one), and
# 999 read as a byte is the 231 he saw. See inventory.STACK_CAP.
SENTINEL_STACK_CAP = 255
VANILLA_STACK_CAP = 99
ITEM_STACK_CAP = 255
ITEM_STACK_KEYS = ("ITEM_CONSUME", "ITEM_EQUIPMENT", "ITEM_CREATURE")
SELF_REF_FIELD = 20            # an item's row points back at its own id here
CATEGORY_FIELD = 2             # and carries its own category, mirroring ITEM_INDEX

# Clone the sentinel. Cloning a shop-sold item instead was tried, to see whether
# the empty tail fields [15]..[21] were what shop menus needed, and it changed
# nothing: shops still listed no items. The difference is not the row's contents
# but that the item is **new**. ANT's own mod sells the sentinel — an item the
# game already had — and that works, so shops resolve items through some path
# that added entries do not reach.
#
# So markers stay sentinel clones, which is proven for chests, and shops are left
# to a channel that does not need a new item.
TEMPLATE_ITEM = SENTINEL

# ITEM_INDEX row: (item id, category, rank within that category's block)
INDEX_CATEGORY, INDEX_RANK = 1, 2
CONSUME_CATEGORY = 20          # the second half of ITEM_CONSUME; 10 is the first


def sentinel_classes():
    """class -> (item id, name), from the one file that defines them."""
    with open(SENTINELS, encoding="utf-8") as f:
        data = json.load(f)
    return {k: (int(v["item"], 16), v["name"])
            for k, v in data.items() if not k.startswith("_")}


def sentinel_ids():
    return [item for item, _name in sentinel_classes().values()]


def marker_id(location_id):
    """A stable id for a location's marker, from a name nothing else uses."""
    return zlib.crc32(f"ap_check_{location_id:04}".encode())


def build(limit=None):
    cfg = CfgBin(SOURCE)
    raw = cfg.raw

    template = next(e for e in cfg.by_key("ITEM_CONSUME")
                    if e.values[ID_FIELD] == TEMPLATE_ITEM)
    index_rows = cfg.by_key("ITEM_INDEX")
    consume_end = next(e for e in cfg.entries if e.key == "ITEM_CONSUME_END")
    consume_begin = next(e for e in cfg.entries if e.key == "ITEM_CONSUME_BEGIN")
    index_begin = next(e for e in cfg.entries if e.key == "ITEM_INDEX_BEGIN")

    # ITEM_INDEX is ordered, and the order carries meaning: an entry is
    # (item, category, rank), the categories appear in blocks, and **rank is the
    # item's position inside its category's own block** — verified for all four.
    # Categories 10 and 20 together cover ITEM_CONSUME, ranks 0..131.
    #
    # Appending markers at the end of the table put category-20 rows after the
    # category-50 block and broke that order. Items still resolved by id, so the
    # inventory looked fine, but the shop lists through ITEM_INDEX and every line
    # came up blank. So insert immediately after the last category-20 row, and
    # number from its rank, which matches where the new ITEM_CONSUME rows land.
    last_consume = max(i for i, e in enumerate(cfg.entries)
                       if e.key == "ITEM_INDEX"
                       and e.values[INDEX_CATEGORY] == CONSUME_CATEGORY)
    index_insert_at = cfg.entries[last_consume + 1].offset
    next_rank = cfg.entries[last_consume].values[INDEX_RANK] + 1

    existing = {e.values[ID_FIELD] for e in cfg.by_key("ITEM_CONSUME")}
    existing |= {e.values[ID_FIELD] for e in cfg.by_key("ITEM_IMPORTANT")}
    existing |= {e.values[ID_FIELD] for e in cfg.by_key("ITEM_EQUIPMENT")}
    existing |= {e.values[ID_FIELD] for e in cfg.by_key("ITEM_CREATURE")}

    # Only the yellow chests. Shop lines report through a flag, because a shop
    # menu will not list an added item at all, so a marker for one is an item
    # nothing can ever hand over.
    #
    # `SHOPS` used to be in this list. It did nothing while shop_locations.json
    # did not exist yet — the deployed item_config holds 214 markers, chests
    # only — and the first rebuild after the table appeared would have quietly
    # added 111 dead items, taking the catalogue from 595 to 706. That is an
    # untested size for the sake of nothing, and worth not finding out mid-run.
    #
    # NOT the quests. Quest Sanity gave each quest a marker for a few hours
    # on 2026-11-27, taking the catalogue from 595 to 706, and ANT's first new
    # run lost the Bug Net: chapter 1's grant played "Obtained" with no name
    # and no sprite, and no insect ever appeared. The markers go in before
    # the key-item block and push it along - the Bug Net from ITEM_INDEX 470,
    # which works, to 581, which does not. 595 stays the only size known to
    # work; quests report through the Five-Star Coin instead (patch_quests).
    locations = []
    for table in (CHESTS,):
        if os.path.isfile(table):
            with open(table, encoding="utf-8") as f:
                locations += json.load(f)

    # plus whichever script locations have been moved onto a marker
    if SCRIPT_MARKERS and os.path.isfile(SCRIPTS):
        with open(SCRIPTS, encoding="utf-8") as f:
            by_id = {row["id"]: row for row in json.load(f)}
        for location_id in SCRIPT_MARKERS:
            row = by_id.get(location_id)
            if row is None:
                sys.exit(f"script location {location_id} not found")
            locations.append(row)
    if limit:
        locations = locations[:limit]

    consume_crc = zlib.crc32(b"ITEM_CONSUME")
    index_crc = zlib.crc32(b"ITEM_INDEX")

    consume_blob, index_blob = bytearray(), bytearray()
    mapping = {}
    for position, location in enumerate(locations):
        new_id = marker_id(location["id"])
        if new_id in existing:
            sys.exit(f"collision: {new_id:#010x} already exists")
        existing.add(new_id)

        values = list(template.values)
        values[ID_FIELD] = new_id
        values[STACK_CAP_FIELD] = 1
        if template.values[SELF_REF_FIELD] == template.values[ID_FIELD]:
            values[SELF_REF_FIELD] = new_id
        # The row's own category must match the ITEM_INDEX block it is listed
        # in, and that block has to be 20: rank is the position inside
        # ITEM_CONSUME, the markers sit at the end of it, and only category 20
        # runs that far. The template is a category-10 item, so override it.
        values[CATEGORY_FIELD] = CONSUME_CATEGORY
        consume_blob += encode_entry(consume_crc, template.types, values)

        index_blob += encode_entry(index_crc, index_rows[0].types,
                                   [new_id, CONSUME_CATEGORY,
                                    next_rank + position])
        mapping[f"{new_id:#010x}"] = location["id"]

    # Raise every sentinel's cap before anything is spliced in, while the offsets
    # still describe this copy of the file.
    raw = bytearray(raw)
    capped = []
    for item in sentinel_ids():
        row = next((e for e in cfg.by_key("ITEM_CONSUME")
                    if e.values[ID_FIELD] == item), None)
        if row is None:
            sys.exit(f"sentinel {item:#010x} missing from ITEM_CONSUME")
        struct.pack_into("<I", raw, row.values_offset + STACK_CAP_FIELD * 4,
                         SENTINEL_STACK_CAP)
        capped.append(item)
    # Every other stack too, 2026-11-28 (ANT: "raise the limit on how many of
    # one item a slot holds to 999"): consumables, equipment, bugs and
    # fish go from 99 to 999 - the sentinels have stacked to 999 for weeks.
    # Only the vanilla 99s: markers keep 1, key items do not stack.
    for key in ITEM_STACK_KEYS:
        for row in cfg.by_key(key):
            if row.values[STACK_CAP_FIELD] == VANILLA_STACK_CAP:
                struct.pack_into("<I", raw,
                                 row.values_offset + STACK_CAP_FIELD * 4,
                                 ITEM_STACK_CAP)
    raw = bytes(raw)

    patched = insert(
        raw,
        [(consume_end.offset, bytes(consume_blob), len(locations)),
         (index_insert_at, bytes(index_blob), len(locations))],
        [(consume_begin.values_offset,
          consume_begin.values[0] + len(locations)),
         (index_begin.values_offset, index_begin.values[0] + len(locations))],
    )
    return patched, mapping, cfg


if __name__ == "__main__":
    limit = None
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])

    patched, mapping, before = build(limit)

    os.makedirs(STAGE, exist_ok=True)
    target = os.path.join(STAGE, os.path.basename(SOURCE))
    with open(target, "wb") as f:
        f.write(patched)

    after = CfgBin(target)
    added = len(mapping)
    print(f"{added} marker(s) added")
    print(f"  entries  {len(before.entries)} -> {len(after.entries)} "
          f"(expected {len(before.entries) + added * 2})")
    print(f"  size     {len(before.raw):,} -> {len(patched):,} bytes")
    print(f"  ITEM_CONSUME  {len(before.by_key('ITEM_CONSUME'))} -> "
          f"{len(after.by_key('ITEM_CONSUME'))}")
    print(f"  ITEM_INDEX    {len(before.by_key('ITEM_INDEX'))} -> "
          f"{len(after.by_key('ITEM_INDEX'))}")
    print(f"  chaines identiques: {after.strings == before.strings}")

    caps = {e.values[0]: e.values[STACK_CAP_FIELD]
            for e in after.by_key("ITEM_CONSUME")}
    for kind, (item, name) in sorted(sentinel_classes().items()):
        print(f"  sentinel {kind:<12} {name:<16} {item:#010x}  "
              f"stack {caps.get(item)}")

    head = struct.unpack_from("<2I", patched, 0)
    print(f"  header: {head[0]} entries, strings at {head[1]:#x} "
          f"(read {len(after.entries)}, {after.string_offset:#x})")

    ok = [e for e in after.by_key("ITEM_CONSUME")
          if f"{e.values[0]:#010x}" in mapping]
    print(f"  markers read back from ITEM_CONSUME: {len(ok)} / {added}")
    if ok:
        e = ok[0]
        print(f"    exemple {e.values[0]:#010x}  cap {e.values[STACK_CAP_FIELD]}  "
              f"-> location {mapping[f'{e.values[0]:#010x}']}")

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(mapping, f, indent=2)
    print(f"\n-> {os.path.normpath(target)}")
    print(f"-> {os.path.normpath(OUT)}")
