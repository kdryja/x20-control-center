"""X20 Control Center: charge limit, Travel Mode, per-game TDP and the lights of the ROG Xbox
Ally X20 (board RC74XA). Called X20 Power up to 0.2.x.

Findings on BIOS RC74XA.303 (2026-11-21), judged by charging behaviour:

* Charge limit (WMI 0x00120057). The standard charge_control_end_threshold
  write never reaches the EC. A limit takes effect only when the value is
  written first with bit 7 set and then as a plain value. The EC ignores the
  number and holds at 80%. 0x64 (100) removes the limit.
* Travel Mode (Armoury Crate's 65 W charging cap) is WMI 0x00090034: DEVS writes
  EC bit TRED (1/0), DSTS reads TRSA. Found by diffing Windows reads with Travel
  Mode on/off/on. The EC keeps it across reboots.
* TDP goes through asus-armoury (ppt_pl1_spl / ppt_pl2_sppt / ppt_pl3_fppt), the
  same way SimpleDeckyTDP does it: all three get the chosen value, clamped to
  each attribute's firmware range. Platform profile follows the TDP
  (quiet < 13 W, balanced < 20 W, performance otherwise).
* Stick rings use the controller's own Aura static effect, like Armoury Crate, g-helper and hhd:
  feature 5a b3 00 00 R G B 00 00 (zone 0 = all, effect 0 = static, colour already scaled by
  brightness), then 5a b5 (set), plus 5a b4 (apply) at start and after a wake. Not hid-asus-ally's
  LED device: it sends a per-zone report (5a d1 08 0c ...) that on the X20 lights only the left
  ring (the "Solid dropout" in ally-x20-steamos's patches/kernel/README-hid.md).
* Xbox button light (green only). The reports were captured from Armoury Crate 3.1.5 on an X20
  (BIOS RC74XA.303) by the ally-x20-steamos project (docs/xbox-led-capture.md there), sent to the
  controller interface (0b05:1b4c) whose report descriptor declares report ID 0x5a:
    LED power mask   feature  5a d1 09 01 <mask>   boot 0x01, awake 0x02, sleep 0x04,
                                                   shutdown 0x08, Xbox button 0x10
    breathing        feature  5a d1 21 02 <0|1> 08
    level 0-3        output   5d d1 20 01 <level>
  hid-asus-ally writes the mask at probe (boot | awake | shutdown, plus sleep when its
  sleep_animation attribute is on) without the Xbox bit, and the controller comes back from sleep
  with the light dark. So the plugin re-sends the lights at start, after every wake and whenever
  the controller is probed again. These reports are volatile; nothing goes to the MCU's flash.
* Lights while asleep is the mask's sleep bit (0x04), Armoury Crate's lighting "Sleep" option
  ("available when the computer is plugged in"): the lights pulse while the X20 sleeps on the
  charger. hid-asus-ally keeps its own copy as the sleep_animation attribute and writes it at
  probe, so the plugin keeps that attribute in sync too.
  The power-mask write also blanks the stick rings (Armoury Crate re-sends the ring colour after
  every on/off), so the rings are always sent after it, and a ring change doesn't touch the mask.
  b4 (apply) may be a flash write, so a ring change from the panel sends only b3 and b5, plus b4
  when the effect changes (needed for the new effect to take).
* Ring effects use the same report: 5a b3 00 <effect> R G B <speed> <direction>, effect 0 static,
  1 breathe, 2 colour cycle, 3 rainbow, 0x0a strobe; speed e1/eb/f5 (slow/medium/fast); direction
  1 forward, 0 reverse (ally-x20-steamos patch 0011, from kndclark/ally_module and g-helper).
  Animated effects are dimmed with the 0-3 hardware level, feature 5d ba c5 c4 <level>, sent only
  when it changes (the MCU may store it). The static colour is scaled in software at level 3.
* Home VPN (0.6.0): switches a NetworkManager WireGuard connection set up outside the plugin
  ("Home VPN" by default, settings key vpn.connection) with nmcli. Optional settings: vpn.stream_host
  ("address:port" of a Sunshine/Vibepollo/Apollo host reachable over the VPN; the panel then shows
  whether it answers) and vpn.home_gateways (router MACs, saved with the panel's "Set this network as
  home" button; the panel then says the VPN isn't needed there). Nothing runs in the background: the
  checks only happen while the panel is open and the VPN is on.
"""
import asyncio
import colorsys
import fcntl
import glob
import json
import os
import shutil
import socket
import struct
import time

import decky

DBG = "/sys/kernel/debug/asus-nb-wmi"
CHARGE_DEV = 0x00120057
LIMIT_ON = (0xD0, 0x50)   # 0x80|80, then plain 80
LIMIT_OFF = (0x64,)       # 100 = no limit
TRAVEL_DEV = 0x00090034
BAT = "/sys/class/power_supply/BAT1"
AC_ONLINE = "/sys/class/power_supply/ACAD/online"
ARMOURY = "/sys/class/firmware-attributes/asus-armoury/attributes"
SPL, SPPT, FPPT = "ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt"
FALLBACK_RANGES = {SPL: (7, 35), SPPT: (13, 45), FPPT: (19, 55)}   # RC74XA.303
PLATFORM_PROFILE = "/sys/firmware/acpi/platform_profile"
BATTERY_DEFAULT_TDP = 15
SETTINGS = os.path.join(os.environ.get("DECKY_PLUGIN_SETTINGS_DIR", "/tmp/x20-control-center"), "settings.json")
OLD_SETTINGS = os.path.join(os.path.dirname(os.path.dirname(SETTINGS)), "x20-power", "settings.json")
HUESYNC_CONFIG = os.path.join(os.path.dirname(os.path.dirname(SETTINGS)), "HueSync", "config.json")

LEDS = "/sys/class/leds/ally:rgb:joystick_rings"
PAD_HID_ID = "HID_ID=0003:00000B05:00001B4C"
LED_MASK_DRIVER = 0x0B       # boot | awake | shutdown, what hid-asus-ally writes at probe
LED_MASK_SLEEP = 0x04
LED_MASK_XBOX = 0x10
HIDIOCSFEATURE_64 = (3 << 30) | (64 << 16) | (ord("H") << 8) | 0x06
RING_DEFAULTS = {"enabled": False, "hue": 200, "saturation": 100, "brightness": 67,
                 "effect": "static", "speed": "medium", "reverse": False}
RING_EFFECTS = {"static": 0x00, "breathe": 0x01, "cycle": 0x02, "rainbow": 0x03, "strobe": 0x0A}
RING_SPEEDS = {"slow": 0xE1, "medium": 0xEB, "fast": 0xF5}
_ring_sent = {"level": None, "effect": None}   # what the controller last got; None = resend
XBOX_DEFAULTS = {"enabled": False, "level": 3, "breathe": False}
POWER_DEFAULTS = {"sleep": False}
WAKE_SETTLE = 3   # seconds between a wake (or a new controller) and re-sending the lights

VPN_DEFAULTS = {"connection": "Home VPN", "stream_host": "", "home_gateways": []}
VPN_PROBE_EVERY = 15   # seconds between reachability checks while the panel is open
_vpn = {"conn": None, "iface": None, "checked_at": 0, "probe": None, "probe_at": 0, "message": None}

_wmi_lock = asyncio.Lock()        # debugfs dev_id/ctrl_param are shared state
_settings_lock = asyncio.Lock()   # load-modify-save of settings.json
_tdp_lock = asyncio.Lock()
_light_lock = asyncio.Lock()


# ---------- small helpers ----------

def _read(path, default=None):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return default


def _write(path, value):
    with open(path, "w") as f:
        f.write(f"{value}\n")


def _int(path, default=0):
    try:
        return int(_read(path, str(default)))
    except (TypeError, ValueError):
        return default


def _load():
    try:
        with open(SETTINGS) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save(settings):
    os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
    tmp = SETTINGS + ".tmp"
    with open(tmp, "w") as f:
        json.dump(settings, f, indent=1, sort_keys=True)
    os.replace(tmp, SETTINGS)


async def _modify(change):
    async with _settings_lock:
        settings = _load()
        change(settings)
        _save(settings)
        return settings


# ---------- asus-nb-wmi debugfs ----------

def _devs(dev_id, value):
    _write(f"{DBG}/dev_id", f"0x{dev_id:08x}")
    _write(f"{DBG}/ctrl_param", f"0x{value:x}")
    return _read(f"{DBG}/devs", "")


def _dsts(dev_id):
    """Return the DSTS value, or None when the read fails."""
    try:
        _write(f"{DBG}/dev_id", f"0x{dev_id:08x}")
        text = _read(f"{DBG}/dsts", "")   # e.g. "DSTS(0x90034) = 0x10001"
        return int(text.rsplit("=", 1)[1].strip(), 16)
    except (OSError, ValueError, IndexError):
        return None


def _travel_mode():
    value = _dsts(TRAVEL_DEV)
    if value is None or not value & 0x10000:   # bit 16 = "device present"
        return None
    return bool(value & 1)


# ---------- power readings ----------

def _charger_watts():
    watts = None
    for port in glob.glob("/sys/class/power_supply/ucsi-source-psy-*"):
        if _read(f"{port}/online") != "1":
            continue
        v = _int(f"{port}/voltage_now")
        i = _int(f"{port}/current_now")
        watts = max(watts or 0, round(v * i / 1e12))
    return watts


def _apu_watts():
    for hwmon in glob.glob("/sys/class/hwmon/hwmon*"):
        if _read(f"{hwmon}/name") != "amdgpu":
            continue
        for name in ("power1_average", "power1_input"):
            value = _read(f"{hwmon}/{name}")
            if value and value.isdigit():
                return round(int(value) / 1e6, 1)
    return None


# ---------- TDP ----------

def _tdp_supported():
    return all(os.path.exists(f"{ARMOURY}/{a}/current_value") for a in (SPL, SPPT, FPPT))


def _range(attr):
    lo = _int(f"{ARMOURY}/{attr}/min_value", -1)
    hi = _int(f"{ARMOURY}/{attr}/max_value", -1)
    return (lo, hi) if 0 < lo <= hi else FALLBACK_RANGES[attr]


def _clamp(value, bounds):
    return max(bounds[0], min(bounds[1], value))


def _source():
    return "ac" if _read(AC_ONLINE) == "1" else "battery"


def _platform_profile_for(tdp):
    choices = (_read(f"{PLATFORM_PROFILE}_choices", "") or "").split()
    want = "quiet" if tdp < 13 else "balanced" if tdp < 20 else "performance"
    return want if want in choices else None


def _tdp_for(settings, game_id, source):
    """Returns (watts, game_has_own_value)."""
    profiles = settings.get("tdp_profiles", {})
    own = profiles.get(game_id, {}).get(source)
    if isinstance(own, int):
        return own, game_id != "default"
    default = profiles.get("default", {}).get(source)
    if isinstance(default, int):
        return default, False
    return (_range(SPL)[1] if source == "ac" else BATTERY_DEFAULT_TDP), False


def _import_simpledeckytdp(settings):
    """One-time import of SimpleDeckyTDP's per-game TDP values. Returns the count."""
    if settings.get("sdtdp_imported"):
        return 0
    settings["sdtdp_imported"] = True
    path = os.path.join(os.path.dirname(os.path.dirname(SETTINGS)), "SimpleDeckyTDP", "settings.json")
    try:
        with open(path) as f:
            src = json.load(f)
    except (OSError, ValueError):
        return 0
    # With maxTdpOnAcPower on, SimpleDeckyTDP forced max TDP on AC, so its stored AC values were not in effect.
    import_ac = not (src.get("advanced") or {}).get("maxTdpOnAcPower")
    profiles = settings.setdefault("tdp_profiles", {})
    count = 0
    for key, profile in (src.get("tdpProfiles") or {}).items():
        tdp = (profile or {}).get("tdp")
        if not isinstance(tdp, (int, float)):
            continue
        source = "battery"
        if key.endswith("-ac-power"):
            if not import_ac:
                continue
            key, source = key[: -len("-ac-power")], "ac"
        profiles.setdefault(key, {}).setdefault(source, int(tdp))
        count += 1
    return count


# ---------- lights ----------

def _lights(settings):
    rings = {**RING_DEFAULTS, **(settings.get("rings") or {})}
    xbox = {**XBOX_DEFAULTS, **(settings.get("xbox_light") or {})}
    power = {**POWER_DEFAULTS, **(settings.get("led_power") or {})}
    return rings, xbox, power


def _clean_lights(change):
    """Validate a partial {"rings": {...}, "xbox_light": {...}} update from the panel."""
    def num(value, lo, hi):
        return max(lo, min(hi, int(value)))
    out = {}
    r = (change or {}).get("rings") or {}
    rings = {}
    if "enabled" in r:
        rings["enabled"] = bool(r["enabled"])
    if "hue" in r:
        rings["hue"] = num(r["hue"], 0, 359)
    if "saturation" in r:
        rings["saturation"] = num(r["saturation"], 0, 100)
    if "brightness" in r:
        rings["brightness"] = num(r["brightness"], 0, 100)
    if r.get("effect") in RING_EFFECTS:
        rings["effect"] = r["effect"]
    if r.get("speed") in RING_SPEEDS:
        rings["speed"] = r["speed"]
    if "reverse" in r:
        rings["reverse"] = bool(r["reverse"])
    if rings:
        out["rings"] = rings
    x = (change or {}).get("xbox_light") or {}
    xbox = {}
    if "enabled" in x:
        xbox["enabled"] = bool(x["enabled"])
    if "level" in x:
        xbox["level"] = num(x["level"], 0, 3)
    if "breathe" in x:
        xbox["breathe"] = bool(x["breathe"])
    if xbox:
        out["xbox_light"] = xbox
    pw = (change or {}).get("led_power") or {}
    if "sleep" in pw:
        out["led_power"] = {"sleep": bool(pw["sleep"])}
    return out


def _ring_rgb(rings):
    r, g, b = colorsys.hsv_to_rgb((rings["hue"] % 360) / 360, rings["saturation"] / 100, 1.0)
    return round(r * 255), round(g * 255), round(b * 255)


def _ring_level(brightness):
    """0-100 % to the MCU's 0-3 hardware level (for animated effects)."""
    return 0 if brightness <= 0 else 1 if brightness <= 33 else 2 if brightness <= 66 else 3


def _apply_rings(rings, apply=False):
    """Aura effect for both rings. apply=True (start, wake) resends everything including b4.
    Returns False when the controller is missing."""
    node = _pad_node()
    if not node:
        return False
    if apply:
        _ring_sent.update(level=None, effect=None)
    effect = RING_EFFECTS.get(rings["effect"], 0) if rings["enabled"] else 0
    r, g, b = _ring_rgb(rings)
    if effect == 0:
        scale = rings["brightness"] / 100 if rings["enabled"] else 0
        r, g, b = (round(c * scale) for c in (r, g, b))
        level, speed, direction = 3, 0x00, 0x00
    else:
        level = _ring_level(rings["brightness"])
        speed = RING_SPEEDS.get(rings["speed"], RING_SPEEDS["medium"])
        direction = 0x00 if rings["reverse"] else 0x01
    if level != _ring_sent["level"]:
        _send(node, "feature", 0x5D, 0xBA, 0xC5, 0xC4, level)
        _ring_sent["level"] = level
    _send(node, "feature", 0x5A, 0xB3, 0x00, effect, r, g, b, speed, direction)
    _send(node, "feature", 0x5A, 0xB5)
    if effect != _ring_sent["effect"]:
        _send(node, "feature", 0x5A, 0xB4)
        _ring_sent["effect"] = effect
    return True


def _pad_node():
    """/dev/hidrawN of the controller interface that takes report 0x5a, or None."""
    for d in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        if PAD_HID_ID not in (_read(f"{d}/device/uevent", "") or "").splitlines():
            continue
        try:
            with open(f"{d}/device/report_descriptor", "rb") as f:
                if b"\x85\x5a" in f.read():
                    return "/dev/" + os.path.basename(d)
        except OSError:
            continue
    return None


def _send(node, kind, *data):
    buf = bytearray(64)
    buf[: len(data)] = bytes(data)
    fd = os.open(node, os.O_RDWR)
    try:
        if kind == "feature":
            fcntl.ioctl(fd, HIDIOCSFEATURE_64, bytes(buf))
        else:
            os.write(fd, bytes(buf))
    finally:
        os.close(fd)


def _apply_xbox(xbox, power):
    """The LED power mask (Xbox button and lights-while-asleep bits) plus the button's level and
    breathing. Returns False when the controller's hidraw node is missing."""
    node = _pad_node()
    if not node:
        return False
    want_sleep = "1" if power["sleep"] else "0"
    current = _read(f"{LEDS}/sleep_animation")
    if current is not None and current != want_sleep:
        # The driver writes its own mask (without the Xbox bit) here; ours follows below.
        _write(f"{LEDS}/sleep_animation", want_sleep)
    mask = LED_MASK_DRIVER | (LED_MASK_SLEEP if power["sleep"] else 0)
    if xbox["enabled"]:
        mask |= LED_MASK_XBOX
    _send(node, "feature", 0x5A, 0xD1, 0x09, 0x01, mask)
    if xbox["enabled"]:
        _send(node, "feature", 0x5A, 0xD1, 0x21, 0x02, 1 if xbox["breathe"] else 0, 0x08)
        # A level write is what lights the button again after the controller resets.
        _send(node, "output", 0x5D, 0xD1, 0x20, 0x01, xbox["level"])
    return True


def _asleep_seconds():
    """Grows by the time spent suspended: CLOCK_MONOTONIC stops during sleep, CLOCK_BOOTTIME doesn't."""
    return time.clock_gettime(time.CLOCK_BOOTTIME) - time.clock_gettime(time.CLOCK_MONOTONIC)


def _pad_instance():
    """Changes whenever hid-asus-ally probes the controller again (new HID device instance)."""
    return os.path.realpath(LEDS) if os.path.isdir(LEDS) else None


def _import_huesync(settings):
    """One-time import of HueSync's default ring setting. Returns True when something was imported."""
    if settings.get("huesync_imported"):
        return False
    settings["huesync_imported"] = True
    try:
        with open(HUESYNC_CONFIG) as f:
            per_app = json.load(f)["huesync_config"]["perApp"]
        src = (per_app.get("0") if isinstance(per_app, dict) else per_app[0])["defaultSetting"]
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return False
    rings = settings.setdefault("rings", {})
    rings.setdefault("enabled", bool(src.get("ledEnabled")))
    for key, hi in (("hue", 359), ("saturation", 100), ("brightness", 100)):
        if isinstance(src.get(key), (int, float)):
            rings.setdefault(key, max(0, min(hi, int(src[key]))))
    return True


def _migrate_x20_power():
    """Copy X20 Power's settings (per-game TDP and the rest) on the first start under the new name."""
    if os.path.exists(SETTINGS) or not os.path.exists(OLD_SETTINGS):
        return False
    os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
    shutil.copy2(OLD_SETTINGS, SETTINGS)
    return True


# ---------- home VPN ----------

def _clean_env():
    # Decky's bundled Python sets LD_LIBRARY_PATH to its own libraries; system tools must not see them.
    env = dict(os.environ)
    orig = env.pop("LD_LIBRARY_PATH_ORIG", None)
    env.pop("LD_LIBRARY_PATH", None)
    if orig:
        env["LD_LIBRARY_PATH"] = orig
    return env


async def _cmd(*args, timeout=20):
    try:
        proc = await asyncio.create_subprocess_exec(*args, stdout=asyncio.subprocess.PIPE,
                                                    stderr=asyncio.subprocess.STDOUT, env=_clean_env())
    except OSError as e:
        return 127, str(e)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        return 124, f"{args[0]} timed out"
    return proc.returncode, out.decode(errors="replace").strip()


def _vpn_settings(settings):
    v = dict(VPN_DEFAULTS)
    v.update({k: settings.get("vpn", {}).get(k, v[k]) for k in VPN_DEFAULTS})
    return v


async def _vpn_connection(cfg):
    """(connection exists and is WireGuard, its interface name), cached for 30 s."""
    now = time.monotonic()
    if _vpn["conn"] != cfg["connection"] or now - _vpn["checked_at"] > 30:
        rc, out = await _cmd("nmcli", "-g", "connection.type,connection.interface-name",
                             "connection", "show", cfg["connection"], timeout=10)
        lines = out.splitlines() if rc == 0 else []
        ok = len(lines) >= 2 and lines[0] == "wireguard" and lines[1]
        _vpn.update(conn=cfg["connection"], iface=lines[1] if ok else None, checked_at=now)
    return _vpn["iface"]


def _default_gateway():
    """(gateway IP, its MAC) of the IPv4 default route, or (None, None)."""
    try:
        with open("/proc/net/route") as f:
            rows = [line.split() for line in f.readlines()[1:]]
        gw = next((socket.inet_ntoa(struct.pack("<L", int(r[2], 16))) for r in rows
                   if r[1] == "00000000" and int(r[2], 16)), None)
        if gw is None:
            return None, None
        with open("/proc/net/arp") as f:
            mac = next((r.split()[3].lower() for r in f.readlines()[1:] if r.split()[0] == gw), None)
        return gw, mac if mac and mac != "00:00:00:00:00:00" else None
    except (OSError, ValueError, IndexError):
        return None, None


def _parse_host(value):
    host, _, port = (value or "").strip().rpartition(":")
    try:
        return (host.strip("[]"), int(port)) if host else None
    except ValueError:
        return None


async def _tcp_answers(host, port, timeout=2.5):
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout)
        writer.close()
        return True
    except (OSError, asyncio.TimeoutError):
        return False


async def _handshake_age(iface):
    rc, out = await _cmd("wg", "show", iface, "latest-handshakes", timeout=5)
    stamps = [int(line.split()[1]) for line in out.splitlines() if rc == 0 and len(line.split()) == 2]
    stamps = [t for t in stamps if t]
    return int(time.time()) - max(stamps) if stamps else None


async def _vpn_check(iface, stream):
    """stream: the stream host answers (None when none is set); handshake: seconds since the
    tunnel's last handshake (None = never, or wg not installed). Contacting the stream host is
    what makes the tunnel handshake, so it goes first."""
    result = {"stream": await _tcp_answers(*stream) if stream else None, "handshake_s": None}
    result["handshake_s"] = await _handshake_age(iface)
    _vpn["probe"], _vpn["probe_at"] = result, time.monotonic()
    return result


def _vpn_probe(iface, stream):
    """The last check's result; starts a new check in the background when it's stale, so the
    panel's poll never waits on the network. None until the first check finishes."""
    task = _vpn.get("task")
    if (task is None or task.done()) and time.monotonic() - _vpn["probe_at"] > VPN_PROBE_EVERY:
        _vpn["task"] = asyncio.get_event_loop().create_task(_vpn_check(iface, stream))
    return _vpn["probe"]


async def _vpn_state(settings):
    cfg = _vpn_settings(settings)
    iface = await _vpn_connection(cfg)
    active = bool(iface) and os.path.isdir(f"/sys/class/net/{iface}")
    if not active:
        _vpn["probe"], _vpn["probe_at"] = None, 0
    gw, mac = _default_gateway()
    stream = _parse_host(cfg["stream_host"])
    return {
        "connection": cfg["connection"],
        "present": bool(iface),
        "active": active,
        "stream_host": cfg["stream_host"] if stream else "",
        "gateway_known": bool(mac),
        "at_home": bool(mac) and mac in cfg["home_gateways"],
        "probe": _vpn_probe(iface, stream) if active else None,
        "message": _vpn["message"],
    }


class Plugin:
    game_id = "default"
    game_name = ""
    applied = None
    ac_task = None
    light_task = None

    # ----- state for the panel -----

    async def get_state(self):
        settings = _load()
        async with _wmi_lock:
            travel = _travel_mode()
        source = _source()
        tdp, own = _tdp_for(settings, self.game_id, source)
        spl_lo, spl_hi = _range(SPL)
        rings, xbox, power = _lights(settings)
        return {
            "vpn": await _vpn_state(settings),
            "lights": {
                "rings": rings,
                "xbox_light": xbox,
                "led_power": power,
                "pad_present": _pad_node() is not None,
            },
            "charge_limit": settings.get("charge_limit"),
            "travel_mode": travel,
            "debugfs": os.path.isdir(DBG),
            "capacity": _read(f"{BAT}/capacity"),
            "status": _read(f"{BAT}/status"),
            "current_ma": _int(f"{BAT}/current_now") // 1000,
            "charger_w": _charger_watts(),
            "tdp": {
                "supported": _tdp_supported(),
                "game_id": self.game_id,
                "game_name": self.game_name,
                "source": source,
                "value": tdp,
                "own": own,
                "min": spl_lo,
                "max": spl_hi,
                "limits": {a: _int(f"{ARMOURY}/{a}/current_value") for a in (SPL, SPPT, FPPT)},
                "platform_profile": _read(PLATFORM_PROFILE),
                "apu_w": _apu_watts(),
            },
        }

    # ----- charge limit / Travel Mode -----

    async def set_charge_limit(self, enabled):
        enabled = bool(enabled)
        async with _wmi_lock:
            for value in (LIMIT_ON if enabled else LIMIT_OFF):
                result = _devs(CHARGE_DEV, value)
                decky.logger.info(f"DEVS 0x{CHARGE_DEV:08x} 0x{value:x}: {result}")
        await _modify(lambda s: s.__setitem__("charge_limit", enabled))
        return await self.get_state()

    async def set_travel_mode(self, enabled):
        value = 1 if enabled else 0
        async with _wmi_lock:
            result = _devs(TRAVEL_DEV, value)
            decky.logger.info(f"DEVS 0x{TRAVEL_DEV:08x} {value}: {result}")
        return await self.get_state()

    async def set_vpn(self, enabled):
        cfg = _vpn_settings(_load())
        action = "up" if enabled else "down"
        rc, out = await _cmd("nmcli", "connection", action, cfg["connection"], timeout=45)
        decky.logger.info(f"nmcli connection {action} {cfg['connection']}: rc={rc} {out[-300:]}")
        _vpn["checked_at"] = 0
        _vpn["message"] = None if rc == 0 else f"Couldn't turn the VPN {'on' if enabled else 'off'}: {out[-200:] or rc}"
        if rc == 0 and enabled:
            iface = await _vpn_connection(cfg)
            if iface:
                await _vpn_check(iface, _parse_host(cfg["stream_host"]))
        return await self.get_state()

    async def set_vpn_config(self, change):
        """change: any of connection, stream_host ("address:port" or ""), home_gateways (list of MACs)."""
        def apply(s):
            v = _vpn_settings(s)
            for k in VPN_DEFAULTS:
                if k in change:
                    v[k] = change[k]
            v["home_gateways"] = sorted({m.lower() for m in v["home_gateways"]})
            s["vpn"] = v
        await _modify(apply)
        _vpn.update(checked_at=0, probe=None, probe_at=0)
        return await self.get_state()

    async def set_home_network(self, is_home):
        """Add (or remove) the current network's router to the networks the panel calls home."""
        _, mac = _default_gateway()
        if not mac:
            _vpn["message"] = "Couldn't read this network's router address."
            return await self.get_state()
        gateways = set(_vpn_settings(_load())["home_gateways"])
        gateways = gateways | {mac} if is_home else gateways - {mac}
        return await self.set_vpn_config({"home_gateways": sorted(gateways)})

    async def reapply(self):
        settings = _load()
        if "charge_limit" in settings:
            decky.logger.info(f"re-applying charge_limit={settings['charge_limit']}")
            await self.set_charge_limit(settings["charge_limit"])
        return await self.get_state()

    # ----- TDP -----

    async def _apply_tdp(self, force=False):
        if not _tdp_supported():
            return
        source = _source()
        tdp, _ = _tdp_for(_load(), self.game_id, source)
        key = (tdp, source, self.game_id)
        if not force and key == self.applied:
            return
        async with _tdp_lock:
            values = {a: _clamp(tdp, _range(a)) for a in (SPL, SPPT, FPPT)}
            profile = _platform_profile_for(tdp)
            try:
                for attr in (FPPT, SPPT, SPL):
                    _write(f"{ARMOURY}/{attr}/current_value", values[attr])
                    await asyncio.sleep(0.1)
                if profile and _read(PLATFORM_PROFILE) != profile:
                    _write(PLATFORM_PROFILE, profile)
            except OSError as e:
                decky.logger.error(f"TDP {tdp} W failed: {e}")
                return
            self.applied = key
            decky.logger.info(
                f"TDP {tdp} W ({source}, game {self.game_id} {self.game_name!r}): "
                f"spl {values[SPL]} sppt {values[SPPT]} fppt {values[FPPT]}, profile {profile}")

    async def set_game(self, game_id, game_name=""):
        game_id = str(game_id or "default")
        if game_id != self.game_id:
            self.game_id, self.game_name = game_id, str(game_name or "")
            await self._apply_tdp()
        return await self.get_state()

    async def set_tdp(self, watts):
        watts = _clamp(int(watts), _range(SPL))
        game_id, source = self.game_id, _source()
        await _modify(lambda s: s.setdefault("tdp_profiles", {}).setdefault(game_id, {}).__setitem__(source, watts))
        await self._apply_tdp(force=True)
        return await self.get_state()

    # ----- lights -----

    async def _apply_lights(self, why, xbox_too=True):
        """Send the lights. xbox_too=False sends only the rings (a ring change from the panel)."""
        rings, xbox, power = _lights(_load())
        loop = asyncio.get_running_loop()
        got_pad = None
        async with _light_lock:
            try:
                if xbox_too:
                    # The mask write blanks the rings, so it goes first and the rings follow.
                    got_pad = await loop.run_in_executor(None, _apply_xbox, xbox, power)
                    await asyncio.sleep(0.1)
                got_rings = await loop.run_in_executor(None, _apply_rings, rings, xbox_too)
            except OSError as e:
                decky.logger.error(f"lights ({why}) failed: {e}")
                return
        ring_text = (f"{rings['effect']} rgb{_ring_rgb(rings)} at {rings['brightness']}%"
                     + (f" {rings['speed']}{' reverse' if rings['reverse'] else ''}" if rings["effect"] != "static" else "")
                     if rings["enabled"] else "off") \
            if got_rings else "controller missing"
        text = f"lights ({why}): rings {ring_text}"
        if xbox_too:
            xbox_text = (f"level {xbox['level']}{' breathing' if xbox['breathe'] else ''}" if xbox["enabled"] else "off") \
                if got_pad else "controller missing"
            text += f", Xbox button {xbox_text}, lit while asleep {'on' if power['sleep'] else 'off'}"
        decky.logger.info(text)

    def _schedule_lights(self, why, delay=WAKE_SETTLE):
        """Re-send the lights after the controller has settled; a newer request replaces a pending one."""
        if Plugin.light_task and not Plugin.light_task.done():
            Plugin.light_task.cancel()

        async def later():
            await asyncio.sleep(delay)
            await self._apply_lights(why)
        Plugin.light_task = asyncio.get_running_loop().create_task(later())

    async def set_lights(self, change):
        clean = _clean_lights(change)

        def merge(settings):
            for key, values in clean.items():
                settings.setdefault(key, {}).update(values)
        await _modify(merge)
        await self._apply_lights("panel", xbox_too="xbox_light" in clean or "led_power" in clean)
        return await self.get_state()

    async def resume(self):
        await self.reapply()
        await self._apply_tdp(force=True)
        self._schedule_lights("wake, from Steam")
        return await self.get_state()

    async def _watch(self):
        """Every 2 s: follow AC/battery for TDP, and re-send the lights after a wake or a new controller probe."""
        last = _source()
        asleep = _asleep_seconds()
        pad = _pad_instance()
        while True:
            await asyncio.sleep(2)
            try:
                current = _source()
                if current != last:
                    last = current
                    decky.logger.info(f"power source -> {current}")
                    await self._apply_tdp()
                now_asleep = _asleep_seconds()
                # The gap only grows while suspended, so any growth is a real sleep; 5 s missed short naps.
                if now_asleep - asleep > 1:
                    decky.logger.info(f"woke after {now_asleep - asleep:.0f} s asleep")
                    self._schedule_lights("wake")
                asleep = now_asleep
                now_pad = _pad_instance()
                if now_pad != pad:
                    pad = now_pad
                    if now_pad:
                        decky.logger.info("controller probed again")
                        self._schedule_lights("controller probed")
            except Exception as e:
                decky.logger.error(f"watch: {e}")

    # ----- lifecycle -----

    async def _main(self):
        try:
            if _migrate_x20_power():
                decky.logger.info(f"copied X20 Power settings from {OLD_SETTINGS}")
        except Exception as e:
            decky.logger.error(f"X20 Power settings copy failed: {e}")
        try:
            async with _settings_lock:
                settings = _load()
                if not settings.get("sdtdp_imported"):
                    count = _import_simpledeckytdp(settings)
                    _save(settings)
                    decky.logger.info(f"imported {count} SimpleDeckyTDP TDP values")
                if not settings.get("huesync_imported"):
                    if _import_huesync(settings):
                        decky.logger.info(f"imported HueSync ring setting: {settings.get('rings')}")
                    _save(settings)
        except Exception as e:
            decky.logger.error(f"settings import failed: {e}")
        for _ in range(30):
            if os.path.isdir(DBG):
                break
            await asyncio.sleep(1)
        try:
            await self.reapply()
        except Exception as e:   # keep the loader running if debugfs is missing
            decky.logger.error(f"re-apply at start failed: {e}")
        try:
            await self._apply_tdp(force=True)
        except Exception as e:
            decky.logger.error(f"TDP at start failed: {e}")
        try:
            await self._apply_lights("start")
        except Exception as e:
            decky.logger.error(f"lights at start failed: {e}")
        Plugin.ac_task = asyncio.get_event_loop().create_task(self._watch())

    async def _unload(self):
        for task in (Plugin.ac_task, Plugin.light_task):
            if task:
                task.cancel()
