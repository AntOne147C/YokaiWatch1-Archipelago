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

## Contents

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
- **Quality of life**: befriending, EXP and money multipliers, infinite stamina, and an optional
  bicycle from the start.
- **Traps**: Terror Time Trap and Change Time Trap.
- **Death Link**.
- **A title screen** with the Archipelago wordmark, so you know the mod is loaded.

## What you need

- **Archipelago 0.6.7 or later**, with its Launcher.
- **Azahar** (3DS emulator).
- **Your own copy of Yo-kai Watch (USA)**. Nothing from the game is in this repository: the mod
  ships as *differences* that are applied to your own game files on your own machine.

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
its description, then edit it. A short example:

```yaml
name: YourName
game: Yo-kai Watch 1
Yo-kai Watch 1:
  chest_sanity: true
  shop_sanity: true
  quest_sanity: true
  medallium_sanity: false
  bug_sanity: false
  goal_mckraken: true
  goal_wobblewok: false
  goals_required: 1
  yokai_status_randomizer: ['Rank', 'Tribe']
  yokai_spawn_randomizer: false
  legendary_randomizer: false
  befriend_rate: 200
  experience_rate: 200
  money_rate: 200
  infinite_stamina: true
  start_with_bicycle: true
  trap_percentage: 5
  death_link: false
```

Every option is described under [Options](#options).

## Playing

1. **Generate** a seed with your YAML, and host it, as for any Archipelago game.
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

## How the randomizer works

### Checks

| Family | Option | What becomes a check |
|---|---|---|
| Chests | Chest Sanity | Each of the 214 yellow treasure chests. |
| Shops | Shop Sanity | Each line of the shops and vending machines: buying it sends the check. |
| Story and characters | always on | Key items and rewards the story and characters hand over. |
| Quests | Quest Sanity | Each reward of the "Quest completed" screen (some quests give up to five). |
| Medallium | Medallium Sanity | Each of the 223 Yo-kai pages (boss pages excluded). |
| Bugs and fish | Bug Sanity | The first catch of each of the 60 species, rare (star) forms included. |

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
- **Bicycle and Fishing Rod**: the bicycle works only while you have the item. Fish need the
  Fishing Rod.
- **Shops**: a shop is in logic as soon as you can reach its district.

### Goal

Turn on one or more goal conditions, and set **Goals Required** to how many of them must be met:

- **McKraken**: beat McKraken (chapter 11).
- **Wobblewok**: beat Wobblewok, the final boss.
- **Medallium**: befriend a number of Yo-kai (Goal Medallium Count).

The client reads the goal from the game's own Medallium, so a boss beaten while the client was
closed still counts.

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
| `quest_sanity` | on | Each "Quest completed" reward is a check. These only ever hold filler. |
| `medallium_sanity` | off | Each Yo-kai page of the Medallium is a check, sent when the entry fills. |
| `medallium_trigger` | `befriended` | What fills an entry: `befriended` (it joined you) or `seen` (you met it in battle). |
| `medallium_filler_percentage` | 100 | 0–100. How much of the Medallium is forced to hold filler. **Below 100 is experimental.** |
| `bug_sanity` | off | The first catch of each bug and fish species is a check (60 in all). |
| `rare_forms_filler` | on | With Bug Sanity, the rare (star) forms only ever hold filler. |
| `bug_filler_percentage` | 0 | 0–100. How much of Bug Sanity is forced to hold filler. |
| `filler_item` | `black_syrup` | The filler used when the pool needs more items: a specific item, or `random_filler`. |

### Goal

| Option | Default | Description |
|---|---|---|
| `goal_mckraken` | on | Beat McKraken. |
| `goal_wobblewok` | off | Beat Wobblewok, the final boss. |
| `goal_medallium` | off | Befriend `goal_medallium_count` Yo-kai. |
| `goal_medallium_count` | 100 | 1–223. |
| `goals_required` | 1 | 1–3. How many of the goals that are on must be met. With every goal off, McKraken is the goal. |

### Yo-kai

| Option | Default | Description |
|---|---|---|
| `yokai_status_randomizer` | `[]` | **YStR**: list the stats to shuffle between Yo-kai, any of `Rank`, `Befriend Rate`, `Tribe`, `Rarity`. Rank, befriend rate and rarity are swapped 1:1, so the game keeps as many rank S Yo-kai, for example. Each tribe is drawn freely among the eight. An empty list turns YStR off. |
| `yokai_spawn_randomizer` | off | **YSpR**: repopulate the wild encounters zone by zone, keeping each Yo-kai's rank. Every wild Yo-kai keeps at least one place. |
| `legendary_randomizer` | off | Five other Yo-kai become legendary, each with a new seal of eight Yo-kai, all revealed in the Medallium from the start. Everything stays obtainable. |

### Quality of life

| Option | Default | Description |
|---|---|---|
| `start_with_bicycle` | off | Start with the Bicycle in your bag. It is then not placed in the multiworld. |
| `item_notifications` | on | A speech bubble for every item received or sent. |
| `befriend_rate` | 100 | 10–1000, in % of vanilla. Multiplies every befriending chance. |
| `experience_rate` | 100 | 10–1000, in % of vanilla. Multiplies the EXP from battles and from Exporbs. |
| `money_rate` | 100 | 10–1000, in % of vanilla. Multiplies the money from battles and the sale price of the Bronze, Silver and Golden Dolls. |
| `infinite_stamina` | off | The running gauge never empties. |

The Exporb and Doll descriptions in the menus show the real amounts for your seed.

### Traps

| Option | Default | Description |
|---|---|---|
| `trap_percentage` | 5 | 0–100. How much of your filler becomes traps. |
| `terror_time_trap_weight` | 50 | 0–100. **Terror Time Trap**: Terror Time starts where you stand. It only starts on the five maps that have one, and otherwise waits until you get there. |
| `change_time_trap_weight` | 50 | 0–100. **Change Time Trap**: day turns to night (22:00) and night to day (10:00). |

Traps wait until night is open (after chapter 4). They only go off while you walk in the field,
never in a battle, a cutscene or a menu.

### Death Link

| Option | Default | Description |
|---|---|---|
| `death_link` | off | When your team is defeated, everyone with Death Link on dies too, and the other way round. |

## PopTracker

Copy `poptracker/yokai_watch_1` into PopTracker's `packs` folder (or zip that folder and drop the
zip there). Connect the pack to the room with PopTracker's AP button. It shows every check on the
maps of Springdale and follows by itself:

- the checks you have done;
- the items you have;
- the chapter, the Watch rank and whether night is open, so it can show what is in logic.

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
  logic behind that is checked by tools, but not yet confirmed in play.
- **Quest rewards only ever hold filler.** What a quest really waits on is not modelled.
- **Savestates** can leave the game and the client out of step. Use the game's own saves.

## Credits

Made by **ANT** ([AntOne147C](https://github.com/AntOne147C)).

AI was used extensively to write this project, but every line of code has been reviewed by me. The
assets (the Archipelago item icons and the title screen wordmark) are designs I created myself.

Thanks to:

- the Archipelago community;
- Tiniifan's YKWrandomizer, whose reading of the Yo-kai tables the Yo-kai randomizers follow;
- the Yo-kai Watch data-mining work that made the game's files readable.

## License

The code in this repository is under the [MIT License](LICENSE), like Archipelago itself.

Yo-kai Watch and its assets belong to LEVEL-5. The map images and game sprites in the PopTracker
pack are theirs, and no game files are distributed here.
