-- Randomize Warp on the board (ANT, 2026-12-19). The pack's copy of
-- ap/tools/tracker_warps.lua; the door model it walks is scripts/warp_data.lua
-- (both written by ap/tools/tracker_warps.py).
--
-- The room's slot data says where every shuffled door leads ("warps") and how
-- many chapters ahead a place counts as in logic ("area_in_logic_from_chapter",
-- X below). With C the chapter on the board, a check is
--
--   green   its place is reached through places of chapter X + C at most
--   yellow  it is only reached by crossing a place of a later chapter
--   red     no road leads there with the Watch, the keys and the night held
--
-- The walk is warp_logic.py's, the generator's own: all by day or all by
-- night, from the player's house.

WARPS = nil          -- the seed's doors (warp_setup), nil without the option
-- Early Infinite Inferno (ANT, 2026-12-22): the room's option, warp or not
INFERNO_EARLY = false
local walks = {}     -- what was walked, for the state `walks_key`
local walks_key = nil

local NONE, YELLOW, GREEN = 0, 5, 6      -- PopTracker's AccessibilityLevel
local DAY, NIGHT = 1, 2

-- a new room: its doors over the base game's
function warp_setup(slot_data)
    WARPS, walks, walks_key = nil, {}, nil
    INFERNO_EARLY = slot_data ~= nil
        and slot_data["early_infinite_inferno"] == true
    local rows = slot_data and slot_data["warps"]
    if type(rows) ~= "table" or next(rows) == nil then
        return false
    end
    local D = WARP_DATA
    local W = {lands = {}, hours = {}, items = {}, rank = {}}
    for k, v in pairs(D.lands) do W.lands[k] = v end
    for k, v in pairs(D.hours) do W.hours[k] = v end
    for k, v in pairs(D.door_items) do W.items[k] = v end
    local links = {}
    for _, row in pairs(rows) do
        -- [from map, from door, to map, to door, ...]; counted from 1, or
        -- from 0 should a PopTracker hand the list over as it is in JSON
        local o = (row[0] ~= nil) and 0 or 1
        local x = D.node[row[o] .. "|" .. row[o + 1]]
        local y = D.node[row[o + 2] .. "|" .. row[o + 3]]
        if x and y then
            links[x] = y
        end
    end
    for x in pairs(links) do
        W.hours[x], W.items[x] = nil, nil
    end
    for x, y in pairs(links) do
        W.lands[x] = D.arrive[y] or y
        -- a place's hours, its key and its Watch Lock go with it, to the
        -- door that leads there now
        W.hours[x] = D.place_hours[y]
        W.items[x] = D.place_items[y]
        W.rank[x] = D.pockets[y]
    end
    -- a telemirror keeps its own hours on top of its place's (the museum's,
    -- by night, 2026-12-24): to a place shut by night it leads nowhere
    for x in pairs(D.mirrors or {}) do
        if links[x] then
            local own, placed = D.hours[x], W.hours[x]
            if own and placed and own ~= placed then
                W.lands[x] = nil
            elseif own then
                W.hours[x] = own
            end
        end
    end
    -- the door that leads to the museum's front door: by night it lands at
    -- the inside mirror, so the museum is open day and night
    W.night_lands = {}
    for x, y in pairs(links) do
        local at = (D.museum_night or {})[y]
        if at and not (D.mirrors or {})[x] then
            W.night_lands[x] = at
            W.hours[x] = nil
        end
    end
    W.offset =math.floor(tonumber(slot_data["area_in_logic_from_chapter"])
                          or WARP_OFFSET)
    W.start = D.start[slot_data["character"]] or D.start["nate"]
    -- Early Infinite Inferno: the Inferno and its tunnel are of chapter 4
    W.chapter = {}
    for m, map in ipairs(D.maps) do
        W.chapter[m] = map.chapter
    end
    if INFERNO_EARLY and D.inferno then
        for _, m in ipairs(D.inferno.maps) do
            W.chapter[m] = math.min(W.chapter[m], D.inferno.chapter)
        end
    end
    WARPS = W
    return true
end

local function has(code)
    return Tracker:ProviderCountForCode(code) > 0
end

-- the board as it stands: chapter, Watch rank, night, the keys roads ask for
local function board()
    local chapter = 2
    for c = WARP_DATA.last_chapter, 3, -1 do
        if has("chapter_" .. c) then
            chapter = c
            break
        end
    end
    local rank = 0
    for r, code in ipairs(WARP_DATA.ranks) do
        if has(code) then
            rank = r
        end
    end
    local held, key = {}, {chapter, rank, has("night") and 1 or 0}
    for i, code in ipairs(WARP_DATA.items) do
        held[i] = has(code)
        key[#key + 1] = held[i] and 1 or 0
    end
    return chapter, rank, key[3] == 1, held, table.concat(key, ",")
end

local function all_held(list, held)
    if list then
        for _, i in ipairs(list) do
            if not held[i] then
                return false
            end
        end
    end
    return true
end

-- one walk; `far`: through places of any chapter (yellow)
local function walk(far, night, chapter, rank, held)
    local D, W = WARP_DATA, WARPS
    local shut = night and DAY or NIGHT
    -- which of the cells' conditions hold
    local ok = {}
    for c, alts in ipairs(D.conds) do
        for _, atoms in ipairs(alts) do
            local good = (atoms.rank or 0) <= rank
                and (atoms.time == nil or atoms.time ~= shut)
                and (atoms.item == nil or held[atoms.item])
            if good then
                ok[c] = true
                break
            end
        end
    end
    local open = {}
    for m, map in ipairs(D.maps) do
        if night and map.late then
            -- the school: the game shuts it at night until its own chapter
            open[m] = map.late <= chapter and all_held(map.late_needs, held)
        elseif far then
            open[m] = true
        else
            open[m] = math.max(1, W.chapter[m] - W.offset) <= chapter
                and all_held(map.needs, held)
        end
    end
    local seen, todo, maps, n = {}, {}, {}, 0
    local function go(x)
        seen[x] = true
        n = n + 1
        todo[n] = x
        maps[D.map_of[x]] = true
    end
    for _, x in ipairs(W.start) do
        go(x)
    end
    -- a place only an event leads to, at its own chapter and no earlier
    for _, x in ipairs(D.event_start) do
        local m = D.map_of[x]
        if not seen[x] and open[m] and W.chapter[m] <= chapter then
            go(x)
        end
    end
    local hours, lands, stood = W.hours, W.lands, {}
    local function leave(d)
        stood[d] = true
        local to = (night and W.night_lands and W.night_lands[d]) or lands[d]
        -- a door of the story (Mount Wildwood's lift) waits for its chapter
        if to and not seen[to] and open[D.map_of[to]]
                and (D.door_chapter[d] or 0) <= chapter
                and (W.rank[d] or 0) <= rank and all_held(W.items[d], held) then
            go(to)
        end
    end
    while n > 0 do
        local x = todo[n]
        n = n - 1
        if not stood[x] and D.door[x] and hours[x] ~= shut then
            leave(x)
        end
        local inner = D.inner[x]
        if inner then
            for i = 1, #inner, 2 do
                local d = inner[i]
                if ok[inner[i + 1]] and not (stood[d] and seen[d])
                        and hours[d] ~= shut then
                    if D.door[d] and not stood[d] then
                        leave(d)
                    end
                    if not seen[d] then
                        go(d)
                    end
                end
            end
        end
    end
    return {seen = seen, ok = ok, maps = maps, place = {}}
end

local NOWHERE = {seen = {}, ok = {}, maps = {}, place = {}}

-- the day's walk and the night's, for green or yellow
local function reach(far)
    local chapter, rank, night, held, key = board()
    if key ~= walks_key then
        walks, walks_key = {}, key
    end
    local got = walks[far]
    if not got then
        got = {walk(far, false, chapter, rank, held),
               night and walk(far, true, chapter, rank, held) or NOWHERE,
               night = night, chapter = chapter}
        walks[far] = got
    end
    return got
end

local function stands(w, p)
    local hit = w.place[p]
    if hit == nil then
        hit = false
        local list = WARP_DATA.places[p]
        for i = 1, #list, 2 do
            if w.seen[list[i]] and w.ok[list[i + 1]] then
                hit = true
                break
            end
        end
        w.place[p] = hit
    end
    return hit
end

local function either(got, p)
    return stands(got[1], p) or stands(got[2], p)
end

local function on_map(got, m)
    return got[1].maps[m] or got[2].maps[m]
end

local function quest_ok(got, q)
    for _, step in ipairs(WARP_DATA.quests[q]) do
        if step.maps then
            -- any one of its places, or simply one of these maps
            local met = step[1] and either(got, step[1])
            for _, m in ipairs(step.maps) do
                met = met or on_map(got, m)
            end
            if not met then
                return false
            end
        else
            for _, p in ipairs(step) do
                if not either(got, p) then
                    return false
                end
            end
        end
    end
    return true
end

local function check_ok(got, row)
    if row.night and not got.night then
        return false
    end
    -- the festival's stands are not there before their chapter, at all
    if row.chapter and got.chapter < row.chapter then
        return false
    end
    local there
    if row.time then
        there = stands(got[row.time], row[1])
    else
        there = either(got, row[1])
    end
    return there and (row.quest == nil or quest_ok(got, row.quest))
end

local function level(test, ...)
    if test(reach(false), ...) then
        return GREEN
    elseif test(reach(true), ...) then
        return YELLOW
    end
    return NONE
end

-- $doors_off: the seed keeps the base game's doors
function doors_off()
    return WARPS == nil and 1 or 0
end

-- $doors_on: the seed shuffles them
function doors_on()
    return WARPS ~= nil and 1 or 0
end

-- $inferno_early: the room's Early Infinite Inferno - the Inferno in logic
-- from chapter 4 with the Shack Key (with Randomize Warp, the walk's places
-- say where it is instead: warp_setup)
function inferno_early()
    return INFERNO_EARLY and 1 or 0
end

-- ^$door|<check>: a chest or a shop line, whose place is its whole rule
function door(id)
    if WARPS == nil then
        return NONE
    end
    return level(check_ok, WARP_DATA.checks[tonumber(id)])
end

-- ^$door_too|<check>: a quest, a person... its place on top of its own rule
function door_too(id)
    if WARPS == nil then
        return GREEN
    end
    return door(id)
end

local function yokai_ok(got, p, night)
    if night then
        return stands(got[2], p)
    end
    return either(got, p)
end

-- met by night only: says the rule, or the school, empty by day
local function by_night(map, night)
    local m = WARP_DATA.maps[WARP_DATA.map[map] or 0]
    return night == "1" or (m ~= nil and m.late ~= nil)
end

-- ^$yokai|<map>|<1 at night only>: one of the map's Yo-kai places
function yokai(map, night)
    local p = WARP_DATA.yokai[map]
    if WARPS == nil then
        return NONE
    elseif p == nil then
        return area(map, night)
    end
    return level(yokai_ok, p, by_night(map, night))
end

local function area_ok(got, m, night)
    if night then
        return got[2].maps[m] == true
    end
    return on_map(got, m) == true
end

-- ^$area|<map>|<1 at night only>: the map at all (bugs, fish), or the part of
-- it they are in
function area(map, night)
    if WARPS == nil then
        return NONE
    end
    local part = WARP_DATA.creatures[map]
    if part then
        return level(yokai_ok, part, by_night(map, night))
    end
    return level(area_ok, WARP_DATA.map[map], by_night(map, night))
end

-- ^$area_too|<map>: a boss, the map it stands on on top of its own rule
function area_too(map)
    if WARPS == nil then
        return GREEN
    end
    return area(map)
end
