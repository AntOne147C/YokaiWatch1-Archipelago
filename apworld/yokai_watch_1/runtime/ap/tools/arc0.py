"""Reader for Level-5 ARC0 archives (Yo-kai Watch .fa files).

Layout, recovered from yw1_a.fa:

    +0x00 u32  "ARC0"
    +0x04 u32  offset of directory entry table  (L5CC, 20 bytes per entry)
    +0x08 u32  offset of directory hash table   (L5CC, u32 per entry)
    +0x0c u32  offset of file entry table       (L5CC, 16 bytes per entry)
    +0x10 u32  offset of name table             (L5CC, NUL-separated strings)
    +0x14 u32  offset of file data              (raw)
    +0x18 u16  directory count
    +0x1a u16  directory hash count
    +0x1c u32  file count

Tables are wrapped in a Level-5 Compressed Container: a u32 whose low 3 bits
select the method and whose upper 29 bits give the decompressed size.
"""

import struct
import zlib

NONE, LZ10, HUFF4, HUFF8, RLE, ZLIB = range(6)


def _lz10(data, out_size):
    out = bytearray()
    pos = 0
    while len(out) < out_size:
        flags = data[pos]
        pos += 1
        for _ in range(8):
            if len(out) >= out_size:
                break
            if flags & 0x80:
                b1, b2 = data[pos], data[pos + 1]
                pos += 2
                length = (b1 >> 4) + 3
                disp = (((b1 & 0xF) << 8) | b2) + 1
                for _ in range(length):
                    out.append(out[-disp])
            else:
                out.append(data[pos])
                pos += 1
            flags = (flags << 1) & 0xFF
    return bytes(out[:out_size])


def _huffman(data, out_size, num_bits):
    # Offsets are relative to the start of the tree table, size byte included:
    # the child formula masks off bit 0, so that parity must be preserved.
    tree_len = (data[0] + 1) * 2
    tree = data[:tree_len]
    pos = tree_len
    out = bytearray()
    nibbles = []
    node_offset = 1
    node = tree[1]
    while len(out) < out_size:
        word = struct.unpack_from("<I", data, pos)[0]
        pos += 4
        for shift in range(31, -1, -1):
            bit = (word >> shift) & 1
            child = (node_offset & ~1) + (node & 0x3F) * 2 + 2 + bit
            is_leaf = node & (0x80 >> bit)
            node_offset, node = child, tree[child]
            if is_leaf:
                if num_bits == 8:
                    out.append(node)
                else:
                    nibbles.append(node & 0xF)
                    if len(nibbles) == 2:
                        out.append(nibbles[1] << 4 | nibbles[0])
                        nibbles.clear()
                node_offset, node = 1, tree[1]
                if len(out) >= out_size:
                    break
    return bytes(out[:out_size])


def _rle(data, out_size):
    out = bytearray()
    pos = 0
    while len(out) < out_size:
        flag = data[pos]
        pos += 1
        if flag & 0x80:
            count = (flag & 0x7F) + 3
            out += bytes([data[pos]]) * count
            pos += 1
        else:
            count = flag + 1
            out += data[pos:pos + count]
            pos += count
    return bytes(out[:out_size])


def l5cc_decompress(data):
    """Unwrap a Level-5 Compressed Container."""
    (head,) = struct.unpack_from("<I", data, 0)
    method, size = head & 7, head >> 3
    body = data[4:]
    if method == NONE:
        return body[:size]
    if method == LZ10:
        return _lz10(body, size)
    if method == HUFF4:
        return _huffman(body, size, 4)
    if method == HUFF8:
        return _huffman(body, size, 8)
    if method == RLE:
        return _rle(body, size)
    if method == ZLIB:
        return zlib.decompress(body)
    raise ValueError(f"invalid L5CC method {method}")


class Arc0:
    def __init__(self, path):
        self.path = path
        with open(path, "rb") as f:
            self.raw = f.read()
        if self.raw[:4] != b"ARC0":
            raise ValueError("not an ARC0 archive")
        (self.dir_table, self.hash_table, self.file_table, self.name_table,
         self.data_offset) = struct.unpack_from("<5I", self.raw, 4)
        self.dir_count, self.hash_count = struct.unpack_from("<2H", self.raw, 0x18)
        (self.file_count,) = struct.unpack_from("<I", self.raw, 0x1C)

    def _table(self, offset):
        return l5cc_decompress(self.raw[offset:])

    def tables(self):
        return {
            "directories": self._table(self.dir_table),
            "hashes": self._table(self.hash_table),
            "files": self._table(self.file_table),
            "names": self._table(self.name_table),
        }

    def paths(self, tables=None):
        """The full path of every file entry, by index ("seq/battle/encount/
        ev11_btl0110.xq"). Needed where two folders hold the same name: the
        Infinite Inferno's battle scripts and their event scripts in
        seq/event/ are both ev11_btl01x0.xq (2026-12-11).

        Directory entry, 20 bytes: crc, first sub-directory, sub-directory
        count, first file index, file count, file-name base, directory-name
        offset - both offsets into the name table, a file's own name offset
        counted from its directory's file-name base.
        """
        tables = tables or self.tables()
        names, dirs = tables["names"], tables["directories"]

        def text(offset):
            return names[offset:names.index(b"\0", offset)].decode(
                "ascii", "replace")

        out = [None] * self.file_count
        for k in range(self.dir_count):
            (_crc, _fd, _dc, first, count, file_base,
             dir_name) = struct.unpack_from("<IhhHhii", dirs, k * 20)
            folder = text(dir_name)
            for i in range(first, first + count):
                name_offset = struct.unpack_from("<I", tables["files"],
                                                 i * 16 + 4)[0]
                out[i] = folder + text(file_base + name_offset)
        return out
