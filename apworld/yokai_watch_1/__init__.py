"""Archipelago world for Yo-kai Watch 1 (USA, 3DS).

Checks reach the client through a sentinel item the mod grants in place of the
real one, carrying the location id as its quantity. See ap/research/notes.md.
"""

import json
import logging
import os
import pkgutil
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
                   GOAL_BOSSES, GOAL_CHAPTER, GOAL_PAGES, ITEMS, SHOPS,
                   ITEM_NAME_TO_ID, KEY_ITEM_IDS, LOCATION_NAME_TO_ID,
                   LOCATIONS, MARKERS, MEDALLIUM, MEDALLIUM_RULES,
                   MEDALLIUM_SHARED, NEEDS, POOL, PROGRESSION, SHOP_FLAGS,
                   STARTER, STARTER_GRANTS, STORY_WATCH, WATCH_COPIES,
                   WATCH_ITEM, WATCH_RULES)
from .data import TRAPS
from .options import (BefriendRate, ChangeTimeTrapWeight, ExperienceRate,
                      MoneyRate,
                      InfiniteStamina, ItemNotifications,
                      StartWithBicycle, TerrorTimeTrapWeight, TrapPercentage,
                      YokaiWatchOptions)


CLIENT_NAME = "Yo-kai Watch 1 Client"
# YStR's YAML entries -> the parts randomise_yokai.py shuffles
STATUS_PART = {"Rank": "rank", "Befriend Rate": "befriend",
               "Tribe": "tribe", "Rarity": "rarity"}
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


class YokaiWatchItem(Item):
    game = "Yo-kai Watch 1"


class YokaiWatchLocation(Location):
    game = "Yo-kai Watch 1"


class YokaiWatchWeb(WebWorld):
    theme = "grass"
    # The YAML's sections. Only the ones ANT named; everything else stays in
    # Archipelago's default "Game Options".
    option_groups = [
        OptionGroup("Quality of Life", [StartWithBicycle, ItemNotifications,
                                        BefriendRate, ExperienceRate,
                                        MoneyRate,
                                        InfiniteStamina]),
        OptionGroup("Traps", [TrapPercentage, TerrorTimeTrapWeight,
                              ChangeTimeTrapWeight]),
        OptionGroup("Death Link", [DeathLink]),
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
        self.vanilla_events = {}
        for name, (code, _game_id, chapter) in LOCATIONS.items():
            region = regions[chapter]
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
        self.create_creatures(order, regions)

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
                self.edge_rule(tuple(required), watch))

        finale = Region("Finale", self.player, self.multiworld)
        self.multiworld.regions.append(finale)
        everything = tuple(required + list(GATES.get(order[-1], [])))
        regions[order[-1]].connect(
            finale, "Finale",
            self.edge_rule(everything, max(STORY_WATCH.values(), default=0)))

        # The goal conditions, each an event. McKraken and Wobblewok are
        # chapter 11 fights, filed where the whole of chapter 11 has been
        # played; the Medallium count where everything is open.
        goal_region = regions.get(GOAL_CHAPTER, regions[order[-1]])
        self.goal_events = []
        for goal in self.goal_conditions():
            label = {"mckraken": "McKraken", "wobblewok": "Wobblewok",
                     "medallium": "Medallium"}[goal]
            region = finale if goal == "medallium" else goal_region
            event = YokaiWatchLocation(self.player, f"Goal: {label}", None,
                                       region)
            event.place_locked_item(YokaiWatchItem(
                f"{label} goal", ItemClassification.progression, None,
                self.player))
            region.locations.append(event)
            self.goal_events.append(f"{label} goal")

    def edge_rule(self, items: tuple, watch: int):
        """A chapter edge: the story's keys, and the Watch rank its locks ask."""
        if not items and not watch:
            return None
        player = self.player
        return lambda state: (state.has_all(items, player)
                              and state.has(WATCH_ITEM, player, watch))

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

    def goal_conditions(self) -> list:
        """The goal conditions the YAML turned on, McKraken if none is."""
        on = [goal for goal, option in (
            ("mckraken", self.options.goal_mckraken),
            ("wobblewok", self.options.goal_wobblewok),
            ("medallium", self.options.goal_medallium)) if option.value]
        return on or ["mckraken"]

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
        return max(1, min(self.options.goals_required.value,
                          len(self.goal_conditions())))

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
        if not self.options.medallium_sanity.value:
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
            chapter, kind, _extra, _watch = rules[index]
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

    def create_creatures(self, order, regions) -> None:
        """Bug Sanity: one location per bug and fish species (rare forms
        too). ANT's logic, 2026-11-28: every bug from chapter 2 with the Bug
        Net, every fish from chapter 5 with the Fishing Rod."""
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
            chapter, tool = (2, "Bug Net") if bug else (5, "Fishing Rod")
            target = min((c for c in order if c >= chapter), default=order[-1])
            location = YokaiWatchLocation(player, name, code, regions[target])
            location.access_rule = (lambda state, t=tool:
                                    state.has(t, player))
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
        for name, (index, kind, _filler) in getattr(
                self, "medallium_locations", {}).items():
            if kind != "wild":
                continue
            item = self.multiworld.get_location(name, self.player).item
            if item is not None and (item.advancement or item.useful):
                out.add(MEDALLIUM_SHARED[index])
        return sorted(out)

    def medallium_data(self) -> dict:
        if not getattr(self, "medallium_locations", None):
            return {"sanity": False}
        return {"sanity": True, "trigger": self.medallium_trigger(),
                "forced": self.medallium_forced()}

    def set_rules(self) -> None:
        # A Medallium entry in a place with a key of its own (the museum, the
        # school...) waits on that key as well as on its chapter.
        # And the Watch rank its Yo-kai (or a lock on the way) asks for.
        player = self.player
        rules = MEDALLIUM_RULES[self.medallium_trigger()]
        for name, (index, _kind, _filler) in self.medallium_locations.items():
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
        quest_needs = QUEST_NEEDS if self.options.quest_sanity.value else {}
        for name in sorted(set(NEEDS) | set(WATCH_RULES) | set(quest_needs)):
            needed = tuple(dict.fromkeys(
                list(NEEDS.get(name, ())) + list(quest_needs.get(name, ()))))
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

        # X of the goal conditions, as the YAML asks. The client reports the
        # goal itself, from the Medallium, once that many are met in game.
        events, need = tuple(self.goal_events), self.goals_required()
        self.multiworld.completion_condition[self.player] = (
            lambda state: sum(state.has(e, self.player) for e in events) >= need
        )

    def classification(self, name: str) -> ItemClassification:
        if name in TRAPS:
            return ItemClassification.trap
        if name in PROGRESSION:
            return ItemClassification.progression
        if name in QUEST_ITEMS and self.options.quest_sanity.value:
            return ItemClassification.progression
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
        return self.options.filler_item.chosen(self.random)

    def generate_early(self) -> None:
        # The story rewards are filler only (their quests are not modelled),
        # so the chests and the shop lines are where everything a run needs
        # goes. With both left vanilla there is no room for it at all.
        if not self.options.chest_sanity.value                 and not self.options.shop_sanity.value:
            raise OptionError(
                f"{self.player_name}: Chest Sanity and Shop Sanity cannot both "
                f"be off - the items a run needs would have nowhere to go")
        # Decided ONCE, here, because both the slot data and the patch carry
        # it and a second draw from self.random would hand the client two
        # different worlds to build.
        self.yokai = {
            # YStR's parts, as randomise_yokai.STATUS_PARTS names them
            "status": sorted(STATUS_PART[k] for k in
                             self.options.yokai_status_randomizer.value),
            "money": self.options.money_rate.value / 100,
            "spawns": bool(self.options.yokai_spawn_randomizer.value),
            "legendary": bool(self.options.legendary_randomizer.value),
            "friend": self.options.befriend_rate.value / 100,
            "exp": self.options.experience_rate.value / 100,
            "seed": self.random.randrange(1 << 31),
        }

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
                "yokai": self.yokai,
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
                # The client checks this against the mod it installed, so a
                # patch from another seed cannot be mistaken for this one.
                "title_id": "0004000000167700",
                "archive": "yw1_a.fa",
            })
        patch.write()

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
            "infinite_stamina": bool(self.options.infinite_stamina.value),
            "yokai_seed": self.yokai["seed"],
            # Medallium index -> location id, for the entries that are
            # locations in this seed; empty without Medallium Sanity.
            "medallium": {str(index): MEDALLIUM[name][0]
                          for name, (index, _k, _f)
                          in getattr(self, "medallium_locations", {}).items()},
            "medallium_trigger": self.medallium_trigger(),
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
            },
        }
