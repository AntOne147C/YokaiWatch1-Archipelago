"""Reader for Level-5 cfg.bin (t2b) configuration tables.

    +0x00 u32  entry count
    +0x04 u32  offset of the string table
    +0x08 u32  unused
    +0x0c u32  unused
    entries follow, then the string table, then a "t2b" footer.

Entry: u32 crc32(key), u8 param count, ceil(count*2/8) bytes of 2-bit type codes
padded with 0xFF so the descriptor is a multiple of 4 bytes, then one u32 per param.
"""

import struct
import zlib

INT, FLOAT, STRING = 1, 2, 3


class Entry:
    __slots__ = ("crc", "key", "types", "values", "offset", "values_offset")

    def __init__(self, crc, types, values, offset=None, values_offset=None):
        self.crc = crc
        self.key = None
        self.types = types
        self.values = values
        self.offset = offset
        self.values_offset = values_offset

    def __repr__(self):
        return f"<{self.key or hex(self.crc)} {self.values}>"


class CfgBin:
    def __init__(self, path, raw=None):
        """A cfg.bin from a file, or from bytes already in hand.

        The installer reads these out of the player's own game archive rather
        than off disk, so there is nothing to open: it passes `raw`.
        """
        if raw is None:
            with open(path, "rb") as f:
                raw = f.read()
        self.raw = raw
        count, self.string_offset = struct.unpack_from("<2I", self.raw, 0)
        self.entries = []
        pos = 0x10
        for _ in range(count):
            (crc,) = struct.unpack_from("<I", self.raw, pos)
            n = self.raw[pos + 4]
            type_bytes = (n * 2 + 7) // 8
            desc = 1 + type_bytes
            desc += (-desc) % 4
            types = []
            for i in range(n):
                byte = self.raw[pos + 5 + i // 4]
                types.append((byte >> ((i % 4) * 2)) & 3)
            raw_values = struct.unpack_from(f"<{n}I", self.raw, pos + 4 + desc)
            values = []
            for kind, value in zip(types, raw_values):
                if kind == FLOAT:
                    values.append(struct.unpack("<f", struct.pack("<I", value))[0])
                else:
                    values.append(value)
            self.entries.append(Entry(crc, types, values, pos, pos + 4 + desc))
            pos += 4 + desc + n * 4

        self.strings = self._read_strings()
        by_crc = {zlib.crc32(s.encode()): s for s in self.strings}
        for entry in self.entries:
            entry.key = by_crc.get(entry.crc)

    def _read_strings(self):
        blob = self.raw[self.string_offset:]
        end = blob.find(b"\x01t2b")
        if end != -1:
            blob = blob[:end]
        out = []
        for raw in blob.split(b"\0"):
            raw = raw.strip(b"\xff")
            if raw and all(32 <= c < 127 for c in raw):
                out.append(raw.decode("ascii"))
        return out

    def string_map(self, base=None):
        """offset -> string, for tables whose entries store string offsets."""
        blob = self.raw[self.string_offset if base is None else base:]
        end = blob.find(b"\x01t2b")
        if end != -1:
            blob = blob[:end]
        out = {}
        pos = 0
        for raw in blob.split(b"\0"):
            out[pos] = raw.decode("utf-8", "replace")
            pos += len(raw) + 1
        return out

    def by_key(self, key):
        return [e for e in self.entries if e.key == key]

    def keys(self):
        seen = {}
        for e in self.entries:
            name = e.key or hex(e.crc)
            seen[name] = seen.get(name, 0) + 1
        return seen
