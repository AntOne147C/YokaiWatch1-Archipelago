"""Read a map's <map>_funcpt.bin: its function points, the doors among them.

THE FORMAT (2026-12-13, read off t101i02's, 528 bytes)

    header   u32 entries, u32 string table offset, u32 string table size, u32 ?
    entries  from 0x10, one after the other:
               u32 tag, u8 count, u8 types[...] padded to 4 bytes with 0xFF,
               then count u32 values
             types are 2 bits a value, low bits first: 0 a string (offset into
             the string table), 1 an int, 2 a float
    tags     PTREE   0x5EDE54A2   opens a node, its values are its name and args
             _PTREE  0xD4E6B83E   closes the last node opened
             PTVALS  0x414F7791   a list of values of the open node
             PTVAL   0x446781DE   (value, label) of the open node

A door reads, in t101i02 (Adams House 2F):

    PTREE FP "MJ_t101i02_t101i01"
      PTREE POS     PTVALS 26, -8, -24, 0          where the door is
      PTREE BOX     PTVALS 6.5, 20, 5              how big
      PTREE FP_DEF  ...
        PTREE MAP_JUMP
          PTREE JUMP_TO  PTVAL "t101i01" MapID     where it leads
                         PTVAL 0 MoveRot
        PTREE STD_POS  PTREE POS  PTVALS 23.5, 0, 26, 0

So the entry and the exit are two separate values, as ANT expected: the
door's own position, and JUMP_TO naming the map it leads to.

    python funcpt.py t101i02 [...]     dump the tree
"""

import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MAPDATA = os.path.join(HERE, "..", "research", "romfs", "data", "map")

PTREE, END, PTVALS, PTVAL = 0x5EDE54A2, 0xD4E6B83E, 0x414F7791, 0x446781DE


def path(area):
    return os.path.join(MAPDATA, area, f"{area}_funcpt.bin")


def entries(blob):
    """[(offset, tag, [values])] - values decoded (str, int or float), each
    with the offset of its u32 in the file, as (value, at)."""
    count, strings, _size, _x = struct.unpack_from("<4I", blob, 0)

    def string(off):
        at = strings + off
        return blob[at:blob.index(b"\0", at)].decode("latin-1")

    out, at = [], 0x10
    for _ in range(count):
        tag, n = struct.unpack_from("<IB", blob, at)
        tbytes = (n + 3) // 4 if n else 0
        head = 5 + tbytes
        head = (head + 3) & ~3
        types = blob[at + 5:at + 5 + tbytes]
        vals = []
        for i in range(n):
            t = (types[i // 4] >> (2 * (i % 4))) & 3
            vat = at + head + 4 * i
            raw = blob[vat:vat + 4]
            if t == 0:
                v = string(struct.unpack("<I", raw)[0])
            elif t == 1:
                v = struct.unpack("<i", raw)[0]
            else:
                v = struct.unpack("<f", raw)[0]
            vals.append((v, vat, t))
        out.append((at, tag, vals))
        at += head + 4 * n
    return out


def tree(blob):
    """The nested nodes: {"name", "args", "vals": [[...]], "kids": [...]}."""
    root = {"name": None, "args": [], "vals": [], "kids": []}
    stack = [root]
    for at, tag, vals in entries(blob):
        if tag == PTREE:
            node = {"name": vals[0][0] if vals else None,
                    "args": [v for v, _a, _t in vals[1:]],
                    "vals": [], "kids": [], "at": at,
                    "where": [(a, t) for _v, a, t in vals]}
            stack[-1]["kids"].append(node)
            stack.append(node)
        elif tag == END:
            if len(stack) > 1:
                stack.pop()
        elif tag in (PTVALS, PTVAL):
            stack[-1]["vals"].append([(v, a, t) for v, a, t in vals])
    return root


def child(node, name):
    for k in node["kids"]:
        if k["name"] == name:
            return k
    return None


def numbers(node):
    if node is None or not node["vals"]:
        return None
    return [v for v, _a, _t in node["vals"][0]]


def points(area):
    """Every function point of a map: [{"name", "kind", "pos", "box",
    "jump_to", "jump_at", "rot", "std_pos"}]. jump_at is the file offset of
    the u32 holding JUMP_TO's map (a string offset), for whoever rewrites it."""
    p = path(area)
    if not os.path.isfile(p):
        return []
    blob = open(p, "rb").read()
    out = []

    def walk(node):
        for k in node["kids"]:
            if k["name"] == "FP":
                out.append(point(k))
            else:
                walk(k)

    def point(fp):
        rec = {"name": fp["args"][0] if fp["args"] else None, "kind": None,
               "pos": numbers(child(fp, "POS")),
               "box": numbers(child(fp, "BOX")),
               "jump_to": None, "jump_at": None, "rot": None, "std_pos": None}
        d = child(fp, "FP_DEF")
        if d:
            for k in d["kids"]:
                if k["name"] not in ("STD_POS",):
                    rec["kind"] = rec["kind"] or k["name"]
                j = child(k, "JUMP_TO")
                if j:
                    for vals in j["vals"]:
                        if len(vals) == 2 and vals[1][0] == "MapID":
                            rec["jump_to"], rec["jump_at"] = vals[0][0], vals[0][1]
                        if len(vals) == 2 and vals[1][0] == "MoveRot":
                            rec["rot"] = vals[0][0]
                # where the player stands on arrival, in the map JUMP_TO
                # names (Adams House 1F's door out reads 482, 0, 78: Uptown)
                s = child(k, "STD_POS")
                if s:
                    rec["std_pos"] = numbers(child(s, "POS"))
        return rec

    walk(tree(blob))
    return out


def dump(node, depth=0):
    for k in node["kids"]:
        print("  " * depth + f"{k['name']} {k['args']}")
        for v in k["vals"]:
            print("  " * depth + "    = " + ", ".join(
                f"{x:g}" if isinstance(x, float) else repr(x)
                for x, _a, _t in v))
        dump(k, depth + 1)


if __name__ == "__main__":
    for area in sys.argv[1:]:
        print(f"== {area}")
        dump(tree(open(path(area), "rb").read()))
        for p in points(area):
            print(p)
