"""/story: where the story stands, and moving it on (ANT, 2026-12-20, a debug
tool "in case we are stuck").

    /story            the chapter, the game's phase and the step(s) waiting
    /story skip       play the step waiting, wherever its trigger is
    /story 4 21       play steps until chapter 4's step 21 is the next one

A step is a row of the chapter's trigger table: it waits until its "done"
flag is off and every "after" flag on (research/story_steps.json, made by
tools/make_story_skip.py, which explains the rest). The game plays it: the
mod has a twin of each step that runs it on entering the step's map (or the
hero's bedroom, for a step with none) while the skip flag is on;
ap_client.Client.run_story raises the flag and sends the player there. This file only reads the data and what was typed.
"""

import json
import os
import re

STEPS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                     "research", "story_steps.json")
USAGE = ("/story shows where the story is; /story skip plays the step it "
         "waits on; /story <chapter> <step> plays steps until that one is "
         "next (e.g. /story 4 21).")
_data = None


def data():
    global _data
    if _data is None:
        with open(STEPS, encoding="utf-8") as f:
            _data = json.load(f)
    return _data


def steps(chapter):
    return data()["chapters"].get(str(chapter), [])


def waiting(chapter, flag):
    """the steps the story waits on: done off, every after on"""
    return [s for s in steps(chapter) if not flag(s["done"])
            and all(flag(a) for a in s["after"])]


def done(chapter, number, flag):
    """True once a step's flag is on (it played), None for no such step"""
    s = [s for s in steps(chapter) if s["step"] == number]
    return flag(s[0]["done"]) if s else None


def line(s):
    scenes = ", ".join(s["events"])
    return f"step {s['step']}: {s['kind']}" + (f" ({scenes})" if scenes
                                               else "")


def parse(text):
    """"status", "skip", (chapter, step) or a list of lines to show"""
    text = " ".join(text.lower().split())
    if text in ("", "status", "where"):
        return "status"
    if text in ("skip", "next", "+1", "1"):
        return "skip"
    m = re.fullmatch(r"(?:to\s+)?(?:c|ch|chapter\s*)?(\d{1,2})"
                     r"[\s.\-/:]+(?:step\s*)?(\d{1,3})", text)
    if not m:
        return [USAGE]
    chapter, number = int(m[1]), int(m[2])
    if not steps(chapter):
        return [f"/story: no chapter {chapter} (1 to 11)"]
    if number not in [s["step"] for s in steps(chapter)]:
        return [f"/story: chapter {chapter} has no step {number}. Its "
                "steps: " + ", ".join(str(s["step"])
                                      for s in steps(chapter))]
    return chapter, number
