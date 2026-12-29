"""Medallium Sanity's logic on the SHUFFLED world (2026-11-30).

Until now an entry was dated from the BASE game, and every Yo-kai whose entry
held something important was frozen as the base game had it. The shuffle is
decided at generation now (randomise_yokai.make_plan), so the logic can read
the world the player will really get. ANT's rules:

  wanderers     the Yo-kai that walk a map: met whatever their rank
  hiding        trees, cars...: the Watch must reach the Yo-kai's rank AFTER
                YStR - Rank, and a table only in the watchmap's night presets
                wants night (chapter 4 finished)
  Yo-kai Spots  (yokaispot_common) seen through the lens, never befriended:
                left out of the logic
  evolution     in logic as soon as its base form is
  legendary     in logic once all eight Yo-kai of its seal are
  gifts         the story's chapters and the quests that always hand a
                Yo-kai over (medallium_data.py dates those)

    medallium_logic.py --extra   add the data below to research/yokai_model.json

THE DATA the shuffle itself never needed, read once from the romfs into the
model's "extra" (numbers only, like the rest of the model):

  wander    area -> the encounter table keys its enc_pos walks (SET_POP_ENM)
  watchmap  area -> configs [time, weather, block offset, block count,
            chance %] (time 3 is night), blocks [category, data offset, n],
            data [table key, weight]: a hiding place of a category, at a time
            and weather, draws one table by weight
  reach     area -> the table keys met in the wild (encounter_reach.json)
  evolve    [base script id, level, evolved script id] (chara_param[48] ->
            CHARA_EVOLVE_INFO)
  friend    by class: [N, bonus of a food of rank 1..4 in basis points]
"""

import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cfgbin import CfgBin  # noqa: E402
import randomise_yokai as yr  # noqa: E402

NIGHT = 3                       # WM_YOKAI_PRESET_CONFIG time of the night
CROSSWALK = "crosswalk"         # the route of the crosswalk fight's Yo-kai
EVOLVE_IN_PARAM, MEDAL_IN_PARAM = 48, 49
NONE = 0xFFFFFFFF


# ---- building the extra data (build time, from the romfs) -------------------

def model_extra():
    maps = os.path.join(yr.ROMFS, "map")
    everywhere = {}
    for folder in sorted(os.listdir(maps)):
        here = os.path.join(maps, folder)
        if os.path.isdir(here):
            for name in os.listdir(here):
                everywhere[name] = os.path.join(here, name)
    areas = yr.encounter_names(everywhere)
    wander, watchmap, paths, path_pops = {}, {}, {}, {}
    for area in areas:
        folder = os.path.join(maps, area)
        pos = os.path.join(folder, f"{area}_enc_pos.cfg.bin")
        if os.path.isfile(pos):
            enc = CfgBin(pos)
            pops = [e.values for e in enc.by_key("SET_POP_ENM")]
            wander[area] = sorted({p[0] for p in pops})
            # each spawn path's own tables (SET_PATH [7] first row, [8]
            # count): which side of a Watch-rank door they are on is ANT's
            # (research/path_locks.json, lock_marker.py, 2026-12-02)
            paths[area] = [sorted({p[0] for p in pops[v[7]:v[7] + v[8]]})
                           for v in (e.values for e in enc.by_key("SET_PATH"))]
            # and their weights (SET_POP_ENM [1]): which table a path's next
            # Yo-kai is drawn from (ANT, 2026-12-24: a wanderer's chance is
            # its weight among the path's Yo-kai)
            path_pops[area] = [[[p[0], p[1]] for p in pops[v[7]:v[7] + v[8]]]
                               for v in (e.values
                                         for e in enc.by_key("SET_PATH"))]
        wms = sorted(f for f in os.listdir(folder) if "watchmap" in f) \
            if os.path.isdir(folder) else []
        if wms:
            wm = CfgBin(os.path.join(folder, wms[-1]))
            watchmap[area] = {
                "configs": [list(e.values) for e in
                            wm.by_key("WM_YOKAI_PRESET_CONFIG")],
                "blocks": [list(e.values) for e in
                           wm.by_key("WM_YOKAI_PRESET_BLOCK")],
                "data": [list(e.values[:2]) for e in
                         wm.by_key("WM_YOKAI_PRESET_DATA")]}
    import encounter_reach
    reach = {a: sorted(v) for a, v in (encounter_reach.load() or {}).items()}
    param = CfgBin(yr.source(yr.PARAM[0]))
    evolve_rows = [e.values for e in param.by_key("CHARA_EVOLVE_INFO")]
    evolve = []
    for e in param.by_key(yr.PARAM[1]):
        i = e.values[EVOLVE_IN_PARAM]
        if 0 <= i < len(evolve_rows):
            level, target = evolve_rows[i]
            evolve.append([e.values[0], level, target])
    # [N, bonus of a food of rank 1..4 in basis points], by class
    friend = [list(e.values[:5])
              for e in param.by_key("CHARA_FRIEND_RATE_INFO")]
    # the fusion recipes (evolutions.py), 2026-12-01
    import evolutions
    return {"wander": wander, "watchmap": watchmap, "reach": reach,
            "paths": paths, "path_pops": path_pops,
            "evolve": evolve, "friend": friend,
            "fusion": evolutions.model_extra_fusion(),
            "hiding": hiding_extra(maps, areas)}


# ---- who hides in what (2026-12-02) -------------------------------------------
#
# ANT: "in Uptown Negatibuzz only shows in trees, never under cars; Dulluma
# never in trees, under cars and in bins; Noway only in the grass". The game
# keeps it in res/map/watchmap_common:
#
#   WM_MAP_ATTR     per lens scene (t100w011 tree, t100w131 car...): two masks,
#                   [1] = 1 plants, 2 water, 4 bins/boxes, 8 street things
#                   (cars, poles, vending machines), and [2] a second one
#                   (tree 4, grass 1, bamboo 5...)
#   WM_YOKAI_INFO   per Yo-kai (its shared id): the same two masks
#
# A Yo-kai hides in a scene when both its masks meet the scene's. And a
# search shows a TABLE (a party of up to four) when its FIRST member - the
# one hiding - fits the object searched: checked on the base game, that rule
# leaves every one of its 453 listed hiding slots somewhere to appear and
# "every member must fit" leaves 148 with none. The scenes of each zone are
# OP_WATCH_POINT's (<map>_oneplace.cfg.bin: [3] zone, [4] crc32 of the scene).

WATCHMAP_COMMON = "watchmap_common_0.12e.cfg.bin"


def hiding_extra(maps, areas):
    """{"scene": {scene crc: [mask, mask]}, "yokai": {shared id: [mask,
    mask]}, "zones": {area: {zone: [scene crc, ...]}}} - all keys str."""
    common = os.path.join(maps, WATCHMAP_COMMON)
    if not os.path.isfile(common):
        return {}
    c = CfgBin(common)
    out = {"scene": {str(e.values[0] & NONE): [e.values[1], e.values[2]]
                     for e in c.by_key("WM_MAP_ATTR")},
           "yokai": {str(e.values[0] & NONE): [e.values[1], e.values[2]]
                     for e in c.by_key("WM_YOKAI_INFO")},
           "zones": {}}
    for area in areas:
        path = os.path.join(maps, area, f"{area}_oneplace.cfg.bin")
        if not os.path.isfile(path):
            continue
        zones = {}
        for e in CfgBin(path).by_key("OP_WATCH_POINT"):
            v = e.values
            zones.setdefault(str(v[3]), set()).add(str(v[4] & NONE))
        if zones:
            out["zones"][area] = {z: sorted(s) for z, s in zones.items()}
    return out


def hides(extra, shared, scene):
    """Does the Yo-kai `shared` hide in lens scene `scene` (crc)?"""
    h = extra.get("hiding") or {}
    y = h.get("yokai", {}).get(str(shared & NONE))
    s = h.get("scene", {}).get(str(scene & NONE) if isinstance(scene, int)
                               else scene)
    return bool(y and s and y[0] & s[0] and y[1] & s[1])


def heads(raw, extra):
    """{(area, script): {zone, ...}}: the zones where that Yo-kai heads a
    hiding table met in the wild - where whoever replaces it must hide in
    one of the objects (randomise_yokai.encounters)."""
    out = {}
    for area, name in yr.encounter_names(raw).items():
        wm = extra["watchmap"].get(area)
        if not wm:
            continue
        chara = [r[yr.YOKAI_IN_ENC] for r in _rows(raw[name], yr.ENC_TABLE)]
        lead = {t[0]: chara[t[1]] for t in _rows(raw[name], "ENCOUNT_TABLE")
                if t[1] != NONE and t[1] < len(chara)}
        wild = set(extra["reach"].get(area, ()))
        for _time, _weather, off, count, _pct in wm["configs"]:
            for zone, doff, dn in wm["blocks"][off:off + count]:
                for key, _weight in wm["data"][doff:doff + dn]:
                    if key in wild and key in lead:
                        out.setdefault((area, lead[key]), set()).add(zone)
    return out


_PATH_LOCKS = None


def path_locks():
    """research/path_locks.json (lock_marker.py): map -> spawn path index
    -> the rank of the Watch door it sits behind; {} without it."""
    global _PATH_LOCKS
    if _PATH_LOCKS is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                            "research", "path_locks.json")
        try:
            with open(path, encoding="utf-8") as f:
                _PATH_LOCKS = json.load(f)
        except (OSError, ValueError):
            _PATH_LOCKS = {}
    return _PATH_LOCKS


_WATERWAY = None


def waterway_regions():
    """research/waterway_regions.json (waterway_regions.py): the region of
    each spawn path and search spot of a split map; {} without it."""
    global _WATERWAY
    if _WATERWAY is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                            "research", "waterway_regions.json")
        try:
            with open(path, encoding="utf-8") as f:
                _WATERWAY = {"t100d00": json.load(f)}
        except (OSError, ValueError):
            _WATERWAY = {}
    return _WATERWAY


def wander_places(extra, area):
    """table key -> {(place, rank)}: where a wandering table is met, as
    "<map>" or, on a map cut into regions (the Underground Waterway),
    "<map>@<region>" - each priced on its own (medallium_data.map_costs) -
    and the rank of the Watch door its path sits behind (path_locks)."""
    split = waterway_regions().get(area, {}).get("paths", {})
    locks = path_locks().get(area, {})
    out = {}
    for n, keys in enumerate((extra.get("paths") or {}).get(area, ())):
        region = split.get(str(n))
        place = f"{area}@{region}" if region else area
        rank = int(locks.get(str(n), 0))
        for key in keys:
            out.setdefault(key, set()).add((place, rank))
    return out


def search_places(area):
    """Where a map's search spots are: its regions as "<map>@<region>" when
    it is cut into some, else the map itself."""
    regions = sorted(set(waterway_regions().get(area, {}).get(
        "points", {}).values()) - {None})
    return [f"{area}@{r}" for r in regions] or [area]


def wander_lock(extra, area):
    """table key -> the lowest Watch rank that reaches a spawn path showing
    it on this map: 0 when one in front of every door does (ANT,
    2026-12-02: behind Abandoned Tunnel West's rank C door wander other
    Yo-kai than in front of it)."""
    locks = path_locks().get(area, {})
    out = {}
    for n, keys in enumerate((extra.get("paths") or {}).get(area, ())):
        rank = int(locks.get(str(n), 0))
        for key in keys:
            out[key] = min(out.get(key, rank), rank)
    return out


def wander_shares(extra, area, members, wild):
    """[(place, rank, {who: chance %})], one per spawn path: a wanderer's
    chance is its weight among the Yo-kai of the path (ANT, 2026-12-24: "le
    poids du yokai par spots, même en wandering"), empty tables left out.
    `members`: table key -> the set of who is in it (scripts, entries).
    None without the weights (a model made before them)."""
    pops = (extra.get("path_pops") or {}).get(area)
    if pops is None:
        return None
    split = waterway_regions().get(area, {}).get("paths", {})
    locks = path_locks().get(area, {})
    out = []
    for n, rows in enumerate(pops):
        region = split.get(str(n))
        place = f"{area}@{region}" if region else area
        rank = int(locks.get(str(n), 0))
        rows = [(k, w) for k, w in rows if k in wild and members.get(k)]
        total = sum(w for _k, w in rows)
        if not total:
            continue
        share = {}
        for k, w in rows:
            for script in members[k]:
                share[script] = share.get(script, 0.0) + 100.0 * w / total
        out.append((place, rank, share))
    return out


def zone_scenes(extra, area, zone):
    """The lens scenes (crc) of a zone's search points, [] when unknown."""
    return [int(s) for s in ((extra.get("hiding") or {}).get("zones", {})
                             .get(area, {}).get(str(zone), ()))]


# ---- the world as the seed leaves it ----------------------------------------

def _rows(blob, key):
    return [e.values for e in CfgBin(None, blob).by_key(key)]


def first_copy_class(scout):
    """The befriending class of the first copy: chara_param[27]'s top nibble."""
    return (scout >> 28) & 0xF


def entries(model, plan=None, trigger="befriended", friend_rate=1.0):
    """Medallium index -> what the shuffled world offers for it.

    {"shared", "routes": [(area, watch, night, chance%)], "catchable",
     "befriend": first-copy chance %, "from": [index] (evolutions),
     "levels": {base index: level it evolves at},
     "seals": [index] (a legendary)}

    `watch` is the Progressive Watch count the route itself asks (the
    Yo-kai's rank when it hides, 0 when it wanders); the map's own locks are
    the caller's (MAP_COSTS). `chance` is its weight among the Yo-kai of a
    spot, the best over the hiding places and presets, or over the spawn
    paths for a wanderer (ANT, 2026-12-24); until then a hiding chance was
    per search (the preset's chance that anyone shows, times that weight)
    and a wanderer was 100.
    """
    raw = yr.raw_from_model(model)
    if plan:
        raw.update(yr.apply_plan(raw, plan, structural=False))
    return world_entries(raw, model["extra"], trigger, friend_rate, plan)


def world_entries(raw, extra, trigger="befriended", friend_rate=1.0,
                  plan=None):
    """entries(), from tables in hand - the model's stand-ins, or the real
    game's (verify_medallium.py checks that both give the same answer).

    2026-12-01: the plan's evolutions replace the base game's when it has
    some (Evolution Randomization), and each entry also lists its fusions,
    the plan's results with Fusion Randomization (since 2026-12-24 the base
    game's without): "fused" [(Yo-kai A's entry, Yo-kai B's entry or None,
    item id or None)] (evolutions.py)."""
    param = _rows(raw[os.path.basename(yr.PARAM[0])], yr.PARAM[1])
    base = {r[yr.SHARED_IN_BASE]: r for r in
            _rows(raw[os.path.basename(yr.BASE[0])], yr.BASE[1])}
    shared_of = {}
    for r in param:
        shared_of.setdefault(r[0], r[yr.SHARED_IN_PARAM])
    medal, scout = {}, {}
    for r in param:
        s = r[yr.SHARED_IN_PARAM]
        if r[yr.SHOWN_IN_PARAM]:
            medal.setdefault(s, r[MEDAL_IN_PARAM])
        if r[yr.SCOUT_IN_PARAM] and s not in scout:
            scout[s] = r[yr.SCOUT_IN_PARAM]
    friend = extra["friend"]

    out = {}
    for s, index in medal.items():
        klass = first_copy_class(scout.get(s, 0))
        row = friend[klass] if 0 < klass < len(friend) else None
        # Mt. Wildwood's formula, 1/N + the food bonus: the first copy, fed
        # the best food of the kind it likes (x1.5), times Befriending Rate
        chance = 0.0
        if row and row[0]:
            chance = min(100.0, friend_rate * (100.0 / row[0]
                                               + 1.5 * row[4] / 100.0))
        rank = base[s][yr.RANK_IN_BASE] if s in base else 5
        out[index] = {"shared": s, "rank": rank, "routes": [],
                      "catchable": s in scout, "befriend": chance,
                      "from": [], "seals": [], "fused": [], "spots": {}}

    def add(index, route):
        routes = out[index]["routes"]
        for i, (a, w, n, c) in enumerate(routes):
            if (a, w, n) == route[:3]:
                routes[i] = (a, w, n, max(c, route[3]))
                return
        routes.append(route)

    reach = extra["reach"]
    for area, name in yr.encounter_names(raw).items():
        chara = [r[yr.YOKAI_IN_ENC] for r in _rows(raw[name], yr.ENC_TABLE)]
        tables = _rows(raw[name], "ENCOUNT_TABLE")
        wild = set(reach.get(area, ()))
        walks = set(extra["wander"].get(area, ()))
        # who a table puts in front of the player
        members = {}
        for t in tables:
            members[t[0]] = {chara[i] for i in t[1:5]
                             if i != NONE and i < len(chara)}
        # a wanderer met only behind a Watch-rank door asks that rank, and
        # on the Waterway each region is a place of its own
        # table key -> its Yo-kai's entries; one with no entry (not in the
        # Medallium) still makes the table a Yo-kai's: ("-", script)
        groups = {k: {medal.get(shared_of.get(s), ("-", s)) for s in scripts}
                  for k, scripts in members.items()}
        shares = wander_shares(extra, area, groups, wild)
        if shares is not None:
            # its weight among the path's Yo-kai (ANT, 2026-12-24)
            for place, rank, share in shares:
                for index, c in share.items():
                    if isinstance(index, int):
                        add(index, (place, rank, False, round(c, 2)))
        else:
            places = wander_places(extra, area)
            for key, ids in groups.items():
                if key in wild and key in walks:
                    for index in ids:
                        if not isinstance(index, int):
                            continue
                        for place, rank in places.get(key) or {(area, 0)}:
                            add(index, (place, rank, False, 100.0))
        wm = extra["watchmap"].get(area)
        if not wm:
            continue
        # the Yo-kai hiding at the head of each table (hiding_extra)
        lead = {t[0]: chara[t[1]] for t in tables
                if t[1] != NONE and t[1] < len(chara)}
        # one search of a hiding place: a config (time, weather) draws a
        # table of the block of that category, by weight - among the tables
        # whose hiding Yo-kai fits the object searched (2026-12-02). The
        # chance is the Yo-kai's weight among those that show there, once a
        # Yo-kai shows (ANT, 2026-12-24): the preset's chance that anybody
        # does is left out, and so are the empty tables
        best = {}                     # (index, night) -> best chance
        where = {}                    # (index, zone, scene, night) -> best
        led = set()                   # (index, zone, scene) it hides in
        for time, _weather, off, count, pct in wm["configs"]:
            night = time == NIGHT
            if not pct:
                continue
            for cat, doff, dn in wm["blocks"][off:off + count]:
                data = wm["data"][doff:doff + dn]
                for scene in zone_scenes(extra, area, cat) or [None]:
                    fit = [(k, w) for k, w in data
                           if k in wild and groups.get(k) and (
                               scene is None or (k in lead and hides(
                                   extra, shared_of.get(lead[k], 0),
                                   scene)))]
                    total = sum(w for _k, w in fit) or 1
                    here = {}
                    for key, weight in fit:
                        for index in groups[key]:
                            if isinstance(index, int):
                                here[index] = here.get(index, 0.0) + \
                                    100.0 * weight / total
                        for script in members.get(key, ()):
                            index = medal.get(shared_of.get(script))
                            # hiding there itself, or only coming along
                            # with the one who does
                            if index is not None and lead.get(key) == script:
                                led.add((index, cat, scene))
                    for index, c in here.items():
                        k = (index, night)
                        best[k] = max(best.get(k, 0.0), c)
                        w = (index, cat, scene, night)
                        where[w] = max(where.get(w, 0.0), c)
        for (index, night), c in best.items():
            # a Yo-kai shown by day needs no night route besides
            if night and best.get((index, False)):
                continue
            for place in search_places(area):
                add(index, (place, out[index]["rank"], night, round(c, 2)))
        # where exactly, for the hints and the tracker: zone -> object ->
        # (chance per search of such an object, night only, hides there
        # itself - not only along with the one hiding)
        for (index, cat, scene, night), c in where.items():
            if night and where.get((index, cat, scene, False)):
                continue
            out[index]["spots"].setdefault((area, cat), {})[scene] = (
                round(c, 2), night, (index, cat, scene) in led)

    by_script = {}
    for r in param:
        if r[yr.SHARED_IN_PARAM] in medal:
            by_script.setdefault(r[0], medal[r[yr.SHARED_IN_PARAM]])
    # the crosswalk fight (ANT, 2026-12-05): ten red lights crossed and this
    # Yo-kai attacks - Snartle, or the plan's pick with YSpR. A route of its
    # own, "crosswalk", which the apworld keeps OUT of logic (ANT, 2026-12-06:
    # "hors logique mais accessible"; make_apworld.CROSSWALK_IN_LOGIC)
    cross = by_script.get((plan or {}).get("crosswalk")
                          or yr.CROSSWALK_VANILLA)
    if cross is not None:
        add(cross, (CROSSWALK, 0, False, 100.0))
    # the daily fights (ANT, 2026-12-26/27): the battles whose Yo-kai this
    # is - the plan's picks with YSpR, the base game's nine else. The
    # apworld gives it each fight's way in (make_apworld.daily_ok).
    daily = (plan or {}).get("daily") or yr.DAILY_VANILLA
    for battle, script in sorted(daily.items()):
        index = by_script.get(script)
        if index is not None:
            out[index].setdefault("daily", []).append(battle)
    evolve = (plan or {}).get("evolve")
    for base_script, level, target in (extra["evolve"] if evolve is None
                                       else evolve):
        a, b = by_script.get(base_script), by_script.get(target)
        if a is not None and b is not None and a != b:
            out[b]["from"].append(a)
            # the level it evolves at: the apworld waits for its chapter
            # (evolutions.chapter_for_level, 2026-12-05)
            levels = out[b].setdefault("levels", {})
            levels[a] = min(levels.get(a, level), level)
    # every fusion, the base game's results or the plan's (ANT, 2026-12-24:
    # fusions in logic with or without Fusion Randomization)
    if extra.get("fusion"):
        import evolutions
        for ka, a, kb, b, result in evolutions.fusions(extra, plan):
            r = by_script.get(result)
            if r is None or ka != evolutions.YOKAI:
                continue
            ia = by_script.get(a)
            ib = by_script.get(b) if kb == evolutions.YOKAI else None
            item = b if kb == evolutions.ITEM else None
            if ia is None or (kb == evolutions.YOKAI and ib is None):
                continue
            out[r]["fused"].append((ia, ib, item))
    legend_name = os.path.basename(yr.LEGEND[0])
    if legend_name in raw:
        for row in _rows(raw[legend_name], yr.LEGEND[1]):
            index = by_script.get(row[yr.YOKAI_IN_LEGEND])
            seals = [by_script.get(row[yr.FIRST_SEAL + i * yr.SEAL_STRIDE])
                     for i in range(yr.SEALS)]
            if index is not None and None not in seals:
                out[index]["seals"] = seals
    if trigger == "befriended":
        for e in out.values():
            if not e["catchable"]:
                e["routes"] = []          # met, never befriended
    return out


# ---- the PopTracker spawn panel (ANT, 2026-11-30) ----------------------------
#
# Per map, the places a Yo-kai is met, named the way the game groups them -
# mtwildwood's "Zone N" is the watchmap's category N, a group of search
# points - plus the wanderers. A SLOT is one Yo-kai of the base game in one
# zone of a map: YSpR turns every appearance of a Yo-kai in a zone into one
# other Yo-kai of the same rank, so the slot, its rank and its chance stay
# put while its occupant changes with the seed. The pack is built from
# slots(); the seed says who holds each (slot_holders).

RANKS = "EDCBAS"
# The search spots of a map with one watchmap category - 0 (the alleys, the
# waterway, the construction site...). 0 is the wanderers' zone in a slot,
# and on 2026-12-02 (ANT: "are there other maps with Yo-kai spots?") the two
# turned out to share it: the alleys' search spots read as "Wandering", with
# no pins and the wrong chances. A slot gives them this number instead.
SEARCH0 = 100


def watch_cat(zone):
    """A slot's zone -> its watchmap category."""
    return 0 if zone == SEARCH0 else zone


def _vanilla_rows(raw, area):
    name = yr.encounter_names(raw)[area]
    chara = [r[yr.YOKAI_IN_ENC] for r in _rows(raw[name], yr.ENC_TABLE)]
    members = {}
    for t in _rows(raw[name], "ENCOUNT_TABLE"):
        members[t[0]] = sorted({chara[i] for i in t[1:5]
                                if i != NONE and i < len(chara)})
    return chara, members


def slots(model):
    """The base game's slots: [{"key", "area", "zone", "script", "rank",
    "chance", "night", "name"}], "zone" 0 for the wanderers."""
    raw = yr.raw_from_model(model)
    extra = model["extra"]
    param = _rows(raw[os.path.basename(yr.PARAM[0])], yr.PARAM[1])
    base = {r[yr.SHARED_IN_BASE]: r for r in
            _rows(raw[os.path.basename(yr.BASE[0])], yr.BASE[1])}
    shared_of, shown = {}, set()
    for r in param:
        shared_of.setdefault(r[0], r[yr.SHARED_IN_PARAM])
        if r[yr.SHOWN_IN_PARAM]:
            shown.add(r[yr.SHARED_IN_PARAM])
    out = []
    for area in yr.encounter_names(raw):
        _chara, members = _vanilla_rows(raw, area)
        wild = set(extra["reach"].get(area, ()))
        # (zone, script) -> [chance, night, per search]: the chance is the
        # Yo-kai's weight among those of the spot (ANT, 2026-12-24); "per
        # search" is the old number (the preset's chance that anybody shows
        # times that weight, 100 for a wanderer), which YSpR still sorts
        # rare places by (place_chances)
        found = {}
        locked = wander_lock(extra, area)
        lock_of = {}                   # wanderer script -> door rank
        place_of = {}                  # wanderer script -> its places
        wplaces = wander_places(extra, area)
        shares = {}
        for _place, _rank, share in wander_shares(
                extra, area, {k: set(v) for k, v in members.items()},
                wild) or ():
            for script, c in share.items():
                shares[script] = max(shares.get(script, 0.0), c)
        for key in extra["wander"].get(area, ()):
            if key in wild:
                for script in members.get(key, ()):
                    found[(0, script)] = [round(shares.get(script, 100.0), 1),
                                          False, 100.0]
                    rank = locked.get(key, 0)
                    lock_of[script] = min(lock_of.get(script, rank), rank)
                    place_of.setdefault(script, set()).update(
                        p for p, _r in wplaces.get(key, {(area, 0)}))
        wm = extra["watchmap"].get(area)
        best, per_search = {}, {}
        for time, _weather, off, count, pct in (wm or {}).get("configs", ()):
            for cat, doff, dn in wm["blocks"][off:off + count]:
                data = wm["data"][doff:doff + dn]
                total = sum(w for _k, w in data) or 1
                shown_w = sum(w for k, w in data
                              if k in wild and members.get(k)) or 1
                here, old = {}, {}
                for key, weight in data:
                    if key in wild:
                        for script in members.get(key, ()):
                            here[script] = here.get(script, 0.0) + \
                                100.0 * weight / shown_w
                            old[script] = old.get(script, 0.0) + \
                                pct * weight / total
                for script, c in here.items():
                    k = (cat, script, time == NIGHT)
                    best[k] = max(best.get(k, 0.0), c)
                    per_search[k] = max(per_search.get(k, 0.0), old[script])
        for (cat, script, night), c in best.items():
            if night and best.get((cat, script, False)):
                continue
            found[(cat or SEARCH0, script)] = [
                round(c, 1), night,
                round(per_search.get((cat, script, night), 0.0), 1)]
        rows = []
        for (zone, script), (chance, night, search) in found.items():
            s = shared_of.get(script)
            if s not in shown or s not in base:
                continue
            rows.append({"key": f"{area}|{zone}|{script:08x}", "area": area,
                         "zone": zone, "script": script,
                         "rank": base[s][yr.RANK_IN_BASE],
                         "chance": chance, "night": night,
                         "search": search,
                         # a wanderer only behind a Watch-rank door
                         "lock": 0 if zone else lock_of.get(script, 0),
                         # where it is met: the map, or the Waterway's
                         # regions (each priced on its own)
                         "places": (search_places(area) if zone else
                                    sorted(place_of.get(script, {area})))})
        rows.sort(key=lambda r: (r["zone"] or 99, r["rank"], -r["chance"],
                                 r["script"]))
        count = {}
        places = watch_zones().get(area, {})
        for r in rows:
            group = (r["zone"], r["rank"])
            count[group] = count.get(group, 0) + 1
            where = (("Search spots" if r["zone"] == SEARCH0
                      else f"Zone {r['zone']}") if r["zone"] else "Wandering")
            if r["lock"]:
                where += f" - behind rank {RANKS[r['lock']]} door"
            pct =f"{r['chance']:g}%" + (", night" if r["night"] else "")
            # 2026-12-02 (ANT: "Zone 5 41.7% and Zone 6 41.7% - how to tell
            # them apart?"): where the zone's search points are on the map
            zone = (places.get(str(watch_cat(r["zone"]))) or {}) \
                if r["zone"] else {}
            r["place"] = zone.get("place", "")
            if zone.get("name"):
                # ANT named it (zone_namer.py): his name instead of the
                # number, with what is searched there
                where = zone["name"]
                r["place"] = zone.get("what", "")
            r["where"] = where
            r["short"] = f"Rank {RANKS[r['rank']]} {count[group]} ({pct})"
            r["name"] = (f"{where} ({r['place']}) - {r['short']}"
                         if r["place"] else f"{where} - {r['short']}")
        out += rows
    return out


_WATCH_ZONES = None


def watch_zones():
    """research/watch_zones.json (watch_points.py): map -> zone -> its
    search points ("pins") and where they are ("place"); {} without it."""
    global _WATCH_ZONES
    if _WATCH_ZONES is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                            "research", "watch_zones.json")
        try:
            with open(path, encoding="utf-8") as f:
                _WATCH_ZONES = json.load(f)
        except (OSError, ValueError):
            _WATCH_ZONES = {}
    return _WATCH_ZONES


def place_chances(model):
    """(zone, base-game script id) -> its best chance there, any zone of the
    map or wandering (100): how YSpR tells a rare place from a common one.
    Per search, as before 2026-12-24 (slots' "search"), so YSpR draws the
    same world."""
    out = {}
    for s in slots(model):
        k = (s["area"], s["script"])
        out[k] = max(out.get(k, 0.0), s.get("search", s["chance"]))
    return out


def slot_holders(model, plan, slot_list=None):
    """slot key -> the Medallium index of the Yo-kai holding it this seed."""
    raw = yr.raw_from_model(model)
    modded = dict(raw)
    if plan:
        modded.update(yr.apply_plan(raw, plan, structural=False))
    param = _rows(modded[os.path.basename(yr.PARAM[0])], yr.PARAM[1])
    shared_of, medal = {}, {}
    for r in param:
        shared_of.setdefault(r[0], r[yr.SHARED_IN_PARAM])
        if r[yr.SHOWN_IN_PARAM]:
            medal.setdefault(r[yr.SHARED_IN_PARAM], r[MEDAL_IN_PARAM])
    out = {}
    cache = {}
    for s in slot_list if slot_list is not None else slots(model):
        area = s["area"]
        if area not in cache:
            name = yr.encounter_names(raw)[area]
            cache[area] = (_rows(raw[name], yr.ENC_TABLE),
                           _rows(modded[name], yr.ENC_TABLE))
        before, after = cache[area]
        for a, b in zip(before, after):
            if a[yr.YOKAI_IN_ENC] == s["script"]:
                index = medal.get(shared_of.get(b[yr.YOKAI_IN_ENC]))
                if index is not None:
                    out[s["key"]] = index
                break
    return out


def main(argv):
    if argv[:1] == ["--extra"]:
        model = yr.load_model()
        model["extra"] = model_extra()
        with open(yr.MODEL, "w", encoding="utf-8") as f:
            json.dump(model, f, separators=(",", ":"))
        x = model["extra"]
        print(f"extra: {len(x['wander'])} wandering maps, "
              f"{len(x['watchmap'])} watchmaps, {len(x['evolve'])} "
              f"evolutions -> {yr.MODEL}")
        return 0
    model = yr.load_model()
    out = entries(model)
    routed = sum(1 for e in out.values() if e["routes"])
    print(f"{len(out)} entries, {routed} with a wild route in the base game")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
