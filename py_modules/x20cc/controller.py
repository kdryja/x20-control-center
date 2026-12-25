"""Controller type (InputPlumber target device), per game, and recovery when it dies.

InputPlumber presents the X20's controls as a virtual controller, by default an Xbox Elite. This
module switches that type over D-Bus. InputPlumber's Xbox targets can also stop for good when a game
that uses them directly exits (ShadowBlip/InputPlumber#859): the target stays listed, its D-Bus object
is gone and nothing reaches Steam until InputPlumber restarts. The recovery, a new target attached on
the dead one's path with a restart as fallback, follows Decky-Ally-Companion (bassobr, MIT).
"""
import asyncio
import glob
import json
import os
import re
import time

from .common import cmd, read

BUS = "org.shadowblip.InputPlumber"
ROOT = "/org/shadowblip/InputPlumber"
COMPOSITE = "org.shadowblip.Input.CompositeDevice"
TARGET = "org.shadowblip.Input.Target"
MANAGER = "org.shadowblip.InputManager"
EXTRA = ["mouse", "keyboard"]
DEFAULT = "xbox-elite"
MODES = {
    "xbox-elite": "Xbox Elite",
    "xbox-series": "Xbox Series",
    "ds5-edge": "DualSense Edge",
    "ds5": "DualSense",
    "deck-uhid": "Steam Deck",
    "hori-steam": "Hori Steam",
}
DEFAULTS = {"mode": DEFAULT, "games": {}}
RESTART_WINDOW = 900
MAX_RESTARTS = 3


def wanted_targets(mode):
    # The Deck controller brings its own mouse and keyboard handling in Steam.
    return [mode] if mode == "deck-uhid" else [mode, *EXTRA]


def mode_for(cfg, game_id):
    """(mode, whether the game has its own)."""
    own = cfg["games"].get(game_id)
    if own in MODES:
        return own, True
    return (cfg["mode"] if cfg["mode"] in MODES else DEFAULT), False


def import_deckyplumber(path):
    """DeckyPlumber's per-game types that differ from its default. {} when there is nothing."""
    try:
        with open(path) as f:
            src = json.load(f)
    except (OSError, ValueError):
        return {}
    profiles = src.get("controllerProfiles") or {}
    out = {"games": {}}
    base = (profiles.get("default") or {}).get("mode")
    if base in MODES:
        out["mode"] = base
    if src.get("perGameProfilesEnabled"):
        for game, profile in profiles.items():
            mode = (profile or {}).get("mode")
            if game != "default" and mode in MODES:
                out["games"][game] = mode
    return out


async def _prop(path, iface, name):
    rc, out = await cmd("busctl", "--json=short", "get-property", BUS, path, iface, name, timeout=5)
    if rc != 0:
        return None
    try:
        return json.loads(out)["data"]
    except (ValueError, KeyError, TypeError):
        return None


async def _call(path, iface, method, *args):
    rc, out = await cmd("busctl", "--json=short", "call", BUS, path, iface, method, *args, timeout=15)
    if rc != 0:
        raise RuntimeError(f"{method}: {out[-200:]}")
    try:
        data = json.loads(out)["data"] if out else []
    except (ValueError, KeyError, TypeError):
        data = []
    return data[0] if data else None


async def _composite():
    """The built-in controller's device; never an external controller's."""
    rc, out = await cmd("busctl", "tree", BUS, "--list", timeout=5)
    if rc != 0:
        return None
    for path in re.findall(rf"^{ROOT}/CompositeDevice\d+$", out, re.M):
        name = str(await _prop(path, COMPOSITE, "Name") or "").lower()
        if "rog" in name and "ally" in name:
            return path
    return None


async def _targets(path):
    """({type: path} of targets that answer, [paths] listed but gone)."""
    live, dead = {}, []
    for target in await _prop(path, COMPOSITE, "TargetDevices") or []:
        kind = await _prop(target, TARGET, "DeviceType")
        if kind:
            live[kind] = target
        else:
            dead.append(target)
    return live, dead


def virtual_pads():
    """Changes when a virtual input device comes or goes; cheap enough to look at every 2 s."""
    return frozenset(os.path.basename(p) for p in glob.glob("/sys/devices/virtual/input/input*"))


class Controller:
    def __init__(self, log, plugin_dir):
        self.log = log
        self.lock = asyncio.Lock()
        self.deckyplumber = os.path.join(os.path.dirname(plugin_dir), "DeckyPlumber")
        self.restarts = []
        self.current = None     # gamepad type InputPlumber had at the last check
        self.message = None
        self.pads = virtual_pads()

    def blocked(self):
        return os.path.isdir(self.deckyplumber)

    async def sync(self, mode, why):
        """Bring InputPlumber in line. Returns True when it had to be restarted."""
        if self.blocked():
            return False
        async with self.lock:
            path = await _composite()
            if not path:
                self.current = None
                self.message = "Built-in controls not found"
                return False
            live, dead = await _targets(path)
            if dead:
                await asyncio.sleep(1)      # a switch in progress looks the same for a moment
                live, dead = await _targets(path)
            wanted = wanted_targets(mode)
            if dead:
                self.log.warning(f"controller ({why}): {dead} stopped, still there: {sorted(live)}")
                if not await self._replace(path, dead, live, wanted):
                    return await self._restart_limited(mode)
                live, dead = await _targets(path)
            if set(live) != set(wanted):
                before = sorted(live)
                try:
                    await self._switch(path, live, wanted)
                except RuntimeError as e:
                    self.message = "Couldn't switch"
                    self.log.error(f"couldn't switch the controller: {e}")
                    return False
                live, dead = await _targets(path)
                self.log.info(f"controller ({why}): {before} -> {sorted(live)}")
            self.current = next((k for k in live if k not in EXTRA), None)
            self.message = None if self.current == mode else "Didn't switch. Try Reconnect."
            return False

    @staticmethod
    async def _set(path, targets):
        await _call(path, COMPOSITE, "SetTargetDevices", "as", str(len(targets)), *targets)

    async def _switch(self, path, live, wanted):
        """Stop the old gamepad before starting the new one, so the new one gets the same path number
        and a later replacement can find it."""
        old = [p for k, p in live.items() if k not in wanted and k not in EXTRA]
        if old and EXTRA:
            await self._set(path, EXTRA)
            for _ in range(20):
                if not any([await _prop(p, TARGET, "DeviceType") for p in old]):
                    break
                await asyncio.sleep(0.1)
            await asyncio.sleep(0.2)
        await self._set(path, wanted)
        await asyncio.sleep(0.5)

    async def _replace(self, path, dead, live, wanted):
        missing = [t for t in wanted if t not in live]
        if len(dead) != 1 or len(missing) != 1:
            return False
        manager = f"{ROOT}/Manager"
        try:
            new = str(await _call(manager, MANAGER, "CreateTargetDevice", "s", missing[0]))
            if new != dead[0]:
                await _call(manager, MANAGER, "StopTargetDevice", "s", new)
                return False
            await _call(manager, MANAGER, "AttachTargetDevice", "ss", new, path)
        except RuntimeError as e:
            self.log.warning(f"controller: replacing {dead[0]} failed: {e}")
            return False
        now, gone = await _targets(path)
        if gone or missing[0] not in now:
            return False
        self.log.info(f"controller: replaced the stopped {missing[0]}")
        return True

    async def _restart_limited(self, mode):
        now = time.monotonic()
        self.restarts = [t for t in self.restarts if now - t < RESTART_WINDOW]
        if len(self.restarts) >= MAX_RESTARTS:
            self.message = "Keeps stopping. Try another type."
            self.log.error("controller: too many restarts, giving up for now")
            return False
        self.restarts.append(now)
        return await self._restart(mode)

    async def _restart(self, mode):
        rc, out = await cmd("systemctl", "restart", "inputplumber", timeout=30)
        self.log.info(f"InputPlumber restarted: rc={rc} {out[-200:]}")
        if rc != 0:
            self.message = "InputPlumber didn't restart"
            return False
        for _ in range(20):
            await asyncio.sleep(0.5)
            path = await _composite()
            if path and DEFAULT in (await _targets(path))[0]:
                break
        else:
            self.message = "Didn't come back after a restart"
            return True
        if mode != DEFAULT:
            live, _ = await _targets(path)
            try:
                await self._switch(path, live, wanted_targets(mode))
            except RuntimeError as e:
                self.message = "Couldn't switch"
                self.log.error(f"couldn't switch the controller: {e}")
                return True
        self.current, self.message = mode, None
        return True

    async def reconnect(self, mode):
        """The panel's button: always restarts InputPlumber."""
        async with self.lock:
            self.restarts = []
            return await self._restart(DEFAULT if self.blocked() else mode)

    def pad_went_away(self):
        """True when a virtual input device disappeared since the last look."""
        now = virtual_pads()
        gone = self.pads - now
        self.pads = now
        return bool(gone)
