"""The Yo-kai Watch 1 client, in Archipelago's own window.

Open Patch modifies the game; this connects the game to the room, and that is
all it does.

Everything that touches the emulator's memory is the code that always did it -
`ap/client/ap_client.py`'s `Client` - reused rather than rewritten, because
every crash this project has been blamed for happened on a write and that code
is the part that was made safe the hard way. What is new here is the transport
(Archipelago's `CommonContext` in place of our own websocket loop) and where
the messages go (the window's log in place of a console).

Commands, in the window's input box:

    /connect <host:port>   the room, like any Archipelago client
    /game                  re-attach to Azahar and the save that is loaded
    /patch <file>           install a .apyw1 (no argument: a file dialog)
    /installed             which patch is installed, and where things are
    /warps <folder>        the door spoiler (no argument: the output folder)
    /tp <place> <door>     debug: go to a place (its main door, or that one)
    /story [skip | c s]    debug: where the story is; play the step it waits on
    /debug                 show the diagnosis lines in this window (or hide)

The two connections are kept apart on purpose. The room is Archipelago's to
manage, and it reconnects on its own; the emulator is ours, and it comes and
goes as the player starts Azahar, loads a save, or closes the lot - so the
game side attaches, notices when it is gone, and attaches again, saying so
once rather than every second.
"""

import asyncio
import os
import sys
import time


def _trace(step):
    """Breadcrumbs for a process that has no console and no log yet.

    Started by the Launcher, this module is imported in a spawned child whose
    output goes nowhere a player can see, and when it dies before reaching
    Archipelago's logging there is nothing at all to look at. Which happened,
    and these three lines are what found it. Off unless YW1_TRACE names a file
    to append to:

        $env:YW1_TRACE = "$env:TEMP\yw1_trace.txt"
    """
    if not os.environ.get("YW1_TRACE"):
        return
    try:
        with open(os.environ["YW1_TRACE"], "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%H:%M:%S')} {os.getpid()} {step}\n")
    except OSError:
        pass


_trace("module: start")

try:
    import Utils
except ModuleNotFoundError:
    # Run as a file rather than started by the Launcher, which puts
    # Archipelago's root on the path itself. A world sits two folders below
    # that root.
    sys.path.insert(0, os.path.dirname(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__)))))
    import Utils

from CommonClient import (ClientCommandProcessor, CommonContext, get_base_parser,
                          gui_enabled, logger, server_loop)
# a command that takes a path gets its text as typed: the ordinary split eats
# the backslashes of a Windows path
from MultiServer import mark_raw


def game_side_folder():
    """ap/client, wherever the project is.

    The apworld knows how to find it - by walking up when it is loaded from
    inside the project, or by the marker left beside it when it was installed
    into someone's `custom_worlds` - so ask the package first. The walk below
    is for running this file on its own, outside any apworld.
    """
    try:
        from . import client_folder
    except ImportError:
        client_folder = None
    if client_folder is not None:
        found = client_folder()
        if found:
            return found

    here = os.path.dirname(os.path.abspath(__file__))
    for _ in range(8):
        parent = os.path.dirname(here)
        if parent == here:
            break
        here = parent
        found = os.path.join(here, "client", "ap_client.py")
        if os.path.exists(found):
            return os.path.dirname(found)
    raise ImportError("ap/client not found beside the apworld: "
                      "this client must stay in the project")


_trace("module: Utils and CommonClient imported")
_FOLDER = game_side_folder()
sys.path.insert(0, _FOLDER)
try:
    import ap_client            # noqa: E402  the proven game side
    import game                 # noqa: E402
    import install              # noqa: E402
    import journal              # noqa: E402
    import whereami             # noqa: E402
finally:
    # Taken straight back out. ap/client holds modules with plain names -
    # `game`, `state`, `flags`, `inventory` - and ap_client puts that folder at
    # the FRONT of the path when it is imported; leaving it there would hand
    # those modules to anything in Archipelago that imports the same name.
    sys.path[:] = [p for p in sys.path if p != _FOLDER]

# Everything the game side says goes to the window instead of to a console.
# Assigning a module global named `print` shadows the builtin for that module
# only, which is why the proven file did not have to be touched to say its
# forty-odd lines somewhere else.
ap_client.print = logger.info
_trace("module: game side imported")


def fix_scroll_effect():
    """Stop every click in the window printing a traceback.

    Archipelago's `data/client.kv` asks its scroll boxes for kivy's plain
    `ScrollEffect`, and those boxes are kivymd's `MDScrollView`, whose
    `on_touch_up` calls `effect_x.reset_scale()` unconditionally - a method
    only kivymd's own stretch effect has. So a mouse-up anywhere over the log
    raises `AttributeError: 'ScrollEffect' object has no attribute
    'reset_scale'`, which Archipelago catches and logs: harmless, and it
    makes a working client look broken.

    The mismatch is upstream's, in both the kivymd that is published and the
    commit Archipelago pins, so it is patched here rather than waited for.
    The no-op is the right body: a `ScrollEffect` does no scaling, so it has
    nothing to reset.

    Called after kvui is imported, never before: kvui asserts that kivy has
    not been imported yet.
    """
    from kivy.effects.scroll import ScrollEffect
    if not hasattr(ScrollEffect, "reset_scale"):
        ScrollEffect.reset_scale = lambda self, *args: None
        return True
    return False


class YW1CommandProcessor(ClientCommandProcessor):
    def _cmd_game(self):
        """Re-attach to Azahar and the save that is loaded."""
        self.ctx.rpc = None
        self.ctx.inventory_base = None
        self.ctx.waiting_said = False
        self.output("reconnecting to the game...")

    @mark_raw
    def _cmd_patch(self, path: str = ""):
        """Install a .apyw1. Without an argument, opens a file dialog."""
        chosen = path.strip().strip('"')
        if not chosen:
            try:
                chosen = Utils.open_filename(
                    "Choose your room's patch",
                    (("Patch Yo-kai Watch 1", (install.PATCH_ENDING,)),)) or ""
            except Exception as error:
                self.output(f"no file dialog possible "
                            f"({game.describe(error)}): "
                            f"give the path to /patch")
                return
        if not chosen:
            self.output("cancelled")
            return
        asyncio.create_task(self.ctx.install_patch(chosen))

    @mark_raw
    def _cmd_spots(self, yokai: str = ""):
        """List the Yo-kai spots of the map you are on, the Medallium check
        each one holds in this seed, and which are done. With a Yo-kai's
        name (/spots Dulluma): that Yo-kai's spots on every map."""
        def name(loc):
            try:
                return self.ctx.location_names.lookup_in_slot(loc)
            except Exception:
                return None
        for line in self.ctx.spots_report(name, yokai):
            self.output(line)

    @mark_raw
    def _cmd_warps(self, folder: str = ""):
        """Randomize Warp: write the door spoiler, two text files - every
        shuffled door and where it lands, and the ones already walked - in
        Archipelago's output folder, or in the folder given (created if it
        does not exist; a name alone goes inside the output folder)."""
        try:
            output = Utils.user_path("output")
        except Exception:
            output = os.path.join(game_side_folder(), "warp_spoilers")
        chosen = os.path.expandvars(os.path.expanduser(
            folder.strip().strip('"').strip()))
        # a full path stands on its own, anything else starts at output
        where = os.path.normpath(os.path.join(output, chosen))
        try:
            got = self.ctx.warp_spoiler(where)
        except OSError as error:
            self.output(f"cannot write in {where}: {game.describe(error)}")
            return
        if isinstance(got, str):
            self.output(got)
            return
        for path in got:
            self.output(f"written: {path}")

    @mark_raw
    def _cmd_tp(self, place: str = ""):
        """Debug: teleport to a place's main door, or to the door whose
        number follows (/tp Downtown Springdale 12). /tp list names every
        place. It ignores the logic and the story: it can take you where you
        are not meant to be yet."""
        for line in self.ctx.teleport_to(place):
            self.output(line)

    @mark_raw
    def _cmd_story(self, what: str = ""):
        """Debug: where the story stands. /story skip plays the step it waits
        on, wherever its trigger is (it sends you to its map); /story 4 21 plays
        steps until chapter 4's step 21 is next. Each step plays as in the
        game, the items it asks for included. Save first."""
        for line in self.ctx.story_command(what):
            self.output(line)

    def _cmd_debug(self):
        """Show the client's diagnosis lines in this window, or hide them
        again. They are always written to research/client_debug.log beside
        the client: send that file with a bug report."""
        ap_client.show_debug = not ap_client.show_debug
        self.output("diagnosis lines " + ("shown" if ap_client.show_debug
                                          else "hidden") + "; all of them "
                    f"are in {os.path.normpath(ap_client.DEBUG_LOG)}")

    def _cmd_goal(self):
        """Where the goal stands: the boss, the Medallium, the Goal Items
        collected out of those needed."""
        line = self.ctx.goal_items_line()
        if line:
            self.output(line)
        said = getattr(self.ctx, "goal_said", None)
        self.output(f"goal: {said}" if said else
                    "goal: read once a save is loaded")

    def _cmd_actual_save(self):
        """Make the save loaded in the game this seed's save (even one
        played with another seed). What it has already done does not count."""
        self.output(self.ctx.adopt_loaded_save())

    @mark_raw
    def _cmd_azahar(self, path: str = ""):
        """Start Azahar on the game (or say that it is already running). With
        a path - azahar.exe, or its folder - the client remembers it first:
        for an Azahar it does not find by itself."""
        if path.strip() and not install.set_emulator_exe(
                path, report=self.output):
            return
        self.ctx.launched = True
        install.start_emulator(report=self.output)

    def _cmd_installed(self):
        """Which patch is installed, and where the game and emulator are."""
        done, where = install.installed(), install.read_json(install.SETUP)
        self.output(f"game     : {where.get('game') or '(unknown)'}")
        self.output(f"emulator : {where.get('emulator') or '(unknown)'}")
        if done:
            self.output(f"patch    : {done.get('patch')} ({done.get('when')})")
            self.output(f"           seed {done.get('seed_name')}, "
                        f"slot {done.get('slot')}, Yo-kai {done.get('yokai')}")
        else:
            self.output("patch    : nothing installed - /patch <file.apyw1>")


class YW1Context(CommonContext, ap_client.Client):
    """Archipelago's client, with our game side bolted on.

    The inheritance is the point: `CommonContext` brings the room, the window,
    the commands and the reconnection, and `ap_client.Client` brings every
    method that reads or writes the game. Only `__init__` collides, and it is
    called explicitly - `Client.__init__` is deliberately NOT run, because it
    connects to the emulator before returning and here that has to be allowed
    to fail and be retried.
    """

    game = "Yo-kai Watch 1"
    items_handling = 0b111          # the server hands over everything
    command_processor = YW1CommandProcessor

    def __init__(self, server_address, password):
        CommonContext.__init__(self, server_address, password)
        self.rpc = None
        self.inventory_base = None
        self.waiting_said = False
        # Azahar is started once per run of the client, not every time the
        # emulator is missing: a player who closed it on purpose should not
        # have it reopened under them, and /azahar is there to ask again.
        self.launched = False
        self.reset_state()

    async def send(self, *packets):
        """What the game side calls to talk to the room."""
        await self.send_msgs(list(packets))

    async def server_auth(self, password_requested: bool = False):
        if password_requested and not self.password:
            await super().server_auth(password_requested)
        await self.get_username()
        await self.send_connect()

    def run_gui(self):
        from kvui import GameManager     # before kivy: kvui asserts on that
        fix_scroll_effect()

        class YW1Manager(GameManager):
            logging_pairs = [("Client", "Archipelago")]
            base_title = "Archipelago Yo-kai Watch 1 Client"

            def update_texts(self, dt):
                # Goal Items in the window's title, always in sight (ANT,
                # 2026-12-04: "Collected : 16/30")
                super().update_texts(dt)
                line = self.ctx.goal_items_line() if self.ctx.server \
                    else None
                if line:
                    self.title += f" | {line}"

        self.ui = YW1Manager(self)
        self.ui_task = asyncio.create_task(self.ui.async_run(), name="UI")

    async def install_patch(self, path):
        """Apply a .apyw1 without freezing the window.

        Repacking the archive is 368 MiB of work and some seconds of it, so it
        runs in a thread: the log keeps scrolling and the room stays connected
        while the game is being built.
        """
        logger.info(f"installing {os.path.basename(path)}...")
        self.installing = True
        try:
            done = await asyncio.to_thread(install.install, path,
                                           report=logger.info)
        except SystemExit as refused:
            self.install_refused(path, refused)
            return
        except Exception as error:
            logger.exception("the install failed")
            self.install_refused(path, error)
            return
        finally:
            self.installing = False
        logger.info(f"installed: seed {done.get('seed_name')}, "
                    f"slot {done.get('slot')}")
        logger.info("restart Azahar so it reads the new mod, "
                    "then /connect")
        # The patch knows which slot it is for, so the player should not have
        # to type it.
        if not self.auth and done.get("slot"):
            self.username = done["slot"]

    def install_refused(self, path, why):
        """2026-12-19 (ANT): an install that failed said so in one line, then
        Azahar started on the OLD seed's mod - played for an hour before the
        doors gave it away. Now a window says it and the game is not started
        (/azahar still does)."""
        self.launched = True
        text = (f"{os.path.basename(path)} was NOT installed: {why}\n\n"
                f"The game still has the previous seed's mod. Do not play "
                f"this seed until its patch is installed.")
        logger.error(text)
        self.warn_window("Patch not installed", text)

    def warn_window(self, title, text):
        try:
            if getattr(self, "ui", None):
                self.gui_error(title, text)
        except Exception:
            pass

    def on_deathlink(self, data: dict):
        """A death from the room: CommonContext logs it, the game owes it."""
        super().on_deathlink(data)
        self.on_death_received(data)

    def on_package(self, cmd: str, args: dict):
        if cmd == "RoomInfo":
            self.seed = args.get("seed_name") or "?"
            # How many of this seed's items are already in the game. Needed
            # before the first ReceivedItems, which the server sends in full on
            # every connection.
            self.applied = self.load_applied()
        elif cmd == "Connected":
            self.slot_number = args.get("slot")
            ap_client.SLOT = self.auth or self.username or "?"
            self.load_slot_data(args.get("slot_data") or {})
            self.checked = set(args.get("checked_locations", []))
            logger.info(f"{len(self.checked)} location(s) already found")
            if self.death_link:
                # CommonContext adds the tag and routes Bounced to on_deathlink
                asyncio.create_task(self.update_death_link(True))
                logger.info("Death Link on")
        elif cmd == "ReceivedItems":
            items = args["items"]
            start = args.get("index", 0)
            self.note_watch(start, [getattr(entry, "item", None)
                                    if not isinstance(entry, dict)
                                    else entry["item"] for entry in items])
            # The server resends a slot's whole history on every connection, so
            # without a memory of what was handed over, reconnecting granted
            # the lot again - and this client gets restarted a great deal.
            skip = max(0, self.applied - start)
            for entry in items[skip:]:
                # Who sent it and how important it is ride along, for the
                # bubble the game shows once it is in the bag.
                get = (entry.get if isinstance(entry, dict)
                       else lambda k, e=entry: getattr(e, k, None))
                if get("item") is None:
                    self.pending.append(None)
                    continue
                self.pending.append(ap_client.Received(
                    get("item"), get("player"), get("location"),
                    get("flags") or 0))
            self.applied = max(self.applied, start + len(items))
            self.save_applied()
            if skip:
                logger.info(f"{len(items)} item(s) received, {skip} already "
                            f"handed over, {len(items) - skip} to hand over")
            elif items:
                logger.info(f"{len(items)} item(s) received from the server")
        elif cmd == "PrintJSON" and args.get("type") == "ItemSend":
            # The window already shows the line; this is for the journal, which
            # reads like the server's own log without the apworld carrying any
            # strings.
            sent = args.get("item")
            journal.sent(
                self.location_name(getattr(sent, "location", None)),
                self.item_name(getattr(sent, "item", None)),
                mine=args.get("receiving") == self.slot_number)
            # Found here for another player: a bubble too ("You sent ...").
            receiving = args.get("receiving")
            if (getattr(sent, "player", None) == self.slot_number
                    and receiving not in (None, self.slot_number)):
                self.notify_sent(getattr(sent, "item", None),
                                 getattr(sent, "flags", 0), receiving)


async def attach(ctx):
    """Find Azahar, then the loaded save. Neither being there is normal.

    The client is started before both, every time - from the Launcher, before
    the emulator is even open - so this is a wait, not an error. It says so
    once and then keeps quiet.
    """
    if ctx.rpc is None:
        try:
            ctx.rpc = game.connect()
        except Exception as error:
            if not ctx.launched:
                # The game is not up, and this client has not tried yet: start
                # it. After any patch install, never before - the archive is
                # read at boot, so a game started first would be playing the
                # mod as it was.
                ctx.launched = True
                await asyncio.to_thread(install.start_emulator,
                                        report=logger.info)
                return False
            if not ctx.waiting_said:
                logger.info(f"waiting for Azahar and the game "
                            f"({game.describe(error)})")
                ctx.waiting_said = True
            return False
        ctx.inventory_base = None
        ctx.where = whereami.Where(ctx.rpc, ap_client.MAP_NAMES)
        ctx.waiting_said = False
        logger.info("Azahar found")
    if ctx.inventory_base is None:
        try:
            ctx.inventory_base = game.find_inventory(ctx.rpc)
        except Exception as error:
            logger.info(f"the game went away ({game.describe(error)})")
            ctx.rpc = None
            return False
        if ctx.inventory_base is None:
            if not ctx.waiting_said:
                logger.info("waiting for a save to be loaded")
                ctx.waiting_said = True
            return False
        # The containers exist a moment before the game has finished setting
        # the save up, so writes hold off for a while after finding them.
        ctx.found_at = time.monotonic()
        ctx.flags = None
        ctx.flags_primed = False
        # A new attach may be another save: read the Medallium afresh. What
        # the server already has is filtered out by `checked` anyway.
        ctx.medal_sent = set()
        ctx.medal_warned = False
        ctx.goal_said = None
        ctx.story = None
        ctx.story_said = None
        ctx.waiting_said = False
        logger.info("save loaded")
        ap_client.debug(f"inventory at {ctx.inventory_base:#010x}")
    return True


async def game_loop(ctx):
    """Keep the emulator attached, and poll it once a tick."""
    while not ctx.exit_event.is_set():
        if not await attach(ctx):
            await asyncio.sleep(3.0)
            continue
        # Is it still there? `tick` catches its own read failures and carries
        # on, which is right while playing but would leave a closed emulator
        # unnoticed for ever, so the connection is probed before each tick.
        try:
            ctx.rpc.read(ctx.inventory_base, 4)
        except Exception as error:
            logger.info(f"the game went away ({game.describe(error)}) - "
                        f"reconnecting")
            ctx.rpc = None
            ctx.waiting_said = False
            continue
        if ctx.slot_number is None:
            # Attached but not in a room yet: nothing to report to.
            await asyncio.sleep(1.0)
            continue
        try:
            await ctx.tick()
        except Exception as error:
            logger.exception(f"the game loop stumbled: {game.describe(error)}")
        await asyncio.sleep(ap_client.POLL)


def launch(*args):
    """What the Launcher starts, in a process of its own.

    A process of its own and not a call in the Launcher: `kvui` asserts that
    kivy has not been imported yet, and in the Launcher it has.
    """
    async def main():
        parser = get_base_parser(description="Yo-kai Watch 1 Client")
        parser.add_argument("patch", default="", type=str, nargs="?",
                            help="a .apyw1 to install before playing")
        # Archipelago's base parser has no --name, and the slot name is worth
        # one: a patch carries it, so opening a patch means never typing it.
        parser.add_argument("--name", default=None, dest="slot_name",
                            help="the slot name (otherwise the patch's)")
        parsed = parser.parse_args(args)

        ctx = YW1Context(parsed.connect, parsed.password)
        if parsed.slot_name:
            ctx.username = parsed.slot_name
        ctx.server_task = asyncio.create_task(server_loop(ctx),
                                              name="server loop")
        if gui_enabled:
            ctx.run_gui()
        ctx.run_cli()

        if parsed.patch:
            # Open Patch arrives here: the window is already up, so the
            # install is watched rather than guessed at.
            await ctx.install_patch(parsed.patch)
        else:
            done = install.installed()
            if done:
                logger.info(f"mod installed: {done.get('patch')} "
                            f"(seed {done.get('seed_name')})")
            else:
                logger.info("no patch installed: /patch <file.apyw1>, "
                            "or 'Open Patch' in the Launcher")

        watcher = asyncio.create_task(game_loop(ctx), name="YW1GameWatcher")
        await ctx.exit_event.wait()
        ctx.server_address = None
        await watcher
        await ctx.shutdown()

    _trace(f"launch: called with {args}")
    Utils.init_logging("YW1Client", exception_logger="Client")
    _trace("launch: log ready")
    lock = install.only_one_client()
    if lock is None:
        logger.error("a Yo-kai Watch 1 client is already running. Two clients on "
                     "the same slot would both write the received items "
                     "into the save: close the other one first.")
        Utils.messagebox("Yo-kai Watch 1",
                         "A client is already running. Close it before opening "
                         "another one.", error=True)
        return
    # colorama writes to stdout to set it up, and there is no stdout when the
    # Launcher was started without a console - which is the point of starting
    # it that way. The window does not need it; a console would.
    colours = None
    if sys.stdout is not None:
        import colorama
        colorama.init()
        colours = colorama
    try:
        asyncio.run(main())
    finally:
        if colours is not None:
            colours.deinit()
        lock.close()


if __name__ == "__main__":
    launch(*sys.argv[1:])
