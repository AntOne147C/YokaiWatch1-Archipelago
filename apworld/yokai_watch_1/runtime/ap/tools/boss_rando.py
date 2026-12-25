"""Boss Randomization and Boss Health, the install side (ANT, 2026-12-11).

make_boss_rando.py read every boss fight out of the base game into
research/boss_rando.json; the seed's plan says which boss stands in which
fight ({fight: boss}, battle names). Applied here to the player's own tables:

  - the fight's ENCOUNT_TABLE row takes the boss's (its helpers, its camera,
    its music in field 6, and in field 5 the NAME of its battle script): the
    boss runs its own script, untouched. No script file is moved. (Before
    2026-12-12 the scripts were also moved under the fight's name, so field 5
    named a file holding ANOTHER boss's script: Dr. Nogut in chapter 3 ran
    the script of the boss put in his Inferno fight, that boss's soultimate,
    animations and stuck "You lost" - ANT, three reports.)
  - every row of the boss (itself, helpers, parts, phases) is scaled to the
    fight by one factor, so a part or a helper keeps its ratio to its boss.
    Boss Scaling "exp" (ANT, 2026-12-22, the default): a boss's level is the
    EXP its own fight gives in the base game, and the stats follow EXP^0.78
    (BASE: the slope of the base game's bosses' attack against their EXP,
    make_boss_scaling.py); boss B in fight C gets
        (EXP_C / EXP_B)^BASE * (EXP_C / EXP_first)^(exponent - BASE)
    the second term bending the whole curve when the YAML's exponent is not
    BASE (EXP_first: Slimamander's, the first boss, which never changes).
    "stats", the 2026-12-11 formula: k = CBTS / BBTS, where
        BTS = Str + Spr + Def + Spd + HP / 25
    of the fight's own boss (C) and of the boss put there (B), the main rows
    only (ANT: "le k entre le boss randomize et le boss du combat"); it broke
    with bosses whose stats are in their heads (Eyedra) and whose parts
    regenerate (Tarantutor at 21 000 HP in Hoggles' fight). A patch made
    before Boss Scaling existed names no scaling: "stats", as it was built;
  - Boss Strength: every boss row's Str/Spr/Def/Spd x the percentage;
  - the EXP, money and drops are the fight's own boss's (ANT: the end-of-fight
    menu shows the original boss's drops);
  - Boss Health: every boss row's HP x the percentage, shuffled or not;
  - the arena stays the fight's (ANT, 2026-12-13; the boss's own from
    2026-12-11, which for Chirpster's map encounter moved the whole Old
    Mansion's). No script file and no map file is written.

The second Slimamander fight follows the first: whoever took the first fight
is copied into the second fight's own rows (see make_boss_rando.py).
"""

import base64
import json
import os
import re
import struct
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "research", "boss_rando.json")
PARAM = "chara_param_0.02.cfg.bin"
COMMON_ENC = "common_enc_0.02m.cfg.bin"
HP, STATS, REWARD = 3, (4, 5, 6, 7), range(29, 35)
# ENCOUNT_TABLE: field 5 = the battle script's name, field 6 = the music
# (string offsets: "ev11_btl0150", "M28_BATTLE_BOSS01")
SCRIPT = 5
MEDAL, SHOWN = 49, 50
NONE = 0xFFFFFFFF

# A boss's attacks are left as the game has them: BOSS_PARTS_INFO (fields
# 6..10) names its commands, and their power follows the scaled stats. Three
# builds of 2026-12-11 scaled the "fixed" powers too (command field 5,
# soultimate power in skill_config): the damage ANT saw then came from the
# wrong battle script (see SCRIPT), and the scaling only made Dr. Nogut's
# Blood Refill heal 1 HP - a soultimate's power already goes with Spirit,
# which is scaled (ANT, 2026-12-12). Those tables are never written.
ATTACKS = range(6, 11)


def load():
    with open(DATA, encoding="utf-8") as f:
        return json.load(f)


def script_name(battle):
    """By full path: seq/event/ holds event scripts of the same names as the
    Infinite Inferno's battle scripts (ev11_btl0110.xq ...)."""
    return f"seq/battle/encount/{battle}.xq"


def bts(row):
    return row[4] + row[5] + row[6] + row[7] + row[HP] / 25


# Boss Scaling "exp": the base game's bosses' attack grows as EXP^0.777
# (make_boss_scaling.py, each boss's real attack - Str or Spirit after its
# commands - against chara_param 30, the EXP)
BASE_EXPONENT = 0.78
SCALINGS = ("exp", "stats")


def exp_factor(fight_exp, boss_exp, exponent, first_exp):
    """Boss Scaling "exp": the factor of every stat of a boss whose own fight
    gives boss_exp, put in a fight giving fight_exp."""
    return (fight_exp / boss_exp) ** BASE_EXPONENT * \
        (fight_exp / first_exp) ** (exponent - BASE_EXPONENT)


def check_plan(plan, data=None):
    """Problems with a {fight: boss} plan, [] when it can be applied."""
    data = data or load()
    shuffled = data["shuffled"]
    problems = []
    if sorted(plan) != sorted(shuffled) or sorted(plan.values()) != \
            sorted(shuffled):
        problems.append("the plan is not a 1:1 shuffle of the boss fights")
    if plan.get(data["maddiman"]) not in data["safe_without_script"]:
        problems.append(f"{plan.get(data['maddiman'])} cannot fight without "
                        f"its script")
    if plan.get(data["first_slimamander"]) not in data["copyable"]:
        problems.append(f"{plan.get(data['first_slimamander'])} cannot be "
                        f"copied into the second Slimamander fight")
    return problems


def draw(rng, data=None):
    """A plan: each shuffled fight gets one boss, every boss one fight, with
    the two constraints first (Maddiman's fight, the first Slimamander)."""
    data = data or load()
    shuffled = list(data["shuffled"])
    plan = {}
    plan[data["maddiman"]] = rng.choice(sorted(data["safe_without_script"]))
    left = [b for b in data["copyable"] if b not in plan.values()]
    plan[data["first_slimamander"]] = rng.choice(sorted(left))
    rest = [b for b in shuffled if b not in plan.values()]
    rng.shuffle(rest)
    for fight in shuffled:
        if fight not in plan:
            plan[fight] = rest.pop()
    return plan


def _write(buf, entry, values):
    for i, (kind, value) in enumerate(zip(entry.types, values)):
        at = entry.values_offset + 4 * i
        if kind == 2:
            struct.pack_into("<f", buf, at, float(value))
        else:
            struct.pack_into("<I", buf, at, int(value) & 0xFFFFFFFF)


NPC_MODEL = 2           # npc_set NPC_BASE: [npc id, 0, crc32(model code), ...]


# NPC_APPEAR's condition (field 3, base64 of a compiled test) that never
# holds: GetPhase() == 0x7FFFFFFF - the game's own GetPhase() == 90010 of
# t103d41 with its constant changed, as make_search_points.py does.
APPEAR_CONDITION = 3
SPEAKER = 2             # TEXT_WASHA_MAP: [text id, 0, speaker's chara_base id, ...]
NEVER_SHOWN = base64.b64encode(bytes.fromhex(
    "000000000f0535b91936da000100327fffffff71")).decode("ascii")


def model_swap(plan):
    """({old model code: new one}, {old codes hidden}): outside battles, the
    boss of each fight is shown as the boss that took it (Boss Model Swap,
    ANT 2026-12-12). A boss of several models (Slimamander and its three
    heads, ...) maps them in order onto the new boss's; the ones the new boss
    has no counterpart for are hidden (ANT saw Slimamander's heads stay
    around the new boss)."""
    fights = load()["fights"]
    swap, hidden = {}, set()
    for f, b in plan.items():
        if f == b:
            continue
        old, new = fights[f]["models"], fights[b]["models"]
        for i, code in enumerate(old):
            if i < len(new):
                swap[code] = new[i]
            else:
                hidden.add(code)
    return swap, hidden


def name_pattern(names):
    """A regex finding these names as words in a game text, where a line
    break is written \\n (two characters): "fought\\nSlimamander"."""
    return re.compile(r"(?:(?<=\\n)|(?<![A-Za-z0-9]))(" + "|".join(
        re.escape(n) for n in sorted(names, key=len, reverse=True))
        + r")(?![A-Za-z0-9])")


MOTION_PACK = re.compile(r"data/event/.*?(y\d{3})000[^/]*\.xc")


def event_swap(strings, swap, exists=None):
    """{old string: new one} for an event script's string arguments: the
    actor's model code ("y851" -> "y921"). The motion packs it loads for that
    actor ("data/event/ev_mot/y851000/y851000_em01_p10.xc",
    "..._cm010_y891000.xc") stay the old boss's: they are retargeted onto
    the new boss's bones instead (retarget_pack)."""
    return {s: swap[s] for s in set(strings) if s in swap}


# The rig swap (ANT, 2026-12-12: "le modèle du boss essaye de prendre le rig
# de l'autre boss pour qu'il fasse ces animations ... ridicule"). A motion
# (.mtn2, "XMTN") is a header, its name, then at u32 0x10 a level-5
# compressed block that starts [u32 table start, u32 table end, ...]: the
# table is the crc32 of each bone the motion moves (Slimamander's, ...), the
# tracks follow in that order. Each bone of a model is a .mbn of its
# _p00.xc: [u32 crc32(name), u32 parent's, ...]. Naming the new boss's bones
# in the table makes the same curves move them: the old skeleton's bones in
# file order are laid onto the new one's (root on root, the rest spread
# evenly); a bone with no free counterpart keeps its name and moves nothing.
MOTION_DATA = 0x10


def bones(read, code):
    """The model's bones (crc32 of their names), in its files' order."""
    import xpck
    es = xpck.entries(read(f"data/character/{code}000/{code}000_p00.xc"))
    return [struct.unpack_from("<I", body)[0]
            for name, body in sorted(es) if name.endswith(".mbn")]


def rig_map(old, new):
    """{old bone: new bone}, old[i] onto new[i * (len(new)-1) / (len(old)-1)],
    each new bone taken once."""
    out, taken = {}, set()
    for i, bone in enumerate(old):
        j = round(i * (len(new) - 1) / max(1, len(old) - 1))
        if new and new[j] not in taken:
            out[bone] = new[j]
            taken.add(new[j])
    return out


def retarget_motion(blob, mapping):
    """An .mtn2 whose bone table names the mapped bones; the rest the same."""
    import xq32
    at = struct.unpack_from("<I", blob, MOTION_DATA)[0]
    data = bytearray(xq32.l5cc_decompress(blob[at:]))
    start, end = struct.unpack_from("<II", data, 0)
    changed = 0
    for p in range(start, end, 4):
        bone = struct.unpack_from("<I", data, p)[0]
        if bone in mapping:
            struct.pack_into("<I", data, p, mapping[bone])
            changed += 1
    if not changed:
        return blob
    return blob[:at] + xq32._lz10_literal(bytes(data))


def retarget_pack(pack, mapping):
    """A motion pack (.xc) with each of its motions retargeted."""
    import xpck
    for name, body in xpck.entries(pack):
        if name.endswith(".mtn2"):
            new = retarget_motion(body, mapping)
            if new != body:
                pack = xpck.replace(pack, name, new)
    return pack


def swap_models(plan, read, report=print):
    """{file name: bytes}: the event scripts and map NPC tables showing a
    shuffled boss, with the model of the boss that took its fight. Battles
    are left alone (their models come with the boss's rows). The events'
    motions stay the old boss's, retargeted onto the new boss's bones."""
    from cfgbin import CfgBin
    from cfgbin_edit import set_strings
    import xq32
    swap, hidden = model_swap(plan)
    if not swap and not hidden:
        return {}
    touched = set(swap) | hidden
    uses = load()["model_uses"]
    out = {}
    packs = {}          # motion pack path: the old model it was made for

    for name, codes in uses["events"].items():
        if not set(codes) & touched:
            continue
        raw = read(name)
        strings = [t for _, t in xq32.strings_of(raw)]
        # the actors to hide are found before any code changes
        gone = xq32.declared(raw, hidden) if hidden else set()
        new = xq32.replace_strings(raw, event_swap(strings, swap))
        if gone:
            new = xq32.hide_actors(new, gone)
        if new != raw:
            out[name] = new
        for s in strings:
            m = MOTION_PACK.fullmatch(s)
            if m and m.group(1) in swap:
                packs[s] = m.group(1)
    # the rig swap: those packs drive the new boss's bones
    skeleton = {}

    def bones_of(code):
        if code not in skeleton:
            skeleton[code] = bones(read, code)
        return skeleton[code]

    retargeted = 0
    for path, old in sorted(packs.items()):
        try:
            raw = read(path)
        except KeyError:
            continue
        new = retarget_pack(raw, rig_map(bones_of(old), bones_of(swap[old])))
        if new != raw:
            out[path] = new
            retargeted += 1
    hashes = {zlib.crc32(o.encode()): zlib.crc32(n.encode())
              for o, n in swap.items()}
    hide = {zlib.crc32(c.encode()) for c in hidden}
    for name, codes in uses["npc_sets"].items():
        if not set(codes) & touched:
            continue
        raw = read(name)
        buf = bytearray(raw)
        gone = set()
        for e in CfgBin(None, raw).by_key("NPC_BASE"):
            old = e.values[NPC_MODEL] & NONE
            if old in hashes:
                values = list(e.values)
                values[NPC_MODEL] = hashes[old]
                _write(buf, e, values)
            elif old in hide:
                gone.add(e.values[0] & NONE)
        raw2 = bytes(buf)
        if gone:
            table = CfgBin(None, raw2)
            text = table.string_map()
            rows = [(e, APPEAR_CONDITION, NEVER_SHOWN)
                    for e in table.by_key("NPC_APPEAR")
                    if e.types[0] == 0 and e.types[APPEAR_CONDITION] == 0
                    and zlib.crc32(text.get(e.values[0], "").encode()) in gone]
            if rows:
                raw2 = set_strings(raw2, rows)
        if raw2 != raw:
            out[name] = raw2
    # The speech bubbles' names (ANT, 2026-12-13: "pas le texte, juste le
    # nom"): a text's TEXT_WASHA_MAP gives each line its speaker, a
    # chara_base id; the old boss's becomes the new one's.
    bases = load().get("model_bases", {})
    speakers = {int(i): bases[swap[code]]
                for i, code in load().get("speaker_ids", {}).items()
                if code in swap and swap[code] in bases}
    named = 0
    for name, codes in uses.get("speakers", {}).items():
        if not set(codes) & set(swap):
            continue
        raw = read(name)
        buf = bytearray(raw)
        for e in CfgBin(None, raw).by_key("TEXT_WASHA_MAP"):
            old = e.values[SPEAKER] & NONE
            if old in speakers:
                values = list(e.values)
                values[SPEAKER] = speakers[old]
                _write(buf, e, values)
                named += 1
        if bytes(buf) != raw:
            out[name] = bytes(buf)
    # The words of the cutscene lines (ANT, 2026-12-13: "change quand même
    # les noms des bosses dans les dialogues"): "Sproink loves a hot
    # soak..." names the boss that took Sproink's fight.
    names = load().get("model_names", {})
    renames = {names[o]: names[n] for o, n in swap.items()
               if o in names and n in names and names[o] != names[n]}
    if renames:
        pattern = name_pattern(renames)
        for name, codes in uses.get("dialogue", {}).items():
            if not set(codes) & set(swap):
                continue
            raw = read(name)
            table = CfgBin(None, raw)
            strings = table.string_map()
            edits = []
            for e in table.by_key("TEXT_INFO"):
                for i, (t, v) in enumerate(zip(e.types, e.values)):
                    text = strings.get(v) if t == 0 else None
                    if text:
                        new = pattern.sub(lambda m: renames[m.group(1)], text)
                        if new != text:
                            edits.append((e, i, new))
            if edits:
                out[name] = set_strings(raw, edits)
                named += len(edits)
    # NOT the Yo-kai Lens spot ("You found Sproink!" in the Hot Spring's
    # tub, yokaispot_common YS_YOKAI field 0, a chara_base id too): with Dr.
    # Maddiman's id there the lens could no longer find anything and the
    # story was stuck (ANT, 2026-12-13). The spot keeps Sproink.
    report(f"  Boss models: {len(swap)} model(s) shown as the boss that took "
           f"their fight, {len(hidden)} hidden, {retargeted} motion pack(s) "
           f"on the new bosses' bones, {named} line(s) spoken by the new "
           f"boss, {len(out)} file(s)")
    return out


def apply(param_raw, enc_raw, plan, health=100, read=None, variant=None,
          stub=None, report=print, scaling="stats", exponent=None,
          strength=100, oni=True):
    """{file name: bytes} for chara_param, common_enc_0.02m and the moved
    scripts. `read(name)`: a file of the player's game; `variant(boss)`: the
    second Slimamander script for that boss; `stub()`: the empty script.
    `scaling`: "exp" or "stats" (Boss Scaling); `exponent`: the YAML's, a
    float (BASE_EXPONENT if None); `strength`: Boss Strength, percent;
    `oni`: False leaves the three oni as the base game has them (Exclude
    Oni from Boss Multipliers, ANT 2026-12-24)."""
    from cfgbin import CfgBin
    data = load()
    fights = data["fights"]
    plan = dict(plan or {}) or {b: b for b in data["shuffled"]}
    problems = check_plan(plan, data)
    if problems:
        raise SystemExit("boss plan: " + "; ".join(problems))
    if scaling not in SCALINGS:
        raise SystemExit(f"boss scaling {scaling!r}: not one of {SCALINGS}")
    hp = health / 100.0
    st = strength / 100.0
    exponent = BASE_EXPONENT if exponent is None else float(exponent)
    first_exp = fights[data["first_slimamander"]]["exp"]

    def factor(fight, boss, fight_row, boss_row):
        """The scale of boss's rows in fight (fight/boss: fights{} records)"""
        if scaling == "exp":
            return exp_factor(fight["exp"], boss["exp"], exponent, first_exp)
        return bts(fight_row) / bts(boss_row)

    pc = CfgBin(None, param_raw)
    rows = {e.values[0]: e for e in pc.by_key("CHARA_PARAM_INFO")}
    now = {s: list(e.values) for s, e in rows.items()}
    enc = CfgBin(None, enc_raw)
    chara = enc.by_key("ENCOUNT_CHARA")
    tables = {t.values[0]: t for t in enc.by_key("ENCOUNT_TABLE")}

    def table(battle):
        return tables[zlib.crc32(battle.encode())]

    vanilla_table = {b: list(table(b).values) for b in fights}
    new_rows, new_tables, new_chara, scripts = {}, {}, {}, {}

    # The attacks: each chara's BOSS_PARTS_INFO rows
    parts = {}
    for e in pc.by_key("BOSS_PARTS_INFO"):
        parts.setdefault(e.values[0] & NONE, []).append(e)
    new_parts = {}

    def copy_attacks(owner, src):
        """owner's attack rows take src's lists (the second Slimamander's
        copy: its rows kept Slimamander's moves, for Slimamander's model)."""
        mine, theirs = parts.get(owner, []), parts.get(src, [])
        if len(theirs) != len(mine):
            raise SystemExit(f"{src:08X} and {owner:08X}: not the same "
                             f"number of attack rows")
        for se, de in zip(theirs, mine):
            values = [de.values[0]] + list(se.values[1:])
            if values != list(de.values):
                new_parts[id(de)] = (de, values)

    def scaled(src, k):
        r = list(now[src])
        r[HP] = max(1, round(r[HP] * k * hp))
        for i in STATS:
            r[i] = max(1, round(r[i] * k * st)) if r[i] else 0
        return r

    # The arena stays the fight's own (ANT, 2026-12-13). From 2026-12-11 the
    # boss brought its arena (set in the call starting the fight, or in the
    # map's mapenv for Chirpster's encounter, which moved every Old Mansion
    # battle with it); ANT preferred the fight's.
    for fight, boss in plan.items():
        f, b = fights[fight], fights[boss]
        k = factor(f, b, now[f["main"]], now[b["main"]])
        for s in b["rows"]:
            new_rows[s] = scaled(s, k)
        for i in REWARD:
            new_rows[b["main"]][i] = now[f["main"]][i]
        if fight != boss:
            # field 5 comes along: the boss's own script runs
            new_tables[fight] = [vanilla_table[fight][0]] + \
                vanilla_table[boss][1:]
    # The goal bosses stay in their fights; their own factor is 1, unless
    # the YAML's exponent bends the curve (Boss Scaling "exp")
    for fight in data["fixed"]:
        f = fights[fight]
        k = factor(f, f, now[f["main"]], now[f["main"]])
        for s in f["rows"]:
            new_rows[s] = scaled(s, k)

    # The three oni (Terror Time, goal_oni): never shuffled, but Boss Health,
    # Boss Strength and a bent EXP curve reach them like the goal bosses
    # (ANT, 2026-12-22). A table made before them has no "oni". The YAML
    # can leave them out (ANT, 2026-12-24): then they are the base game's.
    for s, o in (data.get("oni", {}) if oni else {}).items():
        s = int(s)
        k = exp_factor(o["exp"], o["exp"], exponent, first_exp) \
            if scaling == "exp" else 1.0
        new_rows[s] = scaled(s, k)

    # The second Slimamander fight: a copy of whoever took the first
    second = data["second_slimamander"]
    copy = fights[second]
    x = plan[data["first_slimamander"]]
    if x == data["first_slimamander"]:
        k = factor(copy, copy, now[copy["main"]], now[copy["main"]])
        for s in copy["rows"]:
            new_rows[s] = scaled(s, k)
    else:
        xf = fights[x]
        k = factor(copy, xf, now[copy["main"]], now[xf["main"]])
        helpers = [s for s in xf["charas"] if s != xf["main"]]
        target = {xf["main"]: copy["main"]}
        target.update(zip(helpers, data["copy_helpers"]))
        for src, dst in target.items():
            r = scaled(src, k)
            r[0] = dst
            r[MEDAL], r[SHOWN] = now[dst][MEDAL], now[dst][SHOWN]
            if src == xf["main"]:
                for i in REWARD:
                    r[i] = now[copy["main"]][i]
            new_rows[dst] = r
            # and its attacks: the copied boss's, not Slimamander's (the copy
            # rows keep their own BOSS_PARTS_INFO, which named Slimamander's
            # moves for Slimamander's model)
            copy_attacks(dst, src)
        # its battle: the copied boss's, pointing at the copies' chara rows
        index_of = {chara[i].values[0]: i for i in vanilla_table[second][1:5]
                    if i < len(chara)}
        values = [vanilla_table[second][0]] + list(vanilla_table[x][1:])
        for pos in range(1, 5):
            i = vanilla_table[x][pos]
            if i < len(chara):
                dst = target[chara[i].values[0]]
                values[pos] = index_of[dst]
                new_chara[index_of[dst]] = [dst] + list(chara[i].values[1:])
        if xf["script"]:
            # x's script made to name the copies' rows, in the second fight's
            # own script file, which its field 5 names again
            values[SCRIPT] = vanilla_table[second][SCRIPT]
            scripts[script_name(second)] = variant(x)
        # else x's own script (field 5 copied): it names no chara row
        new_tables[second] = values

    pbuf = bytearray(param_raw)
    for s, values in new_rows.items():
        _write(pbuf, rows[s], values)
    for entry, values in new_parts.values():
        _write(pbuf, entry, values)
    ebuf = bytearray(enc_raw)
    for battle, values in new_tables.items():
        _write(ebuf, table(battle), values)
    for i, values in new_chara.items():
        _write(ebuf, chara[i], values)
    out = {PARAM: bytes(pbuf)}
    if new_tables or new_chara:
        out[COMMON_ENC] = bytes(ebuf)
    out.update(scripts)
    moved = sum(1 for f, b in plan.items() if f != b)
    curve = f"exp^{exponent:.2f}" if scaling == "exp" else "stats"
    report(f"  Bosses: {moved} fight(s) moved, scaling {curve}, health "
           f"{health}%, strength {strength}%, "
           f"{len(new_rows)} row(s) scaled, {len(scripts)} file(s), "
           f"{len(new_parts)} attack list(s) copied")
    return out
