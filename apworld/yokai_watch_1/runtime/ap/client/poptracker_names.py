"""The PopTracker spawn panel with this seed's Yo-kai in it.

2026-12-02, ANT: "put the name of the Yo-kai on the modded spot". A pack
cannot rename a section at run time (PopTracker's Lua offers no name to
write), but PopTracker reads `<base>/user-override/<pack uid>/<path>` in
place of the pack's own file, `<base>` being HOME/PopTracker or
Documents/PopTracker. So the client writes the two files of the spawn panel
there, each section named after the Yo-kai holding it this seed:

    locations/yokai_spots.json   the zones and their sections
    scripts/yokai_slots.lua      slot key -> section, for the autotracker

from the panel make_poptracker.py left in research/poptracker_spots.json.
PopTracker reads them when the pack loads: reload the pack after connecting.
Off in the YAML (poptracker_yokai_names), the client takes its two files back
out, so the plain panel returns. Nothing else in PopTracker's folders is
touched, and only a folder PopTracker itself created is written into.
"""

import copy
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
RESEARCH = os.path.join(HERE, "..", "research")
SPOTS = os.path.join(RESEARCH, "poptracker_spots.json")
MEDALLIUM = os.path.join(RESEARCH, "medallium.json")
SPOTS_JSON = ("locations", "yokai_spots.json")
SPOTS_LUA = ("scripts", "yokai_slots.lua")
MARK = "-- written by the Yo-kai Watch 1 Archipelago client"


def bases():
    """PopTracker's user folders that exist on this machine."""
    home = os.path.expanduser("~")
    out = []
    for base in (os.path.join(home, "PopTracker"),
                 os.path.join(home, "Documents", "PopTracker")):
        if os.path.isdir(base) and base not in out:
            out.append(base)
    return out


def yokai_names():
    """Medallium index -> the Yo-kai's name."""
    with open(MEDALLIUM, encoding="utf-8") as f:
        med = json.load(f)
    return {row["index"]: row["name"] for row in med.get("befriended", ())}


def _quoted(text):
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def build(held, name_of_location, info=None):
    """(locations json text, lua text): `held` maps a slot key to the
    Medallium location id holding it, `name_of_location` a location id to
    the Yo-kai's name, `info` a slot key to [objects, chance, night] - what
    that Yo-kai really hides in there this seed and its chance (slot data
    yokai_slot_info, 2026-12-02)."""
    info = info or {}
    with open(SPOTS, encoding="utf-8") as f:
        panel = json.load(f)
    tree = copy.deepcopy(panel["locations"])
    index = {}
    for top in tree:
        for zone in top.get("children", ()):
            for section in zone.get("sections", ()):
                if "ref" not in section:
                    index[(top["name"], zone["name"], section["name"])] = section
    paths, renamed = {}, {}
    for key, (top, zone, short) in panel["slots"].items():
        section = index.get((top, zone, short))
        if section is None:
            continue
        name = short
        who = name_of_location.get(int(held.get(key) or 0))
        if who:
            name = f"{who} - {short}"
            if key in info:
                # "Dulluma - cars, trash cans - Rank E (12.9%)"
                objects, chance, night = info[key]
                rank = short.split()[1] if short.startswith("Rank ") else ""
                name = (f"{who} - {objects} - Rank {rank} ({chance:g}%"
                        f"{', night' if night else ''})")
            section["name"] = name
            renamed[f"{top}/{zone}/{short}"] = f"{top}/{zone}/{name}"
        paths[key] = f"@{top}/{zone}/{name}"
    # a small map's badge on the street refers to its sections by name
    # (make_poptracker.py, 2026-12-05): follow the new names
    for top in tree:
        for zone in top.get("children", ()):
            for section in zone.get("sections", ()):
                if section.get("ref") in renamed:
                    section["ref"] = renamed[section["ref"]]
    lines = [MARK, "-- this seed's spawn panel: slot key -> its section",
             "SLOT = {"]
    for key in sorted(paths):
        lines.append(f"    [{_quoted(key)}] = {_quoted(paths[key])},")
    lua = "\n".join(lines + ["}", ""])
    return json.dumps(tree, ensure_ascii=False, indent=0), lua


def _write(path, text):
    """Write when different; True when it changed."""
    try:
        with open(path, encoding="utf-8") as f:
            if f.read() == text:
                return False
    except OSError:
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return True


def _ours(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().startswith(MARK)
    except OSError:
        return False


def apply(enabled, held, location_by_medal, info=None):
    """Write (or, off, take back) the override. `held`: slot data's
    yokai_slots, `location_by_medal`: Medallium index -> location id,
    `info`: slot data's yokai_slot_info. Returns (folders written,
    changed)."""
    try:
        uid = json.load(open(SPOTS, encoding="utf-8"))["uid"]
    except (OSError, ValueError, KeyError):
        return [], False
    changed, done = False, []
    names = yokai_names() if enabled else {}
    name_of_location = {int(loc): names[int(index)]
                        for index, loc in (location_by_medal or {}).items()
                        if int(index) in names}
    for base in bases():
        root = os.path.join(base, "user-override", uid)
        lua_path = os.path.join(root, *SPOTS_LUA)
        json_path = os.path.join(root, *SPOTS_JSON)
        if not enabled or not held:
            # only ever our own pair: the lua says it is ours
            if _ours(lua_path):
                for path in (lua_path, json_path):
                    try:
                        os.remove(path)
                        changed = True
                    except OSError:
                        pass
            continue
        tree, lua = build(held, name_of_location, info)
        changed |= _write(json_path, tree)
        changed |= _write(lua_path, lua)
        done.append(root)
    return done, changed
