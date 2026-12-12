"""Rebuild a Level-5 ARC0 archive with some files replaced.

Only the file entry table changes (offsets and sizes), so the directory, hash and
name tables are copied through untouched. Tables are written back as Level-5
Compressed Containers using method 0, uncompressed, which avoids having to
implement the LZ10 and Huffman *compressors* — the reader accepts any method.
"""

import os
import struct
import sys

sys.path.insert(0, os.path.dirname(__file__))
from arc0 import Arc0, l5cc_decompress  # noqa: E402

ALIGN = 4


def container(payload):
    """Wrap a blob as an uncompressed L5CC: size in bits 3-31, method 0."""
    return struct.pack("<I", len(payload) << 3) + payload


def build(source, replacements, destination):
    """replacements maps a file's basename to the bytes that should replace it
    (every file of that name), or a full path with its folder
    ("seq/battle/encount/ev11_btl0110.xq") to replace that one file only:
    two folders can hold the same name (arc0.Arc0.paths)."""
    arc = Arc0(source)
    tables = arc.tables()
    names = tables["names"]
    paths = arc.paths(tables) if any("/" in k for k in replacements) else None

    import zlib
    by_crc = {}
    cursor = 0
    for raw in names.split(b"\0"):
        if raw:
            by_crc.setdefault(zlib.crc32(raw), raw.decode("ascii", "replace"))
        cursor += len(raw) + 1

    entries = []
    for i in range(arc.file_count):
        crc, name_offset, offset, size = struct.unpack_from("<4I", tables["files"], i * 16)
        entries.append([crc, name_offset, offset, size])

    swapped = 0
    used = set()
    payloads = []
    position = 0
    for index, entry in enumerate(entries):
        name = by_crc.get(entry[0])
        path = paths[index] if paths else None
        new = None
        if path and path in replacements:
            new, key = replacements[path], path
        elif name and name in replacements:
            new, key = replacements[name], name
        if new is None:
            data = arc.raw[arc.data_offset + entry[2]:arc.data_offset + entry[2] + entry[3]]
        else:
            data = new
            swapped += 1
            used.add(key)
        entry[2] = position
        entry[3] = len(data)
        payloads.append(data)
        position += len(data)
        padding = (-len(data)) % ALIGN
        if padding:
            payloads.append(b"\0" * padding)
            position += padding

    # Counted by name, not by entry: a basename can stand in two folders
    # (2026-12-11, the Inferno's battle and event scripts), and then one
    # replacement rightly fills two entries.
    missing = set(replacements) - used
    if missing:
        raise SystemExit(f"these replacements matched no file: {sorted(missing)}")

    file_table = b"".join(struct.pack("<4I", *entry) for entry in entries)

    directories = container(tables["directories"])
    hashes = container(tables["hashes"])
    files = container(file_table)
    name_blob = container(names)

    header_size = 0x48
    dir_offset = header_size
    hash_offset = dir_offset + len(directories)
    file_offset = hash_offset + len(hashes)
    name_offset = file_offset + len(files)
    data_offset = name_offset + len(name_blob)
    data_offset += (-data_offset) % 0x10

    header = bytearray(arc.raw[:header_size])
    struct.pack_into("<5I", header, 4, dir_offset, hash_offset, file_offset,
                     name_offset, data_offset)

    with open(destination, "wb") as out:
        out.write(header)
        out.write(directories)
        out.write(hashes)
        out.write(files)
        out.write(name_blob)
        out.write(b"\0" * (data_offset - out.tell()))
        for payload in payloads:
            out.write(payload)

    print(f"{arc.file_count} files, {swapped} replaced -> "
          f"{os.path.normpath(destination)} "
          f"({os.path.getsize(destination) / 1024 / 1024:.1f} MiB)")


if __name__ == "__main__":
    source, destination = sys.argv[1], sys.argv[2]
    replacements = {}
    for pair in sys.argv[3:]:
        name, _, path = pair.partition("=")
        with open(path, "rb") as f:
            replacements[name] = f.read()
    build(source, replacements, destination)
