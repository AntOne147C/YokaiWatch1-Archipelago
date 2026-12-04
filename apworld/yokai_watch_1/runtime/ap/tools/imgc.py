"""Decode Level-5's IMGC textures (.xi) to PNG.

The game's own icons are in romfs/data/menu — item icons, watch ranks, the
little pictures the UI draws. A tracker drawn with the game's sprites reads at
a glance; one drawn with three letters in a coloured box does not.

An IMGC file is three parts: a 0x48 header, a tile table, and the pixels. Both
the table and the pixels carry a Level-5 compression header — a u32 whose low
three bits are the method and whose top 29 are the decompressed size — and the
methods are the DS ones: LZ10, the two Huffman widths, RLE.

The pixels are a list of 8x8 tiles with duplicates removed, and the table says
which tile goes where, row by row. Inside a tile the 3DS stores pixels in
Morton order, and for ETC1A4 the four 4x4 blocks are themselves in Morton
order. Unpicking all three is what turns the file back into a picture.

  imgc.py <file.xi> [<out.png>]
  imgc.py --all <dir> <out dir>
"""

import os
import struct
import sys
import zlib


def decompress(data):
    """Level-5's container around the DS compression methods."""
    head = struct.unpack_from("<I", data, 0)[0]
    method, size = head & 7, head >> 3
    body = data[4:]
    if method == 0:
        return body[:size]
    if method == 1:
        return lz10(body, size)
    if method in (2, 3):
        return huffman(body, size, 4 if method == 2 else 8)
    if method == 4:
        return rle(body, size)
    raise ValueError(f"unknown compression method {method}")


def lz10(data, size):
    out = bytearray()
    at = 0
    while len(out) < size and at < len(data):
        flags = data[at]
        at += 1
        for bit in range(8):
            if len(out) >= size:
                break
            if not flags & (0x80 >> bit):
                out.append(data[at])
                at += 1
                continue
            pair = (data[at] << 8) | data[at + 1]
            at += 2
            count = (pair >> 12) + 3
            back = (pair & 0xFFF) + 1
            for _ in range(count):
                out.append(out[-back])
    return bytes(out[:size])


def rle(data, size):
    out = bytearray()
    at = 0
    while len(out) < size and at < len(data):
        flag = data[at]
        at += 1
        if flag & 0x80:
            out += bytes([data[at]]) * ((flag & 0x7F) + 3)
            at += 1
        else:
            run = (flag & 0x7F) + 1
            out += data[at:at + run]
            at += run
    return bytes(out[:size])


def huffman(data, size, bits):
    """The DS Huffman: a byte of tree size, the tree, then 32-bit words."""
    tree_size = (data[0] + 1) * 2
    # The tree keeps its first byte: every jump is computed from an even
    # position, so dropping it shifts the whole table by one and the walk
    # lands on nonsense.
    tree = data[:tree_size]
    stream = data[tree_size:]
    out = bytearray()
    nibbles = []
    node = root = 1            # offsets inside `tree`; 0 holds its size
    at = 0
    while len(out) < size and at + 4 <= len(stream):
        word = struct.unpack_from("<I", stream, at)[0]
        at += 4
        for shift in range(31, -1, -1):
            bit = (word >> shift) & 1
            value = tree[node]
            nxt = ((node & ~1) + (value & 0x3F) * 2 + 2 + bit)
            leaf = value & (0x80 if bit == 0 else 0x40)
            if leaf:
                # In the 4-bit flavour a leaf carries a nibble; the byte it
                # sits in may keep its flag bits, which are not data.
                nibbles.append(tree[nxt] & (0xF if bits == 4 else 0xFF))
                node = root
                if bits == 8:
                    out.append(nibbles.pop())
                elif len(nibbles) == 2:
                    out.append(nibbles[0] | (nibbles[1] << 4))
                    nibbles.clear()
            else:
                node = nxt
            if len(out) >= size:
                break
    return bytes(out[:size])


def morton(i):
    """Where the i-th pixel of an 8x8 tile really sits.

    Z-order with the axes the other way round from the usual 3DS formula: the
    even bits give y, the odd ones x. The two read the same at a glance and
    the difference is unmistakable — swapping them renders a banner as noise.
    """
    x = ((i >> 1) & 1) | ((i >> 2) & 2) | ((i >> 3) & 4)
    y = (i & 1) | ((i >> 1) & 2) | ((i >> 2) & 4)
    return x, y


ETC1_TABLE = [
    (2, 8, -2, -8), (5, 17, -5, -17), (9, 29, -9, -29), (13, 42, -13, -42),
    (18, 60, -18, -60), (24, 80, -24, -80), (33, 106, -33, -106),
    (47, 183, -47, -183),
]


def clamp(v):
    return 0 if v < 0 else (255 if v > 255 else v)


def etc1_block(colour):
    """One 4x4 ETC1 block as {(x, y): (r, g, b)}, in ETC1's own frame.

    ETC1 numbers its pixels down the columns, not across the rows, and splits
    the block in two halves that each carry their own base colour and
    modifier table. `flip` says whether the split is horizontal or vertical,
    `diff` whether the second colour is absolute or an offset from the first.

    The caller is responsible for the frame. These textures store the tile
    transposed, so `etc1a4` turns (x, y) into (y, x) — and that is why it
    matters that this returns ETC1's own frame and not a guess at ours.
    """
    bits = colour & 0xFFFFFFFF
    head = colour >> 32
    flip, diff = bool(head & 1), bool(head & 2)
    t2, t1 = (head >> 2) & 7, (head >> 5) & 7
    if diff:
        r, g, b = (head >> 27) & 0x1F, (head >> 19) & 0x1F, (head >> 11) & 0x1F
        c1 = ((r << 3) | (r >> 2), (g << 3) | (g >> 2), (b << 3) | (b >> 2))
        deltas = [(head >> s) & 7 for s in (24, 16, 8)]
        deltas = [d - 8 if d > 3 else d for d in deltas]
        r2, g2, b2 = r + deltas[0], g + deltas[1], b + deltas[2]
        c2 = ((r2 << 3) | (r2 >> 2), (g2 << 3) | (g2 >> 2),
              (b2 << 3) | (b2 >> 2))
    else:
        # Individual mode packs both colours into the same three bytes: the
        # high nibble of each is the first colour's component, the low nibble
        # the second's. So the two read four bits apart, not twelve.
        c1 = tuple(((head >> s) & 0xF) * 0x11 for s in (28, 20, 12))
        c2 = tuple(((head >> s) & 0xF) * 0x11 for s in (24, 16, 8))

    out = {}
    for i in range(16):
        x, y = i // 4, i % 4
        half = (y >= 2) if flip else (x >= 2)
        base = c2 if half else c1
        table = ETC1_TABLE[t2 if half else t1]
        index = ((bits >> i) & 1) | (((bits >> (i + 16)) & 1) << 1)
        out[(x, y)] = tuple(clamp(c + table[index]) for c in base)
    return out


def etc1a4(data, width, height):
    """ETC1 colour with a 4-bit alpha plane: the 3DS's 8-bits-a-pixel texture.

    Four 4x4 blocks to an 8x8 tile, each 8 bytes of alpha then 8 of colour.
    The colour word is read little-endian, which on the 3DS is exactly ETC1's
    big-endian word, because the eight bytes are stored reversed.

    **The tile is transposed.** The alpha nibbles run across the rows where
    ETC1 runs down the columns, and the four blocks sit in the tile the same
    way round: the first bit of the sub-block number is x, the second is y.
    That was established from the alpha plane alone, which is raw nibbles and
    so cannot be argued with — read it the other way and the silhouette breaks
    into four-pixel steps, read it this way and it is the drawing.

    Transposing the tile transposes ETC1's own frame with it, so `flip` splits
    the block the other way: the half that is ETC1's left is our top. Getting
    that backwards is quiet rather than obvious, because the two base colours
    of a block are usually close — the picture still looks about right — while
    the two modifier TABLES are not, so every pixel gets a wildly wrong amount
    added to a nearly right colour. That is what speckled these icons.

    UNFINISHED: there is a residue. A decode this still leaves rougher than
    the base colours alone, so something in the modifier indices is not yet
    understood. See notes.md.
    """
    pixels = bytearray(width * height * 4)
    at = 0
    for ty in range(0, height, 8):
        for tx in range(0, width, 8):
            for sub in range(4):
                ox, oy = (sub >> 1) * 4, (sub & 1) * 4
                alpha = struct.unpack_from("<Q", data, at)[0]
                block = etc1_block(struct.unpack_from("<Q", data, at + 8)[0])
                at += 16
                for n in range(16):
                    x, y = n % 4, n // 4
                    px, py = tx + ox + x, ty + oy + y
                    if px >= width or py >= height:
                        continue
                    where = (py * width + px) * 4
                    # our (x, y) is ETC1's (y, x)
                    pixels[where:where + 3] = bytes(block[(y, x)])
                    pixels[where + 3] = ((alpha >> (4 * n)) & 0xF) * 0x11
    return pixels


def read(path):
    """-> (width, height, RGBA bytes)"""
    with open(path, "rb") as f:
        return read_bytes(f.read())


def read_bytes(blob):
    """read() for an IMGC already in hand (one taken out of an archive)."""
    if blob[:4] != b"IMGC":
        raise ValueError("not an IMGC file")
    fmt = blob[0x0D]
    per_tile = struct.unpack_from("<H", blob, 0x0E)[0]
    width, height = struct.unpack_from("<2H", blob, 0x10)
    table_size, data_size = struct.unpack_from("<2I", blob, 0x38)
    table = decompress(blob[0x48:0x48 + table_size])
    data = decompress(blob[0x48 + table_size:0x48 + table_size + data_size])

    across = (width + 7) // 8
    down = (height + 7) // 8
    out = bytearray(width * height * 4)

    if fmt == 8:
        # ETC1A4 keeps its own block order, so a whole tile is one unit and
        # the table indexes 64-byte tiles.
        tiles = [data[i:i + per_tile] for i in range(0, len(data), per_tile)]
        for index in range(across * down):
            which = struct.unpack_from("<H", table, index * 2)[0]
            tile = tiles[which] if which < len(tiles) else b"\0" * per_tile
            flat = etc1a4(tile, 8, 8)
            tx, ty = (index % across) * 8, (index // across) * 8
            for y in range(8):
                for x in range(8):
                    if tx + x >= width or ty + y >= height:
                        continue
                    src = (y * 8 + x) * 4
                    dst = ((ty + y) * width + tx + x) * 4
                    out[dst:dst + 4] = flat[src:src + 4]
        return width, height, bytes(out)

    step = 4 if fmt == 32 else 2
    tiles = [data[i:i + per_tile] for i in range(0, len(data), per_tile)]
    for index in range(across * down):
        which = struct.unpack_from("<H", table, index * 2)[0]
        tile = tiles[which] if which < len(tiles) else b"\0" * per_tile
        tx, ty = (index % across) * 8, (index // across) * 8
        for i in range(64):
            x, y = morton(i)
            if tx + x >= width or ty + y >= height:
                continue
            at = i * step
            if fmt == 32:
                a, b, g, r = tile[at], tile[at + 1], tile[at + 2], tile[at + 3]
            else:
                value = struct.unpack_from("<H", tile, at)[0]
                r = ((value >> 12) & 0xF) * 0x11
                g = ((value >> 8) & 0xF) * 0x11
                b = ((value >> 4) & 0xF) * 0x11
                a = (value & 0xF) * 0x11
            dst = ((ty + y) * width + tx + x) * 4
            out[dst:dst + 4] = bytes((r, g, b, a))
    return width, height, bytes(out)


def png(width, height, rgba):
    raw = b"".join(b"\0" + rgba[y * width * 4:(y + 1) * width * 4]
                   for y in range(height))

    def chunk(tag, body):
        block = tag + body
        return (struct.pack(">I", len(body)) + block
                + struct.pack(">I", zlib.crc32(block) & 0xFFFFFFFF))

    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height,
                                         8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9))
            + chunk(b"IEND", b""))


def read_png(path):
    """-> (width, height, RGBA bytes). Enough PNG to read our own files."""
    with open(path, "rb") as f:
        blob = f.read()
    at, idat = 8, b""
    width = height = ctype = 0
    while at < len(blob):
        length = struct.unpack_from(">I", blob, at)[0]
        tag, body = blob[at + 4:at + 8], blob[at + 8:at + 8 + length]
        if tag == b"IHDR":
            width, height, depth, ctype = struct.unpack_from(">IIBB", body, 0)
            if depth != 8 or ctype not in (2, 6):
                raise ValueError("only 8-bit truecolour PNGs")
        elif tag == b"IDAT":
            idat += body
        at += 12 + length
    raw = zlib.decompress(idat)
    channels = 4 if ctype == 6 else 3
    stride = width * channels
    out = bytearray(width * height * 4)
    previous = bytearray(stride)
    at = 0
    for y in range(height):
        kind = raw[at]
        at += 1
        line = bytearray(raw[at:at + stride])
        at += stride
        for x in range(stride):
            left = line[x - channels] if x >= channels else 0
            up = previous[x]
            upleft = previous[x - channels] if x >= channels else 0
            if kind == 1:
                line[x] = (line[x] + left) & 255
            elif kind == 2:
                line[x] = (line[x] + up) & 255
            elif kind == 3:
                line[x] = (line[x] + (left + up) // 2) & 255
            elif kind == 4:
                pa, pb, pc = (abs(up - upleft), abs(left - upleft),
                              abs(left + up - 2 * upleft))
                best = left if (pa <= pb and pa <= pc) else (
                    up if pb <= pc else upleft)
                line[x] = (line[x] + best) & 255
        for x in range(width):
            src = x * channels
            where = (y * width + x) * 4
            out[where:where + 3] = line[src:src + 3]
            out[where + 3] = line[src + 3] if channels == 4 else 255
        previous = line
    return width, height, bytes(out)


def crop_opaque(width, height, rgba, floor=8):
    """Trim the transparent margin, so the drawing fills the icon.

    An icon ripped at its own size usually sits in a box with room around it,
    and scaling that box to the tracker's size scales the empty room with it.
    If there is no transparency at all, there is nothing to trim.
    """
    left, right, top, bottom = width, -1, height, -1
    for y in range(height):
        for x in range(width):
            if rgba[(y * width + x) * 4 + 3] > floor:
                left, right = min(left, x), max(right, x)
                top, bottom = min(top, y), max(bottom, y)
    if right < 0:
        return width, height, rgba
    return crop(width, height, rgba, (left, top, right + 1, bottom + 1))


def crop(width, height, rgba, box):
    x0, y0, x1, y1 = box
    out = bytearray()
    for y in range(y0, y1):
        out += rgba[(y * width + x0) * 4:(y * width + x1) * 4]
    return x1 - x0, y1 - y0, bytes(out)


def despeckle(width, height, rgba, threshold=110):
    """Take the ETC1 speckle off a sprite without softening its drawing.

    ETC1 gives a 4x4 block two colours and a brightness step per pixel, which
    is plenty for a map and not nearly enough for a 64-pixel icon with a dark
    outline: single pixels come out the wrong colour, and the dithered alpha
    leaves a comb along every edge. Both are lone pixels disagreeing with all
    eight of their neighbours, so the median of those neighbours puts them
    back — and a real edge, where several neighbours agree, is left alone.
    """
    out = bytearray(rgba)
    for y in range(height):
        for x in range(width):
            here = (y * width + x) * 4
            around = []
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if dx == 0 and dy == 0:
                        continue
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < width and 0 <= ny < height:
                        around.append((ny * width + nx) * 4)
            if len(around) < 5:
                continue
            median = [sorted(rgba[at + c] for at in around)[len(around) // 2]
                      for c in range(4)]
            if abs(rgba[here + 3] - median[3]) > 100:
                out[here + 3] = median[3]
            if rgba[here + 3] and sum(abs(rgba[here + c] - median[c])
                                      for c in range(3)) > threshold:
                out[here:here + 3] = bytes(median[:3])
    return bytes(out)


def fit(width, height, rgba, side):
    """Scale to fit a square, averaging when shrinking, centred, transparent.

    Averaging matters: ETC1 leaves coloured speckle on a busy 64-pixel icon,
    and a box filter down to tracker size takes most of it out, where picking
    one pixel in four keeps whichever speckle it lands on.
    """
    scale = min(side / width, side / height)
    new_w, new_h = max(1, round(width * scale)), max(1, round(height * scale))
    out = bytearray(side * side * 4)
    left, top = (side - new_w) // 2, (side - new_h) // 2
    for y in range(new_h):
        for x in range(new_w):
            x0, x1 = int(x * width / new_w), max(int(x * width / new_w) + 1,
                                                 int((x + 1) * width / new_w))
            y0, y1 = int(y * height / new_h), max(int(y * height / new_h) + 1,
                                                  int((y + 1) * height / new_h))
            r = g = b = a = n = 0
            for sy in range(y0, min(y1, height)):
                for sx in range(x0, min(x1, width)):
                    at = (sy * width + sx) * 4
                    weight = rgba[at + 3]
                    r += rgba[at] * weight
                    g += rgba[at + 1] * weight
                    b += rgba[at + 2] * weight
                    a += weight
                    n += 1
            where = ((top + y) * side + left + x) * 4
            if a:
                out[where:where + 4] = bytes((r // a, g // a, b // a, a // n))
    return side, side, bytes(out)


# -- Writing (2026-11-29: ANT's own icon for the Archipelago items) ----------
#
# Only RGBA8888 is written - format 0, 32 bits, 256-byte tiles - which is the
# game's most common IMGC flavour (587 of its files, menu backgrounds and
# effects among them), so its loader takes it like any other; it spares an
# ETC1 encoder, whose decoder above still has an unexplained residue. The
# header is the game's own, from an RGBA8888 64x64 file (bg01.xi): only the
# format, depth, tile size, dimensions and the three sizes change. Both parts
# are LZ10, as the game's are.

def lz10_compress(data, tries=32):
    """The DS LZ10, greedy, 4 KiB window, matches of 3..18. Hash chains of
    the last `tries` places a 3-byte prefix was seen, so a 512 KiB atlas
    takes seconds, not minutes."""
    out = bytearray()
    at, n = 0, len(data)
    chains = {}
    while at < n:
        flags_at = len(out)
        out.append(0)
        flags = 0
        for bit in range(8):
            if at >= n:
                break
            best_len = best_back = 0
            limit = min(18, n - at)
            if limit >= 3:
                for i in reversed(chains.get(data[at:at + 3], ())):
                    if at - i > 0x1000:
                        break
                    length = 3
                    while length < limit and data[i + length] == data[at + length]:
                        length += 1
                    if length > best_len:
                        best_len, best_back = length, at - i
                        if length == limit:
                            break
            step = best_len if best_len >= 3 else 1
            for k in range(at, min(at + step, n - 2)):
                chain = chains.setdefault(data[k:k + 3], [])
                chain.append(k)
                if len(chain) > tries:
                    del chain[0]
            if best_len >= 3:
                flags |= 0x80 >> bit
                pair = ((best_len - 3) << 12) | (best_back - 1)
                out += bytes((pair >> 8, pair & 0xFF))
                at += best_len
            else:
                out.append(data[at])
                at += 1
        out[flags_at] = flags
    return bytes(out)


def _etc1_half(pixels, base):
    """Best table for a half: (error, table, [2-bit index per pixel])."""
    best = None
    for t, mods in enumerate(ETC1_TABLE):
        err, picks = 0, []
        for p in pixels:
            choice = min(range(4), key=lambda k: sum(
                (clamp(c + mods[k]) - v) ** 2 for c, v in zip(base, p)))
            err += sum((clamp(c + mods[choice]) - v) ** 2
                       for c, v in zip(base, p))
            picks.append(choice)
        if best is None or err < best[0]:
            best = (err, t, picks)
    return best


def etc1_encode(block):
    """16 (r, g, b) in ETC1's own order (i = X*4 + Y) -> the 64-bit word
    etc1_block reads: both flips, differential when the halves are close
    enough, individual otherwise, each half's best table."""
    best = None
    for flip in (0, 1):
        # etc1_block's split: the second half is Y >= 2 when flipped,
        # X >= 2 otherwise (X = i // 4, Y = i % 4)
        second = [i for i in range(16)
                  if ((i % 4) >= 2 if flip else (i // 4) >= 2)]
        first = [i for i in range(16) if i not in second]
        mean = [tuple(sum(block[i][c] for i in part) / len(part)
                      for c in range(3)) for part in (first, second)]
        q5 = [tuple(min(31, max(0, round(v * 31 / 255))) for v in m)
              for m in mean]
        deltas = [b - a for a, b in zip(q5[0], q5[1])]
        if all(-4 <= d <= 3 for d in deltas):
            diff = 1
            bases = [tuple((v << 3) | (v >> 2) for v in q) for q in q5]
        else:
            diff = 0
            q4 = [tuple(min(15, max(0, round(v * 15 / 255))) for v in m)
                  for m in mean]
            bases = [tuple(v * 0x11 for v in q) for q in q4]
        e1 = _etc1_half([block[i] for i in first], bases[0])
        e2 = _etc1_half([block[i] for i in second], bases[1])
        err = e1[0] + e2[0]
        if best is None or err < best[0]:
            best = (err, flip, diff, q5 if diff else q4, deltas, e1, e2,
                    first, second)
    _err, flip, diff, q, deltas, e1, e2, first, second = best
    head = (e1[1] << 5) | (e2[1] << 2) | (diff << 1) | flip
    if diff:
        for shift, base, d in zip((27, 19, 11), q[0], deltas):
            head |= base << shift
        for shift, d in zip((24, 16, 8), deltas):
            head |= (d & 7) << shift
    else:
        for shift, v in zip((28, 20, 12), q[0]):
            head |= v << shift
        for shift, v in zip((24, 16, 8), q[1]):
            head |= v << shift
    bits = 0
    for part, picks in ((first, e1[2]), (second, e2[2])):
        for i, k in zip(part, picks):
            bits |= (k & 1) << i
            bits |= (k >> 1) << (i + 16)
    return (head << 32) | bits


def etc1a4_tile(rgba8):
    """An 8x8 RGBA tile (row by row, our frame) -> 64 bytes ETC1A4, the
    exact inverse of etc1a4(): four 4x4 blocks, sub-block (sub >> 1, sub & 1)
    across/down, each 8 bytes of alpha (nibble y*4 + x) then the colour
    word, whose ETC1 frame is ours transposed."""
    out = bytearray()
    for sub in range(4):
        ox, oy = (sub >> 1) * 4, (sub & 1) * 4
        alpha = 0
        block = [None] * 16
        for y in range(4):
            for x in range(4):
                at = ((oy + y) * 8 + ox + x) * 4
                r, g, b, a = rgba8[at:at + 4]
                alpha |= (a >> 4) << (4 * (y * 4 + x))
                block[y * 4 + x] = (r, g, b)      # ETC1 (X=y, Y=x): i = y*4+x
        out += struct.pack("<Q", alpha)
        out += struct.pack("<Q", etc1_encode(block))
    return bytes(out)


def patch_etc1a4(blob, left, top, width, height, rgba):
    """Replace the 8x8-aligned rectangle (left, top, width, height) of an
    ETC1A4 IMGC with `rgba`, touching nothing else: the rectangle's tiles are
    encoded and appended, the table pointed at them, both parts re-packed."""
    if blob[:4] != b"IMGC" or blob[0x0D] != 8:
        raise ValueError("not an ETC1A4 IMGC")
    if left % 8 or top % 8 or width % 8 or height % 8:
        raise ValueError("the rectangle must sit on 8x8 tiles")
    full_w = struct.unpack_from("<H", blob, 0x10)[0]
    table_size, data_size = struct.unpack_from("<2I", blob, 0x38)
    table = bytearray(decompress(blob[0x48:0x48 + table_size]))
    data = bytearray(decompress(blob[0x48 + table_size:
                                     0x48 + table_size + data_size]))
    across = (full_w + 7) // 8
    for ty in range(0, height, 8):
        for tx in range(0, width, 8):
            tile = bytearray()
            for y in range(8):
                at = ((ty + y) * width + tx) * 4
                tile += rgba[at:at + 32]
            index = ((top + ty) // 8) * across + (left + tx) // 8
            struct.pack_into("<H", table, index * 2, len(data) // 64)
            data += etc1a4_tile(bytes(tile))
    if len(data) // 64 > 0xFFFF:
        raise ValueError("too many tiles for a 16-bit table")
    packed_table = compress(bytes(table))
    packed_data = compress(bytes(data))
    padded = packed_table + b"\0" * (-len(packed_table) % 4)
    head = bytearray(blob[:0x48])
    struct.pack_into("<3I", head, 0x34, len(packed_table), len(padded),
                     len(packed_data))
    out = bytes(head) + padded + packed_data
    return out + b"\0" * (-len(out) % 4)


def patch_rgba8888(blob, left, top, width, height, rgba):
    """patch_etc1a4 for an RGBA8888 IMGC (the title screen's sheet): the
    rectangle's tiles written in the game's order - Morton, A B G R - and
    appended, the table pointed at them, the header kept but for the sizes."""
    if blob[:4] != b"IMGC" or blob[0x0D] != 32:
        raise ValueError("not an RGBA8888 IMGC")
    if left % 8 or top % 8 or width % 8 or height % 8:
        raise ValueError("the rectangle must sit on 8x8 tiles")
    per_tile = struct.unpack_from("<H", blob, 0x0E)[0]
    full_w = struct.unpack_from("<H", blob, 0x10)[0]
    table_size, data_size = struct.unpack_from("<2I", blob, 0x38)
    table = bytearray(decompress(blob[0x48:0x48 + table_size]))
    data = bytearray(decompress(blob[0x48 + table_size:
                                     0x48 + table_size + data_size]))
    across = (full_w + 7) // 8
    for ty in range(0, height, 8):
        for tx in range(0, width, 8):
            tile = bytearray()
            for i in range(64):
                x, y = morton(i)
                at = ((ty + y) * width + tx + x) * 4
                r, g, b, a = rgba[at:at + 4]
                tile += bytes((a, b, g, r) if a else (0, 0, 0, 0))
            index = ((top + ty) // 8) * across + (left + tx) // 8
            struct.pack_into("<H", table, index * 2, len(data) // per_tile)
            data += tile
    if len(data) // per_tile > 0xFFFF:
        raise ValueError("too many tiles for a 16-bit table")
    packed_table = compress(bytes(table))
    packed_data = compress(bytes(data))
    padded = packed_table + b"\0" * (-len(packed_table) % 4)
    head = bytearray(blob[:0x48])
    struct.pack_into("<3I", head, 0x34, len(packed_table), len(padded),
                     len(packed_data))
    out = bytes(head) + padded + packed_data
    return out + b"\0" * (-len(out) % 4)


def compress(data):
    return struct.pack("<I", (len(data) << 3) | 1) + lz10_compress(data)


def _header_rgba8888():
    head = bytearray(0x48)
    head[0:8] = b"IMGC00\0\0"
    struct.pack_into("<H", head, 0x08, 0x30)
    head[0x0A:0x0E] = bytes((0x00, 0x01, 0x01, 0x20))   # RGBA8888, 32 bits
    struct.pack_into("<3H", head, 0x0E, 0x100, 64, 64)    # tile bytes, w, h
    struct.pack_into("<2I", head, 0x14, 0x30, 0x10030)
    struct.pack_into("<2I", head, 0x1C, 0x48, 3)
    return bytes(head)


HEADER_RGBA8888 = _header_rgba8888()


def write(width, height, rgba):
    """RGBA bytes (row by row) -> an IMGC file in RGBA8888."""
    across, down = (width + 7) // 8, (height + 7) // 8
    tiles, table = [], bytearray()
    seen = {}
    for index in range(across * down):
        tx, ty = (index % across) * 8, (index // across) * 8
        tile = bytearray()
        for i in range(64):
            x, y = morton(i)
            px, py = tx + x, ty + y
            if px < width and py < height:
                at = (py * width + px) * 4
                r, g, b, a = rgba[at:at + 4]
            else:
                r = g = b = a = 0
            if a == 0:
                r = g = b = 0
            tile += bytes((a, b, g, r))
        tile = bytes(tile)
        if tile not in seen:
            seen[tile] = len(tiles)
            tiles.append(tile)
        table += struct.pack("<H", seen[tile])
    packed_table = compress(bytes(table))
    packed_data = compress(b"".join(tiles))
    padded = packed_table + b"\0" * (-len(packed_table) % 4)
    head = bytearray(HEADER_RGBA8888)
    struct.pack_into("<2H", head, 0x10, width, height)
    struct.pack_into("<3I", head, 0x34, len(packed_table), len(padded),
                     len(packed_data))
    blob = bytes(head) + padded + packed_data
    return blob + b"\0" * (-len(blob) % 4)


def convert(source, target):
    width, height, rgba = read(source)
    os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
    with open(target, "wb") as f:
        f.write(png(width, height, rgba))
    return width, height


if __name__ == "__main__":
    if sys.argv[1] == "--all":
        source, target = sys.argv[2], sys.argv[3]
        os.makedirs(target, exist_ok=True)
        done = failed = 0
        for name in sorted(os.listdir(source)):
            if not name.endswith(".xi"):
                continue
            try:
                convert(os.path.join(source, name),
                        os.path.join(target, name[:-3] + ".png"))
                done += 1
            except Exception as exc:                  # noqa: BLE001
                failed += 1
                if failed < 6:
                    print(f"  {name}: {exc}")
        print(f"{done} decoded, {failed} failed -> {target}")
    else:
        out = sys.argv[2] if len(sys.argv) > 2 else sys.argv[1][:-3] + ".png"
        print(*convert(sys.argv[1], out), out)
