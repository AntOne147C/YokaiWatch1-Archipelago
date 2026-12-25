"""Archipelago client for Yo-kai Watch 1.

Two directions:

  game -> server   the mod grants a sentinel item whose quantity is a location
                   id; the client turns that into a LocationChecks packet.
  server -> game   ReceivedItems packets name an item, which the client writes
                   straight into the inventory.

The mapping between Archipelago ids and in-game ids travels in slot_data, so the
client needs no hard-coded tables and stays in step with whatever seed is hosted.
"""

import asyncio
import json
import math
import os
import struct
import sys
import time
import urllib.parse
import uuid
import zlib

sys.path.insert(0, os.path.dirname(__file__))
import befriend  # noqa: E402
import fieldpoll  # noqa: E402
import flags  # noqa: E402
import game  # noqa: E402
import install  # noqa: E402
import journal  # noqa: E402
import inventory  # noqa: E402
import medallium  # noqa: E402
import scriptheap  # noqa: E402
import state  # noqa: E402
import teleport  # noqa: E402
import storyskip  # noqa: E402
import whereami  # noqa: E402

_MAPS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                     "research", "map_names.json")
with open(_MAPS, encoding="utf-8") as _f:
    MAP_NAMES = json.load(_f)
    MAP_NAMES = MAP_NAMES.get("names", MAP_NAMES)

import websockets  # noqa: E402

_DB = os.path.join(os.path.dirname(__file__), "..", "research", "items.json")
with open(_DB, encoding="utf-8") as _f:
    CATEGORY = {int(row["id"], 16): name
                for name, rows in json.load(_f).items() for row in rows}

# Equipment is held back rather than written, and this is the whole reason:
#
# The inventory is four containers. Two have a known record layout — stride 16
# for stackables, stride 12 for key items — and two more have stride 20 and are
# empty on a fresh save. `grant` sent equipment to the stride-16 one, because
# that is where its category mapping pointed, and the game cannot cope with it
# there. A Sun Bracelet placed that way could be equipped to every Yo-kai at
# once without the EQUIPPED count ever moving, and an Illusion Ring arriving
# from the server crashed the game moments later.
#
# Twenty bytes is four more than a stackable record, which is about the size of
# "worn by whom", so equipment almost certainly belongs in one of the stride-20
# containers. What stops us writing there is that `add` copies the container's
# tag out of its first record, and an empty container has none — nor do we know
# what those four extra bytes mean. Guessing inside a structure the game walks
# every frame is how saves get corrupted.
#
# So: held, never dropped. The moment the game writes an equipment record
# itself — the rolled loot tables still hand them out, purple chests and ground
# pickups, which the mod never touched — the layout can be read off it and these
# can be handed over for real.
# Empty, and the story is worth keeping because it ends in a measurement.
#
# Equipment used to be held back: written into the stackable container it made a
# bracelet equippable to every Yo-kai at once and crashed the game on a ring.
# The cause was the container, not the item — equipment belongs in a stride-20
# one, and both were empty on a fresh save, so there was no record to copy a
# vtable or a tag from. A Frost Charm from a Yo-kai drop finally provided one on
# 2026-11-13, the constants went into inventory.py, and the Illusion Ring that
# had been set aside was written into the real container and behaved perfectly.
#
# `ITEM_CREATURE` was in here for an hour too, on the theory that the
# four item categories matched the four containers one to one — then the stride-16
# container turned out to hold a Green Cicada, which is `ITEM_CREATURE`, put
# there by the game itself. Bugs and consumables share that container, so there
# is nothing wrong with writing one.
#
# 2026-11-20, morning: equipment was held back again, unconditionally, after
# ANT's game died opening the bag with a Pretty Ring in it. The suspicion was
# that `add()` stamps CONTAINER_TAG[20] = 0x1000 on whatever container it
# writes into, so one bad guess would make that container answer the tag test
# for ever after — a guess confirming itself.
#
# 2026-11-20, evening: wrong, and the hold is lifted. The crash was a hole in
# the **stackable** container — a bitmap bit left set over a zeroed record by
# the old swap-remove, which the game walks and calls through a null vtable.
# See the header of inventory.py. It would have happened with any item in the
# bag; the ring was a bystander, and so were the two equipment records, which
# dump clean and which ANT opened his inventory over without trouble several
# times before the chest.
#
# The 2026-11-13 identification therefore stands on its own evidence: the
# Frost Charm that gave 0x08690720 its tag was dropped by a Yo-kai and written
# by the game, not by us, so it is exactly the write-we-did-not-make this used
# to be waiting for. `equipment_container()` still refuses to guess between two
# empty containers, which is the one case that needs care.
HELD_CATEGORIES = set()

# What a held item is replaced with, so the player is not simply short an item.
# The original is still recorded in `held_items.json` and can be granted for real
# once the stride-20 layout is understood.
HELD_SUBSTITUTE = 0x345E1EF4            # Black Syrup
HELD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                    "research", "held_items.json")
# 2026-12-05 (a tester: a Progression Item that gave Li'l Angel Heals, another
# Black Syrup): the coins a shop line or a quest reward put in the bag, which
# are no check, were only counted in memory. A client restarted with one still
# in the bag read its x1 as script check 1 ("Superfandom" 1), or added it to
# the next script coin's code. Kept per seed on disk now.
PENDING = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                       "research", "shop_pending.json")
PENDING_STALE = 30.0     # a counted coin absent this long has left the bag
def name_console(text):
    """Say what this window is.

    Opened from the Archipelago Launcher the client gets a console of its own,
    and Windows labels that console after the default shell - so a client that
    is working looks like a stray command prompt. Nothing depends on this
    working, hence the bare except: it is a label.
    """
    try:
        import ctypes
        ctypes.windll.kernel32.SetConsoleTitleW(text)
    except Exception:
        pass


def banner():
    """What this is, what it is connected to, and what it is waiting for."""
    done = install.installed()
    print("=" * 62)
    print("  Yo-kai Watch 1  -  client Archipelago")
    print("=" * 62)
    print(f"  salle : {SERVER}")
    print(f"  slot  : {SLOT}")
    if done:
        print(f"  mod   : {done.get('patch')}")
        _y = done.get("yokai") or {}
        print(f"          seed {done.get('seed_name')}, "
              f"YStR {_y.get('status')} / YSpR {_y.get('spawns')}")
    else:
        print("  mod   : no patch installed")
    print("=" * 62)
    print("Keep this window open while you play: it is what sends your")
    print("checks and writes the items you receive into the game.\n")


def server_uri(raw):
    """Accept 'host:port' as well as a full ws:// or wss:// address.

    A room on archipelago.gg speaks TLS and one hosted on this machine does
    not, so a bare host:port gets wss unless it is local. Writing ws:// to a
    hosted room fails with nothing but a closed connection, which is a poor
    way to find out.
    """
    if "://" in raw:
        return raw
    host = raw.rsplit(":", 1)[0] if ":" in raw else raw
    local = host in ("localhost", "127.0.0.1", "::1", "")
    return f"{'ws' if local else 'wss'}://{raw}"


def from_patch(path):
    """The slot name and room a .apyw1 was generated for, if it says.

    A patch knows which slot it belongs to, so opening one should not also
    mean typing the slot name. Hosted generation puts the room's address in
    there too; generating locally leaves it empty.
    """
    try:
        import zipfile
        with zipfile.ZipFile(path) as patch:
            manifest = json.loads(patch.read("archipelago.json"))
        return manifest.get("player_name") or None, manifest.get("server") \
            or None
    except Exception as error:
        print(f"  cannot read {os.path.basename(path)}: "
              f"{game.describe(error)}")
        return None, None


def connection_settings(argv):
    """Where to connect, and what to install: the command line, then the
    environment.

    The Archipelago Launcher hands a component whatever it was given: a
    `.apyw1` when a patch is opened, an `archipelago://slot:password@host:port`
    link when a room page is followed, or nothing at all. All three have to
    work, and unknown arguments are ignored rather than refused, because the
    Launcher passes its own through.
    """
    server = os.environ.get("AP_SERVER", "ws://localhost:38281")
    slot = os.environ.get("AP_SLOT", "ANT")
    # Empty means no password, which is what a local room usually wants.
    password = os.environ.get("AP_PASSWORD") or None
    patch = None
    said_slot = said_server = False
    rest = list(argv)
    while rest:
        arg = rest.pop(0)
        if arg.lower().endswith(install.PATCH_ENDING):
            patch = arg
        elif arg.startswith("archipelago://"):
            link = urllib.parse.urlparse(arg)
            if link.hostname:
                server = f"{link.hostname}:{link.port or 38281}"
                said_server = True
            if link.username:
                slot = urllib.parse.unquote(link.username)
                said_slot = True
            password = urllib.parse.unquote(link.password or "") or password
        elif arg in ("--server", "-s") and rest:
            server, said_server = rest.pop(0), True
        elif arg in ("--slot", "-n") and rest:
            slot, said_slot = rest.pop(0), True
        elif arg in ("--password", "-p") and rest:
            password = rest.pop(0) or None
        elif arg in ("--help", "-h"):
            print(__doc__)
            print("  <file.apyw1>           install this seed's patch")
            print("  --server <host:port>   --slot <name>  --password <pwd>")
            print("  --install              install only, do not play")
            print("  or a link archipelago://slot:pwd@host:port")
            raise SystemExit(0)
    # The patch knows its own slot, and a hosted one knows its room, so
    # opening a patch is enough on its own. Anything said explicitly wins.
    if patch and os.path.exists(patch):
        its_slot, its_server = from_patch(patch)
        if its_slot and not said_slot:
            slot = its_slot
        if its_server and not said_server:
            server = its_server
    return server_uri(server), slot, password, patch


SERVER, SLOT, PASSWORD, PATCH = connection_settings(sys.argv[1:])


def ssl_context():
    """The certificate store for a wss:// room, or None for a plain one."""
    if not SERVER.startswith("wss://"):
        return None
    import ssl as _ssl
    try:
        import certifi
        return _ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return _ssl.create_default_context()
GAME = "Yo-kai Watch 1"
POLL = 0.15
# How long after the inventory first appears before anything may be written to
# it. A save is created over several frames and the containers show up early.
SETTLE = 10.0

# How long after a purchase the inventory is left alone.
#
# A shop menu holds its own view of the container, and changing the container
# under it crashes the game: that is the Everymart crash, twice over — first when
# the client removed a slot, then, after the sold item stopped being the
# sentinel, when it added the item the server sent back for that check. The flag
# is the only signal that a menu is open, so a purchase buys this much quiet, and
# each further purchase renews it. Reporting is a read and never waits; only
# writes do.
#
# A window is still open and worth knowing about: walking into a shop with a coin
# left over from a purchase more than this long ago, and browsing. Nothing in the
# client can see that, so the real fix is to find the byte that says "a menu is
# open" — the two at +832 and +896 that move on every purchase and reset
# afterwards are the obvious candidates. Until then, long enough to leave.
MENU_GRACE = 45.0
# 2026-12-05 (ANT: "the Archipelago items stay in my bag", then a crash after
# seven purchases at Mr. Fischer's): the byte now exists. fieldpoll's counter
# "ran" counts each run of the field's player update, which stops while a shop
# or the bag is open (Everymart: half the visit's frames with four purchases).
# After a purchase a coin is taken out only once "ran" moves over FIELD_LIVE
# seconds - the player is walking, no menu is up - instead of waiting
# MENU_GRACE blind. The blind wait stays for a game without the counters.
FIELD_LIVE = 0.1
PURCHASE_WATCH = 600.0          # (unused since 2026-12-10: removals always ask)

# The bicycle: the two items (Nate's, Katie's) and the two global flags that
# are the whole of its unlock - #40 the button exists, #39 it can be pressed.
# See keep_bicycle. Chapters from BICYCLE_HANDS_OFF on (89, 99) are special
# sequences that switch the bicycle off themselves.
BICYCLE_ITEMS = {0x5670B1D6, 0xCF79E06C}
# Nate's copy -> Katie's, for a run as Katie (items.json: the Bicycle's two
# ids, chapter 7's Phase1 for Nate, Phase2 for Katie)
KATIE_ITEMS = {0x5670B1D6: 0xCF79E06C}
BICYCLE_FLAGS = (39, 40)
BICYCLE_HANDS_OFF = 89

# Death Link, the field side (see suffer_death). The player block hangs off
# *(RETURN_ROOT) + 0x10, with the return point sub13615 writes and sub13609's
# 9th argument reads at +0x6D4 (map crc, then x, y, z, rotation). Its +0xB0
# is NOT the live position - a copy taken at a load or a warp, sometimes of
# another map; warping there dropped ANT under Breezy Hills. The live one is
# behind PLAYER_TABLE (live_position). Flag #17 greys the buttons, which is
# what makes the engine run the mod's hook.
DEATH_MAPS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                          "research", "death_maps.json")
CHECK_CLASSES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                             "research", "check_classes.json")
# Mirapo on First Visit (ANT, 2026-12-04): a Mirapo's "awake" bit, set the
# first time the player is on the map it takes you to. The bits sit at
# containers + 0x2A4F (the byte flags - 0x8D), bit i in byte i // 8, and
# follow warp_config's WARP_INFO rows - except rows 14 and 18, swapped:
# waking the Shopper's Row Mirapo (row 14, t105g00) set bit 18 and Rolling
# Waves Park (row 18, t104g00) is bit 14 (RAM diffs with ANT, 2026-12-04;
# Piggleston Bank, row 5, set bit 5). Row 1, Forester House 2F, is Katie's
# room: not here, the run plays Nate.
MIRAPO_OFFSET = 0x2A4F
MIRAPO_BITS = {
    "t101i02": 0, "t101i23": 2, "t101i51": 3, "t101i29": 4, "t101i27": 5,
    "t101i31": 6, "t103i21": 7, "t103i25": 8, "t103i31": 9, "t103d31": 10,
    "t103d41": 11, "t105i25": 12, "t105i35": 13, "t104g00": 14,
    "t105d41": 15, "t104i33": 16, "t104i61": 17, "t105g00": 18,
    "t104d31": 19, "t106i21": 20, "t106d31": 21, "t106g00": 22,
    "t102g00": 23, "t102d31": 24,
}
MIRAPO_ALWAYS = 0          # Adams House 2F, Nate's room: awake from the start
MIRAPO_KATIE = 1           # Forester House 2F, Katie's room
_CLASS_FLAGS = None


def check_class_flags():
    """script check code -> {"p": flag number, "u": flag number}."""
    global _CLASS_FLAGS
    if _CLASS_FLAGS is None:
        try:
            with open(CHECK_CLASSES, encoding="utf-8") as f:
                _CLASS_FLAGS = json.load(f)["flags"]
        except Exception:
            _CLASS_FLAGS = {}
    return _CLASS_FLAGS


QUEST_FLAGS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                           "research", "quest_flags.json")
QUEST_BASE = 700
GROUND_ITEMS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                            "research", "ground_quest_items.json")


def ground_code_table():
    """The quest items lying on the ground that are checks (2026-12-06):
    {coin quantity: game id}. A sparkle hands over the coin x a code under
    256 (193..203), not x its location id (901..), because the game totals a
    stack in 8 bits (patch_chests.GROUND_CHECKS)."""
    try:
        with open(GROUND_ITEMS, encoding="utf-8") as f:
            return {int(g["code"]): int(g["id"]) for g in json.load(f)
                    if "code" in g}
    except (OSError, ValueError, KeyError):
        return {}


def script_code_ids():
    """Script checks whose id is over 255 report a code instead (2026-12-07:
    the Leadoni Wheel 921 -> 204, the Signiton Engine 922 -> 205):
    {code: game id}, from check_classes.json (rewrite_ids.py)."""
    try:
        with open(CHECK_CLASSES, encoding="utf-8") as f:
            return {int(k): int(v)
                    for k, v in json.load(f).get("code_ids", {}).items()}
    except (OSError, ValueError):
        return {}


def quest_flag_table(location_by_game_id):
    """Quest Sanity: the channel the mod's QuestComplete hook writes - the
    quest's number in 7 global flags, then a "ready" flag (make_death_hook.py)
    - as {"ready": flag, "bits": [flags, bit 0 first], "games": {number:
    game id 700 + number}} for the quests this seed has as locations. Empty
    with Quest Sanity off: the quests are not locations then."""
    try:
        with open(QUEST_FLAGS, encoding="utf-8") as f:
            data = json.load(f)
        games = {n: QUEST_BASE + n for n in data["quests"]
                 if QUEST_BASE + n in location_by_game_id}
        if not games:
            return {}
        return {"ready": int(data["ready"]),
                "bits": [int(b) for b in data["bits"]], "games": games}
    except Exception:
        return {}


def quest_channel_read(raw, channel):
    """(ready, quest number) from the flag bank bytes."""
    on = lambda n: bool(raw[n // 8] >> (n % 8) & 1)  # noqa: E731
    number = sum(1 << i for i, n in enumerate(channel["bits"]) if on(n))
    return on(channel["ready"]), number


# The save this seed is played on, 2026-11-28. ANT loaded a save from another
# run and the client reported every check that save had already done. Now the
# first save played with a seed gets the seed's stamp - 32 global flags nothing
# in the game touches (quest_flags.json "stamp_flags", make_death_hook.py) -
# and the client works on that save only.
SAVE_BINDING = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                            "research", "save_binding.json")


# seconds a newly seen save must hold still before it is judged
SAVE_STEADY = 4.0


def goal_gate_flags():
    """{goal boss: flag number} the mod's fights test before starting
    (quest_flags.json "goal_flags", make_goal_gates.py); {} for a mod from
    before 2026-12-16"""
    try:
        with open(QUEST_FLAGS, encoding="utf-8") as f:
            return {b: int(v[0]) for b, v
                    in (json.load(f).get("goal_flags") or {}).items()}
    except Exception:
        return {}


def stamp_flag_numbers():
    try:
        with open(QUEST_FLAGS, encoding="utf-8") as f:
            return list(json.load(f).get("stamp_flags") or [])
    except Exception:
        return []


def seed_stamp(seed, bits=16):
    """The stamp of a seed, as many bits as there are stamp flags: never 0,
    which means "no stamp"."""
    return (zlib.crc32(str(seed).encode()) & ((1 << bits) - 1)) or 1


YSTR_PARTS = ("befriend", "rank", "rarity", "tribe")


def status_list(value):
    """YStR as a sorted list of parts, whatever form it was recorded in: a
    list (now), True (a mod from before the choice: every part), or
    nothing."""
    if value is True:
        return list(YSTR_PARTS)
    if isinstance(value, str):
        value = [value]
    return sorted(p for p in (value or ()) if p in YSTR_PARTS)


RETURN_ROOT = 0x005C6A08
PLAYER_TABLE = 0x005FE6DC
POSITION = 0xB0
WARP_JUMP = 60.0
RETURN_POINT = 0x6D4
PULSE_FLAG = 17
# 2026-12-01: a request (death, bubble, trap) is first raised alone - the
# hook in WatchUpdateAura takes it wherever the watch is shown; #17 is
# pulsed only if it is still waiting after this long.
PASSIVE_TAKE = 1.0
# 2026-12-04: #17 is "in_orge_time" (crc32 0x0B87DB54) - the game's own
# Terror Time flag. Pulsing it to make the engine recompute the buttons put
# the game half in Terror Time: the Oni marker, the 0/0 orb counter and
# "Get to the exit!" in the Old Mansion attic, Watch Locks missing or open
# (a beta tester, before chapter 5). The requests are taken passively now
# (WatchUpdateAura outdoors, the native field poll -> AP_Poll everywhere),
# so the client never writes it: pulse_on/pulse_off do nothing unless this
# is turned back on.
PULSE_ALLOWED = False
# A Death Link is taken by the field within a frame or two; still armed after
# this long, it is put down and tried again at the next walk (2026-12-19).
DEATH_TAKE = 1.0
# A Death Link in a battle: once the battle's records clear, how long the
# defeat counter has to rise before the battle counts as won (2026-12-21).
DEATH_BATTLE_GRACE = 30.0
# /tp: given up when the player has not walked within this long; the arrival
# is waited for (an older mod first shows "You lost...", to be closed).
TP_WAIT = 60.0
TP_ARRIVE = 60.0
# /story: how long a step has to play once the player is in the bedroom, and
# how long a skip waits in all (the jump, the scenes, a fight)
STORY_START = 20.0
STORY_GIVE_UP = 600.0
# The defeat counter rises within this long of the battle's last sight.
BATTLE_RECENT = 120.0
# 2026-12-04 (ANT): a second Terror Time Trap cut the first short - taken a
# second after it (journal 20:52:27/28), during its intro, before the game
# raises in_orge_time. So after a Terror Time Trap (or the intro map
# e101g005, which every Terror Time warps through) the traps wait: until
# in_orge_time has been seen on and then off, or the warp home (t101i02 /
# t101i04, the caught ends); TERROR_START if it never comes on,
# TERROR_HOLD at most. The warp home alone was not enough: escaping put ANT
# back in Uptown (21:00, Test70).
TERROR_INTRO = zlib.crc32(b"e101g005")
TERROR_ENDS = {zlib.crc32(m.encode()) for m in ("t101i02", "t101i04")}
TERROR_START = 90.0
TERROR_HOLD = 900.0
# fix_terror_start: the client's reading replaces the game's only this close
# (units, horizontally) and this much higher
TERROR_FIX_APART = 4.0
TERROR_FIX_LIFT = 8.0
# scriptheap.py: warn when the scripts' heap has less than this in one piece.
# 2026-12-05, ANT's first session with it: 530-560 KB free on the field maps,
# ~440 KB in shops, 206 KB on a Death Link, 62 KB at the lowest in a battle.
HEAP_LOW = 40 * 1024
# An Archipelago location id is this plus the location's game id.
LOCATION_BASE = 95710000
# Bug Sanity: creatures the story itself hands you, checks from the start.
STORY_CREATURES = (0xD03E27FE,)          # Green Cicada, chapter 1's tutorial

# Item notices (show_notice). The reserved message sits right after the Death
# Link's in system_text: "<O34>" and 506 dots, 512 bytes with its NUL (256
# until 2026-11-28, when a page per item needed more).
NOTICE_ANCHOR = b"<O34>You lost...\x00"
NOTICE_BYTES = 512
NOTICE_GAP = 1.0                 # seconds after one bubble closes
NOTICE_QUEUE = 30                # a release of 200 items is not 200 bubbles
NOTICE_PER_BUBBLE = 6            # items that may share one bubble
NOTICE_GATHER = 0.5              # a burst is over once quiet this long...
NOTICE_WAIT = 3.0                # ... or this long after its first item
NOTICE_TAKE = 1.0                # not taken this long after #17 on: later
NOTICE_RETRY = 3.0               # shown nothing: the next try after this
NOTICE_NAME = 34                 # characters of a name, then "..."
# Archipelago's own colours for an item's importance and for player names.
ITEM_COLOURS = {"progression": "AF99EF", "useful": "6D8BE8",
                "trap": "FA8072", "filler": "00EEEE"}
PLAYER_COLOUR = "FAFAD2"

# Infinite Stamina (2026-11-29). The field stamina is a float 0..1 in the
# heap; found by watching it while ANT ran (tools/stamina_probe.py): it went
# 0.32 -> 1.00 in even steps at 0x088D211C. No static pointer leads to it,
# and the heap moves with the mod's file sizes (the cheat database's vanilla
# code has it 0x6510 lower), so it is FOUND each time by what follows it:
# 0.01f (its recovery step) then 0x005AF94C (a pointer into the game's
# static data), unique in the heap. Kept while that pointer stays.
# 2026-11-29: the first signature was five floats 0x20 further on, which
# turned out to change with the map (1.5 1.5 -0.5 32 0.25 in Uptown, 1 1 -1
# 0 -0.25 in Nate's house) - the client lost the gauge and ANT kept tiring.
STAMINA_SIGNATURE = struct.pack("<fI", 0.01, 0x005AF94C)
STAMINA_AFTER = 4                # the signature starts this far after it
STAMINA_KEEP = struct.pack("<I", 0x005AF94C)
STAMINA_KEEP_AT = 8              # ... and this is what keeps a find valid
STAMINA_HEAP = (0x08000000, 0x0A000000)
STAMINA_SEARCH = 10.0            # not found / lost: look again after this
# Experience Rate: the 1.0f the EXP formula multiplies by (install.py)
EXP_LITERAL = 0x00403DC0

# Traps: what the slot data's "traps" kinds are called in the console
TRAP_LABELS = {"terror": "Terror Time Trap", "time": "Change Time Trap"}
TRAP_RETRY = 20.0                # not taken: the next try after this
# 2026-12-24 (ANT: "a Terror Time Trap right behind a Change Time Trap
# glitches under the map and the Terror Time is cancelled"): after a trap has
# played, and after a Terror Time ends, the next one waits this long (ANT:
# 60 s was too long, 10 s)
TRAP_GAP = 10.0
TRAP_WAIT = "_wait"              # bubble kind suffix: the trap waits
# The player walks this long, a step at every poll, before a bubble, a trap
# or a befriend is armed (player_walking).
WALK_STEADY = 0.8
# A step between two reads: at most this fast (units/s, running in the
# Abandoned Tunnel measured ~250), and never more than WALK_STEP_MAX.
WALK_SPEED_MAX = 600.0
WALK_STEP_MAX = 400.0
# All Befriending Possibilities: not taken, tried again after this.
BEFRIEND_RETRY = 10.0


def notice_label(text, limit=NOTICE_NAME):
    """A name the game's font and markup can take: ASCII, no < > or \"."""
    import unicodedata
    text = unicodedata.normalize("NFKD", str(text))
    text = "".join(c for c in text if 32 <= ord(c) < 127 and c not in '<>"\\')
    text = " ".join(text.split()) or "?"
    return text if len(text) <= limit else text[:limit - 3].rstrip() + "..."


def item_colour(flags):
    flags = flags or 0
    if flags & 1:
        return ITEM_COLOURS["progression"]
    if flags & 2:
        return ITEM_COLOURS["useful"]
    if flags & 4:
        return ITEM_COLOURS["trap"]
    return ITEM_COLOURS["filler"]


def notice_text(items, kind="found", other=None):
    """The bubble's text for [(item name, flags)] of one kind: "found" (ours,
    found by us), "from" (other = the sender) or "sent" (other = the
    receiver). One page per item: the game's talk window shows TWO lines a
    page (its own texts: two lines, then "\\n<PAGE>"), and a third line is
    simply not shown - ANT's Watch Spring, 2026-11-28."""
    who = f'<C"{PLAYER_COLOUR}">{notice_label(other, 16)}</C>' if other else ""
    # A trap received before it can be played (ANT, 2026-11-29: a Change Time
    # Trap found in chapter 2 looked as if it had gone off): kind "..._wait"
    # adds a page saying it waits.
    wait = kind.endswith(TRAP_WAIT)
    kind = kind[:-len(TRAP_WAIT)] if wait else kind
    pages = []
    for item, flags in items:
        name = f'<C"{item_colour(flags)}">{notice_label(item)}</C>'
        if kind == "sent":
            pages.append(f"You sent {name}\\nto {who}!")
        elif kind == "from":
            pages.append(f"{who} sent you\\n{name}!")
        else:
            pages.append(f"You found your\\n{name}!")
        if wait:
            pages.append("It waits for\\nchapter 5!")
    return "<O34>" + "\\n<PAGE>".join(pages)


def notice_pack(queue, room=NOTICE_BYTES):
    """(text, how many queue entries it shows): the entries at the head of
    the queue of the same kind and other player, as many as fit in room
    bytes (the NUL included)."""
    kind, other = queue[0][0], queue[0][1]
    count = 1
    while (count < min(len(queue), NOTICE_PER_BUBBLE)
           and queue[count][:2] == (kind, other)):
        text = notice_text([(e[2], e[3]) for e in queue[:count + 1]],
                           kind, other)
        if len(text.encode("ascii", "replace")) >= room:
            break
        count += 1
    return notice_text([(e[2], e[3]) for e in queue[:count]], kind,
                       other), count


# -- Debug lines (2026-12-20) ------------------------------------------------
#
# ANT, before the async with every beta tester: "a version without debug lines
# in the client (the commands kept)". What only a diagnosis needs goes to
# research/client_debug.log, with the time; /debug shows it in the window too.
DEBUG_LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                         "research", "client_debug.log")
DEBUG_MAX = 2_000_000
show_debug = False


def debug(text):
    """A line for diagnosis: always in client_debug.log, in the window only
    while /debug is on."""
    if show_debug:
        print(text)
    try:
        if os.path.exists(DEBUG_LOG) and os.path.getsize(DEBUG_LOG) > DEBUG_MAX:
            os.replace(DEBUG_LOG, DEBUG_LOG + ".old")
        with open(DEBUG_LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ")
                    + str(text).strip("\n") + "\n")
    except Exception:
        pass


class Received(int):
    """A received item id that remembers who sent it, from where, and its
    flags, for the bubble; everything else uses it as the plain id."""

    def __new__(cls, item, player=None, location=None, flags=0):
        self = int.__new__(cls, item)
        self.player, self.location, self.flags = player, location, flags
        return self

# How many of each seed's items have already been written into the game.
WARP_SEEN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                         "research", "warp_seen.json")
STATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                     "research", "granted.json")




def wait_for_game(wait=True):
    """Hold until Azahar is running Yo-kai Watch, instead of giving up.

    Started from the Archipelago Launcher, the client gets a console of its
    own, and an exception there closes the window before anything can be read:
    clicking the button before loading the game looked like the button not
    working. The emulator is now waited for the same way the save already was.
    """
    said = tried = False
    while True:
        try:
            rpc = game.connect()
            if said:
                print()
            return rpc
        except Exception as error:
            if not wait:
                raise
            if not tried:
                # Start it, once. Same rule as the window client: after any
                # patch install and never before, since the archive is read
                # at boot.
                tried = True
                install.start_emulator()
                continue
            if not said:
                print(f"  waiting for Azahar and the game "
                      f"({game.describe(error)})",
                      end="", flush=True)
                said = True
            else:
                print(".", end="", flush=True)
            time.sleep(3.0)


class Client:
    def __init__(self, wait=True):
        self.rpc = wait_for_game(wait)
        # The inventory only exists once a save is loaded, so the client can be
        # started before the player gets that far and wait instead of refusing:
        # it is launched with the emulator, and the title screen comes first.
        self.inventory_base = game.find_inventory(self.rpc)
        if self.inventory_base is None and wait:
            print("waiting for a save to be loaded...")
            while self.inventory_base is None:
                time.sleep(2.0)
                try:
                    self.inventory_base = game.find_inventory(self.rpc)
                except Exception as error:
                    debug(f"  looking for the inventory: {error}")
        if self.inventory_base is None:
            raise RuntimeError("inventory not found - load a save first")
        debug(f"inventory at {self.inventory_base:#010x}")
        self.reset_state()

    def reset_state(self):
        """Everything this client knows, apart from the emulator connection.

        Split out from __init__ so the window client - which attaches to the
        emulator and loses it again while running, and gets its room from
        Archipelago's own CommonContext - can set up the same state without
        going through a constructor that connects to Azahar first.
        """
        # The containers exist a moment before the game has finished setting the
        # save up, so writes hold off until this long after finding them.
        self.found_at = time.monotonic()
        # a purchase means a shop menu is open; writes hold off for MENU_GRACE
        self.last_purchase = 0.0
        self.socket = None
        # guard_save: the seed's save or not, judged when the stamp changes
        self.save_ok = None
        self.stamp_seen = -1
        self.stamp_candidate = None
        self.first_sight = None
        self.stamp_since = 0.0
        self.inherited = set()
        self.seed = "?"
        self.applied = 0
        self.slot_number = None
        self.location_by_game_id = {}
        self.game_id_by_location = {}
        self.item_by_ap_id = {}
        self.checked = set()
        self.pending = []
        self.owed_key_items = set()
        self.location_by_flag = {}
        self.seen_flags = set()
        self.announced = set()
        # located lazily: the anchor needs the containers, which need a save
        self.flags = None
        self.flags_primed = False
        self.location_by_medal = {}
        self.medal_trigger = "befriended"
        self.medal_sent = set()
        self.medal_warned = False
        self.goal = None
        self.goal_sent = False
        self.goal_said = None
        # Progressive Watch: the in-game id it travels under, how many copies
        # make rank S, and the server indexes at which one arrived - a set,
        # because the server resends the whole history on every connection.
        self.watch_item = None
        self.watch_copies = 5
        self.watch_got = set()
        self.watch_said = None
        # Death Link: on in the YAML, a death the room sent that the game has
        # not suffered yet, and the time stamp of our own last one (the
        # server echoes a Bounce back to its sender too).
        self.death_link = False
        self.death_pending = None
        self.last_death_link = 0.0
        self.ticks = 0
        # Needs the emulator, which the window client does not have yet when it
        # sets its state up, so it is built on attaching instead.
        self.where = (whereami.Where(self.rpc, MAP_NAMES)
                      if getattr(self, "rpc", None) else None)
        # Located on the first tick that has a save loaded, and remembered; the
        # last reading is kept so the same three values are not resent every
        # poll.
        self.story = None
        self.story_said = None

    async def send(self, *packets):
        await self.socket.send(json.dumps(list(packets)))

    async def run(self):
        print(f"connecting to {SERVER} as {SLOT}")
        async with websockets.connect(SERVER, max_size=None,
                                      ssl=ssl_context()) as socket:
            self.socket = socket
            await self.handshake()
            await asyncio.gather(self.listen(), self.watch_game())

    async def handshake(self):
        room = json.loads(await self.socket.recv())
        for packet in room:
            if packet.get("cmd") == "RoomInfo":
                self.seed = packet.get("seed_name") or "?"
        self.applied = self.load_applied()
        await self.send({
            "cmd": "Connect", "password": PASSWORD, "game": GAME, "name": SLOT,
            "uuid": str(uuid.uuid4()),
            "version": {"major": 0, "minor": 6, "build": 8, "class": "Version"},
            "items_handling": 0b111, "tags": [], "slot_data": True,
        })

    def load_slot_data(self, data):
        # Randomize Warp: the seed's doors, for the spoiler files (/warps)
        self.warp_links = data.get("warps") or []
        self.warp_seen = None
        # slot_data maps archipelago id -> in-game id; we need both directions
        self.location_by_game_id = {int(game_id): int(ap_id)
                                    for ap_id, game_id in data["locations"].items()}
        self.game_id_by_location = {ap: g for g, ap
                                    in self.location_by_game_id.items()}
        self.item_by_ap_id = {int(ap_id): int(item, 16)
                              for ap_id, item in data["items"].items()}
        # Chests report through a marker item of their own rather than through a
        # quantity: the game totals stacks in 8 bits, so an id above 255 cannot
        # survive and two unconsumed sentinels wrap onto a different valid id.
        # Script locations keep the quantity channel; their ids all sit under 256.
        self.location_by_marker = {int(marker, 16): int(game_id)
                                   for marker, game_id
                                   in (data.get("markers") or {}).items()}
        # A shop line leaves no item behind at all: buying it sets a byte flag
        # in the player block, which stays set for the rest of the save.
        self.location_by_flag = {int(flag): int(game_id)
                                 for flag, game_id
                                 in (data.get("shop_flags") or {}).items()}
        # Chapter 1 is not randomised: these arrive on the quantity channel like
        # any script location, and instead of a check the player gets the item
        # vanilla would have given. Enforced here rather than in the script,
        # because editing c01_trigger crashed the game on creating a save.
        self.starter_grants = {
            int(game_id): (int(item, 16), int(count), name)
            for game_id, (item, count, name)
            in (data.get("starter_grants") or {}).items()}
        # The game hands these over itself, so the client must never write one.
        #
        # They are precollected, which makes the server send them on connect like
        # any other item. Granting them was a mistake twice over: the player had
        # not earned them yet, and `restore_missing_key_items` then saw key items
        # the server said we owned and the inventory did not have, decided they
        # were lost to a reload, and wrote all three again every six seconds.
        # That is what crashed the Whisper cutscene on 2026-11-13.
        self.starter_item_ids = {item for item, _count, _name
                                 in self.starter_grants.values()}
        self.seen_flags = set()
        # Medallium Sanity: Medallium index -> location id, and which of the
        # game's two bitfields fills an entry.
        self.location_by_medal = {int(index): int(ap_id) for index, ap_id
                                  in (data.get("medallium") or {}).items()}
        self.medal_trigger = data.get("medallium_trigger") or "befriended"
        self.medal_sent = set()
        # Boss Sanity (2026-12-11): boss page -> location id. Beating a boss
        # fills its page in the befriended bitfield, whatever the trigger.
        self.location_by_boss = {int(page): int(ap_id) for page, ap_id
                                 in (data.get("bosses") or {}).items()}
        # Bug Sanity: creature item -> game id (location id - LOCATION_BASE,
        # like every other location's), read off the bag (watch_creatures).
        self.creature_game_id = {}
        for item, ap_id in (data.get("creatures") or {}).items():
            game_id = int(ap_id) - LOCATION_BASE
            self.creature_game_id[int(item, 16)] = game_id
            self.location_by_game_id[game_id] = int(ap_id)
            self.game_id_by_location[int(ap_id)] = game_id
        # Traps: archipelago id -> "terror" / "time", and the ones received
        # and not played yet (kept on disk per seed).
        self.trap_kind = {int(ap_id): kind for ap_id, kind
                          in (data.get("traps") or {}).items()}
        self.trap_queue = self.load_traps()
        self.trap_step = None
        if self.trap_queue:
            print(f"  {len(self.trap_queue)} trap(s) waiting")
        # The goal: boss pages and a Yo-kai count, read in the Medallium.
        self.goal = data.get("goal")
        self.goal_sent = False
        self.goal_items_got = set()     # history indexes of the Goal Items
        self.goal_line_said = False
        self.goal_said = None
        watch = data.get("progressive_watch") or {}
        self.watch_item = int(watch["item"], 16) if watch.get("item") else None
        self.watch_copies = int(watch.get("copies") or 5)
        self.watch_got = set()
        self.watch_said = None
        self.death_link = bool(data.get("death_link"))
        self.death_pending = None
        self.infinite_stamina = bool(data.get("infinite_stamina"))
        self.mirapo_first_visit = bool(data.get("mirapo_first_visit"))
        # Character (ANT, 2026-12-15): "nate" or "katie", the child the
        # player picks at the start of the game; an older seed is Nate's
        self.character = data.get("character") or "nate"
        self.mirapo_map = None
        self.mirapo_base = None
        self.experience_rate = float(data.get("experience_rate") or 1.0)
        self.exp_checked = False
        # The Yo-kai spots of each map (Medallium Sanity): /spots lists them.
        self.yokai_spots = data.get("yokai_spots") or {}
        # The PopTracker spawn panel with this seed's Yo-kai names (ANT,
        # 2026-12-02), through PopTracker's user-override folder.
        self.poptracker_override(data)
        # All Befriending Possibilities: the game does it all (befriend.py);
        # the client notes each battle's extra Yo-kai (watch_befriends).
        self.befriend_all = bool(data.get("befriend_all"))
        self.befriend_seq = None
        # The YAML's item_notifications (on unless the seed says off).
        self.item_notifications = bool(data.get("item_notifications", True))
        self.goal_item_ids = set(data.get("goal_item_ids") or ())
        if not self.item_notifications:
            self.notices = []
        # The three coins, each carrying a check's code in its quantity: the
        # code is the game id for a script check, quest_codes maps a quest's.
        # Which coin a check hands over is its class (classes: "p"
        # progression, "u" useful, the rest filler) - ANT, 2026-11-27.
        coins = data.get("coins") or {"f": f"{game.ARCHIPELAGO_ITEM:#x}"}
        self.coin_of_class = {k: int(v, 16) for k, v in coins.items()}
        self.coins = set(self.coin_of_class.values())
        self.quest_by_code = {int(code): int(gid) for code, gid
                              in (data.get("quest_codes") or {}).items()}
        self.classes = {int(gid): kind for gid, kind
                        in (data.get("classes") or {}).items()}
        self.shop_pending = self.load_pending()
        self.classes_set = False
        # Quest Sanity: each quest reports through a flag of its own, and its
        # reward screen hands over one coin of its class, x1, which is no
        # check - remembered in shop_pending like a purchase.
        self.quest_by_flag = quest_flag_table(self.location_by_game_id)
        self.quest_seen = set()
        if self.quest_by_flag:
            # the quantity no longer names a quest: a coin's code is a script
            # check's again, whatever the patch's older quest_codes say
            self.quest_by_code = {}
        # a quest item on the ground: its coin's code names the location
        self.ground_by_code = ground_code_table()
        # ...and so does a script check whose id is over 255
        self.ground_by_code.update(script_code_ids())
        self.check_install(data)
        journal.start(SLOT, len(self.location_by_game_id))

    def check_install(self, data):
        """Does the mod on disk belong to the room we just joined?

        The mod is built before play, from this seed's .apyw1, so a player
        holding the wrong one disagrees with the room in a way nothing else
        catches: the game runs, the checks work, and the world is simply not
        the one that was generated. Two things are compared - the seed the
        patch came from, and the four Yo-kai numbers - because the first
        catches the wrong patch and the second catches a patch installed
        before it was finished.
        """
        done = install.installed()
        if not done:
            print("  WARNING no .apyw1 installed. Open this seed's patch\n"
                  "    with the client (or install.py <file.apyw1>),\n"
                  "    or the game is not the one this room was made for.")
            return
        if done.get("seed_name") and self.seed not in ("?", None) \
                and done["seed_name"] != self.seed:
            print(f"  WARNING the installed mod comes from ANOTHER seed:\n"
                  f"    installed: {done['seed_name']} "
                  f"({done.get('patch')})\n"
                  f"    the room : {self.seed}\n"
                  f"    install this room's .apyw1.")
            # One line among fifty was missed for an hour (2026-12-19)
            warn = getattr(self, "warn_window", None)
            if warn and not getattr(self, "installing", False):
                warn("Wrong patch installed",
                     "The installed mod comes from another seed. Install "
                     "this room's .apyw1 (Open Patch), then restart Azahar.")
            return
        want = {"status": status_list(data.get("yokai_status")),
                "spawns": bool(data.get("yokai_spawns")),
                "legendary": bool(data.get("yokai_legendary")),
                "friend": float(data.get("befriend_rate") or 1.0),
                "exp": float(data.get("experience_rate") or 1.0),
                "money": float(data.get("money_rate") or 1.0),
                "guarantee": bool(data.get("befriend_guarantee")),
                "seed": int(data.get("yokai_seed") or 0)}
        has = dict(done.get("yokai") or {})
        has.setdefault("exp", 1.0)       # installed before Experience Rate
        has.setdefault("money", 1.0)     # installed before Money Rate
        has.setdefault("guarantee", False)   # before Befriend Guarantee
        has["status"] = status_list(has.get("status"))
        # Medallium Sanity: the Yo-kai the mod had to leave alone. A mod
        # built without them would let the randomiser move a Yo-kai whose
        # entry holds an item the logic counts on.
        # Chest Sanity / Shop Sanity off: the mod must have left those
        # tables vanilla, or a chest would hand over a marker for a check
        # this room does not have.
        want_vanilla = {k: bool((data.get("vanilla") or {}).get(k))
                        for k in ("chests", "shops", "quests")}
        has_vanilla = {k: bool((done.get("vanilla") or {}).get(k))
                       for k in ("chests", "shops", "quests")}
        if want_vanilla != has_vanilla:
            print(f"  WARNING chests/shops: the seed wants {want_vanilla}, "
                  f"the mod has {has_vanilla}.\n"
                  f"    reinstall this room's .apyw1.")
            return
        # All Befriending Possibilities lives in the code patch: a mod
        # installed without it keeps one befriend per battle.
        if bool(data.get("befriend_all")) and not has.get("befriend_all"):
            print("  WARNING the seed keeps every befriend, the installed mod\n"
                  "    does not (installed before that option?).\n"
                  "    reinstall this room's .apyw1.")
        want_forced = sorted(int(s) for s in data.get("medallium_forced") or ())
        if sorted(has.get("forced") or []) != want_forced:
            print(f"  WARNING the mod does not keep the Yo-kai the Medallium\n"
                  f"    needs ({len(want_forced)} for this seed, "
                  f"{len(has.get('forced') or [])} in the mod).\n"
                  f"    reinstall this room's .apyw1.")
            return
        if any(has.get(k) != v for k, v in want.items()):
            print(f"  WARNING the mod's Yo-kai are not the seed's:\n"
                  f"    the seed wants: {want}\n"
                  f"    the mod has   : {has}\n"
                  f"    reinstall this room's .apyw1.")
            return
        debug(f"  mod: {done.get('patch')} (seed {done.get('seed_name')}), "
              f"Yo-kai YStR {want['status']} / YSpR {want['spawns']}")
        debug(f"slot data: {len(self.location_by_game_id)} locations, "
              f"{len(self.item_by_ap_id)} items, "
              f"{len(self.location_by_marker)} markers, "
              f"{len(self.location_by_flag)} shop flags")

    async def listen(self):
        async for message in self.socket:
            for packet in json.loads(message):
                await self.handle(packet)

    async def handle(self, packet):
        kind = packet["cmd"]
        if kind == "Connected":
            self.slot_number = packet.get("slot")
            self.load_slot_data(packet.get("slot_data") or {})
            self.checked = set(packet.get("checked_locations", []))
            print(f"connected as {SLOT}, {len(self.checked)} location(s) already checked")
            if self.death_link:
                # The tag is what makes the server send us everyone's deaths.
                await self.send({"cmd": "ConnectUpdate", "tags": ["DeathLink"]})
                print("Death Link on")
        elif kind == "Bounced":
            if "DeathLink" in (packet.get("tags") or ()):
                self.on_death_received(packet.get("data") or {})
        elif kind == "ReceivedItems":
            # The server resends a slot's whole history whenever the client
            # reconnects, so without a memory of what was already handed over,
            # every restart granted the lot again — and the client gets
            # restarted a great deal. `applied` is how many of this seed's items
            # have gone into the game, kept on disk per seed; a resend starting
            # at index 0 skips that many.
            items = packet["items"]
            start = packet.get("index", 0)
            self.note_watch(start, [entry["item"] for entry in items])
            skip = max(0, self.applied - start)
            fresh = items[skip:]
            for entry in fresh:
                self.pending.append(entry["item"])
            self.applied = max(self.applied, start + len(items))
            self.save_applied()
            if skip:
                print(f"received {len(items)} item(s), {skip} already handed over, "
                      f"{len(fresh)} to hand over")
            else:
                print(f"received {len(items)} item(s) from the server")
        elif kind == "ConnectionRefused":
            raise SystemExit(f"connection refused: {packet.get('errors')}")
        elif kind == "PrintJSON":
            # An ItemSend is the loot line itself: which location gave what, and
            # to whom. Both ids resolve locally, so the journal can read like the
            # server's own log without the apworld carrying any strings.
            if packet.get("type") == "ItemSend":
                sent = packet.get("item") or {}
                journal.sent(
                    self.location_name(sent.get("location")),
                    self.item_name(sent.get("item")),
                    mine=packet.get("receiving") == self.slot_number)
            text = "".join(part.get("text", "") for part in packet.get("data", []))
            if text.strip():
                print(f"  [server] {text.strip()}")

    def note_watch(self, start, ap_items):
        """Remember which of the server's items are a Progressive Watch.

        Every one of them, including those already handed over: the rank is
        not an inventory item that stays put, it is a byte that loading an
        older save puts back, so what the player is owed has to be known from
        the whole history and not only from what is still pending.
        """
        # the Goal Items too (Torn Ofuda / Blossoming Petals, 2026-12-03):
        # counted from the server's history, so a coin spent in the
        # Crank-a-kai still counts
        token = ((getattr(self, "goal", None) or {}).get("items") or {}).get("id")
        if token is not None:
            got = self.__dict__.setdefault("goal_items_got", set())
            before = len(got)
            for n, ap_item in enumerate(ap_items):
                if ap_item == int(token):
                    got.add(start + n)
            # ANT, 2026-12-04: "on ne sait pas combien on en a" - said in the
            # log whenever the count moves (and once on connecting)
            if len(got) != before or not getattr(self, "goal_line_said",
                                                  False):
                self.goal_line_said = True
                print(f"<- {self.goal_items_line()}")
        if self.watch_item is None:
            return
        for n, ap_item in enumerate(ap_items):
            if self.item_by_ap_id.get(ap_item) == self.watch_item:
                self.watch_got.add(start + n)

    def owed_rank(self):
        """The Watch rank the server's Progressive Watches add up to, 0..5."""
        return min(self.watch_copies, len(self.watch_got))

    def keep_rank(self):
        """Put the Watch at the rank the server says, if the save is below it.

        The game never raises the rank any more (the mod took its rank-ups
        out), so this is the only thing that does - on receipt, and again
        after a reload brings back an older, lower rank. A save already
        above it is left alone: lowering a watch is nothing the game does.
        """
        owed = self.owed_rank()
        if not owed or not self.may_write():
            return
        try:
            if self.story is None:
                self.story = state.locate(
                    self.rpc, inventory.find_containers(self.rpc))
            if self.story is None:
                return
            have = self.story.rank_value()
            if have is None or have >= owed:
                return
            if not self.story.write_rank(owed):
                return
        except Exception as error:
            debug(f"  Watch rank not written: {error}")
            return
        letter = "EDCBAS"[owed]
        print(f"<- Yo-kai Watch rank {letter} ({owed}/{self.watch_copies} "
              f"Progressive Watch), was {'EDCBAS'[have]}")
        journal.note(f"Watch now rank **{letter}**")

    # --- Death Link -------------------------------------------------------
    #
    # The room side is done: the tag, the Bounce out, the Bounced in, and our
    # own echo filtered by its time stamp. The GAME side waits on a
    # measurement - YW1's battles and their defeat are native code, with no
    # script to hook - so detect_defeat and suffer_death say so and do
    # nothing until state_offsets.json carries a "death" entry.

    def on_death_received(self, data):
        """Someone else in the room died: the game owes a defeat."""
        if not self.death_link:
            return
        # Our own, echoed back. Compared with the time of OUR last send, kept
        # apart: the window client's CommonContext writes the received time
        # into last_death_link before this runs, so comparing with that threw
        # away every death the room sent (ANT, 2026-11-28: "the death link did
        # not work").
        if data.get("time") == getattr(self, "own_death_time", None):
            return
        self.death_pending, self.death_wait_said = data, False
        cause = data.get("cause") or f"{data.get('source', '?')} died"
        print(f"-> DEATH LINK received: {cause}")
        journal.note(f"death link received: {cause}")

    async def report_death(self, cause):
        """Our defeat, to everyone else on Death Link."""
        self.last_death_link = self.own_death_time = time.time()
        await self.send({"cmd": "Bounce", "tags": ["DeathLink"],
                         "data": {"time": self.own_death_time,
                                  "source": SLOT, "cause": cause}})
        print(f"<- DEATH LINK sent: {cause}")
        journal.note(f"death link sent: {cause}")

    def death_spec(self):
        return (state.load(state.OFFSETS, {}) or {}).get("death") or {}

    def ally_hp(self, spec):
        """[(address of current HP, current, max)] for the 6 allies of the
        battle in progress, or [] outside a battle (every record is zero)."""
        battle = int.from_bytes(self.rpc.read(spec["battle_pointer"], 4),
                                "little")
        if not 0x08000000 <= battle < 0x0C000000:
            return []
        out = []
        for k in range(spec.get("allies", 6)):
            at = battle + spec["first_hp"] + k * spec["stride"]
            raw = self.rpc.read(at - 4, 8)
            level, top = int.from_bytes(raw[0:2], "little"), \
                int.from_bytes(raw[2:4], "little")
            now = int.from_bytes(raw[4:8], "little")
            if 1 <= level <= 99 and 1 <= top <= 9999 and now <= top:
                out.append((at, now, top))
        return out

    def detect_defeat(self):
        """Has the player just lost a battle?

        The save's defeat counter going up, read every tick. The first
        reading only sets the baseline, so connecting with a save that has
        lost before sends nothing; and a defeat this client caused itself
        (suffer_death) is not sent back to the room it came from.

        2026-12-19 (ANT: "the server sent a Death Link when I just quit the
        game"): back at the title the save block is zeroed, counter included,
        and the save loaded again took it from 0 to its real value - a rise,
        read as a defeat. A rise now counts only if it is by one and a battle
        was seen since the save was last (re)loaded.
        """
        spec = self.death_spec()
        if not spec or self.story is None:
            return False
        try:
            # in the flags' block: counted from the chapter's, which a load
            # may put elsewhere, until 2026-12-20
            at = state.block(self.rpc, state.FLAGS_ROOT)
            if at is None:
                return False
            count = self.rpc.read(at + spec["defeat_counter"], 1)[0]
            if self.ally_hp(spec):
                self.battle_at = time.monotonic()
        except Exception:
            return False
        seen = getattr(self, "defeats_seen", None)
        if seen is not None and count < seen:
            self.forget_defeats()         # the title, or another save
        self.defeats_seen = count
        if seen is None or count <= seen:
            return False
        fought = getattr(self, "battle_at", None)
        if count != seen + 1 or fought is None \
                or time.monotonic() - fought > BATTLE_RECENT:
            journal.note(f"defeat counter {seen} -> {count} without a battle "
                         f"seen (a save loaded?): no death link sent")
            return False
        self.battle_at = None
        if getattr(self, "death_caused", 0) > 0:
            self.death_caused -= 1
            debug("   defeat caused by the Death Link: not sent back")
            return False
        return True

    def forget_defeats(self):
        """The save is not in memory for sure (title, loading): the next
        counter read is a new baseline, and no battle has been seen."""
        self.defeats_seen = self.battle_at = None

    # The death a lost battle plays, without the battle (ANT, 2026-11-27:
    # "I want the lost-battle event to play, not to actually lose the
    # battle"): "You lost...", a fade, and back to where the
    # player came into this map. Knocking the party out in battle was tried
    # first: the game only checks for a K.O. on a hit, and writing the K.O.
    # state by hand crashed it. Since 2026-12-21 a death received IN a battle
    # loses that battle instead, with the allies held at 1 HP
    # (death_in_battle); out of one, the field plays it as below.
    #
    # The mod's prog_common does the playing (make_death_hook.py); this side
    # arms it - the return point, the map's number, the flag - and the field's
    # own update (fieldpoll.py, WatchUpdateAura) runs it.

    def death_maps(self):
        if getattr(self, "_death_maps", None) is None:
            try:
                with open(DEATH_MAPS, encoding="utf-8") as f:
                    data = json.load(f)
                self._death_maps = data["maps"]
                self._death_flags = (data["death_flag"], data["index_flags"])
                self._notice_flag = data.get("notice_flag")
                self._notice_busy = data.get("notice_busy_flag")
                self._trap_flags = (data.get("trap_flag"),
                                    data.get("trap_kind_flag"))
                # /tp: the flag that keeps "You lost..." quiet (AP_Warp's
                # "menu asked for")
                self._quiet_flag = (data.get("warp_stage_flags") or [None])[0]
                self._terror_maps = set(data.get("terror_maps") or ())
                # None: a death_maps.json from before 2026-12-05, no limit
                self._time_maps = (set(data["time_maps"])
                                   if "time_maps" in data else None)
            except Exception:
                self._death_maps, self._death_flags = [], (None, [])
                self._notice_flag = self._notice_busy = None
                self._trap_flags, self._terror_maps = (None, None), set()
                self._quiet_flag = None
        return self._death_maps

    def player_block(self):
        """The block the return point and the position live in."""
        root = int.from_bytes(self.rpc.read(RETURN_ROOT, 4), "little")
        return int.from_bytes(self.rpc.read(root + 0x10, 4), "little")

    def live_position(self):
        """The player's position now, as the return point wants it: x, y, z
        and the rotation, 16 bytes.

        *(*(PLAYER_TABLE) + 0x458) points at it (also the player object
        +0x29C), found on 2026-11-27 by diffing the heap while ANT walked.
        sub13615 copies words 0, 1, 2 and 4 of it into the return point - the
        fourth word is not part of it - so that is what is read here.
        """
        table = int.from_bytes(self.rpc.read(PLAYER_TABLE, 4), "little")
        at = int.from_bytes(self.rpc.read(table + 0x458, 4), "little")
        raw = self.rpc.read(at, 20)
        return raw[0:12] + raw[16:20]

    def map_crc(self):
        """crc32 of the loaded map's name, whatever map it is."""
        root = int.from_bytes(self.rpc.read(0x5C69C8, 4), "little")
        index = int.from_bytes(self.rpc.read(root + 0x4AC20, 2), "little")
        return int.from_bytes(self.rpc.read(root + 4 + index * 4136, 4),
                              "little")

    def current_map(self):
        crc = self.map_crc()
        by_crc = {zlib.crc32(m.encode()): m for m in self.death_maps()}
        return by_crc.get(crc)

    def watch_terror(self, now=None):
        """Is a Terror Time running? Started by its intro map, ended by the
        warp home (see TERROR_INTRO). Traps wait for the end."""
        now = time.monotonic() if now is None else now
        try:
            crc = self.map_crc()
        except Exception:
            return
        try:
            running = self.story is not None and self.story.flag(PULSE_FLAG)
        except Exception:
            running = False
        since = getattr(self, "terror_since", None)
        if crc == TERROR_INTRO and getattr(self, "terror_spot", None):
            self.fix_terror_start()
        if crc == TERROR_INTRO or running:
            if since is None:
                debug("   Terror Time: the traps wait for its end")
                self.terror_since = since = now
            if running and not getattr(self, "terror_seen", False):
                self.terror_seen = True
                journal.note(f"Terror Time running (in_orge_time on, "
                             f"{now - since:.0f} s after it began)")
            return
        if since is None:
            return
        # Over: in_orge_time seen on and now off, or the warp home; never
        # seen on within TERROR_START (it did not start), or TERROR_HOLD.
        seen = getattr(self, "terror_seen", False)
        if seen or crc in TERROR_ENDS \
                or (not seen and now - since > TERROR_START) \
                or now - since > TERROR_HOLD:
            why = ("in_orge_time off" if seen else "warp home"
                   if crc in TERROR_ENDS else "in_orge_time never seen on"
                   if now - since <= TERROR_HOLD else "time limit")
            self.terror_since, self.terror_seen = None, False
            self.terror_spot = None
            # the field settles before the next trap (TRAP_GAP)
            self.trap_retry_at = max(getattr(self, "trap_retry_at", 0),
                                     now + TRAP_GAP)
            debug("   Terror Time over: the traps can come again")
            journal.note(f"Terror Time over ({why}, {now - since:.0f} s)")

    def fix_terror_start(self):
        """Put the Terror Time's start back on the ground, during its intro.

        2026-12-04 (ANT: "I start a little under the map, then I am teleported
        onto it"). AP_Trap's sub13615 stores where the player stands as the
        return point, and sub14062(1) starts Terror Time there. The trap is
        taken from the field update (fieldpoll), before the ground has been
        applied that frame, so the stored height is a little low. The client's
        own readings come between frames: the last one taken while the trap
        waited replaces the game's, if the return point is still that map's.

        2026-12-24 (a beta tester, out of Downtown's station): the 3-2-1 runs
        before the return point is taken, and the player can walk through a
        door meanwhile - Terror Time then started in the station, a softlock.
        A return point on another map than the trap's is put back where the
        trap was armed: that map, that spot, outdoors.
        """
        trap_map, spot = self.terror_spot
        self.terror_spot = None
        if not trap_map or not spot or not self.may_write():
            return
        try:
            block = self.player_block()
            stored = self.rpc.read(block + RETURN_POINT, 20)
            # 2026-12-25: from chapter 4 the game's own countdown plays the
            # trap (make_death_hook.NATIVE_TERROR), 3 s of walking first - a
            # return point on another Terror Time map is the game's choice
            terror_crcs = {zlib.crc32(m.encode()) for m in
                           getattr(self, "_terror_maps", ())}
            here = int.from_bytes(stored[:4], "little")
            if here != zlib.crc32(trap_map.encode()) \
                    and here not in terror_crcs:
                self.rpc.write(block + RETURN_POINT,
                               zlib.crc32(trap_map.encode()).to_bytes(
                                   4, "little") + spot)
                debug(f"   Terror Time start put back on {trap_map}: a door "
                      f"was taken during the countdown")
                journal.note(f"Terror Time start: the return point was "
                             f"another map's, put back on {trap_map}")
                return
            game_x, game_y, game_z = struct.unpack_from("<3f", stored, 4)
            client_x, client_y, client_z = struct.unpack_from("<3f", spot, 0)
            # 2026-12-05 (ANT: "the client teleported me under the map"):
            # armed just out of a dungeon, the client's reading was still the
            # one from before the warp (see track_entry) - game 100.30, client
            # -7.00. Only a small lift at the same spot is a fix.
            apart = math.hypot(client_x - game_x, client_z - game_z)
            lift = client_y - game_y
            if apart > TERROR_FIX_APART or not 0 < lift <= TERROR_FIX_LIFT:
                journal.note(
                    f"Terror Time start left alone: game ({game_x:.1f}, "
                    f"{game_y:.2f}, {game_z:.1f}), client's ({client_x:.1f}, "
                    f"{client_y:.2f}, {client_z:.1f}) - {apart:.1f} apart")
                return
            self.rpc.write(block + RETURN_POINT + 4, spot)
            debug(f"   Terror Time start put on the ground (height "
                  f"{game_y:.2f} -> {client_y:.2f})")
            journal.note(f"Terror Time start: game height {game_y:.2f}, "
                         f"client's {client_y:.2f} written ({apart:.1f} "
                         f"apart)")
        except Exception as error:
            debug(f"   Terror Time start not fixed: {error}")

    def track_entry(self):
        """Mark where the player arrives after every warp: the defeat's "safe
        place", in ANT's words usually the way into the zone, and his rule,
        2026-11-27: "put a mark at every spot right after taking a warp".

        Right after a warp the live position is stale - it still reads the
        position from before the warp, or zeros - until the player moves, so
        the mark is the first valid position that differs from the one
        before: the arrival point, a step or two in. A warp is a map change,
        or a jump of more than WARP_JUMP units between two polls on one map.
        """
        try:
            here = self.current_map()
            raw = self.live_position()
        except Exception:
            return
        x, y, z = struct.unpack("<3f", raw[:12])
        valid = here and any(abs(v) > 0.01 for v in (x, y, z)) \
            and all(abs(v) < 20000 for v in (x, y, z))
        last = getattr(self, "entry_last", None)
        if here != getattr(self, "entry_map", None) or (
                valid and last and math.dist(last, (x, y, z)) > WARP_JUMP):
            self.entry_map = here
            # Nothing seen before (the client just started, or the game just
            # loaded): what reads now may be stale too, so wait for a move.
            self.entry_stale = last or ((x, y, z) if valid else None)
            self.entry_waiting = True
        if not valid:
            return
        if getattr(self, "entry_waiting", False):
            stale = getattr(self, "entry_stale", None)
            if stale is None or math.dist(stale, (x, y, z)) > 0.5:
                self.entry_points = getattr(self, "entry_points", {})
                self.entry_points[here] = raw
                self.entry_waiting = False
        self.entry_last = (x, y, z)

    def pulse_on(self):
        """#17 (in_orge_time) on - only if PULSE_ALLOWED; remembered, so
        pulse_off never puts out a Terror Time the game started itself."""
        if PULSE_ALLOWED:
            self.story.set_flag(PULSE_FLAG, True)
            self.pulsed = True

    def pulse_off(self):
        if getattr(self, "pulsed", False):
            self.pulsed = False
            self.story.set_flag(PULSE_FLAG, False)

    def suffer_death(self):
        """Play the lost-battle event in the field. True once it has run.

        Arm (return point, map number, flag #1531), then check that the hook
        cleared the flag. A death is never dropped, only put off.

        2026-12-19 (ANT): a death sent while the other player was in a
        cutscene (Whisper's first appearance, t102g00) left them on a black
        screen, "back to the entrance of t102g00" coming round for ever. Only
        battles were waited out, and a death the game did not take stayed
        armed: the flag up, the return point written again every 6 s, in the
        middle of the event. Now, like the bubbles and the traps, it is armed
        only while the player WALKS (no cutscene, talk or menu), and put down
        as soon as they stop or DEATH_TAKE has passed.
        """
        spec = self.death_spec()
        maps = self.death_maps()
        death_flag, index_flags = self._death_flags
        if not spec or not maps or death_flag is None or self.story is None:
            return False
        try:
            now = time.monotonic()
            if getattr(self, "death_step", None) is not None:
                if not self.story.flag(death_flag):
                    self.death_step = None
                    journal.note("death link played: You lost..., back "
                                 "to the zone's entrance")
                    return True
                if now - self.death_at > DEATH_TAKE \
                        or not self.player_walking(now):
                    self.story.set_flag(death_flag, False)
                    self.death_step, self.walk_since = None, None
                    journal.note(f"death link put down in {self.map_said()}: "
                                 f"not taken by the game, tried again when "
                                 f"the player walks")
                return False
            # in a battle, the battle is lost (2026-12-21)
            allies = self.ally_hp(spec)
            if allies or getattr(self, "death_battle", None) is not None:
                done = self.death_in_battle(spec, allies, now)
                if done is not None:
                    return done
                allies = []
            if not self.player_walking(now) or allies \
                    or self.story.flag(PULSE_FLAG) \
                    or getattr(self, "notice_step", None) is not None \
                    or getattr(self, "trap_step", None) is not None \
                    or getattr(self, "tp_step", None) is not None:
                # a cutscene, a menu, a battle, Terror Time, a bubble, a
                # trap, a /tp on its way
                if not getattr(self, "death_wait_said", False):
                    self.death_wait_said = True
                    print("   Death Link: it waits until you walk (no "
                          "cutscene or menu)")
                return False
            here = self.current_map()
            block = self.player_block()
            spot = getattr(self, "entry_points", {}).get(here)
            # No mark on this map yet (the client joined mid-map): no
            # warp at all - a stale position is how ANT ended up under
            # Breezy Hills. Number 0 plays the bubble and the fade only.
            number = maps.index(here) + 1 if here in maps and spot else 0
            spot = spot or self.live_position()
            self.rpc.write(block + RETURN_POINT,
                           zlib.crc32((here or "").encode()).to_bytes(
                               4, "little") + spot)
            for bit, flag in enumerate(index_flags):
                self.story.set_flag(flag, bool(number >> bit & 1))
            self.death_step, self.death_at = 0, now
            self.story.set_flag(death_flag, True)
            print(f"-> Death Link: back to the entrance of "
                  f"{here or 'this map'}")
            return False
        except Exception as error:
            print(f"  Death Link not applied: {game.describe(error)}")
            self.death_step = None
            return False

    def defeat_count(self):
        """The save's defeat counter, or None."""
        spec = self.death_spec()
        try:
            at = state.block(self.rpc, state.FLAGS_ROOT)
            if at is None or not spec:
                return None
            return self.rpc.read(at + spec["defeat_counter"], 1)[0]
        except Exception:
            return None

    def death_in_battle(self, spec, allies, now):
        """A Death Link received in a battle loses that battle (ANT,
        2026-12-21: "fait en sorte qu'on perde le combat si on a un death
        link"). True once lost, False while it goes on, None when it ended
        otherwise (won, fled) - the death then waits for the field as before.

        The game only checks for a K.O. on a hit, and writing the K.O. state
        crashed it (2026-11-27), so every ally is held at 1 HP, written again
        whenever healed: the next hit on each knocks it out, and the game
        plays its own defeat. The defeat is not sent back to the room
        (death_caused)."""
        fight = getattr(self, "death_battle", None)
        if allies:
            if fight is None:
                self.death_battle = self.defeat_count()
                self.death_battle_end = None
                self.death_caused = getattr(self, "death_caused", 0) + 1
                print("-> Death Link: this battle is lost - your Yo-kai "
                      "stay at 1 HP, the next hit knocks each one out")
                journal.note("death link in a battle: allies held at 1 HP")
            self.death_battle_end = None
            for at, hp, _top in allies:
                if hp > 1:
                    self.rpc.write(at, (1).to_bytes(4, "little"))
            return False
        # out of the battle: the defeat counter says how it ended; it may
        # rise a little after the battle's records clear
        count = self.defeat_count()
        if fight is not None and count is not None and count > fight:
            self.death_battle = self.death_battle_end = None
            journal.note("death link played: the battle was lost")
            return True
        if getattr(self, "death_battle_end", None) is None:
            self.death_battle_end = now
        if now - self.death_battle_end < DEATH_BATTLE_GRACE:
            return False
        self.death_battle = self.death_battle_end = None
        if getattr(self, "death_caused", 0) > 0:
            self.death_caused -= 1
        journal.note("death link: the battle was not lost (won or fled), "
                     "it waits for the field")
        return None

    def drop_stray_death(self):
        """The death flag on with nothing armed (a client closed at the wrong
        moment, a save made with it on): put it out before the game plays a
        death nobody sent."""
        if getattr(self, "death_step", None) is not None \
                or getattr(self, "tp_step", None) is not None \
                or self.story is None or not self.may_write():
            return
        self.death_maps()
        flag = self._death_flags[0]
        if flag is None:
            return
        try:
            if self.story.flag(flag):
                self.story.set_flag(flag, False)
                journal.note("death flag on without being asked: turned off")
        except Exception:
            pass

    async def watch_death(self):
        if not self.death_link:
            return
        self.track_entry()
        if self.detect_defeat():
            # every player of the room reads it (2026-12-20: was French)
            await self.report_death(f"{SLOT} lost a battle")
        self.drop_stray_death()
        if self.death_pending and self.may_write() and self.suffer_death():
            self.death_pending = None

    # -- /tp (2026-12-20) ----------------------------------------------------
    #
    # ANT: "a debug tool in the client, /tp: type the name of a zone and one is
    # teleported to its main door (or the warp's number if given)". The jump
    # is the Death Link's: the return point holds the door's arrival point
    # (teleport.py, from the game's own doors) and the map's number is the
    # target's, not the one the player is on. Same cautions: armed only while
    # the player walks, out of battles and Terror Time, put down if not taken.

    def teleport_to(self, text):
        """Ask for a jump; the lines to show."""
        try:
            got = teleport.parse(text)
        except Exception as error:
            return [f"/tp: the list of places cannot be read "
                    f"({game.describe(error)})"]
        if isinstance(got, list):
            return got
        if self.rpc is None or self.story is None or self.slot_number is None:
            return ["/tp: connect to the room and load your save first"]
        if getattr(self, "tp_step", None) == 0:
            return ["/tp: the last one is leaving, wait a second"]
        area, _number, at, label = got
        if area not in self.death_maps():
            return [f"/tp: the installed mod cannot go to {label}"]
        self.tp_want = (area, at, label)
        self.tp_asked_at = time.monotonic()
        return [f"/tp: {label} - walk a few steps in the game and you leave"]

    def run_teleport(self):
        """Once a tick: arm the jump asked for, then see it taken."""
        want = getattr(self, "tp_want", None)
        step = getattr(self, "tp_step", None)
        if self.story is not None and self.may_write() \
                and getattr(self, "tp_swept", None) is not self.story:
            # once a save: a jump left armed by a client closed right then
            self.tp_swept = self.story
            self.drop_stray_death()
        if (want is None and step is None) or self.story is None:
            return
        maps = self.death_maps()
        flag, index_flags = self._death_flags
        quiet = getattr(self, "_quiet_flag", None)
        now = time.monotonic()
        try:
            if step == 0:                         # armed
                if not self.story.flag(flag):
                    self.tp_step, self.tp_left_at = 1, now
                    journal.note(f"/tp taken in {self.map_said()}: to "
                                 f"{self.tp_to[2]}")
                elif now - self.tp_at > DEATH_TAKE \
                        or not self.player_walking(now):
                    self.story.set_flag(flag, False)
                    if quiet is not None:
                        self.story.set_flag(quiet, False)
                    self.tp_want, self.tp_step = self.tp_to, None
                    self.walk_since = None
                return
            if step == 1:                         # taken: the arrival
                here = self.current_map()
                if here == self.tp_to[0] and now - self.tp_left_at > 1:
                    debug(f"   /tp: arrived, {self.tp_to[2]}")
                elif now - self.tp_left_at <= TP_ARRIVE:
                    return
                else:
                    print(f"   /tp: {self.tp_to[2]} not reached")
                    journal.note(f"/tp: {self.tp_to[2]} not reached, still in "
                                 f"{here}")
                # an older mod does not put it out itself
                if quiet is not None:
                    self.story.set_flag(quiet, False)
                self.tp_step = None
                return
            if now - self.tp_asked_at > TP_WAIT:
                self.tp_want = None
                print("   /tp given up: no walking seen (a menu, a cutscene, "
                      "a battle or Terror Time?). Type it again.")
                return
            if not self.may_write() or not self.player_walking(now) \
                    or any(getattr(self, k, None) is not None for k in
                           ("death_step", "notice_step", "trap_step")):
                return
            spec = self.death_spec()
            if (spec and self.ally_hp(spec)) or self.story.flag(PULSE_FLAG) \
                    or getattr(self, "terror_since", None) is not None:
                return
            area, at, _label = want
            self.rpc.write(self.player_block() + RETURN_POINT,
                           zlib.crc32(area.encode()).to_bytes(4, "little")
                           + struct.pack("<4f", *at))
            number = maps.index(area) + 1
            for bit, index in enumerate(index_flags):
                self.story.set_flag(index, bool(number >> bit & 1))
            if quiet is not None:
                self.story.set_flag(quiet, True)
            self.tp_to, self.tp_want = want, None
            self.tp_step, self.tp_at = 0, now
            self.story.set_flag(flag, True)
        except Exception as error:
            print(f"  /tp failed: {game.describe(error)}")
            self.tp_want = self.tp_step = None

    # -- /story (2026-12-20) -------------------------------------------------
    #
    # ANT: "a debug command that moves us on one step of the story, or sets
    # us at a given point of it, in case we are stuck". storyskip.py reads
    # the steps; the game plays them (make_story_skip.py): the skip flag on,
    # the player sent to the bedroom, where the step's twin runs it.

    def story_command(self, text):
        """/story's answer; the lines to show."""
        try:
            got = storyskip.parse(text)
        except Exception as error:
            return [f"/story: the story's steps cannot be read "
                    f"({game.describe(error)})"]
        if isinstance(got, list):
            return got
        if self.rpc is None or self.story is None or self.slot_number is None:
            return ["/story: connect to the room and load your save first"]
        try:
            chapter = self.story.native_chapter()
            phase = self.story.phase()
            wait = storyskip.waiting(chapter, self.story.flag)
        except Exception as error:
            return [f"/story: the save cannot be read "
                    f"({game.describe(error)})"]
        if got == "status":
            out = [f"/story: chapter {chapter}, phase {phase}"]
            out += ["  waiting: " + storyskip.line(s) for s in wait] or [
                "  no step waiting (a scene playing, or the chapter's end: "
                "go through a door)"]
            if getattr(self, "story_goal", None):
                out.append(f"  moving on to: {self.story_goal}")
            return out
        if not storyskip.steps(chapter):
            return [f"/story: chapter {chapter} has no step to play"]
        if got == "skip":
            if not wait:
                return ["/story: no step waiting right now (a scene playing, "
                        "or the chapter's end: go through a door first)"]
            self.story_goal = "skip"
        else:
            want_chapter, number = got
            here = storyskip.done(want_chapter, number, self.story.flag)
            if want_chapter < chapter or (want_chapter == chapter and here):
                return [f"/story: chapter {want_chapter}, step {number} is "
                        "behind you - the story does not go back"]
            if want_chapter == chapter and number in [s["step"]
                                                      for s in wait]:
                return [f"/story: chapter {want_chapter}, step {number} is "
                        "already the next one"]
            self.story_goal = got
        self.story_run, self.story_said = None, None
        return ["/story: every step plays as in the game (its scenes, "
                "checks and the items it asks for); it ignores the logic. "
                "Save first."]

    def run_story(self):
        """Once a tick: arm the next step towards the goal, see it played."""
        if self.story is None or not self.may_write():
            return
        try:
            skip = storyskip.data()["skip_flag"]
        except Exception:
            return
        goal = getattr(self, "story_goal", None)
        run = getattr(self, "story_run", None)
        if goal is None and run is None:
            if getattr(self, "story_swept", None) is not self.story:
                # once a save: a skip left on by a client closed right then
                self.story_swept = self.story
                try:
                    if self.story.flag(skip):
                        self.story.set_flag(skip, False)
                        journal.note("story skip flag on without a /story: "
                                     "turned off")
                except Exception:
                    pass
            return
        now = time.monotonic()
        try:
            chapter = self.story.native_chapter()
            flag = self.story.flag
            if run is not None:
                played = [s for s in run["steps"] if flag(s["done"])]
                if played or chapter != run["chapter"]:
                    # the game's own trigger may have played it first
                    self.story.set_flag(skip, False)
                    for s in played:
                        print(f"<- /story: chapter {run['chapter']} "
                              + storyskip.line(s) + " played")
                    journal.note(f"/story: chapter {run['chapter']} steps "
                                 f"{[s['step'] for s in played]} played")
                    self.story_run = None
                    if goal == "skip":
                        self.story_goal = None
                    return
                there = self.current_map() == run["room"]
                if there and run.get("in_room") is None:
                    run["in_room"] = now
                # back in the player's hands in the bedroom, nothing played:
                # its item gate said no, or its condition (night, the other
                # character...) does not hold. A scene playing stops the
                # walking, so a long one is not taken for a refusal.
                late = run.get("in_room") is not None \
                    and now - run["in_room"] > STORY_START \
                    and self.player_walking(now)
                if late or now - run["at"] > STORY_GIVE_UP:
                    self.story.set_flag(skip, False)
                    print("!! /story: the step did not play. It may ask for "
                          "an item you do not have yet, a time of day, or "
                          "the other character; /story shows what waits.")
                    journal.note(f"/story: chapter {run['chapter']} steps "
                                 f"{[s['step'] for s in run['steps']]} did "
                                 "not play")
                    self.story_run = self.story_goal = None
                return
            wait = storyskip.waiting(chapter, flag)
            if isinstance(goal, tuple):
                want_chapter, number = goal
                if chapter > want_chapter or storyskip.done(
                        want_chapter, number, flag) and chapter == want_chapter:
                    print(f"<- /story: past chapter {want_chapter}, step "
                          f"{number}")
                    self.story_goal = None
                    return
                if chapter == want_chapter and number in [
                        s["step"] for s in wait]:
                    print(f"<- /story: chapter {want_chapter}, step {number} "
                          "is next: " + storyskip.line(
                              [s for s in wait if s["step"] == number][0]))
                    self.story_goal = None
                    return
            if not wait:
                if getattr(self, "story_said", None) != chapter:
                    self.story_said = chapter
                    print("   /story: no step waiting - the chapter's end or a "
                          "scene: go through a door and it carries on")
                return
            if getattr(self, "tp_step", None) is not None \
                    or getattr(self, "tp_want", None) is not None:
                return
            # the step's own map (its twin waits there), else the bedroom
            room = next((s["map"] for s in wait if s.get("map")), None) \
                or storyskip.data()["bedrooms"].get(
                    getattr(self, "character", "nate"), "t101i02")
            said = self.teleport_to(room)
            if not said[0].startswith("/tp: ") or "walk a few" not in said[0]:
                print(f"!! /story: {said[0]}")
                self.story_goal = None
                return
            self.story.set_flag(skip, True)
            self.story_run = {"chapter": chapter, "steps": wait, "at": now,
                              "room": room}
            print(f"   /story: chapter {chapter}, next "
                  + "; ".join(storyskip.line(s) for s in wait[:3])
                  + " - walk a few steps and it plays as you arrive")
        except Exception as error:
            print(f"  /story failed: {game.describe(error)}")
            self.story_goal = self.story_run = None

    # -- Item notices (2026-11-28) ------------------------------------------
    #
    # ANT: "we get no notification that we received an item from another
    # player (or from ourselves) ... make a bubble that says what we got,
    # better still with the name ... in the right colour for its importance
    # in the archipelago". The road is the Death Link's: the
    # mod's system text carries a reserved message, ap_notice (a placeholder
    # right after "You lost..." in the string table, which the game keeps in
    # memory); the client writes the text over it, turns the notice flag on and
    # greys the buttons; the hook in prog_common shows the bubble (AP_Notice)
    # and clears the flag. The game's text takes <C"RRGGBB">...</C> (its own
    # status lines use it) and "\n" as two characters for a new line.

    def notify(self, kind, other, item, flags):
        """Queue one item for a bubble: kind "found", "from" or "sent"."""
        if not getattr(self, "item_notifications", True):
            return
        self.notices = getattr(self, "notices", [])
        if len(self.notices) < NOTICE_QUEUE:
            now = time.monotonic()
            if not self.notices:
                self.notice_first_at = now
            self.notice_added_at = now
            self.notices.append((kind, other, item, flags or 0))

    def notice_slot(self):
        """Address of ap_notice's text in memory, or None (old mod)."""
        at = getattr(self, "_notice_at", None)
        if at:
            try:
                if self.rpc.read(at - len(NOTICE_ANCHOR),
                                 len(NOTICE_ANCHOR)) == NOTICE_ANCHOR:
                    return at
            except Exception:
                pass
        self._notice_at = None
        for base in range(0x08000000, 0x10000000, 0x8000):
            try:
                block = self.rpc.read(base, 0x8000 + 64)
            except Exception:
                continue
            i = block.find(NOTICE_ANCHOR) if block else -1
            if i != -1 and i < 0x8000:
                at = base + i + len(NOTICE_ANCHOR)
                if self.rpc.read(at, 5) == b"<O34>":
                    # Its room: up to the 0xFF padding that follows the
                    # string table (the last string), whatever the client
                    # wrote there before - 256 bytes in a mod from before
                    # 2026-11-28 evening, 512 since.
                    tail = self.rpc.read(at, NOTICE_BYTES + 16)
                    room = tail.find(b"\xff")
                    room = NOTICE_BYTES if room == -1 else min(room,
                                                               NOTICE_BYTES)
                    if room < 64:
                        return None
                    self._notice_room = room
                    self._notice_at = at
                    return at
        return None

    def show_notice(self):
        """Put the queued items on screen; True once a bubble has closed.

        Like suffer_death, and never at the same time: arm (text, flag, #17
        on) and wait for the hook to take the flag. #17 then STAYS on while
        the bubble is open (the busy flag the hook raises around
        CreateSpeech) and goes off only once the player has closed it -
        put back with the bubble still up, it left the NPCs deaf until the
        zone changed (ANT, 2026-11-28). If the hook did not run while #17
        was on, #17 goes off after a second (the engine may recompute the
        buttons on that edge instead) and the bubble is waited for the same.
        Items queued together - a purchase of several - share one bubble.
        """
        queue = getattr(self, "notices", None)
        self.death_maps()
        flag = getattr(self, "_notice_flag", None)
        busy = getattr(self, "_notice_busy", None)
        step = getattr(self, "notice_step", None)
        if step is None and (
                not queue or flag is None or busy is None
                or self.story is None or not self.may_write()
                or self.death_pending
                or getattr(self, "death_step", None) is not None
                or getattr(self, "tp_step", None) is not None
                or getattr(self, "trap_step", None) is not None):
            return False
        now = time.monotonic()
        try:
            if step is None:
                if now - getattr(self, "notice_done_at", 0) < NOTICE_GAP:
                    return False
                # Let a burst gather first (a purchase of several, granted
                # one a tick): the queue quiet for NOTICE_GATHER, and nothing
                # left to hand over - for NOTICE_WAIT at most.
                if now - getattr(self, "notice_first_at", 0) < NOTICE_WAIT \
                        and (now - getattr(self, "notice_added_at", 0)
                             < NOTICE_GATHER or getattr(self, "pending", None)):
                    return False
                spec = self.death_spec()
                if spec and self.ally_hp(spec):
                    return False                  # a battle: after it
                if self.story.flag(PULSE_FLAG):
                    return False                  # an event is running
                # Only once the player WALKS: then no menu, shop or talk is
                # open. Offered inside a shop menu the bubble came on the
                # wrong edge of #17, or not at all, and the NPCs went deaf
                # (ANT, 2026-11-28, Test21 and Test22).
                if not self.player_walking(now):
                    return False
                at = self.notice_slot()
                if at is None:
                    if not getattr(self, "notice_missing_said", False):
                        self.notice_missing_said = True
                        print("   item bubbles: ap_notice message not found "
                              "(a mod from before the bubbles?)")
                    self.notices = []
                    return False
                self.notice_at_text = at
                self.write_notice(queue)
                self.story.set_flag(busy, False)
                self.story.set_flag(flag, True)
                # 2026-12-01 (ANT: "the bubbles only come where I can take my
                # bicycle: ten minutes in the Abandoned Tunnel, the bubbles
                # once out"): #17 reached the hook through the BICYCLE
                # button's CycleBtn_Reset only. The hook now also runs in
                # WatchUpdateAura, which the game calls on its own in the
                # field, dungeons too: the flag alone first, #17 only if it
                # is not taken within PASSIVE_TAKE.
                self.notice_step = 1
                self.notice_at = self.notice_armed = now
                self.notice_pulse = False
                if getattr(self, "notice_force_pulse", False) \
                        or PASSIVE_TAKE <= 0:
                    # taken there last time but nothing shown: the old way
                    self.notice_force_pulse = False
                    self.pulse_on()
                    self.notice_pulse = True
                return False
            if step == 1:                         # armed, not taken yet
                if self.story.flag(flag) and not self.notice_pulse:
                    if now - self.notice_armed > PASSIVE_TAKE:
                        self.pulse_on()
                        self.notice_pulse = True
                        self.notice_armed = now
                    return False
                if self.story.flag(flag):
                    # Not shown yet, so the text can still grow. The game may
                    # take it between the check and the write, so the larger
                    # count only stands if the flag is STILL up after the
                    # write - a lost item is worse than one shown twice (ANT,
                    # 2026-11-28: the Special Ring bought second never came).
                    if len(queue) > self.notice_count:
                        before = self.notice_count
                        self.write_notice(queue)
                        if not self.story.flag(flag):
                            self.notice_count = before
                    if now - self.notice_armed > NOTICE_TAKE:
                        # Not taken: the engine did not recompute the buttons
                        # (a menu after all). Put it all down; next time the
                        # player walks.
                        self.story.set_flag(flag, False)
                        self.pulse_off()
                        self.notice_step, self.notice_done_at = None, now
                        self.walk_since = None
                    return False
                # Taken: keep the buttons greyed for as long as it is open.
                self.notice_edge = ("rising edge of #17" if self.notice_pulse
                                    else "game's own update")
                self.notice_step, self.notice_at = 3, now
                # The hook raises 'open' in the same breath as it takes the
                # flag; already down means CreateSpeech came straight back -
                # nothing was shown (a menu in the way). Those items stay
                # queued for the next try.
                if not self.story.flag(busy):
                    self.pulse_off()
                    self.notice_step = None
                    self.notice_done_at = now + NOTICE_RETRY
                    self.notice_force_pulse = not self.notice_pulse
                    journal.note(f"bubble taken on the {self.notice_edge} "
                                 f"in {self.map_said()} but not shown: "
                                 f"tried again")
                    if not getattr(self, "notice_refused_said", False):
                        self.notice_refused_said = True
                        debug("   bubble not shown by the game (a menu?): "
                              "trying again")
                return False
            # 3: open; wait for the player to close it. A bubble open for ten
            # minutes is someone away, not a hang - but a warp can kill it
            # without the hook's last line, so give up then.
            if self.story.flag(busy) and now - self.notice_at < 600:
                return False
            self.pulse_off()
            self.story.set_flag(busy, False)
            del queue[:getattr(self, "notice_count", 1)]
            self.notice_step, self.notice_done_at = None, now
            # 2026-12-01: every bubble, where and how it came (ANT: "only
            # once out of the tunnel")
            journal.note(f"bubble shown in {self.map_said()}, taken on the "
                         f"{self.notice_edge}")
            if getattr(self, "notice_edge_said", None) != self.notice_edge:
                self.notice_edge_said = self.notice_edge
                debug(f"   bubble taken on the {self.notice_edge}")
            return True
        except Exception as error:
            debug(f"  bubble not shown: {error}")
            self.notice_step = None
            try:
                self.pulse_off()
            except Exception:
                pass
            return False

    # 2026-11-30 (ANT, Test44): "when I left the battle I was still in that
    # in-between of Terror Time ... and these remarks hold for the check
    # notifications too". "Moved in the last 1.5 s" was fooled by the jump of
    # the position when a battle ends: the bubble of the check the battle had
    # just filled was armed during the result screens, and greyed the buttons
    # (#17) in the middle of them. Bubbles, traps and befriends now all wait
    # for the player to WALK: a small step at every poll for WALK_STEADY s.
    # The result screens do not move, and the jump back onto the map is one
    # step, not a walk.

    def track_walk(self, now):
        """Read the position (once a tick): since when has the player been
        walking, step after step? Called at every tick, so the time adds up
        whatever is waiting."""
        if now - getattr(self, "walk_read_at", -1.0) < 0.05:
            return
        self.walk_read_at = now
        try:
            here = struct.unpack("<3f", self.live_position()[:12])
        except Exception:
            self.walk_since = None
            return
        last = getattr(self, "walk_last_pos", None)
        dt = now - getattr(self, "walk_last_at", now)
        self.walk_last_pos, self.walk_last_at = here, now
        # 2026-12-01 (ANT, the Abandoned Tunnel): running there covers 50-75
        # units between two reads 0.3 s apart, and a fixed limit of
        # WARP_JUMP (60) took every other step for a warp - never 0.8 s of
        # walking, so no bubble until he was out. A step's limit now grows
        # with the time since the last read; a warp is still far beyond it.
        limit = min(WALK_STEP_MAX, max(WARP_JUMP, WALK_SPEED_MAX * dt))
        if last is None or not all(abs(v) < 20000 for v in here) \
                or not 0.05 < math.dist(last, here) < limit:
            self.walk_since = None
            return
        if getattr(self, "walk_since", None) is None:
            self.walk_since = now
        self.notice_moved_at = now

    def player_walking(self, now):
        """Has the player been walking for WALK_STEADY seconds?"""
        self.track_walk(now)
        since = getattr(self, "walk_since", None)
        return since is not None and now - since >= WALK_STEADY

    def write_notice(self, queue):
        """Write the bubble for the head of the queue over ap_notice."""
        room = getattr(self, "_notice_room", 256)
        text, self.notice_count = notice_pack(queue, room)
        raw = text.encode("ascii", "replace")[:room - 1]
        self.rpc.write(self.notice_at_text, raw + b"\0" * (room - len(raw)))

    # -- Traps (2026-11-28) -------------------------------------------------
    #
    # ANT: "so we will add the traps Terror Time Trap (from chapter 4) [and]
    # Change Time Trap (from the same chapter)". Received like any
    # item, but nothing goes in the bag: the trap waits in a queue kept on
    # disk (a restart must not lose it - the server will not send it twice)
    # until the game can take it, then the mod's AP_Trap plays it, armed the
    # Death Link's way. The game can take it once night is open (chapter 4
    # finished: before that chapter 4 plays its own night and its own Terror
    # Time tutorial), when the player walks (no menu, battle or event), and
    # for Terror Time only on a map that has one.

    def trap_ready(self, kind, now):
        if self.story is None or not self.may_write():
            return False
        if now < getattr(self, "trap_retry_at", 0):
            return False
        if self.death_pending or getattr(self, "death_step", None) is not None \
                or getattr(self, "tp_step", None) is not None \
                or getattr(self, "notice_step", None) is not None \
                or getattr(self, "notices", None):
            return False              # its bubble first, then the trap
        if now - getattr(self, "notice_done_at", 0) < NOTICE_GAP:
            return False
        try:
            if not self.story.night():
                return False
            spec = self.death_spec()
            if spec and self.ally_hp(spec):
                return False
            if self.story.flag(PULSE_FLAG):
                return False
            if getattr(self, "terror_since", None) is not None:
                return False              # a Terror Time is running
            if kind == "terror" and self.current_map() not in \
                    getattr(self, "_terror_maps", set()):
                return False
            # 2026-12-05: not where the game never changes the time (the
            # school's classrooms, the museum, the dungeons...): it waits
            time_maps = getattr(self, "_time_maps", None)
            if kind == "time" and time_maps is not None \
                    and self.current_map() not in time_maps:
                return False
        except Exception:
            return False
        return self.player_walking(now)

    def sample_trap_spot(self, kind):
        """While a Terror Time Trap waits: where the player stands, read
        between frames (see fix_terror_start)."""
        if kind != "terror":
            return
        try:
            self.trap_spot = self.live_position()
        except Exception:
            pass

    def run_trap(self):
        """Play the trap at the head of the queue. True once one has run.

        Arm (which trap, the flag, #17 on), let the buttons be recomputed
        (#17 off), and check that the hook took the flag. Not taken - Terror
        Time already running, or a menu after all - it is put down and tried
        again TRAP_RETRY later: a trap is never dropped, only put off.
        """
        queue = getattr(self, "trap_queue", None)
        step = getattr(self, "trap_step", None)
        self.death_maps()
        flag, kind_flag = getattr(self, "_trap_flags", (None, None))
        # 2026-11-29: ANT saw "day and Terror Time at once" in chapter 2 with
        # the client's trap still queued, never armed. Only the trap flag
        # makes the hook play one; if it is ever on without the client having
        # asked, put it out before the game takes it, and say so.
        if step is None and flag is not None and self.story is not None:
            try:
                if self.story.flag(flag):
                    self.story.set_flag(flag, False)
                    debug("  WARNING trap flag on without the client asking: "
                          "turned off")
                    journal.note("trap flag on without being asked: turned off")
            except Exception:
                pass
        if not queue and step is None:
            return False
        if flag is None or kind_flag is None:
            if not getattr(self, "trap_missing_said", False):
                self.trap_missing_said = True
                print("   traps: a mod from before the traps, reinstall the .apyw1")
            return False
        now = time.monotonic()
        kind = self.trap_kind.get(int(queue[0])) if queue else None
        try:
            if step is None:
                if not self.trap_ready(kind, now):
                    return False
                self.story.set_flag(kind_flag, kind == "terror")
                self.story.set_flag(flag, True)
                # the flag alone first (WatchUpdateAura), #17 if not taken
                self.trap_step, self.trap_at = 0, now
                try:
                    self.trap_map = self.current_map()
                except Exception:
                    self.trap_map = None
                self.sample_trap_spot(kind)
                if PASSIVE_TAKE <= 0:
                    self.pulse_on()
                    self.trap_step = 1
                return False
            if step in (0, 1, 2):
                # 2026-12-04: AP_Trap starts Terror Time on whatever map the
                # player is on when the game takes it - through a door before
                # that, it would start in a house. Map changed: put it down.
                if self.story.flag(flag) and kind == "terror" \
                        and getattr(self, "trap_map", None) is not None \
                        and self.current_map() != self.trap_map:
                    self.story.set_flag(flag, False)
                    self.story.set_flag(kind_flag, False)
                    self.trap_step = None
                    self.trap_retry_at = now + TRAP_RETRY
                    debug("   trap put down: the map changed before the game "
                          "took it")
                    return False
                if self.story.flag(flag):
                    self.sample_trap_spot(kind)
            if step == 0:
                if self.story.flag(flag):
                    if now - self.trap_at > PASSIVE_TAKE:
                        self.pulse_on()
                        self.trap_step, self.trap_at = 1, now
                    return False
                self.trap_step = 2               # taken: say it below
                step = 2
            if step == 1 and now - self.trap_at > 0.6:
                self.pulse_off()
                self.trap_step, self.trap_at = 2, now
                return False
            if step == 2:
                if not self.story.flag(flag):
                    self.trap_step = None
                    self.story.set_flag(kind_flag, False)
                    label = TRAP_LABELS.get(kind, kind)
                    if kind == "terror":
                        # held from now, even if a poll misses the intro map
                        self.terror_since, self.terror_seen = now, False
                        self.terror_spot = (getattr(self, "trap_map", None),
                                            getattr(self, "trap_spot", None))
                    self.trap_spot = None
                    self.trap_retry_at = now + TRAP_GAP
                    queue.pop(0)
                    self.save_traps()
                    print(f"-> trap played: {label} ({len(queue)} waiting)")
                    journal.note(f"trap played: {label}")
                    return True
                if now - self.trap_at > 3.0:
                    self.story.set_flag(flag, False)
                    self.story.set_flag(kind_flag, False)
                    self.trap_step = None
                    self.trap_retry_at = now + TRAP_RETRY
                    debug("   trap not taken by the game (Terror Time running,"
                          " a menu?): trying again later")
            return False
        except Exception as error:
            debug(f"  trap not played: {error}")
            self.trap_step = None
            try:
                self.pulse_off()
            except Exception:
                pass
            return False

    # -- All Befriending Possibilities (2026-11-30, 2026-12-01) ---------------
    #
    # ANT: "not the three Yo-kai in the same screen but the three one by one",
    # then "the way battles give them: the animation, and being able to refuse
    # the friendship". All of it happens in the game now (befriend.py): the
    # code patch keeps every Yo-kai that wanted to befriend, and the mod's
    # AddMember menu plays the battle's own scene for each, one after the
    # other, before the field comes back. The client only says so in the
    # journal.

    def watch_befriends(self):
        """Note each battle's extra Yo-kai in the journal."""
        if not getattr(self, "befriend_all", False):
            return
        try:
            raw = self.rpc.read(befriend.BUFFER, befriend.BUFFER_SIZE)
        except Exception:
            return
        got = befriend.extras(raw)
        last = getattr(self, "befriend_seq", None)
        if got is None:
            if last is None:
                self.befriend_seq = 0      # no battle yet since the game began
            return
        seq, _result, extra = got
        if last is None or seq == last:
            self.befriend_seq = seq        # a battle from before this client
            return
        self.befriend_seq = seq
        if not extra:
            return
        names = self.befriend_names()
        said = ", ".join(f"{names.get(y, hex(y))} (lv {lv})"
                         for y, lv, _s in extra)
        print(f"-> also wanted to be friends: {said}")
        journal.note(f"befriend: also wanted {said}")

    def poptracker_override(self, data):
        """Take back the PopTracker override an earlier client wrote.

        2026-12-02: the client used to write the seed's Yo-kai names into
        PopTracker's user-override folder; PopTracker took the script and
        not the locations, so the names never showed and nothing greyed
        (ANT). Each player now gets a whole pack of their own at generation
        (..._PopTracker.zip), and the client only removes its old pair -
        which would otherwise sit over the plain pack. Never fatal."""
        try:
            import poptracker_names
            _done, changed = poptracker_names.apply(False, {}, {})
        except Exception:
            return
        if changed:
            print("  PopTracker: the old Yo-kai names override was removed - "
                  "use this seed's own pack (..._PopTracker.zip)")

    def spots_report(self, names=None, yokai=""):
        """/spots (ANT, 2026-12-01): the Yo-kai spots of the map the player
        is on, the Medallium check each one's Yo-kai holds in this seed, and
        whether it is done. `names`: location id -> name, when the room's
        data package is at hand. `yokai` (ANT, 2026-12-25: "/spots Dulluma
        gives only Dulluma's spots"): that Yo-kai's spots on every map."""
        spots = getattr(self, "yokai_spots", None) or {}
        if not spots:
            return ["no Yo-kai spots in this seed (Medallium Sanity off, or a "
                    "seed from before them)"]
        if yokai.strip():
            return self.spots_of(spots, names, yokai.strip())
        here = self.map_said()
        rows = spots.get(here)
        if not rows:
            return [f"no Yo-kai spot on this map ({here})"]
        out = [f"Yo-kai spots here ({here}):"]
        for name, loc in rows:
            loc = int(loc or 0)
            if not loc:
                out.append(f"  {name}: holds no check")
                continue
            who = (names(loc) if names else None) or self.location_name(loc)
            mark = "done" if loc in getattr(self, "checked", ()) else "TO DO"
            out.append(f"  {name}: {who} - {mark}")
        return out

    def spots_of(self, spots, names, yokai):
        """/spots <Yo-kai>: the spots, on every map, whose Medallium check is
        that Yo-kai's ("Medallium - Dulluma"), case and accents aside; an
        exact name first, else every name that contains what was typed."""
        import unicodedata

        def plain(text):
            text = unicodedata.normalize("NFKD", text or "")
            return "".join(c for c in text if not unicodedata.combining(c)) \
                .casefold().replace("’", "'").strip()

        want = plain(yokai)
        found = {}                      # Yo-kai name -> [(map, spot, loc)]
        for area, rows in spots.items():
            for spot, loc in rows:
                loc = int(loc or 0)
                if not loc:
                    continue
                who = (names(loc) if names else None) \
                    or self.location_name(loc) or ""
                short = who.split(" - ", 1)[-1]
                found.setdefault(short, []).append((area, spot, loc))
        exact = [n for n in found if plain(n) == want]
        hits = exact or sorted(n for n in found if want in plain(n))
        if not hits:
            return [f"no Yo-kai spot holds {yokai} in this seed (it may only "
                    f"be met another way: a gift, an evolution, a fusion...)"]
        out = []
        for who in hits:
            rows = found[who]
            done = any(loc in getattr(self, "checked", ()) for *_r, loc in rows)
            out.append(f"{who}'s spots ({'done' if done else 'TO DO'}):")
            for area, spot, _loc in sorted(
                    rows, key=lambda r: (MAP_NAMES.get(r[0], r[0]), r[1])):
                out.append(f"  {MAP_NAMES.get(area, area)}: {spot}")
        return out

    def map_said(self):
        try:
            return self.current_map() or "?"
        except Exception:
            return "?"

    def note_field_poll(self):
        """2026-12-01, diagnostic: on each map change, the field poll's
        counters for the map just left (fieldpoll.COUNTERS) in the journal
        - which way the hook was reached there, or where it stopped."""
        try:
            here = self.current_map()
        except Exception:
            return
        if here == getattr(self, "poll_map", None):
            return
        try:
            now = fieldpoll.counters(self.rpc.read(fieldpoll.COUNTERS, 24))
        except Exception:
            return
        last = getattr(self, "poll_counts", None)
        left = getattr(self, "poll_map", None)
        self.poll_map, self.poll_counts = here, now
        if last is None or left is None:
            return
        delta = {k: (v - last[k]) & 0xFFFFFFFF for k, v in now.items()
                 if not k.startswith("plus")}
        journal.note(f"field poll in {left}: " + ", ".join(
            f"{k} {v}" for k, v in delta.items())
            + f" (menu +0x174 {now['plus174']:#x}, "
              f"+0x1DC {now['plus1dc']:#x})")

    def watch_script_heap(self):
        """2026-12-05, measuring prog_common's real limit: the free space of
        the heap the scripts live in (scriptheap.py), its lowest per map in
        the journal when the map is left, and a warning under HEAP_LOW."""
        if self.ticks % 10:
            return
        try:
            got = scriptheap.free_space(self.rpc)
            here = self.current_map() or "?"
        except Exception:
            return
        if got is None:
            if not getattr(self, "heap_missing_said", False):
                self.heap_missing_said = True
                journal.note("script heap not where it was measured: "
                             "not watched")
            return
        free, largest, blocks = got
        at = getattr(self, "heap_map", None)
        if at is not None and at != here:
            low = self.heap_low
            journal.note(f"script heap in {at}: lowest free {low[0] // 1024}"
                         f" KB, largest run {low[1] // 1024} KB, "
                         f"{low[2]} blocks")
            self.heap_low = None
        self.heap_map = here
        if getattr(self, "heap_low", None) is None or free < self.heap_low[0]:
            self.heap_low = (free, largest, blocks)
        least = getattr(self, "heap_least", None)
        if least is None or largest < least:
            self.heap_least = largest
            if largest < HEAP_LOW:
                debug(f"  WARNING script heap: only {largest // 1024} KB "
                      f"in one piece in {here}")
                journal.note(f"script heap LOW in {here}: largest run "
                             f"{largest // 1024} KB")

    def befriend_names(self):
        if getattr(self, "_befriend_names", None) is None:
            self._befriend_names = befriend.names()
        return self._befriend_names

    # -- Infinite Stamina (2026-11-29) ---------------------------------------

    def stamina_address(self):
        """Where the stamina is, checked against its signature, or None."""
        at = getattr(self, "_stamina_at", None)
        if at is not None:
            try:
                if self.rpc.read(at + STAMINA_KEEP_AT, len(STAMINA_KEEP)) \
                        == STAMINA_KEEP:
                    return at
            except Exception:
                pass
            self._stamina_at = None
        now = time.monotonic()
        if now - getattr(self, "_stamina_looked", -1e9) < STAMINA_SEARCH:
            return None
        self._stamina_looked = now
        low, high = STAMINA_HEAP
        for base in range(low, high, 0x10000):
            try:
                raw = self.rpc.read(base, 0x10000 + 64)
            except Exception:
                continue
            i = raw.find(STAMINA_SIGNATURE)
            while i != -1 and i % 4:
                i = raw.find(STAMINA_SIGNATURE, i + 1)
            if i != -1 and i < 0x10000 and i >= STAMINA_AFTER:
                self._stamina_at = base + i - STAMINA_AFTER
                if not getattr(self, "stamina_said", False):
                    self.stamina_said = True
                    debug(f"   infinite stamina: gauge at "
                          f"{self._stamina_at:#010x}")
                return self._stamina_at
        return None

    def keep_stamina(self):
        """Infinite Stamina: the running gauge back to full whenever it has
        gone down. Only a value 0..1 is touched, at a place that still shows
        the signature, so a wrong find writes nothing."""
        if not getattr(self, "infinite_stamina", False):
            return
        try:
            at = self.stamina_address()
            if at is None:
                return
            value = struct.unpack("<f", self.rpc.read(at, 4))[0]
            if 0.0 <= value < 1.0:
                self.rpc.write(at, struct.pack("<f", 1.0))
                if not getattr(self, "stamina_wrote_said", False):
                    self.stamina_wrote_said = True
                    debug(f"   stamina set back to 1.0 (it was at "
                          f"{value:.2f})")
        except Exception:
            self._stamina_at = None

    def mirapo_home(self):
        """the Mirapo of the player's own room: Nate's or Katie's"""
        return MIRAPO_KATIE if getattr(self, "character", "nate") == "katie" \
            else MIRAPO_ALWAYS

    def wake_mirapo(self):
        """Mirapo on First Visit: on each new map, if a Mirapo takes you to
        it and its bit is still off, turn the bit on - the Mirapo is then in
        the warp menu, as if woken by talking to it. One byte, read then
        written with that bit only, once per map change."""
        first_visit = getattr(self, "mirapo_first_visit", False)
        try:
            here = self.current_map()
        except Exception:
            return
        if here is None or here == getattr(self, "mirapo_map", None):
            return
        if not self.may_write():
            return
        wake = {}
        if first_visit:
            # the player's own room is awake from the start (ANT,
            # 2026-12-04): checked on every map change, so a reload keeps it
            wake[self.mirapo_home()] = "from the start"
            if here in MIRAPO_BITS:
                wake[MIRAPO_BITS[here]] = "first visit"
        if not wake:
            self.mirapo_map = here
            return
        try:
            if getattr(self, "mirapo_base", None) is None:
                self.mirapo_base = min(
                    c.address for c in inventory.find_containers(self.rpc)) \
                    + MIRAPO_OFFSET
            for bit, why in sorted(wake.items()):
                at = self.mirapo_base + bit // 8
                value = self.rpc.read(at, 1)[0]
                if not value >> (bit % 8) & 1:
                    self.rpc.write(at, bytes([value | 1 << (bit % 8)]))
                    name = next((m for m, b in MIRAPO_BITS.items()
                                 if b == bit), f"row {bit}")
                    debug(f"   Mirapo awake: {name} ({why})")
            self.mirapo_map = here
        except Exception as error:
            self.mirapo_base = None
            debug(f"  Mirapo not woken: {error}")

    def check_exp_code(self):
        """Once per session: is the Experience Rate in the game's code? The
        installer's exefs/code.ips writes it over the formula's 1.0f
        (install.py), which Azahar applies when the game boots."""
        if getattr(self, "exp_checked", False):
            return
        self.exp_checked = True
        want = float(getattr(self, "experience_rate", 1.0) or 1.0)
        try:
            have = struct.unpack("<f", self.rpc.read(EXP_LITERAL, 4))[0]
        except Exception:
            return
        if abs(have - want) > 1e-4:
            print(f"  WARNING the game's EXP is x{have:g}, the seed wants "
                  f"x{want:g}: reinstall the .apyw1 and restart Azahar")
        elif want != 1.0:
            debug(f"   EXP x{want:g} in the game's code")

    def queue_trap(self, ap_item):
        self.trap_queue = getattr(self, "trap_queue", [])
        self.trap_queue.append(int(ap_item))
        self.save_traps()
        kind = self.trap_kind.get(int(ap_item))
        print(f"<- trap received: {TRAP_LABELS.get(kind, kind)} "
              f"({len(self.trap_queue)} waiting)")
        journal.received(TRAP_LABELS.get(kind, str(kind)))
        # Before night is open it cannot go off yet: the bubble says it waits
        # (unreadable chapter: the same, it cannot be played either).
        try:
            later = self.story is None or not self.story.night()
        except Exception:
            later = True
        if later:
            print("   it waits for the end of chapter 4 (night open)")
        self.notify_received(ap_item, wait=later)

    def load_traps(self):
        try:
            with open(STATE, encoding="utf-8") as f:
                return [int(i) for i in
                        json.load(f).get(f"{self.seed}|traps", [])]
        except Exception:
            return []

    def save_traps(self):
        state = {}
        try:
            with open(STATE, encoding="utf-8") as f:
                state = json.load(f)
        except Exception:
            pass
        state[f"{self.seed}|traps"] = list(getattr(self, "trap_queue", []))
        try:
            with open(STATE, "w", encoding="utf-8") as f:
                json.dump(state, f, indent=2)
        except Exception as error:
            debug(f"  cannot write {STATE}: {error}")

    def player_label(self, slot):
        names = getattr(self, "player_names", None) or {}
        return names.get(slot) or f"player {slot}"

    def ap_item_label(self, item, slot=None):
        """An item's Archipelago name, in the receiving slot's game."""
        lookup = getattr(self, "item_names", None)
        try:
            if slot is not None and hasattr(lookup, "lookup_in_slot"):
                return lookup.lookup_in_slot(item, slot)
            if hasattr(lookup, "lookup_in_game"):
                return lookup.lookup_in_game(item)
        except Exception:
            pass
        trap = getattr(self, "trap_kind", {}).get(item)
        if trap:
            return TRAP_LABELS.get(trap, trap)
        in_game = getattr(self, "item_by_ap_id", {}).get(item)
        return game.item_names().get(in_game, f"item {item}")

    def notify_received(self, ap_item, wait=False):
        """A bubble for an item that has just reached the game. `wait`: a
        trap that will only be played later - the bubble says so."""
        if getattr(ap_item, "location", 0) is not None \
                and getattr(ap_item, "location", 0) < 0:
            return                                # start inventory: no news
        sender = getattr(ap_item, "player", None)
        name = self.ap_item_label(int(ap_item), self.slot_number)
        flags = getattr(ap_item, "flags", 0) or 0
        # Our own items show the class of their coin: progression only for
        # what the end of the game needs - the Illusion Blade and the KD Note
        # are progression for the room's logic (a quest wants them) and
        # Special in the game (ANT, 2026-11-28: "in the game these items are
        # marked with a Special Coin").
        goal = getattr(self, "goal_item_ids", None)
        if goal and flags & 1 and int(ap_item) not in goal:
            flags = (flags & ~1) | 2
        tail = TRAP_WAIT if wait else ""
        if sender in (None, self.slot_number):
            self.notify("found" + tail, None, name, flags)
        else:
            self.notify("from" + tail, self.player_label(sender), name, flags)

    def notify_sent(self, item, flags, receiver):
        """A bubble for an item this game found for someone else."""
        self.notify("sent", self.player_label(receiver),
                    self.ap_item_label(item, receiver), flags)

    def keep_classes(self):
        """Set the flags the scripts choose their coin by, from this seed.

        Every script check reads two global flags of its own before handing
        anything over (rewrite_ids.py): P on gives the Five-Star Coin
        (progression), U on the Special Coin (useful), neither the Dancing
        Star. Which is which is only known from the seed, so it is written
        here - the whole bank read once, only the bytes that differ written.
        A save keeps them, and a reload of an older save gets them again.
        """
        if not self.may_write():
            return
        spec = check_class_flags()
        if not spec:
            return
        try:
            if self.story is None:
                self.story = state.locate(
                    self.rpc, inventory.find_containers(self.rpc))
            if self.story is None:
                return
            base = self.story.bits
            top = max(max(v["p"], v["u"]) for v in spec.values()) // 8 + 1
            raw = bytearray(self.rpc.read(base, top))
            want = bytearray(raw)
            code_ids = script_code_ids()
            for code, pair in spec.items():
                kind = self.classes.get(code_ids.get(int(code), int(code)))
                for which, number in (("p", pair["p"]), ("u", pair["u"])):
                    bit = 1 << (number % 8)
                    if kind == which:
                        want[number // 8] |= bit
                    else:
                        want[number // 8] &= ~bit & 0xFF
            for i, (a, b) in enumerate(zip(raw, want)):
                if a != b:
                    self.rpc.write(base + i, bytes([b]))
        except Exception as error:
            debug(f"  check classes not written: {error}")
            return
        if not self.classes_set:
            self.classes_set = True
            code_ids = script_code_ids()
            shown = sum(1 for c in spec
                        if self.classes.get(code_ids.get(int(c), int(c))))
            debug(f"   script checks' coins set ({shown} of "
                  f"{len(spec)} are not filler)")

    def keep_bicycle(self):
        """The bicycle rides with the item, not with the chapter.

        The base game unlocks it in chapter 7, phase 20 (phase_set_c07), by
        setting two global flags: #40, the bicycle button is there, and #39,
        it can be pressed. ANT, 2026-11-27, flipping them one at a time in
        game: #39 off hides the button, #40 off leaves it greyed "as if
        I were inside a building". The mod no longer sets them; this does,
        while a Bicycle (Nate's or Katie's) is in the bag, and clears them
        when none is - which is also what takes the bike from a save made
        past chapter 7 under the old mod.

        Never in chapters 89 and 99: those special sequences switch the
        bicycle off on purpose (they clear #39 themselves).
        """
        if not self.may_write():
            return
        try:
            if self.story is None:
                self.story = state.locate(
                    self.rpc, inventory.find_containers(self.rpc))
            if self.story is None:
                return
            chapter = self.story.native_chapter()
            if not chapter or chapter >= BICYCLE_HANDS_OFF:
                return
            keys = inventory.container_for(
                inventory.find_containers(self.rpc), 12)
            held = any(item in BICYCLE_ITEMS for _s, item, _q in keys.items())
            now = [self.story.flag(n) for n in BICYCLE_FLAGS]
            if all(on == held for on in now):
                return
            for number in BICYCLE_FLAGS:
                self.story.set_flag(number, held)
        except Exception as error:
            debug(f"  bicycle not updated: {error}")
            return
        if held:
            print("<- bicycle usable (Bicycle in the bag)")
            journal.note("bicycle unlocked: the Bicycle is in the bag")
        else:
            debug("   bicycle locked: no Bicycle in the bag")

    def own_item(self, item_id):
        """the player's own copy of an item the game has one of per child
        (the Bicycle: Nate's, Katie's)"""
        if getattr(self, "character", "nate") == "katie":
            return KATIE_ITEMS.get(item_id, item_id)
        return item_id

    def grant(self, item_id, quantity=1):
        """Put an item in the container its category belongs to.

        Key items are unique and never consumed, so granting one the player
        already holds would only create a duplicate. Skipping in that case also
        makes reconnecting idempotent: Archipelago resends every item a slot has
        ever received, and without this check each reconnect added another copy.
        """
        # Katie rides her own bicycle (ANT, 2026-12-15): the item the game
        # gives her is the second of the two
        item_id = self.own_item(item_id)
        containers = inventory.find_containers(self.rpc)
        kind = CATEGORY.get(item_id)
        key_item = kind == "ITEM_IMPORTANT"
        if kind == "ITEM_EQUIPMENT":
            # Its own container, now that a Frost Charm from a Yo-kai drop has
            # shown what an equipment record looks like. Writing one into the
            # stackable container is what made a bracelet equippable to every
            # Yo-kai at once and crashed the game on a ring.
            stride = 20
            target = inventory.equipment_container(containers)
            if target is None:
                # writable() is meant to have caught this already; reaching
                # here would mean writing into a container we cannot name.
                raise RuntimeError("the equipment container cannot be told "
                                   "apart while both stride-20 ones are empty")
        else:
            stride = 12 if key_item else 16
            target = inventory.container_for(containers, stride)
        if key_item:
            self.owed_key_items.add(item_id)
            if any(item == item_id for _slot, item, _q in target.items()):
                return None
        target.add(item_id, quantity)
        return stride

    def restore_missing_key_items(self):
        """Re-grant key items the server gave us that the game no longer has.

        Loading a save from before a check loses the item it produced, because
        Archipelago will not send it again. Key items can be reconciled safely:
        if the server says we own one and the inventory does not have it, it was
        lost to a reload.
        """
        if not self.owed_key_items:
            return
        # Never reconcile what the game itself hands out: on a fresh save the
        # player legitimately does not have those yet, and "restoring" them in a
        # loop every six seconds is what crashed the Whisper cutscene.
        self.owed_key_items -= self.starter_item_ids
        container = inventory.container_for(
            inventory.find_containers(self.rpc), 12)
        present = {item for _slot, item, _q in container.items()}
        names = game.item_names()
        for item_id in sorted(self.owed_key_items - present):
            container.add(item_id, 1)
            debug(f"   restored {names.get(item_id, hex(item_id))} "
                  f"(lost to a reload)")

    def restore_goal_tokens(self):
        """Goal Items lost to a reload (ANT, 2026-12-04: "they should be
        among the progression items"): the bag tops up to the tokens the
        server has given, less those still waiting to be handed over. They
        stack, so it is one quantity word. A token spent in the Crank-a-kai
        comes back too: the goal counts the server's, not the bag's."""
        token = ((getattr(self, "goal", None) or {}).get("items")
                 or {}).get("id")
        if token is None or getattr(self, "inventory_base", None) is None:
            return
        in_game = self.item_by_ap_id.get(int(token))
        if in_game is None:
            return
        waiting = sum(1 for p in self.pending
                      if p is not None and int(p) == int(token))
        owed = len(getattr(self, "goal_items_got", ()) or ()) - waiting
        have = sum(q for item, _n, q in game.read_inventory(
            self.rpc, self.inventory_base) if item == in_game)
        if have < owed:
            self.grant(in_game, owed - have)
            debug(f"   restored {owed - have} {self.goal_token_name()} "
                  f"(lost to a reload)")

    def goal_token_name(self):
        items = (getattr(self, "goal", None) or {}).get("items") or {}
        return items.get("name") or "Goal Item"

    def goal_items_line(self):
        """'Torn Ofuda - Collected: 16/30', or None without Goal Items."""
        items = (getattr(self, "goal", None) or {}).get("items") or {}
        if not items:
            return None
        have = len(getattr(self, "goal_items_got", ()) or ())
        return (f"{items.get('name') or 'Goal Items'} - Collected: "
                f"{have}/{int(items.get('required') or 0)}")

    def location_name(self, ap_location):
        """An Archipelago location id, named the way a player would know it."""
        if ap_location is None:
            return "?"
        game_id = self.game_id_by_location.get(ap_location)
        if game_id is None:
            return f"location {ap_location}"
        return journal.location_names().get(game_id, f"location {game_id}")

    def item_name(self, ap_item):
        """An Archipelago item id, named from the in-game item it maps to."""
        in_game = self.item_by_ap_id.get(ap_item)
        trap = getattr(self, "trap_kind", {}).get(ap_item) \
            if ap_item is not None else None
        if trap:
            return TRAP_LABELS.get(trap, trap)
        if in_game is None:
            return f"item {ap_item}"
        return game.item_names().get(in_game, f"{in_game:#010x}")

    def load_applied(self):
        """How many of this seed's items are already in the game."""
        try:
            with open(STATE, encoding="utf-8") as f:
                return int(json.load(f).get(self.seed, 0))
        except Exception:
            return 0

    def save_applied(self):
        """Remember it, so a restart does not hand everything over again.

        A crash still loses whatever the game had not saved yet, and this makes
        that permanent for consumables — the server will not offer them twice.
        Key items are the ones that could block a run, and those are reconciled
        separately by `restore_missing_key_items`.
        """
        state = {}
        try:
            with open(STATE, encoding="utf-8") as f:
                state = json.load(f)
        except Exception:
            pass
        state[self.seed] = self.applied
        try:
            with open(STATE, "w", encoding="utf-8") as f:
                json.dump(state, f, indent=2)
        except Exception as error:
            debug(f"  cannot write {STATE}: {error}")

    # Randomize Warp (ANT, 2026-12-13): the spoiler is two text files, the
    # whole door graph and the part already walked. What was walked is the
    # map changes the client saw (from map, to map), kept per seed and slot.
    def warp_seen_key(self):
        return f"{getattr(self, 'seed', '?')}|{SLOT}"

    def load_warp_seen(self):
        try:
            with open(WARP_SEEN, encoding="utf-8") as f:
                return {tuple(p) for p in
                        json.load(f).get(self.warp_seen_key(), [])}
        except Exception:
            return set()

    def note_warp(self, name):
        """a map change, remembered when it may be a shuffled door"""
        prev, self._warp_prev = getattr(self, "_warp_prev", None), name
        if not getattr(self, "warp_links", None) or not prev or prev == name:
            return
        if getattr(self, "tp_step", None) is not None \
                and name == self.tp_to[0]:
            return                        # /tp, not a door
        seen = getattr(self, "warp_seen", None)
        if seen is None:
            seen = self.warp_seen = self.load_warp_seen()
        if (prev, name) in seen:
            return
        seen.add((prev, name))
        state = {}
        try:
            with open(WARP_SEEN, encoding="utf-8") as f:
                state = json.load(f)
        except Exception:
            pass
        state[self.warp_seen_key()] = sorted(seen)
        try:
            with open(WARP_SEEN, "w", encoding="utf-8") as f:
                json.dump(state, f, indent=1)
        except Exception as error:
            debug(f"  cannot write {WARP_SEEN}: {error}")

    def warp_spoiler(self, folder):
        """Write the two spoiler files; returns their paths, or a reason"""
        links = getattr(self, "warp_links", None)
        if not links:
            return "this seed does not shuffle its doors (Randomize Warp off)"
        seen = getattr(self, "warp_seen", None)
        if seen is None:
            seen = self.warp_seen = self.load_warp_seen()
        by_pair = {}
        for row in links:
            mx, my = row[0], row[2]
            by_pair[(mx, my)] = by_pair.get((mx, my), 0) + 1
        full, walked = [], []
        for row in sorted(links, key=lambda r: r[4]):
            mx, my, a, b = row[0], row[2], row[4], row[5]
            # where the door leads in the base game (seeds from 2026-12-15)
            base = f"   [base game: {row[6]}]" if len(row) > 6 else ""
            full.append(f"{a}  ->  {b}{base}")
            if (mx, my) in seen:
                # two doors of a map leading to the same map: the client
                # cannot tell which one was taken
                maybe = "  (or another door of this map to it)" \
                    if by_pair[(mx, my)] > 1 else ""
                walked.append(f"{a}  ->  {b}{base}{maybe}")
        os.makedirs(folder, exist_ok=True)
        tag = "".join(c if c.isalnum() else "_" for c in
                      f"{getattr(self, 'seed', 'seed')}_{SLOT}")
        out = []
        for name, lines, head in (
                ("full", full, "Every shuffled door and where it lands"),
                ("explored", walked, "The shuffled doors already walked "
                                     "through")):
            path = os.path.join(folder, f"warps_{tag}_{name}.txt")
            with open(path, "w", encoding="utf-8") as f:
                f.write(f"Yo-kai Watch 1 - Randomize Warp - {head}\n")
                f.write(f"seed {getattr(self, 'seed', '?')}, slot {SLOT}: "
                        f"{len(lines)} of {len(links)} door(s)\n\n")
                f.write("\n".join(lines) + "\n")
            out.append(path)
        return out

    async def watch_map(self):
        """Tell the server which map the player is on, when it changes.

        It goes into Archipelago's data storage rather than down a channel of
        our own, because the tracker is already connected to the room and
        reads it from there — no second connection, and it works just as well
        when the tracker is on another machine.

        Nothing depends on this: it moves the board to the right tab. A
        reading that is late or wrong costs a wrong tab, so it is written
        where it cannot touch anything that matters.
        """
        if self.slot_number is None or self.where is None:
            return
        try:
            name = self.where.poll()
        except Exception:
            return
        if not name:
            return
        self.note_warp(name)
        await self.send({
            "cmd": "Set", "key": f"{self.slot_number}-yw1-map",
            "default": "", "want_reply": False,
            "operations": [{"operation": "replace", "value": name}],
        })
        debug(f"   -> {MAP_NAMES.get(name, name)}")

    async def watch_story(self):
        """Tell the server the chapter, the Watch rank and whether night is on.

        ANT, 2026-11-21: the tracker's chapter, rank and night toggles do not
        follow the game, and keeping three toggles honest by hand while playing
        is exactly the sort of thing that goes wrong quietly.

        Same channel as the map and for the same reasons: data storage, so the
        tracker reads it over the connection it already has. And the same
        safety — nothing depends on it, so a reading that is missing costs a
        toggle the player sets themselves, which is today's behaviour.

        ONE KEY PER VALUE, each holding a plain number, string or boolean.
        The first version sent all three in one key as a JSON object, and ANT
        on 2026-11-21 saw the client announce a chapter change while the
        tracker did not move. The map has worked from the first try and the
        only thing it does differently is carry a scalar, so the object was
        the thing to remove rather than to debug: PopTracker's Archipelago
        binding is only known to hand scalars to Lua.

        Only values that can actually be READ are sent — the Watch rank waits
        on its offset being measured (ap/tools/find_state.py), and until then
        no rank key is written at all, so the tracker's rank stays where the
        player put it.
        """
        if self.slot_number is None:
            return
        try:
            if self.story is None:
                self.story = state.locate(
                    self.rpc, inventory.find_containers(self.rpc))
                if self.story is not None:
                    debug(f"   {self.story}")
            if self.story is None:
                return
            reading = self.story.read()
        except Exception:
            return
        said = self.story_said or {}
        fresh = {name: value for name, value in reading.items()
                 if said.get(name) != value}
        if not fresh:
            return
        self.story_said = dict(reading)
        for name, value in fresh.items():
            await self.send({
                "cmd": "Set", "key": f"{self.slot_number}-yw1-{name}",
                "default": None, "want_reply": False,
                "operations": [{"operation": "replace", "value": value}],
            })
        print("   -> " + ", ".join(f"{k} {v}" for k, v in fresh.items()))

    def writable(self, item_id):
        """Can this item be put where it belongs, right now?

        Equipment can only be written once its container has been identified,
        and the two stride-20 containers cannot be told apart while both are
        empty. On a save that has never held a piece of equipment there is
        nothing to identify it by, so the answer is no and the item waits.

        Once the player picks up any equipment themselves — a Yo-kai drop will
        do — the container has a tag and everything held since can go in.
        """
        kind = CATEGORY.get(item_id)
        if kind in HELD_CATEGORIES:
            return False
        if kind != "ITEM_EQUIPMENT":
            return True
        try:
            containers = inventory.find_containers(self.rpc)
            return inventory.equipment_container(containers) is not None
        except Exception:
            return False

    def hold(self, item_id):
        """Set an equipment item aside instead of writing it into the game.

        Kept on disk per seed so nothing is lost: the server will not offer it
        again, and the player is owed it once the stride-20 layout is known.
        """
        name = game.item_names().get(item_id, f"{item_id:#010x}")
        held = {}
        try:
            with open(HELD, encoding="utf-8") as f:
                held = json.load(f)
        except Exception:
            pass
        mine = held.setdefault(self.seed, [])
        mine.append({"item": f"{item_id:#010x}", "name": name})
        try:
            with open(HELD, "w", encoding="utf-8") as f:
                json.dump(held, f, indent=2, ensure_ascii=False)
        except Exception as error:
            debug(f"  cannot write {HELD}: {error}")
        kind = CATEGORY.get(item_id, "?")
        # Something goes in anyway: 55 of this seed's 490 placements are
        # equipment, and handing the player nothing for one in nine locations
        # would be worse than handing them syrup.
        substitute = game.item_names().get(HELD_SUBSTITUTE, "?")
        try:
            self.grant(HELD_SUBSTITUTE, 1)
        except inventory.InventoryFull:
            substitute = f"nothing (bag full, no {substitute})"
        print(f"   {name}: {kind}, set aside ({len(mine)} waiting), "
              f"{substitute} instead - writing it would crash the game")
        journal.note(f"**{name}** set aside ({kind}), replaced by "
                     f"*{substitute}*: waiting for the right container")

    def pay_held(self):
        """Hand over, one a call, the equipment this seed set aside while its
        container could not be named (held_items.json). Black Syrup was given
        in its place at the time and stays: nothing is taken back."""
        if self.seed in (None, "?") or not self.may_write():
            return
        try:
            with open(HELD, encoding="utf-8") as f:
                held = json.load(f)
        except Exception:
            return
        mine = held.get(self.seed) or []
        if not mine:
            return
        item_id = int(mine[0]["item"], 16)
        if not self.writable(item_id):
            return
        try:
            self.grant(item_id)
        except inventory.InventoryFull:
            return
        except Exception as error:
            debug(f"  equipment set aside not put back: {error}")
            return
        mine.pop(0)
        if mine:
            held[self.seed] = mine
        else:
            held.pop(self.seed, None)
        try:
            with open(HELD, "w", encoding="utf-8") as f:
                json.dump(held, f, indent=2, ensure_ascii=False)
        except Exception as error:
            debug(f"  cannot write {HELD}: {error}")
        name = game.item_names().get(item_id, f"{item_id:#010x}")
        print(f"<- set-aside equipment handed over: {name} "
              f"({len(mine)} still waiting)")
        journal.received(name)

    # -- coins that are no check (shop lines, quest rewards) ----------------

    def load_pending(self):
        """This seed's counted coins from disk: {coin id: count}."""
        try:
            with open(PENDING, encoding="utf-8") as f:
                mine = json.load(f).get(str(self.seed)) or {}
            return {int(k, 0): int(v) for k, v in mine.items() if int(v) > 0}
        except Exception:
            return {}

    def save_pending(self):
        try:
            try:
                with open(PENDING, encoding="utf-8") as f:
                    every = json.load(f)
            except Exception:
                every = {}
            mine = {f"{k:#010x}": v for k, v in self.shop_pending.items() if v}
            if mine:
                every[str(self.seed)] = mine
            else:
                every.pop(str(self.seed), None)
            with open(PENDING, "w", encoding="utf-8") as f:
                json.dump(every, f, indent=1)
        except Exception as error:
            debug(f"  cannot write {PENDING}: {error}")

    def add_pending(self, coin):
        """A shop line or a quest reward put this coin in the bag: one of
        its count is not a check's code."""
        self.shop_pending[coin] = self.shop_pending.get(coin, 0) + 1
        self.pending_at = time.monotonic()
        self.save_pending()

    def clear_pending(self, coin):
        if self.shop_pending.pop(coin, None) is not None:
            self.save_pending()

    def forget_gone_pending(self, inventory):
        """A counted coin no longer in the bag (taken out, spent) is no
        longer owed: forgotten once it has been absent PENDING_STALE."""
        if not self.shop_pending:
            return
        if time.monotonic() - getattr(self, "pending_at", 0.0) < PENDING_STALE:
            return
        held = {item for item, _n, _q in inventory}
        for coin in [c for c in self.shop_pending if c not in held]:
            journal.note(f"counted coin {coin:#010x} no longer in the bag: "
                         f"forgotten")
            self.clear_pending(coin)

    def may_write(self):
        """Is it safe to add to the inventory?

        Only the save-creation wait. Appending an item is otherwise
        unremarkable — the game does it constantly, and so has this client.

        There was briefly a second condition here, "not while the player is in a
        shop", read from the map id at +1232 in the player block. It was wrong,
        and badly: that field is the **save point**, not where the player is.
        ANT had saved inside the Uptown Everymart, so the client believed he
        never left it and blocked every write for as long as that save lasted —
        no deliveries, three markers stuck in his bag, and sentinels summing into
        a single slot that reached x170. He is the one who spotted it.
        """
        return time.monotonic() - self.found_at >= SETTLE

    def may_remove(self):
        """Is it safe to take a slot *out* of the inventory?

        This is the dangerous one, and the distinction is worth the second
        method. Every crash at a shop has been a removal — the sentinel drop,
        then the coin removal twice — and none was an addition. Removing a slot
        shifts the container and changes its count, which is exactly what a menu
        holding its own view cannot survive.

        So removals wait out a purchase and additions do not. Blocking additions
        as well, which an earlier attempt did, meant ANT stopped receiving items
        at all: every purchase renewed the wait, and a chest's reward arrived
        minutes late or not before the next one.

        The window this leaves is a shop menu opened without buying anything.
        Closing it needs a byte that says a menu is open, and the one hunt for it
        came up empty, so it stays open for now rather than being papered over
        with another guess about the player's position.
        """
        # Asked always, not only after a purchase the client saw (2026-12-10).
        # A beta tester's game died at Mount Wildwood's festival stalls on a
        # stale handle into the stackables (slot 83 zeroed, the Archipelago
        # coin in R9) while the client's flag reads were failing: no purchase
        # was seen, so the coin went out with a shop menu up. The field
        # running is the one sign of "no menu" that does not depend on it.
        if not self.may_write():
            return False
        since = time.monotonic() - self.last_purchase
        live = self.field_live()
        if live is None:                # no counters: the blind wait
            return since >= MENU_GRACE
        if not live and not getattr(self, "remove_wait_said", False):
            self.remove_wait_said = True
            journal.note("Archipelago coin kept in the bag until the field "
                         "runs again (a menu is open)")
        if live and getattr(self, "remove_wait_said", False):
            self.remove_wait_said = False
            journal.note("field running again: the Archipelago coins are "
                         "taken out")
        return live

    def field_live(self):
        """Is the field's player update running right now (no menu open)?
        True / False, or None when the counters cannot be read (a code
        patch without them). Read once per tick at most."""
        now = time.monotonic()
        cached = getattr(self, "_live_cache", None)
        if cached is not None and now - cached[0] < 0.25:
            return cached[1]
        try:
            first = fieldpoll.counters(self.rpc.read(fieldpoll.COUNTERS, 24))
            time.sleep(FIELD_LIVE)
            second = fieldpoll.counters(self.rpc.read(fieldpoll.COUNTERS, 24))
        except Exception:
            return None
        if not first["ran"] and not second["ran"]:
            live = None                 # never ran at all: no counters
        else:
            live = second["ran"] != first["ran"]
        self._live_cache = (time.monotonic(), live)
        return live

    def drop(self, item_id):
        """Take a reporting item back out of the stackable container."""
        containers = inventory.find_containers(self.rpc)
        stackable = inventory.container_for(containers, 16)
        for slot, item, _quantity in stackable.items():
            if item == item_id:
                stackable.remove(slot)
                return True
        return False

    async def report(self, game_id, source):
        """Send one check, unless the server already has it."""
        ap_location = self.location_by_game_id.get(game_id)
        if ap_location is None:
            debug(f"  {source}: unknown location {game_id} - ignoring")
            return
        if ap_location in self.checked:
            # Said once. While a removal is waiting out a purchase the item sits
            # in the inventory and comes back round every poll, which printed
            # this line several times a second and buried everything else.
            if ap_location not in self.announced:
                self.announced.add(ap_location)
                debug(f"  location {game_id} was already checked - "
                      f"clearing it, no item is owed")
            return
        self.checked.add(ap_location)
        debug(f"-> check: in-game location {game_id} "
              f"(archipelago {ap_location}, via {source})")
        journal.found(game_id, source)
        await self.send({"cmd": "LocationChecks", "locations": [ap_location]})

    # -- the save this seed belongs to -------------------------------------

    def read_stamp(self):
        """The stamp in the loaded save, 0 for none, None if unreadable."""
        numbers = getattr(self, "stamp_numbers", None)
        if numbers is None:
            numbers = self.stamp_numbers = stamp_flag_numbers()
        if len(numbers) < 16:
            return None
        if self.story is None:
            self.story = state.locate(self.rpc, inventory.find_containers(self.rpc))
        if self.story is None:
            return None
        raw = self.rpc.read(self.story.bits, max(numbers) // 8 + 1)
        value = 0
        for bit, number in enumerate(numbers):
            if raw[number // 8] >> (number % 8) & 1:
                value |= 1 << bit
        return value

    def write_stamp(self, value):
        """Write the stamp, only the bytes that change. The game keeps it
        with the rest of the save the next time the player saves."""
        numbers = getattr(self, "stamp_numbers", None)
        if numbers is None:
            numbers = self.stamp_numbers = stamp_flag_numbers()
        top = max(numbers) // 8 + 1
        raw = bytearray(self.rpc.read(self.story.bits, top))
        want = bytearray(raw)
        for bit, number in enumerate(numbers):
            mask = 1 << (number % 8)
            if value >> bit & 1:
                want[number // 8] |= mask
            else:
                want[number // 8] &= ~mask & 0xFF
        for i, (a, b) in enumerate(zip(raw, want)):
            if a != b:
                self.rpc.write(self.story.bits + i, bytes([b]))

    def binding(self):
        try:
            with open(SAVE_BINDING, encoding="utf-8") as f:
                return json.load(f).get(str(self.seed))
        except Exception:
            return None

    def save_binding(self, entry):
        data = {}
        try:
            with open(SAVE_BINDING, encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            pass
        data[str(self.seed)] = entry
        try:
            with open(SAVE_BINDING, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=1)
        except Exception as error:
            debug(f"  cannot write {SAVE_BINDING}: {error}")

    def foreign_progress(self, known_too=False):
        """What an unstamped save has done that this seed's server never
        heard of: quest flags, shop lines. The seed's own save, reloaded
        from before it was ever saved stamped, has none of that beyond what
        it inherited. known_too: everything set, whatever the server knows
        (what a save brings with it when it is bound)."""
        inherited = set() if known_too else getattr(self, "inherited", set())
        found = []
        try:
            channel = getattr(self, "quest_by_flag", {}) or {}
            if channel:
                top = max([channel["ready"]] + channel["bits"]) // 8 + 1
                ready, number = quest_channel_read(
                    self.rpc.read(self.story.bits, top), channel)
                g = channel["games"].get(number)
                if ready and g is not None and (
                        known_too
                        or self.location_by_game_id.get(g) not in self.checked):
                    found.append(g)
            if self.location_by_flag:
                if self.flags is None:
                    self.flags = flags.locate(
                        self.rpc, inventory.find_containers(self.rpc),
                        size=max(self.location_by_flag) + 1)
                raw = self.flags.read()
                found += [g for n, g in self.location_by_flag.items()
                          if n < len(raw) and raw[n]
                          and (known_too or self.location_by_game_id.get(g)
                               not in self.checked)]
            # Bug Sanity: the bugs and fish already in the bag.
            table = getattr(self, "creature_game_id", None)
            if table and getattr(self, "inventory_base", None) is not None:
                for item, _n, _q in game.read_inventory(self.rpc,
                                                        self.inventory_base):
                    g = table.get(item)
                    if g is not None and (
                            known_too or self.location_by_game_id.get(g)
                            not in self.checked):
                        found.append(g)
        except Exception as error:
            debug(f"  save progress unreadable: {error}")
            return None
        return [g for g in found if g not in inherited]

    def guard_save(self):
        """Is the loaded save the one this seed is played on?

        Read every tick - the containers stay at the same addresses when the
        player goes back to the title and loads another save, so a change of
        stamp is the only sign of a different save. Decided again whenever
        the stamp changes:

          the seed's stamp           yes
          another stamp              no: a save from another seed
          no stamp, seed not bound   yes, and this save becomes the seed's:
                                     stamped now, kept by the next save
          no stamp, seed bound       the seed's own save reloaded from before
                                     it was saved stamped - or another save.
                                     Yes only if it is no further on (chapter)
                                     and has done nothing the server does not
                                     know about; stamped then.

        Refused, the client reports nothing, writes nothing and hands nothing
        over; the items wait for the right save.
        """
        if self.seed in (None, "?") or self.slot_number is None:
            return False
        try:
            stamp = self.read_stamp()
        except Exception as error:
            debug(f"  save stamp unreadable: {error}")
            return False
        if stamp is None:
            return False
        # Stamp and chapter together say which save it is: two unstamped
        # saves (a refused one, then the seed's own reloaded) differ by their
        # chapter. A stamped save changing chapter is judged again, harmlessly.
        chapter = self.native_chapter_safe()
        look = (stamp, chapter)
        if look == getattr(self, "stamp_seen", -1):
            if not self.may_write():
                return False
            ok = self.save_ok
        else:
            # A save being loaded is written into memory over a moment: judge
            # it only once its stamp and chapter have held still for a while,
            # or a half-loaded save could be read as a fresh one and stamped.
            now = time.monotonic()
            if look != getattr(self, "stamp_candidate", None):
                self.stamp_candidate, self.stamp_since = look, now
                # What the save holds the moment it is first seen - read
                # only, so before the settle wait. Anything set after this
                # is the player's doing now: ANT bought Mr. Fischer's first
                # line in the ~14 s before the binding, it was taken for a
                # purchase of an earlier seed, its coin x1 stayed and was
                # read as Superfandom 1 (2026-11-28).
                if chapter and chapter < BICYCLE_HANDS_OFF \
                        and not getattr(self, "flags_primed", False):
                    seen = self.foreign_progress(known_too=True)
                    self.first_sight = None if seen is None else set(seen)
                # Said once per new look, so a stuck game shows what the
                # client saw (ANT, 2026-11-28: a new game over a loaded one
                # "blocks my interactions but does not freeze").
                debug(f"   save seen: chapter {chapter}, stamp "
                      f"{stamp:#06x} - waiting for it to settle")
                return False
            if not self.may_write():
                return False
            if now - self.stamp_since < SAVE_STEADY or not chapter \
                    or chapter >= BICYCLE_HANDS_OFF:
                if not chapter and not getattr(self, "said_no_chapter", False):
                    self.said_no_chapter = True
                    debug("   no chapter yet (start of a game?): "
                          "writing nothing until there is one")
                return False
            self.said_no_chapter = False
            ok, why = self.judge_save(stamp)
            self.stamp_seen = (self.read_stamp(), chapter)
            if ok != getattr(self, "save_ok", None):
                print(("   " if ok else "!! ") + why)
                journal.note(why)
            self.save_ok = ok
        if ok and self.ticks % 40 == 0:
            entry = self.binding() or {}
            chapter = self.native_chapter_safe()
            if chapter and chapter < BICYCLE_HANDS_OFF \
                    and chapter > entry.get("chapter", 0):
                entry["chapter"] = chapter
                entry["stamp"] = seed_stamp(self.seed)
                self.save_binding(entry)
        return ok

    def native_chapter_safe(self):
        try:
            return self.story.native_chapter()
        except Exception:
            return None

    def adopt_loaded_save(self):
        """/actual_save (ANT, 2026-12-01: "a command that takes the current
        save as the base one"): the loaded save becomes this seed's, whatever
        stamp it carries - what a seed does by itself with the first save it
        sees. What the save has already done is inherited (not reported as
        this seed's checks), it is stamped, and the binding is rewritten.
        Returns what to tell the player."""
        if self.seed in (None, "?") or self.slot_number is None:
            return "not connected to a room yet"
        if self.rpc is None:
            return "the game is not attached (/game)"
        try:
            if self.story is None:
                self.story = state.locate(
                    self.rpc, inventory.find_containers(self.rpc))
            if self.story is None:
                return "no save loaded"
            chapter = self.native_chapter_safe() or 0
            if not chapter or chapter >= BICYCLE_HANDS_OFF:
                return "no save loaded (no chapter yet)"
            before = self.read_stamp()
            inherited = self.foreign_progress(known_too=True)
            if inherited is None:
                return "the save cannot be read yet, try again in a moment"
            ours = seed_stamp(self.seed)
            self.inherited = set(inherited)
            self.write_stamp(ours)
            self.save_binding({"stamp": ours, "chapter": chapter,
                               "inherited": sorted(self.inherited)})
        except Exception as error:
            return f"not done: {game.describe(error)}"
        # judged again on the next tick: the seed's stamp, so accepted
        self.stamp_seen, self.stamp_candidate = -1, None
        self.save_ok = None
        said = (f"the loaded save (chapter {chapter}, stamp {before:#06x}) is "
                f"now this seed's; {len(inherited)} quest(s)/purchase(s) "
                f"already done in it do not count. Save in game to keep it.")
        journal.note(f"/actual_save: {said}")
        return said

    def judge_save(self, stamp):
        ours = seed_stamp(self.seed)
        if stamp == ours:
            self.inherited = set((self.binding() or {}).get("inherited") or ())
            return True, "save recognised: it is this seed's"
        entry = self.binding()
        if stamp and entry is not None:
            return False, ("a save from ANOTHER seed: nothing is reported or "
                           "handed over. Load this room's save.")
        chapter = self.native_chapter_safe() or 0
        if entry is None:
            # The seed's first save, stamped or not: a save carried over from
            # an earlier seed becomes this one's, its past inherited.
            # What the save already carries - quests finished, shop lines
            # bought under an earlier seed - is not this seed's to report.
            # ANT, 2026-11-28: the save was recognised, "but I still got
            # the quest rewards". Kept in the binding, so a
            # reload of the save brings them back as inherited, not new.
            inherited = self.foreign_progress(known_too=True)
            if inherited is None:
                return False, "save not readable yet"
            # Only what was there when the save was first seen: what the
            # player did since is this seed's (see guard_save).
            first = getattr(self, "first_sight", None)
            if first is not None:
                inherited = [g for g in inherited if g in first]
            self.inherited = set(inherited)
            self.write_stamp(ours)
            self.save_binding({"stamp": ours, "chapter": chapter,
                               "inherited": sorted(self.inherited)})
            said = (f" {len(inherited)} quest(s)/purchase(s) already done in "
                    f"this save do not count." if inherited else "")
            return True, ("save bound to this seed (first save loaded). "
                          "Save in game so that it remembers."
                          + said)
        self.inherited = set(entry.get("inherited") or ())
        foreign = self.foreign_progress()
        if foreign is None:
            return False, "save not readable yet"
        first = getattr(self, "first_sight", None)
        if first is not None:
            foreign = [g for g in foreign if g in first]
        if chapter <= entry.get("chapter", 0) and not foreign:
            self.write_stamp(ours)
            return True, ("this seed's save, reloaded from before its first "
                          "in-game save: recognised")
        return False, (f"a save NOT bound to this seed (chapter {chapter}, "
                       f"{len(foreign or [])} check(s) the server does not "
                       f"know): nothing is reported or handed over. Load "
                       f"this room's save.")

    async def watch_quests(self):
        """Quest Sanity: report the quest the mod has just signalled.

        The mod's QuestComplete hook writes the quest's number into 7 global
        flags and turns an 8th on, at the start of the "Quest completed"
        screen; the client reads the number and clears all eight, so a save
        never carries an old quest along (2026-11-28: with one flag per quest,
        low numbers the game itself sets as play goes on, ANT was handed
        quests he never did). The screen then hands over one coin of the
        check's class. That coin is no check - and x1 is the code of a real
        script check (Superfandom 1) - so it goes into shop_pending before the
        inventory scan can read it, for a quest the server does not have yet.
        A quest done while the client was off is reported on the next start,
        if the player saved; two done while it was off, only the last.
        """
        channel = getattr(self, "quest_by_flag", None)
        if not channel or not self.may_write():
            return
        try:
            if self.story is None:
                self.story = state.locate(
                    self.rpc, inventory.find_containers(self.rpc))
            if self.story is None:
                return
            top = max([channel["ready"]] + channel["bits"]) // 8 + 1
            ready, number = quest_channel_read(
                self.rpc.read(self.story.bits, top), channel)
            if not ready:
                return
            for flag in [channel["ready"]] + channel["bits"]:
                self.story.set_flag(flag, False)
        except Exception as error:
            debug(f"  quest flags unreadable: {error}")
            return
        game_id = channel["games"].get(number)
        if game_id is None:
            debug(f"  quest {number} reported, not a location of this seed")
            return
        if game_id in getattr(self, "inherited", ()):
            return                       # done before this seed: not a check
        if self.location_by_game_id.get(game_id) not in self.checked:
            coin = self.coin_of_class.get(self.classes.get(game_id, "f"))
            if coin is not None:
                self.add_pending(coin)
        await self.report(game_id, "quest")

    async def watch_flags(self):
        """Report shop lines, which report by flag rather than by item.

        A purchase sets a byte and leaves it set, so unlike the inventory there
        is nothing to take back out; the flag is remembered here so it is sent
        once rather than every poll.

        Flags already set when the client starts **are** reported. An earlier
        version swallowed them, reasoning they predated the connection — but a
        purchase made while the client was off is a real check, and `report`
        already drops anything the server lists as found, so sending it costs
        nothing and losing it costs the player an item.
        """
        if not self.location_by_flag:
            return
        try:
            if self.flags is None:
                # Read far enough to cover the highest flag the seed uses. The
                # bank's vanilla numbers stop at 631, but the mod registers up to
                # 660 now that the ceiling turned out not to exist, and a client
                # sized to 632 would silently never see those 29 shop lines.
                self.flags = flags.locate(
                    self.rpc, inventory.find_containers(self.rpc),
                    size=max(self.location_by_flag) + 1)
                debug(f"   {self.flags}")
            raw = self.flags.read()
        except Exception as error:
            debug(f"  flag read failed: {error}")
            return

        # The first pass sees whatever the save already holds, which is not a
        # purchase happening now. Those are real checks and still get reported —
        # a line bought while the client was off counts — but they must not look
        # like a shop menu being open, and they are worth saying out loud: a save
        # carried over from another seed arrives with flags set, and the player
        # is then handed items for lines they bought in a different run.
        first = not self.flags_primed
        self.flags_primed = True
        already = []
        for number, game_id in self.location_by_flag.items():
            if number >= len(raw) or not raw[number]:
                continue
            if number in self.seen_flags:
                continue
            self.seen_flags.add(number)
            if game_id in getattr(self, "inherited", ()):
                continue                 # bought before this seed: not a check
            sight = getattr(self, "first_sight", None)
            if first and (sight is None or game_id in sight):
                already.append(game_id)
                # bought while the client was off and not yet known to the
                # server: its coin is most likely still in the bag
                # (2026-12-05) - counted, or its x1 reads as script check 1
                if self.location_by_game_id.get(game_id) not in self.checked:
                    coin = self.coin_of_class.get(
                        self.classes.get(game_id, "f"))
                    if coin is not None:
                        self.add_pending(coin)
            else:
                self.last_purchase = time.monotonic()
                # The line handed over its coin as well, which is no check:
                # remember it so the inventory scan does not read it as one.
                coin = self.coin_of_class.get(self.classes.get(game_id, "f"))
                if coin is not None:
                    self.add_pending(coin)
            await self.report(game_id, "shop")
        if already:
            debug(f"  {len(already)} shop line(s) were already bought "
                  f"in this save: {sorted(already)}")
            journal.note(f"{len(already)} line(s) already bought in the save "
                         f"when the client started")

    async def watch_creatures(self, inventory):
        """Bug Sanity: the first of each bug and fish to reach the bag.

        The game keeps no record of what has been caught, so the bag is the
        record: a species present is a species caught. Nothing else puts one
        there - with Bug Sanity on, the apworld takes the creatures out of
        the item pool. What the save held when it was bound to this seed is
        inherited (foreign_progress), like an old shop line.
        """
        table = getattr(self, "creature_game_id", None)
        if not table:
            return
        # The Green Cicada is the story's: chapter 1 makes you catch it, before
        # the client has even found the save (it syncs at Mount Wildwood), so
        # it is in the bag before the binding and would be taken as inherited.
        # Sent as soon as the save is this seed's (ANT, 2026-11-28).
        for item in STORY_CREATURES:
            game_id = table.get(item)
            if game_id is not None and \
                    self.location_by_game_id.get(game_id) not in self.checked:
                await self.report(game_id, "story")
        inherited = getattr(self, "inherited", ())
        for item, _name, _quantity in inventory:
            game_id = table.get(item)
            if game_id is None or game_id in inherited:
                continue
            if self.location_by_game_id.get(game_id) in self.checked:
                continue
            await self.report(game_id, "prise")

    async def watch_medallium(self):
        """Medallium Sanity: one check per filled Medallium entry.

        Read-only, which is what makes it safe to do every poll: two 32-byte
        bitfields the game keeps for itself, never written. Entries already
        filled when the client starts are checks too - befriended while the
        client was off still counts - and `medallium.read_checked` refuses a
        read that does not look like a loaded Medallium, so a title screen or
        a save still being built reports nothing.
        """
        if not self.location_by_medal and not self.location_by_boss:
            return
        try:
            state = medallium.read_checked(self.rpc)
        except Exception as error:
            debug(f"  Medallium unreadable: {game.describe(error)}")
            return
        if state is None:
            if not self.medal_warned:
                self.medal_warned = True
                debug("  Medallium not readable yet (no save loaded?)")
            return
        seen, friends = state
        filled = seen if self.medal_trigger == "seen" else friends
        fresh = []
        for index in sorted(filled - self.medal_sent):
            self.medal_sent.add(index)
            ap_location = self.location_by_medal.get(index)
            if ap_location is None or ap_location in self.checked:
                continue
            self.checked.add(ap_location)
            fresh.append(ap_location)
        if fresh:
            print(f"-> Medallium: {len(fresh)} entry(ies) "
                  f"({'seen' if self.medal_trigger == 'seen' else 'befriended'})")
            journal.note(f"Medallium: {len(fresh)} entry(ies) sent")
            await self.send({"cmd": "LocationChecks", "locations": fresh})
        # Boss Sanity: a boss page reads befriended once the boss is beaten.
        beaten = []
        for page, ap_location in sorted(self.location_by_boss.items()):
            if page in friends and ap_location not in self.checked:
                self.checked.add(ap_location)
                beaten.append(ap_location)
        if beaten:
            print(f"-> Boss Sanity: {len(beaten)} boss(es) beaten")
            journal.note(f"Boss Sanity: {len(beaten)} boss(es) sent")
            await self.send({"cmd": "LocationChecks", "locations": beaten})

    def goal_progress(self, friends):
        """(conditions met, conditions required, a line saying which)."""
        goal = self.goal or {}
        met, said = 0, []
        for boss, pages in (goal.get("bosses") or {}).items():
            done = all(int(p) in friends for p in pages)
            met += done
            said.append(f"{boss} {'beaten' if done else 'not yet'}")
        want = int(goal.get("medallium") or 0)
        if want:
            pages = {int(p) for p in goal.get("pages") or ()}
            have = len(friends & pages)
            met += have >= want
            said.append(f"Medallium {have}/{want}")
        items = goal.get("items") or {}
        if items:
            have = len(getattr(self, "goal_items_got", ()) or ())
            want = int(items.get("required") or 0)
            met += have >= want
            said.append(f"{items.get('name', 'Goal items')} {have}/{want}")
        return met, int(goal.get("required") or 1), ", ".join(said)

    def goal_others_done(self, friends):
        """Every goal condition but the fights the mod gates (Wobblewok,
        McKraken): the Goal Items, the Medallium count, the oni."""
        goal = self.goal or {}
        gated = goal_gate_flags()
        for boss, pages in (goal.get("bosses") or {}).items():
            if boss not in gated and not all(int(p) in friends
                                             for p in pages):
                return False
        want = int(goal.get("medallium") or 0)
        if want:
            pages = {int(p) for p in goal.get("pages") or ()}
            if len(friends & pages) < want:
                return False
        items = goal.get("items") or {}
        if items and len(getattr(self, "goal_items_got", ()) or ()) \
                < int(items.get("required") or 0):
            return False
        return True

    def keep_goal_gates(self, friends):
        """The goal boss waits for the other conditions (ANT, 2026-12-16: a
        beta tester beat Wobblewok at Medallium 57/100, Torn Ofuda 21/30).
        Each gated fight's flag is on when that boss is not this seed's goal
        or the rest of the goal holds, off otherwise; an older save loaded
        brings it back to what that save has."""
        gates = goal_gate_flags()
        if not gates or not self.may_write():
            return
        try:
            if self.story is None:
                self.story = state.locate(
                    self.rpc, inventory.find_containers(self.rpc))
            if self.story is None:
                return
            bosses = (self.goal or {}).get("bosses") or {}
            ready = self.goal_others_done(friends)
            for boss, number in sorted(gates.items()):
                on = boss not in bosses or ready
                if bool(self.story.flag(number)) == on:
                    continue
                self.story.set_flag(number, on)
                if boss in bosses:
                    name = {"mckraken": "McKraken"}.get(boss,
                                                       boss.capitalize())
                    print(f"<- {name} can be fought now: the other goal "
                          f"conditions are done" if on else
                          f"   {name} waits for the other goal conditions "
                          f"({self.goal_said or 'see /goal'})")
                    journal.note(f"goal fight {boss}: "
                                 f"{'open' if on else 'locked'}")
        except Exception as error:
            debug(f"  goal fight not updated: {error}")

    async def watch_goal(self):
        """Finish the game once enough goal conditions hold in the Medallium.

        A boss page reads BEFRIENDED once the boss is beaten - which is how
        McKraken and Wobblewok count - and the Medallium condition counts the
        Yo-kai pages. Read behind the same guard as the Medallium checks, so
        a title screen finishes nothing. Sent once per connection.
        """
        if not self.goal:
            return
        try:
            state = medallium.read_checked(self.rpc)
        except Exception:
            return
        if state is None:
            return
        self.keep_goal_gates(state[1])
        if self.goal_sent:
            return
        met, need, said = self.goal_progress(state[1])
        if said != self.goal_said:
            self.goal_said = said
            print(f"   goal: {said} ({met}/{need} condition(s))")
        if met >= need:
            self.goal_sent = True
            print("-> GOAL REACHED: the game is done for Archipelago")
            journal.note(f"objectif atteint: {said}")
            await self.send({"cmd": "StatusUpdate", "status": 30})

    async def watch_game(self):
        while True:
            await asyncio.sleep(POLL)
            await self.tick()

    async def tick(self):
        """One poll of the game: report, take back, hand over.

        One tick rather than a loop so the window client can own the pacing
        and re-attach to the emulator between ticks. The body below is
        untouched - every crash this client has been blamed for happened in
        here, and it is the part that was made safe the hard way.
        """
        # Flags first, and the order is the whole point.
        #
        # A purchase puts the coin in the inventory and sets the flag in the
        # same instant, so both show up in one poll. With the inventory
        # handled first, the client removed the coin before it had any idea a
        # purchase had happened — `last_purchase` was still old, `may_write`
        # said yes, and the slot went out from under an open shop menu. That
        # is the Everymart crash, for the third time, and it was never going
        # to be fixed by a longer grace: reading the flag first is what makes
        # the grace apply to the purchase that triggered it.
        #
        # And before all of it: is this the seed's save? A save from another
        # run reported every check it had already done (ANT, 2026-11-27).
        if not self.guard_save():
            self.forget_defeats()
            self.ticks += 1
            return
        await self.watch_flags()
        await self.watch_quests()
        await self.watch_medallium()
        await self.watch_goal()
        await self.watch_death()
        self.track_walk(time.monotonic())
        self.show_notice()
        self.watch_terror()
        self.run_trap()
        self.run_teleport()
        self.run_story()
        self.watch_befriends()
        self.note_field_poll()
        self.watch_script_heap()
        self.keep_stamina()
        self.wake_mirapo()
        self.check_exp_code()

        try:
            inventory = game.read_inventory(self.rpc, self.inventory_base)
        except Exception as error:
            debug(f"  memory read failed: {error}")
            return
        await self.watch_creatures(inventory)
        self.forget_gone_pending(inventory)

        # Always take the reporting item back out, even for a location the
        # server already knows about: after a reload the game hands it over
        # again, and leaving it there strands it in the inventory.
        # No slot numbers here: this list skips gaps, so a position in it is
        # not a slot, and `drop` looks the item up through the container's
        # bitmap anyway.
        for item, _name, quantity in inventory:
            if item in getattr(self, "coins", {game.ARCHIPELAGO_ITEM}):
                # Any of the three coins: its quantity is a check's code,
                # less the coins bought in a shop since the last removal -
                # a shop line hands one over with its flag, and that one is
                # the flag's business, not a check of its own.
                code = quantity - self.shop_pending.get(item, 0) \
                    if hasattr(self, "shop_pending") else quantity
                if code <= 0:
                    pass
                elif code in self.starter_grants:
                    # A pre-Buhu location should never arrive as a sentinel
                    # - the script hands over the vanilla item instead - so
                    # if one does, the rewrite missed it. Say so, and report
                    # nothing: the location is not in the seed.
                    name = self.starter_grants[code][2]
                    debug(f"  location {code} ({name}) arrived as a "
                          f"sentinel: the script was not put back to "
                          f"vanilla, nothing is reported")
                elif code in getattr(self, "ground_by_code", {}):
                    await self.report(self.ground_by_code[code], "ground")
                else:
                    game_id = getattr(self, "quest_by_code", {}).get(code, code)
                    await self.report(game_id, "quest" if game_id != code
                                      else "sentinel")
                # Not in a shop. A sentinel reaches the inventory from a
                # cutscene, so the drop is normally prompt — but one left
                # over from before can still be sitting there when the
                # player walks into a shop, and removing it there is what
                # crashed the game at 19:46 on 2026-11-13, right after the
                # client announced "map: t101i23 Everymart Uptown".
                if self.may_remove() and self.drop(item):
                    # the bought ones went out with it
                    if hasattr(self, "shop_pending"):
                        self.clear_pending(item)
            elif item in self.location_by_marker:
                await self.report(self.location_by_marker[item], "marker")
                # Same rule. A marker left in the bag can be *looked at*,
                # and opening the inventory on one crashes the game, so this
                # wants to be prompt — but there is no chest inside a shop,
                # so a marker is always picked up somewhere this allows.
                if self.may_remove():
                    self.drop(item)
            elif item in game.sentinels():
                # What a shop line sells. The flag does the reporting, so the
                # coin itself has no job once bought — and ANT buys real
                # special coins in these shops, so ours has no business
                # sitting next to them. Taken back out, but only once the
                # menu has had time to close: removing a slot under an open
                # shop menu is what crashed the game in the first place.
                if self.may_remove() and self.drop(item):
                    debug(f"   {game.sentinels()[item]} removed from "
                          f"the inventory ({item:#010x} x{quantity})")

        # One item per tick, and nothing at all until the save has settled.
        #
        # Every crash this client has been blamed for happened on a write:
        # the Everymart purchase, where a slot was removed with the menu
        # still open, and the save-creation crash, where the server's
        # precollected items arrived the instant the containers appeared and
        # four of them went in at once while the game was still building the
        # save. Writing is the dangerous thing, so write as little and as
        # late as possible. Items that wait a few seconds cost nothing.
        if (self.pending and self.may_write()
                and time.monotonic() >= getattr(self, "bag_full_until", 0)):
            ap_item = self.pending.pop(0)
            in_game = self.item_by_ap_id.get(ap_item)
            if ap_item is not None and \
                    int(ap_item) in getattr(self, "trap_kind", {}):
                # Nothing for the bag: played later (run_trap).
                self.queue_trap(ap_item)
            elif in_game is None:
                debug(f"  item {ap_item} is not ours to place in game")
            elif in_game == self.watch_item:
                # Not an inventory item: keep_rank writes the rank itself,
                # from the whole history, just below.
                print(f"<- Progressive Watch ({self.owed_rank()}/"
                      f"{self.watch_copies} received)")
                journal.received("Progressive Watch")
                self.notify_received(ap_item)
            elif not self.writable(in_game):
                self.hold(in_game)
                # Received all the same, as far as the room is concerned
                # (ANT, 2026-11-28: some bubbles never came - these).
                self.notify_received(ap_item)
            elif in_game in self.starter_item_ids and \
                    (getattr(ap_item, "location", None) is None
                     or getattr(ap_item, "location", 0) < 0):
                # Only the precollected copy (location < 0): a Black Syrup
                # bought in Mr. Fischer's shop is a Black Syrup to hand over
                # (ANT, 2026-11-28, bought and never received). The
                # precollected one the game gives in chapter 1 itself.
                names = game.item_names()
                debug(f"   {names.get(in_game, hex(in_game))}: given by the "
                      f"game, not by the client")
            else:
                names = game.item_names()
                try:
                    stride = self.grant(in_game)
                except inventory.InventoryFull:
                    # No stack with room and no free slot: the item waits at
                    # the head of the queue rather than being lost, and the
                    # client tries again every 10 s - using or selling
                    # anything makes room.
                    self.pending.insert(0, ap_item)
                    self.bag_full_until = time.monotonic() + 10
                    if not getattr(self, "bag_full_said", False):
                        self.bag_full_said = True
                        print(f"   bag full: {names.get(in_game, hex(in_game))}"
                              f" waits for room ({len(self.pending)} "
                              f"waiting)")
                        journal.note("bag full: received items wait "
                                     "for room")
                    stride = False
                if stride is not False:
                    self.bag_full_said = False
                if stride is False:
                    pass
                elif stride is None:
                    debug(f"   already have "
                          f"{names.get(in_game, hex(in_game))}, "
                          f"not granting a duplicate")
                    self.notify_received(ap_item)
                else:
                    kind = "key item" if stride == 12 else "item"
                    name = names.get(in_game, hex(in_game))
                    print(f"<- granted {kind} {name}"
                          f"  ({len(self.pending)} waiting)")
                    journal.received(name)
                    self.notify_received(ap_item)

        # Equipment set aside earlier in this seed, now that its container
        # can be named (2026-11-28): one every few seconds, nothing pending.
        if not self.pending and self.ticks % 20 == 0:
            self.pay_held()

        # The Watch rank, after any item and before the story is published,
        # so the tracker reads the rank just written.
        self.keep_rank()
        # Twice a second is plenty for a bicycle button.
        if self.ticks % 3 == 0:
            self.keep_bicycle()
        # The coin each script check hands over: set once, then kept (a
        # reload of an older save brings back older flags).
        if not getattr(self, "classes_set", True) or self.ticks % 40 == 0:
            self.keep_classes()
        await self.watch_map()
        await self.watch_story()

        # a reload silently reverts the inventory, so check periodically
        self.ticks += 1
        if self.ticks % 40 == 0 and self.may_write():
            try:
                self.restore_missing_key_items()
                self.restore_goal_tokens()
            except Exception as error:
                debug(f"  reconciliation failed: {error}")


if __name__ == "__main__":
    name_console(f"Yo-kai Watch 1 - client Archipelago - slot {SLOT}")
    # Same guard as the window client, and the same reason: two clients on one
    # slot both write the server's whole item history into the save.
    _lock = install.only_one_client()
    if _lock is None:
        print("A Yo-kai Watch 1 client is already running. Close it first: two\n"
              "clients would both write the received items into the\n"
              "save.")
        raise SystemExit(1)
    try:
        # A patch given on the command line is installed BEFORE anything else:
        # this is how the Launcher's Open Patch reaches us, and on a first run
        # it is the whole setup - the mod is built from the player's own game
        # and deployed where the emulator will find it.
        if PATCH:
            name_console("Yo-kai Watch 1 - installation du patch...")
            print("=" * 62)
            print("  Yo-kai Watch 1  -  installation du patch")
            print("=" * 62)
            install.install(PATCH)
            if "--install" in sys.argv[1:]:
                raise SystemExit(0)
            name_console(f"Yo-kai Watch 1 - client Archipelago - slot {SLOT}")
            print()
        elif not install.installed():
            print("No .apyw1 installed. Open your room's one with this\n"
                  "client (drop it on it, or 'Open Patch' in the\n"
                  "Archipelago Launcher). Carrying on anyway, in case\n"
                  "the mod was installed some other way.\n")
        banner()
        asyncio.run(Client().run())
    except KeyboardInterrupt:
        print("\narrete")
    except Exception as _error:
        # Launched from the Archipelago Launcher this console belongs to the
        # client alone, and it closes with the process: an error printed and
        # then thrown away is an error nobody reads. Hold the window instead.
        import traceback
        traceback.print_exc()
        print("\n--- the client stopped on this error ---")
        if sys.stdin and sys.stdin.isatty():
            try:
                input("Enter to close...")
            except EOFError:
                pass
        raise SystemExit(1)
