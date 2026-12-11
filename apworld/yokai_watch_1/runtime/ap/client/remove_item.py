"""Take an item out of the bag of the game running in Azahar (ANT, 2026-12-11:
"je veux juste qu'un item disparaisse de mon inventaire pour tester").

    python remove_item.py "Pretty Rib"          one (a key item: the item)
    python remove_item.py "Black Syrup" 3       three off its stack
    python remove_item.py "Black Syrup" all     every one
    python remove_item.py --list [text]         what the bag holds

Be on the field with NO menu open when you run it: the game keeps its own
view of the bag while a menu is up, and a slot taken from under it crashes
the game (the festival stall crash). The removal is done the way the game's
own is (inventory.Container.remove): the slot is emptied in place.

A key item Archipelago sent comes back while the client runs: the client
re-grants every key item the server gave that the bag lacks (a reload of an
older save loses them). Close the client before taking one out.
"""
import sys

import game
import inventory


def bag(rpc):
    """[(container, slot, item id, quantity)] for everything held."""
    out = []
    for container in inventory.find_containers(rpc):
        for slot, item, quantity in container.items():
            out.append((container, slot, item, quantity))
    return out


def pick(names, held_ids, text):
    """The item id the text names: an exact name, else the only held item
    whose name contains it."""
    wanted = text.strip().lower()
    exact = [i for i in held_ids if names.get(i, "").lower() == wanted]
    if exact:
        return exact[0], []
    partial = sorted({i for i in held_ids if wanted in names.get(i, "").lower()})
    if len(partial) == 1:
        return partial[0], []
    return None, [names.get(i, hex(i)) for i in partial]


def main(argv):
    if not argv:
        print(__doc__)
        return 1
    names = game.item_names()
    rpc = game.connect()
    held = bag(rpc)
    if argv[0] == "--list":
        text = " ".join(argv[1:]).lower()
        for _c, _s, item, quantity in sorted(
                held, key=lambda h: names.get(h[2], "")):
            name = names.get(item, f"{item:#010x}")
            if text in name.lower():
                print(f"  {name} x{quantity}")
        return 0
    count = 1
    if len(argv) > 1 and (argv[-1].isdigit() or argv[-1].lower() == "all"):
        count = None if argv[-1].lower() == "all" else int(argv[-1])
        argv = argv[:-1]
    item_id, choices = pick(names, {h[2] for h in held}, " ".join(argv))
    if item_id is None:
        if choices:
            print("several items match, be more precise: " + ", ".join(choices))
        else:
            print(f"nothing in the bag is called {' '.join(argv)!r} "
                  f"(--list shows the bag)")
        return 1
    name = names.get(item_id, f"{item_id:#010x}")
    left = count
    taken = 0
    for container, slot, item, quantity in held:
        if item != item_id or left == 0:
            continue
        if container.stride >= 16 and left is not None and left < quantity:
            # part of a stack: lower its quantity, as the game does
            rpc.write_u32(container.records + slot * container.stride + 12,
                          quantity - left)
            taken += left
            left = 0
            break
        container.remove(slot)
        taken += quantity
        if left is not None:
            left -= min(left, quantity)
    print(f"removed {name} x{taken}")
    if any(c.stride == 12 for c, _s, item, _q in held if item == item_id):
        # the Archipelago client re-grants the key items the server gave
        # (restore_missing_key_items, every few seconds: a reload loses them)
        print("  key item: if the Archipelago client is running and received "
              "it, it puts it back within seconds - close the client first")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
