from test.bases import WorldTestBase

from ..names import GAME, PER_SECTION_MAX, SECTIONS, SHOP_FLOORS, UNLOCK, PROGRESSIVE, \
    chest_name, per_section, floor_name


class EC2TestBase(WorldTestBase):
    game = GAME


class TestDefault(EC2TestBase):
    def test_pool_matches_locations(self) -> None:
        self.assertEqual(len(self.multiworld.itempool), 151)
        self.assertEqual(len(self.multiworld.get_unfilled_locations(self.player)), 151)

    def test_sections_need_unlocks(self) -> None:
        unlocks = self.get_items_by_name(UNLOCK)
        for section in range(len(SECTIONS)):
            self.assertTrue(self.can_reach_location(chest_name(section, 1)))
            if section < len(SHOP_FLOORS):
                self.assertTrue(self.can_reach_location(floor_name(SHOP_FLOORS[section])))
                self.assertFalse(self.can_reach_location(chest_name(section + 1, 1)))
                self.collect(unlocks[section])


class TestFewChests(EC2TestBase):
    options = {"artifact_chests": 30, "stat_crystals": 0, "goal": "reach_floor_100"}

    def test_spread(self) -> None:
        self.assertEqual(len(self.multiworld.itempool), 38)
        self.assertEqual(per_section(30), [3, 3, 3, 3, 6, 3, 3, 3, 3])
        self.assertEqual(per_section(98), [10, 10, 10, 10, 20, 10, 10, 9, 9])

    def test_every_total_is_kept(self) -> None:
        for total in range(181):
            counts = per_section(total)
            self.assertEqual(sum(counts), total)
            self.assertLessEqual(max(counts), PER_SECTION_MAX)


class TestProgressive(EC2TestBase):
    options = {"progressive_equipment": ["All"]}

    def test_every_artifact_becomes_progressive(self) -> None:
        names = [item.name for item in self.multiworld.itempool]
        chains = self.world.fill_slot_data()["progressive"]
        self.assertEqual(sum(len(chain) for chain in chains.values()), 98)
        for name, slot in PROGRESSIVE.items():
            self.assertEqual(names.count(name), len(chains[slot]))
            self.assertEqual(chains[slot], sorted(chains[slot]))


class TestSomeProgressive(EC2TestBase):
    options = {"progressive_equipment": ["Weapon", "Accessory"], "artifact_chests": 40}

    def test_only_chosen_slots(self) -> None:
        names = {item.name for item in self.multiworld.itempool}
        self.assertEqual(names & set(PROGRESSIVE), {"Progressive Weapon", "Progressive Accessory"})
        self.assertEqual(len(self.multiworld.itempool), 40 + 45 + 8)
