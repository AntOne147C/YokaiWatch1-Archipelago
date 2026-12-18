"""Randomize Warp at install: a seed's doors written into the maps.

A door is a MAP_JUMP function point of <map>_funcpt.bin (funcpt.py): its
JUMP_TO names the map it leads to (a string of the file's table) and the
MoveRot one faces on arrival, its STD_POS where one stands there. The seed
(make_apworld, warp_logic.exits) hands [map, door, jump_to, std_pos, rot]
for every shuffled door; this puts them in place:

  - JUMP_TO: the new map's name, an existing string of the table when it
    has one, else appended to the table (cfgbin_edit.set_strings' way: the
    value strings, padded to 16, then the key table and the footer, which
    only move);
  - STD_POS, MoveRot: written over, each value with its own type (an int
    stays an int: the type bits of the entry follow the value).

  python warp_patch.py <map> [door]     dump what a map's doors say
"""
import struct
import sys

import funcpt


def member(area):
    """the archive member holding a map's function points"""
    return f"{area}_funcpt.bin"


def _tree(blob):
    """funcpt.tree, each value as (value, offset, type, entry offset, index)"""
    root = {"name": None, "args": [], "vals": [], "kids": []}
    stack = [root]
    for at, tag, vals in funcpt.entries(blob):
        if tag == funcpt.PTREE:
            node = {"name": vals[0][0] if vals else None,
                    "args": [v for v, _a, _t in vals[1:]],
                    "vals": [], "kids": []}
            stack[-1]["kids"].append(node)
            stack.append(node)
        elif tag == funcpt.END:
            if len(stack) > 1:
                stack.pop()
        elif tag in (funcpt.PTVALS, funcpt.PTVAL):
            stack[-1]["vals"].append([(v, a, t, at, i)
                                      for i, (v, a, t) in enumerate(vals)])
    return root


def _child(node, name):
    for k in node["kids"]:
        if k["name"] == name:
            return k
    return None


def slots(blob):
    """door name -> {"jump": slot, "rot": slot, "std": [slots]}"""
    out = {}

    def walk(node):
        for k in node["kids"]:
            if k["name"] == "FP":
                door(k)
            else:
                walk(k)

    def door(fp):
        name = fp["args"][0] if fp["args"] else None
        d = _child(fp, "FP_DEF")
        if not d:
            return
        rec = {}
        for k in d["kids"]:
            j = _child(k, "JUMP_TO")
            if j:
                for vals in j["vals"]:
                    if len(vals) == 2 and vals[1][0] == "MapID":
                        rec["jump"] = vals[0]
                    if len(vals) == 2 and vals[1][0] == "MoveRot":
                        rec["rot"], rec["rot_key"] = vals[0], vals[1]
            s = _child(k, "STD_POS")
            if s:
                p = _child(s, "POS")
                if p and p["vals"]:
                    rec["std"] = p["vals"][0]
        if "jump" in rec:
            out[name] = rec
    walk(_tree(blob))
    return out


NO_MOVE_ROT = "ApNoMoveRot"


def _put(out, slot, value):
    """write a number over a value, its type bits following it"""
    _v, at, kind, entry, index = slot
    new = 2 if isinstance(value, float) else 1
    struct.pack_into("<f" if new == 2 else "<i", out, at, value)
    if new != kind:
        b = entry + 5 + index // 4
        shift = 2 * (index % 4)
        out[b] = (out[b] & ~(3 << shift) & 0xFF) | (new << shift)


def rewrite(blob, doors):
    """blob with each door of `doors` ({name: (jump_to, std_pos, rot)})
    leading where it says; raises on a door the map does not have"""
    found = slots(blob)
    missing = sorted(set(doors) - set(found))
    if missing:
        raise ValueError(f"no such door: {missing}")
    count, start, length, nstrings = struct.unpack_from("<4I", blob, 0)
    end = start + length
    tail_at = (end + 15) // 16 * 16
    pad = blob[end:end + 1] if tail_at > end else b"\0"
    out = bytearray(blob[:start])
    table = bytearray(blob[start:end])

    def string(text):
        nonlocal nstrings
        raw = text.encode("latin-1") + b"\0"
        at = table.find(raw)
        while at != -1:
            if at == 0 or table[at - 1] == 0:
                return at
            at = table.find(raw, at + 1)
        at = len(table)
        table.extend(raw)
        nstrings += 1
        return at

    for name, (jump_to, std_pos, rot) in sorted(doors.items()):
        rec = found[name]
        struct.pack_into("<I", out, rec["jump"][1], string(jump_to))
        if rot is not None and "rot" in rec:
            _put(out, rec["rot"], rot)
        elif rot is None and "rot" in rec:
            # a walk-in door led where the base game arrives by a button
            # door (Downtown's door 9 into Tranquility's C-101, ANT
            # 2026-12-15: endless fall): its MoveRot walks the player in
            # from outside the room. The key renamed, the game finds none.
            struct.pack_into("<I", out, rec["rot_key"][1],
                             string(NO_MOVE_ROT))
        if std_pos and "std" in rec:
            for slot, value in zip(rec["std"], std_pos):
                _put(out, slot, value)
    struct.pack_into("<4I", out, 0, count, start, len(table), nstrings)
    out += table
    out += pad * ((-len(out)) % 16)
    return bytes(out + blob[tail_at:])


def apply(warps, read, report=print):
    """{member: new bytes} for the seed's doors ([map, door, jump_to,
    std_pos, rot] each); `read(member)` gives a member's current bytes"""
    by_map = {}
    for area, door, jump_to, std_pos, rot in warps:
        by_map.setdefault(area, {})[door] = (jump_to, std_pos, rot)
    files = {}
    for area, doors in sorted(by_map.items()):
        name = member(area)
        before = read(name)
        after = rewrite(before, doors)
        # read back: every door says what it was told
        check = {k: v for k, v in slots(after).items() if k in doors}
        for door, (jump_to, _std, _rot) in doors.items():
            got = check[door]["jump"]
            text_at = struct.unpack_from("<I", after, 4)[0] + struct.unpack_from(
                "<I", after, got[1])[0]
            text = after[text_at:after.index(b"\0", text_at)].decode("latin-1")
            if text != jump_to:
                raise ValueError(f"{area} {door}: reads {text}, not {jump_to}")
        files[name] = after
    report(f"  Randomize Warp: {len(warps)} door(s) in {len(files)} map(s)")
    return files


# A route no door has: a trigger waiting on it never fires
NO_ROUTE = 0x20DE10E8                  # crc32("ap_no_route")


def lift_blockers(blockers, read, report=print):
    """{table: new bytes} with the "not yet" refusals on the roads gone
    (make_warp_data.blockers: [table, phase, route id] each). A chapter
    row is [type, param, ...., phase]; a type 21 row fires when its param,
    the route id - crc32 of a door's name - is the door one takes, so
    pointing it at NO_ROUTE leaves it in the table, never firing."""
    import zlib
    from cfgbin import CfgBin
    if zlib.crc32(b"ap_no_route") != NO_ROUTE:
        raise ValueError("NO_ROUTE")
    by_table = {}
    for table, phase, route in blockers:
        by_table.setdefault(table, {})[phase] = route
    files, lifted = {}, 0
    for table, phases in sorted(by_table.items()):
        raw = bytearray(read(table))
        for e in CfgBin(None, bytes(raw)).entries:
            if e.key != "DATA_ITEM" or e.values[-1] not in phases:
                continue
            if e.values[0] not in (21, 23) or \
                    e.values[1] != phases[e.values[-1]]:
                raise ValueError(f"{table} phase {e.values[-1]}: "
                                 f"{e.values[:2]} is not the road expected")
            struct.pack_into("<I", raw, e.values_offset + 4, NO_ROUTE)
            lifted += 1
        files[table] = bytes(raw)
    report(f"  Randomize Warp: {lifted} story refusal(s) of chapters 2 on "
           f"lifted")
    return files


GET_GLOBAL_BIT_FLAG = 0x2A3D4543
NOT_EQUAL, AND = 0x79, 0x8F


def flag_unset(flag):
    """the condition `GetGlobalBitFlag(flag) != 1`, as the game writes it
    (patch_trigger.terms_condition's spelling)"""
    body = struct.pack(">BI", 0x35, GET_GLOBAL_BIT_FLAG) + b"\x00\x0a\x01"
    body += b"\x28\x00\x06\x02"
    body += struct.pack(">BI", 0x34, flag) + struct.pack(">BI", 0x32, 1)
    body += bytes((NOT_EQUAL,))
    return b"\0\0\0\0" + bytes((len(body) + 1, 5)) + body


def and_condition(a, b):
    """`a and b`, both whole conditions (4 zero bytes, length, tokens,
    body)"""
    body = a[6:] + b[6:] + bytes((AND,))
    count = a[5] + b[5] + 1
    if len(body) + 1 > 0xFF or count > 0xFF:
        raise ValueError("condition too long for its header")
    return b"\0\0\0\0" + bytes((len(body) + 1, count)) + body


def lift_after(janitor, read, report=print):
    """{table: new bytes}: chapter 1's refusals (janitor["rows"], [table,
    phase, type, param] each) also want the School Janitor's flag
    (janitor["flag"]) unset - the base game's until he hands over the
    Black Syrup, gone for good after"""
    import base64
    import cfgbin_edit
    from cfgbin import CfgBin
    by_table = {}
    for table, phase, kind, param in janitor.get("rows", ()):
        by_table.setdefault(table, {})[phase] = (kind, param)
    extra = flag_unset(janitor["flag"])
    files, done = {}, 0
    for table, phases in sorted(by_table.items()):
        raw = read(table)
        config = CfgBin(None, raw)
        text = config.string_map()
        edits = []
        for e in config.entries:
            if e.key != "DATA_ITEM" or e.values[-1] not in phases:
                continue
            kind, param = phases[e.values[-1]]
            if e.values[0] != kind or e.values[1] != param:
                raise ValueError(f"{table} phase {e.values[-1]}: "
                                 f"{e.values[:2]} is not the refusal expected")
            old = base64.b64decode(text[e.values[3]])
            new = and_condition(old, extra)
            edits.append((e, 3, base64.b64encode(new).decode("ascii")))
        files[table] = cfgbin_edit.set_strings(raw, edits)
        done += len(edits)
    report(f"  Randomize Warp: {done} chapter 1 refusal(s) end when the "
           f"School Janitor hands over the Black Syrup")
    return files


def _row_size(entry):
    descriptor = 1 + (len(entry.values) * 2 + 7) // 8
    descriptor += (-descriptor) % 4
    return 4 + descriptor + len(entry.values) * 4


def insert_rows(raw, rows):
    """a trigger table with more rows: [(type, object crc, condition bytes,
    function number)], each copying the table's last row's shape - the way
    patch_trigger.insert lays one (the count entry bumped, the conditions
    appended to the strings, the footer kept)"""
    import base64
    from cfgbin import CfgBin
    import cfgbin_edit
    import patch_trigger
    config = CfgBin(None, raw)
    # the value strings only: the key table and the footer stay after them
    # (2026-12-18: they used to be taken for strings, which left the key
    # table where the game does not read it - Mount Wildwood's quest trigger
    # was never found)
    strings, _key, _footer = cfgbin_edit.tail_parts(raw)
    triggers = [e for e in config.entries if len(e.values) >= 6]
    counters = [e for e in config.entries if len(e.values) == 1]
    if not triggers or len(counters) != 1 or \
            counters[0].values[0] != len(triggers):
        raise ValueError("unexpected trigger table shape")
    model = triggers[-1]
    if len(model.values) != 7:
        raise ValueError(f"a {len(model.values)}-value row")
    end = max(e.offset + _row_size(e) for e in config.entries)
    body = bytearray(raw[0x10:end])
    added = bytearray(strings)
    if added and not added.endswith(b"\0"):
        added += b"\0"
    for kind, crc, cond, number in rows:
        at = len(added)
        added += base64.b64encode(cond) + b"\0"
        # typed as the game types a row with a condition: the condition a
        # string ([1, 1, 1, 0, 1, 1, 1] on every map), not an int
        body += cfgbin_edit.encode_entry(
            model.crc, [1, 1, 1, 0, 1, 1, 1], [kind, crc, 0, at, 0, 0, number])
    struct.pack_into("<I", body, counters[0].values_offset - 0x10,
                     len(triggers) + len(rows))
    return cfgbin_edit.with_strings(raw, len(config.entries) + len(rows),
                                    bytes(body), bytes(added), added.count(0))


def move_places(gates, read, report=print):
    """{table: new bytes}: every refusal of a place (gates["rows"], [table,
    trigger, type, "map|door", message]) leaves the physical door and goes
    over the door that leads to the place on this seed (gates["moves"],
    [door A, door B whose place A now opens, Watch Lock rank, A walk-in]);
    a door landing before a Watch Lock refuses below its rank (place_gates,
    ANT 2026-12-15). `read(table)` gives the table as it stands."""
    import base64
    import zlib
    from cfgbin import CfgBin
    import place_gates
    tables, conds = {}, {}
    by_door = {}
    for table, number, _kind, door, message in gates.get("rows", ()):
        by_door.setdefault(door, []).append((table, number, message))
    # the conditions, then the rows pointed at no object
    for table in sorted({r[0] for r in gates.get("rows", ())}):
        raw = bytearray(tables.get(table) or read(table))
        config = CfgBin(None, bytes(raw))
        text = config.string_map()
        numbers = {r[1]: r for r in gates["rows"] if r[0] == table}
        for e in config.entries:
            if len(e.values) < 6 or e.values[-1] not in numbers:
                continue
            row = numbers[e.values[-1]]
            if e.values[1] != zlib.crc32(row[3].split("|", 1)[1].encode()):
                raise ValueError(f"{table} trigger {row[1]} is not over "
                                 f"{row[3]}")
            conds[(table, row[1])] = base64.b64decode(text[e.values[3]])
            struct.pack_into("<I", raw, e.values_offset + 4,
                             place_gates.NO_DOOR)
        tables[table] = bytes(raw)
    new, ranked = {}, 0
    for door, old, rank, walk in gates.get("moves", ()):
        area, name = door.split("|", 1)
        crc = zlib.crc32(name.encode())
        kind = 21 if walk else 23
        rows = [(kind, crc, conds[(table, number)],
                 place_gates.number(message, walk))
                for table, number, message in by_door.get(old, ())]
        if rank:
            rows.append((kind, crc, place_gates.watch_rank_condition(rank),
                         place_gates.number(place_gates.RANK_MESSAGE, walk)))
            ranked += 1
        if rows:
            new.setdefault(f"{area}_trigger.cfg.bin", []).extend(rows)
    moved = 0
    for table, rows in sorted(new.items()):
        tables[table] = insert_rows(tables.get(table) or read(table), rows)
        moved += len(rows)
    report(f"  Randomize Warp: {len(gates.get('rows', ()))} place refusal(s) "
           f"follow their place ({moved - ranked} copied), {ranked} door(s) "
           f"wait for a Watch Lock's rank")
    return tables


if __name__ == "__main__":
    area = sys.argv[1]
    blob = open(funcpt.path(area), "rb").read()
    for name, rec in slots(blob).items():
        if len(sys.argv) > 2 and name != sys.argv[2]:
            continue
        print(name, "->", [rec["jump"][0]], "rot", rec.get("rot", (None,))[0],
              "std", [v[0] for v in rec.get("std", [])])
