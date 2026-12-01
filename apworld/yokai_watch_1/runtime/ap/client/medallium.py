"""The Medallium, read out of the running game.

Found 2026-11-26 in a snapshot of ANT's first save, by asking where the 23
Medallium indices of the Yo-kai he owns are all marked - one place answered:

    0x08693490  32 bytes  SEEN        one bit per Medallium entry, LSB first
    0x086934b0  32 bytes  BEFRIENDED  same indexing; ever befriended, so a
                                      Yo-kai since evolved keeps its bit
    0x086934d0  32 bytes  a SUBSET of SEEN: equal to it in the first
                          snapshot, 56 of 89 an hour later. Its meaning is not
                          known (entries viewed in the menu?), only that it is
                          never ahead of SEEN, which the read guard uses.

CONFIRMED live the same day: ANT befriended Komajiro and the watcher printed
"VU #101 Komajiro" as the battle opened, then "AMI #101 Komajiro" fifteen
seconds later; Bloominoko and Slitheref, met in that battle, only got SEEN.

The bit index is the Yo-kai's MedaliumOffset, chara_param[49] (0..245),
for the rows with ShowInMedalium, chara_param[50]. Indices 224..232 and
243/244 are the boss pages (Slimamander ... McKraken, Gargaros, Ogralus).

    medallium.py            print both sets once, by name
    medallium.py watch      print every bit that changes, until Ctrl+C
    medallium.py goal [N]   what the goal conditions read right now: McKraken
                            (pages 231, 232), Wobblewok (242) and the count of
                            Yo-kai pages befriended, against N if given
"""
BOSS_PAGES = range(224, 246)        # Slimamander ... Orcanos, filled by fights
GOAL_BOSSES = {"McKraken": (231, 232), "Wobblewok": (242,)}
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SEEN, BEFRIENDED, SIZE = 0x08693490, 0x086934B0, 32
ENTRIES = SIZE * 8


def bits(blob):
    return {i for i in range(len(blob) * 8) if blob[i // 8] >> (i % 8) & 1}


LAST_INDEX = 245            # the highest MedaliumOffset in chara_param


def read(rpc):
    """(seen, befriended), each a set of Medallium indices."""
    return bits(rpc.read(SEEN, SIZE)), bits(rpc.read(BEFRIENDED, SIZE))


def plausible(block):
    """Does 96 bytes read at SEEN look like a loaded Medallium?

    What the client sends checks from, so it must not be fooled by whatever
    sits at that address before a save is loaded. Three things always hold
    in a real one: nothing is befriended that was never seen; the copy is
    never ahead of the original (it was seen equal, and may lag behind a
    sighting until the Medallium is opened); and the bits past the last
    entry, 246..255, are clear. Random bytes fail the last one alone with a
    probability of 1023 in 1024.
    """
    if len(block) < 3 * SIZE:
        return False
    seen, friends, copy = block[:SIZE], block[SIZE:2 * SIZE], block[2 * SIZE:]
    for s, f, c in zip(seen, friends, copy):
        if f & ~s & 0xFF or c & ~s & 0xFF:
            return False
    return not any(b for b in (bits(seen) | bits(friends))
                   if b > LAST_INDEX)


def read_checked(rpc):
    """(seen, befriended) if the Medallium is really there, else None."""
    block = rpc.read(SEEN, 3 * SIZE)
    if not plausible(block):
        return None
    return bits(block[:SIZE]), bits(block[SIZE:2 * SIZE])


def names():
    """Medallium index -> English name, from the romfs tables."""
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    sys.path.insert(0, os.path.join(root, "tools"))
    from cfgbin import CfgBin
    res = os.path.join(root, "research", "romfs", "data", "res")
    param = [e.values for e in CfgBin(os.path.join(
        res, "character", "chara_param_0.02.cfg.bin")).by_key("CHARA_PARAM_INFO")]
    base = {r[0]: r for r in (e.values for e in CfgBin(os.path.join(
        res, "character", "chara_base_0.04j.cfg.bin")).by_key(
            "CHARA_BASE_YOKAI_INFO"))}
    text = CfgBin(os.path.join(res, "text", "chara_text_en.cfg.bin"))
    s = text.raw[text.string_offset:]
    nouns = {}
    for e in text.by_key("NOUN_INFO"):
        if e.values[5] != 0xFFFFFFFF:
            nouns[e.values[0]] = s[e.values[5]:s.find(b"\0", e.values[5])
                                   ].decode("utf-8", "replace")
    out = {}
    for r in param:
        if r[50]:
            row = base.get(r[1])
            out.setdefault(r[49], nouns.get(row[4], hex(r[0])) if row
                           else hex(r[0]))
    return out


def main(argv):
    import game
    rpc = game.connect()
    label = names()
    if argv and argv[0] == "goal":
        state = read_checked(rpc)
        if state is None:
            print("Medallium not readable: load a save first")
            return 1
        _seen, friends = state
        for boss, pages in GOAL_BOSSES.items():
            done = all(p in friends for p in pages)
            print(f"{boss}: {'BEATEN' if done else 'not beaten'} "
                  f"(pages {', '.join(str(p) for p in pages)})")
        count = len({i for i in friends if i not in BOSS_PAGES})
        want = int(argv[1]) if len(argv) > 1 else None
        print(f"Medallium: {count} Yo-kai befriended"
              + (f" / {want} -> {'REACHED' if count >= want else 'not yet'}"
                 if want else ""))
        return 0
    seen, friends = read(rpc)
    print(f"vus: {len(seen)}, amis: {len(friends)}")
    if not argv or argv[0] != "watch":
        print("amis:", ", ".join(label.get(i, str(i)) for i in sorted(friends)))
        return 0
    print("waiting for a change (Ctrl+C to stop)...", flush=True)
    while True:
        time.sleep(0.5)
        now_seen, now_friends = read(rpc)
        for i in sorted(now_seen - seen):
            print(f"{time.strftime('%H:%M:%S')} VU    #{i} {label.get(i)}",
                  flush=True)
        for i in sorted(now_friends - friends):
            print(f"{time.strftime('%H:%M:%S')} AMI   #{i} {label.get(i)}",
                  flush=True)
        for i in sorted((seen - now_seen) | (friends - now_friends)):
            print(f"{time.strftime('%H:%M:%S')} efface #{i} {label.get(i)}",
                  flush=True)
        seen, friends = now_seen, now_friends


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
