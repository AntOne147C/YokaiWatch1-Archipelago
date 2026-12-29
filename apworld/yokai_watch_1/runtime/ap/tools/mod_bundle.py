"""The mod as DIFFERENCES against the player's own game, never as game data.

A .apyw1 has to reach someone else's machine, so it cannot carry the game's
files. What it carries is, for each archive member the mod replaces, a bsdiff4
delta from that member as the game ships it to that member as the mod wants it.
Applied to anything else the result would be rubbish, so every delta is kept
with the sha256 of what it expects and of what it must produce, and both are
checked - a patch that cannot prove it rebuilt the right bytes is refused.

The whole set is seed-independent: the gates, the sentinel chests, the texts
and the recompiled scripts are the same for every seed. What a seed decides is
which Yo-kai stand where, and that is not in here - it travels as four numbers
in the patch and is applied to the player's own vanilla tables, which they
have and we do not.

    mod_bundle.py                 build the bundle from the staged mod
    mod_bundle.py --check         rebuild from the bundle and compare

The bundle lands in research/mod_bundle: index.json, then one .bsdiff4 a file.
"""

import argparse
import hashlib
import json
import os
import struct
import sys
import time
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arc0 import Arc0  # noqa: E402
from mod_files import replacement_files  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
# The game's own archive, to diff against: beside the project by default.
SOURCE = os.environ.get("YW1_GAME_ARCHIVE") or os.path.join(
    ROOT, "..", "0004000000167700", "yw1_a.fa")
OUT = os.path.join(ROOT, "research", "mod_bundle")
INDEX = "index.json"
FORMAT = 1


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


class Archive:
    """An ARC0 read by member name, without holding every member at once."""

    def __init__(self, path):
        self.arc = Arc0(path)
        tables = self.arc.tables()
        by_crc = {}
        for raw in tables["names"].split(b"\0"):
            if raw:
                by_crc.setdefault(zlib.crc32(raw),
                                  raw.decode("ascii", "replace"))
        self.where = {}
        # by full path too: a name can stand in two folders (arc0.paths)
        self.at_path = {}
        paths = self.arc.paths(tables)
        for i in range(self.arc.file_count):
            crc, _name, offset, size = struct.unpack_from(
                "<4I", tables["files"], i * 16)
            name = by_crc.get(crc)
            if name:
                self.where[name] = (offset, size)
            if paths[i]:
                self.at_path[paths[i]] = (offset, size)

    def read(self, name):
        """A member by name, or by its full path when the name has a '/'."""
        offset, size = (self.at_path if "/" in name else self.where)[name]
        start = self.arc.data_offset + offset
        return self.arc.raw[start:start + size]


def build(source, out, report=print):
    """Diff every replaced member against the game's own copy of it."""
    import bsdiff4

    modded = replacement_files(report=report)
    # A staged shuffle would be baked into the diffs, and every seed built
    # from this bundle would then get THAT seed's Yo-kai whatever its own
    # patch says - silently, since nothing downstream can tell.
    staged = os.path.join(ROOT, "research", "mod_build", "yokai_shuffle.json")
    if os.path.exists(staged):
        raise SystemExit(
            "a Yo-kai shuffle is pending in research/mod_build.\n"
            "The bundle must not depend on the seed - the .apyw1 carries\n"
            "the shuffle. Take it out first:\n"
            "    randomise_yokai.py --mode 1 --write")
    archive = Archive(source)
    missing = sorted(set(modded) - set(archive.where))
    if missing:
        raise SystemExit(f"these files do not exist in the archive: "
                         f"{missing}")

    os.makedirs(out, exist_ok=True)
    for stale in os.listdir(out):
        os.remove(os.path.join(out, stale))

    index = {"format": FORMAT, "built": time.strftime("%Y-%m-%d %H:%M"),
             "source": os.path.basename(source), "files": {}}
    total = 0
    unchanged = []
    import cfgbin_edit
    relaid = 0
    for name in sorted(modded):
        vanilla, new = archive.read(name), modded[name]
        # every cfg.bin with its key table where the game reads it (older
        # trigger edits left it inside the strings, 2026-12-18)
        if name.endswith(".cfg.bin"):
            fixed = cfgbin_edit.canonical(new)
            relaid += fixed != new
            new = fixed
        if vanilla == new:
            # A base-mod file that happens to match the game, or a table we
            # staged and then reverted. Carrying it would say the mod changes
            # something it does not.
            unchanged.append(name)
            continue
        delta = bsdiff4.diff(vanilla, new)
        with open(os.path.join(out, name + ".bsdiff4"), "wb") as f:
            f.write(delta)
        index["files"][name] = {"base": digest(vanilla), "result": digest(new),
                                "size": len(new), "delta": len(delta)}
        total += len(delta)
    with open(os.path.join(out, INDEX), "w", encoding="utf-8") as f:
        json.dump(index, f, indent=1, sort_keys=True)

    report(f"{len(index['files'])} diff(s), {total / 1024:.0f} KiB in all"
           f"{f', {relaid} cfg.bin key table(s) put back' if relaid else ''}")
    build_cutscenes(archive, out, report=report)
    build_boss_scripts(archive, out, report=report)
    if unchanged:
        report(f"{len(unchanged)} file(s) identical to the game, skipped: "
               f"{', '.join(unchanged[:4])}"
               f"{' ...' if len(unchanged) > 4 else ''}")
    return index


# Skip Cutscenes (ANT, 2026-12-07; make_cutscene_skip.py): the emptied event
# scripts are a second, optional set beside the mod - their own index, the
# same kind of deltas. Not in index.json, so the mod alone never carries
# them; the patch takes the categories its YAML chose and the installer
# puts those in.
CUT_BUILD = os.path.join(ROOT, "research", "cutscene_build")
CUT_MANIFEST = os.path.join(ROOT, "research", "cutscene_skip.json")
CUT_INDEX = "cutscenes.json"


def build_cutscenes(archive, out, report=print):
    import bsdiff4

    if not os.path.isdir(CUT_BUILD):
        report("no research/cutscene_build: no Skip Cutscenes set "
               "(make_cutscene_skip.py)")
        return None
    with open(CUT_MANIFEST, encoding="utf-8") as f:
        manifest = json.load(f)
    index = {"format": FORMAT, "files": {}}
    total = 0
    for name in sorted(os.listdir(CUT_BUILD)):
        row = manifest["skipped"].get(name)
        if row is None:
            raise SystemExit(f"{name} is built but not in {CUT_MANIFEST}")
        vanilla = archive.read(name)
        with open(os.path.join(CUT_BUILD, name), "rb") as f:
            new = f.read()
        delta = bsdiff4.diff(vanilla, new)
        with open(os.path.join(out, name + ".bsdiff4"), "wb") as f:
            f.write(delta)
        index["files"][name] = {"base": digest(vanilla), "result": digest(new),
                                "size": len(new), "delta": len(delta),
                                "category": row["category"]}
        total += len(delta)
    with open(os.path.join(out, CUT_INDEX), "w", encoding="utf-8") as f:
        json.dump(index, f, indent=1, sort_keys=True)
    report(f"Skip Cutscenes: {len(index['files'])} event(s), "
           f"{total / 1024:.0f} KiB")
    return index


def read_cutscenes(bundle):
    """The cutscene index and its deltas, from a folder or an open zipfile;
    (None, None) when there is no such set (a patch without the option)."""
    if hasattr(bundle, "read"):
        names = {n.rsplit("/", 1)[-1]: n for n in bundle.namelist()}
        if CUT_INDEX not in names:
            return None, None
        index = json.loads(bundle.read(names[CUT_INDEX]))
        return index, lambda name: bundle.read(names[name + ".bsdiff4"])
    path = os.path.join(bundle, CUT_INDEX)
    if not os.path.exists(path):
        return None, None
    with open(path, encoding="utf-8") as f:
        index = json.load(f)

    def delta(name):
        with open(os.path.join(bundle, name + ".bsdiff4"), "rb") as f:
            return f.read()

    return index, delta


def apply_cutscenes(source, bundle, categories, report=print):
    """The emptied event scripts of the chosen categories, rebuilt from the
    player's own game and checked both ends, as apply() does."""
    import bsdiff4

    index, delta = read_cutscenes(bundle)
    if not categories or index is None:
        return {}
    archive = source if isinstance(source, Archive) else Archive(source)
    out, wrong = {}, []
    for name, want in sorted(index["files"].items()):
        if want["category"] not in categories:
            continue
        vanilla = archive.read(name)
        if digest(vanilla) != want["base"]:
            wrong.append(f"{name}: the game copy does not match")
            continue
        new = bsdiff4.patch(vanilla, delta(name))
        if digest(new) != want["result"]:
            wrong.append(f"{name}: the result does not match")
            continue
        out[name] = new
    if wrong:
        for line in wrong[:8]:
            report(f"  {line}")
        raise SystemExit(f"{len(wrong)} cutscene(s) could not be rebuilt")
    report(f"  Skip Cutscenes ({', '.join(sorted(categories))}): "
           f"{len(out)} event(s) emptied")
    return out


# Boss Randomization (ANT, 2026-12-11; make_boss_rando.py): the compiled
# battle scripts a shuffle may need that the game does not have - the second
# Slimamander fight copying another boss, and the empty script for a fight
# Dr. Maddiman takes. Deltas against a base-game script (BOSS_BASES), under
# their own index; the installer writes the result under the fight's name.
BOSS_BUILD = os.path.join(ROOT, "research", "boss_build")
BOSS_INDEX = "boss_scripts.json"
BOSS_BASES = {"stub.xq": "seq/battle/encount/ev05_btl0010.xq"}
BOSS_VARIANT_BASE = "seq/battle/encount/ev11_btl0030.xq"


def build_boss_scripts(archive, out, report=print):
    import bsdiff4

    if not os.path.isdir(BOSS_BUILD):
        report("no research/boss_build: no Boss Randomization scripts "
               "(make_boss_rando.py)")
        return None
    index = {"format": FORMAT, "files": {}}
    for name in sorted(os.listdir(BOSS_BUILD)):
        base_name = BOSS_BASES.get(name, BOSS_VARIANT_BASE)
        vanilla = archive.read(base_name)
        with open(os.path.join(BOSS_BUILD, name), "rb") as f:
            new = f.read()
        delta = bsdiff4.diff(vanilla, new)
        with open(os.path.join(out, name + ".bsdiff4"), "wb") as f:
            f.write(delta)
        index["files"][name] = {"base_name": base_name,
                                "base": digest(vanilla),
                                "result": digest(new), "size": len(new),
                                "delta": len(delta)}
    with open(os.path.join(out, BOSS_INDEX), "w", encoding="utf-8") as f:
        json.dump(index, f, indent=1, sort_keys=True)
    report(f"Boss Randomization: {len(index['files'])} script(s)")
    return index


def boss_scripts(source, bundle):
    """{built name: bytes} rebuilt from the player's game, checked both
    ends; {} when the patch carries none."""
    import bsdiff4

    if hasattr(bundle, "read"):
        names = {n.rsplit("/", 1)[-1]: n for n in bundle.namelist()}
        if BOSS_INDEX not in names:
            return {}
        index = json.loads(bundle.read(names[BOSS_INDEX]))

        def delta(name):
            return bundle.read(names[name + ".bsdiff4"])
    else:
        path = os.path.join(bundle, BOSS_INDEX)
        if not os.path.exists(path):
            return {}
        with open(path, encoding="utf-8") as f:
            index = json.load(f)

        def delta(name):
            with open(os.path.join(bundle, name + ".bsdiff4"), "rb") as f:
                return f.read()
    archive = source if isinstance(source, Archive) else Archive(source)
    out = {}
    for name, want in sorted(index["files"].items()):
        vanilla = archive.read(want["base_name"])
        if digest(vanilla) != want["base"]:
            raise SystemExit(f"{want['base_name']}: the game copy does not "
                             f"match (Boss Randomization)")
        new = bsdiff4.patch(vanilla, delta(name))
        if digest(new) != want["result"]:
            raise SystemExit(f"{name}: the rebuilt script does not match")
        out[name] = new
    return out


def read_bundle(bundle):
    """The index and the deltas, from a folder or from an open zipfile."""
    if hasattr(bundle, "read"):           # a zipfile, as inside a .apyw1
        inside = {n.rsplit("/", 1)[-1]: n for n in bundle.namelist()
                  if n.endswith(".bsdiff4")}
        index = json.loads(bundle.read(
            [n for n in bundle.namelist()
             if n.rsplit("/", 1)[-1] == INDEX][0]))
        return index, lambda name: bundle.read(inside[name + ".bsdiff4"])
    with open(os.path.join(bundle, INDEX), encoding="utf-8") as f:
        index = json.load(f)

    def delta(name):
        with open(os.path.join(bundle, name + ".bsdiff4"), "rb") as f:
            return f.read()

    return index, delta


SENTINEL, SENTINEL_STAND_IN = 0xAC952579, 0x345E1EF4   # Dancing Star, Black Syrup


def scrub_tbox(blob, name=None):
    """A chest table AS THE BASE GAME HAS IT, minus the reporting sentinel.

    For Chest Sanity off. The mod repurposes the Dancing Star as the item
    whose quantity is a location id, and five base-game chests hold one
    (Hidden Side Street, the Old Mansion attic, the construction site, the
    hospital, Yo-kai World): opened in a vanilla table, each would report a
    check that is not theirs. patch_chests.py swaps every stray sentinel for
    a Black Syrup; this does the same to the vanilla table and nothing else.
    """
    import struct
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from cfgbin import CfgBin
    data = bytearray(blob)
    cfg = CfgBin(None, bytes(blob))
    more = cfg.by_key("ITABLE_DATA_MORE")
    for row in more:
        if row.values[0] == SENTINEL:
            struct.pack_into("<I", data, row.values_offset, SENTINEL_STAND_IN)
    # Quest items lying on the ground. Every sparkle that is a check hands
    # over the coin x its code, whatever Chest Sanity says: the Noko Hunt! and
    # Beach Cleanup ones (their location's own id; the trigger script beside
    # them no longer grants anything, rewrite_ids.py) and the checks of their
    # own (Cracked Plate, Time Capsule...: a code from 193).
    for key, first, ground in _ground_rows(cfg, name):
        code = ground_code(ground)
        struct.pack_into("<2I", data, more[first].values_offset,
                         *((SENTINEL, code) if code else (SENTINEL_STAND_IN, 1)))
    return bytes(data)


GROUND = os.path.join(ROOT, "research", "ground_quest_items.json")


def ground_code(g):
    """The quantity a ground sparkle's coin carries, or None.

    ANT, 2026-12-06: the Noko and Beach Cleanup sparkles gave a Black Syrup
    "au lieu des Archipelago Items du rang correspondant". The check went out
    through the trigger script's silent grant; what the player saw was the
    loot. So the loot is the check now, under the location's own id (< 256,
    and a script code already, so no quest takes it)."""
    return g.get("code") or g.get("location")


def ground_id(g):
    """The location a ground sparkle reports, for its class."""
    return g.get("id") or g.get("location")


def _ground_rows(cfg, name):
    """(loot key, first loot row, ground entry) for each sparkle of
    ground_quest_items.json in the tbox table `name` (<map>_tbox.cfg.bin),
    matched on the map, the loot key AND the item the base game or the mod
    puts there. The map matters: a loot key may be itable_NNN, which every
    map has (the Payn Oil's is itable_002)."""
    if not name or not os.path.isfile(GROUND):
        return []
    map_name = os.path.basename(name).split("_tbox")[0]
    with open(GROUND, encoding="utf-8") as f:
        ground = {int(g["loot_key"], 16): g for g in json.load(f)
                  if g["map"] == map_name}
    more = cfg.by_key("ITABLE_DATA_MORE")
    out = []
    for entry in cfg.by_key("ITABLE_DATA"):
        key, first, count = entry.values[0], entry.values[1], entry.values[2]
        g = ground.get(key)
        if g is None or count != 1:
            continue
        item = more[first].values[0]
        if item == int(g["item"], 16) or item in (SENTINEL, SENTINEL_STAND_IN):
            out.append((key, first, g))
    return out


# Monkey Circlet Shop (ANT, 2026-12-06): a second slot at the Black Syrup
# Shop (shpN019, "Troc Safari"), always the Monkey Circlet - the equipment
# that stops a Yo-kai evolving ("Won't let Yo-kai evolve.") - sold like any
# line, outside Archipelago. A shop line is [line id, item, price, 0...]; its
# id is the CRC32 of "<shop>_<nn>" like the game's own, and an unlimited line
# has no flag (only buy-once lines are in flag_config). The table's BEGIN row
# holds the line count.
CIRCLET_SHOP = "shop_shpN019.cfg.bin"
MONKEY_CIRCLET = 0xAF92B7B8
CIRCLET_PRICE = 1000


def add_shop_line(blob, line_name, item, price):
    """A shop table with one more line at the end, or as it was if a line of
    that id is there already (an install run twice)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from cfgbin import CfgBin
    from cfgbin_edit import encode_entry, insert
    key = "SHOP_CONFIG_INFO"
    table = CfgBin(None, bytes(blob))
    rows, begin, end = (table.by_key(key), table.by_key(key + "_BEGIN"),
                        table.by_key(key + "_END"))
    if not rows or not begin or not end:
        raise SystemExit("shop table: not the shape expected")
    line_id = zlib.crc32(line_name.encode())
    if any(r.values[0] == line_id for r in rows):
        return bytes(blob)
    values = [line_id, item, price] + [0] * (len(rows[0].values) - 3)
    row = encode_entry(zlib.crc32(key.encode()), [1] * len(values), values)
    return insert(bytes(blob), [(end[0].offset, row, 1)],
                  counters=[(begin[0].values_offset + 4, len(rows) + 1)])


def add_monkey_circlet(blob):
    """The Black Syrup Shop with its Monkey Circlet line."""
    return add_shop_line(blob, "shpN019_02", MONKEY_CIRCLET, CIRCLET_PRICE)


# ANT, 2026-12-17: the Monkey Circlet's slot sells the Getaway Plush now
# (the battle escape item), always, outside Archipelago - the Circlet's job
# went to "Stop asking?" in v0.5.2. Same line, at the Plush's own price in
# item_config (field 11: 500, $5.00). A patch made before v0.5.2 that says
# monkey_circlet_shop keeps its Circlet (install.py).
GETAWAY_PLUSH = 0x166FFC45
PLUSH_PRICE = 500


def add_getaway_plush(blob):
    """The Black Syrup Shop with its Getaway Plush line."""
    return add_shop_line(blob, "shpN019_02", GETAWAY_PLUSH, PLUSH_PRICE)


# Food Shop (ANT, 2026-12-26): Jungle Hunter's other counter, the trading
# one, sells every food of the game at its base-game price instead of its
# bug trades ("change complètement le type du shop").
#
# A shopkeeper opens its shop from a talk choice: the choice's expression
# in the map's npc_talk (TALK_SELECT, base64) sets three values the shop
# menu reads when it starts (code 0x384380): 0xC99C90E8 the mode (0 buy, 1
# sell), 0xADBA2641 the shop's number, 0xDEDC17BC its kind (0 shop, 1
# trading, 2 vending machine); the table is data/res/shop/shop_shp +
# "NTM"[kind] + %03d number. Jungle Hunter's trading counter (shop001 of
# t101i31) sets number 1, kind 1: shpT001, the bug trades. Its choices are
# made number 19, kind 0 - shpN019, the Black Syrup counter's table, opened
# as a shop - since the archive takes no new file; that table gets the
# foods after its own lines, so both counters sell the same list.
#
# A food is an ITEM_CONSUME row of kind 10 (field 2; 20 for the other
# consumables), its price field 11 (Plum Rice Ball 100, $1.00), listed in
# the game's own order (field 5).
FOOD_TALK = "t101i31_npc_talk_0.03.cfg.bin"
FOOD_SHOP = CIRCLET_SHOP
FOOD_KIND, FOOD_PRICE, FOOD_ORDER = 2, 11, 5
FOOD = 10
SHOP_KEY, KIND_KEY = 0xADBA2641, 0xDEDC17BC
TRADING, BUYING, BLACK_SYRUP_SHOP, JUNGLE_TRADES = 1, 0, 19, 1


def foods(item_config):
    """[(item id, price in cents)] of every food, in the game's order."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from cfgbin import CfgBin
    rows = [r.values for r in CfgBin(None, bytes(item_config))
            .by_key("ITEM_CONSUME") if r.values[FOOD_KIND] == FOOD]
    rows.sort(key=lambda v: v[FOOD_ORDER])
    return [(v[0] & 0xFFFFFFFF, v[FOOD_PRICE]) for v in rows]


def food_shop(blob, item_config):
    """The Black Syrup counter's table with every food after its own lines
    (ids crc32 "shpN019_NN", like the game's own), or as it was if they are
    there already (an install run twice)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from cfgbin import CfgBin
    out = bytes(blob)
    rows = CfgBin(None, out).by_key("SHOP_CONFIG_INFO")
    have = {r.values[1] & 0xFFFFFFFF for r in rows}
    n = len(rows)
    for item, price in foods(item_config):
        if item in have:
            continue
        n += 1
        out = add_shop_line(out, f"shpN019_{n:02}", item, price)
    return out


def shop_settings(expression):
    """[(key, offset of its value)] the expression sets: each is the bytes
    34 <key u32 BE> ... 32 <value u32 BE>, the value after the key."""
    found = []
    for at in range(len(expression) - 5):
        if expression[at] != 0x34:
            continue
        key = struct.unpack_from(">I", expression, at + 1)[0]
        if key in (SHOP_KEY, KIND_KEY, 0xC99C90E8):
            value = expression.find(b"\x32", at + 5)
            if value > 0:
                found.append((key, value + 1))
    return found


def food_counter(blob):
    """Jungle Hunter's talk table with its trading choices opening the Black
    Syrup counter's table as a shop: number 1 kind 1 -> number 19 kind 0,
    each value written in place (same length). As it was if done already."""
    import base64
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from cfgbin import CfgBin
    out = bytearray(blob)
    table = CfgBin(None, bytes(blob))
    changed = 0
    for row in table.by_key("TALK_SELECT"):
        if row.types[-1] != 0:
            continue
        start = table.string_offset + row.values[-1]
        end = out.index(0, start)
        expression = bytearray(base64.b64decode(bytes(out[start:end])))
        sets = dict(shop_settings(expression))
        if SHOP_KEY not in sets or KIND_KEY not in sets:
            continue
        shop = struct.unpack_from(">I", expression, sets[SHOP_KEY])[0]
        kind = struct.unpack_from(">I", expression, sets[KIND_KEY])[0]
        if (shop, kind) != (JUNGLE_TRADES, TRADING):
            continue
        struct.pack_into(">I", expression, sets[SHOP_KEY], BLACK_SYRUP_SHOP)
        struct.pack_into(">I", expression, sets[KIND_KEY], BUYING)
        text = base64.b64encode(bytes(expression))
        if len(text) != end - start:
            raise SystemExit("Food Shop: a talk choice of another length")
        out[start:end] = text
        changed += 1
    return bytes(out), changed


QUEST_CONFIG = "quest_config_0.02.cfg.bin"
ITEM_CONFIG = "item_config_0.05d.cfg.bin"
FIVE_STAR, SPECIAL = 0xCB567D2C, 0x5BE960BD
COIN_OF = {"p": FIVE_STAR, "u": SPECIAL, "f": SENTINEL}


def apply_classes(files, classes, quest_codes, report=print):
    """Show each check's class in the coin it hands over, for this seed.

    `classes` is game id -> "p" (progression) or "u" (useful); anything else
    is filler. ANT, 2026-11-27: Five-Star Coin for progression, Special Coin
    for useful, Dancing Star for the rest. Three tables change here; the
    scripts choose by flags the client sets (rewrite_ids.py).

      chests   a chest's marker is a clone of the Dancing Star: its name,
               icon and description fields are copied from the coin instead,
               so it reads and looks like that coin. Id and stack stay.
      quests   the quest's one reward row: coin x1; the coin is swapped.
      shops    the line's item: the coin of its class.
    """
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from cfgbin import CfgBin
    from make_markers import marker_id
    cls = {int(k): v for k, v in (classes or {}).items()}
    changed = {"chests": 0, "quests": 0, "shops": 0}

    if ITEM_CONFIG in files and cls:
        raw = bytearray(files[ITEM_CONFIG])
        cfg = CfgBin(None, bytes(raw))
        rows = {e.values[0]: e for e in cfg.by_key("ITEM_CONSUME")}
        for game_id, kind in cls.items():
            marker = rows.get(marker_id(game_id))
            if marker is None or kind not in ("p", "u"):
                continue                     # not a chest, or filler
            template = rows[COIN_OF[kind]]
            for field, value in enumerate(template.values):
                if field in (0, 6):          # its own id, its stack of 1
                    continue
                struct.pack_into("<I", raw, marker.values_offset + field * 4,
                                 value & 0xFFFFFFFF)
            changed["chests"] += 1
        files[ITEM_CONFIG] = bytes(raw)

    rewards_path = os.path.join(ROOT, "research", "quest_rewards.json")
    if QUEST_CONFIG in files and os.path.isfile(rewards_path):
        # Each quest's one reward row is the Dancing Star x1 (patch_quests.py);
        # the quest itself reports through its flag (make_death_hook.py), so
        # the row is found by its place in the table, not by a quantity.
        with open(rewards_path, encoding="utf-8") as f:
            by_row = {r["row"]: r["id"] for r in json.load(f)}
        raw = bytearray(files[QUEST_CONFIG])
        rows = CfgBin(None, bytes(raw)).by_key("QUEST_RSLT_ITEM")
        for index, gid in by_row.items():
            row = rows[index]
            if row.values[0] != SENTINEL:
                continue
            kind = cls.get(gid, "f")
            if kind in ("p", "u"):
                struct.pack_into("<I", raw, row.values_offset, COIN_OF[kind])
                changed["quests"] += 1
        files[QUEST_CONFIG] = bytes(raw)

    # The sparkles that are checks (ground_quest_items.json): their loot row
    # is the Dancing Star x the code; the coin follows the class.
    changed["ground"] = 0
    for name in [n for n in files if n.endswith("_tbox.cfg.bin")]:
        raw = bytearray(files[name])
        cfg = CfgBin(None, bytes(raw))
        more = cfg.by_key("ITABLE_DATA_MORE")
        for _key, first, ground in _ground_rows(cfg, name):
            kind = cls.get(ground_id(ground), "f")
            if ground_code(ground) and kind in ("p", "u") \
                    and more[first].values[0] == SENTINEL:
                struct.pack_into("<I", raw, more[first].values_offset,
                                 COIN_OF[kind])
                changed["ground"] += 1
        files[name] = bytes(raw)

    shops_path = os.path.join(ROOT, "research", "shop_locations.json")
    if os.path.isfile(shops_path):
        with open(shops_path, encoding="utf-8") as f:
            lines = json.load(f)
        for line in lines:
            name = f"shop_{line['shop']}.cfg.bin"
            if name not in files:
                continue
            raw = bytearray(files[name])
            entries = CfgBin(None, bytes(raw)).by_key("SHOP_CONFIG_INFO")
            entry = entries[line["index"]]
            if f"{entry.values[0]:#010x}" != line["line_id"] \
                    or entry.values[1] != SPECIAL:
                continue
            kind = cls.get(line["id"], "f")
            if kind != "u":
                struct.pack_into("<I", raw, entry.values_offset + 4,
                                 COIN_OF[kind])
                changed["shops"] += 1
            files[name] = bytes(raw)
    report(f"  check classes: {changed['chests']} chest(s), "
           f"{changed['quests']} quest(s), {changed['shops']} shop "
           f"line(s), {changed['ground']} ground item(s) changed coin")
    return files


def scrub_quests(blob):
    """The game's quest rewards with the sentinel swapped out.

    "The Invisible Girl" hands over two Dancing Stars on the "Quest completed"
    screen in the base game, and the client would read that as location 2.
    """
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from cfgbin import CfgBin
    out = bytearray(blob)
    for row in CfgBin(None, blob).by_key("QUEST_RSLT_ITEM"):
        if row.values[0] == SENTINEL:
            struct.pack_into("<I", out, row.values_offset, SENTINEL_STAND_IN)
    # the quests' consumable conditions stay met with Quest Sanity off too:
    # a quest step can hold a check of its own ("Item from Q-...")
    return free_item_conditions(bytes(out))


# No quest waits on a consumable any more, 2026-12-13. ANT: a player who uses
# up (eats, sells, equips away) every copy the multiworld ever sends of what a
# quest asks for is stuck for good - "toutes les quetes qui demandent un item
# non item cle ne demanderont plus rien, on enleve le bloqueur" (Y-Cola to the
# Rescue! the example). What a quest step waits on is QUEST_NECESSARY_CONDITION
# (QUEST_PHASE [3],[4]); type 3 is "hold <count> of <item>", which the map's
# trigger reads through CheckQuestNecessaryCondition and the step's script
# then takes with DeleteItem / DeleteQuestItemEx. Every type-3 row whose item
# is not a key item becomes a story condition already met: type 8, chapter 1
# step 60 - the smallest story gate the game itself uses (the quests' own
# availability rows), behind every save the Archipelago plays (chapter 2 on).
# Same size, so nothing moves. Key items (the Tasty Mushroom, the Soccer
# Ball...) stay asked for: the multiworld sends one and nothing uses it up;
# so do insects and fish, caught again at will (non_key_items). Here rather than in patch_quests.py because the installer applies it too
# (scrub_quests, Quest Sanity off) and only this file ships. The two
# triggers that test a consumable themselves (Battle Beetle's Rhino Beetle,
# Marry Me Someday?'s Fire Ring) are patch_trigger.free_item_tests.
MET_CONDITION = (8, 0, 10060)


def non_key_items():
    """What a quest no longer asks for: everything but the key items and the
    creatures. ANT, 2026-12-13: "pour les quetes qui demandent des insectes,
    tu peux laisser le bloqueur car on peut en avoir a l'infini", then "les
    quetes qui demandent des poissons aussi" - a bug or a fish can always be
    caught again (Bug Net from the start, the Fishing Rod an item the logic
    asks for). ITEM_CREATURE is exactly the insects and the fish."""
    with open(os.path.join(ROOT, "research", "items.json"),
              encoding="utf-8") as f:
        data = json.load(f)
    key = {int(r["id"], 16) for r in data["ITEM_IMPORTANT"]}
    creatures = {int(r["id"], 16) for r in data["ITEM_CREATURE"]}
    return {int(r["id"], 16) for rows in data.values() if isinstance(rows, list)
            for r in rows} - key - creatures


def free_item_conditions(raw):
    """Every "hold N of <consumable>" a QUEST step waits on, met already.

    Quests only (QUEST_CONFIG field 1 == 2): the favors (3) are no check and
    ANT leaves them as the game has them."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from cfgbin import CfgBin
    loose = non_key_items()
    cfg = CfgBin(None, raw)
    phases = [e.values for e in cfg.by_key("QUEST_PHASE")]
    conds = cfg.by_key("QUEST_NECESSARY_CONDITION")
    out = bytearray(raw)
    for quest in cfg.by_key("QUEST_CONFIG"):
        q = quest.values
        if q[1] != 2:
            continue
        for p in phases[q[6]:q[6] + q[7]]:
            for row in conds[p[3]:p[3] + p[4]]:
                if row.values[0] == 3 and row.values[1] in loose:
                    struct.pack_into("<3I", out, row.values_offset,
                                     *MET_CONDITION)
    return bytes(out)


def vanilla_places(files, archive, chests=False, shops=False, quests=False,
                   report=print):
    """Chest / Shop / Quest Sanity off: put those tables back as the game has
    them. The modded members are dropped from `files` (so the game's own
    copy is used) - the chests' and the quests' scrubbed of the sentinel."""
    put_back = 0
    for name in list(files):
        if chests and "_tbox" in name:
            files[name] = scrub_tbox(archive.read(name), name)
            put_back += 1
        elif shops and name.startswith("shop_shpN"):
            del files[name]
            put_back += 1
        elif quests and name == QUEST_CONFIG:
            files[name] = scrub_quests(archive.read(name))
            put_back += 1
    report(f"  chests {'vanilla' if chests else 'randomised'}, shops "
           f"{'vanilla' if shops else 'randomised'}, quests "
           f"{'vanilla' if quests else 'randomised'} ({put_back} table(s) "
           f"put back as the game has them)")
    return files


def apply(source, bundle, report=print):
    """Rebuild the modded members from the player's own game.

    Every member is checked twice: the game's copy must be the one the delta
    was made against, and the result must be the bytes the mod intends. A
    different dump, a different region, a half-written file - all of them show
    up here rather than as a game that crashes an hour in.
    """
    import bsdiff4

    index, delta = read_bundle(bundle)
    if index.get("format") != FORMAT:
        raise SystemExit(f"unknown bundle format {index.get('format')} "
                         f"(expected {FORMAT})")
    archive = Archive(source)
    out, wrong = {}, []
    for name, want in sorted(index["files"].items()):
        if name not in archive.where:
            wrong.append(f"{name}: not in the archive")
            continue
        vanilla = archive.read(name)
        if digest(vanilla) != want["base"]:
            wrong.append(f"{name}: the game copy does not match")
            continue
        new = bsdiff4.patch(vanilla, delta(name))
        if digest(new) != want["result"]:
            wrong.append(f"{name}: the result does not match")
            continue
        out[name] = new
    if wrong:
        for line in wrong[:8]:
            report(f"  {line}")
        raise SystemExit(f"{len(wrong)} file(s) could not be "
                         f"rebuilt - is this really Yo-kai Watch 1 (USA)?")
    report(f"{len(out)} file(s) rebuilt from your copy of the game")
    return out


def main(argv):
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("--source", default=SOURCE, help="the game's yw1_a.fa")
    ask.add_argument("--out", default=OUT)
    ask.add_argument("--check", action="store_true",
                     help="apply the bundle back and compare with the mod")
    args = ask.parse_args(argv)

    if args.check:
        rebuilt = apply(args.source, args.out)
        modded = replacement_files()
        bad = [n for n, blob in rebuilt.items() if modded.get(n) != blob]
        print(f"{len(rebuilt)} reconstruit(s), {len(bad)} different(s) du mod")
        cut_index, _d = read_cutscenes(args.out)
        if cut_index is not None:
            cats = {r["category"] for r in cut_index["files"].values()}
            cuts = apply_cutscenes(args.source, args.out, cats,
                                   report=lambda *_a: None)
            wrong = [n for n, blob in cuts.items()
                     if open(os.path.join(CUT_BUILD, n), "rb").read() != blob]
            print(f"Skip Cutscenes: {len(cuts)} reconstruit(s), "
                  f"{len(wrong)} different(s)")
            bad += wrong
        return 1 if bad else 0

    build(args.source, args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
