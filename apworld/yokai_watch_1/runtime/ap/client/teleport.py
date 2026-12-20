"""/tp: which place, which door (ANT, 2026-12-20, a debug tool).

"/tp Downtown Springdale" is the place's main door; "/tp Downtown Springdale
12" its door 12, the number the hints and /warps use. This file
only reads what was typed: ap_client.Client does the jump, the Death Link's way
(teleport_to, run_teleport).

The places come from research/tp_spots.json (make_tp_spots.py):
{map: {"name": name, "main": number, "doors": {number: {"to": place it leads to in the base
game, "at": [x, y, z, rotation] or null when nobody arrives there}}}}.
"""

import difflib
import json
import os
import re
import unicodedata

SPOTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                     "research", "tp_spots.json")

# what one calls these places, and the name the game gives them
ALIASES = {
    "nates house": "Adams House", "katies house": "Forester House",
    "home": "Adams House", "school": "Springdale Elementary",
    "museum": "Gourd Pond Museum", "inferno": "Infinite Inferno",
    "waterway": "Springdale Underground Waterway",
    "goodwatch": "Timers & More",
}
USAGE = ("/tp <place> goes to its main door, /tp <place> <door number> to that "
         "door, e.g. /tp Downtown Springdale 12. /tp list names every place.")
_spots = None


def spots():
    global _spots
    if _spots is None:
        with open(SPOTS, encoding="utf-8") as f:
            _spots = {m: v for m, v in json.load(f).items()
                      if isinstance(v, dict)}
    return _spots


def plain(text):
    """lower case, no accent, words only"""
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c)
                   and c not in "'\u2019`")
    return " ".join(re.findall(r"[a-z0-9]+", text.replace("&", " ")))


def group(name):
    """"Old Mansion - Main House" -> "Old Mansion": the building"""
    return name.split(" - ", 1)[0]


def _first_of_one_building(found, places):
    """several floors or rooms of one building: its first (the way in)"""
    if len({group(places[m]["name"]) for m in found}) == 1:
        return sorted(found, key=lambda m: (
            " - 1F" not in places[m]["name"], m))[:1]
    return found


def find(text, places=None):
    """the maps `text` may mean: one when it is clear, none or several when
    it is not"""
    places = places or spots()
    if text.strip().lower() in places:
        return [text.strip().lower()]
    want = plain(text)
    want = plain(ALIASES.get(want, want))
    if not want:
        return []
    names = {m: plain(v["name"]) for m, v in places.items()}
    for ok in (lambda n, m: n == want,
               lambda n, m: plain(group(places[m]["name"])) == want,
               lambda n, m: (n + " ").startswith(want + " "),
               lambda n, m: n.startswith(want),
               # every word typed, a number whole ("room 2" is not Room 201)
               lambda n, m: all(any(w == x or (not w[0].isdigit()
                                               and x.startswith(w))
                                    for x in n.split())
                                for w in want.split())):
        found = [m for m, n in sorted(names.items()) if ok(n, m)]
        if found:
            return _first_of_one_building(found, places)
    return []


DOOR = re.compile(r"^(?P<place>.*?\S)[\s,]+(?:door|warp|porte)?\s*#?"
                  r"(?P<door>\d+|(?:the\s+)?lift)$", re.I)


def door_line(place, number):
    door = place["doors"][number]
    text = "the lift" if number == "lift" else f"door {number}"
    if door.get("to"):
        text += f" (to {door['to']})"
    return text if door["at"] else text + " - one way, nobody arrives there"


def _order(number):
    return (1, 0) if number == "lift" else (0, int(number))


def doors(place):
    return sorted(place["doors"], key=_order)


def parse(text, places=None):
    """(map, door number, [x, y, z, rotation], label), or a list of lines to
    show when that is not one door"""
    places = places or spots()
    text = " ".join(text.strip().strip('"').split())
    if not text:
        return [USAGE]
    if text.lower() == "list":
        return [", ".join(sorted({v["name"] for v in places.values()}))]
    found, number = find(text, places), None
    m = DOOR.match(text)
    if m and not found:                 # "Room 101" is a name, not a door
        found = find(m["place"], places)
        number = "lift" if not m["door"].isdigit() else str(int(m["door"]))
    if len(found) > 1:
        return [f'"{text}" may be: ' + ", ".join(
            places[a]["name"] for a in found[:12])
            + (", ..." if len(found) > 12 else "")]
    if not found:
        names = {plain(v["name"]): v["name"] for v in places.values()}
        names.update({plain(group(v["name"])): group(v["name"])
                      for v in places.values()})
        for v in places.values():       # "downtwon"
            names.setdefault(plain(v["name"]).split()[0], v["name"])
        near = difflib.get_close_matches(
            plain(m["place"] if m else text), list(names), 3, 0.6)
        return [f'no place called "{text}"' + (
            ": " + ", ".join(names[n] for n in near) + "?" if near else "")
            + " (/tp list names every place)"]
    area, place = found[0], places[found[0]]
    if number is None:
        number = place["main"]
    door = place["doors"].get(number)
    if not door or not door["at"]:
        return [f"{place['name']} has no "
                + ("lift" if number == "lift" else f"door {number}")
                + " to arrive at. Its doors:"] + [
            "  " + door_line(place, n) for n in doors(place)]
    return area, number, door["at"], f"{place['name']}, " + door_line(
        place, number)
