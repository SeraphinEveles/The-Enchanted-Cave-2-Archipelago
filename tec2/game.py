"""Talks to the running game: finds the process, installs the in-memory hooks, and reads and writes the mailbox.

Nothing on disk is changed. Closing the game removes everything this module does.
"""
import struct
from typing import Optional

from . import hook_code
from .artifacts import EXCLUDED_GAME_IDS
from .names import SECTIONS

EXE = "Enchanted Cave 2.exe"
BUILD = 1755951946  # link timestamp of the supported build
PAGE_SIZE = 0x1000
MAGIC = b"EC2AP002"

# Offsets from the start of the exe
FRAME_CALL, FRAME_ORIGINAL = 0x7A2CCC, bytes.fromhex("e82f4babff")
# Deciding whether a crystal may appear, picking one up, and raising the stat
SPAWN_SITE, SPAWN_ORIGINAL = 0x866EB8, bytes.fromhex("8b05263fe401")
GEM_SITE, GEM_ORIGINAL = 0x435900, bytes.fromhex("40534883ec20")
GAIN_CALL, GAIN_ORIGINAL = 0x435EA3, bytes.fromhex("e898101700")
# The two places that take the stairs: walking onto them, and answering Yes when the game asks first
STAIRS_CALLS = {0x25B827: bytes.fromhex("e83477feff"), 0x23789C: bytes.fromhex("e8bfb60000")}
CHEST_SITE, CHEST_ORIGINAL = 0xD0C5C, bytes.fromhex("488b05cd895d02")
ADDRESSES = {
    "switches": 0x26AAF08, "shops": 0x26AAEF8, "floor": 0x26AAD20, "incave": 0x26AACB6, "deepest": 0x26AADE4,
    "gold": 0x26AADB0, "hp": 0x26AAD30, "gamemode": 0x26AAE64, "mapstate": 0x26A9630, "level": 0x26AADC0,
    "ngplus": 0x26AAE60, "slot": 0x26AAE7C,
    "update": 0x257800, "byid": 0x48AAD0, "newitem": 0x2629C0, "additem": 0x5A53E0, "popup": 0x254960,
    "tlsslot": 0x26B2990, "tlsoff": 0x26B2994, "tlsiat": 0xA010C0,
    "gonext": 0x242F60, "usewings": 0x25E3A0, "gaingold": 0x5A6DC0,
    "gemcont": 0x435906, "gainstat": 0x5A6F40, "gems": 0x26AAE10,
    "chestnormal": 0xD0C63, "chestskip": 0xD0E0F,
}


class GameError(Exception):
    """A problem the player should be told about."""


class GameClosed(Exception):
    pass


class WindowsProcess:
    """Memory access to the game through the Windows API."""

    def __init__(self) -> None:
        import ctypes
        from ctypes import wintypes as w
        self.c = ctypes
        k = self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        self.nt = ctypes.WinDLL("ntdll")

        class ProcessEntry(ctypes.Structure):
            _fields_ = [("dwSize", w.DWORD), ("cntUsage", w.DWORD), ("pid", w.DWORD), ("heap", ctypes.c_size_t),
                        ("mod", w.DWORD), ("threads", w.DWORD), ("ppid", w.DWORD), ("pri", w.LONG),
                        ("flags", w.DWORD), ("exe", w.WCHAR * 260)]

        class ModuleEntry(ctypes.Structure):
            _fields_ = [("dwSize", w.DWORD), ("mid", w.DWORD), ("pid", w.DWORD), ("g", w.DWORD), ("c", w.DWORD),
                        ("base", ctypes.c_void_p), ("size", w.DWORD), ("h", w.HMODULE), ("name", w.WCHAR * 256),
                        ("path", w.WCHAR * 260)]

        vp, sz = ctypes.c_void_p, ctypes.c_size_t
        k.CreateToolhelp32Snapshot.restype = w.HANDLE
        k.CreateToolhelp32Snapshot.argtypes = [w.DWORD, w.DWORD]
        k.OpenProcess.restype = w.HANDLE
        k.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
        k.CloseHandle.argtypes = [w.HANDLE]
        k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [w.HANDLE, ctypes.POINTER(ProcessEntry)]
        k.Module32FirstW.argtypes = k.Module32NextW.argtypes = [w.HANDLE, ctypes.POINTER(ModuleEntry)]
        k.ReadProcessMemory.argtypes = [w.HANDLE, vp, vp, sz, ctypes.POINTER(sz)]
        k.WriteProcessMemory.argtypes = [w.HANDLE, vp, vp, sz, ctypes.POINTER(sz)]
        k.VirtualAllocEx.restype = vp
        k.VirtualAllocEx.argtypes = [w.HANDLE, vp, sz, w.DWORD, w.DWORD]
        k.VirtualProtectEx.argtypes = [w.HANDLE, vp, sz, w.DWORD, ctypes.POINTER(w.DWORD)]
        k.FlushInstructionCache.argtypes = [w.HANDLE, vp, sz]
        self.nt.NtSuspendProcess.argtypes = self.nt.NtResumeProcess.argtypes = [w.HANDLE]

        def find(flags, pid, entry_type, first, following, field):
            snapshot = k.CreateToolhelp32Snapshot(flags, pid)
            if snapshot in (None, vp(-1).value):
                return None
            entry = entry_type()
            entry.dwSize = ctypes.sizeof(entry_type)
            try:
                more = first(snapshot, ctypes.byref(entry))
                while more:
                    if getattr(entry, field).lower() == EXE.lower():
                        return entry
                    more = following(snapshot, ctypes.byref(entry))
            finally:
                k.CloseHandle(snapshot)
            return None

        process = find(0x2, 0, ProcessEntry, k.Process32FirstW, k.Process32NextW, "exe")
        if not process:
            raise GameClosed
        module = find(0x18, process.pid, ModuleEntry, k.Module32FirstW, k.Module32NextW, "name")
        # suspend/resume, query, write, read, memory operations
        self.handle = k.OpenProcess(0x0800 | 0x0400 | 0x0020 | 0x0010 | 0x0008, False, process.pid)
        if not module or not self.handle:
            self.close()
            raise GameError("Found the game but could not open it. If the game runs as administrator, "
                            "run Archipelago as administrator too.")
        self.base: int = module.base

    def read(self, address: int, size: int) -> bytes:
        buffer, done = self.c.create_string_buffer(size), self.c.c_size_t()
        if not self.k.ReadProcessMemory(self.handle, address, buffer, size, self.c.byref(done)) or done.value != size:
            raise GameClosed
        return buffer.raw

    def write(self, address: int, data: bytes) -> None:
        done = self.c.c_size_t()
        if not self.k.WriteProcessMemory(self.handle, address, data, len(data), self.c.byref(done)):
            raise GameClosed

    def write_code(self, address: int, data: bytes) -> None:
        old = self.c.wintypes.DWORD()
        if not self.k.VirtualProtectEx(self.handle, address, len(data), 0x40, self.c.byref(old)):
            raise GameError("Windows or your antivirus blocked the client from changing the game's memory.")
        try:
            self.write(address, data)
        finally:
            self.k.VirtualProtectEx(self.handle, address, len(data), old.value, self.c.byref(old))
            self.k.FlushInstructionCache(self.handle, address, len(data))

    def allocate_near(self, base: int) -> int:
        for distance in range(0x10000, 0x70000000, 0x10000):
            page = self.k.VirtualAllocEx(self.handle, base - distance, PAGE_SIZE, 0x3000, 0x40)
            if page:
                return page
        raise GameError("Could not reserve memory inside the game. Your antivirus may be blocking the client.")

    def suspend(self) -> None:
        self.nt.NtSuspendProcess(self.handle)

    def resume(self) -> None:
        self.nt.NtResumeProcess(self.handle)

    def close(self) -> None:
        if getattr(self, "handle", None):
            self.k.CloseHandle(self.handle)
            self.handle = None


class Game:
    def __init__(self, process=None) -> None:
        self.p = process or WindowsProcess()
        self.base: int = self.p.base
        try:
            header = self.base + self.i32(self.base + 0x3C)
            if self.i32(header + 8) != BUILD:
                raise GameError("This build of The Enchanted Cave 2 isn't supported. The client needs the current "
                                "64-bit Windows version from Steam.")
            self.page = self._existing_page() or self._install()
        except Exception:
            self.close()
            raise

    def close(self) -> None:
        self.p.close()

    def i32(self, address: int) -> int:
        return struct.unpack("<i", self.p.read(address, 4))[0]

    def ptr(self, address: int) -> int:
        return struct.unpack("<Q", self.p.read(address, 8))[0]

    def value(self, name: str) -> int:
        return self.i32(self.base + ADDRESSES[name])

    def _existing_page(self) -> Optional[int]:
        """Reuse the hooks if an earlier client session already installed them."""
        site = self.p.read(self.base + FRAME_CALL, 5)
        if site == FRAME_ORIGINAL:
            return None
        if site[:1] != b"\xe8":
            raise GameError("The game's code has been changed by something else. Restart the game and try again.")
        target = self.base + FRAME_CALL + 5 + struct.unpack("<i", site[1:])[0]
        page = target - hook_code.HOOK_FRAME
        if self.p.read(page, 8) != MAGIC or \
                self.p.read(page + hook_code.CODE_OFFSET, len(hook_code.CODE)) != hook_code.CODE:
            raise GameError("The game is still using hooks from a different client version. Restart the game.")
        return page

    def _install(self) -> int:
        expected = {CHEST_SITE: CHEST_ORIGINAL, SPAWN_SITE: SPAWN_ORIGINAL, GEM_SITE: GEM_ORIGINAL,
                    GAIN_CALL: GAIN_ORIGINAL, **STAIRS_CALLS}
        if any(self.p.read(self.base + site, len(code)) != code for site, code in expected.items()):
            raise GameError("The game's code isn't what the client expects. Restart the game and try again.")
        page = self.p.allocate_near(self.base)
        table = b"".join(struct.pack("<Q", self.base + ADDRESSES[name]) for name in hook_code.TABLE)
        excluded = (list(EXCLUDED_GAME_IDS) + [0] * 8)[:8]
        self.p.write(page + hook_code.TABLE_OFFSET, table)
        self.p.write(page + hook_code.FIELDS["excl"], struct.pack("<8I", *excluded))
        self.p.write(page + hook_code.CODE_OFFSET, hook_code.CODE)
        self.p.write(page, MAGIC)

        def relative(site: int, target: int) -> bytes:
            return struct.pack("<i", target - (site + 5))

        frame, chest = self.base + FRAME_CALL, self.base + CHEST_SITE
        self.p.suspend()
        try:
            self.p.write_code(chest, b"\xe9" + relative(chest, page + hook_code.HOOK_CHEST) + b"\x90\x90")
            spawn, gem, gain = self.base + SPAWN_SITE, self.base + GEM_SITE, self.base + GAIN_CALL
            self.p.write_code(spawn, b"\xe8" + relative(spawn, page + hook_code.HOOK_SPAWN) + b"\x90")
            self.p.write_code(gem, b"\xe9" + relative(gem, page + hook_code.HOOK_GEM) + b"\x90")
            self.p.write_code(gain, b"\xe8" + relative(gain, page + hook_code.HOOK_GAIN))
            for site in STAIRS_CALLS:
                site += self.base
                self.p.write_code(site, b"\xe8" + relative(site, page + hook_code.HOOK_STAIRS))
            self.p.write_code(frame, b"\xe8" + relative(frame, page + hook_code.HOOK_FRAME))
        finally:
            self.p.resume()
        return page

    # Mailbox

    def get(self, field: str, index: int = 0) -> int:
        return self.i32(self.page + hook_code.FIELDS[field] + 4 * index)

    def set(self, field: str, value: int, index: int = 0) -> None:
        self.p.write(self.page + hook_code.FIELDS[field] + 4 * index, struct.pack("<I", value))

    def set_token(self, token: bytes) -> None:
        """Choose which seed the hooks belong to. Saves without this token are left alone."""
        address = self.page + hook_code.FIELDS["token"]
        if self.p.read(address, 16) == token:
            return
        for field in ("pending", "match", "bind", "maxfloor", "boss", "blocked", "floorlimit", "leaving", "suppress"):
            self.set(field, 0)
        for section in range(len(SECTIONS)):
            for field in ("chests", "consumed", "cap", "crystals", "cconsumed", "ccap"):
                self.set(field, 0, section)
        self.p.write(address, token)

    def give(self, index: int, game_id: int = 0, gold: int = 0, crystal: int | None = None) -> None:
        """Ask the game to add item number `index`. It refuses if the save has already received that many."""
        self.set("rindex", index)
        self.set("rid", game_id)
        self.set("rgold", gold)
        self.set("rgem", 0 if crystal is None else crystal + 1)
        self.set("pending", 1)

    def in_save(self) -> bool:
        """A map is loaded and running, with a living hero."""
        state = self.ptr(self.base + ADDRESSES["mapstate"])
        return bool(state) and self.p.read(state + 0x354, 1) != b"\0" and self.p.read(state + 0x180, 1) == b"\0" \
            and self.ptr(state + 0x58) != 0 and self.value("hp") > 0

    def is_fresh_story_save(self) -> bool:
        return self.value("gamemode") == 0 and self.value("ngplus") == 0 and self.value("deepest") == 0 \
            and self.value("level") == 1
