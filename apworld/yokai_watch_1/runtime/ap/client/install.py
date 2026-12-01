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
import struct
import sys
import time
import zipfile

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
OUR_OFFSETS = {EXP_LITERAL} | {o for o, _v in MONEY_LITERALS}


def exefs_folder(emulator):
    return os.path.join(emulator, "load", "mods", TITLE_ID, "exefs")


def code_patch(exp=1.0, money=1.0):
    """An IPS patch over the EXP and money formulas' literals, or None."""
    records = []
    if exp != 1.0:
        records.append((EXP_LITERAL, float(exp)))
    if money != 1.0:
        records += [(at, base * float(money)) for at, base in MONEY_LITERALS]
    if not records:
        return None
    body = b"".join(at.to_bytes(3, "big") + (4).to_bytes(2, "big")
                    + struct.pack("<f", value) for at, value in records)
    return b"PATCH" + body + b"EOF"


def exp_patch(rate):
    """The EXP record alone (kept for the tests)."""
    return code_patch(exp=rate)


def is_exp_patch(raw):
    """One of ours: PATCH, 4-byte records at our offsets only, EOF."""
    if len(raw) < 17 or raw[:5] != b"PATCH" or raw[-3:] != b"EOF" \
            or (len(raw) - 8) % 9:
        return False
    for i in range(5, len(raw) - 3, 9):
        if int.from_bytes(raw[i:i + 3], "big") not in OUR_OFFSETS \
                or raw[i + 3:i + 5] != b"\x00\x04":
            return False
    return True


def install_exp(emulator, rate, report=print, money=1.0):
    """Write the code patch for the Experience and Money Rates, or take ours
    away at x1 both. A code.ips that is not ours is never touched."""
    path = os.path.join(exefs_folder(emulator), "code.ips")
    try:
        with open(path, "rb") as f:
            old = f.read()
    except OSError:
        old = None
    patch = code_patch(rate, money)
    if old is not None and not is_exp_patch(old):
        if patch:
            report(f"  WARNING {path} exists and is not ours: "
                   f"the Experience/Money Rate is not applied")
        return
    if patch is None:
        if old is not None:
            os.remove(path)
            report("  EXP/money: code patch removed (x1)")
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(patch)
    report(f"  EXP x{rate}, money x{money} in the game's code -> {path}")


# Exporbs and dolls follow the rates too (ANT, 2026-11-29): item_config,
# ITEM_CONSUME. Field 10 is the sell price (mtwildwood: Small Exporb sells
# for 900, Bronze Doll 2000, Silver 20000, Golden 60000 - the dolls exist to
# be sold), field 18 an Exporb's EXP (50, 500, 2000, 8000, 20000).
ITEM_CONFIG = "item_config_0.05d.cfg.bin"
EXPORBS = (0x1320EAC0, 0x8A29BB7A, 0xFD2E8BEC, 0x634A1E4F, 0x144D2ED9)
DOLLS = (0x11665499, 0x886F0523, 0xFF6835B5)
SELL_FIELD, EXPORB_EXP_FIELD = 10, 18


def scale_items(raw, exp=1.0, money=1.0):
    """item_config bytes with the Exporbs' EXP x exp and the dolls' sell
    price x money; the same bytes when both are 1."""
    if exp == 1.0 and money == 1.0:
        return raw
    from cfgbin import CfgBin
    out = bytearray(raw)
    for row in CfgBin(None, raw).by_key("ITEM_CONSUME"):
        item = row.values[0] & 0xFFFFFFFF
        if item in EXPORBS and exp != 1.0:
            field, rate = EXPORB_EXP_FIELD, exp
        elif item in DOLLS and money != 1.0:
            field, rate = SELL_FIELD, money
        else:
            continue
        value = min(0x7FFFFFFF, max(1, int(round(row.values[field] * rate))))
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


def dollars(value):
    """A price as the US game shows it: the table counts cents."""
    whole, cents = divmod(int(value), 100)
    return f"${whole:,}" + (f".{cents:02d}" if cents else "")


def item_texts(raw, config):
    """item_text_en bytes with the Archipelago items' names and descriptions,
    and the Exporbs' EXP and the dolls' price as `config` (item_config bytes,
    already scaled) gives them."""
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
        elif item in DOLL_TEXTS:
            edits.append((desc, 2, DOLL_TEXTS[item].format(
                price=dollars(row.values[SELL_FIELD]))))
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
        report(f"  Azahar did not start: {error}")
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


def install(patch_path, report=print):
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

        config = setup(read_json(SETUP), report=report)
        game = config["game"]

        files = mod_bundle.apply(game, patch, report=report)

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

    # The Yo-kai shuffle is not in the patch: it is four numbers, applied here
    # to the player's own tables. Those tables are deliberately NOT part of the
    # bundle, so this adds to the set rather than fighting with it.
    yokai = data.get("yokai") or {}
    # YStR: a list of the parts the YAML chose (an older patch: a bool)
    status = yokai.get("status") or False
    if isinstance(status, list):
        status = sorted(status)
    spawns = bool(yokai.get("spawns"))
    legendary = bool(yokai.get("legendary"))
    friend = float(yokai.get("friend") or 1.0)
    # Experience Rate (2026-11-29): the EXP every Yo-kai gives, same tables.
    exp = float(yokai.get("exp") or 1.0)
    money = float(yokai.get("money") or 1.0)
    # Medallium Sanity: the Yo-kai whose entry holds something important,
    # which the shuffle must leave exactly as the base game had them. An old
    # patch has no such field, and then nothing is held.
    medallium = data.get("medallium") or {"sanity": False}
    forced = sorted(int(s) for s in medallium.get("forced") or ())
    if status or spawns or legendary or friend != 1.0 or exp != 1.0 \
            or money != 1.0:
        archive = mod_bundle.Archive(game)
        names = [os.path.basename(rel) for rel, _key in
                 (randomise_yokai.PARAM, randomise_yokai.BASE,
                  randomise_yokai.SPOT, randomise_yokai.LEGEND)]
        # Plus one encounter table per map, chosen from the archive's own
        # member names: the physical spawns live there, one file a zone.
        names += list(randomise_yokai.encounter_names(archive.where).values())
        clash = sorted(set(names) & set(files))
        if clash:
            raise SystemExit(f"the bundle already holds {clash}: it was "
                             f"built with a shuffle pending")
        shuffled = randomise_yokai.shuffle(
            {name: archive.read(name) for name in names},
            status=status, spawns=spawns, legendary=legendary, friend=friend,
            seed=int(yokai.get("seed") or 0), report=report, forced=forced,
            exp=exp, money=money)
        files.update(shuffled)
        report(f"  Yo-kai: YStR {status}, YSpR {spawns}, legendaries "
               f"{legendary}, befriending x{friend}, EXP x{exp}, "
               f"money x{money}, seed "
               f"{yokai.get('seed')} "
               f"-> {len(shuffled)} table(s)")
    else:
        report("  Yo-kai: nothing randomised by this seed")

    install_exp(config["emulator"], exp, report=report, money=money)
    archive = None

    def own(name):
        """The bundle's copy of a file, else the player's game's own."""
        nonlocal archive
        if name in files:
            return files[name]
        if archive is None:
            archive = mod_bundle.Archive(game)
        return archive.read(name)

    items = scale_items(own(ITEM_CONFIG), exp, money)
    if exp != 1.0 or money != 1.0:
        files[ITEM_CONFIG] = items
        report(f"  Exporbs x{exp} EXP, dolls x{money} sell price")
    # What the menus say, from the table the game will really use: the three
    # Archipelago items by class, the Exporbs' EXP and the dolls' price.
    files[ITEM_TEXT] = item_texts(own(ITEM_TEXT), items)

    target = mods_folder(config["emulator"])
    os.makedirs(target, exist_ok=True)
    final = os.path.join(target, ARCHIVE)
    # Written beside the target first: the emulator may be holding the old one
    # open, and a half-written archive is worse than an old one.
    scratch = final + ".new"
    arc0_pack.build(game, files, scratch)
    os.replace(scratch, final)
    report(f"-> {final}")

    write_json(INSTALLED, {
        "patch": os.path.basename(patch_path),
        "seed_name": data.get("seed_name"), "slot": data.get("slot"),
        "yokai": {"status": status, "spawns": spawns, "legendary": legendary,
                  "friend": friend, "exp": exp, "money": money,
                  "seed": int(yokai.get("seed") or 0),
                  "forced": forced},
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
