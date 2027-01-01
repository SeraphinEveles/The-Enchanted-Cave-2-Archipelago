"""Archipelago client for The Enchanted Cave 2."""
import asyncio
import hashlib
import sys
from typing import Any, Callable, NamedTuple, Optional

import Utils
from CommonClient import ClientCommandProcessor, CommonContext, get_base_parser, gui_enabled, handle_url_arg, logger, \
    server_loop
from NetUtils import ClientStatus

from .game import Game, GameClosed, GameError
from .names import BASE_ID, CRYSTAL_IDS, FLOOR_BASE, GAME, GOLD, GOLD_AMOUNT, ITEM_IDS, PROGRESSIVE_IDS, SECTIONS, \
    PER_SECTION_MAX, SHOP_FLOORS, UNLOCK, chest_id, crystal_id
from .options import Goal

POLL_SECONDS = 0.1


class Kind(NamedTuple):
    """A kind of check that is counted per section: its option, ID function and mailbox fields."""
    label: str
    option: str
    location: Callable[[int, int], int]
    count: str
    consumed: str
    cap: str
    afterwards: str


KINDS = (
    Kind("artifact chests", "artifact_chests", chest_id, "chests", "consumed", "cap",
         "From now on they give gold or a potion."),
    Kind("crystals", "stat_crystals", crystal_id, "crystals", "cconsumed", "ccap",
         "From now on they raise your stats as usual."),
)


class EC2CommandProcessor(ClientCommandProcessor):
    ctx: "EC2Context"

    def _cmd_cave(self) -> None:
        """Show whether the game and your save are linked."""
        self.output(self.ctx.describe())

    def _cmd_bind(self) -> None:
        """Link the save you have loaded to this seed, even if it isn't a new save."""
        self.ctx.force_bind = True
        self.output("The loaded save will be linked to this seed.")


class EC2Context(CommonContext):
    game = GAME
    command_processor = EC2CommandProcessor
    items_handling = 0b111

    def __init__(self, server_address: Optional[str], password: Optional[str]) -> None:
        super().__init__(server_address, password)
        self.link: Optional[Game] = None
        self.slot_data: dict[str, Any] = {}
        self.seed_locations: set[int] = set()  # kept while disconnected, so chests stay checks
        self.room_seed = ""
        self.force_bind = False
        self.found: set[int] = set()  # every check found while this client has been open
        self.found_for: Optional[bytes] = None
        self.resend = False
        self.last_message = ""
        self.blocked_seen = 0

    async def server_auth(self, password_requested: bool = False) -> None:
        if password_requested and not self.password:
            await super().server_auth(password_requested)
        await self.get_username()
        await self.send_connect()

    def on_package(self, cmd: str, args: dict) -> None:
        if cmd == "RoomInfo":
            self.room_seed = args["seed_name"]
        elif cmd == "Connected":
            self.slot_data = args["slot_data"]
            self.seed_locations = {*args["missing_locations"], *args["checked_locations"]}
            self.resend = True

    def make_gui(self):
        ui = super().make_gui()
        ui.base_title = "Archipelago Enchanted Cave 2 Client"
        return ui

    @property
    def playing(self) -> bool:
        return bool(self.server and self.slot and self.slot_data and self.room_seed)

    @property
    def unlocks(self) -> int:
        count = sum(1 for item in self.items_received if item.item == ITEM_IDS[UNLOCK])
        return min(count, len(SHOP_FLOORS))

    def token(self) -> bytes:
        """16 on/off values identifying this seed and slot. They are stored in unused switches in the save."""
        digest = hashlib.sha256(f"{self.room_seed}|{self.team}|{self.slot}".encode()).digest()
        bits = [byte & 1 for byte in digest[:16]]
        bits[0] = bits[15] = 1
        return bytes(bits)

    def say_once(self, message: str) -> None:
        if message != self.last_message:
            self.last_message = message
            logger.info(message)

    def describe(self) -> str:
        if not self.link:
            return "The game isn't running."
        if not self.playing:
            return "The game is running. Connect to a server to begin."
        try:
            if not self.link.get("match"):
                return "The loaded save isn't linked to this seed."
            lines = [f"Linked. Items received by this save: {self.link.get('counter')}/{len(self.items_received)}."]
            for section, (first, last) in enumerate(SECTIONS):
                parts = []
                for kind in KINDS:
                    locations = self.section_locations(kind, section)
                    done = sum(loc in self.checked_locations for loc in locations)
                    if locations:
                        parts.append(f"{done}/{len(locations)} {kind.label}")
                state = "" if section <= self.unlocks else " (locked)"
                lines.append(f"Floors {first}-{last}: {', '.join(parts)}{state}")
            return "\n".join(lines)
        except GameClosed:
            return "The game isn't running."

    def section_locations(self, kind: Kind, section: int) -> list[int]:
        """A section's checks, in order. Read from the seed itself, as older versions spread them differently."""
        return [loc for loc in (kind.location(section, n) for n in range(1, PER_SECTION_MAX + 1))
                if loc in self.seed_locations]

    async def tick(self) -> None:
        """One pass of keeping the game and the server in step."""
        game = self.link
        token = self.token()
        if token != self.found_for:
            self.found.clear()
            self.found_for = token
        game.set_token(token)
        if self.resend:  # covers anything found just as the connection dropped
            self.resend = False
            if unsent := self.found - self.checked_locations:
                await self.send_msgs([{"cmd": "LocationChecks", "locations": sorted(unsent)}])
        # Unlocked shops and the deepest floor allowed always mirror what has been received
        mask = 1  # starting from floor 1
        for floor in SHOP_FLOORS[:self.unlocks]:
            mask |= 1 << (floor // 10)
        game.set("shopmask", mask)
        game.set("rate", self.slot_data["crystal_frequency"])
        game.set("floorlimit", SECTIONS[self.unlocks][1] if self.unlocks < len(SHOP_FLOORS) else 100_000)

        # How many of each kind may be found in each section before they stop being checks
        left: dict[tuple[Kind, int], list[int]] = {}
        for kind in KINDS:
            for section in range(len(SECTIONS)):
                locations = [loc for loc in self.section_locations(kind, section)
                             if loc not in self.checked_locations and loc not in self.found]
                left[kind, section] = locations
                game.set(kind.cap, game.get(kind.consumed, section) + len(locations), section)

        if not game.get("match"):
            if game.get("bind") or not game.in_save():
                return
            if self.force_bind or game.is_fresh_story_save():
                self.force_bind = False
                game.set("bind", 1)
            else:
                self.say_once("This save isn't linked to this seed, so it's being left alone. Start a new Story save "
                              "in an empty slot, or type /bind to use this one.")
            return
        self.say_once("Save linked. Have fun in the cave!")
        self.force_bind = False

        # Everything else is given once. The save remembers how many, and forgets again if the hero dies.
        received = game.get("counter")
        if received < len(self.items_received) and not game.get("pending"):
            item = self.items_received[received].item
            if item == ITEM_IDS[UNLOCK]:
                game.give(received)
            elif item == ITEM_IDS[GOLD]:
                game.give(received, gold=GOLD_AMOUNT)
            elif item in PROGRESSIVE_IDS:
                # Which one it is depends only on how many came before it, so it is the same again after dying
                chain = self.slot_data["progressive"].get(PROGRESSIVE_IDS[item], ())
                step = sum(1 for earlier in self.items_received[:received] if earlier.item == item)
                if step < len(chain):
                    game.give(received, chain[step])
                else:
                    game.give(received, gold=GOLD_AMOUNT)
            elif item in CRYSTAL_IDS:
                game.give(received, crystal=CRYSTAL_IDS[item])
            else:
                game.give(received, item - BASE_ID)

        checks: list[int] = []
        counted: list[tuple[Kind, int, int]] = []
        for (kind, section), locations in left.items():
            count = game.get(kind.count, section)
            new = count - game.get(kind.consumed, section)
            if new <= 0:
                continue
            counted.append((kind, section, count))
            checks += locations[:new]
            if len(locations) <= new:
                first, last = SECTIONS[section]
                logger.info(f"No checks left in {kind.label} on floors {first}-{last}. {kind.afterwards}")
        blocked = game.get("blocked")
        if blocked != self.blocked_seen:
            if blocked:
                logger.info(f"The way below floor {SECTIONS[self.unlocks][1]} is locked, so you left the cave. "
                            f"You need {self.unlocks + 1} {UNLOCK}(s) and have {self.unlocks}.")
            self.blocked_seen = blocked
        deepest = max(game.get("maxfloor"), game.value("deepest"))
        checks += [FLOOR_BASE + floor for floor in SHOP_FLOORS if deepest >= floor
                   and FLOOR_BASE + floor not in self.checked_locations and FLOOR_BASE + floor not in self.found]
        if checks:
            self.found.update(checks)
        for kind, section, count in counted:
            game.set(kind.consumed, count, section)
        if checks:
            await self.send_msgs([{"cmd": "LocationChecks", "locations": checks}])

        won = game.get("boss") if self.slot_data["goal"] == Goal.option_defeat_final_boss else deepest >= 100
        if won and not self.finished_game:
            self.finished_game = True
            await self.send_msgs([{"cmd": "StatusUpdate", "status": ClientStatus.CLIENT_GOAL}])


async def game_loop(ctx: EC2Context) -> None:
    while not ctx.exit_event.is_set():
        delay = POLL_SECONDS
        try:
            if not ctx.link:
                ctx.link = Game()
                logger.info("Found The Enchanted Cave 2.")
            if ctx.playing:
                await ctx.tick()
            else:
                ctx.link.i32(ctx.link.base)  # notices when the game closes
        except GameClosed:
            if ctx.link:
                ctx.link.close()
                ctx.link = None
                logger.info("The game closed.")
            ctx.say_once("Waiting for The Enchanted Cave 2 to start...")
            delay = 2
        except GameError as error:
            ctx.say_once(str(error))
            delay = 5
        except Exception:
            logger.exception("Something went wrong while talking to the game.")
            delay = 5
        try:
            await asyncio.wait_for(ctx.exit_event.wait(), delay)
        except asyncio.TimeoutError:
            pass
    if ctx.link:
        ctx.link.close()


def launch_client(*launch_args: str) -> None:
    async def main(args) -> None:
        ctx = EC2Context(args.connect, args.password)
        ctx.auth = args.name
        ctx.server_task = asyncio.create_task(server_loop(ctx), name="server loop")
        if gui_enabled:
            ctx.run_gui()
        ctx.run_cli()
        if Utils.is_windows:
            task = asyncio.create_task(game_loop(ctx), name="game loop")
        else:
            logger.error("This client only works on Windows.")
            task = None
        await ctx.exit_event.wait()
        if task:
            await task
        await ctx.shutdown()

    parser = get_base_parser(description="The Enchanted Cave 2 client")
    parser.add_argument("--name", default=None, help="Slot name to connect as.")
    parser.add_argument("url", nargs="?", help="Archipelago connection URL")
    args = handle_url_arg(parser.parse_args(launch_args))

    Utils.init_logging("EnchantedCave2Client", exception_logger="Client")
    import colorama
    colorama.just_fix_windows_console()
    asyncio.run(main(args))
    colorama.deinit()


if __name__ == "__main__":
    launch_client(*sys.argv[1:])
