"""Which encounter tables are really met IN THE WILD - measured, then saved.

    encounter_reach.py           rebuild encounter_reach.json from the romfs

A zone's `<map>_enc_*.cfg.bin` LISTS Yo-kai, but listing is not appearing.
ENCOUNT_CHARA rows are only met through an ENCOUNT_TABLE (a party of up to
four rows: columns [1..4], 0xFFFFFFFF for none), and a table only exists in
play if something points at its key. Scanning the whole romfs for those keys
(ANT asked, 2026-11-26) gives, over 910 tables in 80 zones:

    map/<map>_enc_pos.cfg.bin    530   wandering Yo-kai, SET_POP_ENM      WILD
    map/watchmap                 278   trees, cars, poles (WM_YOKAI_...)  WILD
    sys/flag_config + quest      ~100  quest battles, "beat this party"   scripted
    map/<map>_trigger            ~90   one-off scripted map fights        scripted
    map/<map>_tbox               ~40   treasure-box ambushes              scripted
    nothing                      5     never fought

So of 547 (Yo-kai, zone) pairs the files list, 418 are met wild there; 118
only in a scripted fight; 11 rows are reached by no table at all; and 16
Yo-kai are never wild anywhere (Tengu, Kyubi, Zerberker, Dromp, the Boxes...).

The randomiser needs this at INSTALL time, when it only has the encounter
tables themselves - so it is computed here once and shipped as JSON:
{area: [table keys met in the wild]}. The keys never change: the mod only
rewrites which Yo-kai a row names.
"""
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cfgbin import CfgBin  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "encounter_reach.json")
WILD_SOURCES = ("_enc_pos.cfg.bin", "watchmap")


def measure(romfs, encounter_files):
    """{area: sorted wild table keys}, from the romfs at `romfs`.

    `encounter_files` maps area -> path of the zone's encounter table, the
    one the game reads (randomise_yokai.encounter_names picks it).
    """
    tables = {}
    for area, path in encounter_files.items():
        try:
            rows = CfgBin(path).by_key("ENCOUNT_TABLE")
        except Exception:
            continue
        tables[area] = {e.values[0] for e in rows}
    keys = set().union(*tables.values())
    wild = set()
    for folder, _dirs, files in os.walk(romfs):
        for fn in files:
            if not any(s in fn for s in WILD_SOURCES):
                continue
            with open(os.path.join(folder, fn), "rb") as f:
                data = f.read()
            for (v,) in struct.iter_unpack("<I", data[:len(data) // 4 * 4]):
                if v in keys:
                    wild.add(v)
    return {area: sorted(k for k in ks if k in wild)
            for area, ks in sorted(tables.items())}


KINDS = os.path.join(HERE, "encounter_kinds.json")


def measure_kinds(romfs, encounter_files):
    """HOW each wild table is met, and what each Yo-kai can be met as.

    ANT, 2026-11-26: in a seed, not one Yo-kai under the cars, bins and
    machines of Uptown, and Blips alone in its trees. The most common
    replacements there - Jibanyan, Lava Lord, Dazzabel - never hide anywhere
    in the base game, so they have no hiding animation and the game shows
    nothing; Blips hides in categories 4 and 5 in the base game.

    So a table carries tags: "w<cat>" for each watchmap category (the
    WM_YOKAI_PRESET_BLOCK id: one kind of hiding place, a tree, a car...)
    whose presets list it in its zone's watchmap, and "pos" if its zone's
    enc_pos (the wandering Yo-kai) points at it. And a Yo-kai's CAPABILITY
    is every tag it has in the base game, over every zone. The randomiser
    only puts a Yo-kai where all the tags of the place are in its capability.
    """
    tags, caps = {}, {}
    for area, path in encounter_files.items():
        try:
            c = CfgBin(path)
            rows = c.by_key("ENCOUNT_CHARA")
            tables = c.by_key("ENCOUNT_TABLE")
        except Exception:
            continue
        folder = os.path.dirname(path)
        mine = {}
        wms = sorted(f for f in os.listdir(folder) if "watchmap" in f)
        if wms:
            try:
                wm = CfgBin(os.path.join(folder, wms[-1]))
                blocks = [e.values for e in wm.by_key("WM_YOKAI_PRESET_BLOCK")]
                data = [e.values for e in wm.by_key("WM_YOKAI_PRESET_DATA")]
                for cat, off, n in blocks:
                    for d in data[off:off + n]:
                        mine.setdefault(d[0], set()).add(f"w{cat}")
            except Exception:
                pass
        for fn in os.listdir(folder):
            if fn.endswith("_enc_pos.cfg.bin"):
                with open(os.path.join(folder, fn), "rb") as f:
                    blob = f.read()
                keys = {e.values[0] for e in tables}
                for (v,) in struct.iter_unpack("<I", blob[:len(blob) // 4 * 4]):
                    if v in keys:
                        mine.setdefault(v, set()).add("pos")
        tags[area] = {f"{k:#010x}": sorted(v) for k, v in mine.items()}
        for e in tables:
            for i in e.values[1:5]:
                if i != 0xFFFFFFFF and i < len(rows):
                    caps.setdefault(rows[i].values[0], set()).update(
                        mine.get(e.values[0], ()))
    return {"tags": tags,
            "caps": {f"{k:#010x}": sorted(v) for k, v in caps.items()}}


# The Yo-kai the base game only ever gives through the Crank-a-kai, a code or a
# coin: befriendable, and met nowhere, given by nobody, evolved or fused from
# nothing. YSpR puts them in the wild too (ANT, 2026-12-20: "Pandanoko,
# Saphirnyan (et les Orenyan en generale)... les yokais qu'on a que au Bingo
# Kai qui nous servent normalement a ouvrir le sceau gilgaros" - eight of them
# ARE Gilgaros' seal). Their own places, the machine's, stay as they are.
# test_fixes.py measures the list again.
EXCLUSIVE_YOKAI = {
    0x274A9B9F: "Corptain", 0x157CF91D: "Cruncha", 0x3F93C0E9: "Skranny",
    0x2EBE8B22: "Frostail", 0x93A55B0D: "Bruff", 0xED3217E3: "Robonyan",
    0x9A352775: "Goldenyan", 0x8A3DBEA4: "Damona", 0xAA21976B: "Hungramps",
    0x442FF647: "Grainpa", 0x88F8D415: "Chippa", 0xFBF14CD9: "Auntie Heart",
    0x5F72795F: "Count Cavity", 0x316E7888: "Awevil", 0x6A4DB301: "Skreek",
    0x942F2739: "Eterna", 0x6D441BDD: "Pandanoko", 0xF9B7F280: "Shad. Venoct",
    0x743B4659: "Sapphinyan", 0xE4845BC8: "Emenyan", 0x93836B5E: "Rubinyan",
    0xA51E453D: "Topanyan", 0x033C76CF: "Dianyan",
}


def load_kinds():
    """(tags: area -> {table key: set}, caps: script id -> set), or None.
    The exclusive Yo-kai wander: their field model and their motions are the
    files every wanderer has. Nothing shows they can hide, so they do not."""
    try:
        with open(KINDS, encoding="utf-8") as f:
            raw = json.load(f)
    except OSError:
        return None
    tags = {a: {int(k, 16): set(v) for k, v in t.items()}
            for a, t in raw["tags"].items()}
    caps = {int(k, 16): set(v) for k, v in raw["caps"].items()}
    for script in EXCLUSIVE_YOKAI:
        caps.setdefault(script, set()).add("pos")
    return tags, caps


def row_tags(raw_enc, table_tags):
    """ENCOUNT_CHARA index -> the tags of every table that reaches it."""
    c = CfgBin(None, raw_enc)
    out = {}
    for e in c.by_key("ENCOUNT_TABLE"):
        t = table_tags.get(e.values[0])
        if not t:
            continue
        for i in e.values[1:5]:
            if i != 0xFFFFFFFF:
                out.setdefault(i, set()).update(t)
    return out


def load():
    """What the randomiser uses; None if the file was never built."""
    try:
        with open(OUT, encoding="utf-8") as f:
            return {a: set(ks) for a, ks in json.load(f).items()}
    except OSError:
        return None


def wild_rows(raw_enc, wild_keys):
    """The ENCOUNT_CHARA indices of one zone that a wild table reaches."""
    c = CfgBin(None, raw_enc)
    out = set()
    for e in c.by_key("ENCOUNT_TABLE"):
        if e.values[0] in wild_keys:
            out |= {i for i in e.values[1:5] if i != 0xFFFFFFFF}
    return out


def main():
    import randomise_yokai as yr
    maps = os.path.join(yr.ROMFS, "map")
    everywhere = {}
    for folder in sorted(os.listdir(maps)):
        here = os.path.join(maps, folder)
        if os.path.isdir(here):
            for name in os.listdir(here):
                everywhere[name] = os.path.join(here, name)
    files = {a: everywhere[n] for a, n in yr.encounter_names(everywhere).items()}
    reach = measure(yr.ROMFS, files)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(reach, f, indent=1)
    total = sum(len(CfgBin(p).by_key("ENCOUNT_TABLE")) for p in files.values())
    print(f"{sum(len(v) for v in reach.values())}/{total} wild tables "
          f"in {len(reach)} zones -> {OUT}")
    kinds = measure_kinds(yr.ROMFS, files)
    with open(KINDS, "w", encoding="utf-8") as f:
        json.dump(kinds, f, indent=1)
    hiders = sum(1 for v in kinds["caps"].values() if any(t[0] == "w" for t in v))
    print(f"{len(kinds['caps'])} Yo-kai: {hiders} hide somewhere in "
          f"the base game -> {KINDS}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
