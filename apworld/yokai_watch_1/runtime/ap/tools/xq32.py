"""Small edits to compiled Level-5 scripts (.xq, "XQ32"), without a compiler.

Layout, read 2026-12-11 on t102d31.xq and checked against XtractQuery's
decompile:

    +0x00  "XQ32"
    +0x04  u16 function count, u16 function table offset
    +0x08  u16 jump table offset, u16 jump count
    +0x0C  u16 instruction table offset, u16 instruction count
    +0x10  u16 argument table offset, u16 argument count
    +0x14  u16 (0), u16 string table offset
    every offset in 4-byte words; each table a Level-5 compressed container
    (arc0.l5cc_decompress), in that order, the string table last.

An argument is 8 bytes, u32 type and u32 value; type 24 is a string, its
value an offset into the string table (NUL-separated, shared: "" points at
the NUL ending another string). The arguments of one call follow each other.

Used by Boss Randomization (boss_rando.py): a fight's arena is the second
string of its sub13612("<battle>", "<arena>") call, "" for the arena of the
map it starts on.
"""

import struct

from arc0 import l5cc_decompress

STRING = 24


def _lz10_literal(data):
    """A Level-5 LZ10 container holding only literals: no match search, and
    a method the game's own scripts already use (1)."""
    out = bytearray(struct.pack("<I", len(data) << 3 | 1))
    for i in range(0, len(data), 8):
        out.append(0)
        out += data[i:i + 8]
    return bytes(out)


def _pad4(blob):
    return blob + bytes(-len(blob) % 4)


def tables(raw):
    """(header words, [function, jump, instruction, argument, string] tables
    decompressed)."""
    if raw[:4] != b"XQ32":
        raise ValueError("not an XQ32 script")
    head = list(struct.unpack_from("<10H", raw, 4))
    offsets = [head[1], head[2], head[4], head[6], head[9]]
    return head, [l5cc_decompress(raw[o << 2:]) for o in offsets]


def strings_of(raw):
    """Every call argument that is a string, in order: [(index, text)]."""
    _head, (_f, _j, _i, args, strings) = tables(raw)
    out = []
    for n in range(len(args) // 8):
        kind, value = struct.unpack_from("<II", args, n * 8)
        if kind == STRING:
            out.append((n, strings[value:strings.index(b"\0", value)]
                        .decode("ascii", "replace")))
    return out


def set_battle_stage(raw, battle, stage):
    """The script with every sub13612("<battle>", x) call's second argument
    made "<stage>". Only the argument table and the string table are
    rewritten (the new string appended once); the tables before them are
    kept byte for byte. Raises if the script starts no such battle."""
    head, (_f, _j, _i, args, strings) = tables(raw)
    args = bytearray(args)
    count = len(args) // 8

    def text(value):
        return strings[value:strings.index(b"\0", value)]

    wanted = stage.encode("ascii")
    at = strings.find(b"\0" + wanted + b"\0")
    if strings.startswith(wanted + b"\0"):
        offset = 0
    elif at >= 0:
        offset = at + 1
    else:
        offset = len(strings)
        strings = strings + wanted + b"\0"
    changed = 0
    for n in range(count - 1):
        kind, value = struct.unpack_from("<II", args, n * 8)
        nxt, _old = struct.unpack_from("<II", args, n * 8 + 8)
        if kind == STRING and nxt == STRING \
                and text(value) == battle.encode("ascii"):
            struct.pack_into("<II", args, n * 8 + 8, STRING, offset)
            changed += 1
    if not changed:
        raise ValueError(f"no {battle} call with an arena in this script")
    return _rebuild(raw, head, args, strings)


def set_jump(raw, name, area, where):
    """The script with every jump to the map "<name>" (a placeholder: its
    four numbers written as floats in the source) made to `area`, `where` =
    [x, y, z, rotation] (Randomize Warp's lift, warp_patch.move_lift)."""
    raw = replace_strings(raw, {name: area})
    head, (_f, _j, _i, args, strings) = tables(raw)
    args = bytearray(args)
    wanted, changed = area.encode("ascii"), 0
    for n in range(len(args) // 8 - 4):
        kind, value = struct.unpack_from("<II", args, n * 8)
        if kind != STRING or \
                strings[value:strings.index(b"\0", value)] != wanted:
            continue
        now = [struct.unpack_from("<f", args, (n + 1 + i) * 8 + 4)[0]
               for i in range(4)]
        if now != list(JUMP_HERE):
            continue
        for i, v in enumerate(where):
            struct.pack_into("<f", args, (n + 1 + i) * 8 + 4, v)
        changed += 1
    if not changed:
        raise ValueError(f"no jump to {name} in this script")
    return _rebuild(raw, head, args, strings)


FLOAT = 3


def set_mirror(raw, model, area, where):
    """The script with its telemirror call (..., "<map>", x, y, z, facing,
    "<model>": the museum's y171, call 0x3E1DE9C3) made to lead to `area`,
    `where` = [x, y, z, facing], each number written as a float. Raises
    unless exactly one call shows that model."""
    head, (_f, _j, _i, args, strings) = tables(raw)
    args = bytearray(args)

    def text(value):
        return strings[value:strings.index(b"\0", value)]

    hits = [n for n in range(5, len(args) // 8)
            if struct.unpack_from("<I", args, n * 8)[0] == STRING
            and text(struct.unpack_from("<I", args, n * 8 + 4)[0])
            == model.encode("ascii")
            and struct.unpack_from("<I", args, (n - 5) * 8)[0] == STRING]
    if len(hits) != 1:
        raise ValueError(f"{len(hits)} mirror call(s) with {model}")
    n = hits[0]
    wanted = area.encode("ascii")
    at = strings.find(b"\0" + wanted + b"\0")
    if strings.startswith(wanted + b"\0"):
        offset = 0
    elif at >= 0:
        offset = at + 1
    else:
        offset = len(strings)
        strings = strings + wanted + b"\0"
    struct.pack_into("<II", args, (n - 5) * 8, STRING, offset)
    for i, v in enumerate(where):
        struct.pack_into("<If", args, (n - 4 + i) * 8, FLOAT, float(v))
    return _rebuild(raw, head, args, strings)


# the placeholder numbers of such a jump
JUMP_HERE = (7001.5, 7002.5, 7003.5, 7004.5)


def replace_strings(raw, mapping):
    """The script with every string argument equal to a key of `mapping`
    made its value (Boss Model Swap: an event's actor "y851" -> "y926").
    Swaps all at once, so a -> b and b -> a do not chain. The script itself
    when nothing matches."""
    head, (_f, _j, _i, args, strings) = tables(raw)
    args = bytearray(args)
    wanted = {old.encode("ascii"): new.encode("ascii")
              for old, new in mapping.items() if old != new}
    offsets = {}

    def offset_of(text):
        nonlocal strings
        if text not in offsets:
            if strings.startswith(text + b"\0"):
                offsets[text] = 0
            else:
                at = strings.find(b"\0" + text + b"\0")
                if at >= 0:
                    offsets[text] = at + 1
                else:
                    offsets[text] = len(strings)
                    strings = strings + text + b"\0"
        return offsets[text]

    changes = []
    for n in range(len(args) // 8):
        kind, value = struct.unpack_from("<II", args, n * 8)
        if kind == STRING:
            text = strings[value:strings.index(b"\0", value)]
            if text in wanted:
                changes.append((n, wanted[text]))
    if not changes:
        return raw
    for n, text in changes:
        struct.pack_into("<II", args, n * 8, STRING, offset_of(text))
    return _rebuild(raw, head, args, strings)


INT = 1
SHOW = 14010    # sub2110(14010, "<actor>", 1|0): an event actor shown / hidden


def declared(raw, codes):
    """The event actors declared with one of these model codes: a string
    argument (the actor) right before a string argument in `codes`
    (call 0x4BC4D588h("ヒドラ首1", "y852", ...))."""
    _head, (_f, _j, _i, args, strings) = tables(raw)
    wanted = {c.encode("ascii") for c in codes}
    out = set()
    count = len(args) // 8
    for n in range(count - 1):
        k1, v1 = struct.unpack_from("<II", args, n * 8)
        k2, v2 = struct.unpack_from("<II", args, n * 8 + 8)
        if k1 == STRING and k2 == STRING and \
                strings[v2:strings.index(b"\0", v2)] in wanted:
            out.add(strings[v1:strings.index(b"\0", v1)])
    return out


def hide_actors(raw, actors):
    """The script with every sub2110(14010, "<actor>", 1) of these actors
    (bytes, as declared() gives them) made 0: they are never shown. The
    script itself when none is shown that way."""
    head, (_f, _j, _i, args, strings) = tables(raw)
    args = bytearray(args)
    changed = 0
    for n in range(len(args) // 8 - 2):
        k1, v1 = struct.unpack_from("<II", args, n * 8)
        k2, v2 = struct.unpack_from("<II", args, n * 8 + 8)
        k3, v3 = struct.unpack_from("<II", args, n * 8 + 16)
        if (k1, v1) == (INT, SHOW) and k2 == STRING and (k3, v3) == (INT, 1) \
                and strings[v2:strings.index(b"\0", v2)] in actors:
            struct.pack_into("<II", args, n * 8 + 16, INT, 0)
            changed += 1
    return _rebuild(raw, head, args, strings) if changed else raw


def set_float(raw, placeholder, value):
    """The script with every number argument equal to `placeholder` (a float
    written in the source, Lens Speed's 7101.5f) made `value`. Raises if the
    script has none: an installer must not believe it changed something."""
    head, (_f, _j, _i, args, strings) = tables(raw)
    args = bytearray(args)
    want = struct.pack("<f", placeholder)
    changed = 0
    for n in range(len(args) // 8):
        kind = struct.unpack_from("<I", args, n * 8)[0]
        if kind not in (STRING, INT, HASH) and \
                bytes(args[n * 8 + 4:n * 8 + 8]) == want:
            struct.pack_into("<f", args, n * 8 + 4, value)
            changed += 1
    if not changed:
        raise ValueError(f"no {placeholder} in this script")
    return _rebuild(raw, head, args, strings)


HASH = 2        # an argument written 0x...h in the source


def hashes_of(raw):
    """Every 0x...h argument of the script."""
    _head, (_f, _j, _i, args, _s) = tables(raw)
    return {struct.unpack_from("<II", args, n * 8)[1]
            for n in range(len(args) // 8)
            if struct.unpack_from("<II", args, n * 8)[0] == HASH}


def _rebuild(raw, head, args, strings):
    """The argument and string tables written again (literal LZ10), the
    tables before them kept byte for byte."""
    arg_at = head[6] << 2
    out = bytearray(raw[:arg_at])
    out += _pad4(_lz10_literal(bytes(args)))
    string_at = len(out)
    out += _pad4(_lz10_literal(bytes(strings)))
    struct.pack_into("<H", out, 4 + 9 * 2, string_at >> 2)
    return bytes(out)
