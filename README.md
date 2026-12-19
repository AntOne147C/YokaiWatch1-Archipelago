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
   `.3ds`, a window asks you for them once, then they are remembered.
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
  enter it from chapter 4 (Blossom Heights), out of logic, and PopTracker shows it that way;
- Yokai spots and the Crank-a-kai do not count: an entry only reachable that way only
  holds filler (Yokai spots and Crank-a-kai aren't randomized at all);
- nor does the **crosswalk fight**, though you can befriend its Yo-kai: cross on a red light ten
  times (without pressing the button) and it attacks - Snartle in the base game, another Yo-kai with
  the Spawn Randomizer.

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
| `medallium_minimum_chance` | 15 | 0–100. An entry whose Yo-kai shows up less often than this (one search of a hiding place, at the best time and weather) only holds filler. Wanderers and gifts count as 100. |
| `medallium_minimum_befriend_chance` | 15 | 0–100. With the `befriended` trigger, an entry whose Yo-kai is harder to befriend than this (first copy, best liked food, Befriending Rate applied: 4.6 to 50) only holds filler. |
| `boss_sanity` | off | Each boss is a check, sent when you beat it (its Medallium page fills). A boss the story makes you fight is in logic from the chapter after its own. An optional boss is in logic when the base game expects you to beat it (Duwheel at chapter 8, with rank A, like the chest behind him; Chirpster at chapter 11; the Infinite Inferno's at the end game), though you can fight it earlier, out of logic, as soon as you can reach it. The goal boss and the three Terror Time oni only hold filler. |
| `optional_boss_filler_count` | 5 | 0–10. How many of the 10 optional bosses (Duwheel, Chirpster and the 8 of the Infinite Inferno, Wobblewok included) only hold filler, drawn at random. With the Wobblewok goal, Wobblewok counts as one of them. Story bosses can always hold anything. |
| `boss_randomization` | off | Shuffles the story bosses, Duwheel, Chirpster and the Infinite Inferno's bosses but Wobblewok: each fight puts up another boss, every boss once, with its helpers, parts and mechanics, in the fight's own arena (Dr. Maddiman in Sproink's fight fights in the Hot Spring). The boss is scaled to the fight it takes. Each boss has a total = Strength + Spirit + Defense + Speed + HP ÷ 25. The new boss's HP and each of its stats are multiplied by k = (total of the fight's own boss) ÷ (total of the new boss), rounded, at least 1 (a 0 stays 0); its helpers and parts use the same k. Example: SV Snaggerjag (HP 5100, total 683) in Slimamander's fight (total 48) gets k = 48 ÷ 683 ≈ 0.07, so HP 358 and Strength 119 → 8: same total as Slimamander, but SV Snaggerjag's own balance, so a tanky boss stays tanky and a hard hitter stays one. Its attacks, soultimate and heals follow those stats. `boss_health` then multiplies the HP. The EXP, money and drops stay the fight's. The second Slimamander fight puts up a copy of whoever took the first. McKraken's two fights, Wobblewok and the Terror Time oni stay. With `boss_sanity`, a boss's check is in logic where its fight now is, and PopTracker ticks that fight's square. Cutscenes still show the base game's boss, unless `boss_model_swap` is on. |
| `boss_model_swap` | off | With `boss_randomization` only. Outside battles too, a boss is shown as the boss that took its fight: as an actor in the cutscenes, and where it stands on a map (the Infinite Inferno's floors, Tarantutor's and Chirpster's rooms). A boss of several models (Slimamander's three heads...) brings its own, or the old extra ones are hidden. In cutscenes the new boss plays the old boss's animations, its own bones standing in for the old ones: expect ridiculous moves. Its speech bubbles carry the new boss's name, and the cutscene lines that name the old boss name the new one ("Dr. Maddiman loves a hot soak"). Dialogue portraits don't change. |
| `boss_health` | 100 | 25–400. Every boss's HP (helpers and parts too), in percent: lower for shorter fights, higher for longer ones. Works with or without `boss_randomization`. |
| `bug_sanity` | on | The first catch of each bug and fish species is a check (60 in all). |
| `rare_forms_filler` | on | With Bug Sanity, the rare (star) forms only ever hold filler. |
| `bug_filler_percentage` | 40 | 0–100. How much of Bug Sanity is forced to hold filler. |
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
| `yokai_status_randomizer` | `['All']` | **YStR**: list the stats to shuffle between Yo-kai, any of `Rank`, `Befriend Rate`, `Tribe`, `Rarity`, or `['All']` for the four. Rank, befriend rate and rarity are swapped 1:1, so the game keeps as many rank S Yo-kai, for example. Each tribe is drawn freely among the eight. An empty list turns YStR off. |
| `yokai_spawn_randomizer` | on | **YSpR**: repopulate the wild encounters zone by zone, keeping each Yo-kai's rank. Every wild Yo-kai keeps at least one place, except the 13 the story always gives you. The crosswalk fight (ten red lights crossed) puts up another Yo-kai than Snartle. |
| `legendary_randomizer` | on | Five other Yo-kai become legendary, each with a new seal of eight Yo-kai, all revealed in the Medallium from the start. Everything stays obtainable. |
| `evolution_randomization` | `pairs_at_level_20` | `random_targets`: the Yo-kai that evolve in the base game still do, at the same level, but each into a random Yo-kai. `pairs_at_level_20`: the base game's evolutions are replaced; the Yo-kai are paired up and the lower rank one of each pair evolves into the other at level 20 (`pairs_at_level_30` in an older YAML means the same). With Medallium Sanity an evolved Yo-kai is in logic once its base form is and the story is far enough for that level: level 15 from chapter 5, 20 from chapter 6, 25 from 7, 30 from 8, 35 from 9, higher from 10. |
| `fusion_randomization` | on | The fusions that give a Yo-kai keep their ingredients but give another Yo-kai, drawn among those results. With Medallium Sanity a fused Yo-kai is in logic once both ingredients are (a Yo-kai through its entry, an item once you have it) and fusing is open ("Fusion Time!" at the Shoten Temple). Fusing, and "Fusion Time!" itself, always need Dulluma and Mochismo in logic, and their recipe (Darumacho) is never reshuffled, since the quest walks you through it. |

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
| `mirapo_first_visit` | on | The Mirapo stand on their maps from the start (chapter 8 in the base game), the one in your room is awake from the start, and each other one wakes up the first time you set foot on the map it takes you to, so it is in the warp menu without talking to it. Needs the client running. |
| `mirapo_warp_button` | on | The **Help** button of the Info menu becomes **Map Warp** and opens the Mirapo warp menu, from any map: pick an awake Mirapo and you warp to it, as if you had talked to one. Not during Terror Time. Off: Help shows the game's help pages. |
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
| `randomize_warp` | off | Shuffles the doors between maps: a door leads to another place, and the door there leads back. Shops, houses, back alleys, the waterway, the dungeons' main entrances and the streets' ways out all mix. Not shuffled: the floors of one building, the inside of a dungeon, your own house to Uptown (the other child's is shuffled), the road to Mount Wildwood (chapter 1 is the base game's) and the train. Yo-kai World's lift is a door like the others: another door may lead to Yo-kai World, the Yo-kai by its gate takes you back out, and Mount Wildwood's lift, which runs from chapter 11, goes somewhere else. Its three Oni guard their gates in every chapter: talk to each to go on. Every place a door takes you to in logic has a way back home on foot. Turns `mirapo_first_visit` and `mirapo_warp_button` on: Help is the way home from anywhere. The hints of a check name the doors from your house to it ("route: Uptown Springdale door 2 -> ..."). |
| `area_in_logic_from_chapter` | 1 | 0–11. How many chapters before the base game a place is in logic. A place the base game opens in chapter C is expected from chapter C minus this (never before chapter 2). 0: each place in its own chapter; 11: everything as soon as a door leads there. |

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
Yo-kai of the zone, with its rank and its chance: "Rank D 1 (41.7%)". A line goes grey when the
Medallium entry of the Yo-kai standing there is done.

With Bug Sanity, each map with bugs or fish has a **Bugs** square (B) in its top-right corner and a
**Fish** square (F) beside it. They have one line per species, drawn with the game's own picture of
it, with when it comes out and in which zones: "Firefly - Night - Riverbank", "Long-Horn - Day & Night - all zones but Riverbank". A line
holds both checks of the species, the normal one and the rare one, and goes grey once you have
caught both.

With Boss Sanity, each boss is a square on the map where you fight it, in logic like the apworld
(the chapter after a story fight; an optional boss when the base game expects it beaten).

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
| `/installed` | Show which patch is installed and where the game and the mod are. |
| `/spots` | With Medallium Sanity: list the Yo-kai spots of the map you are on (trees, cars, wandering...), the Medallium check each one's Yo-kai holds in this seed, and which are done. PopTracker shows the same as a big "Yo-kai" dot in the top-left corner of each map. |
| `/warps` | With `randomize_warp`: write the door spoiler, two text files (every shuffled door and where it lands, and the doors already walked). |
| `/goal` | Where the goal stands: each boss, the Medallium count, the Goal Items collected. |
| `/actual_save` | Make the save loaded in the game this seed's save, even one played with another seed (the client otherwise refuses it). What that save has already done does not count as checks. Save in game afterwards to keep it. |

## Troubleshooting

**The client never finds the game.** Enable Azahar's RPC server (see
[Azahar settings](#azahar-settings)), restart Azahar, then use `/game`.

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
