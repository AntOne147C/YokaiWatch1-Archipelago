"""A readable record of what was found and what arrived.

ANT asked for the Archipelago loot log, in game if possible. In game is a dead
end for now: adding a `TEXT_INFO` row renders an empty string (see notes.md), so
there is nowhere to put our own text on screen. This is the next best thing — a
Markdown table written as it happens, which opens in the app and updates while
the game runs.

The names come from the project's own research tables rather than from slot data,
so the client can name any in-game id without the apworld having to carry the
strings:

    research/locations.json        the 165 script locations
    research/chest_locations.json  the 214 yellow chests
    research/shop_locations.json   the 111 shop lines
"""

import datetime
import json
import os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
RESEARCH = os.path.join(ROOT, "research")
PATH = os.path.join(RESEARCH, "journal.md")

HEADER = """# Journal

What the game found and what it received, in order. Written by
`ap/client/journal.py` while the game runs.

| time | | what |
| --- | --- | --- |
"""

_NAMES = None


def location_names():
    """in-game location id -> a name a player would recognise."""
    global _NAMES
    if _NAMES is not None:
        return _NAMES
    _NAMES = {}
    scripts = os.path.join(RESEARCH, "locations.json")
    if os.path.isfile(scripts):
        with open(scripts, encoding="utf-8") as f:
            for row in json.load(f):
                where = os.path.basename(row["script"]).replace(".xq", "")
                _NAMES[row["id"]] = f"{row['vanilla_name']} ({where})"
    for table in ("chest_locations.json", "shop_locations.json"):
        path = os.path.join(RESEARCH, table)
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8") as f:
            for row in json.load(f):
                _NAMES[row["id"]] = row["name"]
    return _NAMES


def _write(symbol, text):
    os.makedirs(RESEARCH, exist_ok=True)
    new = not os.path.isfile(PATH)
    with open(PATH, "a", encoding="utf-8", newline="\n") as f:
        if new:
            f.write(HEADER)
        stamp = datetime.datetime.now().strftime("%H:%M:%S")
        f.write(f"| {stamp} | {symbol} | {text} |\n")


def start(seed, locations):
    """A separator, so one file can hold several sessions."""
    os.makedirs(RESEARCH, exist_ok=True)
    new = not os.path.isfile(PATH)
    with open(PATH, "a", encoding="utf-8", newline="\n") as f:
        if new:
            f.write(HEADER)
        stamp = datetime.datetime.now().strftime("%d/%m %H:%M")
        f.write(f"| {stamp} | — | **session opened**, {locations} locations |\n")


def found(game_id, source):
    name = location_names().get(game_id, f"location {game_id}")
    _write("found", f"{name} — *{source}*")


def sent(location, item, mine=True):
    """The loot line: what a location held, and whether it was for us.

    This is the one the server prints as "1 found their X (Y)", with both ids
    resolved to names. `found` records the moment the game reported the check;
    this records what was actually in it.
    """
    who = "for me" if mine else "for another world"
    _write("loot", f"{location} held **{item}** — {who}")


def received(item_name, sender=None):
    where = f" — from *{sender}*" if sender else ""
    _write("received", f"**{item_name}**{where}")


def note(text):
    _write("—", text)
