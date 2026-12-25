"""Smaller hardware switches: vibration, CPU boost, asus-armoury toggles, battery health, BIOS check."""
import fcntl
import glob
import json
import os
import struct
import time

from .common import clamp, cmd, read, read_int, write

ARMOURY = "/sys/class/firmware-attributes/asus-armoury/attributes"
BOOST = "/sys/devices/system/cpu/cpufreq/boost"
BAT = "/sys/class/power_supply/BAT1"
DMI_BIOS = "/sys/class/dmi/id/bios_version"
BIOS_API = "https://rog.asus.com/support/webapi/product/GetPDBIOS?website=global&model=RC74XA&cpu=RC74XA&osid=52"
FIRMWARE_TOGGLES = ("mcu_powersave", "boot_sound")
HISTORY_MAX = 400
BOOST_CHOICES = ("on", "battery", "off")    # always on, off on battery only, always off
CAP_STEP_KHZ = 10000

EVIOCGNAME_256 = 0x81004506
EVIOCSFF = 0x40304580
EVIOCRMFF = 0x40044581
EV_FF, FF_RUMBLE = 0x15, 0x50


# ---------- vibration ----------

def vibration_reports(cfg):
    """(kind, bytes) for main._send: a 0-100 gain per grip motor (firmware default 100). Armoury Crate's
    "Enhanced Vibration" (5a d1 1f 01 <0|1> on the Xbox Ally X) made no difference by feel on the X20,
    and a user on ASUS's forum reports that Armoury Crate doesn't offer it there either."""
    out = []
    if cfg.get("strength") is not None:
        level = clamp(cfg["strength"], 0, 100)
        out.append((0x5A, 0xD1, 0x06, 0x02, level, level))
    return out


def rumble_test(seconds=0.6):
    """A short rumble through InputPlumber's virtual controller, the way a game sends it."""
    for path in glob.glob("/sys/devices/virtual/input/input*/event*"):
        node = "/dev/input/" + os.path.basename(path)
        name = read(f"{os.path.dirname(path)}/name", "") or ""
        caps = int((read(f"{os.path.dirname(path)}/capabilities/ff", "0") or "0").split()[0], 16)
        # Steam's own virtual pads are called "Microsoft X-Box 360 pad N".
        if not caps or "360 pad" in name:
            continue
        fd = os.open(node, os.O_RDWR)
        try:
            effect = bytearray(struct.pack("<HhHHHHHxxHH28x", FF_RUMBLE, -1, 0, 0, 0,
                                           int(seconds * 1000), 0, 0xC000, 0xC000))
            fcntl.ioctl(fd, EVIOCSFF, effect)
            ident = struct.unpack_from("<h", effect, 2)[0]
            os.write(fd, struct.pack("<qqHHi", 0, 0, EV_FF, ident, 1))
            time.sleep(seconds)
            os.write(fd, struct.pack("<qqHHi", 0, 0, EV_FF, ident, 0))
            fcntl.ioctl(fd, EVIOCRMFF, ident)
        finally:
            os.close(fd)
        return name
    return None


# ---------- CPU boost ----------

def boost_wanted(choice, source):
    return not (choice == "off" or (choice == "battery" and source == "battery"))


def set_boost(on):
    """Turning boost on also lifts the frequency caps that boost=0 left behind (seen on the Xbox Ally X,
    same APU): scaling_max_freq, and the ACPI processor cooling limits."""
    write(BOOST, 1 if on else 0)
    policies = glob.glob("/sys/devices/system/cpu/cpufreq/policy*")
    if on:
        for p in policies:
            top = read(f"{p}/cpuinfo_max_freq")
            if top:
                write(f"{p}/scaling_max_freq", top)
        for c in glob.glob("/sys/class/thermal/cooling_device*"):
            if read(f"{c}/type") == "Processor":
                state = read(f"{c}/cur_state")
                if state is not None:
                    write(f"{c}/cur_state", state)
    else:
        resend_cap()


def resend_cap():
    """The firmware can drop the no-boost frequency cap when the charger changes; writing it again
    (one step lower, then back) sends it to the CPU once more."""
    saved = []
    for p in glob.glob("/sys/devices/system/cpu/cpufreq/policy*"):
        top = read_int(f"{p}/scaling_max_freq", 0)
        if top > CAP_STEP_KHZ:
            saved.append((f"{p}/scaling_max_freq", top))
    try:
        for path, top in saved:
            write(path, top - CAP_STEP_KHZ)
        time.sleep(0.2)
    finally:
        for path, top in saved:
            write(path, top)


# ---------- asus-armoury toggles ----------

def firmware_toggles():
    out = {}
    for name in FIRMWARE_TOGGLES:
        value = read(f"{ARMOURY}/{name}/current_value")
        out[name] = None if value not in ("0", "1") else value == "1"
    return out


def set_firmware_toggle(name, on):
    if name not in FIRMWARE_TOGGLES:
        raise ValueError(name)
    write(f"{ARMOURY}/{name}/current_value", 1 if on else 0)


# ---------- battery health ----------

def battery_health():
    full, design = read_int(f"{BAT}/charge_full"), read_int(f"{BAT}/charge_full_design")
    return round(100 * full / design, 1) if full > 0 and design > 0 else None


def add_health(history, day, health):
    """History with today's sample, or None when there's nothing to add."""
    if health is None or (history and history[-1][0] == day):
        return None
    return (list(history) + [[day, health]])[-HISTORY_MAX:]


def battery_full():
    return read(f"{BAT}/status") == "Full" or read_int(f"{BAT}/capacity") >= 100


# ---------- BIOS ----------

def newest_bios(data):
    """Highest version in ASUS's reply, as {"version", "date"}, or None."""
    best = None
    for group in ((data.get("Result") or {}).get("Obj") or []):
        if not str(group.get("Name", "")).startswith("BIOS"):
            continue
        for f in group.get("Files") or []:
            version = str(f.get("Version", ""))
            if version.isdigit() and (best is None or int(version) > int(best["version"])):
                best = {"version": version, "date": f.get("ReleaseDate", "")}
    return best


def installed_bios():
    return (read(DMI_BIOS, "") or "").rsplit(".", 1)[-1]


async def check_bios():
    """One request to ASUS's support site, only when the button is pressed."""
    rc, out = await cmd("curl", "-fsS", "--max-time", "15", "-A", "Mozilla/5.0", BIOS_API, timeout=20)
    if rc != 0:
        return {"error": "Couldn't reach ASUS"}
    try:
        newest = newest_bios(json.loads(out))
    except ValueError:
        newest = None
    return newest or {"error": "No BIOS list from ASUS"}
