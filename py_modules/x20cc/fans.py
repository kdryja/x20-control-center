"""Fans: un-stick them after sleep, and an optional custom curve.

After a sleep the X20's EC can resume from a stale automatic fan duty and leave both fans loud on a
cool chip. The OGC kernel works around it by pinning a curve across suspend, but only for board
RC73XA (asus-wmi, asus_fan_curves_suspend_pin). Loading any custom curve makes the EC work out the
duty again, so after a wake this module loads one for a few seconds and hands the fans straight back
to the firmware. The idea comes from Ally Fix (lonsdaleite) and Decky-Ally-Companion (bassobr), both
MIT. They keep the factory curve pinned; that isn't done here, because the table the X20 reports is
unusable as a curve (every GPU temperature is 0, the CPU's top four are 255).

pwmN_enable: 1 = use the custom curve, 2 = firmware automatic, 3 = automatic and reload the factory
table. Writing 2 goes through the thermal policy, which clears the EC's manual flag (DSDT: FMAE = 0).
A platform profile change also drops a custom curve, so the 2-second watch puts it back.
"""
import asyncio

from .common import clamp, hwmon, read, read_int, write

FANS = ("pwm1", "pwm2")
TEMPS = (35, 45, 55, 65, 75, 85, 92, 100)
KICK_CURVE = (10, 15, 22, 32, 45, 65, 85, 100)     # %, only loaded for KICK_SECONDS
KICK_SECONDS = 4
CURVE_TEMPS = (45, 55, 65, 75, 85)                 # the five points the panel offers
CURVE_FLOOR = (0, 3, 15, 35, 60)                   # % the panel can't go below
# Measured on the X20 (CPU fan): 0% off, 1-6% 3000 rpm, 10% 3300, 15% 3500, 25% 3900, 40% 4400, 60% 5250,
# 85% 6150. Automatic idles at 2900-3000, so that is what the default starts from.
CURVE_DEFAULT = (3, 8, 20, 40, 65)
STUCK_RPM = 4800          # 3000-3400 rpm is what a quiet, idle X20 shows
STUCK_BELOW_C = 55
STUCK_TICKS = 10          # 2 s each: long enough for a normal spin-down after a game
MAX_KICKS = 3             # per wake
DEFAULTS = {"fix": True, "custom": False, "curve": list(CURVE_DEFAULT)}


def clean_curve(curve):
    """Five percentages that never fall with temperature and respect the floor."""
    out = []
    for i, floor in enumerate(CURVE_FLOOR):
        try:
            value = clamp(curve[i], floor, 100)
        except (IndexError, TypeError, ValueError):
            value = CURVE_DEFAULT[i]
        out.append(max(value, out[-1] if out else 0))
    return out


def full_curve(curve):
    """The panel's five points as the EC's eight; the ends aren't adjustable."""
    c = clean_curve(curve)
    return (min(c[0], 10), *c, max(c[-1], 85), 100)


class Fans:
    def __init__(self, log):
        self.log = log
        self.lock = asyncio.Lock()
        self.stuck_ticks = 0
        self.kicks = 0
        self.last = None

    def available(self):
        return hwmon("asus_custom_fan_curve") is not None

    def readings(self):
        fan = hwmon("asus")
        cpu = hwmon("k10temp")
        temp = read_int(f"{cpu}/temp1_input", -1) if cpu else -1
        return {
            "rpm": [read_int(f"{fan}/fan1_input", -1), read_int(f"{fan}/fan2_input", -1)] if fan else [],
            "temp": round(temp / 1000) if temp >= 0 else None,
        }

    def tables(self):
        """What the kernel holds for both fans, for diagnosis."""
        d = hwmon("asus_custom_fan_curve")
        if not d:
            return {}
        return {fan: {"enable": read_int(f"{d}/{fan}_enable", -1),
                      "temps": [read_int(f"{d}/{fan}_auto_point{i}_temp", -1) for i in range(1, 9)],
                      "pwm": [read_int(f"{d}/{fan}_auto_point{i}_pwm", -1) for i in range(1, 9)]}
                for fan in FANS}

    @staticmethod
    def _load(d, percents):
        for fan in FANS:
            for i, (temp, pct) in enumerate(zip(TEMPS, percents), 1):
                write(f"{d}/{fan}_auto_point{i}_temp", temp)
                write(f"{d}/{fan}_auto_point{i}_pwm", min(255, -(-pct * 255 // 100)))
        for fan in FANS:
            write(f"{d}/{fan}_enable", 1)

    @staticmethod
    def _auto(d):
        for fan in FANS:
            write(f"{d}/{fan}_enable", 2)

    async def kick(self, why, cfg):
        """Make the EC work out the fan speed again. Always ends in the configured mode."""
        d = hwmon("asus_custom_fan_curve")
        if not d:
            return False
        async with self.lock:
            before = self.readings()
            if cfg["custom"]:
                self._load(d, full_curve(cfg["curve"]))
            else:
                try:
                    self._load(d, KICK_CURVE)
                    await asyncio.sleep(KICK_SECONDS)
                finally:
                    self._auto(d)
            self.stuck_ticks = 0
            self.last = why
            self.log.info(f"fans reset ({why}): was {before['rpm']} rpm at {before['temp']} C")
        return True

    async def apply(self, cfg):
        """After a change in the panel, or at start."""
        d = hwmon("asus_custom_fan_curve")
        if not d:
            return
        async with self.lock:
            if cfg["custom"]:
                self._load(d, full_curve(cfg["curve"]))
                self.log.info(f"fans: custom curve {full_curve(cfg['curve'])}")
            elif any(read(f"{d}/{fan}_enable") == "1" for fan in FANS):
                self._auto(d)
                self.log.info("fans: firmware automatic")

    def woke(self):
        self.kicks = 0
        self.stuck_ticks = 0

    async def tick(self, cfg):
        """Every 2 s. Returns True when the fans were handed back to the firmware."""
        d = hwmon("asus_custom_fan_curve")
        if not d or self.lock.locked():
            return False
        if cfg["custom"]:
            if any(read(f"{d}/{fan}_enable") != "1" for fan in FANS):
                await self.apply(cfg)
            return False
        if not cfg["fix"]:
            return False
        now = self.readings()
        stuck = now["rpm"] and max(now["rpm"]) > STUCK_RPM and now["temp"] is not None and now["temp"] < STUCK_BELOW_C
        self.stuck_ticks = self.stuck_ticks + 1 if stuck else 0
        if self.stuck_ticks < STUCK_TICKS or self.kicks >= MAX_KICKS:
            return False
        self.kicks += 1
        return await self.kick(f"loud on a cool chip, try {self.kicks}", cfg)
