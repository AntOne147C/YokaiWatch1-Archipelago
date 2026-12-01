"""Proof-of-concept Archipelago client for Yo-kai Watch 1.

Watches the inventory for the mod's sentinel item. Its quantity carries the
location id, so on detection the client looks the location up and rewrites that
inventory record in place: the sentinel becomes the item assigned to the
location. One write both removes the Archipelago Item and grants the real one.

The placeholder table stands in for the Archipelago server, which will later be
the thing that decides what each location holds.
"""

import json
import os
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))
import game  # noqa: E402

TABLE = os.path.join(os.path.dirname(__file__), "..", "research", "locations.json")


def load_locations():
    with open(TABLE, encoding="utf-8") as f:
        rows = json.load(f)
    return {row["id"]: row for row in rows}


def grant(rpc, record_address, item_id, quantity=1):
    """Turn one inventory record into a different item."""
    rpc.write(record_address + 8, struct.pack("<II", item_id, quantity))


def main():
    locations = load_locations()
    print(f"{len(locations)} locations loaded")

    rpc = game.connect()
    base = game.find_inventory(rpc)
    if base is None:
        sys.exit("inventory not found - is a save loaded?")
    print(f"inventory at {base:#010x}\nwatching...\n", flush=True)

    duration = float(sys.argv[1]) if len(sys.argv) > 1 else 1800
    deadline = time.time() + duration
    granted = 0

    while time.time() < deadline:
        time.sleep(0.15)
        try:
            inventory = game.read_inventory(rpc, base)
        except Exception as error:
            print(f"  read failed: {error}", flush=True)
            continue

        for slot, (item, _name, quantity) in enumerate(inventory):
            if item != game.ARCHIPELAGO_ITEM:
                continue
            stamp = time.strftime("%H:%M:%S")
            location = locations.get(quantity)
            if location is None:
                print(f"[{stamp}] sentinel with unknown id {quantity} — "
                      f"ignoring (clamped, or two checks landed together)",
                      flush=True)
                continue
            target = int(location["placeholder_item"], 16)
            grant(rpc, base + slot * game.RECORD_SIZE, target)
            granted += 1
            print(f"[{stamp}] location {quantity} "
                  f"({location['script']} {location['function']}) "
                  f"-> granted {location['placeholder_name']}", flush=True)

    print(f"done, {granted} check(s) handled")


if __name__ == "__main__":
    main()
