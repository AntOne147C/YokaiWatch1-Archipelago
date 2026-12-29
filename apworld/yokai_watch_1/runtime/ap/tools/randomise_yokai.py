"""Randomise who the Yo-kai are, and where they stand - two separate things.

ANT's design, 2026-11-25, as two YAML options:

    --status    Yo-kai Status Randomizer (YStR). Each of the 218 Yo-kai that
                can be befriended takes another's
                rank, befriending tier and rarity, 1:1, so the modded game has
                as many rank S Yo-kai as the base game. The tribe alone is
                drawn freely, one of the eight real ones per Yo-kai.
    --spawns    Yo-kai Spawn Randomizer (YSpR). Every spot is repopulated
                RANK BY RANK: a rank E spot keeps a rank E Yo-kai. With YStR
                off that is one that was E in the base game; with YStR on it
                is one that may have been any rank and is E in the mod.

    --friend <x>      multiply every befriending chance by x
    --seed <n>        the permutation's seed
    --from-seed       take all of it from the patch the client installed,
                      which is the normal way: the YAML already chose, and
                      retyping flags is how a mod ends up being a different
                      world from the one that was generated.

YStR IS A SINGLE CYCLE, which is ANT's design and the right one: Roughraff
takes Komajiro's attributes, Komajiro the next one's, and the last takes
Roughraff's. One permutation preserves every count by construction - as many
rank S as vanilla, as many of each tier, no arithmetic to check - and leaves
nobody holding their own, which independent draws would not.

YSpR gives every place a Yo-kai that ENDS UP at the rank the place had. The
two options compose: where the ranks drawn would leave a wild Yo-kai without a
place of its rank, it trades its rank with another one (make_room). The 23
Yo-kai the base game only gives in the Crank-a-kai stand in the wild too, in
the room the others leave (encounter_reach.EXCLUSIVE_YOKAI).

EVERY YO-KAI STAYS OBTAINABLE: see GIVEN_YOKAI, the legendary swap and the
encounter draw, which gives every wild Yo-kai at least one place.
check_yokai.py holds all of it.

WHERE EVERYTHING LIVES, measured rather than assumed:

    param = res/character/chara_param_0.02.cfg.bin  CHARA_PARAM_INFO
       [0]  the id the scripts use        [1]  the SHARED id
       [27] befriending classes, six nibbles (see BEFRIEND_IN_PARAM), each an
            index into CHARA_FRIEND_RATE_INFO, which is NINE ROWS OF THE SAME
            FILE - hence one Table for both. ([8] is something else.)
    base  = res/character/chara_base_0.04j.cfg.bin  CHARA_BASE_YOKAI_INFO
       [0]  the shared id               [11]  RANK, 0..5 = E..S
    spot  = res/map/yokaispot_common_0.08h.cfg.bin
       YS_YOKAI  [0] shared id, [3] appearance rate out of 100
       YS_DATA   [9],[10] offset/count into YS_NPC (the inspirited people),
                 [11],[12] offset/count into YS_YOKAI

The three tables were linked by intersecting their id columns: param[1],
base[0] and spot[0] share one space, 100% of the spot ids being found in both
others. The rank was confirmed against Yo-kai whose id the chapter scripts
name - Jibanyan reads 1, which is rank D, and he is rank D.

Every change here is an INTEGER WRITTEN IN PLACE. No string moves, no entry is
added, no file changes size, so none of the care that trigger tables need
applies. The result is read back and compared field by field before it is kept.
"""

import argparse
import json
import os
import random
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cfgbin import CfgBin  # noqa: E402
import encounter_reach  # noqa: E402
from encounter_reach import row_tags, wild_rows  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
ROMFS = os.path.join(ROOT, "research", "romfs", "data", "res")
OUT = os.path.join(ROOT, "research", "mod_build")
# What the client's last install put in place. The patch is the source of
# truth now: it carries the seed's four numbers, and install.py records them.
REQUEST = os.path.join(ROOT, "client", "installed.json")

PARAM = ("character/chara_param_0.02.cfg.bin", "CHARA_PARAM_INFO")
BASE = ("character/chara_base_0.04j.cfg.bin", "CHARA_BASE_YOKAI_INFO")
SPOT = ("map/yokaispot_common_0.08h.cfg.bin", "YS_YOKAI")

MANIFEST = "yokai_shuffle.json"
SHARED_IN_PARAM = 1
SHARED_IN_BASE, RANK_IN_BASE = 0, 11
SHARED_IN_SPOT, RATE_IN_SPOT = 0, 3
# The tribe, measured: nine values, 0 for the 121 rows that are not Yo-kai and
# 1..8 unevenly spread - which is how tribes are distributed, unlike the nine
# groups of exactly 23 in chara_base[15] that looked promising and was not.
# The order is Tiniifan/YKWrandomizer's Tribes.YW1, and the data agrees with
# it twice over: Shogunyan reads Brave and Gargaros reads Tough.
TRIBE_IN_PARAM = 2
TRIBES = ("Untribe", "Brave", "Mysterious", "Tough", "Charming", "Heartful",
          "Shady", "Eerie", "Slippery", "Boss")
# Rarity, as two per-Yo-kai flags in chara_base. 53 Yo-kai are rare; exactly
# five are legendary, all rank S, and their descriptions say so - the
# legendary Jibanyan, Komasan, Manjimutt and Hungramps, and the strongest Oni.
RARE_IN_BASE, LEGEND_IN_BASE = 12, 13
# The PHYSICAL encounters: map/<map>/<map>_enc_*.cfg.bin, one file per map,
# ENCOUNT_CHARA rows of [yokai, level, ...]. Measured: 80 maps, 1422 rows, 209
# distinct Yo-kai, and 100% of them are param[0] - the script id, not the
# shared one. These are the Yo-kai that wander a zone, which is a different
# mechanism from the spot pools in yokaispot_common.
ENC_MARK, ENC_SKIP, ENC_TABLE, YOKAI_IN_ENC = "_enc_", "_enc_pos", \
    "ENCOUNT_CHARA", 0
# The legendary Yo-kai and the Medallium seals that unlock them.
#   legend/legend_config.cfg.bin, LEGEND_DATA_CONFIG, 5 rows x 19 columns:
#     [0] the legend's own key, in no Yo-kai id space - never touched
#     [1] YokaiHash: WHICH Yo-kai this legendary is          (param[0])
#     [2..17] eight pairs (SealNHash, SpoilSealN)            (param[0])
#     [18] SealNumbers, 8 in every row
# chara_param[27] is ScoutableHash: 0 means the Yo-kai cannot be caught. The
# five legendary Yo-kai all read 0 and all forty seal Yo-kai read non-zero,
# which is what makes the seal the only way to get a legendary.
# Every Yo-kai the story and quest scripts NAME, measured from the decompiled
# scripts in research/mod_src: all 23 are GIVEN, by
# `call(0xE2FFAE59h, <yokai>, 1, <level>, ...)` - Buhu at level 2 in chapter 1,
# Walkappa at 14, Tengu at 55. A gift reaches the player whatever the tables
# say, so ANT's rule (2026-11-26) is that these are randomised like anybody
# else. One exception: none of them may become LEGENDARY, since a legendary
# that the story hands over for free would make its own seal pointless.
# test_fixes.py recomputes this list from the scripts.
GIVEN_YOKAI = {
    0x2C203544: "Rattelle", 0x490D4E9F: "Venoct", 0x4C42581A: "Zerberker",
    0x4D80322D: "Frostina", 0x8559B825: "Wazzat", 0x86DD6C4B: "Cadin",
    0x9A894B8F: "Tengu", 0x9E04373D: "Kyubi", 0x9FC65D0A: "Dromp",
    0xADF03F88: "Buhu", 0xB3E2A615: "Draggie", 0xB4EB0EC9: "Jibanyan",
    0xB99262C6: "Almi", 0xD3031FA3: "Mirapo", 0xD64C0926: "Lodo",
    0xD78E6311: "Babblong", 0xE1357D21: "Baku", 0xE2B1A94F: "Komasan",
    0xE63CD5FD: "Chatalie", 0xF82E4C60: "Tattletell", 0xF9EC2657: "Chansin",
    0xFBAA980E: "Walkappa", 0xFD615AE5: "Dismarelda",
}
# Those of them a CHAPTER hands over, whatever the player does (ANT,
# 2026-12-19): the encounter draw keeps no place for them, so that everybody
# else gets one. The others are a quest's, or a counter's (Frostina, Almi),
# and need a place like anybody. test_fixes.py compares with medallium.json.
STORY_GIVEN = {0x2C203544, 0x490D4E9F, 0x8559B825, 0x86DD6C4B, 0xADF03F88,
               0xB3E2A615, 0xB4EB0EC9, 0xD3031FA3, 0xE1357D21, 0xE2B1A94F,
               0xF82E4C60, 0xFBAA980E, 0xFD615AE5}
# Of those, the ones YSpR still gives a wild place (ANT, 2026-12-24):
# Jibanyan goes into two fusions (Thornyan, Baddinyan), and the story's one
# Jibanyan only makes one of them - the logic wants him met in the wild.
WILD_GIFTS = {0xB4EB0EC9}
# NO Yo-kai is held in place for a quest, and this is measured, not assumed.
# A quest names a Yo-kai in quest/quest_config: QUEST_CONFIG [6],[7] give its
# phases, QUEST_PHASE [3],[4] its conditions, and a QUEST_NECESSARY_CONDITION
# of type 1 names a Yo-kai ("Defeat <count> more <Yo-kai>"). Every one of
# them is in #122..#131 - the FAVORS, which are no Archipelago location, so
# there is nothing to protect (ANT, 2026-11-26). The pre-placed fights (Watch
# rank quests, 'Take Out Tengu!') are type 4, an event rather than a Yo-kai,
# and their battles live in battle/common_enc, which nothing here touches.
# test_fixes.py fails if a type-1 condition ever appears outside the favors.
# The favors stay doable anyway: every wild Yo-kai keeps a place somewhere.
FAVOR_QUESTS = range(122, 132)             # QUEST_CONFIG rows, #122..#131
# The story's own encounters, as YKWrandomizer protects them (its FixYokai
# and FixArea, found by play), 2026-11-26. ANT hit the first in chapter 1:
# the tutorial has you search a tree on Mount Wildwood with the lens and
# fight Buhu there, then c01_trigger Phase27 gives him. In the seed he was
# playing Buhu had become rank C - invisible to a rank E Watch - and YSpR
# had replaced him in t102g00 anyway.
#   rank  pinned to what the base game gives, which is what YKW forces:
#         Buhu E, Dulluma E, Mochismo D (YKW caps him at D)
#   zone  the Yo-kai keeps every encounter row of that zone, and no other
#         Yo-kai of the zone is turned into it. YKW's FixArea writes Dulluma
#         back into The Catwalk (t101d03 rows 0,3,6,7, all Dulluma in the
#         base game) and its rows 7,9,11,15 of t103d11 are the base game's
#         Mochismo: the fusion quest. Mount Wildwood is Buhu's tutorial.
STORY_RANK = {0xADF03F88: "Buhu", 0x871F067C: "Dulluma",
              0xAFB681D1: "Mochismo"}
STORY_ZONES = {0xADF03F88: ("t102g00",), 0x871F067C: ("t101d03",),
               0xAFB681D1: ("t103d11",)}
# 2026-12-19 (ANT and a beta tester had the same Yo-kai in Uptown): their
# rank pinned to E, Buhu and Dulluma were candidates for Uptown's eight rank E
# hiding places on EVERY seed - there 55 and 47 times out of 60, the others
# 19 at most. Each already has a zone of its own (STORY_ZONES), so Uptown
# takes them freely on one seed in SELDOM_ODDS only, and otherwise just where
# nobody else can stand: five of the eight places want objects only 3 or 4
# rank E Yo-kai a seed hide in, these two among them (43 and 25 of 60 now).
SELDOM_ZONES = {0xADF03F88: ("t101g00",), 0x871F067C: ("t101g00",)}
SELDOM_ODDS = 4
NEVER_LEGENDARY = set(GIVEN_YOKAI) | set(STORY_RANK)
# YKW's wild pool: only these script ids are ever replaced, or used as a
# replacement, in the encounter tables. The others are scripted variants -
# the white Yo-kai of the Infinite Tunnel, the treasure-box Boxes, story-only
# forms of Zerberker and Insomni - which no wild encounter should become.
SHOWN_IN_PARAM = 50
TRIBE_FIRST, TRIBE_LAST = 1, 8             # Brave .. Slippery, never 0 or 9
LEGEND = ("legend/legend_config.cfg.bin", "LEGEND_DATA_CONFIG")
YOKAI_IN_LEGEND, FIRST_SEAL, SEALS, SEAL_STRIDE = 1, 2, 8, 2
SCOUT_IN_PARAM = 27
# BEFRIENDING, corrected 2026-11-26 after ANT measured 1 befriend in 25
# fights where the old reading promised 30%. Mt. Wildwood's data-mined YW1
# page gives the formula, "chance = 1/N + food bonus + popularity bonus", and
# its class table is CHARA_FRIEND_RATE_INFO column for column:
#   [0] N, the base: 1/8 for class 1 ... 1/1024 for class 8
#   [1..4] the bonus of a food of rank 1..4 (basis points, x1.5 if it is the
#          Yo-kai's favourite kind)      [5] the Popularity bonus
#   [6] the Unpopularity malus (signed)  [7] 1000, the befriending Wisp's +10%
#   [8] 10000, the denominator
# And a Yo-kai's CLASS is chara_param[27], the field YKWrandomizer calls
# ScoutableHash: six nibbles from the top, one class per copy (1st..6th
# copy owned), then one byte of something else. Pandle 0x13345632 is
# 1,3,3,4,5,6 and Undy 0x4445671e is 4,4,4,5,6,7, exactly the wiki's rows;
# all eight checked matched. 0 means never befriendable, which is why every
# legendary reads 0. chara_param[8], which this file used to call the tier,
# is NOT the befriending class (Undy 1 for class 4, D'wanna 4 for class 1),
# so YStR no longer touches it.
BEFRIEND_IN_PARAM = SCOUT_IN_PARAM
# The rewards of a defeated Yo-kai: [29] money, [30] EXP (see shuffle).
MONEY_IN_PARAM, EXP_IN_PARAM, EXP_CAP = 29, 30, 0x7FFFFFFF
EXP_RAW_ABOVE = 100              # a base above this is given as it is
# YStR's parts, each on its own in the YAML (ANT, 2026-11-29)
STATUS_PARTS = ("rank", "befriend", "tribe", "rarity")
BASE_IN_FRIEND, FRIEND_BONUSES, DENOM_IN_FRIEND = 0, (1, 2, 3, 4, 5), 8
RANKS = "EDCBAS"


def source(rel):
    """ALWAYS the romfs, never a staged copy.

    Every other tool here patches incrementally and reads back what it wrote.
    This one must not: a shuffle applied to a shuffle is a third shuffle, so
    running it twice with the same seed would not give the same world. Reading
    vanilla each time makes the seed mean what it says.
    """
    return os.path.join(ROMFS, rel.replace("/", os.sep))


class Table:
    """One cfg.bin, its row-sets by key, and in-place integer writes.

    One object per FILE, not per key. The befriending table and the Yo-kai
    parameters live in the same chara_param file, and loading it twice meant
    two bytearrays each saving over the other - the multiplier and the tier
    shuffle could not both survive.
    """

    def __init__(self, rel, key, raw=None):
        self.rel = rel
        self.name = os.path.basename(rel)
        # `raw` is how the installer uses this: it reads the tables out of the
        # player's own game archive, where there is no file to open.
        self.path = None if raw is not None else source(rel)
        self.config = CfgBin(self.path, raw)
        self.data = bytearray(self.config.raw)
        self.rows = self.by(key)

    def by(self, key):
        rows = [e for e in self.config.entries if e.key == key]
        if not rows:
            raise SystemExit(f"{self.name}: no {key}")
        return rows

    def set(self, entry, index, value):
        struct.pack_into("<I", self.data, entry.values_offset + index * 4,
                         value)

    def get(self, entry, index):
        """The value as it stands NOW, after any set().

        `entry.values` is what was parsed at the start and never changes, so
        a second pass reading it sees the base game, not the first pass's
        work. That is exactly how a new legendary that YSpR had just placed
        on a spot survived the swap that was meant to remove it.
        """
        return struct.unpack_from("<I", self.data,
                                  entry.values_offset + index * 4)[0]

    def save(self):
        os.makedirs(OUT, exist_ok=True)
        target = os.path.join(OUT, self.name)
        with open(target, "wb") as f:
            f.write(bytes(self.data))
        return target


def clear(names):
    """Drop every staged copy of the tables this tool owns.

    Including the ones this run does not touch: a mode 2 run after a mode 3
    one was otherwise keeping the shuffled ranks and shipping a world that was
    neither of the two.
    """
    os.makedirs(OUT, exist_ok=True)
    gone = 0
    for name in names:
        stale = os.path.join(OUT, name)
        if os.path.exists(stale):
            os.remove(stale)
            gone += 1
    return gone


def legends(raw, base, param, wild, shared_of, rng, report, rank_now,
            never=frozenset(), allowed=None):
    """Move the legendary Yo-kai, and rewrite the seals that unlock them.

    THE WHOLE DIFFICULTY IS OBTAINABILITY, which is what ANT asked for and
    what YKWrandomizer does not do: its seal draw has no rule against a
    legendary being its own requirement, and nothing puts the FORMER
    legendaries back into the world - a Yo-kai that became catchable but
    stands nowhere is simply gone.

    So this does not draw values, it makes two Yo-kai SWAP IDENTITIES. The new
    legendary and the one it replaces exchange three things:

        the legendary flag          chara_base[13]
        whether they can be caught  chara_param[27], 0 for a legendary
        their place in the world    every wild appearance of the one is
                                    given to the other

    Which leaves everything obtainable by construction. The new legendary is
    uncatchable and comes from its seal; the former legendary is catchable
    again AND stands exactly where the new one used to stand; the multiset of
    ScoutableHash values over the whole roster does not change, so no Yo-kai
    inherits a value the game never used.

    The seals are then forty distinct Yo-kai, none of them legendary, every
    one of them catchable and present in the wild - otherwise its seal could
    never be completed. All eight are revealed: hidden random requirements
    would be a hunt with no clue.
    """
    name = os.path.basename(LEGEND[0])
    if name not in raw:
        report("   legendaries: no legend_config, nothing to do")
        return {}, {}
    table = Table(LEGEND[0], LEGEND[1], raw=raw[name])

    script_of = {shared: script for script, shared in shared_of.items()}
    was_legend = [e.values[YOKAI_IN_LEGEND] for e in table.rows]
    by_param = {}
    for e in param.rows:
        by_param.setdefault(e.values[0], []).append(e)
    by_base = {e.values[SHARED_IN_BASE]: e for e in base.rows}

    def scoutable(script):
        # As it stands NOW: YStR may already have moved the befriending
        # classes (the same field), and swapping the parsed vanilla value
        # would hand a Yo-kai a class that someone else now holds too.
        rows = by_param.get(script)
        return param.get(rows[0], SCOUT_IN_PARAM) if rows else 0

    # Who may become legendary: catchable, with an entry, standing somewhere in
    # the world today - so that the Yo-kai taking its place has a place.
    # One script id per Yo-kai: several forms share a shared id, and two forms
    # of one Yo-kai must never become two legendaries, nor a legendary and
    # its own seal.
    legend_shared = {shared_of.get(i) for i in was_legend}

    def one_per_yokai(ids):
        seen, out = set(), []
        for i in sorted(ids):
            s = shared_of.get(i)
            if s is not None and s not in seen:
                seen.add(s)
                out.append(i)
        return out

    # Never one the story gives: it would arrive for free and make its seal
    # pointless.
    pool = one_per_yokai(i for i in wild
                         if scoutable(i) and shared_of.get(i) in by_base
                         and shared_of.get(i) not in legend_shared
                         and shared_of.get(i) not in NEVER_LEGENDARY
                         and shared_of.get(i) not in never
                         # one that WANDERS somewhere now, so the former
                         # legendary taking its wandering places is met as a
                         # field Yo-kai: it hides nowhere in the base game.
                         and (allowed is None or shared_of.get(i) in allowed))
    if len(pool) < len(table.rows):
        report(f"   legendaries: only {len(pool)} candidate(s), "
               f"nothing to do")
        return {}, {}

    chosen = rng.sample(pool, len(table.rows))
    swap = {}
    for old, new in zip(was_legend, chosen):
        swap[new] = old                      # new takes old's role
        # the flag
        if shared_of.get(old) in by_base:
            base.set(by_base[shared_of[old]], LEGEND_IN_BASE, 0)
        base.set(by_base[shared_of[new]], LEGEND_IN_BASE, 1)
        # and whether they can be caught, exchanged rather than invented
        def classes_of(shared):
            """The Yo-kai's classes: its first form that has any."""
            for e in param.rows:
                if e.values[SHARED_IN_PARAM] == shared:
                    value = param.get(e, SCOUT_IN_PARAM)
                    if value:
                        return value
            return 0

        mine = classes_of(shared_of.get(new))
        theirs = classes_of(shared_of.get(old))
        # Over EVERY form of both, by shared id: this field is also the
        # befriending classes, and a second form of the new legendary left
        # with its classes was a legendary that could still be befriended.
        for e in param.rows:
            if e.values[SHARED_IN_PARAM] == shared_of.get(new):
                param.set(e, SCOUT_IN_PARAM, theirs)
            elif e.values[SHARED_IN_PARAM] == shared_of.get(old):
                param.set(e, SCOUT_IN_PARAM, mine)
        # AND THE RANK, which is what makes the swap safe for the spots. The
        # former legendary takes the new one's place in the world, so it must
        # take its rank too, or a rank C spot would end up with a rank S
        # Yo-kai standing on it - exactly what the rank rule forbids. The
        # first version of this did not swap the rank and check_yokai.py
        # caught it.
        here, there = rank_now[shared_of[new]], rank_now[shared_of[old]]
        base.set(by_base[shared_of[new]], RANK_IN_BASE, there)
        base.set(by_base[shared_of[old]], RANK_IN_BASE, here)
        rank_now[shared_of[new]], rank_now[shared_of[old]] = there, here

    for entry, new in zip(table.rows, chosen):
        table.set(entry, YOKAI_IN_LEGEND, new)

    # The seals: catchable, in the wild, never a legendary, all distinct.
    legendary = {shared_of.get(i) for i in set(chosen) | set(was_legend)}
    candidates = one_per_yokai(i for i in wild
                               if shared_of.get(i) not in legendary
                               and scoutable(i)
                               and shared_of.get(i) in by_base)
    needed = len(table.rows) * SEALS
    if len(candidates) < needed:
        report(f"   seals: {len(candidates)} candidate(s) for {needed} "
               f"places, seals left as they are")
    else:
        picked = rng.sample(candidates, needed)
        for n, entry in enumerate(table.rows):
            for s in range(SEALS):
                at = FIRST_SEAL + s * SEAL_STRIDE
                table.set(entry, at, picked[n * SEALS + s])
                table.set(entry, at + 1, 1)      # revealed, never hidden
        report(f"   seals: {needed} Yo-kai, all different, all "
               f"catchable and present in the world")

    report(f"   legendaries: {len(chosen)} identity swap(s), "
           f"the former ones become catchable where the new ones were")
    return {table.name: bytes(table.data)}, swap


def encounters(raw, rank_now, vanilla_rank, rng, report, shared_of=None,
               swap=None, **kwargs):
    """Repopulate the physical encounters, ZONE BY ZONE.

    ANT's rule for these, and it is stricter than the spot pools': inside one
    zone, every appearance of a Yo-kai is replaced by ONE SINGLE other Yo-kai.
    Meeting the same creature in the same street twice should show the same
    creature, and a zone where one Yo-kai became five different ones would
    read as noise rather than as a world.

    So the replacement is chosen per (zone, Yo-kai), injectively within the
    zone - two Yo-kai of a zone never collapse into one - and always of the
    same rank, by the same rule as the spots: the rank the replacement has IN
    THE MOD must equal the rank the original had in the base game.

    The pool is the Yo-kai the game already puts in the wild, nobody else: the
    209 that appear in these tables. Bosses and quest-only Yo-kai stay out of
    the fields.

    AND NOBODY VANISHES. Drawing each zone's replacements independently left
    8 to 13 Yo-kai drawn nowhere: a Yo-kai that stood on no spot and was picked
    by no zone was simply gone from the game. So the draw is made rank by rank
    over all the zones at once, and every wild Yo-kai that stands on no spot
    is given a place before the remaining places are drawn freely. Those on a
    spot are already safe: the spot shuffle is a bijection.
    """
    # Neither replaced nor replacing: the special Yo-kai.
    keep = set(kwargs.get("keep") or ())
    # area -> shared ids kept in that zone only (STORY_ZONES)
    keep_in = {a: set(v) for a, v in (kwargs.get("keep_in") or {}).items()}
    # area -> shared ids this seed does not put there, unless nobody else
    # can take the place (SELDOM_ZONES)
    seldom = {a: {s for s in sorted(v) if rng.randrange(SELDOM_ODDS)}
              for a, v in sorted((kwargs.get("seldom") or {}).items())}

    def unwanted(taker, area):
        return bool(shared_of) and shared_of.get(taker) in seldom.get(area, ())

    # script ids that may be replaced or replace (YKW's wild pool); None = all
    pool_ok = kwargs.get("pool")
    repopulate = kwargs.get("repopulate", True)
    # WHAT a hiding place is made of (2026-12-02, ANT: "Negatibuzz only in
    # trees, Dulluma never in trees"): a search shows a table when the
    # Yo-kai at its head hides in the object searched (watchmap_common's
    # masks, medallium_logic.hiding_extra). So a Yo-kai put at the head of a
    # hiding table must hide in one of the objects of that zone, or the
    # whole table is never met there - 223 of 840 in a seed before this.
    # kwargs "hiding": (model extra, {(area, script): zones it heads in}).
    hiding = kwargs.get("hiding")

    def hide_ok(taker, area, held):
        if not hiding or not shared_of:
            return True
        import medallium_logic as ml
        extra, heads = hiding
        s = shared_of.get(taker)
        if s is None:
            return True
        for zone in heads.get((area, held), ()):
            scenes = ml.zone_scenes(extra, area, zone)
            if scenes and not any(ml.hides(extra, s, sc) for sc in scenes):
                return False
        return True

    files = encounter_names(raw)
    if not files:
        report("   YSpR: no encounter table given")
        return {}

    tables, rows_of = {}, {}
    for area, name in files.items():
        try:
            table = Table(name, ENC_TABLE, raw=raw[name])
        except SystemExit:
            continue                      # a map whose table has no Yo-kai
        tables[area] = table
        rows_of[area] = table.rows

    pool = sorted({e.values[YOKAI_IN_ENC] for rows in rows_of.values()
                   for e in rows})
    # The ids here are script ids; rank lives against the shared id.
    # Never a replacement, and (below) never replaced: the story's Yo-kai keep
    # every encounter the base game gives them.
    known = [i for i in pool if shared_of and i in shared_of
             and shared_of[i] in vanilla_rank
             and shared_of[i] not in keep
             and (pool_ok is None or i in pool_ok)]
    # The exclusive Yo-kai, met nowhere in the base game (ANT, 2026-12-20):
    # takers like the others, but only for the room the wild ones leave.
    guests = [i for i in sorted(kwargs.get("guests") or ())
              if shared_of and shared_of.get(i) in vanilla_rank
              and shared_of[i] not in keep
              and (pool_ok is None or i in pool_ok)]
    if known:
        # Chippa is in the tables already, in scripted fights only
        known = sorted(set(known) | set(guests))
    if not repopulate:
        # Only the legendary swap: a new legendary leaves the world and the
        # Yo-kai it replaced takes its place, so nothing becomes unobtainable.
        # Matched by shared identity as well as by script id: an encounter
        # may name another FORM of the Yo-kai that became legendary.
        by_shared = {shared_of[n]: o for n, o in (swap or {}).items()
                     if shared_of and n in shared_of}
        # The former legendary never stands anywhere in the base game, so it
        # can neither hide nor wander as far as anyone knows (see `fits`
        # below): it takes the new one's place only where nothing is asked,
        # and everywhere else a catchable Yo-kai of the same rank that FITS
        # takes it - one per zone, not already in the zone. The former one
        # is met on the new one's spots (legends() picks new legendaries
        # among spot Yo-kai for exactly that reason).
        kinds = kwargs.get("kinds")
        caps = kinds[1] if kinds else None
        rank_of = rank_now or {}
        moved, redrawn = 0, 0
        for area, rows in rows_of.items():
            tags = row_tags(raw[files[area]], kinds[0].get(area, {})) \
                if kinds else {}
            present = {e.values[YOKAI_IN_ENC] for e in rows}
            choice = {}
            # what the new legendary's places ask for, over the whole zone
            zone_want = {}
            for n, entry in enumerate(rows):
                zone_want.setdefault(entry.values[YOKAI_IN_ENC], set()).update(
                    "hide" if t.startswith("w") else t
                    for t in tags.get(n, ()))
            for n, entry in enumerate(rows):
                held = entry.values[YOKAI_IN_ENC]
                # A scripted variant of the new legendary (a story-only
                # Insomni, say) is not the wild Yo-kai and stays as it is.
                if pool_ok is not None and held not in pool_ok:
                    continue
                target = (swap or {}).get(held) or by_shared.get(
                    shared_of.get(held) if shared_of else None)
                if not target:
                    continue
                want = zone_want.get(held, set())
                # Only a HIDING place needs a stand-in: the former legendary
                # takes the wandering ones itself.
                if "hide" in want and caps is not None:
                    if held not in choice:
                        rank = rank_of.get(shared_of.get(target))
                        fitting = sorted(
                            i for i in (pool_ok or ())
                            if i not in present and i not in choice.values()
                            and rank_of.get(shared_of.get(i)) == rank
                            and shared_of.get(i) not in by_shared
                            and want <= {"hide" if t.startswith("w") else t
                                         for t in caps.get(i, ())}
                            and hide_ok(i, area, held))
                        choice[held] = rng.choice(fitting) if fitting else target
                        redrawn += bool(fitting)
                    target = choice[held]
                tables[area].set(entry, YOKAI_IN_ENC, target)
                moved += 1
        report(f"   legendaries: {moved} wild appearance(s) of the "
               f"new legendaries given back ({redrawn} zone(s) to a Yo-kai "
               f"of the same rank that shows there)")
        return {t.name: bytes(t.data) for t in tables.values()
                if t.data != t.config.raw}
    if not known:
        report(f"   YSpR: {len(pool)} wild Yo-kai, none with a known "
               f"rank - encounters left as they are")
        return {}

    # A place is WILD when at least one of its rows is reached by a table the
    # world really uses for wild encounters (encounter_reach.py): the files
    # also list quest battles, scripted fights and treasure-box ambushes, and
    # a Yo-kai whose only place is one of those is not met in the wild. With
    # no reach data every place counts, which is the old behaviour.
    reach = kwargs.get("reach")
    wild_at = {}
    for area in rows_of:
        if reach is None:
            wild_at[area] = None
        else:
            wild_at[area] = wild_rows(raw[files[area]], reach.get(area, set()))
            # ... by a spawn path or a hiding place: t105d17's and t105d20's
            # first rows are in the list and no path nor zone leads to them
            # (2026-12-19: whoever was placed there alone was met nowhere)
            if kwargs.get("kinds") is not None:
                met = row_tags(raw[files[area]],
                               kwargs["kinds"][0].get(area, {}))
                wild_at[area] = {n for n in wild_at[area] if met.get(n)
                                 and area not in NO_LOGIC_AREAS}

    def wild_place(area, held):
        if wild_at[area] is None:
            return True
        return any(e.values[YOKAI_IN_ENC] == held and n in wild_at[area]
                   for n, e in enumerate(rows_of[area]))

    # HOW a place is met, and who can be met that way (encounter_kinds.json):
    # a hiding place of watchmap category c only shows a Yo-kai that hides
    # in category c in the base game - one without the animation simply is
    # not there, which emptied every car in Uptown - and a wandering table
    # only one that wanders somewhere. A place asks for every tag of every
    # table its Yo-kai is in, in that zone.
    kinds = kwargs.get("kinds")
    need = {}
    if kinds is not None:
        tags, caps = kinds
        for area in rows_of:
            per_row = row_tags(raw[files[area]], tags.get(area, {}))
            for n, e in enumerate(rows_of[area]):
                need.setdefault((area, e.values[YOKAI_IN_ENC]), set()).update(
                    per_row.get(n, ()))

    # The category of a hiding place does NOT matter, it turned out: Blips
    # showed in Uptown's trees in categories it never hides in in the base
    # game. What matters is hiding AT ALL - and for the whole party, since
    # Papa Bolt and Signibble, hiders both, never showed in tables shared
    # with Lava Lord or Jibanyan. Every member of a table is a place, so
    # asking each place for a hider is asking it of the whole party.
    def broad(tagset):
        return {"hide" if t.startswith("w") else t for t in tagset}

    def fits(taker, area, held):
        if not hide_ok(taker, area, held):
            return False
        if kinds is None:
            return True
        return broad(need.get((area, held), set())) <= broad(
            kinds[1].get(taker, set()))

    # Every place to fill, rank by rank: one per (zone, Yo-kai of the zone).
    places, wild_somewhere = {}, set()
    held_back = {}                  # area -> script ids left in place there
    for area, rows in rows_of.items():
        mine = keep_in.get(area, set())
        held_back[area] = {e.values[YOKAI_IN_ENC] for e in rows
                           if shared_of.get(e.values[YOKAI_IN_ENC]) in mine}
        here = sorted({e.values[YOKAI_IN_ENC] for e in rows
                       if shared_of.get(e.values[YOKAI_IN_ENC]) not in keep
                       and shared_of.get(e.values[YOKAI_IN_ENC]) not in mine
                       and (pool_ok is None
                            or e.values[YOKAI_IN_ENC] in pool_ok)})
        for rank, group in _by_rank(here, shared_of, vanilla_rank).items():
            places.setdefault(rank, []).extend((area, i) for i in group)
        wild_somewhere |= {i for i in here if wild_place(area, i)}
    # Who must be drawn at least once, onto a WILD place: every Yo-kai met in
    # the wild in the base game, but those a chapter hands over and those that
    # keep a zone of their own. Until 2026-12-19 the 106 of yokaispot_common
    # were left out too, as met there - but a Yo-kai Spot only shows a Yo-kai
    # through the lens, nobody is befriended there (ANT), and some 18 Yo-kai a
    # seed stood nowhere.
    at_home = {shared_of.get(i) for area, held in held_back.items()
               for i in held if wild_place(area, i)}
    must = {i for i in known if i in wild_somewhere
            and (shared_of[i] not in STORY_GIVEN
                 or shared_of[i] in WILD_GIFTS)
            and shared_of[i] not in at_home}

    replacement = {area: {} for area in rows_of}
    # A Yo-kai held in its zone already stands there, so no other Yo-kai of
    # the zone may be turned into it: two would collapse into one. Matched by
    # shared id, since a taker may be another form of the same Yo-kai.
    used = {area: set(held_back[area]) for area in rows_of}
    held_shared = {area: {shared_of.get(i) for i in held_back[area]}
                   for area in rows_of}
    stuck, missed = [], []
    no_room = []                    # exclusive Yo-kai no place is left for
    # The map shows a wandering party's FIRST member, the others are only met
    # in the fight (ANT, 2026-12-20, could not find Damona: third of a party
    # Ledballoon led). An exclusive Yo-kai leads, as long as it can.
    leads = set()
    if kinds is not None and guests:
        for area in rows_of:
            chara = [e.values[YOKAI_IN_ENC] for e in rows_of[area]]
            for e in CfgBin(None, raw[files[area]]).by_key("ENCOUNT_TABLE"):
                key, first = e.values[0], e.values[1]
                if "pos" in kinds[0].get(area, {}).get(key, ()) and \
                        (reach is None or key in reach.get(area, ())) and \
                        first < len(chara):
                    leads.add((area, chara[first]))

    def seen_at(taker, place):
        return taker not in guests or not leads or place in leads

    if kwargs.get("trade"):
        traded = make_room(
            rank_now, sorted(kwargs["trade"]), rng,
            {shared_of[t]: {(area, held) for rank in places
                            for area, held in places[rank]
                            if wild_place(area, held)
                            and t not in used[area]
                            and shared_of[t] not in held_shared[area]
                            and seen_at(t, (area, held))
                            and fits(t, area, held)}
             for t in sorted(must) + guests},
            {p: rank for rank in places for p in places[rank]},
            extra={shared_of[t] for t in guests})
        if traded:
            report(f"   YStR: {traded} more rank trade(s), so that every wild "
                   f"Yo-kai finds a place of its rank")
    by_effective = {}
    for i in known:
        by_effective.setdefault(rank_now[shared_of[i]], []).append(i)
    for rank in sorted(places):
        todo = list(places[rank])
        rng.shuffle(todo)
        takers = sorted(by_effective.get(rank, []))
        first = [t for t in takers if t in must]
        rng.shuffle(first)
        rest = []
        # A place that NO Yo-kai of its rank can take - one only an
        # all-round hider fits, say - keeps its own. Claimed before anything
        # is drawn, so no other place of the zone is turned into it.
        for area, held in list(todo):
            if not any(fits(t, area, held) for t in takers):
                used[area].add(held)
                todo.remove((area, held))
                stuck.append((area, RANKS[rank]))
        # First the ones that would otherwise vanish, one WILD place each: a
        # matching, so a Yo-kai with few places that fit moves another one
        # along instead of going without. An unwanted zone only when nothing
        # else does.
        open_to = [p for p in todo if wild_place(*p)]
        taken = {}                       # place -> who it is kept for

        def settle(taker, seen, anywhere):
            for place in options[taker]:
                if place in seen or (not anywhere
                                     and unwanted(taker, place[0])):
                    continue
                seen.add(place)
                if place not in taken or settle(taken[place], seen, anywhere):
                    taken[place] = taker
                    return True
            return False

        more = [t for t in takers if t in guests]
        rng.shuffle(more)
        options = {}
        for t in first + more:
            options[t] = [(area, held) for area, held in open_to
                          if t not in used[area]
                          and shared_of.get(t) not in held_shared[area]
                          and fits(t, area, held)]
            rng.shuffle(options[t])
        left = [t for t in first if not settle(t, set(), False)]
        missed += [t for t in left if not settle(t, set(), True)]
        # Then the exclusive ones, in what is left: a place moved along never
        # leaves the one who had it without.
        anywhere_for = {t: options[t] for t in more}
        for t in more:
            options[t] = [p for p in options[t] if seen_at(t, p)]
        behind = [t for t in more if not settle(t, set(), False)]
        for t in behind:
            options[t] = anywhere_for[t]
        no_room += [t for t in behind if not settle(t, set(), False)]
        for area, held in todo:
            pick = taken.get((area, held))
            if pick is None:
                rest.append((area, held))
                continue
            replacement[area][held] = pick
            used[area].add(pick)
        # ...then every other place, drawn freely, never twice in one zone,
        # the tightest first so they are not left with nobody.
        def choices_for(area, held):
            out = [t for t in takers if t not in used[area]
                   and shared_of.get(t) not in held_shared[area]
                   and fits(t, area, held)]
            return [t for t in out if not unwanted(t, area)] or out
        rest.sort(key=lambda p: len(choices_for(*p)))
        for area, held in rest:
            choices = choices_for(area, held)
            if not choices:
                # Everyone who fits is already used in this zone. Its own
                # Yo-kai is the only safe answer - unless it is taken too.
                if held not in used[area]:
                    used[area].add(held)
                stuck.append((area, RANKS[rank]))
                continue
            pick = rng.choice(choices)
            replacement[area][held] = pick
            used[area].add(pick)

    # NOBODY ONLY IN RARE PLACES, as far as it goes (ANT, 2026-11-30): a
    # Yo-kai drawn only onto places where it shows rarely (under RARE_SPOT
    # percent a search, kwargs "chance": (zone, base-game Yo-kai) -> chance)
    # takes a common place from a Yo-kai of its rank that has two, under the
    # same rules as the draw: same rank, one Yo-kai per zone, and only where
    # it can be met that way.
    chance = kwargs.get("chance")
    rescued = 0
    if chance:
        def good(place):
            return chance.get(place, 0.0) >= RARE_SPOT

        def owners():
            out = {}
            for area, rows in rows_of.items():
                for held in sorted({e.values[YOKAI_IN_ENC] for e in rows}):
                    taker = replacement[area].get(held, held)
                    out.setdefault(taker, []).append((area, held))
            return out

        places_now = owners()
        rare_only = [t for t in sorted(places_now) if t in known
                     and not any(good(p) for p in places_now[t])
                     and any(chance.get(p, 0.0) > 0 for p in places_now[t])]
        rng.shuffle(rare_only)
        for taker in rare_only:
            rank = rank_now.get(shared_of.get(taker))
            options = []
            for other, places in sorted(places_now.items()):
                if other == taker or other not in known or \
                        rank_now.get(shared_of.get(other)) != rank:
                    continue
                common = [p for p in places if good(p)]
                if len(common) < 2:
                    continue          # it keeps a common place of its own
                for area, held in common:
                    if replacement[area].get(held) != other:
                        continue      # a place left as it was, not drawn
                    if taker in used[area] or unwanted(taker, area) or \
                            shared_of.get(taker) in held_shared[area] or \
                            not fits(taker, area, held):
                        continue
                    options.append((area, held))
            if not options:
                continue
            area, held = rng.choice(options)
            other = replacement[area][held]
            replacement[area][held] = taker
            used[area].add(taker)
            if other not in replacement[area].values():
                used[area].discard(other)
            rescued += 1
            places_now = owners()

    if kwargs.get("lost") is not None:
        kwargs["lost"].extend(missed)
    moved_rows = 0
    for area, rows in rows_of.items():
        for entry in rows:
            held = entry.values[YOKAI_IN_ENC]
            new = replacement[area].get(held, held)
            if new != held:
                tables[area].set(entry, YOKAI_IN_ENC, new)
                moved_rows += 1
            # And last, the legendary swap, so that whoever ends up standing
            # here is never a Yo-kai that cannot be caught.
            if swap and new in swap:
                tables[area].set(entry, YOKAI_IN_ENC, swap[new])

    report(f"   YSpR: {moved_rows} physical encounter(s) out of "
           f"{sum(len(r) for r in rows_of.values())} in "
           f"{len(tables)} zone(s), one Yo-kai per Yo-kai and per zone, "
           f"{len(must) - len(missed)}/{len(must)} Yo-kai no chapter gives "
           f"placed at least once in the wild"
           + ("" if reach is not None else
              " (no encounter_reach.json: every table counted)"))
    if rescued:
        report(f"      {rescued} Yo-kai given a common place besides their "
               f"rare ones")
    if stuck:
        report(f"      {len(stuck)} place(s) left as they are for lack of "
               f"candidates of the right rank: {stuck[:4]}")
    if guests:
        report(f"      {len(guests) - len(no_room)}/{len(guests)} Yo-kai the "
               f"base game only gives in the Crank-a-kai placed in the wild")
    if missed:
        report(f"      {len(missed)} Yo-kai with no place at all: {missed[:6]}")
    return {t.name: bytes(t.data) for t in tables.values()
            if t.data != t.config.raw}


def make_room(rank_now, trade, rng, options, rank_of_place, extra=()):
    """Trade ranks until every wild Yo-kai can stand somewhere, in place.

    Since YStR covers all 218 Yo-kai (ANT, 2026-12-20), the 38 that are never
    wild in the base game - 29 of them rank A or S - trade with the wild ones,
    so a rank can end up with more wild Yo-kai than it has places: 37 Yo-kai
    are rank S and the world has 23 rank S places. Left alone, 4 to 13 Yo-kai a
    seed stood nowhere, and drawing every rank again (RANK_TRIES) almost never
    fell on a good one. So only the ones in trouble move: each trades its rank
    with another Yo-kai, which keeps the counts of every rank.

    trade           who may trade (shared ids)
    options         shared id of every Yo-kai that must stand -> its places
    rank_of_place   place -> the rank it asks for
    extra           those of `options` that stand only if there is room (the
                    exclusive Yo-kai): served after the others, and never at
                    the cost of one of them
    Returns the number of trades."""
    order = sorted(options, key=lambda w: (w in extra, w))

    def cost(who):
        return sum(1 if w in extra else len(options) for w in who)

    def nowhere(rank):
        """The Yo-kai of this rank left without a place: a matching."""
        taken = {}

        def settle(who, seen):
            for place in sorted(options[who]):
                if rank_of_place[place] != rank or place in seen:
                    continue
                seen.add(place)
                if place not in taken or settle(taken[place], seen):
                    taken[place] = who
                    return True
            return False
        return [w for w in order if rank_now[w] == rank
                and not settle(w, set())]

    lost = {rank: nowhere(rank) for rank in sorted(set(rank_of_place.values()))}
    trades = 0
    hopeless = set()
    for _ in range(400):
        stuck = [(r, w) for r in sorted(lost) for w in lost[r]
                 if w in trade and w not in hopeless]
        stuck = [x for x in stuck if x[1] not in extra] or stuck
        if not stuck:
            break
        rank, who = rng.choice(stuck)
        others = [o for o in trade if rank_now[o] != rank]
        rng.shuffle(others)
        for other in others:
            there = rank_now[other]
            rank_now[who], rank_now[other] = there, rank
            now = {r: nowhere(r) for r in (rank, there) if r in lost}
            if sum(map(cost, now.values())) < cost(lost[rank]) + cost(
                    lost.get(there, ())):
                lost.update(now)
                trades += 1
                break
            rank_now[who], rank_now[other] = rank, there
        else:
            if who not in extra:
                break                # no single trade helps: drawn again
            hopeless.add(who)
    return trades


RANK_TRIES = 30
# Maps with wild tables the logic does not know (no MAP_COSTS entry): filled
# like any other, but standing there alone is no way to be met (2026-12-19).
NO_LOGIC_AREAS = {"t100d01", "t103d30"}
RARE_SPOT = 10.0      # percent a search: under it, a place is a rare one


def _by_rank(ids, shared_of, vanilla_rank):
    """The ids of one zone, grouped by the rank they had in the base game."""
    groups = {}
    for i in ids:
        shared = shared_of.get(i) if shared_of else None
        if shared is None or shared not in vanilla_rank:
            continue
        groups.setdefault(vanilla_rank[shared], []).append(i)
    return groups


def encounter_names(names):
    """One encounter file per map: the newest, skipping the position files.

    Chosen from BASENAMES alone - `t101g00_enc_0.02m.cfg.bin` names its map
    before the mark and its version after - because the installer has only the
    names inside the player's archive, no romfs to walk. Several versions of a
    map's table ship side by side and the game reads the last.
    """
    best = {}
    for name in names:
        if not name.endswith(".cfg.bin"):
            continue
        if ENC_MARK not in name or ENC_SKIP in name:
            continue
        area = name.split(ENC_MARK)[0]
        # Only a MAP's own table. The installer reads the archive, which is
        # flat, so `battle/common_enc_*` arrived here as an area called
        # "common" - and that one holds the static and boss encounters, a
        # different feature and one that can break the story. Map ids are all
        # "t" and three digits.
        if not (len(area) > 4 and area[0] == "t" and area[1:4].isdigit()):
            continue
        if area not in best or name > best[area]:
            best[area] = name
    return dict(sorted(best.items()))


def encounter_versions(names):
    """area -> the OLDER encounter tables of a map (encounter_names keeps the
    newest, the one the game reads): 25 maps ship 0.01 and 0.02l beside
    0.02m, leftovers of the editor."""
    newest = encounter_names(names)
    out = {}
    for name in names:
        if not name.endswith(".cfg.bin") or ENC_MARK not in name \
                or ENC_SKIP in name:
            continue
        area = name.split(ENC_MARK)[0]
        if area in newest and name != newest[area]:
            out.setdefault(area, []).append(name)
    return {a: sorted(v) for a, v in sorted(out.items())}


def follow_versions(raw, changed):
    """The older tables of each map given the same Yo-kai as its newest one.

    ANT, 2026-11-30: whichever table the game reads, the same Yo-kai. The
    newest table's changes are read as a map, original -> replacement, per
    zone, and applied to every row of the older ones that names an original;
    a Yo-kai only the older tables know stays as it is.
    """
    out = {}
    newest = encounter_names(raw)
    for area, older in encounter_versions(raw).items():
        name = newest[area]
        if name not in changed:
            continue
        before = _enc_rows(raw, name)
        after = _enc_rows(changed, name)
        mapping = {}
        for a, b in zip(before, after):
            held, now = a.values[YOKAI_IN_ENC], b.values[YOKAI_IN_ENC]
            if held != now:
                mapping.setdefault(held, now)
        if not mapping:
            continue
        for old in older:
            try:
                table = Table(old, ENC_TABLE, raw=raw[old])
            except SystemExit:
                continue
            for e in table.rows:
                held = e.values[YOKAI_IN_ENC]
                if held in mapping:
                    table.set(e, YOKAI_IN_ENC, mapping[held])
            if table.data != table.config.raw:
                out[old] = bytes(table.data)
    return out


def cycle(items, rng):
    """A permutation in ONE cycle: nobody keeps their own place."""
    order = list(items)
    rng.shuffle(order)
    return {order[i]: order[(i + 1) % len(order)] for i in range(len(order))}


def status_parts(status):
    """YStR's parts (ANT, 2026-11-29: choose which stats are randomised): a
    set out of STATUS_PARTS. True - a patch from before the choice - is all
    of them, False or empty none."""
    if status is True:
        return set(STATUS_PARTS)
    if not status:
        return set()
    if isinstance(status, str):
        status = [status]
    return {p for p in status if p in STATUS_PARTS}


# Medallium checks easy to befriend (ANT, 2026-12-06): the Yo-kai whose entry
# holds a progression or useful item get "au moins 50%", more when the Befriend
# Rate or Befriend Guarantee already give more, "car des fois on y passe
# beaucoup trop de temps". A class row is shared, and there is no free one (the
# nine rows are class 0, never, and 1..8), so: every befriendable form of such
# a Yo-kai is put in class 1 for all six copies, and class 1's base N is
# lowered to 2 (a 1/2 chance before food) if it is not lower already. Class 1
# is otherwise only the FIRST copy of twenty common early Yo-kai (Pandle,
# Buhu, Dulluma...), which become 1 in 2 as well; nobody gets harder.
BOOST_CLASS, BOOST_N = 1, 2


def befriend_boost(param, friend_rows, boost):
    """Write the boost into `param` (a Table): see BOOST_CLASS. Returns the
    number of forms moved to the class."""
    boost = set(boost or ())
    if not boost:
        return 0
    moved = 0
    nibbles = 0
    for k in range(6):
        nibbles |= BOOST_CLASS << (28 - 4 * k)
    # param.get, not .values: the multiplier, the guarantee and YStR have
    # written into the buffer already, and .values is what was parsed
    for e in param.rows:
        value = param.get(e, BEFRIEND_IN_PARAM)
        if (e.values[SHARED_IN_PARAM] in boost and value
                and e.values[SHOWN_IN_PARAM]):
            param.set(e, BEFRIEND_IN_PARAM, nibbles | (value & 0xFF))
            moved += 1
    row = friend_rows[BOOST_CLASS]
    if param.get(row, BASE_IN_FRIEND) > BOOST_N:
        param.set(row, BASE_IN_FRIEND, BOOST_N)
    return moved


# The daily fights (ANT, 2026-12-26): the nine Yo-kai the game puts up once a
# day ("edy_" battles of battle/common_enc) are a sure befriend. A class is
# a nibble of chara_param[27] per copy owned, and the game finds its row as
# row[class] only while class < the rows' count (0x004858F8: "ldrh r0,
# [r0, #0xa2]; cmp r0, r1"), so a tenth row, class 9 with N = 1, is theirs
# alone: nobody else is made easier. Their own script ids, every form of
# them follows through the shared id (Grainpa's fight puts up a form of its
# own, 0x9942143C).
DAILY_YOKAI = {0x316E7888: "Awevil", 0x274A9B9F: "Corptain",
               0x6A4DB301: "Skreek", 0x442FF647: "Grainpa",
               0x743B4659: "Sapphinyan", 0xE4845BC8: "Emenyan",
               0x93836B5E: "Rubinyan", 0xA51E453D: "Topanyan",
               0x033C76CF: "Dianyan"}
DAILY_BATTLES = ("edy_y712_01", "edy_y053_01", "edy_y323_01", "edy_y413_01",
                 "edy_y337_01", "edy_y338_01", "edy_y339_01", "edy_y340_01",
                 "edy_y336_01")
DAILY_CLASS = 9
FRIEND_KEY = "CHARA_FRIEND_RATE_INFO"
# battle -> the script id it puts up in the base game (same order)
DAILY_VANILLA = dict(zip(DAILY_BATTLES, DAILY_YOKAI))
# Each "edy_" table holds one ENCOUNT_CHARA row: [script id, level, 3, 1, 1,
# 1, 5] (Awevil 40, Corptain 38, Skreek 33, Grainpa 27, the Orenyan 10).
#
# Randomized with YSpR (ANT, 2026-12-27: "les 9 sont randomisés dans la
# logique avec leur règle d'accès"): like the crosswalk fight, each daily
# fight puts up a Yo-kai drawn at generation (plan "daily": {battle: script
# id}), nine different ones, at the fight's level; the logic gives that
# Yo-kai the fight's way in (medallium_logic, make_apworld.daily_ok). The
# map's own NPC (the Orenyan standing with its Bell, Awevil's ...) is left
# as it is: it starts the fight. The sure befriend follows the picks.


def daily_picks(raw, seed, nowhere=()):
    """{battle: script id} for the nine daily fights this seed: Yo-kai that
    can be befriended and show in the Medallium, never a legendary, nine
    different ones (after the shuffle, like crosswalk_pick).

    First the Yo-kai with no way at all (`nowhere`: their shared ids,
    make_plan asks the logic - Daily Fights Rescue): the exclusive ones
    only take the room the others leave, and Awevil and Corptain - met
    nowhere but in their daily fight - were then nowhere at all on half the
    seeds; Gilgaros, no legendary any more, once in 80. The rest drawn at
    random."""
    pool, shared_of = daily_pool(raw)
    rng = random.Random(f"{seed}-daily")
    need = len(DAILY_BATTLES)
    nowhere = {s & 0xFFFFFFFF for s in nowhere}
    lost = sorted(s for s in pool if shared_of[s] & 0xFFFFFFFF in nowhere)
    first = rng.sample(lost, min(need, len(lost)))
    rest = rng.sample(sorted(set(pool) - set(first)), need - len(first))
    picks = first + rest
    rng.shuffle(picks)
    return dict(zip(DAILY_BATTLES, picks))


def daily_pool(raw):
    """([script id], {script id: shared id}): who a daily fight may put
    up - befriendable, in the Medallium, no legendary, one script each."""
    param = [e.values for e in CfgBin(None, raw[os.path.basename(PARAM[0])])
             .by_key(PARAM[1])]
    shared_of = {r[0] & 0xFFFFFFFF: r[SHARED_IN_PARAM] for r in param}
    base = {e.values[SHARED_IN_BASE]: e.values for e in
            CfgBin(None, raw[os.path.basename(BASE[0])]).by_key(BASE[1])}
    legends = set()
    name = os.path.basename(LEGEND[0])
    if name in raw:
        for e in CfgBin(None, raw[name]).by_key(LEGEND[1]):
            legends.add(e.values[YOKAI_IN_LEGEND])
    pool, seen = [], set()
    for r in param:
        shared = r[SHARED_IN_PARAM]
        if shared in seen or not r[SHOWN_IN_PARAM] or not r[SCOUT_IN_PARAM]:
            continue
        seen.add(shared)
        if r[0] in legends or base.get(shared, [0] * 14)[LEGEND_IN_BASE]:
            continue
        pool.append(r[0] & 0xFFFFFFFF)
    return pool, shared_of


def apply_daily(raw, daily):
    """{name: bytes}: every common_enc version in `raw` with each daily
    fight's Yo-kai turned into the plan's, at the level the fight had."""
    tables = {zlib.crc32(b.encode()): s for b, s in daily.items()}
    out = {}
    for name in sorted(raw):
        if not (name.startswith(COMMON_ENC) and name.endswith(".cfg.bin")):
            continue
        c = CfgBin(None, raw[name])
        chara = c.by_key("ENCOUNT_CHARA")
        data = bytearray(raw[name])
        for t in c.by_key("ENCOUNT_TABLE"):
            script = tables.get(t.values[0] & 0xFFFFFFFF)
            if script is None:
                continue
            for i in set(t.values[1:5]):
                if i < len(chara):
                    struct.pack_into("<I", data, chara[i].values_offset,
                                     int(script) & 0xFFFFFFFF)
        if data != raw[name]:
            out[name] = bytes(data)
    return out


def daily_guarantee(blob, scripts=None):
    """chara_param bytes with the befriending class DAILY_CLASS added (N 1,
    class 1's bonuses) and the daily fights' Yo-kai moved to it, every
    copy - `scripts` (the plan's picks) or the base game's nine. Already
    there: only the Yo-kai are moved again."""
    import cfgbin_edit
    c = CfgBin(None, blob)
    rows = c.by_key(FRIEND_KEY)
    if len(rows) == DAILY_CLASS:
        begin = [e for e in c.entries if e.key == FRIEND_KEY + "_BEGIN"]
        if len(begin) != 1 or begin[0].values != [DAILY_CLASS]:
            raise SystemExit("chara_param: the befriending classes are not "
                             "the game's nine")
        last = rows[-1]
        values = list(rows[1].values)
        values[BASE_IN_FRIEND] = 1
        entry = cfgbin_edit.encode_entry(
            zlib.crc32(FRIEND_KEY.encode()),
            [cfgbin_edit.INT] * len(values), values)
        blob = cfgbin_edit.insert(
            blob, [(last.values_offset + 4 * len(last.values), entry, 1)],
            counters=[(begin[0].values_offset, DAILY_CLASS + 1)])
        c = CfgBin(None, blob)
        rows = c.by_key(FRIEND_KEY)
    if len(rows) != DAILY_CLASS + 1 or rows[DAILY_CLASS].values[
            BASE_IN_FRIEND] != 1:
        raise SystemExit("chara_param: the daily fights' class did not "
                         "take")
    params = c.by_key(PARAM[1])
    shared = {r.values[0] & 0xFFFFFFFF: r.values[SHARED_IN_PARAM]
              for r in params}
    wanted = {shared[s] for s in (scripts or DAILY_YOKAI) if s in shared}
    nibbles = 0
    for k in range(6):
        nibbles |= DAILY_CLASS << (28 - 4 * k)
    data = bytearray(blob)
    for r in params:
        value = r.values[BEFRIEND_IN_PARAM]
        if r.values[SHARED_IN_PARAM] in wanted and value:
            struct.pack_into("<I", data, r.values_offset
                             + 4 * BEFRIEND_IN_PARAM,
                             (nibbles | (value & 0xFF)) & 0xFFFFFFFF)
    return bytes(data)


def shuffle(raw, status=False, spawns=False, legendary=False, friend=1.0,
            seed=0, report=print, forced=(), exp=1.0, money=1.0,
            chances=None, guarantee=False, hiding=None, boost=(), attempt=0):
    """Randomise the Yo-kai in tables handed over AS BYTES.

    Two independent things, which is ANT's design:

      status (YStR)  each Yo-kai takes another's attributes - its rank and its
                     befriending tier - 1:1, so the modded game has as many
                     rank S Yo-kai as the base game.
      spawns (YSpR)  every spot is repopulated, RANK BY RANK: a rank E spot
                     keeps a rank E Yo-kai. With YStR off that means one that
                     was E in the base game; with YStR on, one that may have
                     been anything and is E in the mod.

    Either can be used alone. Together they are what makes a spot's rank mean
    something while its occupant is unrecognisable.

    `raw` maps each of the three table file names to the game's own bytes; the
    return maps the names that changed to the modded bytes. This is the form
    the client installs with - it reads the tables out of the player's own
    archive, so nothing about where a romfs was extracted applies - and the
    command line below is the same work with files on disk.

    `forced` (Medallium Sanity) is the shared ids of the Yo-kai whose
    Medallium entry holds a progression or useful item. The logic dated that
    entry from the BASE GAME - where the Yo-kai is met and at what rank - so
    each of them is left exactly as the base game had it: rank, befriending
    tier, rarity, every spot and every encounter, and never legendary. Only
    its tribe moves, which no rule depends on.

    `boost` is the shared ids of the Yo-kai made easy to befriend, at least
    1 in 2 (befriend_boost), applied after the multiplier and the guarantee.

    `attempt`: the draw's own count of its new tries (RANK_TRIES).
    """
    forced = set(forced or ())
    status_was = status
    parts = status_parts(status)
    status = bool(parts)
    rng = random.Random(f"{seed}-{attempt}" if attempt else seed)
    param = Table(PARAM[0], PARAM[1], raw=raw[os.path.basename(PARAM[0])])
    base = Table(BASE[0], BASE[1], raw=raw[os.path.basename(BASE[0])])
    spot = Table(SPOT[0], SPOT[1], raw=raw[os.path.basename(SPOT[0])])
    # The befriending thresholds are rows of the SAME file as the parameters,
    # so they are a second row-set on param's buffer, never a second object.
    friend_rows = param.by("CHARA_FRIEND_RATE_INFO")

    on_spot = sorted({e.values[SHARED_IN_SPOT] for e in spot.rows})
    by_base = {e.values[SHARED_IN_BASE]: e for e in base.rows}
    # Only ORDINARY Yo-kai: with a real tribe and catchable on at least
    # one form. Sproink stands on spots with tribe 0 on every row and cannot
    # be caught - a special Yo-kai, not a wild one - and letting YStR move its
    # attributes handed "Untribe" to Beetler, which would take Beetler out of
    # every Medallium page. The tier-0 anchoring below was the same problem
    # met from the other side; this rule makes it unnecessary.
    first_param = {}
    catchable = set()
    for e in param.rows:
        first_param.setdefault(e.values[SHARED_IN_PARAM], e)
        if e.values[SCOUT_IN_PARAM]:
            catchable.add(e.values[SHARED_IN_PARAM])
    ordinary = {s for s, e in first_param.items()
                if e.values[TRIBE_IN_PARAM] and s in catchable}
    # ALL of them, whether a spot names them or not (ANT, 2026-12-20). This
    # list was `on_spot` until then, left over from the days the spots
    # themselves were shuffled: 105 Yo-kai traded their rank, classes and
    # rarity while the other 113 - Castelius Max, Kyubi, Tengu... - kept
    # the base game's, and nobody knew.
    movable = sorted(i for i in ordinary if i in by_base)
    special = [i for i in on_spot if i in by_base and i not in ordinary]
    # The forced ones take no part in the rank, tier and rarity cycles nor in
    # the spot pairing. Leaving them out of BOTH sides of the pairing keeps
    # every per-rank pairing the same size, since their rank does not move.
    placed = [i for i in movable if i not in forced]
    if forced:
        report(f"   Medallium: {len(forced)} Yo-kai kept as the base game "
               f"has them (their entry holds an important item)")
    if special:
        report(f"   {len(special)} special Yo-kai left as they "
               f"are: tribeless or impossible to catch")
    report(f"{len(spot.rows)} spot entry(ies), {len(on_spot)} distinct "
           f"Yo-kai, {len(movable)} with an entry")

    # (2026-12-06: Befriend Guarantee alone used to stop here too, and was
    # never written; it and the befriend boost are work of their own)
    if not status and not spawns and not legendary and friend == 1.0 \
            and exp == 1.0 and money == 1.0 and not guarantee and not boost:
        return {}

    # Ranks for EVERY Yo-kai with an entry, not only those on spots: the
    # physical encounters draw on 209 Yo-kai, most of which never stand on a
    # spot, and they need a rank too.
    vanilla_rank = {e.values[SHARED_IN_BASE]: e.values[RANK_IN_BASE]
                    for e in base.rows}
    rank_now = dict(vanilla_rank)
    # The encounter tables speak in script ids; everything else speaks in
    # shared ids, so one map between them.
    shared_of = {}
    for e in param.rows:
        shared_of.setdefault(e.values[0], e.values[SHARED_IN_PARAM])
    wild = {}
    script_of = {shared: script for script, shared in shared_of.items()}

    legend_files, swap = {}, {}
    # YKW's wild pool, read off the BASE GAME's parameters (param.rows still
    # holds them): catchable and shown in the Medallium.
    pool_ok = {e.values[0] for e in param.rows
               if e.values[SCOUT_IN_PARAM]
               and SHOWN_IN_PARAM < len(e.values)
               and e.values[SHOWN_IN_PARAM]}

    # ---- YStR: the Yo-kai's own attributes, permuted 1:1 among them.
    #
    # One cycle, so nobody keeps their own: rank and befriending tier travel
    # together, and because they travel in ONE permutation every count is
    # preserved by construction - as many rank S as vanilla, as many of each
    # tier, no arithmetic to check.
    tradable = []
    if parts:
        moved = cycle(placed, rng)
    if "rank" in parts:
        # The rank in a cycle of its own, without the story's three
        # (STORY_RANK), whose rank the base game's own encounters need. They
        # still take part in the spot pairing: their rank is unchanged, so
        # both sides of every per-rank pairing stay the same size.
        rank_set = [i for i in placed if i not in STORY_RANK]
        ranked = cycle(rank_set, rng)
        # The ranks AS THEY STAND, which is vanilla unless the legendary swap
        # has already moved some: permuting the vanilla ones would undo it.
        source = dict(rank_now)
        for i in rank_set:
            base.set(by_base[i], RANK_IN_BASE, source[ranked[i]])
            rank_now[i] = source[ranked[i]]
        tradable = rank_set

    tiers = {}
    for e in param.rows:
        tiers.setdefault(e.values[SHARED_IN_PARAM], []).append(e)
    if "befriend" in parts:
        # The befriending classes, chara_param[27], one value per Yo-kai: the
        # one its catchable forms carry. A form with another value - a
        # scripted variant, 0 - keeps its own. Every `placed` Yo-kai is
        # ordinary, so catchable, so none of the values that travel is 0 and
        # nobody becomes impossible to befriend.
        was = {}
        for i in placed:
            for e in tiers.get(i, []):
                if e.values[BEFRIEND_IN_PARAM]:
                    was[i] = e.values[BEFRIEND_IN_PARAM]
                    break
        want = {i: was[moved[i]] for i in was if moved[i] in was}
        for i, classes in want.items():
            for e in tiers[i]:
                if e.values[BEFRIEND_IN_PARAM] == was[i]:
                    param.set(e, BEFRIEND_IN_PARAM, classes)

    tribe_now, tribe_was, tribal = {}, {}, []
    if "tribe" in parts:
        # The tribe is the one attribute that is NOT 1:1 - ANT's rule,
        # 2026-11-26: each Yo-kai draws one of the eight real tribes, freely,
        # so the mod may have more Charming than the base game. Never 0
        # (Untribe, which takes a Yo-kai out of the Medallium pages) nor 9
        # (Boss); only ordinary Yo-kai are here, so none of them had either.
        # EVERY ordinary Yo-kai, not only those on spots: nothing ties a tribe
        # to a place, and limiting it to the spots left Tengu, Kyubi or
        # Komajiro with their own.
        tribal = sorted(i for i in ordinary if i in by_base and i in tiers)
        tribe_was = {i: tiers[i][0].values[TRIBE_IN_PARAM] for i in tribal}
        for i in tribal:
            if i in tiers:
                tribe_now[i] = rng.randint(TRIBE_FIRST, TRIBE_LAST)
                for e in tiers[i]:
                    param.set(e, TRIBE_IN_PARAM, tribe_now[i])

    rare_was = {i: by_base[i].values[RARE_IN_BASE] for i in placed}
    if "rarity" in parts:
        # And the rare flag. NOT the legendary one: those five are obtained by
        # finishing the Medallium, not in the wild, and moving the flag that
        # says so is the kind of change that makes a Yo-kai unobtainable -
        # the same reason tier 0 stays with its owner.
        for i in placed:
            base.set(by_base[i], RARE_IN_BASE, rare_was[moved[i]])

    if parts:
        changed_rank = sum(1 for i in placed
                           if rank_now[i] != vanilla_rank[i])
        changed_tribe = sum(1 for i in tribe_now
                            if tribe_now[i] != tribe_was.get(i))
        report(f"   YStR: {changed_rank}/{len(placed)} change rank, "
               f"{changed_tribe}/{len(tribal)} tribe, "
               f"{sum(1 for i in placed if rare_was[i] != rare_was[moved[i]]) if 'rarity' in parts else 0}"
               f" rarity ({', '.join(p for p in STATUS_PARTS if p in parts)})")

    # ---- YSpR: who stands where, RANK BY RANK.
    #
    # ANT's rule, and the whole point of the pair: a rank E spot stays a rank
    # E spot. What satisfies it is the rank the Yo-kai has IN THE MOD, so with
    # YStR off a spot keeps a Yo-kai of its own vanilla rank, and with YStR on
    # it gets one that may have been any rank in the base game and is now E.
    #
    # It works because YStR is a 1:1 permutation: for every rank, as many
    # Yo-kai END UP at that rank as held spots at it, so the two sides pair up
    # exactly. The assert says so rather than trusting it.
    # THE SPOTS ARE NOT TOUCHED (2026-11-26), which is YKWrandomizer's way:
    # it rewrites the encounter tables and never yokaispot_common. ANT found
    # nothing under Uptown's cars, bins and vending machines while the spots
    # were shuffled; most of those places are FIXED spots (one Yo-kai at
    # 100% at one object - Dimmy, Coughkoff, Jibanyan...), which evidently do
    # not take just anyone. So YSpR is the encounters only: wandering Yo-kai
    # and the hiding places of the watchmap, rank by rank, zone by zone.
    if spawns:
        special_all = {s for s in by_base if s not in ordinary}
        keep_in = {}
        for shared, areas in STORY_ZONES.items():
            for area in areas:
                keep_in.setdefault(area, set()).add(shared)
        seldom = {}
        for shared, areas in SELDOM_ZONES.items():
            for area in areas:
                seldom.setdefault(area, set()).add(shared)
        lost = []
        wild.update(encounters(raw, rank_now, vanilla_rank, rng, report,
                               shared_of=shared_of, seldom=seldom, lost=lost,
                               keep=special_all | forced,
                               reach=encounter_reach.load(),
                               kinds=encounter_reach.load_kinds(),
                               keep_in=keep_in, pool=pool_ok,
                               chance=chances, hiding=hiding,
                               guests=encounter_reach.EXCLUSIVE_YOKAI,
                               trade=tradable))
        for i in tradable:              # make_room may have traded some
            base.set(by_base[i], RANK_IN_BASE, rank_now[i])
        # Should the trades not be enough, the ranks are drawn again.
        if lost and "rank" in parts and attempt < RANK_TRIES:
            return shuffle(raw, status=status_was, spawns=spawns,
                           legendary=legendary, friend=friend, seed=seed,
                           report=report, forced=forced, exp=exp, money=money,
                           chances=chances, guarantee=guarantee,
                           hiding=hiding, boost=boost, attempt=attempt + 1)

    # ---- The legendary Yo-kai and their seals, LAST, over whatever the spawn
    # work left. That is safe for the rank rule because the swap exchanges the
    # RANK too: the former legendary takes the new one's place and its rank,
    # so every spot still hosts the rank it asked for. (Running this first was
    # tried and is worse: it changes who stands on the spots before YSpR has
    # counted them, and the per-rank pairing no longer adds up.)
    if legendary:
        current = dict(raw)
        current.update(wild)          # the encounter tables as YSpR left them
        # Met in the WILD only: a seal Yo-kai or a new legendary's
        # stand-in whose only place is a quest battle would not be.
        reach = encounter_reach.load()
        kinds = encounter_reach.load_kinds()
        in_world = set()
        for area, name in encounter_names(current).items():
            rows = _enc_rows(current, name)
            live = (None if reach is None
                    else wild_rows(current[name], reach.get(area, set())))
            if live is not None and kinds is not None:
                met = row_tags(current[name], kinds[0].get(area, {}))
                live = {n for n in live if met.get(n)
                        and area not in NO_LOGIC_AREAS}
            in_world |= {e.values[YOKAI_IN_ENC] for n, e in enumerate(rows)
                         if live is None or n in live}
        # ... or from a chapter. Not from a Yo-kai Spot (2026-12-19): nobody
        # is befriended there, and a seal that asked for one was never filled.
        in_world |= {script_of[i] for i in STORY_GIVEN if i in script_of}
        # A new legendary must stand on NO spot (the spots are the base
        # game's and stay so) and must WANDER somewhere now: the former
        # legendary, who hides and wanders nowhere in the base game, takes
        # its wandering places - a field Yo-kai shows whoever it is, as far
        # as anything seen so far says - while its hiding places go to a
        # same-rank hider (encounters(repopulate=False)).
        wanders = set()
        if kinds is not None:
            for area, name in encounter_names(current).items():
                rows = _enc_rows(current, name)
                live = wild_rows(current[name], reach.get(area, set())) \
                    if reach is not None else None
                per_row = row_tags(current[name], kinds[0].get(area, {}))
                for n, e in enumerate(rows):
                    t = per_row.get(n, set())
                    if (live is None or n in live) and "pos" in t and not any(
                            x.startswith("w") for x in t):
                        wanders.add(e.values[YOKAI_IN_ENC])
        spotted = {spot.get(e, SHARED_IN_SPOT) for e in spot.rows}
        legend_files, swap = legends(current, base, param, in_world,
                                     shared_of, rng, report, rank_now,
                                     never=forced | spotted,
                                     allowed=None if kinds is None else
                                     {shared_of.get(i) for i in wanders})
        if swap:
            # Wherever a new legendary stood, the Yo-kai it replaced stands.
            # Who heads which hiding table NOW: the base game's list knew
            # nobody of the shuffled zones, so a stand-in could be put at the
            # head of a table whose objects it never hides in, and the table
            # was never met - 11 seeds out of 61 (2026-12-19).
            if hiding:
                import medallium_logic
                hiding = (hiding[0], medallium_logic.heads(current, hiding[0]))
            wild.update(encounters(current, rank_now, vanilla_rank, rng,
                                   report, shared_of=shared_of, swap=swap,
                                   repopulate=False, pool=pool_ok,
                                   kinds=kinds, hiding=hiding))

    # the befriending table, multiplied. The BASE chance is 1/N with N in
    #    column 0, so multiplying the chance by x divides N by x - this is
    #    what the option failed to do until 2026-11-26: it multiplied only the
    #    food and Popularity bonuses, and an unfed Yo-kai kept its 1/128. N
    #    stays at least 1 (always). The bonuses are multiplied too, each
    #    capped by the denominator; the Unpopularity malus and the Wisp's
    #    bonus are left as they are.
    if friend != 1.0:
        for e in friend_rows:
            cap = (e.values[DENOM_IN_FRIEND]
                   if DENOM_IN_FRIEND < len(e.values) else 10000) or 10000
            n = e.values[BASE_IN_FRIEND]
            if n > 0:
                param.set(e, BASE_IN_FRIEND, max(1, int(round(n / friend))))
            for i in FRIEND_BONUSES:
                if i < len(e.values) and e.values[i] > 0:
                    param.set(e, i,
                              min(cap, int(round(e.values[i] * friend))))
    # Befriend Guarantee (ANT, 2026-11-30): every befriendable Yo-kai says
    # yes. N = 1 makes the base chance 1/1; class 0 (never befriendable:
    # bosses, legendaries) has no row of its own and stays out. The game
    # still gives only one per battle unless All Befriending Possibilities
    # is on.
    if guarantee:
        for e in friend_rows:
            if e.values[BASE_IN_FRIEND] > 0:
                param.set(e, BASE_IN_FRIEND, 1)
    befriend_boost(param, friend_rows, boost)

    # The EXP a defeated Yo-kai gives (ANT, 2026-11-29: "an experience
    # multiplier"). chara_param[30] is its BASE, B (Komasan 18, Walkappa
    # 18 on mtwildwood). The game turns B into EXP in its code, and a B up to
    # 100 is multiplied there (install.py writes the code patch): doubling B
    # itself pushed the tutorial Buhu's 70 over 100, where the game hands B
    # over as it is - 140 EXP instead of 12. Only a B ABOVE 100 is given
    # unchanged, so only those rows are multiplied here, which is exact.
    if exp != 1.0:
        for e in param.rows:
            v = e.values[EXP_IN_PARAM]
            if isinstance(v, int) and v > EXP_RAW_ABOVE:
                param.set(e, EXP_IN_PARAM,
                          min(EXP_CAP, max(EXP_RAW_ABOVE + 1,
                                           int(round(v * exp)))))
    # Money Rate, the same way (ANT, 2026-11-29): the money twin of the EXP
    # formula (code 0x00403F64) hands a base above 100 over as it is, so
    # only those rows are multiplied here; install.py patches the rest.
    if money != 1.0:
        for e in param.rows:
            v = e.values[MONEY_IN_PARAM]
            if isinstance(v, int) and v > EXP_RAW_ABOVE:
                param.set(e, MONEY_IN_PARAM,
                          min(EXP_CAP, max(EXP_RAW_ABOVE + 1,
                                           int(round(v * money)))))

    written ={t.name: bytes(t.data) for t in (spot, base, param)
               if t.data != t.config.raw}
    written.update(wild)
    written.update(legend_files)
    # the older versions of each map's table, the same Yo-kai as the newest
    written.update(follow_versions(raw, written))
    return written


def _enc_rows(raw, name):
    """The ENCOUNT_CHARA rows of one encounter file, or nothing."""
    try:
        return CfgBin(None, raw[name]).by_key(ENC_TABLE)
    except Exception:
        return []


def vanilla_tables():
    """Everything the randomiser reads, as the game ships it.

    The three character and spot tables, plus one encounter table per map -
    the same set the installer hands over, except that it reads them out of
    the player's own archive instead of an extracted romfs.
    """
    out = {}
    for rel, _key in (PARAM, BASE, SPOT, LEGEND):
        with open(source(rel), "rb") as f:
            out[os.path.basename(rel)] = f.read()

    maps = os.path.join(ROMFS, "map")
    everywhere = {}
    for folder in sorted(os.listdir(maps)):
        here = os.path.join(maps, folder)
        if os.path.isdir(here):
            for name in os.listdir(here):
                everywhere[name] = os.path.join(here, name)
    names = list(encounter_names(everywhere).values())
    names += [n for v in encounter_versions(everywhere).values() for n in v]
    for name in names:
        with open(everywhere[name], "rb") as f:
            out[name] = f.read()
    return out


# ---- The shuffle decided at GENERATION (2026-11-30).
#
# Medallium Sanity's logic has to know where every Yo-kai is and what rank it
# has AFTER YSpR and YStR, and the generator has no game files. It does not
# need them: shuffle() only reads ids, ranks, classes and the encounter
# tables' wiring, which are the same in every USA copy. So:
#
#   model_from_raw  those values (and only those), taken once from the romfs
#                   into research/yokai_model.json, which the apworld carries
#   make_plan       the generator rebuilds stand-in tables from the model,
#                   runs the very same shuffle() on them and keeps every value
#                   it changed: (file, key, row, field, value). That is the
#                   plan, and it travels in the .apyw1
#   apply_plan      the installer writes the plan into the player's own
#                   tables - no shuffle runs there any more
#
# The multipliers (befriending, EXP, money) are not decisions and stay the
# installer's. test_fixes.py proves apply_plan(make_plan(...)) gives the exact
# bytes shuffle() gives, option by option, seed by seed.
MODEL = os.path.join(ROOT, "research", "yokai_model.json")
PLAN_FORMAT = 1
ENC_KEYS = {ENC_TABLE: {0, 1}, "ENCOUNT_TABLE": None}


def model_keep(name):
    """key -> the fields the shuffle reads (None: all) for one table file."""
    if name == os.path.basename(PARAM[0]):
        return {PARAM[1]: {0, SHARED_IN_PARAM, TRIBE_IN_PARAM, SCOUT_IN_PARAM,
                           49, SHOWN_IN_PARAM},
                "CHARA_FRIEND_RATE_INFO": set()}
    if name == os.path.basename(BASE[0]):
        return {BASE[1]: {SHARED_IN_BASE, 4, RANK_IN_BASE, RARE_IN_BASE,
                          LEGEND_IN_BASE}}
    if name == os.path.basename(SPOT[0]):
        return {SPOT[1]: {SHARED_IN_SPOT, RATE_IN_SPOT}}
    if name == os.path.basename(LEGEND[0]):
        return {LEGEND[1]: None}
    if ENC_MARK in name:
        return ENC_KEYS
    return {}


def model_from_raw(raw):
    """The values the shuffle reads, from the game's own tables."""
    names = [os.path.basename(rel) for rel, _key in (PARAM, BASE, SPOT, LEGEND)]
    names += list(encounter_names(raw).values())
    names += [n for v in encounter_versions(raw).values() for n in v]
    files = {}
    for name in names:
        if name not in raw:
            continue
        keep = model_keep(name)
        keys = {}
        for e in CfgBin(None, raw[name]).entries:
            if e.key not in keep:
                continue
            fields = keep[e.key]
            keys.setdefault(e.key, []).append([
                "".join(str(t) for t in e.types),
                {str(i): v for i, v in enumerate(e.values)
                 if fields is None or i in fields}])
        files[name] = keys
    return {"format": PLAN_FORMAT, "files": files}


def raw_from_model(model):
    """Stand-in tables: the model's values, zero everywhere else, in a
    cfg.bin the shuffle reads like the real one."""
    from cfgbin_edit import encode_entry
    import zlib
    out = {}
    for name, keys in model["files"].items():
        body, count = bytearray(), 0
        for key, rows in keys.items():
            crc = zlib.crc32(key.encode())
            for types, values in rows:
                kinds = [int(c) for c in types]
                full = [0.0 if k == 2 else 0 for k in kinds]
                for i, v in values.items():
                    full[int(i)] = v
                body += encode_entry(crc, kinds, full)
                count += 1
        tail = b"".join(k.encode() + b"\0" for k in keys) + b"\x01t2b"
        out[name] = (struct.pack("<4I", count, 0x10 + len(body), 0, 0)
                     + bytes(body) + tail)
    return out


def _rows_by_key(blob):
    out = {}
    for e in CfgBin(None, blob).entries:
        out.setdefault(e.key, []).append(e)
    return out


# The crosswalk fight (ANT, 2026-12-05): jaywalk ten times (cross on red
# without pressing the button) and Snartle attacks. With YSpR another Yo-kai
# stands there, drawn at generation (plan "crosswalk": its script id).
#
# Where it lives, corrected 2026-12-06 (ANT: "pour Snartle, ca ne marche
# toujours pas"). The first guess was ENCOUNT_TABLE 0x04529721, which no
# script names - but it is one of a run of tables holding a single Yo-kai
# three times at level 0, one table per Yo-kai, and not this fight. The fight
# is named in the map scripts: every crosswalk of t101g00, t104g00, t105g00
# and t106g00 shows "sysmes_fail_cross_walk" then calls
# sub13612("ev51_btl00NN", "t100b52"), a battle whose table id is the CRC32
# of that name (as for every ev*/eys* battle). Four of them, one Snartle each
# at level 9, 20, 41 and 85, and each a Snartle of its own: script ids that
# share Snartle's Medallium id but carry boss stats.
CROSSWALK_BATTLES = ("ev51_btl0030", "ev51_btl0035", "ev51_btl0040",
                     "ev51_btl0045")
CROSSWALK_TABLES = {zlib.crc32(n.encode()) for n in CROSSWALK_BATTLES}
CROSSWALK_SNARTLES = {0x99860887, 0x008F593D, 0x778869AB, 0xE9ECFC08}
CROSSWALK_VANILLA = 0xFCF8E405            # Snartle's own script id
COMMON_ENC = "common_enc_"


def crosswalk_pick(raw, seed):
    """The script id of the Yo-kai the crosswalk fight puts up this seed:
    one that can be befriended and shows in the Medallium, never a
    legendary (after the shuffle, so the new legendaries are left out)."""
    param = [e.values for e in CfgBin(None, raw[os.path.basename(PARAM[0])])
             .by_key(PARAM[1])]
    base = {e.values[SHARED_IN_BASE]: e.values for e in
            CfgBin(None, raw[os.path.basename(BASE[0])]).by_key(BASE[1])}
    legends = set()
    name = os.path.basename(LEGEND[0])
    if name in raw:
        for e in CfgBin(None, raw[name]).by_key(LEGEND[1]):
            legends.add(e.values[YOKAI_IN_LEGEND])
    pool, seen = [], set()
    for r in param:
        shared = r[SHARED_IN_PARAM]
        if shared in seen or not r[SHOWN_IN_PARAM] or not r[SCOUT_IN_PARAM]:
            continue
        seen.add(shared)
        if r[0] in legends or base.get(shared, [0] * 14)[LEGEND_IN_BASE]:
            continue
        pool.append(r[0])
    return random.Random(f"{seed}-crosswalk").choice(sorted(pool))


def apply_crosswalk(raw, script):
    """{name: bytes}: every common_enc version in `raw` with the crosswalk
    battles' Snartle turned into `script`, at the level each battle had."""
    out = {}
    for name in sorted(raw):
        if not (name.startswith(COMMON_ENC) and name.endswith(".cfg.bin")):
            continue
        c = CfgBin(None, raw[name])
        chara = c.by_key("ENCOUNT_CHARA")
        data = bytearray(raw[name])
        for t in c.by_key("ENCOUNT_TABLE"):
            if t.values[0] not in CROSSWALK_TABLES:
                continue
            for i in set(t.values[1:5]):
                if i < len(chara) and chara[i].values[0] in CROSSWALK_SNARTLES:
                    struct.pack_into("<I", data, chara[i].values_offset,
                                     script & 0xFFFFFFFF)
        if data != raw[name]:
            out[name] = bytes(data)
    return out


def no_way(model, plan, given=None):
    """The shared ids of the Yo-kai the logic has no way to on this plan,
    the daily fights not counted: no route (the crosswalk's and the areas
    out of logic left out), not handed over (`given`: shared ids of the
    story's and quests' gifts), evolved from nobody met, fused from nobody
    met, no seal complete - followed to the end."""
    import medallium_logic
    seen = medallium_logic.entries(model, plan, friend_rate=1024.0)
    if given is None:
        # the project's own list (the apworld passes its copy)
        try:
            with open(os.path.join(ROOT, "research", "medallium.json"),
                      encoding="utf-8") as f:
                given = [r["shared"] for r in json.load(f)["befriended"]
                         if r.get("gifts")]
        except OSError:
            given = ()
    given = {g & 0xFFFFFFFF for g in given}
    had = {i for i, e in seen.items() if e["shared"] & 0xFFFFFFFF in given}
    n = -1
    while n != len(had):
        n = len(had)
        for i, e in seen.items():
            if i in had:
                continue
            if any(r[0] != medallium_logic.CROSSWALK
                   and r[0] not in NO_LOGIC_AREAS for r in e["routes"]) \
                    or any(b in had for b in e["from"]) \
                    or any(a in had and (b is None or b in had)
                           for a, b, _item in e["fused"]) \
                    or (e["seals"] and all(x in had for x in e["seals"])):
                had.add(i)
    return {e["shared"] & 0xFFFFFFFF for i, e in seen.items() if i not in had}


def make_plan(model, status=False, spawns=False, legendary=False, seed=0,
              forced=(), report=print, rare=True, daily_rescue=True,
              given=None):
    """Run the shuffle on the model; the values it changed, as a plan.
    `rare`: keep Yo-kai out of rare-only places (off only to measure it).
    `daily_rescue`, `given`: Daily Fights Rescue (daily_picks, no_way)."""
    before = raw_from_model(model)
    # how often each place shows its Yo-kai, for "nobody only in rare
    # places" (encounters) - read off the model's watchmaps
    chances, hiding = None, None
    if "extra" in model:
        import medallium_logic
        chances = medallium_logic.place_chances(model) if rare else None
        # who heads which hiding table, for "a hiding Yo-kai hides in the
        # zone's objects" (encounters, 2026-12-02)
        if model["extra"].get("hiding"):
            hiding = (model["extra"], medallium_logic.heads(before,
                                                            model["extra"]))
    after = shuffle(before, status=status, spawns=spawns, legendary=legendary,
                    seed=seed, forced=forced, report=report, chances=chances,
                    hiding=hiding)
    tables = {}
    for name, blob in sorted(after.items()):
        old, new = _rows_by_key(before[name]), _rows_by_key(blob)
        for key in new:
            for n, (a, b) in enumerate(zip(old.get(key, ()), new[key])):
                for f, (x, y) in enumerate(zip(a.values, b.values)):
                    if x != y:
                        tables.setdefault(name, {}).setdefault(key, []).append(
                            [n, f, y])
    plan = {"format": PLAN_FORMAT, "seed": seed, "tables": tables}
    if spawns:
        plan["crosswalk"] = crosswalk_pick({**before, **after}, seed)
        # Daily Fights Rescue (ANT, 2026-12-27, an option): the Yo-kai the
        # logic has no way to yet go first
        nowhere = ()
        if daily_rescue and "extra" in model:
            nowhere = no_way(model, dict(plan, daily={}), given)
        plan["daily"] = daily_picks({**before, **after}, seed, nowhere)
    return plan


def apply_plan(raw, plan, structural=True):
    """The player's own tables with the plan written in: {name: bytes} for
    the files it changes. `structural`: also the evolutions and fusions
    (evolutions.py) - not on the model's stand-in tables, which have
    neither."""
    if plan.get("format") != PLAN_FORMAT:
        raise SystemExit(f"Yo-kai plan format {plan.get('format')} unknown: "
                         f"update the apworld")
    out = {}
    for name, keys in plan["tables"].items():
        data = bytearray(raw[name])
        rows = _rows_by_key(raw[name])
        for key, writes in keys.items():
            for n, f, value in writes:
                struct.pack_into("<I", data, rows[key][n].values_offset + f * 4,
                                 int(value) & 0xFFFFFFFF)
        if data != raw[name]:
            out[name] = bytes(data)
    if plan.get("crosswalk"):
        out.update(apply_crosswalk(raw, plan["crosswalk"]))
    if plan.get("daily"):
        # on top of the crosswalk's: the same common_enc files
        out.update(apply_daily({**raw, **out}, plan["daily"]))
    if structural and (plan.get("evolve") is not None or plan.get("fusion")):
        import evolutions
        if plan.get("evolve") is not None:
            name = os.path.basename(PARAM[0])
            out[name] = evolutions.apply_evolve(out.get(name, raw[name]),
                                                plan["evolve"])
        if plan.get("fusion"):
            name = evolutions.COMBINE_NAME
            out[name] = evolutions.apply_fusion(out.get(name, raw[name]),
                                                plan["fusion"])
    return out


def load_model(blob=None):
    """research/yokai_model.json, or the bytes of it (the apworld's copy)."""
    if blob is None:
        with open(MODEL, "rb") as f:
            blob = f.read()
    return json.loads(blob)


def main(argv):
    if argv[:1] == ["--model"]:
        model = model_from_raw(vanilla_tables())
        # and what the Medallium logic reads besides (medallium_logic.py)
        import medallium_logic
        model["extra"] = medallium_logic.model_extra()
        with open(MODEL, "w", encoding="utf-8") as f:
            json.dump(model, f, separators=(",", ":"))
        rows = sum(len(r) for k in model["files"].values() for r in k.values())
        print(f"{len(model['files'])} table(s), {rows} row(s) -> {MODEL}")
        return 0
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("--status", default="",
                     help="YStR parts, comma separated: rank, befriend, "
                          "tribe, rarity, or all")
    ask.add_argument("--spawns", action="store_true",
                     help="YSpR: repopulate every spot, rank by rank")
    ask.add_argument("--legendary", action="store_true",
                     help="move the legendary Yo-kai and their seals")
    ask.add_argument("--seed", type=int, default=0)
    ask.add_argument("--friend", type=float, default=1.0)
    ask.add_argument("--exp", type=float, default=1.0,
                     help="multiply the EXP every Yo-kai gives")
    ask.add_argument("--money", type=float, default=1.0,
                     help="multiply the money every Yo-kai gives")
    ask.add_argument("--write", action="store_true")
    ask.add_argument("--from-seed", action="store_true",
                     help="take both options, the multiplier and the seed "
                          "from the patch the client installed")
    ask.add_argument("--forced", default="",
                     help="shared ids (comma separated, 0x...) the Medallium "
                          "holds in place, for testing; --from-seed reads them")
    args = ask.parse_args(argv)
    args.forced = [int(s, 0) for s in args.forced.split(",") if s.strip()]
    args.status = (True if args.status.strip() == "all" else
                   [s.strip() for s in args.status.split(",") if s.strip()])

    # What the seed asked for, as the client's install recorded it. Retyping
    # flags by hand is how a mod ends up being a different world from the one
    # that was generated.
    if args.from_seed:
        try:
            with open(REQUEST, encoding="utf-8") as f:
                want = json.load(f).get("yokai") or {}
        except OSError:
            raise SystemExit(f"nothing installed in {REQUEST}: install "
                             f"your room's .apyw1 first")
        args.status = want.get("status") or False
        args.money = float(want.get("money") or 1.0)
        args.legendary = bool(want.get("legendary"))
        args.spawns = bool(want.get("spawns"))
        args.friend = float(want.get("friend") or 1.0)
        args.exp = float(want.get("exp") or 1.0)
        args.seed = int(want.get("seed") or 0)
        args.forced = [int(s) for s in want.get("forced") or ()]
        print(f"the seed asks: {len(args.forced)} Yo-kai held by the "
              f"Medallium")
        print(f"the seed asks: YStR {args.status}, YSpR {args.spawns}, "
              f"legendaries {args.legendary}, befriending x{args.friend}, "
              f"seed {args.seed}")

    # Everything this tool may have staged: the three tables, and whatever
    # encounter files a previous run left behind - undoing has to remove those
    # too, or a zone would keep the Yo-kai of a seed nobody is playing.
    names = [os.path.basename(rel) for rel, _key in
             (SPOT, BASE, PARAM, LEGEND)]
    if os.path.isdir(OUT):
        names += [n for n in sorted(os.listdir(OUT))
                  if ENC_MARK in n and ENC_SKIP not in n]

    if not (args.status or args.spawns or args.legendary) \
            and args.friend == 1.0 and args.exp == 1.0 \
            and args.money == 1.0:
        # Vanilla is not "nothing to do" when a shuffle is already staged: the
        # build would keep shipping the old one. Asking for vanilla has to
        # UNDO, which means clearing the staged tables and the manifest with
        # them, so the client stops seeing a shuffle the seed never wanted.
        if args.write:
            undone = clear(names)
            note = os.path.join(OUT, MANIFEST)
            if os.path.exists(note):
                os.remove(note)
                undone += 1
            print(f"\nno option on: {undone} file(s) "
                  f"taken out of mod_build, the Yo-kai go back to the base "
                  f"game")
            return 0
        print("\nboth options are off: nothing to randomise")
        return 0

    changed = shuffle(vanilla_tables(), status=args.status,
                      spawns=args.spawns, legendary=args.legendary,
                      friend=args.friend, seed=args.seed, forced=args.forced,
                      exp=args.exp, money=args.money)

    if not args.write:
        print("\nrun again with --write to write into research/mod_build")
        return 1

    clear(names)
    for name, blob in sorted(changed.items()):
        with open(os.path.join(OUT, name), "wb") as f:
            f.write(blob)
        print(f"-> {os.path.normpath(os.path.join(OUT, name))}")
    if not changed:
        print("nothing changed")

    # What this build contains, so check_yokai.py knows which invariants to
    # hold it to and so a seed can be traced back from a mod.
    with open(os.path.join(OUT, MANIFEST), "w", encoding="utf-8") as f:
        json.dump({"status": sorted(status_parts(args.status)),
                   "spawns": args.spawns, "legendary": args.legendary,
                   "friend": args.friend, "exp": args.exp,
                   "money": args.money, "seed": args.seed,
                   "forced": args.forced},
                  f, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
