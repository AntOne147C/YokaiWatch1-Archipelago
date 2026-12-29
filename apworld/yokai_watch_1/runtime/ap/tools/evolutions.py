"""Evolution and Fusion Randomization (ANT, 2026-12-01).

    Evolution Randomization
      random  the Yo-kai that evolve in the base game still do, at the same
              level, but into a Yo-kai drawn at random (each one once)
      pairs   the base game's evolutions are gone; the ordinary Yo-kai are
              paired up, and in each pair the lower rank one evolves into the
              other at level PAIR_LEVEL (the same rank: either way round).
              A Yo-kai met nowhere in the wild is always the evolved one of a
              pair whose base is met (ANT, 2026-12-20: with the pairs "on a
              beaucoup plus de place que normalement"), so every Yo-kai has a
              way
    Fusion Randomization
      the fusions that give a Yo-kai keep their ingredients (a Yo-kai and a
      Yo-kai, or a Yo-kai and an item) but give a Yo-kai drawn among those
      results

HOW THE GAME KEEPS THEM

  evolutions  chara_param: CHARA_PARAM_INFO[48] is the index of the
              Yo-kai's row in CHARA_EVOLVE_INFO, 0xFFFFFFFF for none; a row
              is [level, evolved script id]. 15 rows in the base game,
              between CHARA_EVOLVE_INFO_BEGIN [count] and ..._END: "pairs"
              needs more, so rows are inserted before the END and the BEGIN
              count follows (cfgbin_edit)
  fusions     shop/combine_config: COMBINE_INFO [kind A, A, kind B, B, kind
              of the result, result, id], kind 0 a Yo-kai (script id), 1 an
              item; 28 of the 44 give a Yo-kai

THE PLAN: decided at generation (decide, on the model the apworld carries),
written by the installer (apply). In the Yo-kai plan as
    "evolve": [[base script, level, evolved script], ...]   the whole list
    "fusion": [[COMBINE_INFO row, result script], ...]
and read by the Medallium logic: an evolution is in logic once its base
form is AND the chapter of its level is reached (chapter_for_level, since
2026-12-05), a fusion's result once both its ingredients are (a Yo-kai
through its own entry, an item when the player has it) and fusing is open.
"""

import os
import random
import struct
import zlib

EVOLVE_KEY = "CHARA_EVOLVE_INFO"
EVOLVE_IN_PARAM = 48
NONE = 0xFFFFFFFF
COMBINE = ("shop/combine_config.cfg.bin", "COMBINE_INFO")
COMBINE_NAME = os.path.basename(COMBINE[0])
YOKAI, ITEM = 0, 1
RESULT_KIND, RESULT_IN_COMBINE = 4, 5
PAIR_LEVEL = 20          # ANT, 2026-12-05 (30 before); the YAML's Evolution
                         # Level since 2026-12-11, this its default
# The logic (ANT, 2026-12-05: a tester got Sapphinyan, Jibanyan's level-30
# evolution, in sphere 1): an evolution waits for the chapter at which a team
# is that level, at the base game's pace - level -> chapter, the first row
# whose level is at or above it. Level 20 is chapter 6.
EVOLVE_CHAPTERS = ((15, 5), (20, 6), (25, 7), (30, 8), (35, 9), (999, 10))


def chapter_for_level(level):
    """The chapter from which an evolution at this level is in logic."""
    for top, chapter in EVOLVE_CHAPTERS:
        if (level or 0) <= top:
            return chapter
    return EVOLVE_CHAPTERS[-1][1]
# Dulluma and Mochismo (their chara_base scripts): the "Fusion Time!" recipe
FUSION_TIME_PAIR = {0xAEACEBD9, 0x86056C74}
MODES = ("off", "random", "pairs")


def _yr():
    import randomise_yokai
    return randomise_yokai


def _rows(blob, key):
    from cfgbin import CfgBin
    return [e.values for e in CfgBin(None, blob).by_key(key)]


def ordinary(raw):
    """[(script, shared, rank)] of the Yo-kai an evolution may start from or
    end on: shown in the Medallium, of a real tribe, befriendable, not a
    legendary - one script each (its first shown row)."""
    yr = _yr()
    param = _rows(raw[os.path.basename(yr.PARAM[0])], yr.PARAM[1])
    base = {r[yr.SHARED_IN_BASE]: r for r in
            _rows(raw[os.path.basename(yr.BASE[0])], yr.BASE[1])}
    seen, out = set(), []
    for r in param:
        s = r[yr.SHARED_IN_PARAM]
        if s in seen or not r[yr.SHOWN_IN_PARAM] or not r[yr.SCOUT_IN_PARAM]:
            continue
        if not yr.TRIBE_FIRST <= r[yr.TRIBE_IN_PARAM] <= yr.TRIBE_LAST:
            continue
        b = base.get(s)
        if b is None or b[yr.LEGEND_IN_BASE]:
            continue
        seen.add(s)
        out.append((r[0], s, b[yr.RANK_IN_BASE]))
    return out


def met(raw, extra):
    """The shared ids of the Yo-kai the world shows, or a chapter hands over:
    those a pair can start from with somebody else depending on it."""
    import medallium_logic
    yr = _yr()
    out = set(yr.STORY_GIVEN)
    for e in medallium_logic.world_entries(raw, extra).values():
        if any(r[0] != medallium_logic.CROSSWALK for r in e["routes"]):
            out.add(e["shared"])
    return out


def decide(raw, extra, mode="off", fusion=False, seed=0, level=PAIR_LEVEL):
    """The plan's "evolve" and "fusion" parts, or {} when both are off.
    `raw`: the tables as the seed leaves them (ranks after YStR), `extra`:
    the model's extra data (the base game's evolutions and fusions), `level`:
    the pairs' evolution level (the YAML's Evolution Level, 2026-12-11)."""
    out = {}
    rng = random.Random((seed or 0) ^ 0x45564F4C)        # "EVOL"
    pool = ordinary(raw)
    scripts = [p[0] for p in pool]
    if mode == "random":
        targets = scripts[:]
        rng.shuffle(targets)
        evolve = []
        for base_script, level, _old in extra["evolve"]:
            pick = next((t for t in targets if t != base_script), None)
            if pick is None:
                continue
            targets.remove(pick)
            evolve.append([base_script, level, pick])
        out["evolve"] = evolve
    elif mode == "pairs":
        order = pool[:]
        rng.shuffle(order)
        evolve = []
        # First those nobody meets, the lowest ranks first: each evolves from
        # a Yo-kai that is met, of its rank or below.
        here = met(raw, extra)
        for b in sorted((p for p in order if p[1] not in here),
                        key=lambda p: p[2]):
            a = next((p for p in order if p[1] in here and p[2] <= b[2]), None)
            if a is None:
                continue
            order.remove(a)
            order.remove(b)
            evolve.append([a[0], int(level or PAIR_LEVEL), b[0]])
        for a, b in zip(order[0::2], order[1::2]):
            if a[2] > b[2] or (a[2] == b[2] and rng.random() < 0.5):
                a, b = b, a                  # a: the lower rank, the base
            evolve.append([a[0], int(level or PAIR_LEVEL), b[0]])
        out["evolve"] = evolve
    if fusion:
        # Dulluma + Mochismo -> Darumacho stays: it is the fusion "Fusion
        # Time!" walks the player through at the Shoten Temple.
        recipes = [(i, r) for i, r in enumerate(extra["fusion"])
                   if r[RESULT_KIND] == YOKAI
                   and {r[1], r[3]} != FUSION_TIME_PAIR]
        results = [r[RESULT_IN_COMBINE] for _i, r in recipes]
        rng.shuffle(results)
        out["fusion"] = [[i, res] for (i, _r), res in zip(recipes, results)]
    return out


def fusions(extra, plan=None):
    """[(kind A, A, kind B, B, result script)] of the recipes that give a
    Yo-kai, with the plan's results when it has some."""
    recipes = [list(r) for r in extra.get("fusion") or ()]
    for i, res in (plan or {}).get("fusion") or ():
        recipes[i][RESULT_IN_COMBINE] = res
    return [(r[0], r[1], r[2], r[3], r[RESULT_IN_COMBINE]) for r in recipes
            if r[RESULT_KIND] == YOKAI]


# ---- the installer's side: the player's own tables ---------------------------

def apply_evolve(blob, evolve):
    """chara_param's bytes with the plan's evolutions: the rows rewritten,
    as many more inserted as needed, every Yo-kai's index set."""
    from cfgbin import CfgBin
    from cfgbin_edit import encode_entry, insert
    yr = _yr()
    table = CfgBin(None, blob)
    rows = table.by_key(EVOLVE_KEY)
    begin = table.by_key(EVOLVE_KEY + "_BEGIN")
    end = table.by_key(EVOLVE_KEY + "_END")
    if not rows or not begin or not end:
        raise SystemExit("chara_param: no evolution table where expected")
    data = bytearray(blob)
    for row, (_base, level, target) in zip(rows, evolve):
        struct.pack_into("<2I", data, row.values_offset, level, target)
    extra = evolve[len(rows):]
    if extra:
        crc = zlib.crc32(EVOLVE_KEY.encode())
        blob_new = b"".join(encode_entry(crc, [1, 1], [level, target])
                            for _b, level, target in extra)
        data = bytearray(insert(
            bytes(data), [(end[0].offset, blob_new, len(extra))],
            counters=[(begin[0].values_offset, len(rows) + len(extra))]))
    index = {base: i for i, (base, _l, _t) in enumerate(evolve)}
    table = CfgBin(None, bytes(data))
    for e in table.by_key(yr.PARAM[1]):
        struct.pack_into("<I", data, e.values_offset + EVOLVE_IN_PARAM * 4,
                         index.get(e.values[0], NONE))
    return bytes(data)


# ANT, 2026-12-28: with Pairs at X "we must see quickly, for any Yo-kai,
# which one is a sub-evolution". The evolved forms carry the game's own star,
# as the rare bugs do ("★Green Cicada"): "★Baddinyan" wherever the game names
# it (battle, team, Medallium, befriend), and a Yo-kai without one that is in
# a pair is the sub-evolution (ANT: "★ on the evolved one, nothing on the
# sub-evolution; never mind if the bugs already use it").
EVOLVE_MARK = "★"
CHARA_TEXT = "chara_text_en.cfg.bin"
NAME_IN_BASE = 4          # CHARA_BASE_YOKAI_INFO: its name's NOUN_INFO key
NAME_IN_NOUN = 5          # NOUN_INFO: the name's string


def mark_evolvers(text, param, base, evolve, mark=EVOLVE_MARK):
    """(chara_text bytes with the name of every Yo-kai an evolution of the
    plan gives behind `mark`, how many names changed). `param`, `base`: the
    chara_param and chara_base bytes the game will use."""
    from cfgbin import CfgBin
    from cfgbin_edit import set_strings
    yr = _yr()
    shared = {r[0]: r[yr.SHARED_IN_PARAM]
              for r in _rows(param, yr.PARAM[1])}
    noun_of = {r[yr.SHARED_IN_BASE]: r[NAME_IN_BASE] & 0xFFFFFFFF
               for r in _rows(base, yr.BASE[1])}
    wanted = {noun_of[shared[t]] for _base, _level, t in evolve or ()
              if t in shared and shared[t] in noun_of}
    table = CfgBin(None, text)
    strings = table.string_map()
    edits, done = [], set()
    for e in table.by_key("NOUN_INFO"):
        key = e.values[0] & 0xFFFFFFFF
        if key not in wanted or key in done or \
                e.values[NAME_IN_NOUN] == NONE:
            continue
        name = strings.get(e.values[NAME_IN_NOUN])
        if name and not name.startswith(mark):
            edits.append((e, NAME_IN_NOUN, mark + name))
            done.add(key)
    return (set_strings(text, edits) if edits else text), len(edits)


def apply_fusion(blob, fusion):
    """combine_config's bytes with the plan's fusion results."""
    from cfgbin import CfgBin
    data = bytearray(blob)
    rows = CfgBin(None, blob).by_key(COMBINE[1])
    for i, result in fusion:
        if rows[i].values[RESULT_KIND] != YOKAI:
            raise SystemExit(f"combine_config row {i} gives no Yo-kai")
        struct.pack_into("<I", data, rows[i].values_offset
                         + RESULT_IN_COMBINE * 4, result)
    return bytes(data)


def model_extra_fusion():
    """The base game's recipes, for the model's extra (medallium_logic)."""
    yr = _yr()
    path = os.path.join(yr.ROMFS, *COMBINE[0].split("/"))
    from cfgbin import CfgBin
    return [list(e.values[:6]) for e in CfgBin(path).by_key(COMBINE[1])]
