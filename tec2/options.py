from dataclasses import dataclass

from Options import Choice, OptionSet, PerGameCommonOptions, Range

from .names import PROGRESSIVE


class Goal(Choice):
    """What you need to do to finish.

    reach_floor_100: Set foot on floor 100.
    defeat_final_boss: Beat the boss on floor 100 and open its chest.
    """
    display_name = "Goal"
    option_reach_floor_100 = 0
    option_defeat_final_boss = 1
    default = 1


class ArtifactChests(Range):
    """How many artifact chests are checks. The same number of artifacts goes into the item pool.

    They are split between the nine sections of the cave: floors 1-10, 11-20, 21-30, 31-40, 41-60, 61-70, 71-80, 81-90
    and 91-100. Floors 41-60 get twice as many as the others. Within a section, chests are counted in the order you open
    them, in any run.
    An artifact chest never gives you an artifact directly. Once a section's checks are used up, its artifact chests give
    gold (10 times the floor number) or a potion.
    At 98, every artifact is in the pool. Lower numbers use a random selection.
    """
    display_name = "Artifact Chests"
    range_start = 27
    range_end = 98
    default = 98


class StatCrystals(Range):
    """How many stat crystals are checks. The same number of random crystals goes into the item pool: HP, MP, Attack,
    Defense, Magic or Skill.

    They are split between the sections in the same way as the artifact chests. While a section has crystal checks left,
    its crystals send a check instead of raising a stat, and they keep appearing there however deep you have been.
    After that, crystals work as they normally do. 0 leaves crystals alone.
    """
    display_name = "Stat Crystals"
    range_start = 0
    range_end = 180
    default = 45


class CrystalFrequency(Range):
    """How often stat crystals appear in the cave, as a percentage of normal. A crystal that doesn't appear is a bag of
    gold instead. This applies whether or not the crystal is a check.
    """
    display_name = "Crystal Frequency"
    range_start = 10
    range_end = 100
    default = 50


class ProgressiveEquipment(OptionSet):
    """Gear slots whose artifacts arrive in order, from weakest to strongest, the way the museum lists them.

    Each artifact in a chosen slot is replaced by a progressive item for that slot, such as Progressive Weapon.
    Use "All" for every slot, or list the ones you want: Weapon, Shield, Helmet, Body, Legs, Boots, Gloves, Accessory.
    Example: ["Weapon", "Shield"]
    """
    display_name = "Progressive Equipment"
    valid_keys = ["All", *PROGRESSIVE.values()]
    default = frozenset()

    @property
    def slots(self) -> set[str]:
        return set(PROGRESSIVE.values()) if "All" in self.value else set(self.value)


@dataclass
class EC2Options(PerGameCommonOptions):
    goal: Goal
    artifact_chests: ArtifactChests
    stat_crystals: StatCrystals
    crystal_frequency: CrystalFrequency
    progressive_equipment: ProgressiveEquipment
