# Yo-kai Watch 1 — Archipelago

An [Archipelago](https://archipelago.gg) multiworld randomizer for **Yo-kai Watch** (Nintendo 3DS,
USA release, title ID `0004000000167700`), played on the [Azahar](https://azahar-emu.org) emulator,
with a [PopTracker](https://github.com/black-sliver/PopTracker) pack.

The yellow treasure chests, the shop shelves, the quest rewards, the story's key items and, if you
want, the Medallium and the bug and fish collection all become *checks*. What they hold comes from
the whole multiworld, so your next key item may sit in someone else's game, and theirs in a chest in
Springdale. A client attached to Azahar reports what you find and hands over what other players
send you. Each item shows up in an in-game speech bubble.

---

## ⚠️ Read this first

This randomizer is in **beta**. Please read these points before you play:

- **Archipelago only starts at chapter 2.** Chapter 1 is played as in the base game: the client
  connects to your game only once you have talked to the **School Janitor** in chapter 1. Before
  that, nothing is sent or received. This is normal.
- **Some options are still buggy.** Avoid them when you have another way to do the same thing. In
  particular, the **in-game notifications** (`item_notifications`, the speech bubbles) can
  misbehave. Prefer following your items in the **client** window, and keep
  `item_notifications: false` (the default).
- **All the other [Quality of life](#quality-of-life) options are recommended.**
- **The logic is not foolproof**, especially with **Medallium Sanity**. Finding where it fails is
  exactly why we are beta testing.
- **At the slightest problem, contact me on Discord: `@AntOne147`.**
- **Use /actual_save** to connect the client to the save you're playing in case of any problems
- **Everyone uses the apworld the seed was generated with.** An older one installs the patch without
  what it does not know (the goal tokens stay Excitement Coins, for example); the client now warns
  when the two differ.
- **Hosting on archipelago.gg with the whole generated zip?** Uploading the whole zip, instead of
  only its `.archipelago` file, lets the room page offer every player's patch files (the `.apyw1`
  for this game, and those of the other games in the multiworld). **Take the
  `AP_..._PopTracker.zip` files out of the zip before uploading it.** They are only for
  PopTracker.

---

## Contents

- [Read this first](#️-read-this-first)
- [Features](#features)
- [What you need](#what-you-need)
- [Installation](#installation)
- [Azahar settings](#azahar-settings)
- [Your YAML](#your-yaml)
- [Playing](#playing)
- [How the randomizer works](#how-the-randomizer-works)
- [Options](#options)
- [Befriending difficulty](#befriending-difficulty)
- [PopTracker](#poptracker)
- [Client commands](#client-commands)
- [Troubleshooting](#troubleshooting)
- [Known limitations](#known-limitations)
- [Source code](#source-code)
- [What it does on your computer](#what-it-does-on-your-computer)
- [Credits](#credits)
- [License](#license)

---

## Features

- **Checks everywhere**: 214 treasure chests, 111 shop and vending-machine lines, every story and
  character reward, every "Quest completed" reward, the 223 Yo-kai pages of the Medallium and the
  60 bugs and fish. Each family can be turned on or off.
- **Logic that follows the game**: chapters, Yo-kai Watch rank locks (Progressive Watch), key items
  for doors and story steps, and night. A seed is only generated if it can be finished.
- **Archipelago items in the game**: a check that holds another player's item hands over a
  *Progression Item*, *Useful Item* or *Filler Item*, each with its own custom icon. The menus
  name them too.
- **In-game notifications**: a speech bubble for every item you receive or send. The item's name is
  coloured by importance and the other player's name is in yellow.
- **Yo-kai randomizers**: shuffle the Yo-kai's rank, befriending rate, tribe and rarity. You can also
  repopulate the wild encounters and pick five new Legendary Yo-kai with new seals.
- **Quality of life**: befriending, EXP and money multipliers, infinite stamina, an optional
  bicycle from the start, a Mirapo warp from the menu, anywhere, cutscenes you can skip, and a way to
  stop a Yo-kai from ever asking to evolve again.
- **Traps**: Terror Time Trap and Change Time Trap.
- **Death Link**.
- **A title screen** with the Archipelago wordmark, so you know the mod is loaded.

## What you need

- **Archipelago 0.6.7 or later**, with its Launcher.
- **Azahar** (3DS emulator).
- **Your own copy of Yo-kai Watch (USA)**. No game file is in this repository: the mod ships as
  *differences* (binary patches) that are applied to your own game files on your own machine. The
  PopTracker pack does contain map images and sprites taken from the game (see [License](#license)).

## Installation

1. Download `release/yokai_watch_1.apworld` from this repository.
2. **Drag and drop it onto the Archipelago Launcher** (or double-click it), then restart the
   Launcher.
3. "Yo-kai Watch 1 Client" now appears in the Launcher's list.

That is all: the apworld carries its own client and installer. The first time the client starts,
it unpacks them to `%LOCALAPPDATA%\YokaiWatch1Archipelago`.

## Azahar settings

- **Enable the RPC server**: *Emulation → Configure… → Debug → tick "Enable RPC Server"*, then
  restart Azahar. The client reads and writes the game's memory through it. Without it, the client
  never finds the game.
- **Dump the game's RomFS once**: in Azahar's game list, right-click Yo-kai Watch → *Dump RomFS*.
  The client builds the mod from that dump (`yw1_a.fa`). It finds it in Azahar's dump folder by
  itself. If it cannot, a window asks you to choose `yw1_a.fa`.
- **Nothing to set up for the mod itself**: the client installs it into Azahar's mods folder
  (`%APPDATA%\Azahar\load\mods\0004000000167700`), which Azahar reads at every boot.

## Your YAML

In the Launcher, use **Generate Template Options** to write a template YAML with every option and
its description, then edit it. Every option left out takes its default; the defaults are
the settings below, the recommended ones for this beta:

```yaml
name: YourName
game: Yo-kai Watch 1
Yo-kai Watch 1:
  character: nate
  filler_item: ['All']
  yokai_status_randomizer: ['All']
  yokai_spawn_randomizer: true
  legendary_randomizer: true
  evolution_randomization: pairs
  evolution_level: 20
  fusion_randomization: true
  medallium_sanity: true
  medallium_trigger: befriended
  medallium_filler_percentage: 30
  medallium_minimum_chance: 15
  medallium_minimum_befriend_chance: 15
  poptracker_yokai_names: true
  chest_sanity: true
  shop_sanity: true
  quest_sanity: true
  quest_filler_percentage: 30
  bug_sanity: true
  rare_forms_filler: true
  bug_filler_percentage: 40
  goal_boss: wobblewok
  goal_oni: none
  goal_medallium: true
  goal_medallium_count: 100
  goal_items: true
  goal_items_placed: 50
  goal_items_required: 30
  befriend_rate: 750
  experience_rate: 350
  money_rate: 350
  all_befriending_possibilities: true
  befriend_guarantee: false
  infinite_stamina: true
  mirapo_first_visit: true
  mirapo_warp_button: true
  skip_cutscenes: []
  randomize_music: false
  randomize_warp: false
  area_in_logic_from_chapter: 1
  early_infinite_inferno: false
  start_with_bicycle: true
  item_notifications: false
  trap_percentage: 5
  terror_time_trap_weight: 30
  change_time_trap_weight: 70
  death_link: true
```

Every option is described under [Options](#options).

## Playing

1. **Generate** a seed with your YAML, and host it, as for any Archipelago game.
   - To host on [archipelago.gg](https://archipelago.gg), you can upload the whole zip that
     generating writes, instead of only its `.archipelago` file, so that the room page also offers
     every player's patch files (the `.apyw1` for this game, and those of the other games in the
     multiworld). If you do, **take the `AP_..._PopTracker.zip` files out of the
     zip first**. They are only for PopTracker.
2. **Install the patch**: open your `.apyw1` file with the Launcher's *Open Patch* (or with the
   client's `/patch` command). The client builds the mod from your own game files and installs it.
3. **Restart Azahar** so that it loads the new mod. When the mod is loaded, the title screen shows
   the Archipelago wordmark under the Yo-kai Watch logo.
4. **Connect** the client to the room. **The client starts Azahar with the game by itself.** It
   finds your game from Azahar's recent games and game list. If it cannot find `azahar.exe` or your
   `.3ds`, a window asks you for them once, then they are remembered. You can also give Azahar
   yourself: `/azahar C:\path\to\azahar.exe` (or the folder that holds it).
5. **Start a new game**, and save normally.

Things to know:

- **One save per seed.** The client binds itself to the first save it sees with the seed loaded,
  and will not report checks from another save.
- **Use the game's own saves, not savestates.** Loading a savestate can leave the game and the
  client out of step, for example an item handed over twice or a time of day that looks wrong until
  you change maps.
- **A new seed needs its own patch.** Every seed comes with its own `.apyw1`: install it before
  playing that seed.
- Keep the client running while you play. If it was closed, checks found in the meantime are sent
  when it reconnects.
- **Keeping a Yo-kai's form.** When a Yo-kai asks to evolve and you answer **No**, the game now asks
  *"Stop asking for this Yo-kai? It will keep its form."* instead of *"Are you sure?"*.
  - **Yes**: that Yo-kai never asks again. The lock follows that one Yo-kai only: another of the same
    kind still evolves.
  - **No**: it does not evolve this time and asks again at its next level, as in the base game.
  - To let it evolve again, use an EXP item on it (an Exporb, for example). The game asks *"It is
    keeping its form. Let it evolve again?"*, then *"Evolve it?"*.
  - Releasing a locked Yo-kai, or losing it in a fusion, can pass its lock on to the next Yo-kai you
    befriend.

## How the randomizer works

### Checks

| Family | Option | What becomes a check |
|---|---|---|
| Chests | Chest Sanity | Each of the 214 yellow treasure chests. |
| Shops | Shop Sanity | Each line of the shops and vending machines: buying it sends the check. |
| Story and characters | always on | Key items and rewards the story and characters hand over. The two decoy clues of Superfandom (Bulletin Note, Idol Poster) are not checks: the quest only needs the Faded Idol Pic, traded for the Shiny Idol Pic. |
| Quest items on the ground | always on | The 11 key items a quest has you pick up off the ground (Cracked Plate, Walkappa's Bottle, Tasty Mushroom, Time Capsule, Rare Model Kit...) and the Payn Oil. The quest asks for its item before it goes on. |
| The way to Duwheel | always on | The Leadoni Wheel and the Signiton Engine, won in the Abandoned Tunnels. The rusty lever asks for the Payn Oil, and the truck for the wheel and the engine, before you can fight Duwheel. Chest 6 of Abandoned Tunnel West, past the truck, needs all three. |
| Quests | Quest Sanity | Each reward of the "Quest completed" screen (some quests give up to five). |
| Medallium | Medallium Sanity | Each of the 223 Yo-kai pages (boss pages excluded). |
| Bugs and fish | Bug Sanity | The first catch of each of the 60 species, rare (star) forms included. In logic once a map where the species lives is open (with the Bug Net from chapter 2, with the Fishing Rod at any chapter; night only from chapter 5). |

### Archipelago items in the game

A check holding an item for another player, or one of your own items that the game cannot hand
over directly, gives you one of three items. Each has its own icon:

| In the game | Means |
|---|---|
| **Progression Item** | Something a player needs to move forward. |
| **Useful Item** | Something that helps, but nobody is blocked by it. |
| **Filler Item** | Nice to have, nothing more. |

The client takes these out of your bag right away and reports the check. A large quantity next to
one of them, such as "Filler Item x171", is normal: it is how the game tells the client which check
it was.

### Logic

- **Chapters**: the story moves forward by itself, but some story steps need their key item first.
  A chapter will not continue until you have it.
- **Progressive Watch**: five copies raise your Yo-kai Watch rank one step at a time, from E up to
  S. The rank locks (the spiky barriers) need the matching rank.
- **Key items**: keys, badges and the other story items open the places and story steps they open
  in the base game.
- **Night**: places and Yo-kai that only appear at night are in logic once night is open.
- **The school**: open by day without any key (School Pranks, Chickens Take Flight!). At night, its
  chests and its Yo-kai wait for the **School Keys** and chapter 9.
- **Bicycle and Fishing Rod**: the bicycle works only while you have the item. Fishing needs the
  Fishing Rod in your bag, and nothing else: with it you can fish from chapter 1. Without it a
  fishing spot only shows the game's "assuming you have a fishing rod" bubble.
- **Shops**: a shop is in logic as soon as you can reach its district.

### The Medallium

With Medallium Sanity, the logic reads **this seed's own world**, after the Yo-kai randomizers:

- a Yo-kai that **wanders** a map counts whatever its rank;
- one that **hides** (trees, cars, ...) needs the Watch at its rank, after the Status Randomizer;
- one that only hides **at night** needs night;
- **gifts** count: the Yo-kai the story's chapters and the quests always hand over;
- an **evolution** counts once its base form does and the story is far enough for its level (level 20:
  chapter 6, see `evolution_randomization` and `evolution_level`), a **legendary** once all eight Yo-kai of its seal do;
- **Baku** (and the Old Mansion attic, and the Sproink fight after him) needs the **Old Mansion Key**:
  Watch rank D opens his door too, but that way is out of logic;
- a **fusion** counts once both its ingredients do and fusing is open ("Fusion Time!" at the Shoten Temple);
- the **Infinite Inferno** needs the **Shack Key** and counts after the ending; with the key you can
  enter it from chapter 4 (Blossom Heights), out of logic, and PopTracker shows it that way
  (`early_infinite_inferno` puts it in logic from chapter 4). With
  `randomize_warp` the key only opens the shack of Prayer's Peak Tunnel, where the Inferno's usual
  entrance is: a door that leads straight to the Inferno asks for no key. In the same way,
  **Dad's Papers** only open the train: a door that leads to Downtown asks for nothing;
- with `evolution_randomization` on pairs, every Yo-kai never met in the wild is the evolved form of one
  you can meet, so no Yo-kai is out of reach;
- Yokai spots and the Crank-a-kai do not count: an entry only reachable that way only
  holds filler (Yokai spots and Crank-a-kai aren't randomized at all). With YSpR, a Yo-kai of the
  Crank-a-kai that stands in the wild counts like any other;
- nor does the **crosswalk fight**, though you can befriend its Yo-kai: cross on a red light ten
  times (without pressing the button) and it attacks - Snartle in the base game, another Yo-kai with
  the Spawn Randomizer;
- the nine **daily fights** do count: Awevil (the Waterway's arena), Corptain (the Side House's attic),
  Skreek (Byrd House's hidden room), Grainpa (Hungry Pass) and the five Orenyan, each by day on its
  own map while you **hold its Bell** (Sapphire, Emerald, Ruby, Topaz, Diamond: Archipelago items,
  progression with Medallium Sanity, useful without; the last row of PopTracker's Quest items). Their Yo-kai always befriends you, wherever you meet it. Each
  fight is in logic with its own way in: the museum man on 2F by day and rank S for Corptain, the two
  Bird Collection quests and Get the Ball Back for Skreek, the Waterway's levers for Awevil, rank S
  for Grainpa, the Museum Ticket too for Dianyan. With YSpR they put up other Yo-kai, drawn for the
  seed (see `daily_fights_rescue`); a hint on that Yo-kai's entry gives every condition and the route.

A quest that asks for a Yo-kai is only in logic once that Yo-kai can be met (all of its checks, its
steps as well as its end).

A Yo-kai whose entry holds a progression or useful item (yours or another player's) is **easy to
befriend**: at least one time in two, more if the Befriend Rate or Befriend Guarantee already give
more. The same easier rate also applies to the first copy of twenty common early Yo-kai (Pandle, Buhu,
Dulluma...), which share that befriending class.

### Goal

Turn on one or more goal conditions, and set **Goals Required** to how many of them must be met:

- **McKraken**: beat McKraken (chapter 11).
- **Wobblewok**: beat Wobblewok, the final boss.
- **Medallium**: befriend a number of Yo-kai (Goal Medallium Count).

The client reads the goal from the game's own Medallium, so a boss beaten while the client was
closed still counts.

The goal boss waits for the rest of the goal: Wobblewok, or McKraken's second fight, says "Not yet!
Finish your other Archipelago goals first." and turns you back until the Goal Items, the Medallium
count and the oni (whichever your goal asks for) are done. The client opens the fight, so it must
be connected. McKraken's first fight is never blocked.

### What is decided when, and why it matters

Some things are baked into the `.apyw1` at generation: what each chest, shop and quest holds, and
the title screen. Others are applied when the patch is installed, from the seed's options: the
Yo-kai randomizers, the multipliers and the item descriptions. Either way, installing the seed's
own patch gives you the right game.

## Options

### Locations

| Option | Default | Description |
|---|---|---|
| `chest_sanity` | on | The yellow treasure chests are checks. Off: they hold their vanilla items. |
| `shop_sanity` | on | The shop and vending-machine lines are checks. Off: they sell their vanilla items. |
| `quest_sanity` | on | Each "Quest completed" reward is a check. |
| `quest_filler_percentage` | 30 | 0–100. How much of the quest checks (the "Quest completed" rewards and the items a quest hands over on the way) only hold filler. The others can hold anything, progression included: the logic knows each quest's chapter, Watch rank, the quests before it, the items it takes back and the Yo-kai it asks for. A quest whose Yo-kai has no way in logic on your seed only holds filler. A hint on a quest that asks for a Yo-kai names it and says where to meet it. |
| `medallium_sanity` | on | Each Yo-kai page of the Medallium is a check, sent when the entry fills. A hint on one of these checks also says where that Yo-kai appears in your seed: every map and spot (zone, chance, night), or the evolution, fusion or gift it comes from. |
| `medallium_trigger` | `befriended` | What fills an entry: `befriended` (it joined you) or `seen` (you met it in battle). |
| `medallium_filler_percentage` | 30 | 0–100. How much of the Medallium is forced to hold filler. Lower, entries can hold items a run needs. |
| `medallium_minimum_chance` | 15 | 0–100. An entry whose Yo-kai shows up less often than this only holds filler. The chance is the Yo-kai's weight among the Yo-kai of a spot, once a Yo-kai shows (empty searches are not counted): among those of a hiding place at the best time and weather, or among those that walk a path for a wanderer. Gifts count as 100. It is the chance the hints, PopTracker and `/spots` show. |
| `medallium_minimum_befriend_chance` | 15 | 0–100. With the `befriended` trigger, an entry whose Yo-kai is harder to befriend than this (first copy, best liked food, Befriending Rate applied: 4.6 to 50) only holds filler. |
| `boss_sanity` | off | Each boss is a check, sent when you beat it (its Medallium page fills). A boss the story makes you fight is in logic from the chapter after its own. An optional boss is in logic when the base game expects you to beat it (Duwheel at chapter 8, with rank A, like the chest behind him; Chirpster at chapter 11; the Infinite Inferno's at the end game, or chapter 4 with `early_infinite_inferno`), though you can fight it earlier, out of logic, as soon as you can reach it. The goal boss and the three Terror Time oni only hold filler. |
| `optional_boss_filler_count` | 5 | 0–10. How many of the 10 optional bosses (Duwheel, Chirpster and the 8 of the Infinite Inferno, Wobblewok included) only hold filler, drawn at random. With the Wobblewok goal, Wobblewok counts as one of them. Story bosses can always hold anything. |
| `boss_randomization` | off | Shuffles the story bosses, Duwheel, Chirpster and the Infinite Inferno's bosses but Wobblewok: each fight puts up another boss, every boss once, with its helpers, parts and mechanics, in the fight's own arena (Dr. Maddiman in Sproink's fight fights in the Hot Spring). The boss is scaled to the fight it takes (see `boss_scaling`): its HP and each of its stats, and those of its helpers and parts, get one factor, so a tanky boss stays tanky and a hard hitter stays one. Its attacks, soultimate and heals follow those stats. `boss_health` then multiplies the HP, `boss_strength` the stats. The EXP, money and drops stay the fight's. The second Slimamander fight puts up a copy of whoever took the first. McKraken's two fights, Wobblewok and the Terror Time oni stay. With `boss_sanity`, a boss's check is in logic where its fight now is, and PopTracker ticks that fight's square. Cutscenes still show the base game's boss, unless `boss_model_swap` is on. |
| `boss_model_swap` | off | With `boss_randomization` only. Outside battles too, a boss is shown as the boss that took its fight: as an actor in the cutscenes, and where it stands on a map (the Infinite Inferno's floors, Tarantutor's and Chirpster's rooms). A boss of several models (Slimamander's three heads...) brings its own, or the old extra ones are hidden. In cutscenes the new boss plays the old boss's animations, its own bones standing in for the old ones: expect ridiculous moves. Its speech bubbles carry the new boss's name, and the cutscene lines that name the old boss name the new one ("Dr. Maddiman loves a hot soak"). Dialogue portraits don't change. |
| `boss_health` | 100 | 25–400. Every boss's HP (helpers and parts too), in percent: lower for shorter fights, higher for longer ones. The goal bosses (McKraken, Wobblewok) and the three oni (Gargaros, Ogralus, Orcanos) included. Works with or without `boss_randomization`. |
| `boss_scaling` | exp | How a boss moved by `boss_randomization` is made as strong as the fight it takes. **exp**: a boss's level is the EXP its own fight gives in the base game. In a fight giving more EXP it gets stronger, following the base game's own curve: its HP and every stat (helpers, parts and heads too) are multiplied by (EXP of the fight ÷ EXP of its own fight)^0.78. Example: Tarantutor (2,500 EXP) in Hoggles' fight (5,400 EXP) gets × 1.82, a Tarantutor of Hoggles' level: its legs still come back, so its fight stays as long as in the base game. **stats**: the old formula. Each boss has a total = Strength + Spirit + Defense + Speed + HP ÷ 25, and the new boss gets k = (total of the fight's own boss) ÷ (its own total). It misjudges Eyedra, whose strength is in its heads, and the bosses whose parts come back: Tarantutor in Hoggles' fight gets × 3: a 7,166 HP body behind four 1,194 HP legs that come back each time. |
| `boss_exp_exponent` | 78 | 30–150, in hundredths (78 = 0.78). With `boss_scaling: exp`, how steeply the bosses grow with the EXP of their fight. 78 is the base game's curve, measured on its bosses (twice the EXP, about 1.7 times the strength), and leaves a boss in its own fight as it is. Higher makes the game harder the further you go: Slimamander, the first boss, never changes, and each later boss gets stronger, the more so the later it is. At 88: chapter 9's boss × 1.25, the Infinite Inferno × 1.35 to × 1.45, Wobblewok × 1.5. At 100: × 1.7, × 2 to × 2.2, × 2.4. Lower makes the late bosses weaker. It applies to every boss, shuffled or not, the goal bosses and the three oni included. |
| `boss_strength` | 100 | 25–400. Every boss's Strength, Spirit, Defense and Speed (helpers and parts too), in percent, as `boss_health` does for HP, the goal bosses and the three oni included. Works with or without `boss_randomization`. |
| `exclude_oni_from_boss_multipliers` | off | On: the three Terror Time oni (Gargaros, Ogralus, Orcanos) keep the base game's HP and stats, whatever `boss_health`, `boss_strength` and `boss_exp_exponent` say. The other bosses, the goal bosses included, still get them. |
| `bug_sanity` | on | The first catch of each bug and fish species is a check (60 in all). |
| `rare_forms_filler` | on | With Bug Sanity, the rare (star) forms only ever hold filler. |
| `bug_filler_percentage` | 40 | 0–100. How much of Bug Sanity is forced to hold filler. |
| `early_infinite_inferno` | off | The Infinite Inferno is in logic before the ending: its 20 chests, its Yo-kai and its 8 bosses (with `boss_sanity`). Without `randomize_warp`, all of it is in logic from chapter 4 with the **Shack Key** (the shack of Prayer's Peak Tunnel, in Blossom Heights). With `randomize_warp`, the Inferno and Prayer's Peak Tunnel count as places of chapter 4 (`area_in_logic_from_chapter` applies to them), so what is in them is in logic as soon as a door leads there. Off: the Inferno is in logic only after the ending, and you can still go in from chapter 4, out of logic. The goal boss (Wobblewok with that goal) stays filed with the goal. |
| `filler_item` | `['All']` | The fillers used when the pool needs more items: a list of item names, each filler drawn at random among them, or `['All']` for all of them (Black Syrup, A Serious Life, Medium Exporb, Getaway Plush, Bronze Doll, Hidden Hits, Silver Doll, Staminum Alpha). A single name such as `a_serious_life` still works. |

### Goal

| Option | Default | Description |
|---|---|---|
| `goal_boss` | `wobblewok` | The boss you must beat: `mckraken` or `wobblewok`. Always required; the options below are extra conditions on top of it. |
| `goal_oni` | `none` | Also beat one oni of Terror Time: `gargaros` (red), `ogralus` (blue), `orcanos` (black), or `none`. Its boss page in the Medallium fills once beaten. |
| `goal_medallium` | on | Also befriend `goal_medallium_count` Yo-kai. |
| `goal_medallium_count` | 100 | 1–223. |
| `goal_items` | on | Also collect the boss's own tokens: **Blossoming Petals** for McKraken, **Torn Ofuda** for Wobblewok. In game they are the Excitement Coin, renamed and redrawn; they count as soon as you receive them, and the Crank-a-kai does not take them. The client shows "Collected: n/m" in its window title (and `/goal`), and puts back in your bag any lost to loading an older save. |
| `goal_items_placed` | 50 | 1–100. How many tokens are shuffled into the multiworld. |
| `goal_items_required` | 30 | 1–100. How many the goal asks for (at most `goal_items_placed`). |

### Yo-kai

| Option | Default | Description |
|---|---|---|
| `yokai_status_randomizer` | `['All']` | **YStR**: list the stats to shuffle between Yo-kai, any of `Rank`, `Befriend Rate`, `Tribe`, `Rarity`, or `['All']` for the four. Rank, befriend rate and rarity are traded one for one between the 218 Yo-kai you can befriend; each tribe is drawn freely among the eight. An empty list turns YStR off. Details: [What YStR changes](#what-ystr-changes). |
| `yokai_spawn_randomizer` | on | **YSpR**: repopulate the wild encounters zone by zone, keeping each Yo-kai's rank. Every wild Yo-kai keeps at least one place, except the 13 the story always gives you. The 23 Yo-kai of the Crank-a-kai can be met too, see [Crank-a-kai Yo-kai in the wild](#crank-a-kai-yo-kai-in-the-wild). The crosswalk fight (ten red lights crossed) puts up another Yo-kai than Snartle. The Medallium's map page and the quest lines that send you after a Yo-kai to befriend ("We'll find Cutta-nah in the Abandoned Tunnel") name its new place: the first one in logic, as the hints do; "???" when it is met nowhere in the wild. The Timers & More fights stay where they are. |
| `legendary_randomizer` | on | Five other Yo-kai become legendary, each with a new seal of eight Yo-kai, all revealed in the Medallium from the start. Everything stays obtainable. |
| `evolution_randomization` | `pairs_at_level_20` | `random_targets`: the Yo-kai that evolve in the base game still do, at the same level, but each into a random Yo-kai. `pairs_at_level_20`: the base game's evolutions are replaced; the Yo-kai are paired up and the lower rank one of each pair evolves into the other at level 20 (`pairs_at_level_30` in an older YAML means the same). A Yo-kai never met in the wild always evolves from one you can meet, so every Yo-kai can be had. With Medallium Sanity an evolved Yo-kai is in logic once its base form is and the story is far enough for that level: level 15 from chapter 5, 20 from chapter 6, 25 from 7, 30 from 8, 35 from 9, higher from 10. In both modes the evolved forms carry a **★** before their name in the game ("★Baddinyan"), so you can tell an evolved Yo-kai from one that still evolves at a glance. |
| `daily_fights_rescue` | on | With `yokai_spawn_randomizer`, the nine daily fights put up other Yo-kai, drawn for the seed. On: the Yo-kai the shuffle left with no way at all (no place, no evolution, no fusion, no gift) are put there first, so that as many Medallium entries as possible can be filled. Off: the nine are drawn at random. |
| `fusion_randomization` | on | The fusions that give a Yo-kai keep their ingredients but give another Yo-kai, drawn among those results. With or without it, the fusions are in logic for Medallium Sanity: a fused Yo-kai is in logic once both ingredients are (a Yo-kai through its entry, an item once you have it; the fusion items are progression) and fusing is open ("Fusion Time!" at the Shoten Temple). Fusing, and "Fusion Time!" itself, always need Dulluma and Mochismo in logic, and their recipe (Darumacho) is never reshuffled, since the quest walks you through it. Jibanyan, whom the story gives once, goes into two fusions (Thornyan, Baddinyan): those need a Jibanyan met in the wild, and `yokai_spawn_randomizer` always gives him a wild place. |

#### What YStR changes

YStR changes what a Yo-kai **is**, not where it stands (that is YSpR). Each stat you list is shuffled on
its own terms:

| Stat | What happens | What you notice |
|---|---|---|
| `Rank` | The 218 Yo-kai you can befriend trade their rank (E to S) with each other. Buhu, Dulluma and Mochismo keep theirs, because the story needs it. | A Yo-kai that hides needs your Watch at its **new** rank to be found. With YSpR on, it also takes a place of its new rank: a rank E spot can hold a Yo-kai that was rank S. |
| `Befriend Rate` | The same 218 trade their befriending classes, all six copies at once. | An easy Yo-kai can become a hard one, and the other way round (see [Befriending difficulty](#befriending-difficulty)). Its favorite food does not change. |
| `Tribe` | The same 218 each draw one of the eight tribes at random. | A tribe can have more or fewer Yo-kai than in the base game, and a Yo-kai can draw its own tribe again. |
| `Rarity` | The same 218 trade their "rare" mark; 53 have one. | The mark moves to other Yo-kai. It does not change how often you meet them. |

Rank, befriending classes and rarity are **traded one for one**, so the game keeps exactly as many of each.

**What never changes:** HP and the other battle stats, moves, favorite food, and the EXP and money a Yo-kai
gives. A Yo-kai that goes from rank S to rank E hits as hard as before.

**With YSpR on, nobody is lost:** a wild Yo-kai whose new rank has no place left for it trades ranks once
more, so every wild Yo-kai still stands somewhere.

#### Crank-a-kai Yo-kai in the wild

In the base game, 23 Yo-kai only come from the Crank-a-kai or a code. With YSpR on, they can **wander the maps**
like the others, and you can befriend them there:

- **Pandanoko**, and the five gem cats: **Sapphinyan, Emenyan, Rubinyan, Topanyan, Dianyan**;
- the eight Yo-kai of **Gilgaros' seal**: Cruncha, Frostail, Goldenyan, Damona, Auntie Heart, Count Cavity,
  Eterna, Shad. Venoct;
- Corptain, Skranny, Bruff, Robonyan, Hungramps, Grainpa, Chippa, Awevil, Skreek.

They only take the room the wild Yo-kai leave, so nobody else loses a place:

- with the `Rank` of YStR, **all 23** stand somewhere (but the few that `legendary_randomizer` may turn into
  legendaries: those come from their seal);
- without it, **about 16** do: the base game has few places for rank S Yo-kai. With `evolution_randomization` on
  pairs, the others evolve from a Yo-kai you can meet.

They wander, each at the head of a group somewhere, so you can see them on the map (the map only shows the
first Yo-kai of a group). They never hide in a tree or under a car. The Crank-a-kai itself keeps its prizes.

**Who is left out:** the bosses and the base game's five legendary Yo-kai (Shogunyan, Komashura, Dandoodle,
Elder Bloom, Gilgaros) are not touched by YStR.

### Quality of life

| Option | Default | Description |
|---|---|---|
| `start_with_bicycle` | on | Start with the Bicycle in your bag. It is then not placed in the multiworld. |
| `item_notifications` | off | A speech bubble for every item received or sent. |
| `befriend_rate` | 750 | 10–1000, in % of vanilla. Multiplies every befriending chance. |
| `experience_rate` | 350 | 10–1000, in % of vanilla. Multiplies the EXP from battles and from Exporbs. |
| `money_rate` | 350 | 10–1000, in % of vanilla. Multiplies the money from battles and the sale price of the Bronze, Silver and Golden Dolls (up to $9,999 per doll). |
| `all_befriending_possibilities` | on | In the base game only one Yo-kai can befriend you after a battle, even when several want to. With this on, the game gives its one and the others follow one by one when you walk again, each with a bubble and the game's "joined" message. A small patch to the game's code; needs the client running. |
| `befriend_guarantee` | off | Every Yo-kai you beat wants to befriend you (bosses and legendaries excepted); Befriending Rate no longer matters. The game still keeps only one per battle, so turning on `all_befriending_possibilities` too is recommended. |
| `infinite_stamina` | on | The running gauge never empties. |
| `lens_speed` | 100 | How fast the Yo-kai Lens finds a hidden Yo-kai (in trees, under cars, on electric poles...), in percent of the game's speed: the circle that fills while the lens rests on it fills this much faster. 100 to 1000 (ten times). |
| `mirapo_first_visit` | on | The Mirapo stand on their maps from the start (chapter 8 in the base game), the one in your room is awake from the start, and each other one wakes up the first time you set foot on the map it takes you to, so it is in the warp menu without talking to it. Needs the client running. |
| `mirapo_warp_button` | on | The **Help** button of the Info menu becomes **Map Warp** and opens the Mirapo warp menu, from any map: pick an awake Mirapo and you warp to it, as if you had talked to one. Not during Terror Time. Off: Help shows the game's help pages. |
| `swap_everywhere` | on | Swap the Yo-kai of your team from the menu anywhere, not only at home or by Eyepo: Swap is never greyed out. Off: the base game's rule. |
| `food_shop` | off | Jungle Hunter (Uptown Springdale) sells every food of the game at its base-game price: rice balls, bread, candy, milk, drinks, burgers, ramen, Chinese food, vegetables, meat and fish. Its trading counter becomes a shop (no more bug trades) and both counters sell the same list, the Black Syrup and the Getaway Plush included. Outside Archipelago: nothing to check there. |
| `skip_cutscenes` | `[]` | Skip these cutscenes: any of `Story` (the chapters and after the ending), `Side Stories` (the side areas, such as the Abandoned Tunnels), `Quests`, `Terror Time` (its intros), or `['All']`. A skipped cutscene ends as soon as it starts; everything it leads to still happens (items, flags, the story moving on). About twenty scenes that do more than show something always play. With `Story`, Yo-kai World's three Oni skip their lines and questions too: they let you through, or drop you in the area behind the gate, and the gate is open from then on. Empty (the default): every cutscene plays. |
| `randomize_music` | off | Shuffles the game's music: a looping track (towns, houses, shops, battles, bosses, Terror Time...) plays in place of another looping track, a one-shot scene piece (title, ending, scenes) in place of another, a jingle (item, level up, quest, evolution) in place of another. Voices and sound effects stay. The client copies the music from your RomFS dump (`snd/product/stream`, beside `yw1_a.fa`) into Azahar's mods folder. |

The Exporb and Doll descriptions in the menus show the real amounts for your seed.

### Character

| Option | Default | Description |
|---|---|---|
| `character` | `nate` | The child you play, `nate` or `katie`: pick the same one when the game asks at the start of a new save. Katie gets her own Bicycle, her room's Mirapo is the one woken first, and with `randomize_warp` the run starts from her house (Forester House) and follows her story. |

### Randomize Warp

| Option | Default | Description |
|---|---|---|
| `randomize_warp` | off | Shuffles the doors between maps: a door leads to another place, and the door there leads back. Shops, houses, back alleys, the waterway, the dungeons' main entrances, the Old Mansion's two back doors and the streets' ways out all mix. Not shuffled: the floors of one building, the inside of a dungeon, your own house to Uptown (the other child's is shuffled) and the train. Yo-kai World's lift is a door like the others: another door may lead to Yo-kai World, the Yo-kai by its gate takes you back out, and Mount Wildwood's lift, which runs from chapter 11, goes somewhere else. Its three Oni guard their gates in every chapter: talk to each to go on. Every place a door takes you to in logic has a way back home on foot. Turns `mirapo_first_visit` and `mirapo_warp_button` on: Help is the way home from anywhere. The hints of a check name the doors from your house to it ("route: Uptown Springdale door 2 -> ..."). |
| `area_in_logic_from_chapter` | 1 | 0–11. How many chapters before the base game a place is in logic. A place the base game opens in chapter C is expected from chapter C minus this (never before chapter 2). 0: each place in its own chapter; 11: everything as soon as a door leads there. Two kinds of stands are not there before an event, so they keep it whatever this says: the festival's on Mount Wildwood (chapter 9) and the Talisman Man's (chapter 4, once his quest is done). The school is open by day, and by night the game shuts it until chapter 9 whatever this says. |

### Traps

| Option | Default | Description |
|---|---|---|
| `trap_percentage` | 5 | 0–100. How much of your filler becomes traps. |
| `terror_time_trap_weight` | 30 | 0–100. **Terror Time Trap**: Terror Time starts where you stand. It only starts on the five maps that have one, and otherwise waits until you get there. |
| `change_time_trap_weight` | 70 | 0–100. **Change Time Trap**: day turns to night (22:00) and night to day (10:00), with the game's own day/night animation. It waits while you are somewhere the base game never changes the time: the school's classrooms and the Gourd Pond Museum (their day and night layouts differ), the dungeons, the back alleys and the Waterway. |

Traps wait until night is open (after chapter 4). They only go off while you walk in the field,
never in a battle, a cutscene or a menu.

### Death Link

| Option | Default | Description |
|---|---|---|
| `death_link` | on | When your team is defeated, everyone with Death Link on dies too, and the other way round. |

## Befriending difficulty

How hard each Yo-kai is to befriend **in the base game**, before any option. A beaten Yo-kai wants to
join you with a chance of:

> **1/N + food bonus + Popularity bonus (+ wisp bonus)**

- **Class**: 1 (easy) to 8 (very hard). It sets N and the bonuses, and can get harder with each copy
  you own (6 at most).
- **Food**: only the first one you give counts. Its bonus is multiplied by 1.5 if it is the Yo-kai's
  favorite kind, by 0.4 if it is the kind it dislikes.
- **Popularity**: a small bonus if a Yo-kai of your team has that skill. It counts once.

| Class | Base | No food | Rank 1 food | Rank 4 food | Rank 4 favorite |
|---|---|---|---|---|---|
| 1 | 1/8 | 12.50% | 22.50% | 37.50% | 50.00% |
| 2 | 1/16 | 6.25% | 11.25% | 20.25% | 27.25% |
| 3 | 1/32 | 3.13% | 7.13% | 13.13% | 18.13% |
| 4 | 1/64 | 1.56% | 5.56% | 8.56% | 12.06% |
| 5 | 1/128 | 0.78% | 3.78% | 6.78% | 9.78% |
| 6 | 1/256 | 0.39% | 2.39% | 5.39% | 7.89% |
| 7 | 1/512 | 0.20% | 1.20% | 4.20% | 6.20% |
| 8 | 1/1024 | 0.10% | 1.10% | 3.10% | 4.60% |

In a seed, three options change this:

- `befriend_rate` multiplies the base chance and the bonuses. At the default 750, a class 7 Yo-kai given
  its favorite rank 4 food goes from 6.20% to 46.5%;
- `yokai_status_randomizer` with `Befriend Rate` gives a Yo-kai the classes of another one
  (see [What YStR changes](#what-ystr-changes));
- with Medallium Sanity, a Yo-kai whose entry holds an important item says yes at least one time in
  two (see [The Medallium](#the-medallium)).

In the lists, **\*** marks a Yo-kai never found in the wild in the base game (evolution, fusion,
Crank-a-kai...), and *Copies 1 to 6* is the class of your first to your sixth copy.

<details>
<summary><b>All the Yo-kai, easiest to hardest</b></summary>

**Class 1 - 1/8 (20 Yo-kai)**

| No. | Yo-kai | Rank | 1st copy | Copies 1 to 6 |
|---|---|---|---|---|
| 32 | D'wanna | E | 1/8 | 1-3-3-4-4-5 |
| 1 | Pandle | E | 1/8 | 1-3-3-4-5-6 |
| 7 | Mochismo | D | 1/8 | 1-3-3-4-5-6 |
| 28 | Snotsolong | E | 1/8 | 1-3-3-4-5-6 |
| 30 | Wazzat | E | 1/8 | 1-3-3-4-5-6 |
| 57 | Dulluma | E | 1/8 | 1-3-3-4-5-6 |
| 162 | Coughkoff | E | 1/8 | 1-3-3-4-5-6 |
| 116 | Hungramps \* | E | 1/8 | 1-3-4-4-5-6 |
| 151 | Tantroni | D | 1/8 | 1-3-4-4-5-6 |
| 166 | Buhu | E | 1/8 | 1-3-4-4-5-6 |
| 172 | Droplette | E | 1/8 | 1-3-4-4-5-6 |
| 112 | Steppa | E | 1/8 | 1-3-4-5-5-6 |
| 119 | Lodo | D | 1/8 | 1-3-4-5-5-6 |
| 141 | Negatibuzz | E | 1/8 | 1-3-4-5-5-6 |
| 205 | Spenp | C | 1/8 | 1-3-4-5-5-6 |
| 114 | Wantston | E | 1/8 | 1-3-4-5-6-6 |
| 164 | Peckpocket | E | 1/8 | 1-3-4-5-6-6 |
| 180 | Cheeksqueek | C | 1/8 | 1-3-4-5-6-6 |
| 138 | Ake | E | 1/8 | 1-3-5-5-6-6 |
| 169 | Manjimutt | E | 1/8 | 1-4-5-5-6-6 |

**Class 2 - 1/16 (23 Yo-kai)**

| No. | Yo-kai | Rank | 1st copy | Copies 1 to 6 |
|---|---|---|---|---|
| 33 | N'more | C | 1/16 | 2-3-3-4-5-6 |
| 40 | Cupistol | D | 1/16 | 2-3-3-4-5-6 |
| 43 | Signibble | D | 1/16 | 2-3-3-4-5-6 |
| 48 | Illoo | C | 1/16 | 2-3-3-4-5-6 |
| 35 | Lafalotta | D | 1/16 | 2-3-4-4-5-6 |
| 64 | Fidgephant | C | 1/16 | 2-3-4-4-5-6 |
| 163 | Hurchin | D | 1/16 | 2-3-4-4-5-6 |
| 195 | Fishpicable | D | 1/16 | 2-3-4-4-5-6 |
| 87 | Cadin | E | 1/16 | 2-3-4-5-5-6 |
| 136 | Leadoni | E | 1/16 | 2-3-4-5-5-6 |
| 203 | Chummer | C | 1/16 | 2-3-4-5-5-6 |
| 192 | Heheheel | D | 1/16 | 2-3-4-5-6-6 |
| 177 | Chatalie | D | 1/16 | 2-3-5-5-6-7 |
| 70 | Roughraff | E | 1/16 | 2-3-5-6-6-6 |
| 84 | Dazzabel | E | 1/16 | 2-4-4-4-5-6 |
| 105 | Shmoopie | C | 1/16 | 2-4-4-5-5-6 |
| 147 | Hidabat | D | 1/16 | 2-4-4-5-5-6 |
| 174 | Slush | E | 1/16 | 2-4-4-5-6-6 |
| 165 | Rockabelly | D | 1/16 | 2-4-4-5-6-7 |
| 111 | Wiglin | E | 1/16 | 2-4-5-5-6-6 |
| 120 | Chippa \* | C | 1/16 | 2-4-5-5-6-6 |
| 144 | Dimmy | E | 1/16 | 2-4-5-5-6-7 |
| 115 | Grubsnitch | D | 1/16 | 2-4-5-6-6-7 |

**Class 3 - 1/32 (30 Yo-kai)**

| No. | Yo-kai | Rank | 1st copy | Copies 1 to 6 |
|---|---|---|---|---|
| 8 | Minochi | D | 1/32 | 3-3-3-4-5-6 |
| 29 | Duchoo | D | 1/32 | 3-3-4-4-5-6 |
| 49 | Elloo | C | 1/32 | 3-3-4-4-5-6 |
| 4 | Cutta-nah | E | 1/32 | 3-3-4-5-6-6 |
| 12 | Blazion | C | 1/32 | 3-3-4-5-6-7 |
| 21 | Sushiyama | B | 1/32 | 3-3-4-5-6-7 |
| 37 | Tattletell | D | 1/32 | 3-4-4-4-5-6 |
| 65 | Touphant | C | 1/32 | 3-4-4-5-5-6 |
| 153 | Tengloom | C | 1/32 | 3-4-4-5-5-6 |
| 36 | Blips | C | 1/32 | 3-4-4-5-6-7 |
| 51 | Espy | B | 1/32 | 3-4-4-5-6-7 |
| 60 | Noway | E | 1/32 | 3-4-4-5-6-7 |
| 66 | Blowkade | D | 1/32 | 3-4-4-5-6-7 |
| 68 | Mad Mountain | C | 1/32 | 3-4-4-5-6-7 |
| 167 | Flumpy | C | 1/32 | 3-4-4-5-6-7 |
| 207 | Babblong | C | 1/32 | 3-4-4-5-6-7 |
| 209 | Copperled | B | 1/32 | 3-4-4-5-6-7 |
| 157 | Timidevil | A | 1/32 | 3-4-5-5-5-6 |
| 90 | Pupsicle | E | 1/32 | 3-4-5-5-6-6 |
| 137 | Mynimo | D | 1/32 | 3-4-5-5-6-6 |
| 150 | Suspicioni | D | 1/32 | 3-4-5-5-6-6 |
| 125 | Happierre | C | 1/32 | 3-4-5-5-6-7 |
| 204 | Shrook | B | 1/32 | 3-4-5-5-6-7 |
| 101 | Komajiro | D | 1/32 | 3-4-5-6-6-7 |
| 193 | Croonger | C | 1/32 | 3-4-5-6-6-7 |
| 178 | Nagatha | C | 1/32 | 3-4-5-6-7-7 |
| 179 | Dismarelda | D | 1/32 | 3-4-6-6-7-7 |
| 113 | Rhyth | D | 1/32 | 3-5-5-6-6-7 |
| 121 | Enerfly | D | 1/32 | 3-5-6-6-7-8 |
| 122 | Enefly | D | 1/32 | 3-6-6-6-7-8 |

**Class 4 - 1/64 (40 Yo-kai)**

| No. | Yo-kai | Rank | 1st copy | Copies 1 to 6 |
|---|---|---|---|---|
| 31 | Dummkap | E | 1/64 | 4-4-4-5-5-6 |
| 206 | Almi | B | 1/64 | 4-4-4-5-6-6 |
| 2 | Undy | C | 1/64 | 4-4-4-5-6-7 |
| 5 | Cutta-nah-nah | C | 1/64 | 4-4-4-5-6-7 |
| 13 | Quaken | B | 1/64 | 4-4-4-5-6-7 |
| 23 | Beetler | B | 1/64 | 4-4-4-5-6-7 |
| 38 | Tattlecast \* | B | 1/64 | 4-4-4-5-6-7 |
| 46 | Mirapo | C | 1/64 | 4-4-4-5-6-7 |
| 50 | Alloo | B | 1/64 | 4-4-4-5-6-7 |
| 52 | Infour | B | 1/64 | 4-4-4-5-6-7 |
| 69 | Lava Lord | B | 1/64 | 4-4-4-5-6-7 |
| 129 | Ol' Fortune | B | 1/64 | 4-4-4-5-6-7 |
| 39 | Skranny \* | C | 1/64 | 4-4-5-5-6-6 |
| 103 | Baku | D | 1/64 | 4-4-5-5-6-6 |
| 15 | Chansin | C | 1/64 | 4-4-5-5-6-7 |
| 58 | Darumacho | B | 1/64 | 4-4-5-5-6-7 |
| 67 | Ledballoon | D | 1/64 | 4-4-5-5-6-7 |
| 73 | Rhinoggin | B | 1/64 | 4-4-5-5-6-7 |
| 88 | Cadable | C | 1/64 | 4-4-5-5-6-7 |
| 170 | Multimutt | B | 1/64 | 4-4-5-5-6-7 |
| 173 | Drizzle | B | 1/64 | 4-4-5-5-6-7 |
| 196 | Rageon | B | 1/64 | 4-4-5-5-6-7 |
| 198 | Draggie | D | 1/64 | 4-4-5-5-6-7 |
| 139 | Payn | C | 1/64 | 4-4-5-6-6-7 |
| 145 | Blandon | B | 1/64 | 4-4-5-6-6-7 |
| 194 | Urnaconda | C | 1/64 | 4-4-5-6-7-7 |
| 71 | Badude | B | 1/64 | 4-5-5-5-6-7 |
| 142 | Moskevil | C | 1/64 | 4-5-5-5-6-7 |
| 210 | Cynake | B | 1/64 | 4-5-5-5-6-7 |
| 76 | Castelius III | C | 1/64 | 4-5-5-6-6-7 |
| 96 | Walkappa | D | 1/64 | 4-5-5-6-6-7 |
| 117 | Hungorge | B | 1/64 | 4-5-5-6-6-7 |
| 152 | Contrarioni | B | 1/64 | 4-5-5-6-6-7 |
| 154 | Nird | B | 1/64 | 4-5-5-6-6-7 |
| 176 | Gush | D | 1/64 | 4-5-5-6-6-7 |
| 85 | Rattelle | C | 1/64 | 4-5-5-6-7-8 |
| 93 | Jibanyan | D | 1/64 | 4-5-6-6-6-7 |
| 99 | Komasan | D | 1/64 | 4-5-6-6-6-7 |
| 191 | Pandanoko \* | A | 1/64 | 4-5-6-6-7-7 |
| 202 | Confuze | B | 1/64 | 4-5-6-6-7-7 |

**Class 5 - 1/128 (51 Yo-kai)**

| No. | Yo-kai | Rank | 1st copy | Copies 1 to 6 |
|---|---|---|---|---|
| 3 | Tanbo | B | 1/128 | 5-5-5-5-6-7 |
| 6 | Slacka-slash | B | 1/128 | 5-5-5-5-6-7 |
| 34 | Q'wit | C | 1/128 | 5-5-5-5-6-7 |
| 59 | Goruma | B | 1/128 | 5-5-5-5-6-7 |
| 104 | Whapir | C | 1/128 | 5-5-5-5-6-7 |
| 108 | Frostina | B | 1/128 | 5-5-5-5-6-7 |
| 168 | Skreek \* | A | 1/128 | 5-5-5-6-6-7 |
| 44 | Signiton | A | 1/128 | 5-5-5-6-7-7 |
| 14 | Siro | A | 1/128 | 5-5-5-6-7-8 |
| 17 | Snee \* | A | 1/128 | 5-5-5-6-7-8 |
| 22 | Kapunki | A | 1/128 | 5-5-5-6-7-8 |
| 72 | Bruff \* | A | 1/128 | 5-5-5-6-7-8 |
| 128 | Ol' Saint Trick | B | 1/128 | 5-5-5-6-7-8 |
| 143 | Scritchy | A | 1/128 | 5-5-5-6-7-8 |
| 155 | Negasus | A | 1/128 | 5-5-5-6-7-8 |
| 158 | Beelzebold | S | 1/128 | 5-5-5-6-7-8 |
| 86 | Skelebella | B | 1/128 | 5-5-6-6-6-7 |
| 89 | Singcada | B | 1/128 | 5-5-6-6-6-7 |
| 118 | Grainpa \* | B | 1/128 | 5-5-6-6-6-7 |
| 140 | Agon | B | 1/128 | 5-5-6-6-6-7 |
| 197 | Tunatic | A | 1/128 | 5-5-6-6-6-7 |
| 41 | Casanuva | A | 1/128 | 5-5-6-6-7-7 |
| 77 | Castelius II | B | 1/128 | 5-5-6-6-7-7 |
| 175 | Alhail | B | 1/128 | 5-5-6-6-7-7 |
| 181 | Cuttincheez | A | 1/128 | 5-5-6-6-7-7 |
| 182 | Compunzer | A | 1/128 | 5-5-6-6-7-7 |
| 201 | Daiz | C | 1/128 | 5-5-6-6-7-7 |
| 9 | Helmsman | D | 1/128 | 5-5-6-6-7-8 |
| 47 | Mircle | A | 1/128 | 5-5-6-6-7-8 |
| 106 | Pinkipoo | B | 1/128 | 5-5-6-6-7-8 |
| 126 | Reversa | A | 1/128 | 5-5-6-6-7-8 |
| 130 | Rollen | A | 1/128 | 5-5-6-6-7-8 |
| 146 | Nul | A | 1/128 | 5-5-6-6-7-8 |
| 148 | Abodabat | A | 1/128 | 5-5-6-6-7-8 |
| 171 | Sir Berus | A | 1/128 | 5-5-6-6-7-8 |
| 184 | Grumples | B | 1/128 | 5-5-6-6-7-8 |
| 208 | Bananose | A | 1/128 | 5-5-6-6-7-8 |
| 189 | Noko | E | 1/128 | 5-6-6-6-6-7 |
| 63 | Armsman | D | 1/128 | 5-6-6-6-7-8 |
| 94 | Thornyan \* | B | 1/128 | 5-6-6-6-7-8 |
| 102 | Komiger | A | 1/128 | 5-6-6-6-7-8 |
| 132 | Papa Bolt | A | 1/128 | 5-6-6-6-7-8 |
| 219 | Sapphinyan \* | A | 1/128 | 5-6-6-6-7-8 |
| 220 | Emenyan \* | A | 1/128 | 5-6-6-6-7-8 |
| 221 | Rubinyan \* | A | 1/128 | 5-6-6-6-7-8 |
| 222 | Topanyan \* | A | 1/128 | 5-6-6-6-7-8 |
| 223 | Dianyan \* | A | 1/128 | 5-6-6-6-7-8 |
| 97 | Appak | A | 1/128 | 5-6-6-7-7-8 |
| 211 | Slitheref | A | 1/128 | 5-6-6-7-7-8 |
| 19 | Benkei | B | 1/128 | 5-6-7-7-7-7 |
| 187 | Insomni | S | 1/128 | 5-6-7-7-7-8 |

**Class 6 - 1/256 (34 Yo-kai)**

| No. | Yo-kai | Rank | 1st copy | Copies 1 to 6 |
|---|---|---|---|---|
| 42 | Casanono | A | 1/256 | 6-6-6-6-7-7 |
| 16 | Sheen \* | A | 1/256 | 6-6-6-6-7-8 |
| 24 | Beetall | S | 1/256 | 6-6-6-6-7-8 |
| 45 | Statiking | S | 1/256 | 6-6-6-6-7-8 |
| 156 | Neighfarious | A | 1/256 | 6-6-6-6-7-8 |
| 183 | Lamedian | A | 1/256 | 6-6-6-7-7-7 |
| 190 | Bloominoko | A | 1/256 | 6-6-6-7-7-7 |
| 53 | Tengu | S | 1/256 | 6-6-6-7-7-8 |
| 91 | Chilhuahua | S | 1/256 | 6-6-6-7-7-8 |
| 95 | Baddinyan \* | B | 1/256 | 6-6-6-7-7-8 |
| 100 | Komane | A | 1/256 | 6-6-6-7-7-8 |
| 107 | Pookivil | A | 1/256 | 6-6-6-7-7-8 |
| 109 | Blizzaria \* | S | 1/256 | 6-6-6-7-7-8 |
| 127 | Reversette | A | 1/256 | 6-6-6-7-7-8 |
| 131 | Dubbles | A | 1/256 | 6-6-6-7-7-8 |
| 133 | Uncle Infinite | S | 1/256 | 6-6-6-7-7-8 |
| 134 | Mama Aura | S | 1/256 | 6-6-6-7-7-8 |
| 149 | Belfree | A | 1/256 | 6-6-6-7-7-8 |
| 160 | Greesel | S | 1/256 | 6-6-6-7-7-8 |
| 185 | Everfore \* | S | 1/256 | 6-6-6-7-7-8 |
| 212 | Venoct | S | 1/256 | 6-6-6-7-7-8 |
| 55 | Kyubi | S | 1/256 | 6-6-7-7-7-8 |
| 61 | Impass | A | 1/256 | 6-6-7-7-7-8 |
| 74 | Rhinormous | S | 1/256 | 6-6-7-7-7-8 |
| 78 | Castelius I \* | A | 1/256 | 6-6-7-7-7-8 |
| 82 | Dromp | S | 1/256 | 6-6-7-7-7-8 |
| 98 | Supyo | A | 1/256 | 6-6-7-7-7-8 |
| 159 | Count Cavity \* | S | 1/256 | 6-6-7-7-7-8 |
| 199 | Dragon Lord | S | 1/256 | 6-6-7-7-7-8 |
| 20 | B3-NK1 | B | 1/256 | 6-7-7-7-7-7 |
| 80 | Robonyan \* | A | 1/256 | 6-7-7-7-7-8 |
| 83 | Swosh | S | 1/256 | 6-7-7-7-7-8 |
| 161 | Awevil \* | S | 1/256 | 6-7-7-7-7-8 |
| 188 | Sandi | S | 1/256 | 6-7-7-7-7-8 |

**Class 7 - 1/512 (19 Yo-kai)**

| No. | Yo-kai | Rank | 1st copy | Copies 1 to 6 |
|---|---|---|---|---|
| 10 | Reuknight | A | 1/512 | 7-7-7-7-7-8 |
| 54 | Flengu | S | 1/512 | 7-7-7-7-7-8 |
| 56 | Frostail \* | S | 1/512 | 7-7-7-7-7-8 |
| 62 | Walldin | A | 1/512 | 7-7-7-7-7-8 |
| 75 | Hornaplenty | S | 1/512 | 7-7-7-7-7-8 |
| 79 | Castelius Max | S | 1/512 | 7-7-7-7-7-8 |
| 92 | Swelterrier | S | 1/512 | 7-7-7-7-7-8 |
| 110 | Damona \* | S | 1/512 | 7-7-7-7-7-8 |
| 123 | Betterfly | A | 1/512 | 7-7-7-7-7-8 |
| 135 | Auntie Heart \* | S | 1/512 | 7-7-7-7-7-8 |
| 186 | Eterna \* | S | 1/512 | 7-7-7-7-7-8 |
| 200 | Azure Dragon | S | 1/512 | 7-7-7-7-7-8 |
| 213 | Shad. Venoct \* | S | 1/512 | 7-7-7-7-7-8 |
| 11 | Corptain \* | S | 1/512 | 7-7-7-7-8-8 |
| 18 | Gleam \* | S | 1/512 | 7-7-7-7-8-8 |
| 25 | Cruncha \* | S | 1/512 | 7-7-7-7-8-8 |
| 26 | Zerberker | S | 1/512 | 7-7-7-7-8-8 |
| 81 | Goldenyan \* | S | 1/512 | 7-8-8-8-8-8 |
| 124 | Peppillon | S | 1/512 | 7-8-8-8-8-8 |

**Class 8 - 1/1024 (1 Yo-kai)**

| No. | Yo-kai | Rank | 1st copy | Copies 1 to 6 |
|---|---|---|---|---|
| 27 | Snartle | S | 1/1024 | 8-8-8-8-8-8 |

**Class 0 - bosses, cannot be befriended (22 entries)**

| No. | Yo-kai | Rank | 1st copy | Copies 1 to 6 |
|---|---|---|---|---|
| 224 | Slimamander | - | never | - |
| 225 | Sproink | - | never | - |
| 226 | SV Snaggerjag | - | never | - |
| 227 | Massiface | - | never | - |
| 228 | Phantasmurai | - | never | - |
| 229 | Tarantutor | - | never | - |
| 230 | Dr. Maddiman | - | never | - |
| 231 | McKraken | - | never | - |
| 232 | McKraken | - | never | - |
| 233 | Duwheel | - | never | - |
| 234 | Chirpster | - | never | - |
| 235 | Eyedra | - | never | - |
| 236 | Hoggles | - | never | - |
| 237 | Styx Mk.VI | - | never | - |
| 238 | Clipso | - | never | - |
| 239 | Dr. Nogut | - | never | - |
| 240 | Spooklunk | - | never | - |
| 241 | Squisker | - | never | - |
| 242 | Wobblewok | - | never | - |
| 243 | Gargaros | - | never | - |
| 244 | Ogralus | - | never | - |
| 245 | Orcanos | - | never | - |

**Class 0 - never befriended in battle (5 Yo-kai)**

| No. | Yo-kai | Rank | 1st copy | Copies 1 to 6 |
|---|---|---|---|---|
| 214 | Shogunyan | S | never | - |
| 215 | Komashura | S | never | - |
| 216 | Dandoodle | S | never | - |
| 217 | Elder Bloom | S | never | - |
| 218 | Gilgaros | S | never | - |

</details>

<details>
<summary><b>All the Yo-kai, in Medallium order</b></summary>

| No. | Yo-kai | Rank | Class | 1st copy | Copies 1 to 6 |
|---|---|---|---|---|---|
| 1 | Pandle | E | 1 | 1/8 | 1-3-3-4-5-6 |
| 2 | Undy | C | 4 | 1/64 | 4-4-4-5-6-7 |
| 3 | Tanbo | B | 5 | 1/128 | 5-5-5-5-6-7 |
| 4 | Cutta-nah | E | 3 | 1/32 | 3-3-4-5-6-6 |
| 5 | Cutta-nah-nah | C | 4 | 1/64 | 4-4-4-5-6-7 |
| 6 | Slacka-slash | B | 5 | 1/128 | 5-5-5-5-6-7 |
| 7 | Mochismo | D | 1 | 1/8 | 1-3-3-4-5-6 |
| 8 | Minochi | D | 3 | 1/32 | 3-3-3-4-5-6 |
| 9 | Helmsman | D | 5 | 1/128 | 5-5-6-6-7-8 |
| 10 | Reuknight | A | 7 | 1/512 | 7-7-7-7-7-8 |
| 11 | Corptain \* | S | 7 | 1/512 | 7-7-7-7-8-8 |
| 12 | Blazion | C | 3 | 1/32 | 3-3-4-5-6-7 |
| 13 | Quaken | B | 4 | 1/64 | 4-4-4-5-6-7 |
| 14 | Siro | A | 5 | 1/128 | 5-5-5-6-7-8 |
| 15 | Chansin | C | 4 | 1/64 | 4-4-5-5-6-7 |
| 16 | Sheen \* | A | 6 | 1/256 | 6-6-6-6-7-8 |
| 17 | Snee \* | A | 5 | 1/128 | 5-5-5-6-7-8 |
| 18 | Gleam \* | S | 7 | 1/512 | 7-7-7-7-8-8 |
| 19 | Benkei | B | 5 | 1/128 | 5-6-7-7-7-7 |
| 20 | B3-NK1 | B | 6 | 1/256 | 6-7-7-7-7-7 |
| 21 | Sushiyama | B | 3 | 1/32 | 3-3-4-5-6-7 |
| 22 | Kapunki | A | 5 | 1/128 | 5-5-5-6-7-8 |
| 23 | Beetler | B | 4 | 1/64 | 4-4-4-5-6-7 |
| 24 | Beetall | S | 6 | 1/256 | 6-6-6-6-7-8 |
| 25 | Cruncha \* | S | 7 | 1/512 | 7-7-7-7-8-8 |
| 26 | Zerberker | S | 7 | 1/512 | 7-7-7-7-8-8 |
| 27 | Snartle | S | 8 | 1/1024 | 8-8-8-8-8-8 |
| 28 | Snotsolong | E | 1 | 1/8 | 1-3-3-4-5-6 |
| 29 | Duchoo | D | 3 | 1/32 | 3-3-4-4-5-6 |
| 30 | Wazzat | E | 1 | 1/8 | 1-3-3-4-5-6 |
| 31 | Dummkap | E | 4 | 1/64 | 4-4-4-5-5-6 |
| 32 | D'wanna | E | 1 | 1/8 | 1-3-3-4-4-5 |
| 33 | N'more | C | 2 | 1/16 | 2-3-3-4-5-6 |
| 34 | Q'wit | C | 5 | 1/128 | 5-5-5-5-6-7 |
| 35 | Lafalotta | D | 2 | 1/16 | 2-3-4-4-5-6 |
| 36 | Blips | C | 3 | 1/32 | 3-4-4-5-6-7 |
| 37 | Tattletell | D | 3 | 1/32 | 3-4-4-4-5-6 |
| 38 | Tattlecast \* | B | 4 | 1/64 | 4-4-4-5-6-7 |
| 39 | Skranny \* | C | 4 | 1/64 | 4-4-5-5-6-6 |
| 40 | Cupistol | D | 2 | 1/16 | 2-3-3-4-5-6 |
| 41 | Casanuva | A | 5 | 1/128 | 5-5-6-6-7-7 |
| 42 | Casanono | A | 6 | 1/256 | 6-6-6-6-7-7 |
| 43 | Signibble | D | 2 | 1/16 | 2-3-3-4-5-6 |
| 44 | Signiton | A | 5 | 1/128 | 5-5-5-6-7-7 |
| 45 | Statiking | S | 6 | 1/256 | 6-6-6-6-7-8 |
| 46 | Mirapo | C | 4 | 1/64 | 4-4-4-5-6-7 |
| 47 | Mircle | A | 5 | 1/128 | 5-5-6-6-7-8 |
| 48 | Illoo | C | 2 | 1/16 | 2-3-3-4-5-6 |
| 49 | Elloo | C | 3 | 1/32 | 3-3-4-4-5-6 |
| 50 | Alloo | B | 4 | 1/64 | 4-4-4-5-6-7 |
| 51 | Espy | B | 3 | 1/32 | 3-4-4-5-6-7 |
| 52 | Infour | B | 4 | 1/64 | 4-4-4-5-6-7 |
| 53 | Tengu | S | 6 | 1/256 | 6-6-6-7-7-8 |
| 54 | Flengu | S | 7 | 1/512 | 7-7-7-7-7-8 |
| 55 | Kyubi | S | 6 | 1/256 | 6-6-7-7-7-8 |
| 56 | Frostail \* | S | 7 | 1/512 | 7-7-7-7-7-8 |
| 57 | Dulluma | E | 1 | 1/8 | 1-3-3-4-5-6 |
| 58 | Darumacho | B | 4 | 1/64 | 4-4-5-5-6-7 |
| 59 | Goruma | B | 5 | 1/128 | 5-5-5-5-6-7 |
| 60 | Noway | E | 3 | 1/32 | 3-4-4-5-6-7 |
| 61 | Impass | A | 6 | 1/256 | 6-6-7-7-7-8 |
| 62 | Walldin | A | 7 | 1/512 | 7-7-7-7-7-8 |
| 63 | Armsman | D | 5 | 1/128 | 5-6-6-6-7-8 |
| 64 | Fidgephant | C | 2 | 1/16 | 2-3-4-4-5-6 |
| 65 | Touphant | C | 3 | 1/32 | 3-4-4-5-5-6 |
| 66 | Blowkade | D | 3 | 1/32 | 3-4-4-5-6-7 |
| 67 | Ledballoon | D | 4 | 1/64 | 4-4-5-5-6-7 |
| 68 | Mad Mountain | C | 3 | 1/32 | 3-4-4-5-6-7 |
| 69 | Lava Lord | B | 4 | 1/64 | 4-4-4-5-6-7 |
| 70 | Roughraff | E | 2 | 1/16 | 2-3-5-6-6-6 |
| 71 | Badude | B | 4 | 1/64 | 4-5-5-5-6-7 |
| 72 | Bruff \* | A | 5 | 1/128 | 5-5-5-6-7-8 |
| 73 | Rhinoggin | B | 4 | 1/64 | 4-4-5-5-6-7 |
| 74 | Rhinormous | S | 6 | 1/256 | 6-6-7-7-7-8 |
| 75 | Hornaplenty | S | 7 | 1/512 | 7-7-7-7-7-8 |
| 76 | Castelius III | C | 4 | 1/64 | 4-5-5-6-6-7 |
| 77 | Castelius II | B | 5 | 1/128 | 5-5-6-6-7-7 |
| 78 | Castelius I \* | A | 6 | 1/256 | 6-6-7-7-7-8 |
| 79 | Castelius Max | S | 7 | 1/512 | 7-7-7-7-7-8 |
| 80 | Robonyan \* | A | 6 | 1/256 | 6-7-7-7-7-8 |
| 81 | Goldenyan \* | S | 7 | 1/512 | 7-8-8-8-8-8 |
| 82 | Dromp | S | 6 | 1/256 | 6-6-7-7-7-8 |
| 83 | Swosh | S | 6 | 1/256 | 6-7-7-7-7-8 |
| 84 | Dazzabel | E | 2 | 1/16 | 2-4-4-4-5-6 |
| 85 | Rattelle | C | 4 | 1/64 | 4-5-5-6-7-8 |
| 86 | Skelebella | B | 5 | 1/128 | 5-5-6-6-6-7 |
| 87 | Cadin | E | 2 | 1/16 | 2-3-4-5-5-6 |
| 88 | Cadable | C | 4 | 1/64 | 4-4-5-5-6-7 |
| 89 | Singcada | B | 5 | 1/128 | 5-5-6-6-6-7 |
| 90 | Pupsicle | E | 3 | 1/32 | 3-4-5-5-6-6 |
| 91 | Chilhuahua | S | 6 | 1/256 | 6-6-6-7-7-8 |
| 92 | Swelterrier | S | 7 | 1/512 | 7-7-7-7-7-8 |
| 93 | Jibanyan | D | 4 | 1/64 | 4-5-6-6-6-7 |
| 94 | Thornyan \* | B | 5 | 1/128 | 5-6-6-6-7-8 |
| 95 | Baddinyan \* | B | 6 | 1/256 | 6-6-6-7-7-8 |
| 96 | Walkappa | D | 4 | 1/64 | 4-5-5-6-6-7 |
| 97 | Appak | A | 5 | 1/128 | 5-6-6-7-7-8 |
| 98 | Supyo | A | 6 | 1/256 | 6-6-7-7-7-8 |
| 99 | Komasan | D | 4 | 1/64 | 4-5-6-6-6-7 |
| 100 | Komane | A | 6 | 1/256 | 6-6-6-7-7-8 |
| 101 | Komajiro | D | 3 | 1/32 | 3-4-5-6-6-7 |
| 102 | Komiger | A | 5 | 1/128 | 5-6-6-6-7-8 |
| 103 | Baku | D | 4 | 1/64 | 4-4-5-5-6-6 |
| 104 | Whapir | C | 5 | 1/128 | 5-5-5-5-6-7 |
| 105 | Shmoopie | C | 2 | 1/16 | 2-4-4-5-5-6 |
| 106 | Pinkipoo | B | 5 | 1/128 | 5-5-6-6-7-8 |
| 107 | Pookivil | A | 6 | 1/256 | 6-6-6-7-7-8 |
| 108 | Frostina | B | 5 | 1/128 | 5-5-5-5-6-7 |
| 109 | Blizzaria \* | S | 6 | 1/256 | 6-6-6-7-7-8 |
| 110 | Damona \* | S | 7 | 1/512 | 7-7-7-7-7-8 |
| 111 | Wiglin | E | 2 | 1/16 | 2-4-5-5-6-6 |
| 112 | Steppa | E | 1 | 1/8 | 1-3-4-5-5-6 |
| 113 | Rhyth | D | 3 | 1/32 | 3-5-5-6-6-7 |
| 114 | Wantston | E | 1 | 1/8 | 1-3-4-5-6-6 |
| 115 | Grubsnitch | D | 2 | 1/16 | 2-4-5-6-6-7 |
| 116 | Hungramps \* | E | 1 | 1/8 | 1-3-4-4-5-6 |
| 117 | Hungorge | B | 4 | 1/64 | 4-5-5-6-6-7 |
| 118 | Grainpa \* | B | 5 | 1/128 | 5-5-6-6-6-7 |
| 119 | Lodo | D | 1 | 1/8 | 1-3-4-5-5-6 |
| 120 | Chippa \* | C | 2 | 1/16 | 2-4-5-5-6-6 |
| 121 | Enerfly | D | 3 | 1/32 | 3-5-6-6-7-8 |
| 122 | Enefly | D | 3 | 1/32 | 3-6-6-6-7-8 |
| 123 | Betterfly | A | 7 | 1/512 | 7-7-7-7-7-8 |
| 124 | Peppillon | S | 7 | 1/512 | 7-8-8-8-8-8 |
| 125 | Happierre | C | 3 | 1/32 | 3-4-5-5-6-7 |
| 126 | Reversa | A | 5 | 1/128 | 5-5-6-6-7-8 |
| 127 | Reversette | A | 6 | 1/256 | 6-6-6-7-7-8 |
| 128 | Ol' Saint Trick | B | 5 | 1/128 | 5-5-5-6-7-8 |
| 129 | Ol' Fortune | B | 4 | 1/64 | 4-4-4-5-6-7 |
| 130 | Rollen | A | 5 | 1/128 | 5-5-6-6-7-8 |
| 131 | Dubbles | A | 6 | 1/256 | 6-6-6-7-7-8 |
| 132 | Papa Bolt | A | 5 | 1/128 | 5-6-6-6-7-8 |
| 133 | Uncle Infinite | S | 6 | 1/256 | 6-6-6-7-7-8 |
| 134 | Mama Aura | S | 6 | 1/256 | 6-6-6-7-7-8 |
| 135 | Auntie Heart \* | S | 7 | 1/512 | 7-7-7-7-7-8 |
| 136 | Leadoni | E | 2 | 1/16 | 2-3-4-5-5-6 |
| 137 | Mynimo | D | 3 | 1/32 | 3-4-5-5-6-6 |
| 138 | Ake | E | 1 | 1/8 | 1-3-5-5-6-6 |
| 139 | Payn | C | 4 | 1/64 | 4-4-5-6-6-7 |
| 140 | Agon | B | 5 | 1/128 | 5-5-6-6-6-7 |
| 141 | Negatibuzz | E | 1 | 1/8 | 1-3-4-5-5-6 |
| 142 | Moskevil | C | 4 | 1/64 | 4-5-5-5-6-7 |
| 143 | Scritchy | A | 5 | 1/128 | 5-5-5-6-7-8 |
| 144 | Dimmy | E | 2 | 1/16 | 2-4-5-5-6-7 |
| 145 | Blandon | B | 4 | 1/64 | 4-4-5-6-6-7 |
| 146 | Nul | A | 5 | 1/128 | 5-5-6-6-7-8 |
| 147 | Hidabat | D | 2 | 1/16 | 2-4-4-5-5-6 |
| 148 | Abodabat | A | 5 | 1/128 | 5-5-6-6-7-8 |
| 149 | Belfree | A | 6 | 1/256 | 6-6-6-7-7-8 |
| 150 | Suspicioni | D | 3 | 1/32 | 3-4-5-5-6-6 |
| 151 | Tantroni | D | 1 | 1/8 | 1-3-4-4-5-6 |
| 152 | Contrarioni | B | 4 | 1/64 | 4-5-5-6-6-7 |
| 153 | Tengloom | C | 3 | 1/32 | 3-4-4-5-5-6 |
| 154 | Nird | B | 4 | 1/64 | 4-5-5-6-6-7 |
| 155 | Negasus | A | 5 | 1/128 | 5-5-5-6-7-8 |
| 156 | Neighfarious | A | 6 | 1/256 | 6-6-6-6-7-8 |
| 157 | Timidevil | A | 3 | 1/32 | 3-4-5-5-5-6 |
| 158 | Beelzebold | S | 5 | 1/128 | 5-5-5-6-7-8 |
| 159 | Count Cavity \* | S | 6 | 1/256 | 6-6-7-7-7-8 |
| 160 | Greesel | S | 6 | 1/256 | 6-6-6-7-7-8 |
| 161 | Awevil \* | S | 6 | 1/256 | 6-7-7-7-7-8 |
| 162 | Coughkoff | E | 1 | 1/8 | 1-3-3-4-5-6 |
| 163 | Hurchin | D | 2 | 1/16 | 2-3-4-4-5-6 |
| 164 | Peckpocket | E | 1 | 1/8 | 1-3-4-5-6-6 |
| 165 | Rockabelly | D | 2 | 1/16 | 2-4-4-5-6-7 |
| 166 | Buhu | E | 1 | 1/8 | 1-3-4-4-5-6 |
| 167 | Flumpy | C | 3 | 1/32 | 3-4-4-5-6-7 |
| 168 | Skreek \* | A | 5 | 1/128 | 5-5-5-6-6-7 |
| 169 | Manjimutt | E | 1 | 1/8 | 1-4-5-5-6-6 |
| 170 | Multimutt | B | 4 | 1/64 | 4-4-5-5-6-7 |
| 171 | Sir Berus | A | 5 | 1/128 | 5-5-6-6-7-8 |
| 172 | Droplette | E | 1 | 1/8 | 1-3-4-4-5-6 |
| 173 | Drizzle | B | 4 | 1/64 | 4-4-5-5-6-7 |
| 174 | Slush | E | 2 | 1/16 | 2-4-4-5-6-6 |
| 175 | Alhail | B | 5 | 1/128 | 5-5-6-6-7-7 |
| 176 | Gush | D | 4 | 1/64 | 4-5-5-6-6-7 |
| 177 | Chatalie | D | 2 | 1/16 | 2-3-5-5-6-7 |
| 178 | Nagatha | C | 3 | 1/32 | 3-4-5-6-7-7 |
| 179 | Dismarelda | D | 3 | 1/32 | 3-4-6-6-7-7 |
| 180 | Cheeksqueek | C | 1 | 1/8 | 1-3-4-5-6-6 |
| 181 | Cuttincheez | A | 5 | 1/128 | 5-5-6-6-7-7 |
| 182 | Compunzer | A | 5 | 1/128 | 5-5-6-6-7-7 |
| 183 | Lamedian | A | 6 | 1/256 | 6-6-6-7-7-7 |
| 184 | Grumples | B | 5 | 1/128 | 5-5-6-6-7-8 |
| 185 | Everfore \* | S | 6 | 1/256 | 6-6-6-7-7-8 |
| 186 | Eterna \* | S | 7 | 1/512 | 7-7-7-7-7-8 |
| 187 | Insomni | S | 5 | 1/128 | 5-6-7-7-7-8 |
| 188 | Sandi | S | 6 | 1/256 | 6-7-7-7-7-8 |
| 189 | Noko | E | 5 | 1/128 | 5-6-6-6-6-7 |
| 190 | Bloominoko | A | 6 | 1/256 | 6-6-6-7-7-7 |
| 191 | Pandanoko \* | A | 4 | 1/64 | 4-5-6-6-7-7 |
| 192 | Heheheel | D | 2 | 1/16 | 2-3-4-5-6-6 |
| 193 | Croonger | C | 3 | 1/32 | 3-4-5-6-6-7 |
| 194 | Urnaconda | C | 4 | 1/64 | 4-4-5-6-7-7 |
| 195 | Fishpicable | D | 2 | 1/16 | 2-3-4-4-5-6 |
| 196 | Rageon | B | 4 | 1/64 | 4-4-5-5-6-7 |
| 197 | Tunatic | A | 5 | 1/128 | 5-5-6-6-6-7 |
| 198 | Draggie | D | 4 | 1/64 | 4-4-5-5-6-7 |
| 199 | Dragon Lord | S | 6 | 1/256 | 6-6-7-7-7-8 |
| 200 | Azure Dragon | S | 7 | 1/512 | 7-7-7-7-7-8 |
| 201 | Daiz | C | 5 | 1/128 | 5-5-6-6-7-7 |
| 202 | Confuze | B | 4 | 1/64 | 4-5-6-6-7-7 |
| 203 | Chummer | C | 2 | 1/16 | 2-3-4-5-5-6 |
| 204 | Shrook | B | 3 | 1/32 | 3-4-5-5-6-7 |
| 205 | Spenp | C | 1 | 1/8 | 1-3-4-5-5-6 |
| 206 | Almi | B | 4 | 1/64 | 4-4-4-5-6-6 |
| 207 | Babblong | C | 3 | 1/32 | 3-4-4-5-6-7 |
| 208 | Bananose | A | 5 | 1/128 | 5-5-6-6-7-8 |
| 209 | Copperled | B | 3 | 1/32 | 3-4-4-5-6-7 |
| 210 | Cynake | B | 4 | 1/64 | 4-5-5-5-6-7 |
| 211 | Slitheref | A | 5 | 1/128 | 5-6-6-7-7-8 |
| 212 | Venoct | S | 6 | 1/256 | 6-6-6-7-7-8 |
| 213 | Shad. Venoct \* | S | 7 | 1/512 | 7-7-7-7-7-8 |
| 214 | Shogunyan | S | 0 | never | - |
| 215 | Komashura | S | 0 | never | - |
| 216 | Dandoodle | S | 0 | never | - |
| 217 | Elder Bloom | S | 0 | never | - |
| 218 | Gilgaros | S | 0 | never | - |
| 219 | Sapphinyan \* | A | 5 | 1/128 | 5-6-6-6-7-8 |
| 220 | Emenyan \* | A | 5 | 1/128 | 5-6-6-6-7-8 |
| 221 | Rubinyan \* | A | 5 | 1/128 | 5-6-6-6-7-8 |
| 222 | Topanyan \* | A | 5 | 1/128 | 5-6-6-6-7-8 |
| 223 | Dianyan \* | A | 5 | 1/128 | 5-6-6-6-7-8 |
| 224 | Slimamander | - | 0 | never | - |
| 225 | Sproink | - | 0 | never | - |
| 226 | SV Snaggerjag | - | 0 | never | - |
| 227 | Massiface | - | 0 | never | - |
| 228 | Phantasmurai | - | 0 | never | - |
| 229 | Tarantutor | - | 0 | never | - |
| 230 | Dr. Maddiman | - | 0 | never | - |
| 231 | McKraken | - | 0 | never | - |
| 232 | McKraken | - | 0 | never | - |
| 233 | Duwheel | - | 0 | never | - |
| 234 | Chirpster | - | 0 | never | - |
| 235 | Eyedra | - | 0 | never | - |
| 236 | Hoggles | - | 0 | never | - |
| 237 | Styx Mk.VI | - | 0 | never | - |
| 238 | Clipso | - | 0 | never | - |
| 239 | Dr. Nogut | - | 0 | never | - |
| 240 | Spooklunk | - | 0 | never | - |
| 241 | Squisker | - | 0 | never | - |
| 242 | Wobblewok | - | 0 | never | - |
| 243 | Gargaros | - | 0 | never | - |
| 244 | Ogralus | - | 0 | never | - |
| 245 | Orcanos | - | 0 | never | - |

</details>

The classes come from the game's files; the formula comes from [mtwildwood.net](https://mtwildwood.net/yw1).

## PopTracker

Copy `poptracker/yokai_watch_1` into PopTracker's `packs` folder (or zip that folder and drop the
zip there). Connect the pack to the room with PopTracker's AP button. It shows every check on the
maps of Springdale and follows by itself:

- the checks you have done;
- the items you have;
- the chapter, the Watch rank and whether night is open, so it can show what is in logic.

With Medallium Sanity, the Yo-kai spots are on the maps too. Each search zone of a map ("Zone 5 -
south (near Piggleston Bank)") has a small Medallium dot on every group of its search points, so you
can see where it is; the wandering Yo-kai are in the big dot in the top-left corner. Each line is one
Yo-kai of the zone, with its rank and its chance: "Rank D 1 (41.7%)" - its weight among the Yo-kai
that show there, once one shows (for a wanderer, among those walking its path). A line goes grey
when the Medallium entry of the Yo-kai standing there is done.

With Bug Sanity, each map with bugs or fish has a **Bugs** square (B) in its top-right corner and a
**Fish** square (F) beside it. They have one line per species, drawn with the game's own picture of
it, with when it comes out, in which zones and its chance: "Firefly - Night - Riverbank (8.37%)",
"Long-Horn - Day & Night - all zones but Riverbank; Day - Riverbank (18.9%)". The chance is that of
a spot holding a bug (or a fish) at all, times this species' weight among them, at the best time,
weather and zone; the rare forms are not counted. A line holds both checks of the species, the
normal one and the rare one, and goes grey once you have caught both.

With Boss Sanity, each boss is a square on the map where you fight it, in logic like the apworld
(the chapter after a story fight; an optional boss when the base game expects it beaten).

With Medallium Sanity, each of the nine daily fights is a square too, "Skreek (Daily fight)", on the
spot where it happens, in logic with its own conditions (its Bell for an Orenyan). It is ticked
when the Medallium entry of the Yo-kai it puts up is done. Your seed's own pack names that Yo-kai:
"Skreek (Daily fight) : Mochismo".

With `randomize_warp`, the maps follow the doors of your seed. A check is green when you can walk to
it through places that are in logic at your chapter (see `area_in_logic_from_chapter`), yellow when
the only way there crosses a place of a later chapter, and red when no road leads there yet. This
needs PopTracker 0.25.6 or newer.

With `poptracker_yokai_names` on (the default), generating also writes **a PopTracker pack of
your own** beside your `.apyw1`: `AP_<seed>_P<n>_<name>_PopTracker.zip`. In it, each spot carries
the Yo-kai standing there in your seed and what it hides in ("Dulluma - cars, cardboard boxes -
Rank E (50%)"; "with a group" when it only comes along with the one hiding). Drop the zip in
PopTracker's `packs` folder and open "Yo-kai Watch 1 - <your name> (<seed>)"; it has a name of its
own, so it sits beside the plain pack.

With `boss_randomization`, that pack is written too (with or without Medallium Sanity): each boss
square and each "Reward for Beating <boss>" check carries the name of the boss you fight there in
your seed (Sproink's square at the Hot Spring says "Dr. Maddiman" if he took that fight).

The checks your seed does not have are hidden: with Chest Sanity, Shop Sanity or Quest Sanity off,
those checks leave the board as soon as the pack connects to the room.

## Client commands

Type these in the client window's input box:

| Command | Does |
|---|---|
| `/connect <host:port>` | Connect to the room, as in any Archipelago client. |
| `/patch <file>` | Install a `.apyw1`. Without an argument, opens a file dialog. |
| `/game` | Attach again to Azahar and the save that is loaded. |
| `/azahar [path]` | Start Azahar on the game (or say that it is already running). With a path (`azahar.exe`, or the folder that holds it), remember that Azahar first: for one the client does not find by itself, such as an Azahar unzipped somewhere of your own. |
| `/installed` | Show which patch is installed and where the game and the mod are. |
| `/spots [Yo-kai]` | With Medallium Sanity: list the Yo-kai spots of the map you are on (trees, cars, wandering...), the Medallium check each one's Yo-kai holds in this seed, and which are done. With a Yo-kai's name (`/spots Dulluma`, part of a name works too): that Yo-kai's spots on every map. PopTracker shows the same as a big "Yo-kai" dot in the top-left corner of each map. |
| `/warps [folder]` | With `randomize_warp`: write the door spoiler, two text files (every shuffled door and where it lands, and the doors already walked). Without a folder they go into Archipelago's `output` folder; with one (`/warps C:\My folder`, created if it does not exist) they go there. A name alone (`/warps spoilers`) is a folder inside `output`. |
| `/tp <place> [door]` | Debug tool: teleports you to a place's main door, or to the door whose number you add (`/tp Downtown Springdale`, `/tp Downtown Springdale 12`). Walk a few steps in the game and you leave. The numbers are the ones of `/warps` and the hints; a wrong number lists the place's doors, `/tp list` every place. It ignores the logic and the story, so it can put you somewhere you are not meant to be yet: save first. |
| `/story [skip \| <chapter> <step>]` | Debug tool, if the story is stuck: alone, it shows the chapter, the game's phase and the step(s) the story waits on (where its trigger is). `/story skip` plays that step, wherever its trigger is: walk a few steps, you are sent to the step's map (your bedroom for a chapter start) and the step plays as you arrive, as in the game (its scenes, its checks, the items it asks for). `/story 4 21` plays steps one after the other until chapter 4's step 21 is the next one. The story never goes back. It ignores the logic: save first. Needs a seed made with 0.5.10 or later. |
| `/debug` | Show the client's diagnosis lines in the window, or hide them again. They are always written to `client_debug.log` (the path is printed): send that file with a bug report. |
| `/goal` | Where the goal stands: each boss, the Medallium count, the Goal Items collected. |
| `/actual_save` | Make the save loaded in the game this seed's save, even one played with another seed (the client otherwise refuses it). What that save has already done does not count as checks. Save in game afterwards to keep it. |

## Troubleshooting

**The client never finds the game** ("Azahar's RPC server does not answer"). Enable Azahar's RPC
server (see [Azahar settings](#azahar-settings)), restart Azahar, then use `/game`. The setting only
takes effect once Azahar has been restarted, and nothing in the game (the School Janitor or any
other step) replaces it.

**The title screen has no Archipelago wordmark.** The mod is not loaded. Install the seed's
`.apyw1`, then restart Azahar: it only reads the mods folder at boot.

**"WARNING the mod's Yo-kai are not the seed's", or the installed mod comes from another seed.**
Install the `.apyw1` of the room you are connected to, then restart Azahar.

**A Watch lock does not open although your Watch has the rank.** The rank arrived while you were
on that map, and the map only reads it when it loads. Leave the area and come back.

**Checks are not sent.** Make sure the save loaded is the one you started for this seed: the client
binds itself to one save per seed.

**"Where is yw1_a.fa?"** You have not dumped the game's RomFS yet, or it is somewhere unusual. In
Azahar, right-click Yo-kai Watch → *Dump RomFS*, then install the patch again. If the window opens,
choose `yw1_a.fa` inside the folder Azahar dumped to.

**A "too old for this seed" window opens while installing the `.apyw1`.** One of your programs is
the right one but older than the seed needs, and the window names it:
- **the apworld:** install the `yokai_watch_1.apworld` of the version it gives, restart the
  Launcher, then open the patch again;
- **Archipelago:** install a newer Archipelago;
- **Azahar:** install Azahar 2121.2 or later, the first with the RPC server setting.

The install still goes on. The window only warns you.

**"N file(s) could not be rebuilt".** Your `yw1_a.fa` is not the build of the game the mod is made
from (Yo-kai Watch 1 USA, version 1.0, as on the cartridge). If an update of the game is installed in
Azahar, the client says so: uninstall the update (right-click Yo-kai Watch → *Uninstall* → *Update*),
dump the RomFS again, then install the patch again.

**The client asks again where the game is.** Its settings are in
`%LOCALAPPDATA%\YokaiWatch1Archipelago`. Run `/installed` to see what it is using.

## Known limitations

- **USA version only**, played on Azahar.
- **`medallium_filler_percentage` below 100** lets Medallium entries hold items a run needs. The
  logic behind that reads the seed's own world and is checked against the real game tables, but is
  not yet confirmed in play.
- **Some cutscenes are skipped by the mod.** A story step that waited on one of them may do
  nothing when you get there. The rusty lever and the truck of the Abandoned Tunnels already ask
  for their items instead. If another step does nothing, tell me on Discord.
- **Savestates** can leave the game and the client out of step. Use the game's own saves.

## Source code

Everything the release contains can be read here, without downloading anything:

| Folder | What it is |
| --- | --- |
| [`apworld/yokai_watch_1`](apworld/yokai_watch_1) | The apworld itself: the world (`__init__.py`, `options.py`, `data.py`), the Launcher entry (`client.py`), the client and installer it carries (`runtime/ap/client`, `runtime/ap/tools`), the tables they read (`runtime/ap/research`) and the mod (`mod`). |
| [`release/yokai_watch_1.apworld`](release/yokai_watch_1.apworld) | The same folder, zipped: that is the file Archipelago installs. |
| [`poptracker/yokai_watch_1`](poptracker/yokai_watch_1) | The PopTracker pack (JSON, Lua and images). |

`release/yokai_watch_1.apworld` is exactly `apworld/yokai_watch_1`, file for file:
`python verify_release.py` checks it (standard library only) and `python verify_release.py --build`
rebuilds the zip from the folder.

Two things in that folder are not plain source:

- **`mod/*.bsdiff4`** are binary patches (bsdiff4) against the game's own files: its scripts
  (`*.xq`), tables (`*.cfg.bin`), the item icons (`*.xi`) and the title screen (`title_u00_en.xa`).
  `mod/index.json` lists every patched file with the checksum of the game file it expects and of the
  result. They are generated from the game's files by build scripts that read those files, which is
  why they are kept out of this repository; the scripts' changes are described in
  [How the randomizer works](#how-the-randomizer-works): item locations hand over Archipelago
  items, flags report checks to the client, a hook shows the item bubbles, Death Link and traps.
- **`runtime/ap/research/*.json`** are tables extracted from the game (locations, items, flags,
  memory offsets) that the client reads.

Two files in `runtime/ap/client` are development leftovers that nothing in the client imports or
runs: `gamepad.py` (a test helper that can send keyboard presses to the Azahar window, used to test
the game during development) and `poc_client.py` (the first proof-of-concept client).

## What it does on your computer

- **The Launcher** imports the apworld like any other Archipelago world.
- **The first time the client starts**, it unpacks `runtime/` to
  `%LOCALAPPDATA%\YokaiWatch1Archipelago` and runs from there. It keeps its settings there
  (`setup.json`: where your game and Azahar are, `installed.json`: which seed is installed) and a
  readable log of the session (`research/journal.md`).
- **Installing a seed** (`/patch`) reads your own game files (your RomFS dump or your .3ds), applies
  the patches in memory and writes **two files into Azahar's mod folder**:
  `load/mods/0004000000167700/romfs/yw1_a.fa` (the modded game archive) and, when the EXP or money
  rate is not x1, `load/mods/0004000000167700/exefs/code.ips` (a patch of three numbers in the
  game's code). It never touches your game files themselves, and never replaces a `code.ips` that it
  did not write. It may ask you, in a file window, where the game and Azahar are.
- **While you play**, the client connects to **Azahar's RPC server on your own machine (UDP port
  45987)** and reads and writes the game's memory: it reads your inventory, flags and Medallium to
  report checks, and writes items into your bag, the text of the item bubbles and a few flags.
  When the client starts it launches Azahar on the game once, and `/azahar` asks again; both check
  with `tasklist` that Azahar is not already running.
- **On the network**, it only talks to the Archipelago server you connect it to.

## Credits

Made by **ANT** ([AntOne147C](https://github.com/AntOne147C)).

AI was used extensively to write this project, but every line of code has been reviewed by me. The
assets (the Archipelago item icons and the title screen wordmark) are designs I created myself.

Thanks to, and built with:

- [Archipelago](https://github.com/ArchipelagoMW/Archipelago) (MIT) and its community: the
  multiworld, the Launcher and the client framework this world runs in;
- Tiniifan's [YKWrandomizer](https://github.com/Tiniifan/YKWrandomizer) (MIT), whose reading of the
  Yo-kai tables the Yo-kai randomizers follow (no code of it is included);
- [XtractQuery](https://github.com/onepiecefreak3/XtractQuery), used at build time to decompile and
  recompile the game's scripts (not included);
- [bsdiff4](https://github.com/ilanschnell/bsdiff4) (BSD), which applies the mod's patches - it
  comes with Archipelago, not with this repository;
- 101Leafy's [Mt. Wildwood](https://mtwildwood.net/yw1) data, extracted from the game, and the
  [Yo-kai Watch Wiki](https://yokaiwatch.fandom.com/wiki/Quests), used to date the quests and
  places for the logic;
- [Azahar](https://azahar-emu.org), whose RPC server the client talks to, and
  [PopTracker](https://github.com/black-sliver/PopTracker).

## License

The code in this repository is under the [MIT License](LICENSE), like Archipelago itself.

Yo-kai Watch and its assets belong to LEVEL-5. The map images and game sprites in the PopTracker
pack are theirs and are used only to make the tracker readable; the mod is distributed as patches,
and no game file is distributed here.
