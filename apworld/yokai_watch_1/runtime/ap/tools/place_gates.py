"""Randomize Warp: a door's refusals follow the place it leads to.

ANT, 2026-12-15: "suivent le lieu" (the hours of a place) and "la porte
refuse" (a door landing behind a Watch Lock asks for its rank, with the
game's own text). The game lays its refusals over the PHYSICAL door: a
trigger whose object is crc32(door) in the door's map table, whose condition
holding stops the jump and runs RunCmd_Map<n> of the map's script (n = the
row's last value). Once the doors are shuffled, door A leads where door B
used to (A lands at end Y, B = partner[Y]), so B's refusals belong to A.

    mod build   every map with a shuffled door and a trigger table gets one
                function per ROLE (a message, for a button door or a walk-in
                one), RunCmd_Map<BASE + n> - make_place_gates.py, compiled by
                rewrite_ids.py
    install     warp_patch.move_places: B's rows (place_rows in warp_data)
                are pointed at no object, copies go over A in A's map table,
                calling the role's function; the Watch Lock pockets get a
                row GetWatchRank() <= rank - 1

A map without a trigger table (22 one-door rooms: Wayfarer Manor's, the
Tranquility flats, Katie's house...) cannot refuse anything: the shuffle never
gives one of its doors a gated end (warp_logic.shuffle).
"""
import zlib

# The game keeps only a trigger number's low byte to name the function it
# runs (ANT, 2026-12-15: 9011 ran Uptown's RunCmd_Map51, Hungry Lulu's step
# that takes the Soul Tea; 9015 ran Mount Wildwood's RunCmd_Map55, Ms. Frost's
# reward). The highest number any gateable map uses is 164 (Uptown), so the
# roles live in 200..219.
BASE = 200
NO_DOOR = zlib.crc32(b"ap_no_door")         # an object no map has

# the game's "This won't open with your current Watch Rank..." (system text
# 0x405123a9, whose label is unknown), copied under a label of ours
RANK_MESSAGE = "ap_watch_rank"
RANK_TEXT = "<O34>This won't open with your current\\nWatch Rank..."

# a place's refusal whose text lives in its own map's table: the same kind of
# message from the system table, which every map reads
LOCAL = {"mess_stop_info_01": "sysmes_info-shop_02",
         "info_mj_t105d25": "sysmes_info-stop_01"}

MUSEUM = "museum"                           # the Museum Ticket gate's body

# the Hot Springs in chapter 4 before its Terror Time (make_hot_spring_terror,
# ANT 2026-12-22)
TERROR_MESSAGE = "ap_terror_first"
TERROR_TEXT = "<O34>Not yet... Walk outside at night\\nuntil Terror Time starts."

# fixed order: a role's function number is BASE + 2 * index + walk-in (new
# roles go at the END, so the others keep their numbers)
MESSAGES = ["sysmes_info-shop_01", "sysmes_info-shop_02",
            "sysmes_info-stop_01", "sysmes_info-stop_02",
            "sysmes_lock_door01", "sysmes_lock_door06",
            "sysmes_orgetime_lock2", RANK_MESSAGE, MUSEUM, TERROR_MESSAGE]

SAY = '\t$local1 = call(0x2BB1ABC4h, "{}", 0, 0);'
TURN_BACK = '\t$local1 = call(0x67A28EF1h, "ev98_0020");'
# The museum's refusal holds by night or without the Museum Ticket. ANT,
# 2026-12-24: by night the door that leads to the museum takes one in by its
# telemirror instead (the game's way in after dark: its front door is shut),
# so with the ticket - it can only be night then - this lands at the mirror
# inside, where t106g00's own mirror puts one (make_warp_data.mirrors).
MIRROR_LANDING = ("t106d31", -1.88, 0.4, 110.48, -130)
MUSEUM_BODY = "\n".join([
    "\t$object0 = sub15119(0xA60825A2h);",
    "\t$local1 = $object0 < 1;",
    '\tif not $local1 goto "@500@"h;',
    '\t$local1 = call(0x2BB1ABC4h, "ap_missing_museum_ticket", 0, 0);',
    "{turn_back}",
    '\tgoto "@501@"h;',
    '"@500@":',
    '\t$local1 = sub13609("{0}", {1}f, {2}f, {3}f, {4}f, 0, 1);'.format(
        *MIRROR_LANDING),
    '"@501@":'])


def number(message, walk):
    """the function a refusal with this message calls, on a button door
    (walk False, trigger type 23) or a walk-in one (True, type 21)"""
    return BASE + 2 * MESSAGES.index(message) + (1 if walk else 0)


def role(body):
    """the message a game function body shows, if it is a plain refusal
    (one message, maybe the turn back) - None for anything else"""
    import re
    if "ap_missing_museum_ticket" in body:
        return MUSEUM
    said = re.findall(r'"((?:sysmes|mess|info|ap)_[^"]+)"', body)
    rest = re.sub(r'\$local1 = (?:call\(0x2BB1ABC4h, "[^"]+", 0, 0\)|'
                  r'sub13010\(0, "[^"]+"\)|'
                  r'call\(0x67A28EF1h, "ev98_0020"\));', "", body)
    if len(said) != 1 or rest.strip():
        return None
    message = LOCAL.get(said[0], said[0])
    return message if message in MESSAGES else None


def functions():
    """[(number, body)] every role's function, both door kinds"""
    out = []
    for message in MESSAGES:
        for walk in (False, True):
            if message == MUSEUM:
                # the turn back after the refusal only, not after the mirror
                body = MUSEUM_BODY.replace(
                    "{turn_back}\n", TURN_BACK + "\n" if walk else "")
            else:
                body = SAY.format(message)
                if walk:
                    body += "\n" + TURN_BACK
            out.append((number(message, walk), body))
    return out


def watch_rank_condition(rank):
    """`GetWatchRank() <=> rank - 1` (the game's own spelling, c08's
    Phase3): holds while the watch is below `rank` (0 E .. 5 S)"""
    import struct
    body = struct.pack(">BI", 0x35, 0xDD772695) + b"\x00\x01\x00"
    body += struct.pack(">BI", 0x32, rank - 1) + b"\x6f"
    # c08 Phase3: the whole condition counts 17 tokens, its two flag terms
    # 5 each and its two ands 1 each, so this term counts 5
    return b"\0\0\0\0" + bytes((len(body) + 1, 5)) + body
