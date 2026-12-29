"""Install a .apyw1: build this seed's game out of the player's own copy.

The patch carries the mod as differences and the seed's four Yo-kai numbers,
and nothing else - ap/tools/mod_bundle.py says why. What is added here is
everything a patch cannot know: where the player keeps their dump of the game,
where the emulator looks for mods, and the Yo-kai shuffle, which is computed
here from the player's own vanilla tables because they have them and the patch
does not.

    install.py <file.apyw1>         install it
    install.py --show               what is installed, and where things are
    install.py --forget             ask for the paths again next time

Both answers are remembered in setup.json beside this file, so installing the
next seed is one click and no questions.
"""

import argparse
import json
import os
import shutil
import struct
import sys
import time
import zipfile

import befriend
import fieldpoll
import sellprice

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)


def tools():
    """The project's tools, imported WITHOUT putting them first on the path.

    ap/tools and ap/client both hold an inventory.py, and the tools one reads a
    memory dump named by sys.argv the moment it is imported. Inserting the
    tools folder at the front made the client import that one and die on
    `--help`. Appended, our own modules still win.
    """
    path = os.path.join(PROJECT, "tools")
    if path not in sys.path:
        sys.path.append(path)
    import arc0_pack
    import mod_bundle
    import randomise_yokai
    return arc0_pack, mod_bundle, randomise_yokai

SETUP = os.path.join(HERE, "setup.json")
INSTALLED = os.path.join(HERE, "installed.json")
TITLE_ID = "0004000000167700"
ARCHIVE = "yw1_a.fa"
GAME = "Yo-kai Watch 1"
PATCH_ENDING = ".apyw1"


_LOCK_PORT = 38299


def only_one_client():
    """Refuse to be the second client running.

    Two clients on one slot is not a nuisance, it is a corrupted save: the
    server sends a slot's whole item history to each of them, both write it
    into the game, and both keep their count of what was written in the same
    file. The hazard is real - a patch opened from the Launcher starts a
    client, and so does the client button next to it.

    The lock is a socket rather than a file because the operating system
    releases it: a lock file left behind by a crash would block every later
    run, and nobody would know why.
    """
    import socket
    keep = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        keep.bind(("127.0.0.1", _LOCK_PORT))
    except OSError:
        keep.close()
        return None
    keep.listen(1)
    return keep           # held for as long as the caller keeps it


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {} if default is None else default


def write_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def guess_game():
    """Where a dump of the game's romfs archive tends to be.

    The project's own copy first, then the folders Azahar unpacks into. Only a
    guess: it is offered as the default and the player can say otherwise.
    """
    seen = []
    here = os.path.join(os.path.dirname(PROJECT), TITLE_ID, ARCHIVE)
    seen.append(here)
    appdata = os.environ.get("APPDATA", "")
    for name in ("Azahar", "Citra"):
        if not appdata:
            break
        # Azahar's "Dump RomFS" writes dump/romfs/<title id>/ (2026-11-30:
        # players who had dumped the game were still asked, because this
        # looked in dump/<title id>/). Searched rather than spelled out, a
        # few folders deep, so a layout of another version is found too.
        dump = os.path.join(appdata, name, "dump")
        seen.append(os.path.join(dump, "romfs", TITLE_ID, ARCHIVE))
        seen += [found for found in [find_archive(dump, depth=4)] if found]
    return next((p for p in seen if os.path.exists(p)), "")


def emulator_config():
    """Azahar's (or Citra's) qt-config.ini as {key: value}, or {}."""
    appdata = os.environ.get("APPDATA", "")
    for name in ("Azahar", "Citra"):
        path = os.path.join(appdata, name, "config", "qt-config.ini")
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                return dict(line.rstrip("\n").split("=", 1) for line in f
                            if "=" in line and not line.startswith(";"))
        except OSError:
            continue
    return {}


def looks_like_the_game(path):
    name = os.path.basename(path).lower().replace("-", "").replace(" ", "")
    return path.lower().endswith(ROM_KINDS) and (
        "yokai" in name or TITLE_ID.lower() in name)


def guess_emulator():
    """Azahar's user folder - the one that holds `load`."""
    appdata = os.environ.get("APPDATA", "")
    for name in ("Azahar", "Citra"):
        if appdata and os.path.isdir(os.path.join(appdata, name)):
            return os.path.join(appdata, name)
    return os.path.join(appdata, "Azahar") if appdata else ""


def mods_folder(emulator):
    return os.path.join(emulator, "load", "mods", TITLE_ID, "romfs")


STREAMS = os.path.join("snd", "product", "stream")


def install_music(game, emulator, plan, report=print):
    """Randomize Music (ANT, 2026-12-15): each [target, source] of the plan
    puts the game's own `source` stream under `target`'s name in the mods
    folder (LayeredFS reads it in place of the game's). The streams sit
    beside the dumped archive, in snd/product/stream. What an earlier seed
    put there goes first, so a seed without the option plays the base
    game's music."""
    target = os.path.join(mods_folder(emulator), STREAMS)
    if os.path.isdir(target):
        shutil.rmtree(target)
    if not plan:
        return 0
    source = os.path.join(os.path.dirname(game), STREAMS)
    if not os.path.isdir(source):
        report(f"  WARNING Randomize Music: no {STREAMS} beside {game} - "
               f"dump the whole RomFS with Azahar (right-click the game -> "
               f"Dump RomFS) and install again; the music stays the game's")
        return 0
    os.makedirs(target, exist_ok=True)
    for played, put in plan:
        shutil.copyfile(os.path.join(source, put),
                        os.path.join(target, played))
    report(f"  Randomize Music: {len(plan)} piece(s) moved")
    return len(plan)


# Experience Rate, 2026-11-29. The EXP a Yo-kai gives is computed in the
# game's CODE, not read from a table: the function at 0x00403D58 returns
# (B*L*L/500 + B/20 + L) * 1.0 for a base B up to 80, (B*L*L/10 + B/10 + L)
# * 1.0 for 81..100, and B itself above 100 (mtwildwood's formula, and the
# function's own literal pool: 1.0, 10.0, 500.0, 20.0). Multiplying B in
# chara_param pushed the tutorial Buhu (B 70, level 2: 6 EXP) over 100, and
# ANT got 140. The "* 1.0" is the one place a multiplier is exact: its
# literal sits at 0x00403DC0, alone, read by that function only. Azahar
# applies load/mods/<title>/exefs/code.ips to code.bin when the game boots;
# code.bin starts at 0x00100000.
EXP_LITERAL = 0x00403DC0 - 0x00100000
# Money Rate, 2026-11-29: the money twin at 0x00403F64 multiplies by 10.0
# up to a base of 80 (literal 0x00403FD0) and by 1.0 from 81 to 100
# (0x00403FD4). The 10.0 is ALSO that second bracket's divisor (copied
# into s0), so scaling both gives (B*L*L/10 + B/10)*1 + L*rate there - only
# one Yo-kai's money base is in that bracket. Up to 80 it is exact.
MONEY_LITERALS = ((0x00403FD0 - 0x00100000, 10.0),
                  (0x00403FD4 - 0x00100000, 1.0))
# All Befriending Possibilities, 2026-11-30: a code cave and three hooks in
# the battle result builder (befriend.py says why and how).
# ... and where earlier versions of the field poll wrote (Test51/52: the
# watch routine's gate 0x00440A24 and its counter 0x00440A14). 2026-12-01: a
# code.ips from one of those was "not ours" any more, so installing the next
# seed left it in place - and the new poll never reached the game.
OLD_OFFSETS = {0x00440A14 - 0x00100000, 0x00440A24 - 0x00100000}
OUR_OFFSETS = ({EXP_LITERAL} | {o for o, _v in MONEY_LITERALS}
               | befriend.OFFSETS | fieldpoll.OFFSETS | OLD_OFFSETS
               | sellprice.OFFSETS)
BEFRIEND_MENU = "AddMemberMenu.xq"     # the bundle's wrapped menu
WARP_BUTTON_MENU = "InfoMenu.xq"       # Help -> the Mirapo warp menu
WARP_BUTTON_ART = ("mm_info_d00_en.xa",  # ...drawn as "Map Warp" (Nate,
                   "mm_info_d00_en_f.xa",  # Katie), its hint "Warp Using
                   "infomenu_text_en.cfg.bin")  # Mirapo Here!"
# Swap Everywhere: the Yo-kai menus that swap away from Eyepo
SWAP_MENUS = ("MemberMenu.xq", "MemberMenuMain.xq", "MemberMenuReserve.xq")
FUSION_TABLE = "combine_config.cfg.bin"   # Fusion Randomization's table
LENS_SCRIPT = "WatchAnalyze_Common_008h.xq"   # the Yo-kai Lens
LENS_SPEED_HERE = 7101.5   # its speed's placeholder (make_fishing_gate.py)


def exefs_folder(emulator):
    return os.path.join(emulator, "load", "mods", TITLE_ID, "exefs")


def code_patch(exp=1.0, money=1.0, befriend_all=False, poll=True,
               sell=False):
    """An IPS patch over the EXP and money formulas' literals, plus the
    befriend hooks when asked and the field poll (always, 2026-12-01: the
    bubbles, traps and Death Link indoors - fieldpoll.py), and the shop
    list's doll prices with a mod that writes them coded (sellprice.py),
    or None when there is nothing to change."""
    records = list(fieldpoll.records()) if poll else []
    if sell:
        records += sellprice.records()
    if exp != 1.0:
        records.append((EXP_LITERAL, struct.pack("<f", float(exp))))
    if money != 1.0:
        records += [(at, struct.pack("<f", base * float(money)))
                    for at, base in MONEY_LITERALS]
    if befriend_all:
        records += befriend.records()
    if not records:
        return None
    body = b"".join(at.to_bytes(3, "big") + len(blob).to_bytes(2, "big")
                    + blob for at, blob in records)
    return b"PATCH" + body + b"EOF"


def exp_patch(rate):
    """The EXP record alone (kept for the tests)."""
    return code_patch(exp=rate, poll=False)


def ips_records(raw):
    """[(offset, bytes)] of a plain IPS patch (no RLE), or None."""
    if len(raw) < 8 or raw[:5] != b"PATCH" or raw[-3:] != b"EOF":
        return None
    out, i = [], 5
    while i < len(raw) - 3:
        if i + 5 > len(raw) - 3:
            return None
        at = int.from_bytes(raw[i:i + 3], "big")
        size = int.from_bytes(raw[i + 3:i + 5], "big")
        if size == 0 or i + 5 + size > len(raw) - 3:
            return None
        out.append((at, raw[i + 5:i + 5 + size]))
        i += 5 + size
    return out


def is_exp_patch(raw):
    """One of ours: PATCH, records at our offsets only, EOF."""
    recs = ips_records(raw)
    return bool(recs) and all(at in OUR_OFFSETS for at, _b in recs)


def install_exp(emulator, rate, report=print, money=1.0, befriend_all=False,
                sell=False):
    """Write the code patch for the Experience and Money Rates and the
    befriend hooks, or take ours away when none is wanted. A code.ips that
    is not ours is never touched."""
    path = os.path.join(exefs_folder(emulator), "code.ips")
    try:
        with open(path, "rb") as f:
            old = f.read()
    except OSError:
        old = None
    patch = code_patch(rate, money, befriend_all, sell=sell)
    if old is not None and not is_exp_patch(old):
        if patch:
            report(f"  WARNING {path} exists and is not ours: the "
                   f"Experience/Money Rate, All Befriending Possibilities "
                   f"and the indoor bubbles are not applied")
        return
    if patch is None:
        if old is not None:
            os.remove(path)
            report("  code patch removed (EXP x1, money x1, one befriend "
                   "per battle)")
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(patch)
    report(f"  EXP x{rate}, money x{money}"
           f"{', every befriend kept' if befriend_all else ''}"
           f", field poll in the game's code -> {path}")


# Exporbs and dolls follow the rates too (ANT, 2026-11-29): item_config,
# ITEM_CONSUME. Field 10 is the sell price (mtwildwood: Small Exporb sells
# for 900, Bronze Doll 2000, Silver 20000, Golden 60000 - the dolls exist to
# be sold), field 18 an Exporb's EXP (50, 500, 2000, 8000, 20000).
ITEM_CONFIG = "item_config_0.05d.cfg.bin"
EXPORBS = (0x1320EAC0, 0x8A29BB7A, 0xFD2E8BEC, 0x634A1E4F, 0x144D2ED9)
DOLLS = (0x11665499, 0x886F0523, 0xFF6835B5)
SELL_FIELD, EXPORB_EXP_FIELD = 10, 18


# Doll prices past $655.35 (ANT, 2026-12-18): the game keeps a price as u16,
# so a doll from 0x8000 cents on is written as 0x8000 | dollars, capped at
# $9999, and the shop menu reads it back (make_sell_price.py) - only with a
# mod that carries that menu: a patch made before writes the plain cents.
SELL_MENU = "ShopMenu_001e.xq"
SELL_MARK, SELL_MAX_DOLLARS = 0x8000, 9999


def sell_stored(cents):
    """What item_config holds for a doll worth `cents`."""
    cents = max(1, min(int(cents), SELL_MAX_DOLLARS * 100))
    return cents if cents < SELL_MARK else SELL_MARK | (cents // 100)


def sell_cents(value):
    """The price a stored sell value stands for."""
    return (value - SELL_MARK) * 100 if value >= SELL_MARK else value


def scale_items(raw, exp=1.0, money=1.0, encode=False):
    """item_config bytes with the Exporbs' EXP x exp and the dolls' sell
    price x money - written for the shop menu that decodes them when
    `encode`; the same bytes when nothing changes."""
    if exp == 1.0 and money == 1.0 and not encode:
        return raw
    from cfgbin import CfgBin
    out = bytearray(raw)
    for row in CfgBin(None, raw).by_key("ITEM_CONSUME"):
        item = row.values[0] & 0xFFFFFFFF
        if item in EXPORBS and exp != 1.0:
            field, rate = EXPORB_EXP_FIELD, exp
        elif item in DOLLS and (money != 1.0 or encode):
            field, rate = SELL_FIELD, money
        else:
            continue
        value = min(0x7FFFFFFF, max(1, int(round(row.values[field] * rate))))
        if field == SELL_FIELD and encode:
            value = sell_stored(value)
        struct.pack_into("<i", out, row.values_offset + field * 4, value)
    return bytes(out)


# The menus' text for those items, item_text_en: NOUN_INFO rows keyed by an
# item's field 1 (singular name in field 5, plural in 9), TEXT_INFO rows keyed
# by its field 14 (description) and 15 (the Exporbs' "Gain 50 EXP."), the text
# in field 2. "\\n" is the game's own line break, two characters.
ITEM_TEXT = "item_text_en.cfg.bin"
NAME_FIELD, DESC_FIELD, EFFECT_FIELD = 1, 14, 15
# The Archipelago items, one per class (ANT, 2026-11-29: named and described
# by what they hold, like their icons): Five-Star Coin, Special Coin, Dancing
# Star. Names fit in the 18 characters of the longest vanilla one.
MARKER_TEXTS = {
    0xCB567D2C: ("Progression Item", "Progression Items",
                 "A multidimensional item. Someone\\n"
                 "out there needs it to go forward!"),
    0x5BE960BD: ("Useful Item", "Useful Items",
                 "A multidimensional item. It will\\n"
                 "make someone's journey easier."),
    0xAC952579: ("Filler Item", "Filler Items",
                 "A multidimensional item. Nice to\\n"
                 "have, but nobody is waiting on it."),
}
DOLL_TEXTS = {
    0x11665499: "A bronze doll. It sells for\\n{price} in any shop.",
    0x886F0523: "A cool silver doll. This can be\\nsold for {price} in any shop.",
    0xFF6835B5: "A pure-gold doll that sells for\\n{price} in any shop.",
}


# Goal Items (ANT, 2026-12-03): the Excitement Coin becomes the boss's token,
# named by the boss the YAML asks for and drawn with ANT's own drawings
# (make_goal_icons.py -> research/goal_icons.json). Its icon is number 300:
# item_300.xi, the 64x64 picture, and cell 300 of the 32x32 sheet the lists
# draw from (item_icon.xi, 16 cells a row).
EXCITEMENT_COIN = 0xBC514DBA
TOKEN_ICON = 300
TOKEN_ICON_FILE, ICON_SHEET = "item_300.xi", "item_icon.xi"
ICON_CELL, ICON_PER_ROW = 32, 16
GOAL_ICONS = os.path.join(HERE, "..", "research", "goal_icons.json")
GOAL_TOKEN_LOOK = {
    "Torn Ofuda": ("Torn Ofuda", "Torn Ofuda",
                   "A torn charm from a shrine. Gather\\n"
                   "enough to face Wobblewok!"),
    "Blossoming Petals": ("Blossoming Petals", "Blossoming Petals",
                          "Petals that never wilt. Gather\\n"
                          "enough to face McKraken!"),
}


# 2026-12-05 (ANT: "the Excitement Coin can still be used in the
# Crank-a-kai"). item_config ITEM_CONSUME field 3 is the item's category - 70
# for every coin, 0 for the dolls and blades, which are only kept or sold -
# and capsule_config keys one prize list per coin (CAPSULE_RATE_DATA_BEGIN,
# field 0). The token stops being a coin, and its prize list is keyed to the
# Dancing Star, which the client takes out of the bag the moment it appears:
# whichever of the two the machine goes by, the token is not offered. Same
# lengths, nothing moves.
CATEGORY_FIELD, COIN_CATEGORY, KEPT_CATEGORY = 3, 70, 0
CAPSULE_CONFIG = "capsule_config.cfg.bin"
SENTINEL_ITEM, SENTINEL_STAND_IN = 0xAC952579, 0x345E1EF4  # Dancing Star, Black Syrup


def token_not_a_coin(raw):
    """item_config bytes with the Excitement Coin out of the coin category."""
    from cfgbin import CfgBin
    out = bytearray(raw)
    for row in CfgBin(None, raw).by_key("ITEM_CONSUME"):
        if row.values[0] & 0xFFFFFFFF == EXCITEMENT_COIN \
                and row.values[CATEGORY_FIELD] == COIN_CATEGORY:
            struct.pack_into("<i", out, row.values_offset + CATEGORY_FIELD * 4,
                             KEPT_CATEGORY)
    return bytes(out)


def capsule_without_token(raw):
    """capsule_config bytes with the Excitement Coin's prize list keyed to
    the Dancing Star instead."""
    from cfgbin import CfgBin
    out = bytearray(raw)
    for row in CfgBin(None, raw).by_key("CAPSULE_RATE_DATA_BEGIN"):
        if row.values[0] & 0xFFFFFFFF == EXCITEMENT_COIN:
            struct.pack_into("<I", out, row.values_offset, SENTINEL_ITEM)
    return bytes(out)


# 2026-12-05 (ANT: "Dancing Stars on the ground and in the search points").
# The Dancing Star is the filler checks' marker, and the base game hands it
# out by itself: a search point's item list (<map>_watchmap_*.cfg.bin,
# WM_ITEM_PRESET_DATA, field 0, in 20 maps) and one Yo-kai's rare battle drop
# (chara_base CHARA_BASE_YOKAI_INFO, fields 18 and 19: the common and rare
# drop). The purple chests were already scrubbed (patch_chests.py); these
# get the same Black Syrup. Read from the tables the game will use, after the
# Yo-kai shuffle, since those tables are not in the bundle.
DROP_FIELDS = {"WM_ITEM_PRESET_DATA": (0,), "CHARA_BASE_YOKAI_INFO": (18, 19)}


def drop_tables(names):
    """The tables that can hand out the Dancing Star by themselves."""
    return sorted(n for n in names if n.endswith(".cfg.bin")
                  and ("_watchmap_" in n or n.startswith("chara_base_")))


def without_marker_drops(raw):
    """(bytes with every Dancing Star drop made Black Syrup, rows changed)."""
    from cfgbin import CfgBin
    out, changed = bytearray(raw), 0
    table = CfgBin(None, raw)
    for key, fields in DROP_FIELDS.items():
        for row in table.by_key(key):
            for field in fields:
                if field < len(row.values) \
                        and row.values[field] & 0xFFFFFFFF == SENTINEL_ITEM:
                    struct.pack_into("<I", out, row.values_offset + field * 4,
                                     SENTINEL_STAND_IN)
                    changed += 1
    return bytes(out), changed


def token_icons(token, sheet):
    """{file name: bytes}: the token's 64x64 picture and the 32x32 sheet
    (`sheet`, the bytes the game would read) with its cell redrawn; {} when
    the drawings are not at hand."""
    import base64
    try:
        with open(GOAL_ICONS, encoding="utf-8") as f:
            look = json.load(f).get(token)
    except (OSError, ValueError):
        look = None
    if not look:
        return {}
    import imgc
    cell = TOKEN_ICON - 1
    left = (cell % ICON_PER_ROW) * ICON_CELL
    top = (cell // ICON_PER_ROW) * ICON_CELL
    return {TOKEN_ICON_FILE: base64.b64decode(look["xi"]),
            ICON_SHEET: imgc.patch_etc1a4(sheet, left, top, ICON_CELL,
                                          ICON_CELL,
                                          base64.b64decode(look["cell"]))}


# Mirapo on First Visit (ANT, 2026-12-04): in the base game the Mirapo only
# stand on their maps from chapter 8, phase 90010. Every map's npc_set table
# shows them (mir001 asleep, mir002 awake) under a condition holding
# "GetPhase() >= 90010" - push int 90010 is 32 00 01 5f 9a in the game's
# condition bytecode. With the option, that 90010 becomes 0: the Mirapo are
# there from the start (Mount Wildwood's keeps its chapter 11 upper bound).
# The new condition is a new string: shared ones (Shopper's Row and Breezy
# Hills townsfolk use mir002's) keep their own.
MIRAPO_NPCS = ("mir001", "mir002")
MIRAPO_PHASE = bytes.fromhex("3200015f9a")
MIRAPO_PHASE_NOW = bytes.fromhex("3200000000")


def mirapo_files(names):
    """The npc_set tables that may place a Mirapo, among `names`."""
    return sorted(n for n in names if "_npc_set_" in n
                  and n.startswith("t1") and n.endswith(".cfg.bin"))


def mirapo_from_start(raw):
    """npc_set bytes with the Mirapo's chapter-8 gate lifted; the same bytes
    when the table places no Mirapo."""
    import base64
    from cfgbin import CfgBin
    from cfgbin_edit import set_strings
    table = CfgBin(None, raw)
    text = table.string_map()
    edits = []
    for row in table.by_key("NPC_APPEAR"):
        if len(row.values) < 4 or row.types[3] != 0 \
                or text.get(row.values[0]) not in MIRAPO_NPCS:
            continue
        try:
            blob = base64.b64decode(text[row.values[3]], validate=True)
        except (KeyError, ValueError):
            continue
        if MIRAPO_PHASE in blob:
            blob = blob.replace(MIRAPO_PHASE, MIRAPO_PHASE_NOW)
            edits.append((row, 3, base64.b64encode(blob).decode("ascii")))
    return set_strings(raw, edits) if edits else raw


def dollars(value):
    """A price as the US game shows it: the table counts cents."""
    whole, cents = divmod(int(value), 100)
    return f"${whole:,}" + (f".{cents:02d}" if cents else "")


def item_texts(raw, config, token=None, encoded=False):
    """item_text_en bytes with the Archipelago items' names and descriptions,
    and the Exporbs' EXP and the dolls' price as `config` (item_config bytes,
    already scaled) gives them; the Excitement Coin as `token` (Goal Items)."""
    from cfgbin import CfgBin
    from cfgbin_edit import set_strings
    text = CfgBin(None, raw)
    nouns = {e.values[0] & 0xFFFFFFFF: e for e in text.by_key("NOUN_INFO")}
    lines = {e.values[0] & 0xFFFFFFFF: e for e in text.by_key("TEXT_INFO")}
    edits = []
    for row in CfgBin(None, config).by_key("ITEM_CONSUME"):
        item = row.values[0] & 0xFFFFFFFF
        noun = nouns.get(row.values[NAME_FIELD] & 0xFFFFFFFF)
        desc = lines.get(row.values[DESC_FIELD] & 0xFFFFFFFF)
        if item in MARKER_TEXTS:
            one, many, says = MARKER_TEXTS[item]
            edits += [(noun, 5, one), (noun, 9, many), (desc, 2, says)]
        elif item == EXCITEMENT_COIN and token in GOAL_TOKEN_LOOK:
            one, many, says = GOAL_TOKEN_LOOK[token]
            edits += [(noun, 5, one), (noun, 9, many), (desc, 2, says)]
        elif item in DOLL_TEXTS:
            edits.append((desc, 2, DOLL_TEXTS[item].format(
                price=dollars(sell_cents(row.values[SELL_FIELD]) if encoded
                              else row.values[SELL_FIELD]))))
        elif item in EXPORBS:
            edits.append((lines[row.values[EFFECT_FIELD] & 0xFFFFFFFF], 2,
                          f"Gain {row.values[EXPORB_EXP_FIELD]:,} EXP."))
    # Dancing Star's name and description rows share one key: one edit each.
    seen, unique = set(), []
    for entry, field, value in edits:
        if (entry.offset, field) not in seen:
            seen.add((entry.offset, field))
            unique.append((entry, field, value))
    return set_strings(raw, unique)


ROM_KINDS = (".3ds", ".cci", ".cxi", ".cia", ".app")


def guess_emulator_exe():
    """Where Azahar's own program tends to be installed."""
    seen = []
    for base in (os.environ.get("LOCALAPPDATA", ""),
                 os.environ.get("PROGRAMFILES", ""),
                 os.environ.get("PROGRAMFILES(X86)", "")):
        if base:
            seen.append(os.path.join(base, "Programs", "Azahar",
                                     "azahar.exe"))
            seen.append(os.path.join(base, "Azahar", "azahar.exe"))
    return next((p for p in seen if os.path.exists(p)), "")


def guess_rom():
    """A bootable copy of the game.

    Not the romfs archive the patch is built from - that is extracted data,
    not something an emulator can start - but the .3ds (or .cci/.cxi/.cia)
    the player boots. Azahar remembers it: the games opened lately
    (recentFiles) and the folders of its game list (gamedirs) are in its
    qt-config.ini. Then the folder around the project, for a developer.
    """
    config = emulator_config()
    for path in config.get("Paths\\recentFiles", "").split(","):
        path = path.strip().replace("\\\\", "\\")
        if path and looks_like_the_game(path) and os.path.isfile(path):
            return path
    roots = [v.replace("\\\\", "\\") for k, v in config.items()
             if k.startswith("Paths\\gamedirs\\") and k.endswith("\\path")
             and os.path.isdir(v.replace("\\\\", "\\"))]
    roots.append(os.path.dirname(PROJECT))
    for root in roots:
        for folder, _dirs, names in os.walk(root):
            if folder[len(root):].count(os.sep) > 2:
                continue
            for name in sorted(names):
                if looks_like_the_game(name):
                    return os.path.join(folder, name)
    return ""


def emulator_running():
    """Is Azahar already up?

    Asked before starting one, because a second instance would fight the
    first over the save and over the memory the client writes into. Azahar
    running with no game loaded still counts: the player is choosing
    something, and we are not going to choose over them.
    """
    import subprocess
    try:
        out = subprocess.run(
            ["tasklist", "/fi", "imagename eq azahar.exe", "/nh"],
            capture_output=True, timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        # BYTES, not text: tasklist answers in the console's codepage, not in
        # UTF-8, and decoding it on a French Windows raised inside a reader
        # thread - which left the output empty and this function always
        # saying "not running". That would have started a second emulator on
        # the same save.
        return b"azahar.exe" in (out.stdout or b"").lower()
    except Exception:
        return False


def emulator_command(report=print):
    """The program and the game to start, remembered once found."""
    config = read_json(SETUP)
    exe = config.get("exe")
    if not (exe and os.path.isfile(exe)):
        exe = ask("Where is azahar.exe?", guess_emulator_exe(), os.path.isfile,
                  filetypes=(("Azahar", ("azahar.exe",)),
                             ("Programs", ("*.exe",))))
    rom = config.get("rom")
    if not (rom and os.path.isfile(rom)):
        rom = ask("Where is your Yo-kai Watch 1 game (.3ds)?", guess_rom(),
                  os.path.isfile,
                  filetypes=(("3DS game", tuple(f"*{k}" for k in ROM_KINDS)),
                             ("All files", ("*",))))
    config.update({"exe": exe, "rom": rom})
    write_json(SETUP, config)
    return exe, rom


def set_emulator_exe(path, report=print):
    """`/azahar <path>` (ANT, 2026-12-24): azahar.exe, or the folder that
    holds it, remembered in setup.json for every start after. False (and
    why, said) when no azahar.exe is there."""
    path = os.path.expandvars(os.path.expanduser(path.strip().strip('"')))
    if os.path.isdir(path):
        inside = os.path.join(path, "azahar.exe")
        if not os.path.isfile(inside):
            report(f"  no azahar.exe in {path}")
            return False
        path = inside
    if not os.path.isfile(path) or not path.lower().endswith(".exe"):
        report(f"  not a program: {path} (give azahar.exe, or its folder)")
        return False
    config = read_json(SETUP)
    config["exe"] = os.path.normpath(path)
    write_json(SETUP, config)
    report(f"  Azahar: {config['exe']} (remembered)")
    return True


def start_emulator(report=print):
    """Start Azahar on the game, unless it is already running.

    Called after a patch is installed and not before: the archive is read at
    boot, so a game started first would be playing the previous mod.
    """
    if emulator_running():
        report("  Azahar is already running")
        return False
    try:
        exe, rom = emulator_command(report=report)
    except SystemExit as stop:
        report(f"  do not know what to start: {stop}")
        return False
    import subprocess
    try:
        subprocess.Popen([exe, rom], cwd=os.path.dirname(exe))
    except OSError as error:
        from azahar_rpc import describe
        report(f"  Azahar did not start: {describe(error)}")
        return False
    report(f"  Azahar started on {os.path.basename(rom)}")
    return True


def dialog(question, folder=False, filetypes=()):
    """A file (or folder) dialog, in front of the client's window: None when
    cancelled or when no dialog can be shown."""
    try:
        import tkinter
        import tkinter.filedialog
        root = tkinter.Tk()
    except Exception:
        return None
    try:
        root.withdraw()
        root.attributes("-topmost", True)
        if folder:
            answer = tkinter.filedialog.askdirectory(parent=root, title=question)
        else:
            answer = tkinter.filedialog.askopenfilename(
                parent=root, title=question,
                filetypes=[(text, " ".join(kinds)) for text, kinds in filetypes]
                or [("All files", "*")])
        return os.path.normpath(answer) if answer else None
    except Exception:
        return None
    finally:
        root.destroy()


def ask(question, default, check, folder=False, filetypes=()):
    """Ask until the answer passes, or give up with a readable reason.

    In a console it asks there. In the client's window there is none - the
    Launcher starts it without one - and players were told "no console to
    answer in" and nothing else (2026-11-30): a file dialog asks instead.
    """
    def give_up():
        if default and check(default):
            print(f"  (no answer possible, taking {default})")
            return default
        answer = dialog(question, folder, filetypes)
        if answer and check(answer):
            return answer
        raise SystemExit(f"{question}\n  (nothing chosen - /patch again, "
                         f"or see the README's Azahar settings)")

    if not (sys.stdin and sys.stdin.isatty()):
        return give_up()
    while True:
        shown = f" [{default}]" if default else ""
        try:
            answer = input(f"{question}{shown}\n> ").strip().strip('"')
        except EOFError:
            # isatty() can say yes where there is nothing to read - a console
            # handle with its input closed, which is how this runs when a
            # tool drives it. The default is the honest answer there.
            return give_up()
        answer = answer or default
        if answer and check(answer):
            return answer
        print("  not found, try again (Ctrl+C to give up)")


def find_archive(answer, depth=3):
    """Accept the archive itself, or any folder that holds it."""
    if os.path.isfile(answer):
        return answer if os.path.basename(answer) == ARCHIVE else None
    for root, dirs, files in os.walk(answer):
        if ARCHIVE in files:
            return os.path.join(root, ARCHIVE)
        if root.count(os.sep) - answer.count(os.sep) >= depth:
            dirs[:] = []
    return None


def setup(config, report=print):
    """Fill in the two paths the patch cannot know, asking only when needed."""
    game = config.get("game")
    if not (game and os.path.isfile(game)):
        found = ask(f"Where is {ARCHIVE}? (Azahar: right-click Yo-kai Watch "
                    f"> Dump RomFS, then choose {ARCHIVE} in that dump)",
                    guess_game(), lambda a: bool(find_archive(a)),
                    filetypes=((f"Yo-kai Watch 1 RomFS ({ARCHIVE})",
                                (ARCHIVE,)), ("All files", ("*",))))
        game = find_archive(found)
    emulator = config.get("emulator")
    if not (emulator and os.path.isdir(emulator)):
        emulator = ask("Where is Azahar's user folder "
                       "(the one that holds 'load')?",
                       guess_emulator(), os.path.isdir, folder=True)
    config.update({"game": game, "emulator": emulator})
    write_json(SETUP, config)
    report(f"  game     : {game}")
    report(f"  emulator : {emulator}")
    return config


def own_version():
    """The version of the apworld this client was unpacked from (version.txt
    two levels up, beside ap/), or None when run from the project."""
    try:
        with open(os.path.join(HERE, "..", "..", "version.txt"),
                  encoding="utf-8") as f:
            return f.read().strip() or None
    except OSError:
        return None


# --- too old? (ANT, 2026-12-23) ------------------------------------------
# At install, the client tells a player whose programs are the right ones in
# a version too old for the seed: the apworld (and the client it carries),
# Archipelago, Azahar, and the game's dump (another build of Yo-kai Watch 1).
# A notice, not a refusal - except the dump, which mod_bundle already
# refuses: this only says why.

# Azahar 2121.2 is the first with the "Enable RPC server" setting the README
# asks for (before it the server was always on, and the setting is missing)
MIN_AZAHAR = (2121, 2)
RELEASES = "https://github.com/AntOne147C/YokaiWatch1-Archipelago/releases"


def version_tuple(text):
    """'0.5.10' / '0.6.0-beta' / '2126.2' -> (0, 5, 10) ..., None if no
    number at all"""
    import re
    parts = re.findall(r"\d+", str(text or "").split("-", 1)[0])
    return tuple(int(p) for p in parts) or None


def own_world_version():
    """{"world_version", "minimum_ap_version"} of the apworld this client
    was unpacked from (world_version.json beside this file), {} from the
    project"""
    try:
        with open(os.path.join(HERE, "world_version.json"),
                  encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def archipelago_version():
    """The running Archipelago's version (the client lives in its
    process), or None outside it"""
    try:
        import Utils
        return str(Utils.__version__)
    except Exception:
        return None


def azahar_version(emulator):
    """Azahar's version as its last log says it ("Azahar Version: 2126.2"),
    or None"""
    import re
    if not emulator:
        return None
    path = os.path.join(emulator, "log", "azahar_log.txt")
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            head = f.read(64 * 1024)
    except OSError:
        return None
    found = re.search(r"Azahar Version:\s*(\d+(?:\.\d+)*)", head)
    return found.group(1) if found else None


def game_update(emulator):
    """The folder of a Yo-kai Watch 1 update installed in Azahar, or None"""
    if not emulator:
        return None
    root = os.path.join(emulator, "sdmc", "Nintendo 3DS")
    try:
        for id0 in os.listdir(root):
            for id1 in os.listdir(os.path.join(root, id0)):
                path = os.path.join(root, id0, id1, "title", "0004000e",
                                    TITLE_ID[8:].lower())
                if os.path.isdir(path):
                    return path
    except OSError:
        pass
    return None


def too_old(data, emulator, mine=None, archipelago=None, azahar=None):
    """The lines telling the player what is older than this seed needs.
    `mine`, `archipelago`, `azahar`: the versions found (read here when
    None; tests give them)"""
    mine = own_world_version() if mine is None else mine
    archipelago = archipelago_version() if archipelago is None \
        else archipelago
    azahar = azahar_version(emulator) if azahar is None else azahar
    out = []
    theirs = data.get("world_version")
    if version_tuple(theirs) and version_tuple(mine.get("world_version")) \
            and version_tuple(mine["world_version"]) < version_tuple(theirs):
        out.append(f"Your Yo-kai Watch 1 apworld is {mine['world_version']}, "
                   f"older than the {theirs} this seed was generated with: "
                   f"some of its options would be missing from your game. "
                   f"Install yokai_watch_1.apworld {theirs} ({RELEASES}), "
                   f"restart the Archipelago Launcher, then open the patch "
                   f"again.")
    need = data.get("minimum_ap_version") or mine.get("minimum_ap_version")
    if version_tuple(archipelago) and version_tuple(need) \
            and version_tuple(archipelago) < version_tuple(need):
        out.append(f"Your Archipelago is {archipelago}, older than the "
                   f"{need} this apworld needs: install a newer Archipelago "
                   f"(https://archipelago.gg/downloads).")
    if version_tuple(azahar) and version_tuple(azahar) < MIN_AZAHAR:
        out.append(f"Your Azahar is {azahar}, older than "
                   f"{'.'.join(map(str, MIN_AZAHAR))}: it has no \"Enable RPC "
                   f"server\" setting and the client may not reach the game. "
                   f"Install a newer Azahar (https://azahar-emu.org).")
    return out


def notify(lines, report=print, popup=True):
    """Say it in the log, and in a window the player cannot miss"""
    if not lines:
        return
    for line in lines:
        report(f"  WARNING {line}")
    if not popup:
        return
    try:
        import tkinter
        import tkinter.messagebox
        root = tkinter.Tk()
    except Exception:
        return
    try:
        root.withdraw()
        root.attributes("-topmost", True)
        tkinter.messagebox.showwarning(
            "Yo-kai Watch 1 - too old for this seed",
            "\n\n".join(lines), parent=root)
    except Exception:
        pass
    finally:
        root.destroy()


def why_refused(stop, emulator):
    """mod_bundle's refusal, with what most likely causes it: a dump of
    another build of the game (an update installed in Azahar)"""
    text = str(stop)
    if "could not be rebuilt" not in text:
        return stop
    update = game_update(emulator)
    hint = ("\n  Your yw1_a.fa is not the build of Yo-kai Watch 1 (USA) the "
            "mod is made from (version 1.0, as on the cartridge).")
    if update:
        hint += (f"\n  An update of the game is installed in Azahar "
                 f"({update}): dump the RomFS of the game without it "
                 f"(Azahar: right-click Yo-kai Watch > Uninstall > Update, "
                 f"then Dump RomFS again).")
    else:
        hint += ("\n  Dump the RomFS again from the USA game "
                 "(Azahar: right-click Yo-kai Watch > Dump RomFS).")
    return SystemExit(text + hint)


def install(patch_path, report=print, popup=True):
    """Apply a .apyw1 and deploy the result where the emulator will load it."""
    arc0_pack, mod_bundle, randomise_yokai = tools()

    with zipfile.ZipFile(patch_path) as patch:
        manifest = json.loads(patch.read("archipelago.json"))
        if manifest.get("game") != GAME:
            raise SystemExit(f"this patch is for {manifest.get('game')!r}, "
                             f"not for {GAME}")
        data = json.loads(patch.read("yw1.json"))
        report(f"patch {os.path.basename(patch_path)}")
        report(f"  seed {data.get('seed_name')}, slot {data.get('slot')}")
        # 2026-12-05: a tester's Torn Ofuda stayed an Excitement Coin - a
        # patch read by an installer that did not know what it asked for.
        theirs, mine = data.get("apworld_version"), own_version()
        number = version_tuple(data.get("world_version"))
        own_number = version_tuple(own_world_version().get("world_version"))
        if theirs and mine and theirs != mine and not (
                number and own_number and own_number < number):
            # (too old is said by too_old below, louder)
            report(f"  WARNING this patch was made by another apworld "
                   f"({data.get('world_version') or theirs}) than yours "
                   f"({own_world_version().get('world_version') or mine}): "
                   f"install the apworld the seed was generated with, or "
                   f"some options will be missing from your game")

        config = setup(read_json(SETUP), report=report)
        game = config["game"]
        # the right programs, in a version too old for this seed (ANT,
        # 2026-12-23): said before the long part, in a window too
        notify(too_old(data, config.get("emulator")), report=report,
               popup=popup)

        try:
            files = mod_bundle.apply(game, patch, report=report)
        except SystemExit as stop:
            raise why_refused(stop, config.get("emulator"))
        # Skip Cutscenes (ANT, 2026-12-07): the emptied event scripts of the
        # categories the YAML chose, carried by the patch itself. No event
        # script is in the mod, so they only add to it.
        files.update(mod_bundle.apply_cutscenes(
            game, patch, set(data.get("skip_cutscenes") or ()),
            report=report))
        # Boss Randomization: the scripts the shuffle may need that the game
        # does not have (boss_rando.py picks the one it needs below)
        built_boss_scripts = (mod_bundle.boss_scripts(game, patch)
                              if data.get("boss_plan") else {})

    # Chest Sanity / Shop Sanity off: those tables as the base game has them.
    if "vanilla" not in data:
        # Generated before Chest/Shop Sanity existed: the patch cannot say
        # which tables to put back, so every chest and shop stays randomised.
        report("  WARNING: this patch is from before Chest/Shop Sanity - chests and "
               "shops stay randomised. Generate the seed again to put them back "
               "as the game has them.")
    vanilla = data.get("vanilla") or {}
    if vanilla.get("chests") or vanilla.get("shops") or vanilla.get("quests"):
        files = mod_bundle.vanilla_places(
            files, mod_bundle.Archive(game), chests=bool(vanilla.get("chests")),
            shops=bool(vanilla.get("shops")),
            quests=bool(vanilla.get("quests")), report=report)

    # The coin each check hands over says what it holds (Five-Star Coin for
    # progression, Special Coin for useful, Dancing Star otherwise). Known
    # only for this seed, so applied here; a patch from before has none.
    if data.get("classes") is not None:
        files = mod_bundle.apply_classes(files, data["classes"],
                                         data.get("quest_codes"), report=report)

    # Monkey Circlet Shop (ANT, 2026-12-06): the Black Syrup Shop's second
    # slot always sells the Monkey Circlet, outside Archipelago - on the
    # randomised table or the base game's alike (Shop Sanity off). The option
    # is gone since v0.5.2 ("Stop asking?" keeps a Yo-kai's form instead):
    # only a patch made before says it, and its pool has no Circlet. Any other
    # patch gets the Getaway Plush in that slot (ANT, 2026-12-17).
    name = mod_bundle.CIRCLET_SHOP
    blob = files.get(name)
    if blob is None:
        blob = mod_bundle.Archive(game).read(name)
    if data.get("monkey_circlet_shop"):
        files[name] = mod_bundle.add_monkey_circlet(blob)
        report("  Monkey Circlet sold at the Black Syrup Shop")
    else:
        files[name] = mod_bundle.add_getaway_plush(blob)
        report("  Getaway Plush sold at the Black Syrup Shop")

    # Food Shop (ANT, 2026-12-26): Jungle Hunter's trading counter opens
    # the Black Syrup counter's table as a shop, every food added to it at
    # its base-game price (mod_bundle.food_counter / food_shop).
    if data.get("food_shop"):
        def current_file(name):
            blob = files.get(name)
            return blob if blob is not None else \
                mod_bundle.Archive(game).read(name)
        menu = mod_bundle.foods(current_file(mod_bundle.ITEM_CONFIG))
        files[mod_bundle.FOOD_SHOP] = mod_bundle.food_shop(
            current_file(mod_bundle.FOOD_SHOP),
            current_file(mod_bundle.ITEM_CONFIG))
        files[mod_bundle.FOOD_TALK], _choices = mod_bundle.food_counter(
            current_file(mod_bundle.FOOD_TALK))
        report(f"  Food Shop: Jungle Hunter's counters sell {len(menu)} "
               f"foods ({_choices} trading choice(s) made a shop)")

    # The Yo-kai shuffle is not in the patch: it is four numbers, applied here
    # to the player's own tables. Those tables are deliberately NOT part of the
    # bundle, so this adds to the set rather than fighting with it.
    yokai = data.get("yokai") or {}
    # All Befriending Possibilities (2026-12-01): the wrapped AddMember menu
    # asks the native patch for the next Yo-kai; without that patch it would
    # get the same one back. So the menu goes in only with the patch.
    if not yokai.get("befriend_all"):
        files.pop(BEFRIEND_MENU, None)
    # Mirapo Warp Button (ANT, 2026-12-07): the Info menu whose Help opens
    # the Mirapo warp menu. Off: the game's own Info menu, and nothing else
    # of it can start (the main and warp menus' wrappers and AP_Warp only act
    # on the flags Help raises). On by default, so a patch from before the
    # option keeps it. 2026-12-08: the button is drawn as "Map Warp" too
    # (make_map_warp_button.py), and goes with it.
    if not data.get("mirapo_warp_button", True):
        for name in (WARP_BUTTON_MENU,) + WARP_BUTTON_ART:
            files.pop(name, None)
        report("  Help shows the help pages (no Mirapo Warp Button)")
    # Swap Everywhere (ANT, 2026-12-28): the Yo-kai menus that let the team
    # be swapped away from Eyepo (make_swap_everywhere.py). Off, or a patch
    # from before the option: the game's own menus, swapping at Eyepo only.
    if data.get("swap_everywhere"):
        report("  Swap Everywhere: the Yo-kai menu swaps your team anywhere")
    else:
        for name in SWAP_MENUS:
            files.pop(name, None)
    # Lens Speed (ANT, 2026-12-24): the lens script's circle grows by the
    # frame's time times a placeholder (make_fishing_gate.py), which is
    # always made a number here - the game's speed, 1.0, when the patch says
    # nothing (one from before the option)
    if LENS_SCRIPT in files:
        import xq32
        speed = max(100, int(data.get("lens_speed") or 100)) / 100
        files[LENS_SCRIPT] = xq32.set_float(files[LENS_SCRIPT],
                                            LENS_SPEED_HERE, speed)
        if speed != 1:
            report(f"  the Yo-kai Lens finds {speed:g} times faster")
    # YStR: a list of the parts the YAML chose (an older patch: a bool)
    status = yokai.get("status") or False
    if isinstance(status, list):
        status = sorted(status)
    spawns = bool(yokai.get("spawns"))
    legendary = bool(yokai.get("legendary"))
    friend = float(yokai.get("friend") or 1.0)
    # Befriend Guarantee (2026-11-30): every befriendable Yo-kai says yes
    guarantee = bool(yokai.get("befriend_guarantee"))
    # Experience Rate (2026-11-29): the EXP every Yo-kai gives, same tables.
    exp = float(yokai.get("exp") or 1.0)
    money = float(yokai.get("money") or 1.0)
    # Medallium Sanity: the Yo-kai whose entry holds something important,
    # which the shuffle must leave exactly as the base game had them. An old
    # patch has no such field, and then nothing is held.
    medallium = data.get("medallium") or {"sanity": False}
    forced = sorted(int(s) for s in medallium.get("forced") or ())
    # The Medallium entries holding something important, befriended at least
    # one time in two (ANT, 2026-12-06; randomise_yokai.befriend_boost), and
    # since 2026-12-22 every Yo-kai a quest asks for, Medallium Sanity or not
    boost = sorted(int(s) for s in medallium.get("boost") or ())
    if status or spawns or legendary or friend != 1.0 or exp != 1.0 \
            or money != 1.0 or guarantee or yokai.get("plan") or boost:
        archive = mod_bundle.Archive(game)
        names = [os.path.basename(rel) for rel, _key in
                 (randomise_yokai.PARAM, randomise_yokai.BASE,
                  randomise_yokai.SPOT, randomise_yokai.LEGEND)]
        # Fusion Randomization (2026-12-01): the fusion table too
        if (yokai.get("plan") or {}).get("fusion"):
            names.append(FUSION_TABLE)
        # Plus one encounter table per map, chosen from the archive's own
        # member names: the physical spawns live there, one file a zone.
        names += list(randomise_yokai.encounter_names(archive.where).values())
        # and the older versions of those tables, which get the same Yo-kai
        names += [n for v in randomise_yokai.encounter_versions(
            archive.where).values() for n in v]
        # the crosswalk fight's Yo-kai (2026-12-05) and the daily fights'
        # (2026-12-27): battle/common_enc
        if (yokai.get("plan") or {}).get("crosswalk") or \
                (yokai.get("plan") or {}).get("daily"):
            names += sorted(n for n in archive.where
                            if n.startswith(randomise_yokai.COMMON_ENC)
                            and n.endswith(".cfg.bin"))
        clash = sorted(set(names) & set(files))
        if clash:
            raise SystemExit(f"the bundle already holds {clash}: it was "
                             f"built with a shuffle pending")
        tables = {name: archive.read(name) for name in names}
        plan = yokai.get("plan")
        if plan:
            # Decided at generation (randomise_yokai.make_plan), so the logic
            # knew who stands where: only written here. The multipliers are
            # not decisions and are still the installer's.
            shuffled = randomise_yokai.apply_plan(tables, plan)
            tables.update(shuffled)
            shuffled.update(randomise_yokai.shuffle(
                tables, friend=friend, exp=exp, money=money, report=report,
                guarantee=guarantee, boost=boost))
            report(f"  Yo-kai plan from the seed: "
                   f"{sum(len(w) for k in plan['tables'].values() for w in k.values())}"
                   f" value(s) written"
                   + (f", {len(plan['evolve'])} evolution(s)"
                      if plan.get("evolve") is not None else "")
                   + (f", {len(plan['fusion'])} fusion(s)"
                      if plan.get("fusion") else "")
                   + (f", crosswalk fight 0x{plan['crosswalk']:08X}"
                      if plan.get("crosswalk") else "")
                   + (f", {len(plan['daily'])} daily fight(s)"
                      if plan.get("daily") else ""))
        else:
            # A patch from before the plan: the shuffle runs here, as it did.
            shuffled = randomise_yokai.shuffle(
                tables, status=status, spawns=spawns, legendary=legendary,
                friend=friend, seed=int(yokai.get("seed") or 0),
                report=report, forced=forced, exp=exp, money=money,
                guarantee=guarantee, boost=boost)
        files.update(shuffled)
        report(f"  Yo-kai: YStR {status}, YSpR {spawns}, legendaries "
               f"{legendary}, befriending x{friend}"
               f"{' (guaranteed)' if guarantee else ''}"
               f"{f', {len(boost)} important Yo-kai at 1 in 2 or better' if boost else ''}"
               f", EXP x{exp}, "
               f"money x{money}, seed "
               f"{yokai.get('seed')} "
               f"-> {len(shuffled)} table(s)")
    else:
        report("  Yo-kai: nothing randomised by this seed")
    # The daily fights (ANT, 2026-12-26): their nine Yo-kai befriend for
    # sure, in a class of their own, on top of whatever the shuffle wrote -
    # the plan's nine with YSpR (2026-12-27), the base game's else
    if yokai.get("daily_guarantee"):
        name = os.path.basename(randomise_yokai.PARAM[0])
        blob = files.get(name)
        if blob is None:
            blob = mod_bundle.Archive(game).read(name)
        picks = list(((yokai.get("plan") or {}).get("daily") or {}).values())
        files[name] = randomise_yokai.daily_guarantee(blob, picks or None)
        report(f"  daily fights: {len(randomise_yokai.DAILY_YOKAI)} Yo-kai "
               f"befriend for sure")

    # Boss Randomization and Boss Health (ANT, 2026-12-11): on top of the
    # Yo-kai tables just written, so the EXP and money multipliers already in
    # the rows carry over to the fights' rewards.
    boss_plan = data.get("boss_plan") or {}
    boss_health = int(data.get("boss_health") or 100)
    # Boss Scaling (ANT, 2026-12-22): a patch made before it names none and
    # keeps the stats formula it was built with
    boss_scaling = data.get("boss_scaling") or "stats"
    boss_exponent = data.get("boss_exp_exponent")
    boss_exponent = 0.78 if boss_exponent is None else boss_exponent / 100.0
    boss_strength = int(data.get("boss_strength") or 100)
    bend = boss_scaling == "exp" and abs(boss_exponent - 0.78) > 1e-9
    if boss_plan or boss_health != 100 or boss_strength != 100 or bend:
        import boss_rando
        boss_archive = mod_bundle.Archive(game)

        def current(name):
            return files[name] if name in files else boss_archive.read(name)

        def variant(boss):
            name = boss_rando.load()["variants"][boss]
            if name not in built_boss_scripts:
                raise SystemExit(f"the patch carries no {name}: generate "
                                 f"the seed again with this apworld")
            return built_boss_scripts[name]

        def stub():
            if "stub.xq" not in built_boss_scripts:
                raise SystemExit("the patch carries no stub.xq: generate the "
                                 "seed again with this apworld")
            return built_boss_scripts["stub.xq"]

        files.update(boss_rando.apply(
            current(boss_rando.PARAM), current(boss_rando.COMMON_ENC),
            boss_plan, boss_health, read=current, variant=variant,
            stub=stub, report=report, scaling=boss_scaling,
            exponent=boss_exponent, strength=boss_strength,
            oni=not data.get("exclude_oni_from_boss_multipliers")))
        # Boss Model Swap (ANT, 2026-12-12): cutscenes and maps show the boss
        # that took the fight; after Skip Cutscenes, so an emptied event is
        # left empty
        if boss_plan and data.get("boss_model_swap"):
            files.update(boss_rando.swap_models(boss_plan, current,
                                                report=report))

    archive = None

    def own(name):
        """The bundle's copy of a file, else the player's game's own."""
        nonlocal archive
        if name in files:
            return files[name]
        if archive is None:
            archive = mod_bundle.Archive(game)
        return archive.read(name)

    encode = SELL_MENU in files
    items = scale_items(own(ITEM_CONFIG), exp, money, encode=encode)
    if items != own(ITEM_CONFIG):
        files[ITEM_CONFIG] = items
        report(f"  Exporbs x{exp} EXP, dolls x{money} sell price"
               f"{' (up to $9,999 each)' if encode else ''}")
    # Goal Items: the Excitement Coin named and drawn as the boss's token
    token = data.get("goal_token")
    if token:
        drawn = token_icons(token, own(ICON_SHEET))
        files.update(drawn)
        report(f"  the Excitement Coin is now the {token}"
               + ("" if drawn else " (its drawing is missing: old icon)"))
        # ... and no longer a coin the Crank-a-kai takes
        items = token_not_a_coin(items)
        files[ITEM_CONFIG] = items
        files[CAPSULE_CONFIG] = capsule_without_token(own(CAPSULE_CONFIG))
        report(f"  the {token} cannot be spent in the Crank-a-kai")
    # What the menus say, from the table the game will really use: the three
    # Archipelago items by class, the Exporbs' EXP and the dolls' price.
    files[ITEM_TEXT] = item_texts(own(ITEM_TEXT), items, token, encoded=encode)
    # Evolution Randomization (ANT, 2026-12-28): a Yo-kai an evolution gives
    # in this seed is named "★<name>"; one without the star that is in a pair
    # is the sub-evolution
    evolve = (yokai.get("plan") or {}).get("evolve")
    if evolve:
        import evolutions
        text, marked = evolutions.mark_evolvers(
            own(evolutions.CHARA_TEXT),
            own(os.path.basename(randomise_yokai.PARAM[0])),
            own(os.path.basename(randomise_yokai.BASE[0])), evolve)
        if marked:
            files[evolutions.CHARA_TEXT] = text
        report(f"  evolutions: {marked} Yo-kai named with "
               f"\"{evolutions.EVOLVE_MARK}\" (evolved forms)")
    # YSpR (ANT, 2026-12-22): the Medallium's world-map pins and the quest
    # lines that say where a Yo-kai is, as the seed decided (after the Yo-kai
    # tables, whose chara_base it writes into)
    if data.get("yokai_places"):
        import yokai_places
        files.update(yokai_places.apply(data["yokai_places"], own,
                                        report=report))
    # Mirapo on First Visit: the Mirapo on their maps from the start
    if data.get("mirapo_first_visit"):
        if archive is None:
            archive = mod_bundle.Archive(game)
        lifted = 0
        for name in mirapo_files(set(archive.where) | set(files)):
            raw = own(name)
            new = mirapo_from_start(raw)
            if new != raw:
                files[name] = new
                lifted += 1
        report(f"  Mirapo there from the start ({lifted} map(s))")
    # Randomize Warp (ANT, 2026-12-13): the seed's doors, written into the
    # maps' function points (warp_patch.py: JUMP_TO, STD_POS, MoveRot)
    warps = data.get("warps") or []
    if warps:
        import warp_patch
        files.update(warp_patch.apply(warps, own, report=report))
        # Yo-kai World's lift, no door of any map (an older seed has none)
        files.update(warp_patch.move_lift(warps, own, report=report))
        # the museum's telemirrors, placed by the maps' scripts (2026-12-24)
        files.update(warp_patch.move_mirrors(
            warps, (data.get("warp_gates") or {}).get("mirrors"),
            lambda name: files[name] if name in files else own(name),
            report=report))
        # and the roads the story shuts in chapters 2-7, open
        files.update(warp_patch.lift_blockers(data.get("warp_blockers") or [],
                                              own, report=report))
        # and chapter 1's, from the School Janitor's Black Syrup on
        if data.get("warp_janitor"):
            files.update(warp_patch.lift_after(data["warp_janitor"], own,
                                               report=report))
        # a place's refusals follow it to the door that leads there, and a
        # door landing before a Watch Lock waits for its rank (read after
        # the Janitor's edit: the gym's rows move with it)
        if data.get("warp_gates"):
            files.update(warp_patch.move_places(
                data["warp_gates"],
                lambda name: files[name] if name in files else own(name),
                report=report))
            # the story's door rows too (Eddie's house, 2026-12-24), on the
            # chapter tables as the blockers left them
            files.update(warp_patch.move_story(
                data["warp_gates"],
                lambda name: files[name] if name in files else own(name),
                report=report))
    # The filler marker (Dancing Star) out of the search points and drops
    if archive is None:
        archive = mod_bundle.Archive(game)
    scrubbed = tables = 0
    for name in drop_tables(set(archive.where) | set(files)):
        new, changed = without_marker_drops(own(name))
        if changed:
            files[name] = new
            scrubbed, tables = scrubbed + changed, tables + 1
    report(f"  Dancing Star out of the search points and drops "
           f"({scrubbed} row(s) in {tables} table(s))")

    target = mods_folder(config["emulator"])
    os.makedirs(target, exist_ok=True)
    final = os.path.join(target, ARCHIVE)
    # Written beside the target first: the emulator may be holding the old one
    # open, and a half-written archive is worse than an old one.
    scratch = final + ".new"
    arc0_pack.build(game, files, scratch)
    os.replace(scratch, final)
    report(f"-> {final}")
    # after the archive (2026-12-19): an install that failed half-way left
    # the new seed's code over the old seed's mod
    install_exp(config["emulator"], exp, report=report, money=money,
                befriend_all=bool(yokai.get("befriend_all")),
                sell=SELL_MENU in files)
    install_music(game, config["emulator"], data.get("music") or [],
                  report=report)

    write_json(INSTALLED, {
        "patch": os.path.basename(patch_path),
        "seed_name": data.get("seed_name"), "slot": data.get("slot"),
        "yokai": {"status": status, "spawns": spawns, "legendary": legendary,
                  "friend": friend, "exp": exp, "money": money,
                  "seed": int(yokai.get("seed") or 0),
                  "forced": forced,
                  "befriend_all": bool(yokai.get("befriend_all")),
                  "guarantee": guarantee},
        "vanilla": {"chests": bool(vanilla.get("chests")),
                    "shops": bool(vanilla.get("shops")),
                    "quests": bool(vanilla.get("quests"))},
        "medallium": {"sanity": bool(medallium.get("sanity")),
                      "trigger": medallium.get("trigger"),
                      "forced": forced},
        "files": len(files), "when": time.strftime("%Y-%m-%d %H:%M"),
        "target": final,
    })
    report("\ninstalled. Restart Azahar: the archive is read when it starts.")
    return read_json(INSTALLED)


def installed():
    """What the last install put in place, or {} if there was none."""
    return read_json(INSTALLED)


def main(argv):
    ask_args = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask_args.add_argument("patch", nargs="?", help="a .apyw1 file")
    ask_args.add_argument("--show", action="store_true")
    ask_args.add_argument("--forget", action="store_true")
    args = ask_args.parse_args(argv)

    if args.forget:
        for path in (SETUP,):
            if os.path.exists(path):
                os.remove(path)
                print(f"oublie: {path}")
        return 0
    if args.show or not args.patch:
        config, done = read_json(SETUP), installed()
        print(f"game     : {config.get('game') or '(unknown)'}")
        print(f"emulator : {config.get('emulator') or '(unknown)'}")
        if done:
            print(f"installed: {done.get('patch')} ({done.get('when')})")
            print(f"           seed {done.get('seed_name')}, "
                  f"slot {done.get('slot')}, Yo-kai {done.get('yokai')}")
        else:
            print("installed: nothing yet")
        if not args.patch:
            print("\ngive a .apyw1 as an argument to install it")
        return 0

    install(args.patch)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
