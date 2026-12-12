"""Unpack Level-5's XPCK archives (.xa) — the menus' own bundles.

Most of the UI does not sit in loose .xi files: a screen is one .xa holding its
textures, its layout and its animations. Finding a sprite means opening those.

The header is six little-endian shorts of offsets and sizes, all stored as a
quarter of their real value, then one entry per file: a crc32 of the name, and
offsets whose top bits live in a fifth short. The name table is compressed the
same way IMGC's parts are, so imgc.decompress does that work.

  xpck.py <file.xa> <out dir>
"""

import os
import struct
import sys

sys.path.insert(0, os.path.dirname(__file__))
from imgc import decompress  # noqa: E402


def split(low, size, extra):
    """An entry's (offset in the data, length). The last short is two high
    bytes: the offset's (in quarters) below, the size's above. 2026-11-29:
    read as nibbles before, which only held for files under 64 KiB - the
    title's 360 KiB sheet came out the wrong length."""
    return (low | ((extra & 0xFF) << 16)) << 2, size | ((extra >> 8) << 16)


def entries(blob):
    """-> [(name, bytes)] for every file in the archive."""
    if blob[:4] != b"XPCK":
        raise ValueError("not an XPCK archive")
    count = struct.unpack_from("<H", blob, 4)[0] & 0xFFF
    info_at, names_at, data_at, info_size, names_size = [
        struct.unpack_from("<H", blob, off)[0] << 2
        for off in (6, 8, 10, 12, 14)]
    names = decompress(blob[names_at:names_at + names_size])

    out = []
    for i in range(count):
        hashed, name_at, low, size, extra = struct.unpack_from(
            "<IHHHH", blob, info_at + i * 12)
        offset, length = split(low, size, extra)
        end = names.find(b"\0", name_at)
        name = names[name_at:end].decode("ascii", "replace")
        out.append((name or f"{hashed:08x}",
                    blob[data_at + offset:data_at + offset + length]))
    return out


def replace(blob, name, body):
    """The archive with the file `name` holding `body`, everything else the
    same bytes. The data region is laid out again in the original order and
    alignment, so the entries' offsets and sizes are rewritten; the header's
    data size (u32 at 0x10, in quarters) follows."""
    count = struct.unpack_from("<H", blob, 4)[0] & 0xFFF
    info_at, names_at, data_at, info_size, names_size = [
        struct.unpack_from("<H", blob, off)[0] << 2
        for off in (6, 8, 10, 12, 14)]
    names = decompress(blob[names_at:names_at + names_size])
    rows = []
    for i in range(count):
        hashed, name_at, low, size, extra = struct.unpack_from(
            "<IHHHH", blob, info_at + i * 12)
        offset, length = split(low, size, extra)
        end = names.find(b"\0", name_at)
        rows.append([i, names[name_at:end].decode("ascii", "replace"),
                     offset, length])
    if not any(r[1] == name for r in rows):
        raise KeyError(f"{name} is not in the archive")
    out = bytearray(blob[:data_at])
    data = bytearray()
    placed = {}
    for i, entry, offset, length in sorted(rows, key=lambda r: r[2]):
        piece = body if entry == name else \
            blob[data_at + offset:data_at + offset + length]
        key = (offset, length, entry == name)
        if key not in placed:           # two entries may share their bytes
            placed[key] = len(data)
            data += piece
            # Level-5's packer: 1 to 4 zero bytes after every file, up to
            # the next multiple of 4 - an aligned file still gets four.
            data += b"\0" * (4 - len(data) % 4)
        at = placed[key]
        size = len(piece)
        if at >> 2 > 0xFFFFFF or size >> 16 > 0xFF:
            raise ValueError(f"{entry}: offset or size out of range")
        struct.pack_into("<HHH", out, info_at + i * 12 + 6,
                         (at >> 2) & 0xFFFF, size & 0xFFFF,
                         ((at >> 2) >> 16) | ((size >> 16) << 8))
    struct.pack_into("<I", out, 0x10, len(data) >> 2)
    return bytes(out + data)


def unpack(path, out_dir):
    with open(path, "rb") as f:
        blob = f.read()
    os.makedirs(out_dir, exist_ok=True)
    written = []
    for name, body in entries(blob):
        target = os.path.join(out_dir, os.path.basename(name))
        with open(target, "wb") as f:
            f.write(body)
        written.append((name, len(body)))
    return written


if __name__ == "__main__":
    for name, size in unpack(sys.argv[1], sys.argv[2]):
        print(f"  {name:<32} {size}")
