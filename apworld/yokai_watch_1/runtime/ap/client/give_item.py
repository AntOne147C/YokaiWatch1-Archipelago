"""Put an item in the bag of the game running in Azahar, without the
Archipelago client (ANT, 2026-12-11, for testing).

    python give_item.py "Leadoni Wheel"         one
    python give_item.py "Black Syrup" 5         five (on its stack)
    python give_item.py --find text             item names containing text

The item goes in its category's container, the way the client's grant()
does it: key items (one only, never a duplicate), equipment, the rest on
their stack. Be on the field with no menu open, as for remove_item.py.
Archipelago knows nothing of it: no check, no item from the server.
"""
import json
import os
import sys

import game
import inventory

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                  "research", "items.json")


def categories():
    with open(DB, encoding="utf-8") as f:
        return {int(row["id"], 16): kind
                for kind, rows in json.load(f).items() for row in rows}


def pick(names, text):
    """The item id the text names: an exact name, else the only name that
    contains it. (None, [candidates]) otherwise."""
    wanted = text.strip().lower()
    exact = [i for i, n in names.items() if n.lower() == wanted]
    if exact:
        return exact[0], []
    partial = sorted(i for i, n in names.items() if wanted in n.lower())
    if len(partial) == 1:
        return partial[0], []
    return None, sorted(names[i] for i in partial)


def main(argv):
    if not argv:
        print(__doc__)
        return 1
    names = game.item_names()
    if argv[0] == "--find":
        text = " ".join(argv[1:]).lower()
        kinds = categories()
        for item, name in sorted(names.items(), key=lambda kv: kv[1]):
            if text in name.lower():
                print(f"  {name}  ({kinds.get(item, '?')})")
        return 0
    count = 1
    if len(argv) > 1 and argv[-1].isdigit():
        count = int(argv[-1])
        argv = argv[:-1]
    item_id, choices = pick(names, " ".join(argv))
    if item_id is None:
        if choices:
            print("several items match, be more precise: "
                  + ", ".join(choices[:30]))
        else:
            print(f"no item is called {' '.join(argv)!r} (--find text)")
        return 1
    name = names[item_id]
    kind = categories().get(item_id)
    rpc = game.connect()
    containers = inventory.find_containers(rpc)
    if kind == "ITEM_EQUIPMENT":
        target = inventory.equipment_container(containers)
        if target is None:
            print("the equipment container cannot be told apart while both "
                  "are empty: pick up any equipment in game first")
            return 1
    else:
        target = inventory.container_for(
            containers, 12 if kind == "ITEM_IMPORTANT" else 16)
    if kind == "ITEM_IMPORTANT":
        if any(item == item_id for _s, item, _q in target.items()):
            print(f"{name} is already in the bag (a key item is held once)")
            return 0
        count = 1
    target.add(item_id, count)
    print(f"given {name} x{count}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
