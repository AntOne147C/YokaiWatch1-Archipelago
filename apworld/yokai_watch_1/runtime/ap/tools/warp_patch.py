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
        if door.startswith(LIFT) or door.startswith(MIRROR):
            continue                    # no door of the map: move_lift,
            #                             move_mirrors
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
    report(f"  Randomize Warp: "
           f"{sum(len(v) for v in by_map.values())} door(s) in "
           f"{len(files)} map(s)")
    return files


# Yo-kai World's lift (ANT, 2026-12-19: "on va essayer de mettre le yokai
# world dans le randomizer (et donc l'ascenceur aussi)"). Not a door: at Mount
# Wildwood two rows of chapter 11's table ride it (4 the first time, 97 from
# the question after), at World's Edge the Yo-kai that asks "Return to the
# human realm?" runs row 92 of that same table, so only in chapter 11. The
# mod's scripts carry a jump to nowhere for each way, filled in here:
#   Wildwood    rows 4 and 97 run RunCmd_Phase102 / 101 (the ride's scene,
#               then the jump; the arrival's scenes belong to World's Edge)
#   World's Edge  a row of the map's own table runs RunCmd_Map3, in any
#               chapter, and chapter 11's row 92 lets go of the Yo-kai
LIFT = "AP_LIFT"
LIFT_TABLE, LIFT_SCRIPT = "c11_trigger_0.01.cfg.bin", "c11_trigger_0.01.xq"
EDGE_TABLE, EDGE_SCRIPT = "t106d41_trigger.cfg.bin", "t106d41.xq"
LIFT_ROWS = {4: (21, 0xD4156ABB, 102), 97: (50, 0x34CA4C95, 101)}
EDGE_ROW = (92, 13, 0xA89153CE)
EDGE_FUNCTION = 3
# "GetPhase() >= 1", as World's Edge's own row 1 spells GetPhase. 0x71 is
# ">=" (2026-12-19: read as "<=" with a huge number, it was never true and
# the Yo-kai's "Yes" did nothing)
ALWAYS = bytes.fromhex("000000000f0535b91936da000100320000000171")


def move_lift(warps, read, report=print):
    """{member: new bytes} for the lift's two ends among the seed's doors"""
    from cfgbin import CfgBin
    import xq32
    ends = {area: (jump_to, std_pos) for area, door, jump_to, std_pos, _rot
            in warps if door.startswith(LIFT)}
    if not ends:
        return {}
    if set(ends) != {"t102g00", "t106d41"}:
        raise ValueError(f"the lift's ends: {sorted(ends)}")
    files = {}
    for area, script in (("t102g00", LIFT_SCRIPT), ("t106d41", EDGE_SCRIPT)):
        files[script] = xq32.set_jump(read(script), "ap_lift", *ends[area])
    raw, done = bytearray(read(LIFT_TABLE)), set()
    for e in CfgBin(None, bytes(raw)).entries:
        if e.key != "DATA_ITEM":
            continue
        number, at = e.values[-1], e.values_offset
        if number in LIFT_ROWS:
            kind, param, function = LIFT_ROWS[number]
            if (e.values[0], e.values[1]) == (kind, param):
                struct.pack_into("<I", raw, at + 4 * (len(e.values) - 1),
                                 function)
                done.add(number)
        elif (number, e.values[0], e.values[1]) == EDGE_ROW:
            struct.pack_into("<I", raw, at + 4, NO_ROUTE)
            done.add(number)
    if done != {*LIFT_ROWS, EDGE_ROW[0]}:
        raise ValueError(f"{LIFT_TABLE}: only rows {sorted(done)} of the lift")
    files[LIFT_TABLE] = bytes(raw)
    files[EDGE_TABLE] = insert_rows(
        read(EDGE_TABLE), [(EDGE_ROW[1], EDGE_ROW[2], ALWAYS, EDGE_FUNCTION)])
    report(f"  Randomize Warp: Mount Wildwood's lift goes to "
           f"{ends['t102g00'][0]}, Yo-kai World's way back to "
           f"{ends['t106d41'][0]}")
    return files


# The museum's telemirrors (ANT, 2026-12-24): no door of their map but a
# mirror its script places, call 0x3E1DE9C3 with the other side's map, spot,
# facing and the mirror's model (make_warp_data.mirrors)
MIRROR = "TM_"


def move_mirrors(warps, scripts, read, report=print):
    """{script: new bytes}: each telemirror among the seed's doors (scripts:
    {"map|door": [script, model]}) leads where the seed says"""
    import xq32
    files, done = {}, []
    for area, door, jump_to, std_pos, rot in warps:
        spec = (scripts or {}).get(f"{area}|{door}")
        if not spec:
            continue
        script, model = spec
        where = list(std_pos) + [float(rot or 0)]
        files[script] = xq32.set_mirror(files.get(script) or read(script),
                                        model, jump_to, where)
        done.append(f"{area} -> {jump_to}")
    if done:
        report(f"  Randomize Warp: the museum's telemirrors ({', '.join(done)})")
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


# a trigger table's entries, for the four maps whose table is empty
TRIGGER_NAMES = ("DATA_COUNT", "DATA_ITEM")


def insert_rows(raw, rows):
    """a trigger table with more rows: [(type, object crc, condition bytes,
    function number)], each copying the table's last row's shape - the way
    patch_trigger.insert lays one (the count entry bumped, the conditions
    appended to the strings, the footer kept)"""
    import base64
    import zlib
    from cfgbin import CfgBin
    import cfgbin_edit
    config = CfgBin(None, raw)
    # the value strings only: the key table and the footer stay after them
    # (2026-12-18: they used to be taken for strings, which left the key
    # table where the game does not read it - Mount Wildwood's quest trigger
    # was never found)
    strings, _key, _footer = cfgbin_edit.tail_parts(raw)
    triggers = [e for e in config.entries if len(e.values) >= 6]
    counters = [e for e in config.entries if len(e.values) == 1]
    if len(counters) != 1 or counters[0].values[0] != len(triggers) or \
            len(config.entries) != len(triggers) + 1:
        raise ValueError("unexpected trigger table shape")
    if triggers and len(triggers[-1].values) != 7:
        raise ValueError(f"a {len(triggers[-1].values)}-value row")
    # 2026-12-19 (ANT's O&A_Test would not install): t101i23, t103i25,
    # t105i25 and t106i21 have a table with no row at all, whose key table
    # does not name DATA_ITEM either: it gets the one every other map has.
    key = None if triggers else cfgbin_edit.key_table(TRIGGER_NAMES)
    crc_row = triggers[-1].crc if triggers \
        else zlib.crc32(TRIGGER_NAMES[1].encode())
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
            crc_row, [1, 1, 1, 0, 1, 1, 1], [kind, crc, 0, at, 0, 0, number])
    struct.pack_into("<I", body, counters[0].values_offset - 0x10,
                     len(triggers) + len(rows))
    return cfgbin_edit.with_strings(raw, len(config.entries) + len(rows),
                                    bytes(body), bytes(added), added.count(0),
                                    key)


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


def move_story(gates, read, report=print):
    """{table: new bytes}: the story's rows that fire on opening a shuffled
    door (gates["story"], [table, phase, type, "map|door"] each) fire on the
    door that leads to that place on this seed instead (gates["moves"], as
    move_places reads them): its route id, and type 21 if it is walked
    through. A chapter row is not tied to a map, so the row itself changes.
    ANT, 2026-12-24: chapter 8's "Go to Eddie's house". A door whose place
    no door leads to keeps its row."""
    import zlib
    from cfgbin import CfgBin
    to = {}
    for door, old, _rank, walk in gates.get("moves", ()):
        if door.split("|", 1)[1].startswith("TM_"):
            continue                # a telemirror: the main door has it
        to[old] = (zlib.crc32(door.split("|", 1)[1].encode()),
                   21 if walk else 23, door)
    by_table = {}
    for table, phase, kind, old in gates.get("story", ()):
        if old in to:
            by_table.setdefault(table, {})[phase] = (kind, old)
    files, moved = {}, []
    for table, phases in sorted(by_table.items()):
        raw = bytearray(read(table))
        for e in CfgBin(None, bytes(raw)).entries:
            if e.key != "DATA_ITEM" or e.values[-1] not in phases:
                continue
            kind, old = phases[e.values[-1]]
            if e.values[0] != kind or e.values[1] != zlib.crc32(
                    old.split("|", 1)[1].encode()):
                raise ValueError(f"{table} phase {e.values[-1]}: "
                                 f"{e.values[:2]} is not over {old}")
            crc, new_kind, door = to[old]
            struct.pack_into("<2I", raw, e.values_offset, new_kind, crc)
            moved.append(f"{table[:3]} Phase{e.values[-1]} -> {door}")
        files[table] = bytes(raw)
    report(f"  Randomize Warp: {len(moved)} story door row(s) follow their "
           f"place" + (f" ({', '.join(moved)})" if moved else ""))
    return files


if __name__ == "__main__":
    area = sys.argv[1]
    blob = open(funcpt.path(area), "rb").read()
    for name, rec in slots(blob).items():
        if len(sys.argv) > 2 and name != sys.argv[2]:
            continue
        print(name, "->", [rec["jump"][0]], "rot", rec.get("rot", (None,))[0],
              "std", [v[0] for v in rec.get("std", [])])
