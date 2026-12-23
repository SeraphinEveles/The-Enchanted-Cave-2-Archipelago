# Technical reference

What is known about how The Enchanted Cave 2 works, and how the client hooks into it. Everything here is for one build of the
64-bit Windows version from Steam (link timestamp 1755951946). All addresses are offsets from the start of
`Enchanted Cave 2.exe`, which Windows loads at a different place each time.

## The game

The game is written in Haxe with OpenFL/Lime and compiled to native code. Class, field and method names are still in the exe,
because Haxe keeps lookup functions that map names to memory offsets. Those functions are how the layout below was found.

- **String:** 32-bit length, then a pointer at +8.
- **Array:** length at +0x10, pointer to the data at +0x18.

## Global values

| Offset | Value |
|---|---|
| 0x26A9630 | Pointer to the current `MapState` |
| 0x26AACB6 | In the cave (byte) |
| 0x26AAD20 | Current floor |
| 0x26AAD24 | Floor the run started on |
| 0x26AAD28 / 0x26AAD30 | Max HP / HP |
| 0x26AADB0 | Gold |
| 0x26AADC0 | Level |
| 0x26AADE4 | Deepest floor |
| 0x26AAE10 | Crystals gained: HP, MP, attack, defense, magic, skill (6 values) |
| 0x26AAE28 | The same six, for this run only |
| 0x26AAE60 | New Game+ number |
| 0x26AAE64 | Game mode (0 = Story) |
| 0x26AAE7C | Save slot |
| 0x26AAEA8 | Museum items (array) |
| 0x26AAEF8 | Shops unlocked (array of bytes, index = floor / 10) |
| 0x26AAF08 | Game switches (array of 100 bytes) |
| 0x26AAF10 | Artifacts found this run (array) |

### Game switches

The game uses switches up to 42. The array is saved with the game, and rolls back with the inventory when the hero dies, which
is why the client keeps its own state there:

- **70-85:** the seed's token. A save without the right token is never touched.
- **86-95:** how many items the save has received, as a 10-bit number, lowest bit first.
- **19 (0x13)** is the game's own: the final boss has been beaten.

## Objects

| Class | Offset | Field |
|---|---|---|
| MapState | +0x10 | Hero |
| MapState | +0x1A | Hero is mid-step (byte) |
| MapState | +0x48 | In battle (byte) |
| MapState | +0x58 | Map data |
| MapState | +0x78 | Changing map (byte) |
| MapState | +0x7A | Movement disabled (byte) |
| MapState | +0xA0 | Using Escape Wings (byte) |
| MapState | +0x180 | Building the floor (byte) |
| MapState | +0x2D1 | Stairs prompt open (byte) |
| MapState | +0x354 | Initialized (byte) |
| Chest | +0x338 | Opened (byte) |
| Chest | +0x370 | Animated icon, which holds the item at +0x328 |
| Chest | +0x380 | Type: 0 normal, 1 artifact, 2 ingredient, 3 consumable |
| StatGem | +0x370 | Type: 0 HP, 1 MP, 2 attack, 3 defense, 4 magic, 5 choose one, 6 skill |
| Item | +0x08 | Item data, which holds the item ID at +0x30 |

## Item IDs

An item's ID is its category times 1000, plus its number in that category: 0 consumables, 1 weapons, 2 shields, 3 helmets,
4 body, 5 legs, 6 boots, 7 gloves, 8 accessories, 9 crafting, 10 magic. Within a gear slot, higher numbers are found deeper.

## Functions

| Offset | Function |
|---|---|
| 0x257800 | `MapState.update`, once per frame |
| 0x24DA20 | `MapState.exitCave` |
| 0x25E3A0 | `MapState.useWings`: escape animation, then ends the run. Doesn't use up any wings |
| 0x238380 | `MapState.endSuccessfulRun` |
| 0x242F60 | `MapState.goToNextFloor` |
| 0x255370 | Creates the final boss's chest: Ragnarok (1165) the first time, a random artifact after that |
| 0x254960 | Shows the "found item" popup |
| 0x48AAD0 | Finds item data by ID |
| 0x2629C0 | Creates an item from its data |
| 0x5A53E0 | `GameData.addItem` |
| 0x5A6DC0 | Gains gold, with the "+N" text |
| 0x5A6F40 | Raises a stat by crystal type |
| 0xD0AC0 | `Chest.activate` |
| 0x435900 | `StatGem.activate` |

## Rules worth knowing

- Shops are on every tenth floor except 50 and 100.
- In Story mode a crystal can only appear less than 10 floors above the deepest floor, with a 20% chance. Otherwise the spot
  gets a bag of gold.

## Hooks

The client reserves one 4 KB page near the exe, writes the code from `tec2/hook_code.py` into it, pauses the game, and redirects
these places:

| Offset | Was | Now |
|---|---|---|
| 0x7A2CCC | Call to `MapState.update` | Checks the save, opens shops, gives items, starts escapes, then calls the original |
| 0xD0C5C | In `Chest.activate` | Counts artifact chests, or pays out when a section is used up |
| 0x25B827 | Call to `goToNextFloor` (walking) | Leaves the cave if the stairs are locked |
| 0x23789C | Call to `goToNextFloor` (answering Yes) | The same |
| 0x866EB8 | Reads the deepest floor when placing a crystal | Applies the frequency, and keeps crystals coming while checks are left |
| 0x435900 | Start of `StatGem.activate` | Counts crystals |
| 0x435EA3 | Call that raises the stat | Skipped, and the crystal counts undone, when the crystal was a check |

If the client is restarted it finds the redirected call and reuses the page. If the code in the page is from another version, it
asks for the game to be restarted.

## Mailbox

The first 1 KB of the page is how the client and the hooks talk. Values are 32-bit unless the next offset says otherwise. The
per-section fields hold nine values.

| Offset | Field | Use |
|---|---|---|
| 0x000 | `magic` | Marks a page as ours, with the hook version |
| 0x010 | `heartbeat` | Frames seen |
| 0x018 | `match` | 1 while the loaded save belongs to this seed |
| 0x01c | `counter` | Items this save has received |
| 0x020 | `shopmask` | Which shops are open (bit = floor / 10) |
| 0x024 | `blocked` | Times locked stairs were taken |
| 0x028 | `floorlimit` | Stairs are locked from this floor on |
| 0x02c | `maxfloor` | Deepest floor stood on |
| 0x030 | `boss` | 1 once the final boss's chest is opened |
| 0x034 | `pending` | 1 while an item is waiting to be given |
| 0x038 | `rindex` | Number of the waiting item |
| 0x03c | `rid` | Its game item ID, or 0 |
| 0x040 | `rgold` | Gold to give with it |
| 0x044 | `bind` | 1 to link the loaded save |
| 0x048 | `ready` | 1 when items can be given |
| 0x04c | `cooldown` | Frames until the next item |
| 0x050 | `token` | 16 on/off values identifying the seed and slot |
| 0x060 | `excl` | Item IDs that are never intercepted |
| 0x180 | `chests` | Artifact chests opened, per section |
| 0x1c0 | `consumed` | ...of which the client has handled |
| 0x200 | `leaving` | 1 while waiting to start the escape |
| 0x204 | `fillers` | Payouts given by used-up chests |
| 0x208 | `suppress` | 1 while a crystal's stat gain is being skipped |
| 0x20c | `rgem` | Crystal type + 1, or 0 |
| 0x210 | `rng` | Random state |
| 0x218 | `rate` | Crystal frequency in percent |
| 0x240 | `cap` | Count at which chest checks run out |
| 0x280 | `crystals` | Crystals picked up, per section |
| 0x2c0 | `ccap` | Count at which crystal checks run out |
| 0x300 | `cconsumed` | ...of which the client has handled |

The addresses the hooks need are at 0x80, and the code starts at 0x400.

An item is only given if its number matches the count stored in the save, and the count goes up in the same frame. That is what
stops duplicates, and what makes items come back after dying.
