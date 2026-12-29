"""Archipelago world for Yo-kai Watch 1 (USA, 3DS).

Checks reach the client through a sentinel item the mod grants in place of the
real one, carrying the location id as its quantity. See ap/research/notes.md.
"""

import json
import logging
import os
import pkgutil
import random
import subprocess
import sys
import zipfile
from collections.abc import Mapping
from typing import Any

from BaseClasses import (Item, ItemClassification, Location,
                         LocationProgressType, Region, Tutorial)
from Options import DeathLink, OptionError, OptionGroup
from worlds.AutoWorld import WebWorld, World
from worlds.Files import APPatch
from worlds.LauncherComponents import (Component, SuffixIdentifier, Type,
                                       components, launch_subprocess)

from .data import (CHAPTERS, CHESTS, CREATURES, EXCLUDED, FILLER_NAMES,
                   GATES, QUESTS,
                   QUEST_CODES, GOAL_ITEMS, QUEST_ITEMS, QUEST_NEEDS,
                   GOAL_BOSSES, GOAL_CHAPTER, GOAL_LABELS, GOAL_PAGES,
                   ITEMS, SHOPS,
                   ITEM_NAME_TO_ID, KEY_ITEM_IDS, LOCATION_NAME_TO_ID,
                   LOCATIONS, MARKERS, MEDALLIUM, MEDALLIUM_RULES,
                   MEDALLIUM_SHARED, NEEDS, POOL, PROGRESSION, SHOP_FLAGS,
                   STARTER, STARTER_GRANTS, STORY_WATCH, WATCH_COPIES,
                   WATCH_ITEM, WATCH_RULES)
from .data import TRAPS
from .data import MIN_AP_VERSION, WORLD_VERSION
from .data import ALT_RULES
from .data import MAP_COSTS, MAP_NEEDS, MEDAL_GIFTS, QUEST_YOKAI
from .data import QUEST_LOCATIONS
from .data import FUSION_ACCESS, FUSION_TIME, FUSION_YOKAI, MAP_NAMES
from .data import DAILY_BELLS, DAILY_FIGHTS
from .data import QUEST_ONLY_KEYS
from .data import SCENE_OBJECTS
from .data import EXCITEMENT_COIN, GOAL_TOKENS
from .data import NIGHT_CREATURES, CREATURE_PLACES
from .data import BOSSES
from .data import BOSS_RANDO
from .data import INFERNO
from .data import MUSIC
from .options import YW1DeathLink
from .options import (AllBefriendingPossibilities, BefriendGuarantee,
                      BefriendRate, ChangeTimeTrapWeight, ExperienceRate,
                      MoneyRate,
                      InfiniteStamina, ItemNotifications, MirapoFirstVisit,
                      MirapoWarpButton, SkipCutscenes, SwapEverywhere,
                      StartWithBicycle, TerrorTimeTrapWeight, TrapPercentage,
                      YokaiWatchOptions)
from .options import AreaInLogicFromChapter, RandomizeWarp
from .options import RandomizeMusic
from .options import LensSpeed
from . import warp_logic


_WARP_DATA = None


def warp_data() -> dict:
    """the door model (warp_data.json, make_warp_data.py), read once"""
    global _WARP_DATA
    if _WARP_DATA is None:
        _WARP_DATA = json.loads(pkgutil.get_data(__name__, "warp_data.json"))
    return _WARP_DATA


CLIENT_NAME = "Yo-kai Watch 1 Client"
# YStR's YAML entries -> the parts randomise_yokai.py shuffles
STATUS_PART = {"Rank": "rank", "Befriend Rate": "befriend",
               "Tribe": "tribe", "Rarity": "rarity"}
# Skip Cutscenes' categories ([All] = these), as make_cutscene_skip.py
# files the events
SKIP_CATEGORIES = ("Story", "Side Stories", "Quests", "Terror Time")
BICYCLE = "Bicycle"
PATCH_ENDING = ".apyw1"


PROJECT_MARKER = "yokai_watch_1.project.txt"


def project_marker():
    """The project's folder, left beside the apworld when it was installed.

    An INSTALLED apworld sits in `custom_worlds`, which is nowhere near the
    project that holds the client - so walking up finds nothing, and that is
    exactly what went wrong: the client button in a normal Archipelago did
    nothing at all, silently, because the client could not be found.

    `make_apworld.py --install` writes this file next to the .apworld with the
    project's path in it. One line of text, and the apworld stops caring where
    it was copied to.
    """
    here = os.path.dirname(os.path.abspath(__file__))
    for _ in range(4):
        parent = os.path.dirname(here)
        if parent == here:
            break
        here = parent
        marker = os.path.join(here, PROJECT_MARKER)
        if os.path.isfile(marker):
            try:
                with open(marker, encoding="utf-8") as f:
                    root = f.read().strip()
            except OSError:
                return None
            return root if os.path.isdir(root) else None
    return None


def client_folder():
    """ap/client, LOOKED FOR rather than computed.

    Three ways, in order: YW1_CLIENT names the client file outright; the world
    is loaded from inside the project, as a folder in worlds/ or as a .apworld
    beside it - two different depths, hence the walk; or it was installed
    somewhere else entirely and the marker says where the project is.
    """
    override = os.environ.get("YW1_CLIENT")
    if override:
        return (os.path.dirname(override) if os.path.isfile(override)
                else None)
    here = os.path.dirname(os.path.abspath(__file__))
    for _ in range(7):
        parent = os.path.dirname(here)
        if parent == here:
            break
        here = parent
        if os.path.isfile(os.path.join(here, "client", "ap_client.py")):
            return os.path.join(here, "client")
    root = project_marker()
    if root:
        folder = os.path.join(root, "ap", "client")
        if os.path.isfile(os.path.join(folder, "ap_client.py")):
            return folder
    return bundled_client()


def runtime_home():
    """Where the client the apworld carries is unpacked: a folder of the
    player's own, which also keeps the client's state (what it handed over,
    which save it is bound to, the game's paths)."""
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, "YokaiWatch1Archipelago")


def runtime_version():
    """The version of the client this apworld carries (runtime/manifest.json),
    or None."""
    try:
        raw = pkgutil.get_data(__name__, "runtime/manifest.json")
        return json.loads(raw)["version"] if raw else None
    except Exception:
        return None


def bundled_client():
    """The client carried inside the apworld (runtime/), unpacked.

    2026-11-29, ANT: installing is "drag the apworld onto the Launcher" and
    nothing else, so the apworld must not need the project beside it. The
    files are written again only when the apworld is a different version
    (runtime/manifest.json), and only those files: the client's own state
    beside them (granted.json, save_binding.json, setup.json, ...) is never
    among them, so an update keeps it.
    """
    try:
        raw = pkgutil.get_data(__name__, "runtime/manifest.json")
    except Exception:
        raw = None
    if not raw:
        return None
    manifest = json.loads(raw)
    home = runtime_home()
    stamp = os.path.join(home, "version.txt")
    try:
        with open(stamp, encoding="utf-8") as f:
            current = f.read().strip()
    except OSError:
        current = None
    folder = os.path.join(home, "ap", "client")
    if current != manifest["version"] or not os.path.isfile(
            os.path.join(folder, "ap_client.py")):
        try:
            for rel in manifest["files"]:
                data = pkgutil.get_data(__name__, f"runtime/{rel}")
                target = os.path.join(home, *rel.split("/"))
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with open(target, "wb") as f:
                    f.write(data)
            with open(stamp, "w", encoding="utf-8") as f:
                f.write(manifest["version"])
        except Exception as error:
            logging.error("%s: the bundled client could not be unpacked "
                          "into %s (%s)", CLIENT_NAME, home, error)
            return None
    return folder if os.path.isfile(os.path.join(folder, "ap_client.py"))         else None


def yokai_tools():
    """randomise_yokai, from the project or from the client the apworld
    carries (unpacked, so it can read its tables), or None."""
    client = client_folder()
    if not client:
        return None
    tools = os.path.join(os.path.dirname(client), "tools")
    if not os.path.isfile(os.path.join(tools, "randomise_yokai.py")):
        return None
    if tools not in sys.path:
        sys.path.append(tools)
    import importlib
    return importlib.import_module("randomise_yokai")


def client_path():
    """The client's own file, or None if the project cannot be found."""
    folder = client_folder()
    return os.path.join(folder, "ap_client.py") if folder else None


def client_python(path):
    """The interpreter that has the client's own dependencies.

    The project's venv if it is there. The Launcher may be a frozen
    Archipelago, or a second venv that exists only to run the GUI, and neither
    has websockets - a client started with the wrong interpreter dies on an
    import, which tells the player nothing.
    """
    root = os.path.dirname(os.path.dirname(os.path.abspath(path)))
    # The project has more than one venv - the tools' own, and the one beside
    # Archipelago - and the client runs on either, so the first that exists
    # wins. The Launcher's venv is deliberately NOT among them: it carries
    # kivy, not websockets.
    for parts in ((".venv", "Scripts", "python.exe"),
                  (".venv", "bin", "python"),
                  ("archipelago", ".venv", "Scripts", "python.exe"),
                  ("archipelago", ".venv", "bin", "python")):
        candidate = os.path.join(root, *parts)
        if os.path.exists(candidate):
            return candidate
    return sys.executable if not getattr(sys, "frozen", False) else "python"


def launch_client(*args):
    """Start the client: Archipelago's own window, with our game side in it.

    In a process of its own, because `kvui` asserts that kivy has not been
    imported yet and in the Launcher it has. The console client stays as a
    fallback - if the window cannot be built, a player should still be able to
    install a patch and play.
    """
    try:
        from .client import launch
    except Exception:
        # 2026-11-28: "bad local file header" - the .apworld was reinstalled
        # while the Launcher kept running, and the zip's table it read at
        # start no longer matches the file. Forget it and read it again.
        import importlib
        importlib.invalidate_caches()
        try:
            from .client import launch
        except Exception as error:
            logging.error("%s: the window could not be loaded (%s), "
                          "starting the console client", CLIENT_NAME, error)
            launch_console_client(*args)
            return
    launch_subprocess(launch, name="YW1Client", args=args)


def launch_console_client(*args):
    """The client in a plain console, on the project's own interpreter.

    What this was before the window existed, and what runs if the window
    cannot: a separate process rather than an import, because it lives outside
    the Archipelago tree.
    """
    path = client_path()
    if not path:
        logging.error("%s: ap_client.py not found. Start it by hand, or "
                      "give its path in the YW1_CLIENT variable.",
                      CLIENT_NAME)
        return
    command = [client_python(path), path, *args]
    logging.info("%s: %s", CLIENT_NAME, " ".join(command))
    try:
        subprocess.Popen(command, cwd=os.path.dirname(path),
                         creationflags=getattr(subprocess,
                                               "CREATE_NEW_CONSOLE", 0))
    except OSError as error:
        logging.error("%s: cannot start: %s", CLIENT_NAME, error)


# A world module can be imported more than once in a session - the folder in
# worlds/ and the .apworld beside it are two sources - and a component appended
# twice shows up twice in the Launcher.
if not any(c.display_name == CLIENT_NAME for c in components):
    components.append(Component(
        CLIENT_NAME, func=launch_client, component_type=Type.CLIENT,
        game_name="Yo-kai Watch 1", supports_uri=True,
        # Opening a .apyw1 - from the Launcher's Open Patch, or by handing one
        # to the Launcher - routes it here, and the client installs it.
        file_identifier=SuffixIdentifier(PATCH_ENDING),
        description="Install a .apyw1 and connect Yo-kai Watch 1 running in "
                    "Azahar to a multiworld."))


def fix_scroll_effect():
    """Stop every click in the Launcher printing a traceback.

    Archipelago's `data/client.kv` asks its scroll boxes for kivy's plain
    `ScrollEffect`, and those boxes are kivymd's `MDScrollView`, whose
    `on_touch_up` calls `effect_x.reset_scale()` unconditionally - a method
    only kivymd's own stretch effect has. Both the published kivymd and the
    commit Archipelago pins do it, so a mouse-up over any scrolling area logs
    `AttributeError: 'ScrollEffect' object has no attribute 'reset_scale'`.

    Nothing about this is ours - it hits the Launcher and every client - but
    it is applied from here so that the window works as shipped, with no
    special launcher in front of it. The no-op is the right body: a
    `ScrollEffect` does no scaling, so it has nothing to reset.

    Only inside a window. Generation, a server and the tests never import
    kivy, and a world has no business pulling it in.
    """
    if "kivy" not in sys.modules:
        return False
    from kivy.effects.scroll import ScrollEffect
    if hasattr(ScrollEffect, "reset_scale"):
        return False
    ScrollEffect.reset_scale = lambda self, *args: None
    return True


fix_scroll_effect()


class YokaiWatchPatch(APPatch):
    """What a seed hands the player: the mod, as differences, plus its choices.

    It carries no game data. For every archive member the mod replaces there is
    a bsdiff4 delta from the member as the game ships it, with the sha256 of
    both ends, so the client rebuilds the mod out of the player's OWN copy and
    can prove it got the right bytes. The deltas are the same for every seed -
    141 KiB of them - and what a seed decides, which Yo-kai stand where, rides
    along as four numbers rather than as patched tables.

    `procedure` stays "custom": Archipelago's own Patch.py makes one file out
    of one file, and this makes a 368 MiB archive out of 20835 members. The
    client applies it.
    """

    game = "Yo-kai Watch 1"
    patch_file_ending = PATCH_ENDING
    result_file_ending = ".fa"

    def __init__(self, *args: Any, data: dict | None = None,
                 **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.data = data or {}

    def write_contents(self, opened_zipfile: zipfile.ZipFile) -> None:
        super().write_contents(opened_zipfile)
        opened_zipfile.writestr("yw1.json",
                                json.dumps(self.data, indent=1,
                                           sort_keys=True))
        # The bundle is listed by its own index rather than by walking a
        # folder: inside a .apworld there is no folder to walk.
        raw = pkgutil.get_data(__name__, "mod/index.json")
        if raw is None:
            raise FileNotFoundError(
                "mod/index.json missing from the apworld: run "
                "ap/tools/mod_bundle.py then make_apworld.py")
        opened_zipfile.writestr("mod/index.json", raw)
        index = json.loads(raw)
        for name in sorted(index["files"]):
            member = f"mod/{name}.bsdiff4"
            delta = pkgutil.get_data(__name__, member)
            if delta is None:
                raise FileNotFoundError(f"{member} missing from the apworld")
            # Already compressed; deflating a delta again only costs time.
            opened_zipfile.writestr(member, delta,
                                    compress_type=zipfile.ZIP_STORED)
        # Skip Cutscenes: only the emptied event scripts of the categories
        # this YAML chose, under their own index (mod_bundle.CUT_INDEX)
        chosen = set(self.data.get("skip_cutscenes") or ())
        if chosen:
            raw = pkgutil.get_data(__name__, "mod/cutscenes.json")
            if raw is None:
                raise FileNotFoundError("mod/cutscenes.json missing from the "
                                        "apworld: run make_cutscene_skip.py "
                                        "then mod_bundle.py")
            cuts = json.loads(raw)
            cuts["files"] = {n: r for n, r in cuts["files"].items()
                             if r["category"] in chosen}
            opened_zipfile.writestr("mod/cutscenes.json",
                                    json.dumps(cuts, indent=1, sort_keys=True))
            for name in sorted(cuts["files"]):
                member = f"mod/{name}.bsdiff4"
                delta = pkgutil.get_data(__name__, member)
                if delta is None:
                    raise FileNotFoundError(f"{member} missing from the "
                                            f"apworld")
                opened_zipfile.writestr(member, delta,
                                        compress_type=zipfile.ZIP_STORED)
        # Boss Randomization: the built battle scripts (second Slimamander
        # copies, the empty one), under their own index (mod_bundle)
        if self.data.get("boss_plan"):
            raw = pkgutil.get_data(__name__, "mod/boss_scripts.json")
            if raw is None:
                raise FileNotFoundError("mod/boss_scripts.json missing from "
                                        "the apworld: run make_boss_rando.py "
                                        "then mod_bundle.py")
            opened_zipfile.writestr("mod/boss_scripts.json", raw)
            for name in sorted(json.loads(raw)["files"]):
                member = f"mod/{name}.bsdiff4"
                delta = pkgutil.get_data(__name__, member)
                if delta is None:
                    raise FileNotFoundError(f"{member} missing from the "
                                            f"apworld")
                opened_zipfile.writestr(member, delta,
                                        compress_type=zipfile.ZIP_STORED)


class YokaiWatchItem(Item):
    game = "Yo-kai Watch 1"


class YokaiWatchLocation(Location):
    game = "Yo-kai Watch 1"


class YokaiWatchWeb(WebWorld):
    theme = "grass"
    # The YAML's sections. Only the ones ANT named; everything else stays in
    # Archipelago's default "Game Options".
    option_groups = [
        OptionGroup("Quality of Life", [StartWithBicycle,
                                        ItemNotifications,
                                        BefriendRate, ExperienceRate,
                                        MoneyRate,
                                        AllBefriendingPossibilities,
                                        BefriendGuarantee,
                                        InfiniteStamina, LensSpeed,
                                        MirapoFirstVisit,
                                        MirapoWarpButton,
                                        SwapEverywhere,
                                        SkipCutscenes, RandomizeMusic]),
        OptionGroup("Randomize Warp", [RandomizeWarp,
                                       AreaInLogicFromChapter]),
        OptionGroup("Traps", [TrapPercentage, TerrorTimeTrapWeight,
                              ChangeTimeTrapWeight]),
        OptionGroup("Death Link", [YW1DeathLink]),
    ]
    tutorials = [Tutorial(
        "Multiworld Setup Guide",
        "A guide to playing Yo-kai Watch 1 with Archipelago.",
        "English", "setup_en.md", "setup/en",
        ["ANT"],
    )]


class YokaiWatchWorld(World):
    """Yo-kai Watch 1 for the Nintendo 3DS, played through the Azahar emulator."""

    game = "Yo-kai Watch 1"
    web = YokaiWatchWeb()
    options_dataclass = YokaiWatchOptions
    options: YokaiWatchOptions
    location_name_to_id = LOCATION_NAME_TO_ID
    item_name_to_id = ITEM_NAME_TO_ID
    # Where a run starts, which is NOT chapter 1: chapter 1 is left vanilla and
    # has no region, so naming it here made every sweep raise KeyError the
    # moment a rule was evaluated. Taken from the data instead of written down,
    # so it follows if the first randomised chapter ever moves.
    origin_region_name = f"Chapter {min(set(CHAPTERS) | set(GATES))}"

    def create_regions(self) -> None:
        # One region per chapter, chained in order. A location sits in the
        # chapter its area first opens in, so nothing can be placed somewhere
        # the player cannot have reached yet.
        order = sorted(set(CHAPTERS) | set(GATES))
        regions = {}
        for chapter in order:
            region = Region(f"Chapter {chapter}", self.player, self.multiworld)
            self.multiworld.regions.append(region)
            regions[chapter] = region

        excluded = set(EXCLUDED)
        # Chest Sanity / Shop Sanity off: those places are the base game's in
        # the game itself (the installer leaves their tables vanilla), so they
        # are not locations at all and report nothing. A vanilla item the
        # logic needs - the Old Mansion Key, in a chest - stays as an EVENT
        # where its chest is, so the logic still knows when it can be had.
        self.vanilla_places = {}
        if not self.options.chest_sanity.value:
            self.vanilla_places.update(CHESTS)
        if not self.options.shop_sanity.value:
            self.vanilla_places.update(SHOPS)
        if not self.options.quest_sanity.value:
            self.vanilla_places.update(QUESTS)
        # Quest Filler Percentage (ANT, 2026-12-05: "the logic of most quests
        # is very good, no reason to keep them apart"): the quest checks hold
        # anything, but this share of them, drawn, holds filler only.
        quests = sorted(n for n in QUEST_LOCATIONS
                        if n in LOCATIONS and n not in self.vanilla_places)
        want = -(-len(quests) * self.options.quest_filler_percentage.value
                 // 100)
        self.quest_filler = set(self.random.sample(quests,
                                                   min(len(quests), want)))
        excluded = (excluded - set(quests)) | self.quest_filler
        self.vanilla_events = {}
        early_inferno = set(INFERNO["locations"]) if self.inferno_early()             else set()
        for name, (code, _game_id, chapter) in LOCATIONS.items():
            # Early Infinite Inferno: its chests from chapter 4, with the
            # Shack Key (NEEDS) - that is all they ask
            if name in early_inferno:
                chapter = min((c for c in order if c >= INFERNO["chapter"]),
                              default=chapter)
            region = regions[chapter]
            # Randomize Warp: a chest or a shop line is wherever its doors
            # are (its rule, set_rules); a quest, a person, a story reward
            # keeps its own chapter on top of its place
            if self.warp_graph is not None and (name in CHESTS
                                                or name in SHOPS):
                region = regions[order[0]]
            if name in self.vanilla_places:
                item = self.vanilla_places[name]
                if item in PROGRESSION:
                    event = YokaiWatchLocation(self.player, f"{name} (vanilla)",
                                               None, region)
                    event.place_locked_item(YokaiWatchItem(
                        item, ItemClassification.progression, None,
                        self.player))
                    region.locations.append(event)
                    self.vanilla_events[name] = event.name
                continue
            location = YokaiWatchLocation(self.player, name, code, region)
            # Script rewards answer to quests, phases, the clock and the Watch
            # rank, none of which the region model knows about. Reaching the map
            # does not mean you can take the reward, so nothing the seed depends
            # on may go there. Chests have no such conditions.
            if name in excluded:
                location.progress_type = LocationProgressType.EXCLUDED
            region.locations.append(location)

        self.create_medallium(order, regions)
        # A quest whose Yo-kai has no way at all on this seed holds filler
        # only (2026-12-19: ANT's room had his Pretty Rib behind Peckpocket,
        # which stood nowhere). build_medal_paths has just run.
        self.impossible_quests = set()
        if self.medal_info is not None:
            self.impossible_quests = {
                name for name, indexes in QUEST_YOKAI.items()
                if not all(self.medal_paths_all.get(i) for i in indexes)}
            for region in regions.values():
                for location in region.locations:
                    if location.name in self.impossible_quests:
                        location.progress_type = LocationProgressType.EXCLUDED
        self.create_creatures(order, regions)
        self.create_bosses(order, regions)

        # Leaving a chapter needs every gated item up to and including it, so
        # the requirements accumulate down the chain - and the Watch rank of
        # any lock the story itself walks through (STORY_WATCH: the
        # Construction Site in chapter 7, the Nocturne Hospital in 10).
        self.chapter_order = order
        required: list = []
        for earlier, later in zip(order, order[1:]):
            required = required + list(GATES.get(earlier, []))
            watch = max((n for c, n in STORY_WATCH.items() if c < later),
                        default=0)
            regions[earlier].connect(
                regions[later], f"Chapter {earlier} to {later}",
                self.edge_rule(tuple(required), watch, later - 1))

        finale = Region("Finale", self.player, self.multiworld)
        self.multiworld.regions.append(finale)
        everything = tuple(required + list(GATES.get(order[-1], [])))
        regions[order[-1]].connect(
            finale, "Finale",
            self.edge_rule(everything, max(STORY_WATCH.values(), default=0),
                           order[-1] - 1))

        # The goal conditions, each an event. McKraken and Wobblewok are
        # chapter 11 fights, filed where the whole of chapter 11 has been
        # played; the Medallium count where everything is open.
        goal_region = regions.get(GOAL_CHAPTER, regions[order[-1]])
        self.goal_events = []
        for goal in self.goal_conditions():
            label = GOAL_LABELS[goal]
            region = finale if goal == "medallium" else goal_region
            event = YokaiWatchLocation(self.player, f"Goal: {label}", None,
                                       region)
            event.place_locked_item(YokaiWatchItem(
                f"{label} goal", ItemClassification.progression, None,
                self.player))
            if goal == "wobblewok":
                # he stands at the bottom of the Infinite Inferno, which
                # nothing asked for here before (2026-12-20)
                row = next(r for r in BOSSES.values()
                           if r[1] in GOAL_BOSSES[goal])
                event.access_rule = self.boss_rule(row[4], row[5], row[0])
            region.locations.append(event)
            self.goal_events.append(f"{label} goal")

    def edge_rule(self, items: tuple, watch: int, done: int = 0):
        """A chapter edge: the story's keys, and the Watch rank its locks ask.
        Randomize Warp: the chapters before it finished on the seed's doors
        (warp_logic: each phase at its place, its lock at its rank, each
        chapter's keys) - `done` of them - in place of the rank."""
        player = self.player
        if self.warp_graph is not None:
            return lambda state: (state.has_all(items, player)
                                  and self.warp_result(state).done >= done)
        if not items and not watch:
            return None
        return lambda state: (state.has_all(items, player)
                              and state.has(WATCH_ITEM, player, watch))

    def warp_result(self, state):
        """Randomize Warp: what the items of this state reach on the seed's
        doors (warp_logic.Result), worked out once per set of the items that
        matter to it"""
        player = self.player
        key = (state.count(WATCH_ITEM, player),) + tuple(
            state.has(i, player) for i in self.warp_items)
        res = self._warp_cache.get(key)
        if res is None:
            items = {i for i, held in zip(self.warp_items, key[1:]) if held}
            res = self.warp_graph.progress(min(key[0], 5), items)
            self._warp_cache[key] = res
        return res

    def warp_spoiler(self) -> list:
        """Randomize Warp: [[from map, from door, to map, to door, from
        label, to label, base game label], ...], door numbers as the door
        tool counts them (1-based, the map's MAP_JUMP order); the last says
        where the door leads in the base game (ANT, 2026-12-15)"""
        if not self.warp_links:
            return []
        data = warp_data()
        out = []

        def label(end):
            m, _d = end.split("|", 1)
            name = data["maps"][m]["name"]
            n = data["numbers"].get(end, "?")
            # Yo-kai World's lift has no number (warp_patch.LIFT)
            text = f"{name}, " + ("the lift" if n == "lift" else f"door {n}")
            # the map this door leads to in the base game (ANT, 2026-12-17)
            base = data["partner"].get(end)
            to = data["maps"].get(base.split("|")[0], {}).get("name")                 if base else None
            if to:
                text += f" (to {to})"
            return text
        for x, y in sorted(self.warp_links.items()):
            mx, dx = x.split("|", 1)
            my, dy = y.split("|", 1)
            base = data["partner"].get(x)
            out.append([mx, dx, my, dy, label(x), label(y),
                        label(base) if base else "?"])
        return out

    def warp_routes(self) -> dict:
        """Randomize Warp: {location code: "route: Uptown Springdale door 9
        -> The Catwalk door 2 -> Banter Bakery"} - the fewest doors from
        Uptown to the check's place on this seed, every item in hand, Watch
        rank S, all by day or all by night (whichever is shorter)"""
        if self.warp_graph is None:
            return {}
        g = self.warp_graph
        data = warp_data()
        names = {m: v["name"] for m, v in data["maps"].items()}
        best, _maps = self.route_search()
        out = {}
        for name, (code, game_id, _chapter) in LOCATIONS.items():
            spots = g.check_spots.get(str(game_id))
            if not spots:
                continue
            reached = [s for s in spots if s in best]
            if not reached:
                continue
            spot = min(reached, key=lambda s: len(best[s]))
            out[code] = self.route_text(best[spot],
                                        names.get(spot.split("|")[0], ""))
        return out

    def warp_model(self) -> dict:
        """warp_data as this player's child sees it (Character: Katie
        starts from her house, walks her phases); Early Infinite Inferno:
        the Inferno and Prayer's Peak Tunnel are places of chapter 4"""
        if getattr(self, "_warp_model", None) is None:
            data = warp_data()
            if self.inferno_early():
                data = dict(data)
                data["maps"] = {
                    m: (dict(v, chapter=min(v["chapter"],
                                            INFERNO["chapter"]))
                        if self.inferno_map(m) else v)
                    for m, v in data["maps"].items()}
            self._warp_model = warp_logic.with_character(
                data, self.character_name())
        return self._warp_model

    def inferno_early(self) -> bool:
        """Early Infinite Inferno is on"""
        return bool(self.options.early_infinite_inferno.value)

    @staticmethod
    def inferno_map(area) -> bool:
        """a map of the Infinite Inferno, or the tunnel its shack is in"""
        m = (area or "").split("@", 1)[0]
        return m.startswith(INFERNO["prefix"]) or m == INFERNO["tunnel"]

    def map_costs(self, area) -> list:
        """[(chapter, Watch count)]: the ways a map opens in logic (no warp);
        Early Infinite Inferno: its circles at chapter 4"""
        costs = MAP_COSTS[area]
        if self.inferno_early() and area.startswith(INFERNO["prefix"]):
            return [(min(c, INFERNO["chapter"]), r) for c, r in costs]
        return costs

    @staticmethod
    def map_needs(area) -> tuple:
        """the keys a map asks for (no warp): every circle of the Inferno
        the Shack Key, the 8th too (the table only knew seven)"""
        needs = tuple(MAP_NEEDS.get(area, ()))
        if area.startswith(INFERNO["prefix"]) and INFERNO["key"] not in needs:
            needs += (INFERNO["key"],)
        return needs

    def music_plan(self) -> list:
        """Randomize Music: [[target, source], ...], each pool (looping,
        one-shot, jingles) shuffled in itself; [] off"""
        if not self.options.randomize_music.value:
            return []
        if getattr(self, "_music", None) is None:
            rng = random.Random(self.random.getrandbits(64))
            out = []
            for kind in sorted(MUSIC):
                names = list(MUSIC[kind])
                order = names[:]
                rng.shuffle(order)
                out += [[t, s] for t, s in zip(names, order) if t != s]
            self._music = out
        return self._music

    def character_name(self) -> str:
        return "katie" if self.options.character.value == 1 else "nate"

    def route_text(self, path, target) -> str:
        """"route: Uptown Springdale door 9 -> ... -> <target>" """
        data = self.warp_model()
        names = {m: v["name"] for m, v in data["maps"].items()}
        home = tuple(data["start"][0])[0]
        # from Uptown: the house's way out goes without saying
        steps = list(path[1:] if path and path[0].startswith(home + "|")
                     else path)
        # ANT, 2026-12-17: "door 10" alone says nothing in the game - each
        # door also names the map it leads to in the base game, which is
        # how the player knows it ("the door to The Catwalk")
        partner = data.get("partner") or warp_data().get("partner", {})

        def hop(k):
            n = data["numbers"].get(k, "?")
            text = (f"{names.get(k.split('|')[0], k)} "
                    + ("the lift" if n == "lift" else f"door {n}"))
            base = partner.get(k)
            if base:
                text += f" (to {names.get(base.split('|')[0], '?')})"
            return text
        hops = [hop(k) for k in steps]
        return "route: " + " -> ".join(hops + [target]) if hops             else f"route: {target}"

    def route_search(self):
        """({spot: doors taken}, {map: doors taken}): the fewest doors from
        the house to every place and map, every item in hand, rank S, all
        by day or all by night"""
        if getattr(self, "_routes", None) is not None:
            return self._routes
        g = self.warp_graph
        data = self.warp_model()
        items = set(g.items)
        start = [tuple(s) for s in data["start"]]
        best, best_map = {}, {}
        for night in (False, True):
            seen = {n: () for n in start}
            todo = list(start)
            while todo:
                nxt_todo = []
                for m, e in todo:
                    path = seen[(m, e)]
                    if m not in best_map or len(path) < len(best_map[m]):
                        best_map[m] = path
                    doors, spots = g.closure(m, e, 5, night, items)
                    for s in spots:
                        if s not in best or len(path) < len(best[s]):
                            best[s] = path
                    for d in sorted(doors):
                        key = f"{m}|{d}"
                        gate = g.door_items.get(key)
                        if gate and not all(i in items for i in gate):
                            continue
                        to = g.lands.get(key)
                        if not to or to in seen or                                 to[1] not in g.entries.get(to[0], ()):
                            continue
                        seen[to] = path + (key,)
                        nxt_todo.append(to)
                todo = nxt_todo
        self._routes = (best, best_map)
        return self._routes

    def warp_gates(self):
        """Randomize Warp: {"rows": the places' refusals, "moves": [[door,
        door whose place it now opens, Watch Lock rank, walk-in]]} for the
        installer (warp_patch.move_places), None without the option"""
        if not self.warp_links:
            return None
        data = warp_data()
        pockets = data.get("pockets", {})
        moves = []
        mirrors = data.get("mirrors") or {}
        for x, y in sorted(self.warp_links.items()):
            # a telemirror runs no trigger: nothing of a place's follows it
            if x in mirrors.get("in", {}) or x in mirrors.get("out", ()):
                continue
            exit_ = data["exits"].get(x)
            walk = bool(exit_ and exit_[2] is not None)
            moves.append([x, data["partner"][y], pockets.get(y, 0), walk])
        # and the story's door rows, which follow their place the same way
        # (warp_patch.move_story, ANT 2026-12-24: Eddie's house)
        return {"rows": data.get("place_rows", []), "moves": moves,
                "story": data.get("story_doors", []),
                # the museum's telemirrors, rewritten in their maps' scripts
                "mirrors": mirrors.get("scripts", {})}

    def write_spoiler(self, spoiler_handle) -> None:
        if not self.warp_links:
            return
        spoiler_handle.write(f"\n\nRandomize Warp ({self.player_name}):\n")
        for row in self.warp_spoiler():
            a, b, base = row[4], row[5], row[6]
            spoiler_handle.write(f"    {a} -> {b}   [base game: {base}]\n")

    def creature_maps_ok(self, name) -> bool:
        """Randomize Warp: one of the maps the species lives on is reached
        on this seed's doors, everything in hand (else its base-game rule
        is kept: a map the door model has no door to)"""
        full = self.warp_graph.progress(5, set(self.warp_graph.items))
        return any(self.warp_graph.map_ok(full, m, bool(n), places=False)
                   for m, n in CREATURE_PLACES.get(name, ()))

    def warp_check(self, state, game_id: int):
        """Randomize Warp: the check's place reached on the seed's doors
        (and, for a quest's, every step of the quest); True for a check the
        door model has no place for"""
        res = self.warp_result(state)
        ok = self.warp_graph.check_ok(res, game_id)
        return True if ok is None else ok

    def chapter_reached(self, state, chapter: int) -> bool:
        """Has the player got as far as this chapter (its first region)?"""
        target = min((c for c in self.chapter_order if c >= chapter),
                     default=self.chapter_order[-1])
        return state.can_reach_region(f"Chapter {target}", self.player)

    def watch_ok(self, state, pairs: tuple) -> bool:
        """Any one (chapter, watch count) of a location's routes, in logic."""
        return any(state.has(WATCH_ITEM, self.player, count)
                   and self.chapter_reached(state, chapter)
                   for chapter, count in pairs)

    def goal_boss(self) -> str:
        return "wobblewok" if self.options.goal_boss.value == 1 else "mckraken"

    def goal_conditions(self) -> list:
        """The goal's event conditions: the boss, always (ANT, 2026-12-03),
        and the Medallium count when it is on. The Goal Items are counted
        apart (goal_token)."""
        on = [self.goal_boss()]
        oni = self.options.goal_oni.current_key
        if oni != "none":
            on.append(oni)
        if self.options.goal_medallium.value:
            on.append("medallium")
        return on

    def goal_token(self):
        """The boss's own token (Torn Ofuda / Blossoming Petals) when Goal
        Items is on, else None."""
        if not self.options.goal_items.value:
            return None
        return GOAL_TOKENS[self.goal_boss()]

    def goal_items_required(self) -> int:
        return min(self.options.goal_items_required.value,
                   self.options.goal_items_placed.value)

    def check_classes(self) -> dict:
        """game id -> "p" (progression) or "u" (useful) for every check of
        this world holding such an item, anyone's. The rest show filler.

        ANT, 2026-11-27: the coin a check hands over says what it holds -
        Five-Star Coin for progression, Special Coin for useful, Dancing Star
        otherwise. Only known after the fill, hence computed here for the
        patch (the installer swaps the coins in the tables) and the slot data
        (the client sets the flags the scripts choose by).

        "Progression" here is what the END of the game needs, ANT's word the
        same day: for this world's items GOAL_ITEMS (the story's keys and the
        Watch ranks), every other logic item - the Illusion Blade, a quest's
        hand-overs - shows Special. Another game's item is judged by its own
        world's classification, the only thing known about it.
        """
        if getattr(self, "_classes", None) is not None:
            return self._classes
        out = {}
        for name, (_code, game_id, _chapter) in LOCATIONS.items():
            try:
                item = self.multiworld.get_location(name, self.player).item
            except KeyError:
                continue                     # a vanilla place, not a check
            if item is None:
                continue
            ours = item.player == self.player and item.game == self.game
            if item.advancement and (not ours or item.name in GOAL_ITEMS):
                out[str(game_id)] = "p"
            elif ours and item.advancement:
                out[str(game_id)] = "u"
            elif item.useful:
                out[str(game_id)] = "u"
        self._classes = out
        return out

    def vanilla_data(self) -> dict:
        return {"chests": not self.options.chest_sanity.value,
                "shops": not self.options.shop_sanity.value,
                "quests": not self.options.quest_sanity.value}

    def goals_required(self) -> int:
        """Every condition: the boss, the Medallium count, the Goal Items."""
        return len(self.goal_conditions()) + bool(self.goal_token())

    def medallium_trigger(self) -> str:
        return ("seen" if self.options.medallium_trigger.value == 1
                else "befriended")

    def create_medallium(self, order, regions) -> None:
        """Medallium Sanity: one location per Yo-kai page.

        Each entry goes into the chapter medallium_data.py dated it to: the
        earliest chapter its Yo-kai can be met in the wild IN THE BASE GAME
        with the Watch rank it needs, or the chapter whose script hands it
        over. That date is only true of the base game, so it is made true of
        the seed afterwards: every wild entry that ends up holding a
        progression or useful item is listed in the patch, and the randomiser
        leaves that Yo-kai exactly as the base game had it.

        An entry that cannot be dated (evolution, fusion, legendary, ...) is
        EXCLUDED, filler only, and sits in the post-game. On top of those the
        YAML's percentage is drawn among the dated ones.
        """
        self.medallium_locations = {}
        self.build_medal_paths()
        if not self.options.medallium_sanity.value:
            return
        if self.medal_info is not None:
            self.create_medallium_seeded(order, regions)
            return
        rules = MEDALLIUM_RULES[self.medallium_trigger()]
        names = sorted(MEDALLIUM)
        dated = [n for n in names
                 if rules[MEDALLIUM[n][1]][1] in ("wild", "given")]
        # Rounded up: never less filler than the YAML asked for.
        want = -(-len(names) * self.options.medallium_filler_percentage.value
                 // 100)
        undated = len(names) - len(dated)
        drawn = set(self.random.sample(dated,
                                       min(len(dated), max(0, want - undated))))
        for name in names:
            code, index = MEDALLIUM[name]
            chapter, kind, extra, _watch = rules[index]
            # Early Infinite Inferno: met first in the Inferno (its key is
            # what the entry asks for) -> from chapter 4 with that key
            if self.inferno_early() and kind == "wild" and                     INFERNO["key"] in extra and chapter > INFERNO["chapter"]:
                chapter = INFERNO["chapter"]
            # The first region at or after that chapter; chapter 1 has none
            # because it is played vanilla, so it lands in the first.
            target = min((c for c in order if c >= chapter), default=order[-1])
            location = YokaiWatchLocation(self.player, name, code,
                                          regions[target])
            filler_only = kind not in ("wild", "given") or name in drawn
            if filler_only:
                location.progress_type = LocationProgressType.EXCLUDED
            regions[target].locations.append(location)
            self.medallium_locations[name] = (index, kind, filler_only)

    def create_bosses(self, order, regions) -> None:
        """Boss Sanity: one location per boss Medallium page (BOSSES, from
        ANT's research/bosses.json).

        A story boss is fought to get past its chapter, so it waits for the
        chapter after (by then the chapter's own keys are held: none of them
        can sit on the boss that guards them). An optional boss is in logic
        from its own chapter. Night pushes it to chapter 5 at least.

        Filler only: the goal boss's pages (filed with the goal event, where
        chapter 11 has been played: ANT, "the end of the goal"), the "filler"
        kind (the Terror Time oni), and the YAML's count of the optional
        ones - the goal boss counting towards it when it is optional
        (Wobblewok).
        """
        self.boss_locations = {}
        if not self.options.boss_sanity.value:
            return
        # Boss Randomization (ANT, 2026-12-11): a boss's check takes the
        # logic of the fight it now stands in - Slimamander's fight put up
        # SV Snaggerjag, so SV Snaggerjag's page is in logic as Slimamander
        # was. Everything but the id and the page comes from that fight.
        bosses = dict(BOSSES)
        by_page = {row[1]: row for row in BOSSES.values()}
        place = {name: row[0] for name, row in BOSSES.items()}
        if self.boss_plan:
            pages = BOSS_RANDO["pages"]
            for name, row in BOSSES.items():
                fight = next((f for f, b in self.boss_plan.items()
                              if pages.get(b) == row[1]), None)
                there = by_page.get(pages.get(fight)) if fight else None
                if there is not None:
                    bosses[name] = row[:2] + there[2:]
                    place[name] = there[0]
        goal_pages = set(GOAL_BOSSES.get(self.goal_boss(), ()))
        goal_region = regions.get(GOAL_CHAPTER, regions[order[-1]])
        optional = sorted(n for n, b in bosses.items() if b[3] == "optional")
        already = [n for n in optional if bosses[n][1] in goal_pages]
        free = [n for n in optional if n not in already]
        want = self.options.optional_boss_filler_count.value - len(already)
        drawn = set(self.random.sample(free, max(0, min(len(free), want))))
        player = self.player
        early_fights = set(INFERNO["bosses"]) if self.inferno_early()             else set()
        for name, (code, page, chapter, kind, items, watch, night)                 in bosses.items():
            # Early Infinite Inferno: a fight of its circles (whoever Boss
            # Randomization put there) from chapter 4, with the Shack Key
            if place[name] in early_fights:
                chapter = min(chapter, INFERNO["chapter"])
            if kind == "story":
                chapter += 1
            if night:
                chapter = max(chapter, self.NIGHT_CHAPTER)
            target = min((c for c in order if c >= chapter),
                         default=order[-1])
            if page in goal_pages:
                target = next(c for c, r in regions.items()
                              if r is goal_region)
            location = YokaiWatchLocation(player, name, code, regions[target])
            rule = self.boss_rule(items, watch, place[name]
                                  if kind == "optional" else None)
            if rule is not None:
                location.access_rule = rule
            filler_only = (page in goal_pages or kind == "filler"
                           or name in drawn)
            if filler_only:
                location.progress_type = LocationProgressType.EXCLUDED
            regions[target].locations.append(location)
            self.boss_locations[name] = (page, filler_only)

    def boss_rule(self, items, watch, place=None):
        """what a boss's fight asks for, None for nothing. Randomize Warp: an
        optional one (`place`, its id in the door model) is walked to on the
        seed's doors, and a key that only opens a door on the base game's way
        (the Infinite Inferno's Shack Key) is that door's business (ANT,
        2026-12-20)"""
        player = self.player
        if self.warp_graph is not None and place is not None:
            roads = warp_data()["road_keys"]
            own = tuple(i for i in items if i not in roads)
            return lambda state: (state.has_all(own, player)
                                  and state.has(WATCH_ITEM, player, watch)
                                  and self.warp_check(state, place))
        if not items and not watch:
            return None
        return lambda state: (state.has_all(items, player)
                              and state.has(WATCH_ITEM, player, watch))

    NIGHT_CHAPTER = 5       # night opens once chapter 4 is finished

    def build_medal_paths(self) -> None:
        """Every way to fill each Medallium entry in THIS seed's world.

        A path is ("route", map, Watch count, night), ("gift", chapter, Watch
        count, items), ("from", base entry, chapter of its level) for an
        evolution, or ("seals",
        entries) for a legendary. `medal_paths` keeps only the paths that
        clear the YAML's two minimums (Medallium Minimum Chance / Befriend
        Chance); `medal_paths_all` keeps every one.
        """
        self.medal_paths, self.medal_paths_all = {}, {}
        self.fusion_items = set()
        self.fuse_wild = set()
        info = self.medal_info
        if info is None:
            return
        min_chance = self.options.medallium_minimum_chance.value
        min_friend = (self.options.medallium_minimum_befriend_chance.value
                      if self.medallium_trigger() == "befriended" else 0)
        item_names = {int(str(game_id), 16): name
                      for name, (_code, game_id) in ITEMS.items()}
        import importlib
        evo = importlib.import_module("evolutions")
        # Randomize Warp: a map none of whose Yo-kai places a door reaches
        # on this seed, everything in hand, is no way to meet anyone
        full = None
        if self.warp_graph is not None:
            full = self.warp_graph.progress(5, set(self.warp_graph.items))
        # the daily fights a Yo-kai stands in: medallium_logic.entries
        # names their battles - the plan's picks with YSpR (ANT, 2026-12-27:
        # randomized, in logic with each fight's own way in)
        who_of = {spec["battle"]: who for who, spec in DAILY_FIGHTS.items()}
        for index, e in info.items():
            every, kept = [], []
            fights = [who_of[b] for b in e.get("daily", ()) if b in who_of]
            # the daily fights' Yo-kai are a sure befriend wherever they are
            # met (their own class, randomise_yokai.daily_guarantee)
            friend = 100 if fights else e["befriend"]
            for who in fights:
                every.append(("daily", who))
                kept.append(("daily", who))
            for area, watch, night, chance in e["routes"]:
                if area not in MAP_COSTS:
                    continue
                if full is not None and                         not self.warp_graph.map_ok(full, area, night):
                    continue
                path = ("route", area, watch, night)
                every.append(path)
                if chance >= min_chance and friend >= min_friend:
                    kept.append(path)
            for chapter, watch, items in MEDAL_GIFTS.get(index, ()):
                path = ("gift", chapter, watch, tuple(items))
                every.append(path)
                kept.append(path)
            # an evolution: its base form, and the chapter at which a team
            # is at its level (ANT, 2026-12-05: Sapphinyan, a level-30
            # evolution, was in sphere 1 of a tester's seed)
            for base in e["from"]:
                chapter = evo.chapter_for_level(
                    (e.get("levels") or {}).get(base))
                every.append(("from", base, chapter))
                kept.append(("from", base, chapter))
            if e["seals"]:
                every.append(("seals", tuple(e["seals"])))
                kept.append(("seals", tuple(e["seals"])))
            # Fusion Randomization (2026-12-01): ("fuse", entry A, entry B
            # or None, item name or None) - an item ingredient only when it
            # is an item of this world's pool (or held from the start); the
            # logic then has to see it, so it is made progression
            for a, b, item in e.get("fused") or ():
                name = None
                if item is not None:
                    name = item_names.get(item & 0xFFFFFFFF)
                    if name is None or not (POOL.get(name) or
                                            name in STARTER):
                        continue
                    self.fusion_items.add(name)
                every.append(("fuse", a, b, name))
                kept.append(("fuse", a, b, name))
            self.medal_paths_all[index] = every
            self.medal_paths[index] = kept
        # An evolution, a legendary or a fusion is only as good as what it
        # stands on: drop a path whose entries have no kept path. Built up
        # from the places and gifts, so two entries that only lead to each
        # other are no way (2026-12-19) - and no fusion at all on a seed
        # where Dulluma or Mochismo stands nowhere: "Fusion Time!" cannot be
        # done, so nothing may wait on a fusion.

        # A Yo-kai the story hands over once and that goes into two fusions
        # or more (Jibanyan: Thornyan, Baddinyan) is fused only once met in
        # the wild (ANT, 2026-12-24); YSpR keeps him a wild place
        # (randomise_yokai.WILD_GIFTS)
        uses = {}
        for e in info.values():
            for a, b, _item in e.get("fused") or ():
                for x in (a, b):
                    if x is not None:
                        uses[x] = uses.get(x, 0) + 1
        tools = yokai_tools()
        story = set(getattr(tools, "STORY_GIVEN", ())) if tools else set()
        self.fuse_wild = {i for i, n in uses.items() if n >= 2 and i in info
                          and info[i]["shared"] & 0xFFFFFFFF in story}

        def stands(had, p, fusing, table):
            if p[0] == "from":
                return p[1] in had
            if p[0] == "seals":
                return all(i in had for i in p[1])
            if p[0] == "fuse":
                return fusing and p[1] in had and (
                    p[2] is None or p[2] in had) and all(
                    any(q[0] == "route" for q in table.get(x, ()))
                    for x in (p[1], p[2]) if x in self.fuse_wild)
            return True

        def ground_up(table, fusing):
            had, before = set(), -1
            while len(had) != before:
                before = len(had)
                had |= {index for index, paths in table.items()
                        if any(stands(had, p, fusing, table) for p in paths)}
            return had

        fusing = ground_up(self.medal_paths_all, False) >= set(FUSION_YOKAI)
        for table in (self.medal_paths, self.medal_paths_all):
            had = ground_up(table, fusing)
            for index, paths in table.items():
                table[index] = [p for p in paths
                                if stands(had, p, fusing, table)]

    def medal_ok(self, state, index: int, every: bool = False,
                 depth: int = 0) -> bool:
        """Can the player fill this entry, on one of its paths?"""
        player = self.player
        paths = (self.medal_paths_all if every else self.medal_paths).get(
            index, ())
        return any(self.path_ok(state, path, every, depth) for path in paths)

    def path_ok(self, state, path, every: bool = False,
                depth: int = 0) -> bool:
        """One way of filling an entry (build_medal_paths), in logic"""
        player = self.player
        kind = path[0]
        if kind == "route":
            return self.route_ok(state, path)
        if kind == "daily":
            return self.daily_ok(state, path[1], depth)
        if kind == "gift":
            _kind, chapter, watch, items = path
            return state.has_all(items, player) and                 state.has(WATCH_ITEM, player, watch) and                 self.chapter_reached(state, chapter)
        if depth >= 6:
            return False
        if kind == "from":
            return self.chapter_reached(state, path[2]) and                 self.medal_ok(state, path[1], every, depth + 1)
        if kind == "seals":
            return all(self.medal_ok(state, s, every, depth + 1)
                       for s in path[1])
        if kind == "fuse":
            _kind, a, b, item = path
            if not self.fusion_open(state, depth + 1):
                return False
            if item is not None and not state.has(item, player):
                return False
            # Jibanyan (fuse_wild): met in the wild, not the story's one
            table = self.medal_paths_all if every else self.medal_paths
            for x in (a, b):
                if x in getattr(self, "fuse_wild", ()) and not any(
                        q[0] == "route" and self.route_ok(state, q)
                        for q in table.get(x, ())):
                    return False
            return self.medal_ok(state, a, every, depth + 1) and (
                b is None or self.medal_ok(state, b, every, depth + 1))
        return False

    def yokai_needs(self, area) -> tuple:
        """the items meeting a map's Yo-kai asks for beyond the way there.
        Randomize Warp: the keys of a map the door model has are its business
        (a door's, a place's by night), but for the Old Mansion's attic"""
        if self.warp_graph is not None:
            base = area.split("@", 1)[0]
            if warp_data()["lifts"].get(base, base) in self.warp_graph.maps:
                return tuple(warp_data()["yokai_needs"].get(base, ()))
        return self.map_needs(area)

    def route_ok(self, state, path) -> bool:
        """One ("route", map, Watch count, night) path of an entry, in
        logic in this state"""
        player = self.player
        _kind, area, watch, night = path
        if not state.has_all(self.yokai_needs(area), player):
            return False
        if self.warp_graph is not None:
            # Randomize Warp: one of the map's Medallium places on the
            # seed's doors (by night if it only comes out then)
            return state.has(WATCH_ITEM, player, watch) and                 self.warp_graph.map_ok(self.warp_result(state), area, night)
        floor = self.NIGHT_CHAPTER if night else 0
        for chapter, rank in self.map_costs(area):
            if state.has(WATCH_ITEM, player, max(rank, watch)) and                     self.chapter_reached(state, max(chapter, floor)):
                return True
        return False

    def daily_ok(self, state, who, depth: int = 0) -> bool:
        """A daily fight (DAILY_FIGHTS) in logic: its checks, maps, items
        and Watch rank, without or with Randomize Warp"""
        player = self.player
        warp = self.warp_graph is not None
        spec = DAILY_FIGHTS[who]["warp" if warp else "plain"]
        if not state.has_all(spec.get("items", ()), player) or                 not state.has(WATCH_ITEM, player, spec.get("watch", 0)):
            return False
        if depth >= 6:
            return False
        for name in spec.get("places", ()):
            if not self.place_ok(state, name, depth + 1):
                return False
        if not spec.get("maps"):
            return True
        if not warp:
            # its map as a Yo-kai's route there: cost, keys, Watch
            return all(self.route_ok(state, ("route", area, 0, False))
                       for area, _when in spec["maps"])
        res = self.warp_result(state)
        for area, when in spec["maps"]:
            if not state.has_all(self.yokai_needs(area), player):
                return False
            if spec.get("zones"):
                # a part of the map: its Medallium places, by day
                mine = warp_data()["medallium"].get(area) or ()
                if not any(s in res.day for s in mine):
                    return False
                continue
            maps = res.maps_day if when == "day" else                 res.maps_day | res.maps_night
            lift = warp_data().get("lifts", {})
            if area not in maps and lift.get(area, area) not in maps:
                return False
        return True

    def place_ok(self, state, name, depth: int = 0) -> bool:
        """A check's way in, in logic - whether or not the check is a
        location of this seed (a quest left vanilla): its location's own
        reach when it has one, else its rule rebuilt"""
        player = self.player
        target = name
        if name in self.vanilla_places:
            target = self.vanilla_events.get(name)
        if target is not None:
            try:
                location = self.multiworld.get_location(target, player)
            except KeyError:
                location = None
            if location is not None:
                return location.can_reach(state)
        _code, game_id, chapter = LOCATIONS[name]
        if not self.chapter_reached(state, chapter):
            return False
        if not state.has_all(NEEDS.get(name, ()), player):
            return False
        pairs = tuple(WATCH_RULES.get(name, ()))
        if pairs and not self.watch_ok(state, pairs):
            return False
        if self.medal_info is not None and depth < 6:
            for index in QUEST_YOKAI.get(name, ()):
                if self.medal_paths_all.get(index) and                         not self.medal_ok(state, index, True, depth + 1):
                    return False
        if self.warp_graph is not None and                 str(game_id) in self.warp_graph.check_spots:
            return bool(self.warp_check(state, game_id))
        return True

    # within one sphere, the way a hint would rather give
    EARLIEST_ORDER = ("route", "daily", "gift", "from", "fuse", "seals")

    def earliest_routes(self, every: bool = False) -> dict:
        """{entry index: (sphere, path)}: the first way the logic lets the
        player fill each entry, sphere by sphere of the finished multiworld
        - a place to meet it, else a gift, an evolution of its base form,
        a fusion, a legendary's seals (ANT, 2026-12-15: a Medallium hint
        starts with it, evolutions and legendaries counted). `every`: the
        ways below the YAML's minimum chances too, as a quest that asks for
        a Yo-kai takes them"""
        kept = self.__dict__.setdefault("_earliest", {})
        if every in kept:
            return kept[every]
        from BaseClasses import CollectionState
        rank = {k: n for n, k in enumerate(self.EARLIEST_ORDER)}
        todo = {index: sorted(paths, key=lambda p: rank.get(p[0], 9))
                for index, paths in (self.medal_paths_all if every
                                     else self.medal_paths).items()}
        todo = {i: ps for i, ps in todo.items() if ps}
        # with `every`, the first PLACE too, whatever came before it (the
        # Medallium's map and the quest lines, yokai_places_data)
        places = {i: [p for p in ps if p[0] == "route"]
                  for i, ps in todo.items()} if every else {}
        places = {i: ps for i, ps in places.items() if ps}
        first_place = self.__dict__.setdefault("_earliest_place", {})
        out = {}
        why = self.__dict__.setdefault("_earliest_why", {})[every] = {}
        state = CollectionState(self.multiworld)
        spheres = [()]
        for s in self.multiworld.get_spheres():
            if not s:
                break               # what follows is the unreachable rest
            spheres.append(list(s))
        for n, sphere in enumerate(spheres):
            before = state.copy() if n else None
            for location in sphere:
                if location.item is not None:
                    state.collect(location.item, True, location)
            for index in list(todo):
                for path in todo[index]:
                    if self.path_ok(state, path, every):
                        out[index] = (n, path)
                        if before is not None:
                            why[index] = self.unlock_text(
                                before, state, sphere, path, every)
                        del todo[index]
                        break
            for index in list(places):
                for path in places[index]:
                    if self.path_ok(state, path, every):
                        first_place[index] = (n, path)
                        del places[index]
                        break
            if not todo and not places:
                break
        kept[every] = out
        return out

    def earliest_place(self, index):
        """The first place in logic to meet this entry's Yo-kai, ("route",
        map, watch, night), or None."""
        self.earliest_routes(True)
        got = self.__dict__.get("_earliest_place", {}).get(index)
        return got[1] if got else None

    def chapter_now(self, state) -> int:
        """The last chapter the state has reached."""
        return max((c for c in self.chapter_order
                    if self.chapter_reached(state, c)), default=0)

    def unlock_text(self, before, after, sphere, path, every) -> str:
        """What opened this way in, when it was not open from the start
        (ANT, 2026-12-21: "le rang ou le dernier item dont on a besoin ou le
        chapitre si ça change quelque chose"): the one item of its sphere
        that opens it alone - a Watch rank, a key, with the chapter it
        brought - else the chapter the sphere reached; "" when none says it
        """
        player = self.player
        mine = [loc.item for loc in sphere if loc.item is not None
                and loc.item.player == player and loc.item.advancement]
        chapter_before = self.chapter_now(before)
        for item in mine:
            s = before.copy()
            s.collect(item, True)
            if not self.path_ok(s, path, every):
                continue
            if item.name == WATCH_ITEM:
                count = s.count(WATCH_ITEM, player)
                return f"rank {'EDCBAS'[min(count, 5)]}"
            # the chapter the way names itself (a gift's, an evolution's),
            # when this item is what brought it: a key may open several
            # chapters at once, and the furthest says nothing of this way
            own = path[1] if path[0] == "gift" else                 path[2] if path[0] == "from" else None
            return item.name + (f", chapter {own}" if own
                                and own > chapter_before else "")
        chapter = self.chapter_now(after)
        return f"chapter {chapter}" if chapter > chapter_before else ""

    def earliest_why(self, index, every: bool = False) -> str:
        """" (opens with ...)" for an entry's earliest way, or ""."""
        self.earliest_routes(every)
        text = self.__dict__.get("_earliest_why", {}).get(every, {}).get(
            index, "")
        return f" (opens with {text})" if text else ""

    def fusion_open(self, state, depth: int = 0) -> bool:
        """Can the player fuse? "Fusion Time!" at the Shoten Temple: its
        chapter, Watch and items, and Dulluma and Mochismo themselves (ANT,
        2026-12-01: "absolutely"). One of the two with no path at all in
        this seed is left out rather than closing fusing for good."""
        chapter, watch, needs = FUSION_ACCESS
        if not (self.chapter_reached(state, chapter)
                and state.has(WATCH_ITEM, self.player, watch)
                and state.has_all(needs, self.player)):
            return False
        if depth >= 6:
            return False
        paths = getattr(self, "medal_paths_all", None) or {}
        return all(self.medal_ok(state, i, True, depth)
                   for i in FUSION_YOKAI if paths.get(i))

    def create_medallium_seeded(self, order, regions) -> None:
        """Medallium Sanity on the seed's own world (medallium_logic.py).

        An entry with a path that clears the two minimums can hold anything,
        and its rule is that path. One without is filler only and waits for
        the post-game, its rule whatever path it has at all. On top of those
        the YAML's filler percentage is drawn among the ones that can hold
        anything.
        """
        names = sorted(MEDALLIUM)
        able = [n for n in names if self.medal_paths.get(MEDALLIUM[n][1])]
        want = -(-len(names) * self.options.medallium_filler_percentage.value
                 // 100)
        drawn = set(self.random.sample(
            able, min(len(able), max(0, want - (len(names) - len(able))))))
        for name in names:
            code, index = MEDALLIUM[name]
            filler_only = name not in able or name in drawn
            region = regions[order[-1]] if name not in able else                 regions[order[0]]
            location = YokaiWatchLocation(self.player, name, code, region)
            if filler_only:
                location.progress_type = LocationProgressType.EXCLUDED
            region.locations.append(location)
            kind = "seeded" if name in able else "other"
            self.medallium_locations[name] = (index, kind, filler_only)

    # ANT, 2026-11-28: no bug before chapter 2 (the Bug Net), no fish before
    # chapter 5 (the Fishing Rod's); on top of that, since 2026-12-06, the
    # maps the species lives on (CREATURE_PLACES). 2026-12-08: the game
    # fishes on the rod alone now (make_fishing_gate.py), so fish have no
    # chapter floor - the Fishing Rod and the map (night ones: night).
    CREATURE_FLOOR = {True: 2, False: 0}

    def creature_pairs(self, name) -> list:
        """[(chapter, watch count, items)] - any one, with the tool, catches
        it: one per map it lives on and route to that map."""
        floor = self.CREATURE_FLOOR[CREATURES[name][2]]
        out = []
        for area, night in CREATURE_PLACES[name]:
            least = max(floor, self.NIGHT_CHAPTER if night else 0)
            for chapter, rank in self.map_costs(area):
                out.append((max(chapter, least), rank,
                            self.map_needs(area)))
        return out

    def create_creatures(self, order, regions) -> None:
        """Bug Sanity: one location per bug and fish species (rare forms
        too). ANT's logic, 2026-11-28: every bug from chapter 2 with the Bug
        Net, every fish with the Fishing Rod (from chapter 5 until
        2026-12-08, any chapter since) - and, since
        2026-12-06, on a map it lives on, opened in logic (its chapter, the
        Watch rank on the way, its keys; night from chapter 5)."""
        self.creature_locations = {}
        if not self.options.bug_sanity.value:
            return
        player = self.player
        # ANT, same day: Rare Forms Filler holds every star form to filler,
        # and Bug Filler Percentage forces a share of all 60 to filler, the
        # rare ones counting towards it - Medallium Filler Percentage's way.
        names = sorted(CREATURES)
        rare = ({n for n in names if n.endswith(" (Rare)")}
                if self.options.rare_forms_filler.value else set())
        common = [n for n in names if n not in rare]
        want = -(-len(names) * self.options.bug_filler_percentage.value // 100)
        drawn = set(self.random.sample(common,
                                       min(len(common), max(0, want - len(rare)))))
        self.creature_filler = rare | drawn
        for name in names:
            code, item, bug = CREATURES[name]
            tool = "Bug Net" if bug else "Fishing Rod"
            pairs = self.creature_pairs(name)
            chapter = min(c for c, _r, _i in pairs)
            # the region of the earliest way in; the rule holds the rest
            target = min((c for c in order if c >= chapter),
                         default=order[-1])
            location = YokaiWatchLocation(player, name, code, regions[target])
            location.access_rule = (
                lambda state, t=tool, p=tuple(pairs):
                state.has(t, player) and any(
                    state.has(WATCH_ITEM, player, r)
                    and state.has_all(i, player)
                    and self.chapter_reached(state, c) for c, r, i in p))
            if self.warp_graph is not None and self.creature_maps_ok(name):
                # Randomize Warp: a map it lives on, on the seed's doors
                floor = self.CREATURE_FLOOR[bug]
                location.access_rule = (
                    lambda state, t=tool, f=floor,
                    places=tuple((m, bool(n)) for m, n in
                                 CREATURE_PLACES.get(name, ())):
                    state.has(t, player) and self.chapter_reached(state, f)
                    and any(self.warp_graph.map_ok(self.warp_result(state),
                                                   m, n, places=False)
                            for m, n in places))
            if name in self.creature_filler:
                location.progress_type = LocationProgressType.EXCLUDED
            regions[target].locations.append(location)
            self.creature_locations[name] = item

    def medallium_forced(self) -> list:
        """The Yo-kai the randomiser must leave as the base game had them.

        Every WILD entry holding a progression or useful item - this world's
        or anyone else's. A given entry needs nothing: the gift comes whatever
        the tables say. Only meaningful after fill.
        """
        out = set()
        if getattr(self, "medal_info", None) is not None:
            return []        # the seeded logic freezes nobody
        for name, (index, kind, _filler) in getattr(
                self, "medallium_locations", {}).items():
            if kind != "wild":
                continue
            item = self.multiworld.get_location(name, self.player).item
            if item is not None and (item.advancement or item.useful):
                out.add(MEDALLIUM_SHARED[index])
        return sorted(out)

    def medallium_boost(self) -> list:
        """The Yo-kai the installer makes easy to befriend: at least 50%.

        ANT, 2026-12-06: the Yo-kai whose Medallium entry holds a progression
        or useful item - this world's or anyone's - "car des fois on y passe
        beaucoup trop de temps". Only when befriending is what fills an entry
        (trigger "befriended"); seeing one asks nothing of the rate. Shared
        ids (randomise_yokai.shuffle's `boost`). Only meaningful after fill.

        And every Yo-kai a quest asks for (ANT, 2026-12-22: "je veux
        m'assurer que les yokais de quêtes ont au moins 50% de chance
        d'obtention"; Dimmy was 1 in 34 in the async), Medallium Sanity or
        not. A legendary or never-befriended one keeps class 0 (the boost
        leaves those alone): it comes from its seal, gift or fusion.
        """
        out = {MEDALLIUM_SHARED[index] for indexes in QUEST_YOKAI.values()
               for index in indexes}
        if self.medallium_trigger() != "befriended"                 or not getattr(self, "medallium_locations", None):
            return sorted(out)
        for name, (index, _kind, _filler) in getattr(
                self, "medallium_locations", {}).items():
            item = self.multiworld.get_location(name, self.player).item
            if item is not None and (item.advancement or item.useful):
                out.add(MEDALLIUM_SHARED[index])
        return sorted(out)

    def medallium_data(self) -> dict:
        if not getattr(self, "medallium_locations", None):
            # the quests' Yo-kai are boosted all the same (medallium_boost);
            # the installer reads the boost from here either way
            return {"sanity": False, "boost": self.medallium_boost()}
        return {"sanity": True, "trigger": self.medallium_trigger(),
                "forced": self.medallium_forced(),
                "boost": self.medallium_boost()}

    def set_rules(self) -> None:
        # A Medallium entry in a place with a key of its own (the museum, the
        # school...) waits on that key as well as on its chapter.
        # And the Watch rank its Yo-kai (or a lock on the way) asks for.
        player = self.player
        rules = MEDALLIUM_RULES[self.medallium_trigger()]
        seeded = self.medal_info is not None
        for name, (index, _kind, _filler) in self.medallium_locations.items():
            if seeded:
                # the seed's own world: a kept path, else any path at all
                every = not self.medal_paths.get(index)
                if (self.medal_paths_all if every else
                        self.medal_paths).get(index):
                    self.multiworld.get_location(name, player).access_rule = (
                        lambda state, i=index, e=every:
                        self.medal_ok(state, i, e))
                continue
            _chapter, _how, extra, watch = rules[index]
            if extra or watch:
                location = self.multiworld.get_location(name, player)
                location.access_rule = (
                    lambda state, items=tuple(extra), n=watch: (
                        state.has_all(items, player)
                        and state.has(WATCH_ITEM, player, n)))
        # A key that opens a door inside its own chapter. The chapter chain
        # cannot say this: the Museum Ticket and the museum's own chests are
        # both chapter 8, so without this rule the generator could put the
        # ticket in the museum it opens and still call the seed beatable.
        # Plus Progressive Watch: a place behind a lock wants the rank, at the
        # chapter the base game gives it, on one of its routes.
        # Quest Sanity: a quest's check also wants the key items the quest
        # takes back. Off, the quest is the game's own and asks nothing here
        # (QUEST_ITEMS are not progression then, and a state never holds them).
        # Randomize Warp: a key of the base game's road (the train's papers)
        # is not the check's (ANT, 2026-12-20)
        roads = set(warp_data()["road_keys"]) if self.warp_graph is not None             else ()
        quest_needs = QUEST_NEEDS if self.options.quest_sanity.value else {}
        for name in sorted(set(NEEDS) | set(WATCH_RULES) | set(quest_needs)):
            needed = tuple(dict.fromkeys(
                [i for i in NEEDS.get(name, ()) if i not in roads]
                + list(quest_needs.get(name, ()))))
            pairs = tuple(WATCH_RULES.get(name, ()))
            target = name
            if name in self.vanilla_places:
                if name not in self.vanilla_events:
                    continue
                target = self.vanilla_events[name]
            location = self.multiworld.get_location(target, player)
            location.access_rule = (
                lambda state, items=needed, routes=pairs: (
                    state.has_all(items, player)
                    and (not routes or self.watch_ok(state, routes))))

        # Ways in that each ask for their own items (ALT_RULES; ANT,
        # 2026-12-13: Old Mansion attic chest 4 opens with rank D OR the Old
        # Mansion Key). Any one way; it replaces the rule above.
        for name, ways in ALT_RULES.items():
            target = name
            if name in self.vanilla_places:
                if name not in self.vanilla_events:
                    continue
                target = self.vanilla_events[name]
            location = self.multiworld.get_location(target, player)
            location.access_rule = (
                lambda state, ways=tuple((tuple(i), tuple(p)) for i, p in ways): any(
                    state.has_all(items, player)
                    and (not routes or self.watch_ok(state, routes))
                    for items, routes in ways))

        # Quest Sanity (ANT, 2026-11-30): a quest that asks for a Yo-kai is
        # in logic once that Yo-kai can be met in this seed's world - before
        # the quest or at the same time. A Yo-kai with no path at all is left
        # out rather than making the quest unreachable.
        # 2026-12-05: every check of such a quest (its steps too), whether
        # or not Quest Sanity is on - quests hold progression now
        if self.medal_info is not None:
            for name, indexes in QUEST_YOKAI.items():
                if name in self.vanilla_places:
                    continue
                try:
                    location = self.multiworld.get_location(name, player)
                except KeyError:
                    continue
                wanted = tuple(i for i in indexes
                               if self.medal_paths_all.get(i))
                if not wanted:
                    continue
                before = location.access_rule
                location.access_rule = (
                    lambda state, old=before, ids=wanted: (
                        old(state) and all(self.medal_ok(state, i, True)
                                           for i in ids)))

        # The Shoten Temple (ANT, 2026-12-01: "absolutely"): "Fusion Time!"
        # wants Dulluma and Mochismo with or without Quest Sanity - the rule
        # above only runs with it on.
        target = FUSION_TIME
        if FUSION_TIME in self.vanilla_places:
            # Quest Sanity off: its EVENT, when its vanilla item is one
            target = self.vanilla_events.get(FUSION_TIME)
        if self.medal_info is not None and target is not None:
            try:
                location = self.multiworld.get_location(target, player)
            except KeyError:
                location = None
            if location is not None:
                before = location.access_rule
                location.access_rule = (
                    lambda state, old=before: old(state)
                    and self.fusion_open(state))

        # Randomize Warp: every check with a place in the door model wants
        # it reached on the seed's doors - a chest or a shop line that alone
        # (its rank and keys are its place's, ANT 2026-12-14: "do not AND the
        # shipped rank"), anything else on top of its own rule
        if self.warp_graph is not None:
            for name, (_code, game_id, _chapter) in LOCATIONS.items():
                target = name
                if name in self.vanilla_places:
                    if name not in self.vanilla_events:
                        continue
                    target = self.vanilla_events[name]
                try:
                    location = self.multiworld.get_location(target, player)
                except KeyError:
                    continue
                if str(game_id) not in self.warp_graph.check_spots:
                    continue
                if name in CHESTS or name in SHOPS:
                    # ... and what it asks for itself, which no door knows:
                    # Duwheel's three parts for Abandoned Tunnel West's
                    # chest 6 (2026-12-19)
                    own = tuple(i for i in NEEDS.get(name, ())
                                if not any(i in g for g in GATES.values()))
                    location.access_rule = (
                        lambda state, i=game_id, own=own:
                        state.has_all(own, player)
                        and self.warp_check(state, i))
                else:
                    before = location.access_rule
                    location.access_rule = (
                        lambda state, old=before, i=game_id: (
                            old(state) and self.warp_check(state, i)))

        # Every goal condition (ANT, 2026-12-03): the boss, the Medallium
        # count when on, and the Goal Items when on. The client reports the
        # goal itself once all hold in game.
        events = tuple(self.goal_events)
        token, want = self.goal_token(), self.goal_items_required()
        self.multiworld.completion_condition[self.player] = (
            lambda state: all(state.has(e, self.player) for e in events)
            and (token is None or state.has(token, self.player, want))
        )

    def classification(self, name: str) -> ItemClassification:
        # the Goal Items: only the count matters, so they stay out of
        # progression balancing
        if name in GOAL_TOKENS.values():
            return ItemClassification.progression_skip_balancing
        if name in TRAPS:
            return ItemClassification.trap
        # a key only a quest check waits on (the Ultra Det. Badge): no
        # check waits on it without Quest Sanity (ANT, 2026-12-28)
        if name in QUEST_ONLY_KEYS and not self.options.quest_sanity.value:
            return ItemClassification.useful
        if name in PROGRESSION:
            return ItemClassification.progression
        if name in QUEST_ITEMS and self.options.quest_sanity.value:
            return ItemClassification.progression
        # an item a fusion of the Medallium logic takes (Glacial Clip, ...):
        # the logic only counts progression items
        if name in getattr(self, "fusion_items", ()):
            return ItemClassification.progression
        # an Orenyan's Bell (ANT, 2026-12-26): its daily fight, with
        # Medallium Sanity. Without it no check waits on a Bell (the
        # Medallium goal is filed where everything is open): useful, as ANT
        # asked 2026-12-29. medal_info alone was not enough - it is loaded
        # whenever the tools are, Medallium Sanity or not.
        if name in DAILY_BELLS.values():
            if self.options.medallium_sanity.value and                     getattr(self, "medal_info", None) is not None:
                return ItemClassification.progression
            return ItemClassification.useful
        # quest turn-ins are not logic-bearing, but they are not junk either
        if ITEMS[name][1] in KEY_ITEM_IDS:
            return ItemClassification.useful
        return ItemClassification.filler

    def create_item(self, name: str) -> YokaiWatchItem:
        return YokaiWatchItem(name, self.classification(name),
                              ITEM_NAME_TO_ID[name], self.player)

    def create_items(self) -> None:
        # Chapter 1 is left vanilla, so the game itself hands over the Watch,
        # the Bug Net and the Medallium. Precollecting them tells the logic the
        # player has them from the start, and keeps them out of the pool so
        # nothing else can be placed in their stead.
        for name in STARTER:
            self.multiworld.push_precollected(self.create_item(name))

        pool = []
        for name, count in POOL.items():
            pool += [self.create_item(name) for _ in range(count)]

        # Start with Bicycle: the server hands it over at the start like any
        # item (it is not one of chapter 1's own grants, so the client writes
        # it), and the copy that was in the pool goes. The location where it
        # was gets a filler from the top-up below.
        if self.options.start_with_bicycle.value:
            self.multiworld.push_precollected(self.create_item(BICYCLE))
            for n, item in enumerate(pool):
                if item.name == BICYCLE:
                    pool.pop(n)
                    break

        # Chest Sanity / Shop Sanity off: the game itself hands those items
        # over, so each leaves the pool - the one a logic event stands for
        # (create_regions) as well.
        for item_name in self.vanilla_places.values():
            for n, item in enumerate(pool):
                if item.name == item_name:
                    pool.pop(n)
                    break

        # Bug Sanity: a bug or fish the server hands over would land in the
        # bag the way a catch does, and the client could not tell them apart
        # - so with it on, the creatures in the pool (four fish today) go,
        # and the top-up below puts the YAML's filler in their place.
        if getattr(self, "creature_locations", None):
            creature_ids = {int(item, 16) for _c, item, _b in CREATURES.values()}
            pool = [item for item in pool
                    if int(str(ITEMS[item.name][1]), 16) not in creature_ids]

        # Goal Items (ANT, 2026-12-03): the boss's tokens, in place of
        # fillers (trimmed just below). The game's own Excitement Coins leave
        # the pool: the token IS that coin in game, renamed, and a vanilla
        # one would look like a token that counts for nothing.
        token = self.goal_token()
        if token:
            pool = [item for item in pool
                    if str(ITEMS[item.name][1]) != EXCITEMENT_COIN]
            pool += [self.create_item(token)
                     for _ in range(self.options.goal_items_placed.value)]

        # The Orenyan's five Bells (ANT, 2026-12-26): each makes its Orenyan
        # stand once a day (the daily fights), in place of fillers
        pool += [self.create_item(bell) for bell in DAILY_BELLS.values()]

        # One item more than vanilla had places for: the fifth Progressive
        # Watch, rank D, which a cutscene used to give. A filler makes room.
        room = len(self.multiworld.get_unfilled_locations(self.player))
        while len(pool) > room:
            spare_fillers = [n for n, item in enumerate(pool)
                             if item.classification == ItemClassification.filler]
            if not spare_fillers:
                break
            pool.pop(self.random.choice(spare_fillers))

        # Vanilla hands out exactly one item per location, so these match today.
        # Should locations ever outnumber them, top up with the YAML's filler
        # rather than letting generation fail.
        spare = len(self.multiworld.get_unfilled_locations(self.player)) - len(pool)
        for _ in range(max(0, spare)):
            pool.append(self.create_item(self.get_filler_item_name()))

        # Traps (ANT, 2026-11-28): the YAML's share of the filler becomes a
        # Terror Time Trap or a Change Time Trap, by the two weights.
        weights = {"Terror Time Trap": self.options.terror_time_trap_weight.value,
                   "Change Time Trap": self.options.change_time_trap_weight.value}
        if self.options.trap_percentage.value and any(weights.values()):
            fillers = [n for n, item in enumerate(pool)
                       if item.classification == ItemClassification.filler]
            count = len(fillers) * self.options.trap_percentage.value // 100
            names = list(weights)
            for n in self.random.sample(fillers, count):
                pool[n] = self.create_item(self.random.choices(
                    names, [weights[k] for k in names])[0])
        self.multiworld.itempool += pool

    def get_filler_item_name(self) -> str:
        # a fusion ingredient is progression here: not a filler, if the list
        # leaves anything else
        names = self.options.filler_item.names()
        spare = [n for n in names if n not in getattr(self, "fusion_items",
                                                      ())]
        return self.random.choice(spare or names)

    def generate_early(self) -> None:
        # The story rewards are filler only (their quests are not modelled),
        # so the chests and the shop lines are where everything a run needs
        # goes. With both left vanilla there is no room for it at all.
        if not self.options.chest_sanity.value                 and not self.options.shop_sanity.value:
            raise OptionError(
                f"{self.player_name}: Chest Sanity and Shop Sanity cannot both "
                f"be off - the items a run needs would have nowhere to go")
        # Randomize Warp (ANT, 2026-12-13): the doors are shuffled here,
        # before anything is placed, and the logic walks the seed's doors
        # (warp_logic.py). The Mirapo Warp Button is the way home from
        # anywhere, Mirapo on First Visit what it warps to: both forced on.
        self.warp_links, self.warp_graph = None, None
        if self.options.randomize_warp.value:
            self.options.mirapo_warp_button.value = 1
            self.options.mirapo_first_visit.value = 1
            data = self.warp_model()
            offset = self.options.area_in_logic_from_chapter.value
            links = warp_logic.shuffle(self.random, data, offset=offset,
                                       gates=GATES)
            if links is None:
                raise OptionError(f"{self.player_name}: no door shuffle "
                                  f"found that keeps the story playable")
            self.warp_links = links
            self.warp_graph = warp_logic.Graph(data, links, offset, GATES)
            self.warp_items = sorted(self.warp_graph.items)
            self._warp_cache = {}
        # Boss Randomization (ANT, 2026-12-11): which boss each fight puts
        # up, decided here like the Yo-kai shuffle (the logic and the patch
        # read the same draw). Same rule as boss_rando.draw: a copyable boss
        # in the first Slimamander fight (the second copies it). Dr.
        # Maddiman's fight takes any boss since 2026-12-27 (his row names
        # his script ev10_btl0010, it was never script-less).
        self.boss_plan = {}
        if self.options.boss_randomization.value and BOSS_RANDO:
            shuffled = list(BOSS_RANDO["shuffled"])
            plan = {BOSS_RANDO["first_slimamander"]: self.random.choice(
                sorted(BOSS_RANDO["copyable"]))}
            rest = [b for b in shuffled if b not in plan.values()]
            self.random.shuffle(rest)
            for fight in shuffled:
                if fight not in plan:
                    plan[fight] = rest.pop()
            self.boss_plan = plan
        # Decided ONCE, here, because both the slot data and the patch carry
        # it and a second draw from self.random would hand the client two
        # different worlds to build.
        self.yokai = {
            # YStR's parts, as randomise_yokai.STATUS_PARTS names them
            "status": sorted(STATUS_PART[k] for k in (
                STATUS_PART if "All" in self.options.yokai_status_randomizer.value
                else self.options.yokai_status_randomizer.value)),
            "money": self.options.money_rate.value / 100,
            "spawns": bool(self.options.yokai_spawn_randomizer.value),
            "legendary": bool(self.options.legendary_randomizer.value),
            "friend": self.options.befriend_rate.value / 100,
            "exp": self.options.experience_rate.value / 100,
            "seed": self.random.randrange(1 << 31),
            # the installer adds the code patch that keeps every befriend
            "befriend_all":
                bool(self.options.all_befriending_possibilities.value),
            # the installer sets every befriending class's N to 1
            "befriend_guarantee": bool(self.options.befriend_guarantee.value),
            # the daily fights' Yo-kai (ANT, 2026-12-26): a sure befriend,
            # their own class (randomise_yokai.daily_guarantee)
            "daily_guarantee": True,
            # Daily Fights Rescue (ANT, 2026-12-27): with YSpR, the Yo-kai
            # with no way at all go into the daily fights first
            "daily_rescue": bool(self.options.daily_fights_rescue.value),
            # Evolution / Fusion Randomization (evolutions.py): decided below
            # and carried by the plan
            "evolution": ("off", "random", "pairs")[
                self.options.evolution_randomization.value],
            "fusion": bool(self.options.fusion_randomization.value),
            # the level of the pairs' evolutions (ANT, 2026-12-11)
            "evolution_level": self.options.evolution_level.value,
        }
        # The shuffle itself, decided here, before the fill (2026-11-30): the
        # Medallium logic reads the world the player will really get, so no
        # Yo-kai has to be frozen as the base game had it any more. Without
        # the tools (an old project), the old way: dated from the base game.
        self.yokai_plan, self.medal_info = None, None
        self.yokai_model, self.medal_logic = None, None
        tools = yokai_tools()
        if tools is not None:
            model = tools.load_model()
            if "extra" in model:
                self.yokai_model = model
                y = self.yokai
                if y["status"] or y["spawns"] or y["legendary"]:
                    self.yokai_plan = tools.make_plan(
                        model, status=y["status"], spawns=y["spawns"],
                        legendary=y["legendary"], seed=y["seed"], forced=(),
                        report=lambda *_a: None,
                        daily_rescue=y["daily_rescue"],
                        given=[MEDALLIUM_SHARED[i] for i in MEDAL_GIFTS
                               if i in MEDALLIUM_SHARED])
                import importlib
                if (y["evolution"] != "off" or y["fusion"]) and                         "fusion" in model["extra"]:
                    # on the world the shuffle leaves (ranks after YStR)
                    evo = importlib.import_module("evolutions")
                    plan = self.yokai_plan or {
                        "format": tools.PLAN_FORMAT, "seed": y["seed"],
                        "tables": {}}
                    raw = tools.raw_from_model(model)
                    raw.update(tools.apply_plan(raw, plan, structural=False))
                    plan.update(evo.decide(raw, model["extra"], y["evolution"],
                                           y["fusion"], y["seed"],
                                           level=y["evolution_level"]))
                    self.yokai_plan = plan
                logic = importlib.import_module("medallium_logic")
                self.medal_logic = logic
                self.medal_info = logic.entries(
                    model, self.yokai_plan, trigger=self.medallium_trigger(),
                    # Befriend Guarantee: N = 1 for every class, 100 %
                    friend_rate=1024.0 if y["befriend_guarantee"]
                    else y["friend"])

    def spot_table(self):
        """(every slot of the base game, slot key -> the Medallium index
        holding it this seed), worked out once; ([], {}) without Medallium
        Sanity or the tools."""
        if getattr(self, "_spot_table", None) is None:
            if not self.options.medallium_sanity.value or                     getattr(self, "medal_logic", None) is None:
                self._spot_table = ([], {})
            else:
                slot_list = self.medal_logic.slots(self.yokai_model)
                self._spot_table = (slot_list, self.medal_logic.slot_holders(
                    self.yokai_model, self.yokai_plan, slot_list))
        return self._spot_table

    @staticmethod
    def objects_text(seen):
        """(text, best chance, night only) of a Yo-kai's objects in a zone:
        where it hides itself first, then where it only comes along with
        the one hiding - "cars, blue vending machines; with a group: trees"
        (ANT, 2026-12-02: "Dulluma never in trees")."""
        order = sorted(seen.items(), key=lambda kv: -kv[1][0])
        own = [SCENE_OBJECTS.get(sc, "?") for sc, v in order
               if len(v) < 3 or v[2]]
        group = [SCENE_OBJECTS.get(sc, "?") for sc, v in order
                 if len(v) >= 3 and not v[2]]
        text = ", ".join(own)
        if group:
            text += ("; " if own else "") + "with a group: " + ", ".join(group)
        best = max(v[0] for v in seen.values())
        night = all(v[1] for v in seen.values())
        return text, best, night

    def slot_info(self) -> dict:
        """slot key -> [objects, chance, night] for the Yo-kai holding that
        hiding slot this seed: the objects of its zone it really shows in
        and its best chance per search of one of them (medal_info "spots",
        the leader rule - ANT, 2026-12-02: "some only in trees, some only
        under cars"). Wandering slots and unknown ones are left out."""
        slot_list, holders = self.spot_table()
        out = {}
        for s in slot_list:
            index = holders.get(s["key"])
            if not s["zone"] or index is None:
                continue
            seen = ((self.medal_info or {}).get(index) or {}).get(
                "spots", {}).get((s["area"],
                                  self.medal_logic.watch_cat(s["zone"])))
            if not seen:
                continue
            # the 4th field: the holder's rank THIS seed (ANT, 2026-12-17:
            # "met le rang du Yo-kai moddé") - the slot's own rank is the
            # base game's Yo-kai's, wrong once YStR moves ranks
            out[s["key"]] = list(self.objects_text(seen)) + [
                self.seed_rank(index)]
        return out

    def seed_rank(self, index):
        """A Medallium entry's rank letter this seed (after YStR), or ""."""
        e = (self.medal_info or {}).get(index) or {}
        rank = e.get("rank")
        return "EDCBAS"[rank] if isinstance(rank, int) and 0 <= rank < 6             else ""

    def daily_fights(self) -> dict:
        """the base game's Yo-kai of a daily fight -> the Medallium location
        id of the Yo-kai it puts up this seed, for the tracker's squares
        (ANT, 2026-12-27); {} without the Medallium logic."""
        if getattr(self, "medal_info", None) is None:
            return {}
        code_of = {index: code for code, index in MEDALLIUM.values()}
        who_of = {spec["battle"]: who for who, spec in DAILY_FIGHTS.items()}
        out = {}
        for index, e in self.medal_info.items():
            for battle in e.get("daily", ()):
                if battle in who_of and index in code_of:
                    out[who_of[battle]] = code_of[index]
        return out

    def yokai_slots(self) -> dict:
        """slot key -> Medallium location id, for the tracker's panel."""
        code_of = {index: code for code, index in MEDALLIUM.values()}
        _slots, holders = self.spot_table()
        return {key: code_of[index] for key, index in holders.items()
                if index in code_of}

    def yokai_spots(self) -> dict:
        """map -> [[spot name, Medallium location id or 0]], for the client's
        /spots (ANT, 2026-12-01: the spots "on the client" too)."""
        held = self.yokai_slots()
        info = self.slot_info()
        out = {}
        for s in self.spot_table()[0]:
            name = s["name"]
            if s["key"] in info:
                objects, chance, night, rank = info[s["key"]]
                rank = rank or s["short"].split()[1]
                name = (f"{s['where']} - {objects} - Rank "
                        f"{rank} ({chance:g}%"
                        f"{', night' if night else ''})")
            out.setdefault(s["area"], []).append(
                [name, held.get(s["key"], 0)])
        return out

    def spots_by_yokai(self) -> dict:
        """Medallium index -> {area name: [spot, ...]}, this seed"""
        slot_list, holders = self.spot_table()
        by_index = {}
        if not slot_list:
            return by_index
        zone_name = {(s["area"], self.medal_logic.watch_cat(s["zone"])):
                     s.get("where") or f"Zone {s['zone']}"
                     for s in slot_list if s["zone"]}
        for s in slot_list:
            index = holders.get(s["key"])
            if index is None or s["zone"]:
                continue                     # the wanderers; hiding below
            spot = f"{s.get('where') or 'Wandering'} {s['chance']:g}%" + (
                " night" if s["night"] else "")
            area = MAP_NAMES.get(s["area"], s["area"])
            by_index.setdefault(index, {}).setdefault(area, []).append(spot)
        # hiding: where the Yo-kai really shows this seed, object by object
        # (medal_info "spots", the leader rule)
        for index, e in (self.medal_info or {}).items():
            for (area_id, zone), seen in sorted(e.get("spots", {}).items()):
                objects, best, night = self.objects_text(seen)
                where = zone_name.get((area_id, zone), f"Zone {zone}")
                spot = f"{where} [{objects}] {best:g}%" + (" night" if night
                                                           else "")
                area = MAP_NAMES.get(area_id, area_id)
                by_index.setdefault(index, {}).setdefault(area, []).append(
                    spot)
        return by_index

    @staticmethod
    def yokai_names() -> dict:
        """Medallium index -> name"""
        return {index: name.split(" - ", 1)[-1]
                for name, (_code, index) in MEDALLIUM.items()}

    def nowhere_text(self, index) -> str:
        """What a hint says of a Yo-kai the logic never meets on this seed:
        that, and the crosswalk fight, which the logic leaves out"""
        e = (self.medal_info or {}).get(index) or {}
        return "nowhere in logic this seed" + (
            ", only the crosswalk fight (ten red lights crossed)"
            if any(r[0] == "crosswalk" for r in e.get("routes") or ())
            else "")

    def quest_hints(self) -> dict:
        """{location code: "needs Dimmy (Rank E; Downtown Springdale (...) -
        route: ...)"}: a quest with a "Yo-kai power" step says whose, and
        the first place in logic to meet it (ANT, 2026-12-19, hinting a
        quest: "ca ne met pas Need Dimmy route :")"""
        if self.medal_info is None:
            return {}
        name_of = self.yokai_names()
        by_index = self.spots_by_yokai()
        earliest = self.earliest_routes(True)

        def who(index):
            rank = self.seed_rank(index)
            facts = [f"Rank {rank}"] if rank else []
            first = earliest.get(index)
            if first is not None:
                facts.append(self.earliest_text(
                    index, first[1], by_index.get(index, {}), name_of,
                    every=True)[0] + self.earliest_why(index, True))
            else:
                facts.append(self.nowhere_text(index))
            return name_of.get(index, str(index)) + (
                f" ({'; '.join(facts)})" if facts else "")
        return {LOCATIONS[name][0]:
                "needs " + " and ".join(who(i) for i in indexes)
                for name, indexes in QUEST_YOKAI.items() if name in LOCATIONS}

    def quest_start_hints(self) -> dict:
        """{location code: "quest starts in chapter 5, rank D"} for every
        quest check (ANT, 2026-12-24): the chapter the logic gives it and the
        lowest Watch rank among its ways in (WATCH_RULES), none for rank E"""
        out = {}
        for name, (code, _game_id, chapter) in LOCATIONS.items():
            if not (name.startswith("Quest Completed")
                    or 'Q-"' in name):
                continue
            pairs = WATCH_RULES.get(name) or []
            watch = min((w for _c, w in pairs), default=0)
            text = f"quest starts in chapter {chapter}"
            if watch:
                text += f", rank {'EDCBAS'[min(watch, 5)]}"
            out[code] = text
        return out

    def yokai_places_data(self):
        """YSpR moves every Yo-kai, and the game still says where the base
        game had them (ANT, 2026-12-22): the Medallium's third page (its
        world-map pin) and the quest lines that send the player after a
        Yo-kai to befriend now say this seed's first place in logic
        (yokai_places.py; the installer writes it). None without YSpR."""
        if not self.yokai.get("spawns") or self.medal_info is None                 or self.medal_logic is None or yokai_tools() is None:
            return None
        import importlib
        try:
            places = importlib.import_module("yokai_places")
            table = places.load()
        except (ImportError, OSError, ValueError) as error:
            logging.warning("%s: no Yo-kai places table (%s): the Medallium "
                            "and quests keep the base game's places",
                            self.player_name, error)
            return None
        logic, model = self.medal_logic, self.yokai_model
        slot_list = logic.slots(model)
        holders = logic.slot_holders(model, self.yokai_plan, slot_list)
        zone_name = {(s["area"], logic.watch_cat(s["zone"])):
                     s.get("where") or "" for s in slot_list if s["zone"]}
        wanders = {}
        for s in slot_list:
            index = holders.get(s["key"])
            if index is not None and not s["zone"]:
                wanders.setdefault(index, set()).add(s["area"])

        def place_of(index):
            """(route path, its description) of the first place in logic,
            else of the best place out of it, else (None, None)"""
            e = self.medal_info[index]
            path = self.earliest_place(index)
            if path is None:
                wild = [r for r in e["routes"]
                        if r[0].split("@")[0] in MAP_NAMES]
                if not wild:
                    return None, None
                best = max(wild, key=lambda r: (r[3], -r[1]))
                path = ("route", best[0], best[1], best[2])
            return path, places.describe(e, path[1], path[3],
                                         wanders.get(index, set()), zone_name)

        habitat = {}
        for index, e in self.medal_info.items():
            _path, desc = place_of(index)
            habitat[str(e["shared"])] = places.habitat_row(
                desc, SCENE_OBJECTS, MAP_NAMES, table)
        # the quest lines: the first way of all, as a quest's hint says it
        name_of = self.yokai_names()
        index_of = {n: i for i, n in name_of.items()}
        earliest = self.earliest_routes(True)
        ways = {}
        for yokai in {line[3] for line in table["lines"]}:
            index = index_of.get(yokai)
            if index is None or index not in self.medal_info:
                continue
            first = earliest.get(index)
            kind = first[1][0] if first else None
            if kind == "from":
                base = first[1][1]
                level = ((self.medal_info[index].get("levels") or {})
                         .get(base))
                ways[yokai] = ("from", name_of.get(base, base), level)
            elif kind == "fuse":
                _k, a, b, item = first[1]
                ways[yokai] = ("fuse", name_of.get(a, a),
                               name_of.get(b, b) if b is not None
                               else (item or "an item"))
            elif kind in ("gift", "seals"):
                ways[yokai] = (kind,)
            elif kind == "daily":
                spec = DAILY_FIGHTS[first[1][1]]
                where = MAP_NAMES.get(spec["map"], spec["map"])
                ways[yokai] = ("place", f"once a day in {where}", False)
            else:
                path, desc = place_of(index)
                ways[yokai] = None if desc is None else (
                    "place", places.place_words(desc, SCENE_OBJECTS,
                                                MAP_NAMES), desc["night"])
        return {"habitat": habitat,
                "lines": places.line_edits(table, ways)}

    def spot_hints(self) -> dict:
        """Medallium location id -> where that Yo-kai is met this seed:
        every spot it holds (map, zone, chance, night), else how else it
        comes (an evolution, a fusion, a gift)."""
        if not self.spot_table()[0]:
            return {}
        name_of = self.yokai_names()
        by_index = self.spots_by_yokai()
        out = {}
        earliest = self.earliest_routes()
        daily_of = {spec["battle"]: who for who, spec in DAILY_FIGHTS.items()}
        for name, (code, index) in MEDALLIUM.items():
            spots_of = by_index.get(index, {})
            # ANT, 2026-12-15: the first place the logic meets it, first
            first = earliest.get(index)
            head, first_area = [], None
            if first is not None:
                text, first_area = self.earliest_text(index, first[1],
                                                      spots_of, name_of)
                head = [f"earliest in logic: {text}"
                        f"{self.earliest_why(index)}"]
            parts = head + [f"{area} ({', '.join(spots)})"
                            for area, spots in sorted(spots_of.items())
                            if area != first_area]
            e = (self.medal_info or {}).get(index) or {}
            lead = first[1] if first is not None else ()
            for base in e.get("from") or ():
                if lead[:2] == ("from", base):
                    continue                 # the head says it already
                level = (e.get("levels") or {}).get(base)
                parts.append(f"evolves from {name_of.get(base, base)}"
                             + (f" at level {level}" if level else ""))
            for a, b, item in e.get("fused") or ():
                if lead[:3] == ("fuse", a, b):
                    continue
                other = name_of.get(b, b) if b is not None else "an item"
                parts.append(f"fusion of {name_of.get(a, a)} + {other}")
            if e.get("seals") and lead[:1] != ("seals",):
                parts.append("legendary (Medallium seal)")
            # a daily fight it stands in, when it is not the first way
            for battle in e.get("daily") or ():
                who = daily_of.get(battle)
                if who and lead[:2] != ("daily", who):
                    parts.append(self.daily_text(who))
            if not parts and MEDAL_GIFTS.get(index):
                parts.append("given by the story or a quest")
            if not parts:
                parts.append(self.nowhere_text(index))
            if parts:
                # its rank this seed first (ANT, 2026-12-17): the Watch rank
                # it takes to see it, once YStR has moved it
                rank = self.seed_rank(index)
                out[code] = (f"Rank {rank}; " if rank else "") +                     "; ".join(parts)
        return out

    def place_text(self, area_id, night, spots_of=None):
        """(text, area name): a map, its spots, and with Randomize Warp the
        doors from home to it"""
        area = MAP_NAMES.get(area_id) or MAP_NAMES.get(
            area_id.split("@")[0], area_id)
        spots_of = spots_of or {}
        text = area + (f" ({', '.join(spots_of[area])})" if area in spots_of
                       else (" (night)" if night else ""))
        if self.warp_graph is not None:
            _best, maps = self.route_search()
            lift = warp_data().get("lifts", {})
            m = area_id.split("@")[0]
            path = maps.get(m, maps.get(lift.get(m, m)))
            if path is not None:
                text += " - " + self.route_text(path, area)
        return text, area

    def earliest_text(self, index, path, spots_of, name_of, depth=0,
                      every=False):
        """(what the hint says, the area it names or None) for the first way
        in logic to fill this entry: a place, a gift, an evolution (and where
        its base form is met first), a fusion, a legendary's seals"""
        kind = path[0]
        if kind == "route":
            return self.place_text(path[1], path[3], spots_of)
        if kind == "gift":
            return f"given by the story or a quest (chapter {path[1]})", None
        if kind == "daily":
            return self.daily_text(path[1]), None
        earliest = self.earliest_routes(every)

        def first_of(other):
            got = earliest.get(other)
            if got is None or depth >= 2:
                return ""
            text, _a = self.earliest_text(other, got[1], {}, name_of,
                                          depth + 1, every)
            return f" [{name_of.get(other, other)}: {text}]"
        if kind == "from":
            base = path[1]
            e = (self.medal_info or {}).get(index) or {}
            level = (e.get("levels") or {}).get(base)
            return (f"evolve {name_of.get(base, base)}"
                    + (f" at level {level}" if level else "")
                    + first_of(base)), None
        if kind == "fuse":
            _k, a, b, item = path
            other = name_of.get(b, b) if b is not None else (item or
                                                              "an item")
            return (f"fuse {name_of.get(a, a)} + {other}" + first_of(a)
                    + (first_of(b) if b is not None else "")), None
        if kind == "seals":
            return ("legendary: fill its Medallium seal ("
                    + ", ".join(name_of.get(s, s) for s in path[1]) + ")"),                 None
        return kind, None

    # what each daily fight asks of the player, in words (ANT, 2026-12-28:
    # "say it takes the Bell", "talk to the man in the museum, rank S, and
    # the Side House's route for Corptain")
    # ({quests} is the fight's places, named; a deed without it names them)
    DAILY_DEEDS = {
        "Corptain": "talk to the man on the museum's 2F by day (he opens "
                    "the Side House's attic)",
        "Skreek": "finish the quests {quests} (they move Byrd House's "
                  "bookcase)",
        "Awevil": "pull the Waterway's levers (where chests 24, 22, 23 and "
                  "9 are) and reach the arena of chest 16",
    }

    def map_way(self, area_id) -> str:
        """", from chapter 8, rank B, with the Museum Ticket" - a map's way in
        without Randomize Warp (with it, the route says the doors)"""
        if self.warp_graph is not None:
            return ""
        costs = MAP_COSTS.get(area_id) or MAP_COSTS.get(
            area_id.split("@")[0]) or []
        if not costs:
            return ""
        chapter, watch = min(costs)
        bits = [f"from chapter {chapter}"]
        if watch:
            bits.append(f"rank {'EDCBAS'[min(watch, 5)]}")
        keys = self.map_needs(area_id.split("@")[0])
        if keys:
            bits.append("with the " + " and the ".join(keys))
        return " (" + ", ".join(bits) + ")"

    def daily_text(self, who) -> str:
        """"daily fight, a sure befriend: needs the Sapphire Bell; by day:
        Downtown Springdale (from chapter 6, with Dad's Papers)" - every
        condition of the fight (make_apworld DAILY_FIGHTS) and the route to
        each place it asks for"""
        spec = DAILY_FIGHTS[who]
        way = spec["warp" if self.warp_graph is not None else "plain"]
        parts = []
        places = list(way.get("places", ()))
        deed = self.DAILY_DEEDS.get(who)
        if deed:
            named = [p.split(" - ", 1)[1] if p.startswith("Quest Completed")
                     else p for p in places]
            parts.append(deed.format(quests=", ".join(named[:-1])
                                     + " and " + named[-1]
                                     if len(named) > 1 else "".join(named)))
            places = []
        items = list(way.get("items", ()))
        if items:
            parts.append("needs the " + " and the ".join(items)
                         + (" (it only stands while the Bell is held)"
                            if who in DAILY_BELLS else ""))
        if way.get("watch"):
            parts.append(f"Watch rank {'EDCBAS'[min(way['watch'], 5)]}")
        if places:
            parts.append("after " + ", ".join(places))
        named = set()
        maps = [(a, w) for a, w in way.get("maps", ())]
        if spec["map"] not in {a for a, _w in maps}:
            maps.append((spec["map"], "any"))
        for area_id, when in maps:
            text, area = self.place_text(area_id, False)
            if area in named:
                continue
            named.add(area)
            parts.append(("by day: " if when == "day" else "")
                         + text + self.map_way(area_id))
        return "daily fight, a sure befriend: " + "; ".join(parts)

    def extend_hint_information(self, hint_data) -> None:
        # ANT, 2026-12-01: hinting a Yo-kai's entry says every spot it
        # appears at (the "entrance" part of the hint)
        mine = {loc.address for loc in
                self.multiworld.get_locations(self.player)
                if loc.address is not None}
        texts = {code: text for code, text in
                 {**self.spot_hints(), **self.quest_hints()}.items()
                 if code in mine}
        # ANT, 2026-12-24: a quest's check says the chapter and the Watch
        # rank its quest starts at, before the rest
        for code, start in self.quest_start_hints().items():
            if code in mine:
                texts[code] = (start + "; " + texts[code]) if code in texts                     else start
        # ANT, 2026-12-15: under Randomize Warp a hinted check says the
        # doors to take from Uptown to reach it on this seed
        for code, route in self.warp_routes().items():
            if code in mine:
                texts[code] = (texts[code] + "; " + route) if code in texts                     else route
        if texts:
            hint_data.setdefault(self.player, {}).update(texts)

    def yokai_with_plan(self) -> dict:
        """The Yo-kai options, plus the shuffle itself, decided here.

        2026-11-30: the shuffle runs at generation, on the model the apworld
        carries (randomise_yokai.make_plan), and the installer only writes
        the result. Same seed, same tables as before - test_fixes.py proves
        it - but now the world knows who stands where.
        """
        out = dict(self.yokai)
        if getattr(self, "yokai_plan", None) is not None:
            out["plan"] = self.yokai_plan      # decided in generate_early
            return out
        if not (out["status"] or out["spawns"] or out["legendary"]):
            return out
        tools = yokai_tools()
        if tools is None:
            # No tools: the installer shuffles as it used to, from the seed.
            logging.warning("%s: Yo-kai tools not found, the shuffle is left "
                            "to the installer", self.player_name)
            return out
        out["plan"] = tools.make_plan(
            tools.load_model(), status=out["status"], spawns=out["spawns"],
            legendary=out["legendary"], seed=out["seed"],
            forced=self.medallium_forced(), report=lambda *_a: None)
        return out

    def generate_output(self, output_directory: str) -> None:
        """Write the .apyw1 this player installs before playing."""
        base = self.multiworld.get_out_file_name_base(self.player)
        patch = YokaiWatchPatch(
            os.path.join(output_directory, base + PATCH_ENDING),
            player=self.player, player_name=self.player_name,
            data={
                "format": 1,
                "game": self.game,
                "seed_name": self.multiworld.seed_name,
                "slot": self.player_name,
                "yokai": self.yokai_with_plan(),
                # Which Yo-kai the randomiser must leave alone, so that the
                # Medallium entries holding something important can be had
                # when the logic says. Decided by the fill, hence here.
                "medallium": self.medallium_data(),
                # Chest Sanity / Shop Sanity off: the installer leaves those
                # tables as the base game has them.
                "vanilla": self.vanilla_data(),
                # Which coin each check shows (check_classes).
                "classes": self.check_classes(),
                "quest_codes": {str(k): v for k, v in QUEST_CODES.items()},
                # The apworld that made this patch (its client's version):
                # a player whose apworld differs is warned at install
                # (2026-12-05, a tester's Torn Ofuda never drawn).
                "apworld_version": runtime_version(),
                # ... and by number, so the installer can say "too old"
                # rather than "another" (ANT, 2026-12-23): the apworld, and
                # the oldest Archipelago it runs on
                "world_version": WORLD_VERSION,
                "minimum_ap_version": MIN_AP_VERSION,
                # The client checks this against the mod it installed, so a
                # patch from another seed cannot be mistaken for this one.
                "title_id": "0004000000167700",
                "archive": "yw1_a.fa",
                # Goal Items: the installer draws the Excitement Coin as it
                "goal_token": self.goal_token(),
                # Mirapo on First Visit: the installer lifts their chapter-8
                # gate so they stand on their maps from the start
                "mirapo_first_visit": bool(
                    self.options.mirapo_first_visit.value),
                # Mirapo Warp Button: without it the installer leaves the
                # game's own Info menu (Help = the help pages)
                "mirapo_warp_button": bool(
                    self.options.mirapo_warp_button.value),
                # Swap Everywhere: without it the installer leaves the
                # game's own Yo-kai menus (swap at Eyepo only)
                "swap_everywhere": bool(
                    self.options.swap_everywhere.value),
                # Skip Cutscenes: the categories chosen, [All] spelled out;
                # the patch then carries those emptied event scripts
                "skip_cutscenes": sorted(
                    SKIP_CATEGORIES
                    if "All" in self.options.skip_cutscenes.value
                    else self.options.skip_cutscenes.value),
                # Randomize Music: [[stream played, stream put there], ...],
                # the installer copies the second under the first's name
                "music": self.music_plan(),
                # Boss Randomization ({fight: boss}, battle names; {} off)
                # and Boss Health: applied by boss_rando.py at install
                "boss_plan": self.boss_plan,
                "boss_health": self.options.boss_health.value,
                # Boss Scaling (ANT, 2026-12-22): "exp" or "stats", the
                # exponent in hundredths, Boss Strength in percent
                "boss_scaling": self.options.boss_scaling.current_key,
                "boss_exp_exponent": self.options.boss_exp_exponent.value,
                "boss_strength": self.options.boss_strength.value,
                # ANT, 2026-12-24: the three oni keep the base game's HP and
                # stats whatever the three options above say
                "exclude_oni_from_boss_multipliers": bool(
                    self.options.exclude_oni_from_boss_multipliers.value),
                # Food Shop (ANT, 2026-12-26): Jungle Hunter's trading
                # counter sells every food at its base-game price
                "food_shop": bool(self.options.food_shop.value),
                # Lens Speed (ANT, 2026-12-24): percent of the game's speed
                # at which the lens's circle fills on a hidden Yo-kai
                "lens_speed": self.options.lens_speed.value,
                # Boss Model Swap: only with a shuffle (boss_plan empty else)
                "boss_model_swap": bool(self.boss_plan
                                        and self.options.boss_model_swap.value),
                # Randomize Warp: the doors the installer rewrites, [map,
                # door, JUMP_TO, STD_POS, MoveRot] each ([] off)
                "warps": (warp_logic.exits(warp_data(), self.warp_links)
                          if self.warp_links else []),
                # and the road refusals of chapters 2-7 it lifts
                "warp_blockers": (warp_data()["blockers"]
                                  if self.warp_links else []),
                # and chapter 1's refusals, which end at the School Janitor
                "warp_janitor": (warp_data()["janitor"]
                                 if self.warp_links else None),
                # a place's refusals go with it, Watch Lock pockets refuse
                # below their rank (place_gates, 2026-12-15)
                "warp_gates": self.warp_gates(),
                # YSpR: the Medallium's world-map pins and the quest lines
                # that say where a Yo-kai is (yokai_places.py; None off)
                "yokai_places": self.yokai_places_data(),
            })
        patch.write()
        self.write_poptracker_pack(output_directory, base)

    def write_poptracker_pack(self, output_directory: str, base: str) -> None:
        """A PopTracker pack of this player's own, beside the .apyw1 (ANT,
        2026-12-02): the whole pack the apworld carries (poptracker/), under
        a name and uid of its own so it sits beside the plain one, with the
        Yo-kai spots named after this seed's Yo-kai and what they hide in -
        the names PopTracker cannot change at run time, and the slot table
        that greys them, written to match. With Boss Randomization (ANT,
        2026-12-13) its boss squares and "Reward for Beating <boss>" checks
        are named after the boss each fight puts up."""
        spots = bool(self.options.poptracker_yokai_names.value
                     and self.options.medallium_sanity.value)
        swaps = {BOSS_RANDO["pages"][f]: BOSS_RANDO["pages"][b]
                 for f, b in self.boss_plan.items() if f != b}
        # the daily fights' squares named after who stands there (ANT,
        # 2026-12-27: "Skreek (Daily fight) : Mochismo"), with YSpR
        daily = {}
        if self.options.medallium_sanity.value and                 (self.yokai_plan or {}).get("daily"):
            label = {code: name.split(" - ", 1)[-1]
                     for name, (code, _index) in MEDALLIUM.items()}
            daily = {who: label[code] for who, code in
                     self.daily_fights().items() if code in label}
        if not spots and not swaps and not daily:
            return
        try:
            files = json.loads(pkgutil.get_data(__name__,
                                                "poptracker/files.json"))
        except Exception:
            logging.warning("%s: no PopTracker pack in the apworld",
                            self.player_name)
            return
        client = client_folder()
        if not client:
            return
        if client not in sys.path:
            sys.path.insert(0, client)
        import importlib
        names = importlib.import_module("poptracker_names")
        texts = {rel: pkgutil.get_data(__name__, "poptracker/" + rel)
                 .decode("utf-8") for rel in files
                 if rel.endswith((".json", ".lua"))}
        if spots:
            name_of_location = {code: name.split(" - ", 1)[-1]
                                for name, (code, _index) in MEDALLIUM.items()}
            tree, lua = names.build(self.yokai_slots(), name_of_location,
                                    self.slot_info())
            texts["locations/yokai_spots.json"] = tree
            texts["scripts/yokai_slots.lua"] = lua
        if swaps:
            boss_name = {page: name.split(" - ", 1)[-1]
                         for name, (_code, page, *_rest) in BOSSES.items()}
            texts.update(names.boss_names(swaps, boss_name, texts))
        if daily and hasattr(names, "daily_names"):
            texts.update(names.daily_names(daily, texts))
        seed = self.multiworld.seed_name
        path = os.path.join(output_directory, base + "_PopTracker.zip")
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for rel in files:
                if rel == "manifest.json":
                    manifest = json.loads(texts[rel])
                    manifest["package_uid"] = f"yokai_watch_1_{seed}_{self.player}"
                    manifest["name"] = (f"Yo-kai Watch 1 - {self.player_name} "
                                        f"({seed})")
                    data = json.dumps(manifest, indent=1).encode()
                elif rel in texts:
                    data = texts[rel].encode("utf-8")
                else:
                    data = pkgutil.get_data(__name__, "poptracker/" + rel)
                z.writestr(rel, data)

    def fill_slot_data(self) -> Mapping[str, Any]:
        return {
            "locations": {str(code): game_id
                          for _name, (code, game_id, _ch) in LOCATIONS.items()},
            "items": {str(code): item for _name, (code, item) in ITEMS.items()},
            "markers": MARKERS,
            "shop_flags": {str(flag): game_id
                           for flag, game_id in SHOP_FLAGS.items()},
            "starter_grants": {str(game_id): grant
                               for game_id, grant in STARTER_GRANTS.items()},
            # The same four values the .apyw1 carries, so the client can tell
            # the room it joined from the mod it installed. The patch is what
            # builds the world; this is only the check.
            "yokai_status": self.yokai["status"],
            "yokai_spawns": self.yokai["spawns"],
            "yokai_legendary": self.yokai["legendary"],
            "befriend_rate": self.yokai["friend"],
            "experience_rate": self.yokai["exp"],
            "money_rate": self.yokai["money"],
            "befriend_all": self.yokai["befriend_all"],
            "befriend_guarantee": self.yokai["befriend_guarantee"],
            "infinite_stamina": bool(self.options.infinite_stamina.value),
            "character": self.character_name(),
            "mirapo_first_visit": bool(
                self.options.mirapo_first_visit.value),
            "mirapo_warp_button": bool(
                self.options.mirapo_warp_button.value),
            # Randomize Warp: every shuffled door and where it lands, for
            # the client's spoiler files ([] off)
            "warps": self.warp_spoiler(),
            # ... and how far ahead a place is in logic, for PopTracker
            # (tracker_warps.py, 2026-12-19)
            "area_in_logic_from_chapter":
                int(self.options.area_in_logic_from_chapter.value),
            # ... and whether the Infinite Inferno is in logic from chapter 4
            # (PopTracker: $inferno_early, the walk's places)
            "early_infinite_inferno": self.inferno_early(),
            "yokai_seed": self.yokai["seed"],
            # Medallium index -> location id, for the entries that are
            # locations in this seed; empty without Medallium Sanity.
            "medallium": {str(index): MEDALLIUM[name][0]
                          for name, (index, _k, _f)
                          in getattr(self, "medallium_locations", {}).items()},
            "medallium_trigger": self.medallium_trigger(),
            # Boss Sanity: boss Medallium page -> location id, read in the
            # befriended bitfield whatever the trigger; empty off.
            "bosses": {str(page): BOSSES[name][0]
                       for name, (page, _f)
                       in getattr(self, "boss_locations", {}).items()},
            # Boss Randomization: Medallium page of the fight's own boss ->
            # page of the boss fought there (the tracker moves the squares)
            "boss_swaps": {str(BOSS_RANDO["pages"][f]):
                           BOSS_RANDO["pages"][b]
                           for f, b in self.boss_plan.items() if f != b},
            # PopTracker's spawn panel (2026-11-30): with Medallium Sanity,
            # each slot of the base game ("map|zone|script") -> the location
            # of the Medallium entry whose Yo-kai holds it in this seed.
            "medallium_sanity": bool(self.options.medallium_sanity.value),
            "yokai_slots": self.yokai_slots(),
            # the daily fights' squares: whose entry ticks each
            "daily_fights": self.daily_fights(),
            "yokai_spots": self.yokai_spots(),
            # hiding slot -> [objects, chance, night] for the Yo-kai there
            "yokai_slot_info": self.slot_info(),
            # the client names the PopTracker spots after this seed's Yo-kai
            "poptracker_yokai_names": bool(
                self.options.poptracker_yokai_names.value),
            # Bug Sanity: in-game creature item -> location id; empty off.
            "creatures": {item: CREATURES[name][0] for name, item
                          in getattr(self, "creature_locations", {}).items()},
            "medallium_forced": self.medallium_forced(),
            # Traps: archipelago id -> what the client plays ("terror",
            # "time"). Not in "items": there is nothing to put in the bag.
            "traps": {str(code): kind for code, kind in TRAPS.values()},
            "vanilla": self.vanilla_data(),
            # Progressive Watch: the in-game id it travels under (no item has
            # it - the client writes the rank instead) and the highest count.
            "progressive_watch": {"item": ITEMS[WATCH_ITEM][1],
                                  "copies": WATCH_COPIES},
            # Every coin carries a check's code in its quantity: a script
            # check's code is its game id, a quest's is in quest_codes. The
            # class decides which coin (check_classes); the client sets the
            # flags the scripts choose by.
            "coins": {"p": "0xcb567d2c", "u": "0x5be960bd", "f": "0xac952579"},
            "quest_codes": {str(code): game_id
                            for game_id, code in QUEST_CODES.items()},
            "classes": self.check_classes(),
            "start_with_bicycle": bool(self.options.start_with_bicycle.value),
            "death_link": bool(self.options.death_link.value),
            "item_notifications": bool(
                self.options.item_notifications.value),
            # What the bubbles colour as progression, like the coins
            # (check_classes): the items the END of the game needs. A
            # quest's hand-overs are progression for the logic only.
            "goal_item_ids": sorted(ITEM_NAME_TO_ID[n] for n in GOAL_ITEMS
                                    if n in ITEM_NAME_TO_ID),
            # The goal, checked by the client in the game's Medallium: the
            # boss pages of each boss condition (all must read befriended),
            # how many Yo-kai pages the Medallium condition wants (0 = off),
            # and how many conditions must hold.
            "goal": {
                "bosses": {g: GOAL_BOSSES[g] for g in self.goal_conditions()
                           if g in GOAL_BOSSES},
                "medallium": (self.options.goal_medallium_count.value
                              if "medallium" in self.goal_conditions() else 0),
                "pages": GOAL_PAGES,
                "required": self.goals_required(),
                # Goal Items: the token's id and how many, counted by the
                # client from the server's history
                "items": ({"id": ITEM_NAME_TO_ID[self.goal_token()],
                           "name": self.goal_token(),
                           "required": self.goal_items_required()}
                          if self.goal_token() else None),
            },
        }
