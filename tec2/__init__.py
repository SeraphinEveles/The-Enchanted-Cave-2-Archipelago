from typing import Any, ClassVar

from BaseClasses import Item, ItemClassification, Location, Region, Tutorial
from worlds.AutoWorld import WebWorld, World
from worlds.LauncherComponents import Component, Type, components, launch

from .artifacts import ARTIFACTS
from .names import ARTIFACT_BY_NAME, CRYSTALS, GAME, GOLD, ITEM_IDS, LOCATION_IDS, PROGRESSIVE, SECTIONS, SHOP_FLOORS, \
    UNLOCK, chest_name, crystal_name, floor_name, per_section
from .options import EC2Options


def run_client(*args: str) -> None:
    from .client import launch_client
    launch(launch_client, name="EnchantedCave2Client", args=args)


components.append(Component("Enchanted Cave 2 Client", func=run_client, component_type=Type.CLIENT,
                            game_name=GAME, supports_uri=True,
                            description="Connects The Enchanted Cave 2 (Steam) to a multiworld."))


class EC2Item(Item):
    game = GAME


class EC2Location(Location):
    game = GAME


class EC2Web(WebWorld):
    theme = "stone"
    tutorials = [Tutorial("Setup Guide", "How to play The Enchanted Cave 2 with Archipelago.", "English",
                          "setup_en.md", "setup/en", ["SeraphinEveles"])]


class EC2World(World):
    """
    The Enchanted Cave 2 is a roguelike RPG about diving through 100 random floors, picking your fights, and escaping
    with your artifacts before the cave gets the better of you.
    """
    game: ClassVar[str] = GAME
    web = EC2Web()
    options_dataclass = EC2Options
    options: EC2Options
    item_name_to_id = ITEM_IDS
    location_name_to_id = LOCATION_IDS
    item_name_groups = {
        "Artifacts": {a.name for a in ARTIFACTS},
        "Crystals": set(CRYSTALS),
        "Progressive Equipment": set(PROGRESSIVE),
        **{slot: {a.name for a in ARTIFACTS if a.slot == slot} for slot in sorted({a.slot for a in ARTIFACTS})},
    }
    location_name_groups = {
        "Artifact Chests": {name for name in LOCATION_IDS if "Artifact Chest" in name},
        "Crystals": {name for name in LOCATION_IDS if "Crystal" in name},
        **{f"Floors {first}-{last}": {name for name in LOCATION_IDS if name.startswith(f"Floors {first}-{last}:")}
           for first, last in SECTIONS},
        "Shop Floors": {floor_name(f) for f in SHOP_FLOORS},
    }

    artifacts: list[str]  # the artifacts in this seed, including any that arrive as progressive items

    def generate_early(self) -> None:
        self.artifacts = self.random.sample([a.name for a in ARTIFACTS], self.options.artifact_chests.value)

    def create_item(self, name: str) -> EC2Item:
        if name == UNLOCK:
            classification = ItemClassification.progression
        elif name == GOLD or name in CRYSTALS:
            classification = ItemClassification.filler
        else:
            classification = ItemClassification.useful
        return EC2Item(name, classification, ITEM_IDS[name], self.player)

    def get_filler_item_name(self) -> str:
        return GOLD

    def create_regions(self) -> None:
        previous = Region("Menu", self.player, self.multiworld)
        self.multiworld.regions.append(previous)
        chest_counts = per_section(self.options.artifact_chests.value)
        crystal_counts = per_section(self.options.stat_crystals.value)
        for section, (chests, crystals) in enumerate(zip(chest_counts, crystal_counts)):
            first, last = SECTIONS[section]
            region = Region(f"Floors {first}-{last}", self.player, self.multiworld)
            self.multiworld.regions.append(region)
            previous.connect(region, None, None if section == 0 else
                             lambda state, need=section: state.has(UNLOCK, self.player, need))
            names = [chest_name(section, n) for n in range(1, chests + 1)]
            names += [crystal_name(section, n) for n in range(1, crystals + 1)]
            if last in SHOP_FLOORS:
                names.append(floor_name(last))
            region.add_locations({name: LOCATION_IDS[name] for name in names}, EC2Location)
            previous = region

    def create_items(self) -> None:
        slots = self.options.progressive_equipment.slots
        progressive = {slot: name for name, slot in PROGRESSIVE.items() if slot in slots}
        artifacts = [progressive.get(ARTIFACT_BY_NAME[name].slot, name) for name in self.artifacts]
        crystals = self.random.choices(list(CRYSTALS), k=self.options.stat_crystals.value)
        self.multiworld.itempool += [self.create_item(name)
                                     for name in artifacts + crystals + [UNLOCK] * len(SHOP_FLOORS)]

    def set_rules(self) -> None:
        self.multiworld.completion_condition[self.player] = \
            lambda state: state.has(UNLOCK, self.player, len(SHOP_FLOORS))

    def fill_slot_data(self) -> dict[str, Any]:
        data = self.options.as_dict("goal", "artifact_chests", "stat_crystals", "crystal_frequency")
        # What each progressive item turns into, in order. In-game IDs follow the museum's order within a slot.
        data["progressive"] = {
            slot: sorted(ARTIFACT_BY_NAME[name].game_id for name in self.artifacts if ARTIFACT_BY_NAME[name].slot == slot)
            for slot in sorted(self.options.progressive_equipment.slots)}
        return data
