"""Randomize Warp: the door graph, walked (shipped in the apworld).

Reads warp_data.json (make_warp_data.py) and nothing else, so the
generator can run it. Three things:

  shuffle(rng, data)          a coupled shuffle of the pool's doors, every
                              end reached from Nate's house and every place
                              able to get back, everything in hand
  Graph(data, links, ...)     the doors as they are in a seed
  Graph.progress(rank, items) how far the story goes with these items:
                              chapters finished, places reached by day and
                              by night, quests whose every step is there

The rules are door_model_check.py's (ANT, 2026-12-14): a map's cells say
what each way in reaches (Chasles inside a map: a door reached is its
arrival reached); a route is walked all by day or all by night, night once
chapter 4 is finished; a chapter is finished when its phases have fired,
each at its place, a story lock at its rank; a quest's checks want every
step. On top of that, for a seed (ANT, 2026-12-13): a map is walked only
once its chapter is in logic, its base-game chapter minus the YAML's
"Area in logic from Chapter" (never below 1; chapter 1 itself is the base
game's own), and only with the items no way into it goes without. The school
is two places (ANT, 2026-12-20): open by day, and by night shut by the game
until its own chapter, whatever the YAML says, its keys asked for.
"""
RANKS = "EDCBAS"
OLD_MANSION_KEY = "Old Mansion Key"
NIGHT_AFTER = 4                 # night opens once chapter 4 is finished


def compile_cond(value):
    """a cell -> [[atom, ...], ...], any one list, all its atoms; atoms are
    ("r", rank index), ("n",), ("d",), ("i", item name); [[]] is free"""
    if value in (None, "ok"):
        return [[]]
    if value == "no":
        return []
    out = []
    for alt in value.split("|"):
        atoms = []
        for a in alt.split("&"):
            if a.startswith("rank:"):
                atoms.append(("r", RANKS.index(a[5:])))
            elif a == "night":
                atoms.append(("n",))
            elif a == "day":
                atoms.append(("d",))
            elif a == "key":
                atoms.append(("i", OLD_MANSION_KEY))
            elif a.startswith("item:"):
                atoms.append(("i", a[5:]))
            else:
                raise ValueError(value)
        out.append(atoms)
    return out


def holds(cond, rank, night, items):
    for alt in cond:
        for atom in alt:
            k = atom[0]
            if k == "r":
                if atom[1] > rank:
                    break
            elif k == "n":
                if not night:
                    break
            elif k == "d":
                if night:
                    break
            elif atom[1] not in items:
                break
        else:
            return True
    return False


def cond_items(cond):
    return {a[1] for alt in cond for a in alt if a[0] == "i"}


class Result:
    """what a set of items reaches (Graph.progress)"""
    __slots__ = ("done", "day", "night", "maps_day", "maps_night", "any",
                 "quests")

    def __init__(self, done, day, night, maps_day, maps_night, quests):
        self.done = done
        self.day, self.night = day, night
        self.maps_day, self.maps_night = maps_day, maps_night
        self.any = day | night
        self.quests = quests


def with_character(data, character):
    """warp_data as a run of this child sees it: Katie starts from her house
    and walks her own phases of the story (ANT, 2026-12-15). Only this
    child's house keeps its door to Uptown: the other one's is shuffled."""
    own = data.get(character) if character != "nate" else None
    out = dict(data)
    if own:
        out.update(own)
    home = set((data.get("homes") or {}).get(character, ()))
    out["pool"] = [k for k in data["pool"] if k not in home]
    return out


class Graph:
    def __init__(self, data, links=None, area_offset=0, gates=None):
        """links: {"map|door": "map|door"}, the end a door now lands at
        (None: the base game). gates: chapter -> the items the story needs
        to finish it (make_apworld GATES). `data` is warp_data, or for a run
        as Katie with_character(warp_data, "katie")."""
        self.data = data
        self.offset = area_offset
        self.gates = {int(k): tuple(v) for k, v in (gates or {}).items()}
        self.maps = data["maps"]
        self.hours = data["hours"]
        self.lands = {}
        for k, (m, e) in data["lands"].items():
            self.lands[k] = (m, e)
        arrive = data.get("arrive", {})
        for k, y in (links or {}).items():
            m, d = arrive.get(y, y).split("|", 1)
            self.lands[k] = (m, d)
        self.entries = {m: set(v["entries"]) for m, v in self.maps.items()}
        self.inner, self.spots, self.items_of = {}, {}, {}
        for m in self.maps:
            used = set()
            inner = {}
            for e, lst in data["inner"].get(m, {}).items():
                inner[e] = [(d, compile_cond(c)) for d, c in lst]
                for _d, c in inner[e]:
                    used |= cond_items(c)
            spots = {}
            for e, lst in data["spots"].get(m, {}).items():
                spots[e] = [(s, compile_cond(c)) for s, c in lst]
                for _s, c in spots[e]:
                    used |= cond_items(c)
            self.inner[m], self.spots[m] = inner, spots
            self.items_of[m] = tuple(sorted(used))
        self.doors = {m: data["doors"].get(m, []) for m in self.maps}
        self._closure = {}
        self.items = set(i for v in self.items_of.values() for i in v)
        for v in self.maps.values():
            self.items |= set(v["needs"])
            self.items |= set(v.get("night", {}).get("needs", ()))
        for v in self.gates.values():
            self.items |= set(v)
        # a door the mod gates by an item (the museum's, the Museum Ticket)
        self.door_items = {k: tuple(v) for k, v in
                           data.get("door_items", {}).items()}
        # a door that opens with a chapter of the story, wherever it leads:
        # Mount Wildwood's lift (2026-12-19)
        self.door_chapter = data.get("door_chapter", {})
        # Randomize Warp: a place's hours and item gate go with it, to the
        # door that leads there now; a door landing before a Watch Lock asks
        # for its rank (place_gates, ANT 2026-12-15)
        self.door_rank = {}
        # the story's door rows follow their place too (warp_patch.move_story,
        # ANT 2026-12-24: Eddie's house): a step at "B|@door:B" happens at the
        # door that leads where B did
        self.story_spot = {}
        self.night_lands = {}
        if links:
            moved = {k for _t, _p, _k, k in data.get("story_doors", ())}
            mirrors = mirror_doors(data)
            for k, y in links.items():
                b = data["partner"].get(y)
                if b in moved and k not in mirrors:
                    bm, bd = b.split("|", 1)
                    km, kd = k.split("|", 1)
                    self.story_spot[f"{bm}|@door:{bd}"] = (f"{km}|@door:{kd}",
                                                           km)
        if links:
            self.hours = dict(self.hours)
            partner, pockets = data["partner"], data.get("pockets", {})
            for k in links:
                self.hours.pop(k.split("|", 1)[1], None)
                self.door_items.pop(k, None)
            for k, y in links.items():
                b = partner.get(y)
                if b:
                    h = data["hours"].get(b.split("|", 1)[1])
                    if h:
                        self.hours[k.split("|", 1)[1]] = h
                    gate = data.get("door_items", {}).get(b)
                    if gate:
                        self.door_items[k] = tuple(gate)
                if y in pockets:
                    self.door_rank[k] = pockets[y]
            # a telemirror keeps its own hours (the museum's: by night) on
            # top of its place's: a mirror to a place shut by night leads
            # nowhere the logic counts
            for mirror in mirror_doors(data):
                if mirror not in links:
                    continue
                door = mirror.split("|", 1)[1]
                own = data["hours"].get(door)
                placed = self.hours.get(door)
                if own and placed and own != placed:
                    self.lands.pop(mirror, None)
                elif own:
                    self.hours[door] = own
            # the door leading to the museum's front door: by night it lands
            # at the inside mirror (the museum is no longer shut by night)
            night = (data.get("mirrors") or {}).get("night", {})
            for k, y in links.items():
                b = partner.get(y)
                if b in night and k not in mirror_doors(data):
                    self.night_lands[k] = tuple(night[b])
                    self.hours.pop(k.split("|", 1)[1], None)
        for v in self.door_items.values():
            self.items |= set(v)
        self.check_spots = data["checks"]
        self.check_time = {int(k): v for k, v in data["check_time"].items()}
        self.needs_night = set(data["needs_night"])
        self.check_chapter = {int(k): v for k, v in
                              data.get("check_chapter", {}).items()}
        self.quest_of = {}
        for n, (ids, _steps) in enumerate(data["quests"]):
            for i in ids:
                self.quest_of[i] = n
        self.medal = data["medallium"]
        self.creature_spots = data.get("creature_spots", {})

    # --- inside one map --------------------------------------------------
    def closure(self, m, e, rank, night, items):
        """(doors stood at, spots reached) from entry e of map m"""
        sig = tuple(i in items for i in self.items_of[m])
        key = (m, e, rank, night, sig)
        hit = self._closure.get(key)
        if hit is not None:
            return hit
        inner, entries = self.inner[m], self.entries[m]
        hours = self.hours
        shut = "day" if night else "night"
        seen, todo, doors = {e}, [e], set()
        while todo:
            x = todo.pop()
            if x[0] != "@" and hours.get(x) != shut:
                doors.add(x)
            for d, c in inner.get(x, ()):
                if d in doors or hours.get(d) == shut:
                    continue
                if holds(c, rank, night, items):
                    doors.add(d)
                    if d in entries and d not in seen:
                        seen.add(d)
                        todo.append(d)
        spots = set()
        sp = self.spots[m]
        for x in seen:
            for s, c in sp.get(x, ()):
                if s not in spots and holds(c, rank, night, items):
                    spots.add(s)
        for d in doors:
            spots.add(f"{m}|@door:{d}")
        hit = (frozenset(doors), frozenset(spots))
        self._closure[key] = hit
        return hit

    # --- the whole town ----------------------------------------------------
    def land(self, key, night):
        """where a door leads, by night or by day (the museum's door by
        night: its inside mirror, 2026-12-24)"""
        if night and key in self.night_lands:
            return self.night_lands[key]
        return self.lands.get(key)

    def enterable(self, m, chapter, items, night=False):
        v = self.maps[m]
        if night and "night" in v:
            v = v["night"]
            return v["chapter"] <= chapter and \
                all(i in items for i in v["needs"])
        want = v["chapter"] if chapter <= 1 else \
            max(1, v["chapter"] - self.offset)
        return want <= chapter and all(i in items for i in v["needs"])

    def event_starts(self, chapter, items, night=False):
        """Yo-kai World, from its lift scene: the story takes the player
        there, at its own chapter whatever "Area in logic from Chapter" says
        - no door leads there earlier (2026-12-19)"""
        return [tuple(s) for s in self.data["event_starts"]
                if self.maps[s[0]]["chapter"] <= chapter
                and self.enterable(s[0], chapter, items, night)]

    def walk(self, rank, night, items, chapter):
        """(maps, spots) one walk reaches, all by day or all by night, from
        Nate's house (and Yo-kai World's lift scene, once in logic)"""
        start = [tuple(s) for s in self.data["start"]]
        start += self.event_starts(chapter, items, night)
        # a Mirapo woken at its chapter: the warp button goes there
        start += [(m, e) for m, e, c in self.data.get("mirapo_starts", ())
                  if chapter >= c and self.enterable(m, chapter, items,
                                                     night)]
        seen, todo = set(start), list(start)
        spots = set()
        while todo:
            m, e = todo.pop()
            doors, got = self.closure(m, e, rank, night, items)
            spots |= got
            for d in doors:
                gate = self.door_items.get(f"{m}|{d}")
                if gate and not all(i in items for i in gate):
                    continue
                if self.door_rank.get(f"{m}|{d}", 0) > rank or \
                        self.door_chapter.get(f"{m}|{d}", 0) > chapter:
                    continue
                nxt = self.land(f"{m}|{d}", night)
                if nxt and nxt not in seen and nxt[1] in self.entries.get(
                        nxt[0], ()) and self.enterable(nxt[0], chapter,
                                                       items, night):
                    seen.add(nxt)
                    todo.append(nxt)
        return frozenset(m for m, _e in seen), frozenset(spots)

    def traps(self, rank, night, items, chapter):
        """the places one reaches in this state and cannot walk back to
        Nate's house from in the same state (ANT, 2026-12-15: Wildwood's
        door 1 lands above a one-way drop to doors 2 and 4, door 2 waits for
        a rank and door 4 opens a dead end: no way back). A place is an
        entry of a map, also one walked to inside the map (standing at a
        door one reached on foot is standing at that door's entry)."""
        start = [tuple(s) for s in self.data["start"]]
        start += self.event_starts(chapter, items, night)
        seen, todo, rev = set(start), list(start), {}
        while todo:
            node = todo.pop()
            m, e = node
            doors, _got = self.closure(m, e, rank, night, items)
            nxts = set()
            for d in doors:
                if d != e and d in self.entries[m]:
                    nxts.add((m, d))
                gate = self.door_items.get(f"{m}|{d}")
                if gate and not all(i in items for i in gate):
                    continue
                if self.door_rank.get(f"{m}|{d}", 0) > rank or \
                        self.door_chapter.get(f"{m}|{d}", 0) > chapter:
                    continue
                nxt = self.land(f"{m}|{d}", night)
                if nxt and nxt[1] in self.entries.get(nxt[0], ()) and \
                        self.enterable(nxt[0], chapter, items, night):
                    nxts.add(nxt)
            for nxt in nxts:
                rev.setdefault(nxt, set()).add(node)
                if nxt not in seen:
                    seen.add(nxt)
                    todo.append(nxt)
        back, todo = set(start), list(start)
        while todo:
            n = todo.pop()
            for p in rev.get(n, ()):
                if p not in back:
                    back.add(p)
                    todo.append(p)
        return seen - back

    def all_traps(self):
        """{(chapter, rank, night, with items): places trapped}, every state
        a run passes through: chapters 1-12, each at the ranks that can be
        in it (the story's own rank to have got there, and up), by day (and
        by night from chapter 5), with only the items the chapters behind
        asked for and with every item"""
        out, done = {}, {}
        for chapter in range(1, 13):
            least = set()
            for ch, need in self.gates.items():
                if ch < chapter:
                    least |= set(need)
            for full in (False, True):
                items = self.items if full else least
                # chapters that open the same maps walk the same
                opens = [frozenset(m for m in self.maps
                                   if self.enterable(m, chapter, items, n))
                         for n in (False, True)]
                for rank in range(story_rank(chapter), 6):
                    for night in (False, True) if chapter > NIGHT_AFTER \
                            else (False,):
                        maps = opens[night]
                        key = (maps, rank, night, frozenset(items))
                        if key not in done:
                            done[key] = self.traps(rank, night, items,
                                                   chapter)
                        if done[key]:
                            out[(chapter, rank, night, full)] = done[key]
        return out

    # --- the story -----------------------------------------------------------
    def story(self, spots, maps, rank, items):
        """chapters finished (door_model_check.story_progress), each only
        with the items its end needs (gates)"""
        flags = set(self.data["given"])
        for n, (ch, phases, end) in enumerate(self.data["story"]):
            fired, moved = set(), True
            while moved:
                moved = False
                for ph, lock, need, sets, rows, pmaps in phases:
                    if ph in fired or lock > rank:
                        continue
                    if not all(f in flags for f in need):
                        continue
                    if self.story_spot and any(r in self.story_spot
                                               for r in rows):
                        pmaps = [self.story_spot[r][1] if r in self.story_spot
                                 else x for r, x in zip(rows, pmaps)] \
                            if len(rows) == len(pmaps) else pmaps
                        rows = [self.story_spot.get(r, (r,))[0] for r in rows]
                    if rows:
                        if not any(r in spots for r in rows):
                            continue
                    elif pmaps and not any(x in maps for x in pmaps):
                        continue
                    fired.add(ph)
                    flags.update(sets)
                    moved = True
            if end not in fired or \
                    not all(i in items for i in self.gates.get(ch, ())):
                return n
        return len(self.data["story"])

    def quests_ok(self, spots, maps):
        out = set()
        for ids, steps in self.data["quests"]:
            ok = True
            for need, places, extra in steps:
                met = [any(s in spots for s in alts) for alts in places]
                if need == "any":
                    if not (any(met) or any(x in maps for x in extra)):
                        ok = False
                        break
                elif not all(met):
                    ok = False
                    break
            if ok:
                out.update(ids)
        return out

    def progress(self, rank, items):
        """Result for this rank (0-5) and these items (a set of names)"""
        done = 0
        while True:
            chapter = done + 1
            md, sd = self.walk(rank, False, items, chapter)
            if done >= NIGHT_AFTER:
                mn, sn = self.walk(rank, True, items, chapter)
            else:
                mn, sn = frozenset(), frozenset()
            n = self.story(sd | sn, md | mn, rank, items)
            if n <= done:
                break
            done = n
        return Result(done, sd, sn, md, mn, self.quests_ok(sd | sn, md | mn))

    # --- what a check wants ------------------------------------------------
    def check_ok(self, res, game_id, chapter=None):
        """the check's place is reached at its time, and, for a quest's
        check, every step of the quest; a stand an event puts there (the
        festival's) waits for its chapter, whatever "Area in logic from
        Chapter" says. None: the check has no place in the door model (the
        caller keeps its own rule). `chapter`: the one the player is in, when
        it is not the one after those finished."""
        where = self.check_spots.get(str(game_id))
        if where is None:
            return None
        if self.check_chapter.get(game_id, 0) > (chapter or res.done + 1):
            return False
        t = self.check_time.get(game_id)
        pool = res.day if t == "day" else res.night if t == "night" \
            else res.any
        if game_id in self.needs_night and res.done < NIGHT_AFTER:
            return False
        if not any(s in pool for s in where):
            return False
        if game_id in self.quest_of and game_id not in res.quests:
            return False
        return True

    def map_ok(self, res, area, night, places=True):
        """a Yo-kai of this map: one of its Medallium places (`places`), else
        the map at all - a bug's way, or the part of it the bugs and fish are
        in (creature_spots); by night when it only comes out then.
        "t100d00@east", a part of the waterway in the Medallium logic, is
        the waterway (any of its places: the door model does not split it).
        A place that is another one by night (the school) has its Yo-kai
        then: by day there is nobody to meet"""
        night = night or "night" in self.maps.get(area.split("@", 1)[0], ())
        spots = res.night if night else res.any
        maps = res.maps_night if night else (res.maps_day | res.maps_night)
        mine = (self.medal if places else self.creature_spots).get(area)
        if mine is None and "@" in area:
            area = area.split("@", 1)[0]
            mine = self.medal.get(area) if places else None
        if mine:
            return any(s in spots for s in mine)
        # a floor reached by lift is its building's ground floor
        return self.data.get("lifts", {}).get(area, area) in maps


# --- the shuffle -------------------------------------------------------------
def _reach_all(g, rank=5, night=True):
    """map -> entry -> doors walked to, every item in hand, at this rank,
    by day (and by night if `night`)"""
    items = g.items
    out = {}
    for m in g.maps:
        out[m] = {}
        for e in g.entries[m]:
            d1, _s = g.closure(m, e, rank, False, items)
            if night:
                d1 = d1 | g.closure(m, e, rank, True, items)[0]
            out[m][e] = d1
    return out


# The rank the base game's story has at each chapter (door model, warps
# vanilla: ranks E/D finish 6 chapters, C 7, B 9, A 11): a shuffle is grown
# at that rank, so a chapter never asks for more Watch than the base game
VANILLA_DONE = (6, 6, 7, 9, 11, 11)


def story_rank(chapter):
    """the lowest rank that finishes the chapters before this one"""
    for r, done in enumerate(VANILLA_DONE):
        if done >= chapter - 1:
            return r
    return 5


def _walk(links, lands, reach, start, arr=None):
    arr = arr or {}
    seen, todo = {start}, [start]
    while todo:
        a, e = todo.pop()
        for d in reach[a].get(e, ()):
            x = f"{a}|{d}"
            nxt = links.get(x)
            nxt = arr.get(nxt, nxt) if nxt else lands.get(x)
            if nxt and nxt not in seen and nxt[1] in reach.get(nxt[0], {}):
                seen.add(nxt)
                todo.append(nxt)
    return seen


def _check(links, ends, lands, reach, start, back=False, arr=None):
    """every end's door reached from Nate's house; with `back`, every place
    able to walk back too - not asked for: Randomize Warp forces the Mirapo
    Warp Button on, the way home from anywhere (ANT, 2026-12-13)"""
    there = _walk(links, lands, reach, start, arr)
    usable = {f"{a}|{d}" for a, e in there for d in reach[a].get(e, ())}
    if any(x not in usable for x in ends):
        return False
    if not back:
        return True
    step = {}
    for a, e in there:
        out = set()
        for d in reach[a].get(e, ()):
            x = f"{a}|{d}"
            nxt = links.get(x) or lands.get(x)
            if nxt and nxt[1] in reach.get(nxt[0], {}):
                out.add(nxt)
        step[(a, e)] = out
    rev = {}
    for n, outs in step.items():
        for m in outs:
            rev.setdefault(m, set()).add(n)
    back, todo = {start}, [start]
    while todo:
        n = todo.pop()
        for m in rev.get(n, ()):
            if m not in back:
                back.add(m)
                todo.append(m)
    return all(n in back for n in there)


def layer(data, m, offset):
    """the chapter a map is in logic from (Graph.enterable)"""
    c = data["maps"][m]["chapter"]
    return c if c <= 1 else max(2, c - offset)


def shuffle(rng, data, offset=0, gates=None, tries=200, why=None):
    """{"map|door": "map|door"} coupled (a door leads to its partner's
    spot, the partner back), or None.

    Grown from Nate's house chapter by chapter (ANT, 2026-12-13: a place in
    logic is reached through places in logic only, "rings around Uptown"):
    while a map in logic at the current chapter has an end not reached yet,
    an open end - a shuffled door one can walk to, through maps in logic -
    is joined to it; a dead end (a one-door shop) only ever hangs on an open
    end, and the last open end is never spent on a dead end while ends of
    the chapter remain. Then the next chapter. What is left open at the end
    is joined at random. Kept if, everything in hand, every end is reached
    from Nate's house and can get back, and the story can be finished."""
    g = Graph(data)
    reach = _reach_all(g)
    # the walk of each chapter: at the base game's rank, by night from
    # chapter 5
    by_chapter = {}
    for chapter in range(1, 13):
        key = (story_rank(chapter), chapter > NIGHT_AFTER)
        if key not in by_chapter:
            by_chapter[key] = _reach_all(g, *key)
        by_chapter[chapter] = by_chapter[key]
    ends = list(data["pool"])
    shuffled = set(ends)
    fixed = {k: v for k, v in g.lands.items() if k not in shuffled}
    start = tuple(data["start"][0])
    level = {m: layer(data, m, offset) for m in data["maps"]}
    # an end only a chapter opens is no way on before it
    late = data.get("door_chapter", {})

    def end_level(x):
        return max(level[x.split("|")[0]], late.get(x, 0))
    all_checks = [int(i) for i in data["checks"]]

    def to_node(x):
        m, d = x.split("|", 1)
        return (m, d)

    # where a door joined to an end really lands (an end whose way back
    # lands off its door, data["arrive"])
    arrive = data.get("arrive", {})
    arr = {to_node(k): to_node(v) for k, v in arrive.items()}

    def land(x):
        return to_node(arrive.get(x, x))

    # ANT, 2026-12-15 ("plein de trucs pas mélangés, comme l'Everymart"):
    # no door is joined back to its own partner
    partner = data["partner"]

    # an end whose place refuses (hours, an item, a Watch Lock's rank) is
    # only given to a door of a map that can refuse (place_gates)
    gate_doors = {r[3] for r in data.get("place_rows", ())}
    gate_doors |= set(data.get("door_items", {}))
    gate_doors |= {k for k in ends
                   if k.split("|", 1)[1] in data["hours"]}
    gated = {y for y in ends if partner.get(y) in gate_doors}
    gated |= set(data.get("pockets", {}))
    can_refuse = set(data.get("gateable", ())) if "gateable" in data \
        else {k.split("|")[0] for k in ends}
    no_refusal = set(data.get("no_refusal", ()))

    def refuses(x):
        return x.split("|")[0] in can_refuse and x not in no_refusal

    def fits(x, y):
        return (y not in gated or refuses(x)) and \
            (x not in gated or refuses(y)) and partner.get(x) != y

    def walk_in(links, nodes, chapter):
        """nodes reached from `nodes` through maps in logic"""
        here = by_chapter[chapter]
        seen, todo = set(nodes), list(nodes)
        while todo:
            a, e = todo.pop()
            for d in here[a].get(e, ()):
                x = f"{a}|{d}"
                if late.get(x, 0) > chapter:
                    continue
                nxt = links.get(x)
                nxt = arr.get(nxt, nxt) if nxt else fixed.get(x)
                if nxt and nxt not in seen and \
                        nxt[1] in reach.get(nxt[0], {}) and \
                        level[nxt[0]] <= chapter:
                    seen.add(nxt)
                    todo.append(nxt)
        return seen

    def opened_from(nodes, chapter=12):
        here = by_chapter[chapter]
        return {f"{a}|{d}" for a, e in nodes for d in here[a].get(e, ())
                if f"{a}|{d}" in shuffled
                and late.get(f"{a}|{d}", 0) <= chapter}

    # what each end opens without a shuffled door, in maps of its chapter
    comp = {}
    for x in ends:
        c = end_level(x)
        seen = walk_in({}, {land(x)}, c)
        comp[x] = opened_from(seen, c) - {x}

    for _ in range(tries):
        links = {}
        nodes = walk_in(links, {start}, 1)
        opened = opened_from(nodes, 1)
        ok = True
        for chapter in range(1, 13):
            nodes = walk_in(links, nodes, chapter)
            opened |= opened_from(nodes, chapter)
            todo = {x for x in ends if end_level(x) <= chapter
                    and x not in opened}
            # a chapter whose ends cannot all be hung on its open ones (the
            # waterway's sections, dead ends at rank E) leaves the rest to
            # the next chapter, whose rank may open more: only the story
            # has to be on time, and problems() says whether it is
            while todo:
                free = sorted(opened - set(links))
                if not free:
                    if chapter == 12:
                        ok = False
                        if why is not None:
                            why.update(["plus de porte ouverte"])
                    break
                rng.shuffle(free)
                x = next((f for f in free if any(fits(f, y) for y in todo)),
                         None)
                if x is None:
                    if chapter == 12:
                        ok = False
                        if why is not None:
                            why.update(["pas de porte qui convienne"])
                    break
                pick = sorted(y for y in todo if fits(x, y))
                # few open ends left: an end that opens more (its other
                # doors not joined yet)
                if len(free) <= 2:
                    grow = [y for y in pick if comp[y] - set(links) - {x}]
                    if not grow and len(todo) > 1:
                        if chapter == 12:
                            ok = False
                            if why is not None:
                                why.update(["culs-de-sac"])
                        break
                    pick = grow or pick
                y = rng.choice(pick)
                links[x], links[y] = to_node(y), to_node(x)
                more = walk_in(links, {land(y)}, chapter)
                nodes |= more
                opened |= opened_from(more, chapter)
                if y not in arrive:
                    opened.add(y)
                todo -= opened
            if not ok:
                break
        if not ok:
            continue
        free = sorted(set(ends) - set(links))
        if len(free) % 2:
            continue
        for _again in range(200):
            rng.shuffle(free)
            if all(fits(x, y) for x, y in zip(free[::2], free[1::2])):
                break
        for x, y in zip(free[::2], free[1::2]):
            links[x], links[y] = to_node(y), to_node(x)
        if not all(fits(x, f"{y[0]}|{y[1]}") for x, y in links.items()):
            if why is not None:
                why.update(["liaison interdite"])
            continue
        if not _check(links, ends, fixed, reach, start, arr=arr):
            if why is not None:
                why.update(["connexité"])
            continue
        # no place one cannot walk back from (ANT, 2026-12-15): a trap's
        # way out is swapped with another link, kept when it traps less
        links = _untrap(rng, data, links, offset, gates, fits, to_node,
                        lambda t: _check(t, ends, fixed, reach, start,
                                         arr=arr))
        if links is None:
            if why is not None:
                why.update(["piège sans retour"])
            continue
        if not _check(links, ends, fixed, reach, start, arr=arr):
            if why is not None:
                why.update(["connexité"])
            continue
        out = with_mirrors(data, {k: f"{v[0]}|{v[1]}"
                                  for k, v in links.items()}, rng)
        p = problems(data, out, offset, gates, all_checks)
        if p is None:
            return out
        if why is not None:
            why.update([p])
    return None


def mirror_doors(data):
    """the telemirrors (make_warp_data.mirrors), none in an older file"""
    m = data.get("mirrors") or {}
    return set(m.get("in", {})) | set(m.get("out", ()))


def with_mirrors(data, links, rng):
    """links and the museum's telemirrors (ANT, 2026-12-24): the inside one
    where the museum's main way out goes, the outside one where a shuffled
    door the rng picks goes - one way, to a place with nothing to refuse
    (no hours, key, Watch Lock nor refusal: the mirror is no door and runs
    no trigger)"""
    m = data.get("mirrors") or {}
    if not m:
        return dict(links)
    out = dict(links)
    for mirror, main in m.get("in", {}).items():
        if main in links:
            out[mirror] = links[main]
    # the inside mirror's map (the museum's 1F) and the arrivals by night
    museum = {k.split("|")[0] for k in m.get("in", {})} | \
        {v[0] for v in m.get("night", {}).values()}
    refused = {r[3] for r in data.get("place_rows", ())}
    partner, pockets = data["partner"], data.get("pockets", {})
    calm = sorted(
        k for k, y in links.items()
        if k.split("|")[0] not in museum and y.split("|")[0] not in museum
        and partner.get(y) and partner[y].split("|")[0] not in museum
        and partner[y].split("|", 1)[1] not in data["hours"]
        and partner[y] not in data.get("door_items", {})
        and partner[y] not in refused and y not in pockets)
    for mirror in m.get("out", ()):
        if calm and links:
            out[mirror] = links[rng.choice(calm)]
    return out


def _trapped(data, links, offset, gates, before=None):
    """{(state, place)} trapped on these links and not in the base game,
    and the graph. `before`: a graph of other links, whose walks inside the
    maps are kept where the hours are the same"""
    g = Graph(data, {k: f"{v[0]}|{v[1]}" for k, v in links.items()},
              offset, gates)
    if before is not None:
        moved = {d for d in set(g.hours) | set(before.hours)
                 if g.hours.get(d) != before.hours.get(d)}
        dirty = {m for m in g.maps if any(d.startswith(f"MJ_{m}_")
                                          for d in moved)}
        g._closure = {k: v for k, v in before._closure.items()
                      if k[0] not in dirty}
    base = _vanilla_traps(data, offset, gates)
    out = set()
    for state, trapped in g.all_traps().items():
        for n in trapped - base.get(state, set()):
            out.add((state, n))
    return out, g


def _untrap(rng, data, links, offset, gates, fits, to_node, linked,
            rounds=60):
    """links with no new trap, or None: a door leaving a trapped place (or
    the link it came in by) is swapped with a random other link, the swap
    kept when it leaves fewer trapped places"""
    links = dict(links)
    bad, g = _trapped(data, links, offset, gates)
    keys = sorted(links)
    for _ in range(rounds):
        if not bad:
            return links
        (chapter, rank, night, full), (m, e) = rng.choice(sorted(bad))
        items = g.items if full else set()
        doors, _s = g.closure(m, e, rank, night, items)
        mine = [f"{m}|{d}" for d in sorted(doors) if f"{m}|{d}" in links]
        if not mine:
            # a place with no shuffled way out: the way in
            mine = [k for k in keys if links[k] == (m, e)]
        if not mine:
            return None
        x = rng.choice(mine)
        y = f"{links[x][0]}|{links[x][1]}"
        u = rng.choice(keys)
        v = f"{links[u][0]}|{links[u][1]}"
        if len({x, y, u, v}) < 4 or not (fits(x, v) and fits(u, y)):
            continue
        trial = dict(links)
        trial[x], trial[v] = to_node(v), to_node(x)
        trial[u], trial[y] = to_node(y), to_node(u)
        if not linked(trial):
            continue
        now, g2 = _trapped(data, trial, offset, gates, g)
        if len(now) <= len(bad):
            links, bad, g = trial, now, g2
    return links if not bad else None


_VANILLA_TRAPS = {}


def _vanilla_traps(data, offset, gates):
    key = (id(data), offset)
    if key not in _VANILLA_TRAPS:
        _VANILLA_TRAPS[key] = Graph(data, None, offset, gates).all_traps()
    return _VANILLA_TRAPS[key]


def problems(data, links, offset=0, gates=None, checks=None):
    """None when, every item in hand, each rank finishes as many chapters
    as in the base game and every check is in logic at rank S; else what
    fails"""
    full = Graph(data, links, offset, gates)
    # no place one cannot walk back from, but those the base game has
    # (ANT, 2026-12-15)
    base = _vanilla_traps(data, offset, gates)
    for state, trapped in full.all_traps().items():
        if trapped - base.get(state, set()):
            return "piège sans retour"
    for rank, want in enumerate(VANILLA_DONE):
        if full.progress(rank, full.items).done < want:
            return f"rang {RANKS[rank]} : histoire bloquée"
    res = full.progress(5, full.items)
    missing = [i for i in (checks or ()) if not full.check_ok(res, i)]
    if missing:
        return f"{len(missing)} checks hors logique"
    return None


def exits(data, links):
    """the doors to rewrite: [[map, door, jump_to, std_pos, rot], ...] - a
    door landing at end Y takes the exit of Y's partner in the base game"""
    out = []
    for x, y in sorted(links.items()):
        m, d = x.split("|", 1)
        jump_to, std_pos, rot = data["exits"][data["partner"][y]]
        out.append([m, d, jump_to, std_pos, rot])
    return out
