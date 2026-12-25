"""Where a Yo-kai lives, as the game says it, once YSpR has moved them (ANT,
2026-12-22).

Two things in the game name a Yo-kai's place, and YSpR leaves both wrong:

  * the Medallium's third page, a world map with a pin and a caption. The
    pin is CHARA_BASE_YOKAI_INFO field 21 (HABITAT_FIELD): the id of a
    WMAP_POS row of map/worldmap_pos_config.cfg.bin - [0] id, [1] index,
    [2],[3] where on the world map, [4] the caption: a system text ("Catfish
    Pond <CG>(Day)</C>", "Trees everywhere", "Tucked Away Lot - trash") or
    the crc32 of a map name (the map's own name). 0 is the "???" row (the
    DictionaryMenu script focuses 0x75C37AF0 then), as the base game has it
    for 65 Yo-kai met nowhere in the wild. Only those 274 rows exist, so a
    place is shown by the closest one - its zone and object, else its
    town's "<object> everywhere", else its map, else "???".
  * the lines of the quests that send the player after a Yo-kai to befriend
    ("We'll find Cutta-nah in the Abandoned Tunnel on Mount Wildwood."):
    LINES, read in every map's npc_text_en. The Timers & More fights (Mr.
    Goodwatch's three Yo-kai a rank) are battles set on their map, not
    wild Yo-kai: left alone, as ANT said.

The apworld picks the place - the first one in logic, as the hints do -
and writes the result in the patch (make_apworld.yokai_places_data); the
installer only writes it (apply). The build (`python yokai_places.py`)
reads the rows and checks the lines into research/yokai_places.json.
"""

import json
import os
import re
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
TABLE = os.path.join(ROOT, "research", "yokai_places.json")
ROMFS = os.path.join(ROOT, "research", "romfs", "data", "res")

WMAP = "worldmap_pos_config.cfg.bin"
BASE = "chara_base_0.04j.cfg.bin"
BASE_KEY = "CHARA_BASE_YOKAI_INFO"
HABITAT_FIELD = 21
UNKNOWN_ROW = 0x75C37AF0          # "???": what 0 shows

# (file, text id, page, Medallium name, role, name as the line spells it)
# "where" says where the Yo-kai is now; "more" went on about the old place
# and becomes LOOK. Read 2026-12-22 out of every npc_text_en naming a quest
# Yo-kai (scratchpad quest_lines.py): the lines that send the player after
# one to befriend. build() checks each still names its Yo-kai.
LINES = [
    # the school pool's fish (Walkappa's medal)
    ("t101g00_npc_text_en.cfg.bin", 0xAC796575, 6, "Walkappa", "where", None),
    ("t101g00_npc_text_en.cfg.bin", 0xF41A7523, 3, "Walkappa", "where", None),
    # Out of Step (the game spells it Enefly here)
    ("t101i25_npc_text_en.cfg.bin", 0x414BAFAA, 0, "Enerfly", "where", "Enefly"),
    ("t101i25_npc_text_en.cfg.bin", 0x60FE9975, 1, "Enerfly", "where", None),
    ("t101i25_npc_text_en.cfg.bin", 0xE32E4D73, 3, "Enerfly", "where", "Enefly"),
    ("t101i25_npc_text_en.cfg.bin", 0xE32E4D73, 4, "Enerfly", "more", None),
    # Nat's Pop-Star Mania
    ("t101i29_npc_text_en.cfg.bin", 0x775B0F18, 1, "D'wanna", "where", None),
    ("t101i29_npc_text_en.cfg.bin", 0x775B0F18, 2, "D'wanna", "more", None),
    ("t101i29_npc_text_en.cfg.bin", 0xEDE1F3B8, 4, "D'wanna", "where", None),
    ("t101i29_npc_text_en.cfg.bin", 0xEDE1F3B8, 5, "D'wanna", "more", None),
    ("t103g00_npc_text_en.cfg.bin", 0xD1D9E232, 1, "D'wanna", "where", None),
    ("t103g00_npc_text_en.cfg.bin", 0xD1D9E232, 2, "D'wanna", "more", None),
    # The Indecisive Man
    ("t103g00_npc_text_en.cfg.bin", 0x328D17C4, 2, "Chansin", "where", None),
    ("t103g00_npc_text_en.cfg.bin", 0x328D17C4, 3, "Chansin", "more", None),
    ("t103g00_npc_text_en.cfg.bin", 0x41544E51, 2, "Chansin", "where", None),
    ("t103g00_npc_text_en.cfg.bin", 0x41544E51, 3, "Chansin", "more", None),
    # Trying to Laugh
    ("t103i27_npc_text_en.cfg.bin", 0xD738FB33, 1, "Heheheel", "where", None),
    ("t103i28_npc_text_en.cfg.bin", 0x6632D07D, 3, "Heheheel", "where", None),
    # Fusion Time!
    ("t103i31_npc_text_en.cfg.bin", 0x26B4B340, 0, "Dulluma", "where", None),
    ("t103i31_npc_text_en.cfg.bin", 0x26B4B340, 1, "Mochismo", "where", None),
    ("t103i31_npc_text_en.cfg.bin", 0x3ED8F1C2, 0, "Dulluma", "where", None),
    ("t103i31_npc_text_en.cfg.bin", 0xCDAFE76D, 0, "Dulluma", "where", None),
    ("t103i31_npc_text_en.cfg.bin", 0xCDAFE76D, 1, "Mochismo", "where", None),
    ("t103i31_npc_text_en.cfg.bin", 0xD7BB54F7, 0, "Mochismo", "where", None),
    # Bird Collection
    ("t103i51_npc_text_en.cfg.bin", 0x0A839AE1, 2, "Snotsolong", "where", None),
    ("t103i51_npc_text_en.cfg.bin", 0x0A839AE1, 3, "Flumpy", "where", None),
    ("t103i51_npc_text_en.cfg.bin", 0x0A839AE1, 4, "Peckpocket", "where", None),
    ("t103i51_npc_text_en.cfg.bin", 0x451CCD4C, 3, "Snotsolong", "where", None),
    ("t103i51_npc_text_en.cfg.bin", 0x451CCD4C, 4, "Flumpy", "where", None),
    ("t103i51_npc_text_en.cfg.bin", 0x451CCD4C, 5, "Peckpocket", "where", None),
    ("t103i51_npc_text_en.cfg.bin", 0x1E695210, 2, "Duchoo", "where", None),
    ("t103i51_npc_text_en.cfg.bin", 0x1E695210, 3, "Rockabelly", "where", None),
    ("t103i51_npc_text_en.cfg.bin", 0xEAFF7DCF, 3, "Duchoo", "where", None),
    ("t103i51_npc_text_en.cfg.bin", 0xEAFF7DCF, 4, "Rockabelly", "where", None),
    # Super Style!
    ("t104g00_npc_text_en.cfg.bin", 0xA7DCA4B7, 2, "Dazzabel", "where", None),
    # Phony Phoning
    ("t104g00_npc_text_en.cfg.bin", 0xF36A3397, 2, "Mochismo", "where", None),
    # Just Say NO
    ("t104i33_npc_text_en.cfg.bin", 0x3A1881DB, 2, "Noway", "where", None),
    ("t104i33_npc_text_en.cfg.bin", 0x56F4EC2A, 2, "Noway", "where", None),
    # Working Hard...ly
    ("t104i51_npc_text_en.cfg.bin", 0x1730765A, 1, "Cutta-nah", "where", None),
    ("t104i51_npc_text_en.cfg.bin", 0x64E92FCF, 3, "Cutta-nah", "where", None),
    # That Meeting Mood
    ("t104i53_npc_text_en.cfg.bin", 0x17E5F3D6, 2, "Happierre", "where", None),
    # The Hot Salesman! (the line says "he")
    ("t106g00_npc_text_en.cfg.bin", 0x2BD846AE, 2, "Casanuva", "where", None),
    ("t106g00_npc_text_en.cfg.bin", 0xE30ED544, 2, "Casanuva", "where", None),
    # Keep the Park Clean!
    ("t106g00_npc_text_en.cfg.bin", 0x8D964AF7, 1, "Blazion", "where", None),
]
LOOK = "Let's go have a look!"
WIDTH = 36                        # characters a dialogue line holds
PAGE_LINES = 2

# a watchmap object (medallium_logic's scene names) -> the word the
# Medallium's captions use for it, and how a line says it
OBJECT_WORD = {
    "trees": "trees", "grass": "bushes", "flower beds": "bushes",
    "bamboo": "bamboo", "cars": "car", "blue vending machines":
    "vending machines", "utility poles": "telephone poles",
    "trash cans": "trash", "cardboard boxes": "trash",
    "gravestones": "tomb", "Tranquility Apartments": "vacant room",
    "the waterway channel": "water", "water spots": "pond",
    "the river": "river", "the beach": "ocean",
}
OBJECT_SAID = {
    "trees": "in the trees", "grass": "in the grass",
    "flower beds": "in the flower beds", "bamboo": "in the bamboo",
    "cars": "under the cars", "blue vending machines":
    "in the vending machines", "utility poles": "on the utility poles",
    "trash cans": "in the trash cans", "cardboard boxes":
    "in the cardboard boxes", "gravestones": "by the gravestones",
    "Tranquility Apartments": "in the empty apartments",
    "the waterway channel": "in the waterway channel",
    "water spots": "in the water", "the river": "in the river",
    "the beach": "on the beach", "wooden decks": "under the wooden decks",
}
# caption words -> OBJECT_WORD's
CAPTION_OBJECT = {
    "trees": "trees", "bushes": "bushes", "vending machines":
    "vending machines", "telephone poles": "telephone poles",
    "trash": "trash", "underneath a car": "car", "under machines":
    "vending machines", "bamboo forest": "bamboo", "tomb": "tomb",
    "vacant room": "vacant room", "water": "water", "river": "river",
    "underneath machinery": "car",
}
TIME_TAG = re.compile(r"\s*<C.>\((.*?)\)</C>\s*$")
TAG = re.compile(r"<[^>]*>")


def _norm(name):
    name = (name or "").lower().replace(".", "").replace("'", "")
    for a, b in (("apts", "apartments"), ("acad ", "academy "),
                 ("pk ", "park "), ("the ", ""), (" area", ""),
                 ("elementary school", "springdale elementary")):
        name = name.replace(a, b)
    return " ".join(name.split())


# ---- the build ---------------------------------------------------------------

def _table(rel):
    from cfgbin import CfgBin
    return CfgBin(os.path.join(ROMFS, *rel.split("/")))


def _texts(table):
    s = table.string_map()
    return {e.values[0] & 0xFFFFFFFF: s.get(e.values[2], e.values[2])
            for e in table.by_key("TEXT_INFO")}


def caption_parts(text):
    """(place, object word, time) of a caption: "Graduate Street -
    underneath a car <CG>(Day)</C>" -> ("Graduate Street", "car", "Day")"""
    time = ""
    m = TIME_TAG.search(text)
    if m:
        time, text = m.group(1), text[:m.start()]
    text = text.strip()
    if text.endswith(" everywhere"):
        return None, CAPTION_OBJECT.get(text[:-11].lower(), text[:-11].lower()), time
    if " - " in text:
        place, obj = text.split(" - ", 1)
        return place, CAPTION_OBJECT.get(obj, obj), time
    if text == "Trees in residential areas":
        return "Residential", "trees", time
    return text, None, time


def build_rows():
    """The WMAP_POS rows: [id, town, map or None, place, object, time, x, y].
    A map row names its map; a caption row is put in the town of the row it
    stands on (the first block names each town's places after its map row)."""
    w = _table("map/" + WMAP)
    texts = _texts(_table("text/system_text_en.cfg.bin"))
    maps = os.listdir(os.path.join(ROMFS, "map"))
    by_crc = {zlib.crc32(m.encode()): m for m in maps}
    rows = w.by_key("WMAP_POS")
    # the first block: town map rows, each followed by its places
    town, anchors = None, []
    for r in rows:
        if r.values[0] & 0xFFFFFFFF == UNKNOWN_ROW:
            break
        m = by_crc.get(r.values[4] & 0xFFFFFFFF)
        if m:
            town = m[:4]
        anchors.append((r.values[2], r.values[3], town))
    out = []
    for r in rows:
        rid, _i, x, y, cap = (v & 0xFFFFFFFF for v in r.values[:5])
        m = by_crc.get(cap)
        if m:
            out.append([rid, m[:4], m, None, None, "", x, y])
            continue
        text = texts.get(cap)
        if not isinstance(text, str) or text == "???":
            continue
        place, obj, time = caption_parts(text)
        near = min(anchors, key=lambda a: (a[0] - x) ** 2 + (a[1] - y) ** 2)
        t = near[2] if (x, y) != (999, 999) else "t100"
        out.append([rid, t, None, place, obj, time, x, y])
    return out


def build_lines():
    """LINES, each checked against the game: [file, id, page, yokai, role,
    shown name, the text it replaces]."""
    from cfgbin import CfgBin
    out = []
    cache = {}
    for name, tid, page, yokai, role, shown in LINES:
        if name not in cache:
            town = name[:7]
            cache[name] = CfgBin(os.path.join(ROMFS, "map", town, name))
        table = cache[name]
        s = table.string_map()
        texts = [s.get(e.values[2]) for e in table.by_key("TEXT_INFO")
                 if e.values[0] & 0xFFFFFFFF == tid and e.values[1] == page]
        if len(set(texts)) != 1:
            raise SystemExit(f"{name} {tid:#x} page {page}: {texts}")
        text = texts[0]
        # Walkappa's and Casanuva's lines say "he", "the river": the place
        # is all they name
        if role == "where" and (shown or yokai) not in text \
                and yokai not in ("Casanuva", "Walkappa"):
            raise SystemExit(f"{name} {tid:#x} page {page} does not name "
                             f"{shown or yokai}: {text!r}")
        out.append([name, tid, page, yokai, role, shown or yokai, text])
    return out


def build():
    data = {"_about": [__doc__.splitlines()[0]],
            "rows": build_rows(), "lines": build_lines()}
    with open(TABLE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    return data


_LOADED = None


def load():
    global _LOADED
    if _LOADED is None:
        with open(TABLE, encoding="utf-8") as f:
            _LOADED = json.load(f)
    return _LOADED


# ---- the generation: which row, which words ----------------------------------

def describe(entry, area, night, wanders, zone_name):
    """A place to say: {"map", "zone" (its name or None), "scenes" (the
    objects it hides in there, best first), "night"}, for a Yo-kai's route
    on `area` (a map, maybe "map@region"). `wanders`: the maps it wanders
    on; `zone_name`: (map, watchmap category) -> the zone's name."""
    m = area.split("@")[0]
    if m in wanders:
        return {"map": m, "zone": None, "scenes": [], "night": bool(night)}
    spots = []
    for (a, cat), seen in (entry.get("spots") or {}).items():
        if a != m:
            continue
        for scene, v in seen.items():
            chance, only_night = v[0], v[1]
            led = v[2] if len(v) > 2 else True
            spots.append((bool(led), only_night == bool(night), chance, cat,
                          scene, only_night))
    if not spots:
        return {"map": m, "zone": None, "scenes": [], "night": bool(night)}
    spots.sort(reverse=True)
    cat = spots[0][3]
    scenes = [s[4] for s in spots if s[3] == cat and s[0]] or [spots[0][4]]
    return {"map": m, "zone": zone_name.get((m, cat)), "scenes": scenes,
            "night": bool(night) or all(s[5] for s in spots if s[3] == cat)}


def _time_rank(time, night):
    if time and ("Rain" in time):
        return None
    if night:
        return {"Night": 0, "": 1}.get(time)
    return {"": 0, "Day": 1}.get(time)


def habitat_row(desc, scene_names, map_names, table=None):
    """The WMAP_POS id that says `desc` best, or 0 ("???")."""
    if desc is None:
        return 0
    rows = (table or load())["rows"]
    m, night = desc["map"], desc["night"]
    town = m[:4]
    objects = [OBJECT_WORD.get(scene_names.get(s, s)) for s in desc["scenes"]]
    objects = [o for o in objects if o]
    zone = _norm(desc.get("zone"))
    mine = [r for r in rows if r[1] == town]

    def timed(cands):
        best = None
        for r in cands:
            t = _time_rank(r[5], night)
            if t is not None and (best is None or t < best[0]):
                best = (t, r[0])
        return best[1] if best else None

    def same_place(place):
        p = _norm(place)
        if not p or not zone:
            return False
        parts = [_norm(z) for z in (desc.get("zone") or "").split(",")]
        return p == zone or p in parts or zone.startswith(p) or \
            p.startswith(zone) or any(p == q or p.endswith(" " + q)
                                      for q in parts if q)

    if m.endswith("g00") and objects:
        for obj in objects:
            for cands in (
                    [r for r in mine if same_place(r[3]) and r[4] == obj],
                    [r for r in mine if obj in ("pond",) and same_place(r[3])
                     and r[4] is None],
                    [r for r in mine if obj in ("river",) and r[3]
                     and "River" in r[3]],
                    [r for r in mine if obj in ("ocean",) and r[3] == "Ocean"],
                    [r for r in mine if r[3] is None and r[4] == obj]):
                got = timed(cands)
                if got:
                    return got
        got = timed([r for r in mine if same_place(r[3]) and r[4] is None])
        if got:
            return got
    # a map of its own: its row, else the row of a map of the same name (the
    # Waterway's halves), else a caption naming it - in its town first (the
    # Yo-kai World's caption stands by Mount Wildwood's lift)
    full = map_names.get(m) or ""
    if objects and not m.endswith("g00"):
        # "Underground Waterway - water": a map's own object caption
        got = timed([r for r in rows if r[3] and r[4] in objects
                     and _norm(r[3]) in _norm(full)])
        if got:
            return got
    for r in rows:
        if r[2] == m:
            return r[0]
    for r in rows:
        if r[2] and full and map_names.get(r[2]) == full:
            return r[0]
    name = _norm(full.split(" - ")[0])
    if name:
        named = [r for r in rows if r[3] and r[4] is None
                 and name.startswith(_norm(r[3]))]
        got = timed([r for r in named if r[1] == town]) or timed(named)
        if got:
            return got
    for r in rows:
        if r[2] == town + "g00":
            return r[0]
    return 0


def place_words(desc, scene_names, map_names):
    """How a line says a place: "in the trees at Graduate Street,
    Downtown Springdale", "at Abandoned Tunnel West"."""
    m = desc["map"]
    name = map_names.get(m, m)
    if " - " in name:
        a, b = name.split(" - ", 1)
        name = f"{a} ({b})"
    name = glue(name)
    if desc["scenes"]:
        said = [OBJECT_SAID.get(scene_names.get(s, s)) for s in desc["scenes"]]
        said = [s for s in dict.fromkeys(said) if s][:2]
        zone = desc.get("zone") or ""
        if zone.startswith(("Zone", "Search", "Wandering")):
            zone = ""
        where = f"at {glue(zone)}, {name}" if zone and glue(zone) != name \
            else f"around {name}"
        return " or ".join(said) + " " + where
    return f"at {name}"


GLUE = "\u00a0"           # a space wrap() keeps (a name stays on one line)


def glue(text):
    return text.replace(" ", GLUE)


def red(name):
    return f"<CR>{glue(name)}</C>"


def wrap(text, width=WIDTH, lines=PAGE_LINES):
    """Text as a dialogue box takes it: `lines` lines of `width` characters
    a page (the tags take no room), pages joined by <PAGE>. A glued name
    moves to the next line whole, unless it is wider than a line."""
    words = []
    for word in text.split(" "):
        if len(TAG.sub("", word)) > width:
            words += word.split(GLUE)
        elif word:
            words.append(word)
    out, line = [], ""
    for word in words:
        trial = (line + " " + word).strip()
        if len(TAG.sub("", trial)) > width and line:
            out.append(line)
            line = word
        else:
            line = trial
    if line:
        out.append(line)
    out = [line.replace(GLUE, " ") for line in out]
    pages = ["\\n".join(out[i:i + lines]) for i in range(0, len(out), lines)]
    return "\\n<PAGE>".join(pages)


def way_sentence(name, way):
    """What a line says of the first way to a Yo-kai: way = ("place",
    words, night) | ("from", base, level) | ("fuse", a, b) | ("gift",) |
    ("seals",) | None."""
    n = red(name)
    if way is None:
        return f"Nobody seems to know where {n} is these days..."
    kind = way[0]
    if kind == "place":
        return f"We can find {n} {way[1]}" + (" at night." if way[2] else ".")
    if kind == "from":
        return (f"{n} isn't out in the wild. We'll have to evolve "
                f"{red(way[1])}" + (f" to level{GLUE}{way[2]}." if way[2]
                                    else "."))
    if kind == "fuse":
        return f"{n} isn't out in the wild. We'll have to fuse " \
               f"{red(way[1])} with {red(way[2])}."
    if kind == "seals":
        return f"{n} is legendary. We'll have to fill its seal in the " \
               f"Medallium."
    return f"{n} isn't out in the wild. Someone will have to give it to us."


def line_edits(table, ways):
    """[file, id, page, old text, new text] for the lines whose Yo-kai has
    a way in `ways` ({Medallium name: way})."""
    out = []
    for name, tid, page, yokai, role, shown, text in table["lines"]:
        if yokai not in ways:
            continue
        new = wrap(way_sentence(shown, ways[yokai])) if role == "where" \
            else LOOK
        out.append([name, tid, page, text, new])
    return out


# ---- the install ---------------------------------------------------------------

def apply(places, own, report=print):
    """{file name: bytes} with the patch's places written: the Medallium's
    pins (CHARA_BASE_YOKAI_INFO field 21) and the quest lines."""
    from cfgbin import CfgBin
    from cfgbin_edit import set_strings
    out = {}
    habitat = {int(k): int(v) for k, v in
               (places.get("habitat") or {}).items()}
    if habitat:
        raw = bytearray(own(BASE))
        done = 0
        for row in CfgBin(None, bytes(raw)).by_key(BASE_KEY):
            shared = row.values[0] & 0xFFFFFFFF
            if shared in habitat:
                struct.pack_into("<I", raw, row.values_offset
                                 + HABITAT_FIELD * 4, habitat[shared])
                done += 1
        out[BASE] = bytes(raw)
        report(f"  Medallium: {done} Yo-kai shown where YSpR put them")
    by_file = {}
    for name, tid, page, old, new in places.get("lines") or ():
        by_file.setdefault(name, []).append((tid, page, old, new))
    changed = skipped = 0
    for name, edits in sorted(by_file.items()):
        raw = own(name)
        table = CfgBin(None, raw)
        s = table.string_map()
        rows = []
        for tid, page, old, new in edits:
            hit = [e for e in table.by_key("TEXT_INFO")
                   if e.values[0] & 0xFFFFFFFF == tid and e.values[1] == page
                   and s.get(e.values[2]) == old]
            if not hit:
                skipped += 1
                continue
            rows += [(e, 2, new) for e in hit]
        if rows:
            out[name] = set_strings(raw, rows)
            changed += len(rows)
    if changed or skipped:
        report(f"  quests: {changed} line(s) say where their Yo-kai is now"
               + (f" ({skipped} not found)" if skipped else ""))
    return out


def main(argv):
    data = build()
    print(f"{len(data['rows'])} world map rows, {len(data['lines'])} quest "
          f"lines -> {TABLE}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
