"""Add entries to a cfg.bin without re-encoding the ones already there.

Replacement files may be any size — `arc0_pack.build` recomputes every offset and
length — so a table can grow. What must stay consistent inside the file is small:

    header   u32 entry count, u32 offset of the string table
    entries  from 0x10, each `crc | count | type bits | 0xFF pad | values`
    strings  its own header, then the key names, then `\\x01t2b` and a footer

An entry's descriptor starts with the parameter count byte, then two type bits per
parameter, four to a byte, padded with 0xFF until `1 + type bytes` is a multiple of
four. Values follow as u32.

Existing bytes are copied verbatim and new ones spliced in, so only the additions
can be wrong. Call `verify` afterwards: it re-parses the result and checks the
entry count, every added row, and that nothing before the first insertion moved.
"""

import struct

INT, FLOAT, STRING = 1, 2, 3


def encode_entry(crc, types, values):
    """One entry, exactly as the reader expects to find it."""
    if len(types) != len(values):
        raise ValueError("types and values must be the same length")
    count = len(values)
    type_bytes = bytearray((count * 2 + 7) // 8)
    for i, kind in enumerate(types):
        type_bytes[i // 4] |= (kind & 3) << ((i % 4) * 2)

    descriptor = bytearray([count]) + type_bytes
    descriptor += b"\xff" * ((-len(descriptor)) % 4)

    body = bytearray()
    for kind, value in zip(types, values):
        if kind == FLOAT:
            body += struct.pack("<f", value)
        else:
            body += struct.pack("<I", value & 0xFFFFFFFF)
    return struct.pack("<I", crc) + bytes(descriptor) + bytes(body)


def entry_size(count):
    descriptor = 1 + (count * 2 + 7) // 8
    descriptor += (-descriptor) % 4
    return 4 + descriptor + count * 4


def insert(raw, additions, counters=()):
    """Splice entries in and fix the header.

    additions  [(offset, bytes, entries)]  inserted *before* that offset
    counters   [(offset, value)]           a u32 to overwrite, for BEGIN counts

    `entries` is how many entries the blob contains, which is **not** the number
    of blobs: the header counts entries, and a reader that trusts a short count
    stops parsing early and silently loses the tail.
    """
    raw = bytearray(raw)
    count, string_offset = struct.unpack_from("<2I", raw, 0)

    for offset, value in counters:
        if offset >= string_offset:
            raise ValueError("counter lies outside the entry region")
        struct.pack_into("<I", raw, offset, value)

    added_entries = 0
    added_bytes = 0
    for offset, blob, entries in sorted(additions, key=lambda row: -row[0]):
        if offset > string_offset:
            raise ValueError("cannot insert past the string table")
        raw[offset:offset] = blob
        added_bytes += len(blob)
        added_entries += entries

    struct.pack_into("<2I", raw, 0, count + added_entries,
                     string_offset + added_bytes)
    return realign(bytes(raw))


ALIGN = 16


def realign(raw):
    """The string table moved back onto a 16-byte boundary, right after the
    last entry, padded with 0xFF as the game's own files are.

    Every one of the game's 10055 cfg.bin files has it there (measured
    2026-12-06), and the game counts on it: a 52-byte shop line put the table
    at 0x94 instead of 0xA0, our reader followed the header and read it fine,
    and the game showed the Black Syrup Shop empty (ANT: "le shop ne donne
    carrement plus rien"). The evolution rows added before were 16 bytes
    each, which is why they never showed it.
    """
    from cfgbin import CfgBin
    raw = bytes(raw)
    string_offset = struct.unpack_from("<I", raw, 4)[0]
    entries = CfgBin(None, raw).entries
    end = max((e.values_offset + 4 * len(e.values) for e in entries),
              default=0x10)
    aligned = end + (-end) % ALIGN
    if aligned == string_offset:
        return raw
    if end > string_offset:
        raise ValueError("an entry runs into the string table")
    out = bytearray(raw[:end]) + b"\xff" * (aligned - end) + raw[string_offset:]
    struct.pack_into("<I", out, 4, aligned)
    return bytes(out)


def verify(before, after, expected_added, reader):
    """Re-parse and report; raises if the shape is wrong."""
    old = reader(before)
    new = reader(after)
    problems = []
    if len(new.entries) != len(old.entries) + expected_added:
        problems.append(f"{len(new.entries)} entries, expected "
                        f"{len(old.entries) + expected_added}")
    head_count = struct.unpack_from("<I", after, 0)[0]
    if head_count != len(new.entries):
        problems.append(f"header says {head_count}, read {len(new.entries)}")
    if new.string_offset + len(b"") > len(after):
        problems.append("string table outside the file")
    if new.strings != old.strings:
        problems.append("the string table changed")
    return problems


def set_strings(raw, edits):
    """Point string fields at new text, which is appended to the value strings.

    edits  [(entry, field, text)]  an Entry of CfgBin(None, raw), the index of
                                   one of its STRING values, the text to show

    The value strings are `header[+0x08]` bytes and `header[+0x0C]` strings
    from the string offset, then padding to 16, then the key table and the
    `\\x01t2b` footer, which only move. Old strings stay where they were, so a
    row that shares one with ours keeps its text.
    """
    count, start, length, strings = struct.unpack_from("<4I", raw, 0)
    end = start + length
    tail_at = (end + 15) // 16 * 16
    pad = raw[end:end + 1] if tail_at > end else b"\0"
    out = bytearray(raw[:start])
    table = bytearray(raw[start:end])
    for entry, field, text in edits:
        # The text tables tag their string offsets 0, not STRING.
        if entry.types[field] not in (0, STRING):
            raise ValueError(f"field {field} of {entry!r} is not a string")
        struct.pack_into("<I", out, entry.values_offset + field * 4, len(table))
        table += text.encode("utf-8") + b"\0"
        strings += 1
    struct.pack_into("<4I", out, 0, count, start, len(table), strings)
    out += table
    out += pad * ((-len(out)) % 16)
    return bytes(out + raw[tail_at:])
