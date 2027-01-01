"""IDs, names and floor layout shared by the world and the client."""
from .artifacts import ARTIFACTS

GAME = "The Enchanted Cave 2"
BASE_ID = 26_000_000

UNLOCK = "Progressive Shop Unlock"
GOLD = "100 Gold"
GOLD_AMOUNT = 100

# Item name -> the game's own number for that kind of crystal
CRYSTALS = {
    "HP Crystal": 0,
    "MP Crystal": 1,
    "Attack Crystal": 2,
    "Defense Crystal": 3,
    "Magic Crystal": 4,
    "Skill Crystal": 6,
}

# Progressive item name -> the slot it upgrades
PROGRESSIVE = {
    "Progressive Weapon": "Weapon",
    "Progressive Shield": "Shield",
    "Progressive Helmet": "Helmet",
    "Progressive Body Armor": "Body",
    "Progressive Legs": "Legs",
    "Progressive Boots": "Boots",
    "Progressive Gloves": "Gloves",
    "Progressive Accessory": "Accessory",
}

SHOP_FLOORS = (10, 20, 30, 40, 60, 70, 80, 90)
# Each shop closes off a section of the cave. The stairs leading out of a section need one more unlock.
# The in-game hook works out the section from the floor in the same way (floor 50 has no shop).
SECTIONS = tuple(zip((1, *(f + 1 for f in SHOP_FLOORS)), (*SHOP_FLOORS, 100)))

ARTIFACT_BY_NAME = {a.name: a for a in ARTIFACTS}

ITEM_IDS = {a.name: BASE_ID + a.game_id for a in ARTIFACTS}
ITEM_IDS[UNLOCK] = BASE_ID + 20_000
ITEM_IDS[GOLD] = BASE_ID + 20_001
CRYSTAL_IDS = {BASE_ID + 20_010 + kind: kind for kind in CRYSTALS.values()}
ITEM_IDS.update({name: BASE_ID + 20_010 + kind for name, kind in CRYSTALS.items()})

PROGRESSIVE_IDS = {BASE_ID + 20_030 + n: slot for n, slot in enumerate(PROGRESSIVE.values())}
ITEM_IDS.update({name: BASE_ID + 20_030 + n for n, name in enumerate(PROGRESSIVE)})

FLOOR_BASE = BASE_ID + 1_000
PER_SECTION_MAX = 50  # room for more checks later


def chest_id(section: int, n: int) -> int:
    return BASE_ID + 100 * (section + 1) + n


def chest_name(section: int, n: int) -> str:
    first, last = SECTIONS[section]
    return f"Floors {first}-{last}: Artifact Chest {n}"


def crystal_id(section: int, n: int) -> int:
    return BASE_ID + 2_000 + 100 * (section + 1) + n


def crystal_name(section: int, n: int) -> str:
    first, last = SECTIONS[section]
    return f"Floors {first}-{last}: Crystal {n}"


def floor_name(floor: int) -> str:
    return f"Reach Floor {floor}"


def per_section(total: int) -> list[int]:
    """Spread checks evenly over every ten floors, so 41-60 gets a double share. Any left over go to the earliest floors."""
    each, extra = divmod(total, 10)
    shares = [each + (ten < extra) for ten in range(10)]
    return [sum(shares[first // 10:last // 10]) for first, last in SECTIONS]


LOCATION_IDS = {chest_name(s, n): chest_id(s, n)
                for s in range(len(SECTIONS)) for n in range(1, PER_SECTION_MAX + 1)}
LOCATION_IDS.update({crystal_name(s, n): crystal_id(s, n)
                     for s in range(len(SECTIONS)) for n in range(1, PER_SECTION_MAX + 1)})
LOCATION_IDS.update({floor_name(f): FLOOR_BASE + f for f in SHOP_FLOORS})
