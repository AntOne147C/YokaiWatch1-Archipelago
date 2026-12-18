"""Put a condition on a door, the way the game does it itself.

A door is a MAP_JUMP object with no script behind it, and a script gate cannot
touch one - which is why the museum stayed open through two attempts. What the
game does instead is lay a TRIGGER over the door with a condition on it, and
`research/trigger_format.md` is that format, decoded.

So this writes conditions, not scripts:

    patch_trigger.py             say what would change, write nothing
    patch_trigger.py --write     write the patched tables to research/mod_build

The doors to condition are listed in `research/quest_locks.json` under "doors".
Each one names a map, a trigger number, and the items to require.

HOW LITTLE IS CHANGED. One u32. A trigger entry's blobs are offsets into the
table's string table, so the new condition is appended to that table and the
entry is pointed at it; every other entry, every other string and the whole
footer are copied byte for byte. The result is then read back and compared
against the original entry by entry and string by string, and anything that
moved which should not have aborts the write - because a table nobody can read
by eye is not something to rebuild on the strength of "it parsed".

THE TEMPLATE is the Old Mansion's door, which the game ships with this exact
shape: triggers 3 and 4 of t103d31, one object, blob 1 differing by a single
byte - IsHaveItem(Old Mansion Key) != 1 to refuse, == 1 to open. That is the
one door ANT ever found correctly locked without its key.
"""

import base64
import json
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cfgbin import CfgBin  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
ROMFS = os.path.join(ROOT, "research", "romfs", "data", "res", "map")
OUT = os.path.join(ROOT, "research", "mod_build")
LOCKS = os.path.join(ROOT, "research", "quest_locks.json")
ITEMS = os.path.join(ROOT, "research", "items.json")

FOOTER = b"\x01t2b"
IS_HAVE_ITEM = 0x8D7666D8
EQUAL, NOT_EQUAL, AND = 0x78, 0x79, 0x8F


def item_ids():
    with open(ITEMS, encoding="utf-8") as f:
        data = json.load(f)
    out = {}
    for rows in data.values():
        for row in rows:
            out.setdefault(row["name"], int(row["id"], 16))
    return out


def condition(items, holding=False, join=None):
    """`IsHaveItem(a) != 1 and IsHaveItem(b) != 1 and ...`, as the game spells it.

    `holding` flips every comparison to ==, which is the other branch of the
    Old Mansion's pair. Nothing here uses it yet; it is written down because
    the two branches are the mechanism and one without the other is half of it.
    """
    body = bytearray()
    tokens = 0
    for n, item in enumerate(items):
        body += struct.pack(">BI", 0x35, IS_HAVE_ITEM) + b"\x00\x0a\x01"
        body += b"\x28\x00\x06\x02"
        body += struct.pack(">BI", 0x34, item)
        body += struct.pack(">BI", 0x32, 1)
        body.append(EQUAL if holding else NOT_EQUAL)
        tokens += 5
        if n:
            # AND by default, which is "holds all of them". A door that must
            # refuse when ANY of several is missing wants OR instead - the
            # school roof, which opens only once both the Pretty Rib and the
            # Sheet Music are done.
            body.append(AND if join is None else join)
            tokens += 1
    # the two bytes before the body are its length, counted from the first of
    # them, and the token count
    return b"\0\0\0\0" + bytes((len(body) + 1, tokens)) + bytes(body)


OR = 0x90
GET_GLOBAL_BIT_FLAG = 0x2A3D4543


def terms_condition(terms, by_name):
    """A whole condition from terms ANDed together, each
    {"item": <name>, "op": "==" | "!="} or {"flag": "0x<crc>", "op": ...},
    in the game's own spelling (the getter, its argument, 1, the comparison).

    For a trigger whose vanilla condition tests the wrong thing and has to be
    REPLACED, not ORed into: t102d32's rusty lever tests the event flag of
    the Payn Oil cutscene (crc32("ev51_0470")), and ANT, 2026-12-07, could
    not oil it with the Payn Oil in his bag."""
    body = bytearray()
    tokens = 0
    for n, term in enumerate(terms):
        if "item" in term:
            getter, value = IS_HAVE_ITEM, by_name[term["item"]]
        else:
            getter, value = GET_GLOBAL_BIT_FLAG, int(term["flag"], 16)
        body += struct.pack(">BI", 0x35, getter) + b"\x00\x0a\x01"
        body += b"\x28\x00\x06\x02"
        body += struct.pack(">BI", 0x34, value)
        body += struct.pack(">BI", 0x32, 1)
        body.append(EQUAL if term["op"] == "==" else NOT_EQUAL)
        tokens += 5
        if n:
            body.append(AND)
            tokens += 1
    return b"\0\0\0\0" + bytes((len(body) + 1, tokens)) + bytes(body)


def combine(existing, extra):
    """`<what was there> or <ours>`, in the same postfix the game writes.

    REPLACING a condition would be the easy thing and the wrong one. The
    museum's trigger 20 already carries GetTimeNow() == 3 || == 4 || == 5 —
    the museum is shut at night — and a door gate that silently opened the
    museum after dark would be a bug this project introduced into the game.
    So ours is OR-ed in: the refusal fires when the ticket is missing OR when
    it is night, exactly as before plus exactly what was asked.
    """
    if existing is None:
        return extra
    body_a, body_b = existing[6:], extra[6:]
    count = existing[5] + extra[5] + 1
    body = body_a + body_b + bytes((OR,))
    if len(body) + 1 > 0xFF or count > 0xFF:
        raise SystemExit("combined condition too long for this header")
    return b"\0\0\0\0" + bytes((len(body) + 1, count)) + body


def read(path):
    """(config, raw, value strings, key table + footer). 2026-12-18: the
    strings are the header's own length; they used to run to the footer,
    swallowing the key table, which every write then left inside the strings
    and not where the game reads it (cfgbin_edit.tail_parts)."""
    import cfgbin_edit
    config = CfgBin(path)
    raw = config.raw
    try:
        strings, key, footer = cfgbin_edit.tail_parts(raw)
    except ValueError as e:
        raise SystemExit(f"{os.path.basename(path)}: {e}")
    return config, raw, strings, key + footer


def offsets(strings):
    out, at = {}, 0
    for piece in strings.split(b"\0"):
        out[at] = piece
        at += len(piece) + 1
    return out


def patch(map_id, number, slot, items, write, replace=None):
    """`replace`, a whole condition (terms_condition), takes the slot's place
    instead of being ORed into it."""
    name = f"{map_id}_trigger.cfg.bin"
    staged = os.path.join(OUT, name)
    source = staged if os.path.exists(staged) else os.path.join(
        ROMFS, map_id, name)
    config, raw, strings, footer = read(source)

    target = [e for e in config.entries
              if len(e.values) >= 6 and e.values[-1] == number]
    if len(target) != 1:
        raise SystemExit(f"{map_id}: {len(target)} trigger(s) numbered "
                         f"{number}, exactly one is needed")
    entry = target[0]
    known = offsets(strings)
    before = known.get(entry.values[2 + slot])
    was = base64.b64decode(before) if before else None
    if was is not None and was[:4] != b"\0\0\0\0":
        raise SystemExit(f"{map_id}: slot {slot} is not a "
                         f"recognised condition")
    if replace is not None:
        if was == replace:
            print(f"{map_id} trigger {number}: the condition is already there")
            return 0
        made = replace
    else:
        mine = condition(items)
        if was is not None and mine[6:] in was:
            print(f"{map_id} trigger {number}: the condition is already there")
            return 0
        made = combine(was, mine)
    blob = base64.b64encode(made)

    print(f"{map_id} trigger {number}, slot {slot}")
    print(f"   before: {len(was) if was else 0} bytes, "
          f"{was[5] if was else 0} token(s)")
    print(f"   after: {len(made)} bytes, {made[5]} token(s)"
          + ("   (replaced)" if replace is not None
             else "   (the old condition is kept, ours ORed in)"
             if was else ""))
    print("          " + made.hex(" "))

    if not write:
        return 1

    # Append the new condition and point the entry at it. Everything else is
    # copied, including the footer.
    separator = b"" if strings.endswith(b"\0") else b"\0"
    start = len(strings) + len(separator)      # where the new string begins
    added = strings + separator + blob + b"\0"

    body = bytearray(raw[0x10:config.string_offset])
    where = entry.values_offset - 0x10 + (2 + slot) * 4
    struct.pack_into("<I", body, where, start)

    out = bytearray()
    out += struct.pack("<4I", len(config.entries), config.string_offset,
                       len(added), added.count(0))
    out += body
    out += b"\xff" * (config.string_offset - len(out))
    out += added
    out += b"\xff" * ((-len(out)) % 16)
    out += footer

    # Verified BEFORE it is put in place. add_message.py wrote first and
    # checked after, so a failed check left a half-patched file that the next
    # run patched again - which is exactly what happened here, twice, and is
    # why this condition briefly carried its IsHaveItem clause two times over.
    os.makedirs(OUT, exist_ok=True)
    target_path = os.path.join(OUT, name)
    pending = target_path + ".new"
    with open(pending, "wb") as f:
        f.write(bytes(out))
    try:
        check(source, pending, entry.values[-1], slot, blob)
    except SystemExit:
        os.remove(pending)
        raise
    os.replace(pending, target_path)
    print(f"   -> {os.path.normpath(target_path)}")
    return 0


def entry_bytes(crc, values):
    """One cfg.bin entry, all values INT, padded the way the game writes them.

    crc, a count byte, two bits of type per value padded to a 4-byte boundary
    with 0xFF, then the values. Read off the game's own entries: a 19-value
    row in event_set_config is `17 df 57 21 13 55 55 55 55 15 ff ff` and then
    its values, which is 0x13 = 19 values, five type bytes of 0b01 pairs, and
    two bytes of padding.
    """
    types = bytearray()
    for i in range(0, len(values), 4):
        byte = 0
        for j, _v in enumerate(values[i:i + 4]):
            byte |= 1 << (j * 2)          # type 1 = INT
        types.append(byte)
    descriptor = bytes((len(values),)) + bytes(types)
    descriptor += b"\xff" * ((-len(descriptor)) % 4)
    return (struct.pack("<I", crc) + descriptor
            + b"".join(struct.pack("<I", v) for v in values))


def insert(map_id, object_name, items, join, write):
    """Add a trigger over an object that has none, and return its number."""
    name = f"{map_id}_trigger.cfg.bin"
    staged = os.path.join(OUT, name)
    source = staged if os.path.exists(staged) else os.path.join(
        ROMFS, map_id, name)
    config, raw, strings, footer = read(source)

    rows = [e for e in config.entries if len(e.values) >= 6]
    if not rows:
        raise SystemExit(f"{map_id}: no trigger entry to copy")
    wanted = zlib.crc32(object_name.encode())
    already = [e for e in rows if e.values[1] == wanted]
    if already:
        print(f"{map_id}: {object_name} already carries trigger "
              f"{already[0].values[-1]}")
        return 0

    model = rows[-1]
    number = max(e.values[-1] for e in rows) + 1
    blob = base64.b64encode(condition(items, join=join))

    # Where the entries really end. NOT config.string_offset: a table this
    # tool has already written has 0xFF padding between the last entry and
    # the strings, and appending after that padding leaves the parser walking
    # into it as if it were an entry. The second insertion into one file is
    # what found this.
    def size(entry):
        descriptor = 1 + (len(entry.values) * 2 + 7) // 8
        descriptor += (-descriptor) % 4
        return 4 + descriptor + len(entry.values) * 4

    end = max(e.offset + size(e) for e in config.entries)

    separator = b"" if strings.endswith(b"\0") else b"\0"
    start = len(strings) + len(separator)
    added = strings + separator + blob + b"\0"

    # the new entry copies the last one's shape, its type and its default
    # blobs, and differs in the object, the condition and the number
    values = list(model.values)
    values[1] = wanted
    values[3] = start
    values[-1] = number
    body = bytearray(raw[0x10:end])

    # The table counts its own triggers in a one-value entry at the top, and
    # the game reads THAT, not the header. Leaving it alone means the new
    # trigger is registered nowhere and never fires - which is what the first
    # insertion, on the school roof, would quietly have done.
    counters = [e for e in config.entries if len(e.values) == 1]
    if len(counters) != 1:
        raise SystemExit(f"{map_id}: {len(counters)} possible counter(s), "
                         f"one is needed")
    counter = counters[0]
    if counter.values[0] != len(rows):
        raise SystemExit(f"{map_id}: the counter says {counter.values[0]} for "
                         f"{len(rows)} trigger(s) - unexpected shape")
    struct.pack_into("<I", body, counter.values_offset - 0x10, len(rows) + 1)
    body += entry_bytes(model.crc, values)

    string_offset = 0x10 + len(body)
    string_offset += (-string_offset) % 16
    out = bytearray()
    out += struct.pack("<4I", len(config.entries) + 1, string_offset,
                       len(added), added.count(0))
    out += body
    out += b"\xff" * (string_offset - len(out))
    out += added
    out += b"\xff" * ((-len(out)) % 16)
    out += footer

    print(f"{map_id}: new trigger {number} on {object_name}")
    print(f"   condition: {len(condition(items, join=join))} bytes")
    print(f"   -> the script needs a RunCmd_Map{number} function")
    if not write:
        return number

    os.makedirs(OUT, exist_ok=True)
    target_path = os.path.join(OUT, name)
    pending = target_path + ".new"
    with open(pending, "wb") as f:
        f.write(bytes(out))
    try:
        check_insert(source, pending, number, blob)
    except SystemExit:
        os.remove(pending)
        raise
    os.replace(pending, target_path)
    print(f"   -> {os.path.normpath(target_path)}")
    return number


def check_insert(source, target_path, number, blob):
    """One entry more, everything that was there untouched."""
    old_config, _o, old_strings, old_footer = read(source)
    new_config, _n, new_strings, new_footer = read(target_path)

    if len(new_config.entries) != len(old_config.entries) + 1:
        raise SystemExit("the entry count did not go up by one")
    for old, new in zip(old_config.entries, new_config.entries):
        if (old.crc, old.types) != (new.crc, new.types):
            raise SystemExit(f"an existing entry changed ({old.crc:#x})")
        if old.values != new.values:
            # the counter is the one value allowed to move, by exactly one
            if len(old.values) != 1 or new.values[0] != old.values[0] + 1:
                raise SystemExit(f"an existing entry changed "
                                 f"({old.crc:#x}): {old.values} -> "
                                 f"{new.values}")
    fresh = new_config.entries[-1]
    if fresh.values[-1] != number:
        raise SystemExit("the new entry does not have the right number")
    old_map = {a: t for a, t in offsets(old_strings).items() if t}
    new_map = {a: t for a, t in offsets(new_strings).items() if t}
    for at, text in old_map.items():
        if new_map.get(at) != text:
            raise SystemExit(f"the string at {at} moved")
    if new_map.get(fresh.values[3]) != blob:
        raise SystemExit("the new entry does not point at its condition")
    if old_footer != new_footer:
        raise SystemExit("the footer changed")
    print(f"   checked: {len(old_map)} string(s) and "
          f"{len(old_config.entries)} entry(ies) unchanged, 1 of each "
          f"added, footer identical")


def check(source, target_path, number, slot, blob):
    """Everything but the one value and the one string must be untouched."""
    old_config, _o, old_strings, old_footer = read(source)
    new_config, _n, new_strings, new_footer = read(target_path)

    if len(old_config.entries) != len(new_config.entries):
        raise SystemExit("the entry count changed")
    moved = []
    for old, new in zip(old_config.entries, new_config.entries):
        if old.crc != new.crc or old.types != new.types:
            raise SystemExit("an entry's shape changed")
        for i, (a, b) in enumerate(zip(old.values, new.values)):
            if a != b:
                moved.append((old.values[-1], i))
    want = [(number, 2 + slot)]
    if moved != want:
        raise SystemExit(f"values changed: {moved}, expected {want}")

    # Empty entries are not strings: splitting on NUL leaves one at the end of
    # the table, and the new condition is written exactly there. Comparing it
    # is comparing the table's edge with itself one byte later.
    old_map = {a: t for a, t in offsets(old_strings).items() if t}
    new_map = {a: t for a, t in offsets(new_strings).items() if t}
    for at, text in old_map.items():
        if new_map.get(at) != text:
            raise SystemExit(f"the string at {at} moved: "
                             f"{text[:40]!r} -> {new_map.get(at, b'')[:40]!r}")
    arrived = [t for t in new_map.values() if t == blob]
    if not arrived:
        raise SystemExit("the new condition is not in the table")
    if old_footer != new_footer:
        raise SystemExit("the footer changed")
    print(f"   checked: {len(old_map)} string(s) unchanged, "
          f"1 added, 1 value changed, footer identical")


# No quest waits on a consumable, 2026-12-13 (ANT; the quest_config side is
# mod_bundle.free_item_conditions). Two quests test the item in the trigger
# itself, IsHaveItem in the condition: Battle Beetle at Jungle Hunter (the
# Rhino Beetle, triggers 2/3) and Marry Me Someday? at Whatta Find (the Fire
# Ring, triggers 1/6; the Ruby and the Plain Ring, the hint branches 2..5).
# Each test is rewritten as if the player held the asked item and none of
# its ingredients - a state the base game itself plays through - by turning
# "IsHaveItem(x) op 1" into "GetQuestPhase(q) op' p", where GetQuestPhase(q)
# == p is the condition's own first term: always true or always false, same
# 18 bytes, so the base64 string keeps its length and nothing in the table
# moves. The scripts' DeleteItem of an item the player lacks is left as is.
# Battle Beetle's Rhino Beetle test (t101i31) stays: ANT, same day, keeps the
# blocker for insects, the Bug Net catches them again at will.
FREE_ITEM_TESTS = {
    "t105i35": {"Fire Ring": True, "Ruby": False, "Plain Ring": False},
}
GET_QUEST_PHASE = 0xBE04A598


def free_item_tests(write):
    by_name = item_ids()
    done = 0
    for map_id, held in FREE_ITEM_TESTS.items():
        held = {by_name[n]: v for n, v in held.items()}
        name = f"{map_id}_trigger.cfg.bin"
        staged = os.path.join(OUT, name)
        source = staged if os.path.exists(staged) else os.path.join(
            ROMFS, map_id, name)
        config, raw, strings, footer = read(source)
        out = bytearray(raw)
        changed = 0
        for at, text in offsets(strings).items():
            if not text:
                continue
            try:
                blob = bytearray(base64.b64decode(text, validate=True))
            except ValueError:
                continue
            if blob[:4] != b"\0\0\0\0" or blob[6] != 0x35:
                continue
            # a term: 35 <getter> 00 0a 01 | 28 00 06 02 | 34 <arg> |
            # 32 <value> | <op>  - 23 bytes
            first = blob[6:6 + 23]
            if struct.unpack(">I", first[1:5])[0] != GET_QUEST_PHASE \
                    or first[12] != 0x34 or first[17] != 0x32 \
                    or first[22] != EQUAL:
                continue
            quest, phase = first[13:17], first[18:22]
            i, hit = 6 + 23, False
            while i + 23 <= len(blob):
                if blob[i] == 0x35 and struct.unpack(
                        ">I", blob[i + 1:i + 5])[0] == IS_HAVE_ITEM:
                    item = struct.unpack(">I", blob[i + 13:i + 17])[0]
                    if item in held and blob[i + 12] == 0x34 \
                            and blob[i + 17] == 0x32 \
                            and blob[i + 18:i + 22] == b"\0\0\0\1" \
                            and blob[i + 22] in (EQUAL, NOT_EQUAL):
                        true = held[item] == (blob[i + 22] == EQUAL)
                        blob[i + 1:i + 5] = struct.pack(">I", GET_QUEST_PHASE)
                        blob[i + 13:i + 17] = quest
                        blob[i + 18:i + 22] = phase
                        blob[i + 22] = EQUAL if true else NOT_EQUAL
                        hit = True
                    i += 23
                else:
                    i += 1
            if not hit:
                continue
            new = base64.b64encode(bytes(blob))
            if len(new) != len(text):
                raise SystemExit(f"{map_id}: the condition at {at} changed "
                                 f"length")
            start = config.string_offset + at
            if out[start:start + len(text)] != text:
                raise SystemExit(f"{map_id}: string {at} not where expected")
            out[start:start + len(new)] = new
            changed += 1
        if not changed:
            print(f"{map_id}: no consumable test left")
            continue
        after = CfgBin(None, bytes(out))
        if len(out) != len(raw) or [e.values for e in after.entries] != \
                [e.values for e in config.entries]:
            raise SystemExit(f"{map_id}: something other than the strings "
                             f"moved")
        print(f"{map_id}: {changed} condition(s) no longer test a consumable")
        done += 1
        if write:
            os.makedirs(OUT, exist_ok=True)
            with open(staged, "wb") as f:
                f.write(bytes(out))
            print(f"   -> {os.path.normpath(staged)}")
    return done


def main(write):
    todo_free = free_item_tests(write)
    with open(LOCKS, encoding="utf-8") as f:
        locks = json.load(f)
    doors = locks.get("doors", [])
    if not doors:
        print("no gate to condition in quest_locks.json")
        return 0
    by_name = item_ids()
    todo = 0
    for door in doors:
        if door.get("_skip"):
            continue
        items = []
        for item in door["items"]:
            if item not in by_name:
                raise SystemExit(f"unknown item: {item}")
            items.append(by_name[item])
        print(f"\n{', '.join(door['items'])}")
        if door.get("replace"):
            todo += patch(door["map"], door["trigger"], door.get("slot", 1),
                          items, write,
                          replace=terms_condition(door["replace"], by_name))
            continue
        if "object" in door and "trigger" not in door:
            # no trigger on that object yet: make one
            join = OR if door.get("any") else None
            todo += 1 if insert(door["map"], door["object"], items,
                                join, write) and not write else 0
            continue
        todo += patch(door["map"], door["trigger"], door.get("slot", 1),
                      items, write)
    todo += 0 if write else todo_free
    if todo and not write:
        print(f"\n{todo} gate(s) to condition - run again with --write")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main("--write" in sys.argv))
