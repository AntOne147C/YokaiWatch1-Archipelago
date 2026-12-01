"""Which map the player is standing on.

The game keeps the path of the map asset it last loaded in a heap buffer, and
that buffer is what follows the player: two captures taken in Shopper's Row
and in Nocturne Hospital differed at exactly one address out of the 8843 that
hold a map name, and it is this one.

    0x087b5d48  "data/map/t105g00/t105g00p.xc"      in Shopper's Row
    0x087b5d48  "data/map/t105d41/t105d41_01.xi"    in Nocturne Hospital

It is a path buffer, not a dedicated global, so it does not always hold a map
path — a moment later it may hold "1301.xc" or whatever was loaded next. That
is why nothing is believed unless it matches `data/map/<id>/<id>`, and why a
reading that does not match leaves the last known map alone rather than
blanking it. The player cannot leave a map without the game loading another
one, so the last map path seen is the map they are on.

The address is a hint, not a constant. If it stops holding map paths — a
different build, a different allocation — `find` sweeps the heap for the
pattern and takes the map most of the buffers agree on, which was right in
both captures: three buffers said Shopper's Row to one stale hospital, and
all three said hospital afterwards.
"""

import re
from collections import Counter

HINT = 0x087B5D48
HEAP = 0x08000000
HEAP_SIZE = 0x04000000
BLOCK = 0x8000
PATH = re.compile(rb"data/map/(t\d{3}[a-z]\d{2})/\1")


class Where:
    """Follows the player, cheaply, and says when they have moved."""

    def __init__(self, rpc, maps=None):
        self.rpc = rpc
        self.maps = set(maps or ())
        self.address = HINT
        self.map = None

    def _valid(self, name):
        return not self.maps or name in self.maps

    def _at(self, address):
        try:
            blob = self.rpc.read(address, 48)
        except Exception:
            return None
        found = PATH.match(blob)
        if not found:
            return None
        name = found.group(1).decode()
        return name if self._valid(name) else None

    def find(self):
        """Sweep the heap for map path buffers; the majority is the map.

        Expensive — 64 MiB in 32 KiB reads — so it runs only when the hint has
        stopped working, and it remembers what it finds.
        """
        votes = Counter()
        where = {}
        for offset in range(0, HEAP_SIZE, BLOCK):
            try:
                blob = self.rpc.read(HEAP + offset, BLOCK + 64)
            except Exception:
                continue
            for match in PATH.finditer(blob):
                name = match.group(1).decode()
                if not self._valid(name):
                    continue
                votes[name] += 1
                where.setdefault(name, HEAP + offset + match.start())
        if not votes:
            return None
        name, _count = votes.most_common(1)[0]
        self.address = where[name]
        return name

    def poll(self):
        """The map now, or None if it cannot be told. True change only."""
        name = self._at(self.address)
        if name is None:
            name = self.find()
        if name is None or name == self.map:
            return None
        self.map = name
        return name
