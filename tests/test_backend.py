"""Backend tests against simulated hardware: python3 -m unittest discover -s tests"""
import asyncio
import json
import logging
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "py_modules")]
TMP = tempfile.mkdtemp()
os.environ["DECKY_PLUGIN_SETTINGS_DIR"] = os.path.join(TMP, "settings", "x20-control-center")
log = logging.getLogger("test")
log.addHandler(logging.NullHandler())
log.propagate = False
sys.modules["decky"] = types.SimpleNamespace(logger=log, DECKY_USER_HOME=TMP)

import main  # noqa: E402
from x20cc import controller, extras, fans, sound  # noqa: E402

run = asyncio.run


class FakeFans:
    """A hwmon pair that behaves like asus-wmi: writing a point disables the curve."""

    def __init__(self, rpm=3000, temp=30):
        self.dir = tempfile.mkdtemp()
        self.history = []
        for name in ("curve", "asus", "cpu"):
            os.mkdir(f"{self.dir}/{name}")
        for fan in fans.FANS:
            self.put(f"curve/{fan}_enable", 2)
        self.set(rpm, temp)

    def put(self, name, value):
        with open(f"{self.dir}/{name}", "w") as f:
            f.write(f"{value}\n")

    def set(self, rpm, temp):
        self.put("asus/fan1_input", rpm)
        self.put("asus/fan2_input", rpm)
        self.put("cpu/temp1_input", temp * 1000)

    def hwmon(self, name):
        return {"asus_custom_fan_curve": f"{self.dir}/curve", "asus": f"{self.dir}/asus",
                "k10temp": f"{self.dir}/cpu"}.get(name)

    def write(self, path, value):
        self.history.append((os.path.basename(path), value))
        with open(path, "w") as f:
            f.write(str(value))

    def enabled(self):
        return [fans.read(f"{self.dir}/curve/{fan}_enable") for fan in fans.FANS]


class Fans(unittest.TestCase):
    def setUp(self):
        self.hw = FakeFans()
        for p in (mock.patch.object(fans, "hwmon", self.hw.hwmon), mock.patch.object(fans, "write", self.hw.write),
                  mock.patch.object(fans, "KICK_SECONDS", 0.01)):
            p.start()
            self.addCleanup(p.stop)
        self.fans = fans.Fans(log)
        self.auto = {**fans.DEFAULTS}

    def test_kick_hands_back_to_firmware(self):
        self.assertTrue(run(self.fans.kick("t", self.auto)))
        self.assertIn(("pwm1_enable", 1), self.hw.history)
        self.assertEqual(self.hw.enabled(), ["2", "2"])

    def test_kick_hands_back_when_cancelled(self):
        async def go():
            with mock.patch.object(fans, "KICK_SECONDS", 30):
                task = asyncio.create_task(self.fans.kick("t", self.auto))
                await asyncio.sleep(0.05)
                self.assertEqual(self.hw.enabled(), ["1", "1"])
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        run(go())
        self.assertEqual(self.hw.enabled(), ["2", "2"])

    def test_kick_hands_back_when_a_write_fails(self):
        def failing(path, value):
            if path.endswith("pwm2_enable") and value == 1:
                raise OSError("no")
            self.hw.write(path, value)
        with mock.patch.object(fans, "write", failing), self.assertRaises(OSError):
            run(self.fans.kick("t", self.auto))
        self.assertEqual(self.hw.enabled(), ["2", "2"])

    def test_stuck_fans_are_reset_a_limited_number_of_times(self):
        self.hw.set(6500, 35)

        async def go():
            return [await self.fans.tick(self.auto) for _ in range(100)]
        self.assertEqual(sum(run(go())), fans.MAX_KICKS)

    def test_quiet_or_hot_fans_are_left_alone(self):
        async def go():
            for rpm, temp in ((3400, 30), (6500, 80)):
                self.hw.set(rpm, temp)
                for _ in range(30):
                    self.assertFalse(await self.fans.tick(self.auto))
        run(go())
        self.assertEqual(self.hw.history, [])

    def test_custom_curve_comes_back_after_a_profile_change(self):
        cfg = {**self.auto, "custom": True}
        run(self.fans.apply(cfg))
        self.hw.put("curve/pwm1_enable", 2)
        run(self.fans.tick(cfg))
        self.assertEqual(self.hw.enabled(), ["1", "1"])

    def test_curves_rise_and_keep_the_floor(self):
        for curve in ([0] * 5, [100, 0, 0, 0, 0], ["x", None], [], [5, 90, 10, 10, 10]):
            full = fans.full_curve(curve)
            self.assertEqual(len(full), 8)
            self.assertEqual(list(full), sorted(full), curve)
            self.assertGreaterEqual(full[5], 60)
            self.assertEqual(full[7], 100)


class FakePlumber:
    """InputPlumber's D-Bus side as far as controller.py uses it, issue 859 included."""

    def __init__(self):
        self.composite = f"{controller.ROOT}/CompositeDevice0"
        self.restarts = 0
        self.reset()

    def reset(self):
        self.live = {}
        self.listed = []
        self.pending = {}
        self.set(controller.wanted_targets(controller.DEFAULT))

    def path(self, kind):
        base = kind if kind in controller.EXTRA else "gamepad"
        n = 0
        while f"{controller.ROOT}/devices/target/{base}{n}" in (*self.live, *self.pending):
            n += 1
        return f"{controller.ROOT}/devices/target/{base}{n}"

    def set(self, kinds):
        keep = {p: k for p, k in self.live.items() if k in kinds}
        new = [k for k in kinds if k not in keep.values()]
        paths = {}
        for k in new:
            p = self.path(k)
            paths[p] = k
            self.live[p] = k
        self.live = {**keep, **paths}
        self.listed = list(self.live)

    def die(self):
        for p, k in list(self.live.items()):
            if k not in controller.EXTRA:
                del self.live[p]

    async def prop(self, path, iface, name):
        if name == "Name":
            return "ASUS ROG Xbox Ally X20"
        if name == "TargetDevices":
            return list(self.listed)
        return self.live.get(path)

    async def call(self, path, iface, method, *args):
        if method == "SetTargetDevices":
            if set(self.listed) - set(self.live):
                raise RuntimeError("device no longer exists")
            self.set(list(args[2:]))
        elif method == "CreateTargetDevice":
            p = self.path(args[1])
            self.pending[p] = args[1]
            return p
        elif method == "AttachTargetDevice":
            self.live[args[1]] = self.pending.pop(args[1])
            if args[1] not in self.listed:
                self.listed.append(args[1])
        elif method == "StopTargetDevice":
            self.pending.pop(args[1], None)

    async def cmd(self, *args, timeout=0):
        if args[0] == "systemctl":
            self.restarts += 1
            self.reset()
            return 0, ""
        return 0, f"/\n{self.composite}\n{controller.ROOT}/Manager"


class Controller(unittest.TestCase):
    def setUp(self):
        self.ip = FakePlumber()
        real_sleep = asyncio.sleep
        for p in (mock.patch.object(controller, "_prop", self.ip.prop), mock.patch.object(controller, "_call", self.ip.call),
                  mock.patch.object(controller, "cmd", self.ip.cmd),
                  mock.patch.object(controller.asyncio, "sleep", lambda s: real_sleep(0))):
            p.start()
            self.addCleanup(p.stop)
        self.plugins = tempfile.mkdtemp()
        self.pad = controller.Controller(log, os.path.join(self.plugins, "x20-control-center"))

    def kinds(self):
        return set(self.ip.live.values())

    def test_switch_and_back(self):
        for mode in (*controller.MODES, controller.DEFAULT):
            run(self.pad.sync(mode, "t"))
            self.assertEqual(self.kinds(), set(controller.wanted_targets(mode)))
            self.assertEqual((self.pad.current, self.pad.message), (mode, None))

    def test_dead_pad_is_replaced_without_a_restart(self):
        self.ip.die()
        self.assertFalse(run(self.pad.sync("xbox-elite", "t")))
        self.assertEqual(self.kinds(), {"xbox-elite", "mouse", "keyboard"})
        self.assertEqual(self.ip.restarts, 0)

    def test_dead_pad_falls_back_to_a_restart(self):
        self.ip.die()
        with mock.patch.object(self.pad, "_replace", mock.AsyncMock(return_value=False)):
            self.assertTrue(run(self.pad.sync("ds5-edge", "t")))
        self.assertEqual((self.ip.restarts, self.kinds()), (1, {"ds5-edge", "mouse", "keyboard"}))

    def test_restarts_are_limited(self):
        async def go():
            with mock.patch.object(self.pad, "_replace", mock.AsyncMock(return_value=False)):
                for _ in range(8):
                    self.ip.die()
                    await self.pad.sync("xbox-elite", "t")
        run(go())
        self.assertEqual(self.ip.restarts, controller.MAX_RESTARTS)

    def test_deckyplumber_keeps_control_while_installed(self):
        os.mkdir(os.path.join(self.plugins, "DeckyPlumber"))
        run(self.pad.sync("ds5-edge", "t"))
        self.assertIn("xbox-elite", self.kinds())

    def test_deckyplumber_import(self):
        path = os.path.join(self.plugins, "s.json")
        data = {"perGameProfilesEnabled": True, "controllerProfiles": {
            "default": {"mode": "default"}, "1": {"mode": "ds5-edge"}, "2": {"mode": "default"}, "3": None}}
        with open(path, "w") as f:
            json.dump(data, f)
        self.assertEqual(controller.import_deckyplumber(path), {"games": {"1": "ds5-edge"}})
        self.assertEqual(controller.import_deckyplumber(path + "x"), {})


class Extras(unittest.TestCase):
    def test_newest_bios(self):
        data = {"Result": {"Obj": [
            {"Name": "BIOS Update(Windows)", "Files": [{"Version": "303", "ReleaseDate": "2026/10/14"}]},
            {"Name": "BIOS", "Files": [{"Version": "99"}, {"Version": "302"}]},
            {"Name": "Firmware", "Files": [{"Version": "9999"}]}]}}
        self.assertEqual(extras.newest_bios(data), {"version": "303", "date": "2026/10/14"})
        self.assertIsNone(extras.newest_bios({"Result": None}))

    def test_health_one_sample_a_day(self):
        h = extras.add_health([], "2026-12-25", 100.0)
        self.assertIsNone(extras.add_health(h, "2026-12-25", 99.0))
        self.assertEqual(len(extras.add_health(h, "2026-12-26", 99.0)), 2)

    def test_boost_and_vibration(self):
        self.assertFalse(extras.boost_wanted("battery", "battery"))
        self.assertTrue(extras.boost_wanted("battery", "ac"))
        self.assertEqual(extras.vibration_reports({}), [])
        self.assertEqual(extras.vibration_reports({"strength": 250}), [(0x5A, 0xD1, 6, 2, 100, 100)])


class SoundProfiles(unittest.TestCase):
    def test_links_are_refused(self):
        s = sound.Sound(log, tempfile.mkdtemp(), TMP)
        s.user = s.user or types.SimpleNamespace(pw_uid=os.getuid())
        os.mkdir(s.dir)
        with open(f"{s.dir}/asus.conf", "w") as f:
            f.write("# name: ASUS Music\ncontext.modules = []\n")
        os.symlink("/etc/passwd", f"{s.dir}/bad.conf")
        self.assertEqual(s.profiles(), [{"id": "asus", "name": "ASUS Music"}, {"id": "bad", "name": "bad"}])
        self.assertIsNone(s._body("bad"))

    def test_base_modules_go_into_the_profiles_own_list(self):
        conf = sound.full_config("# name: X\ncontext.modules = [\n  { name = libpipewire-module-filter-chain }\n]\n")
        self.assertEqual(conf.count("context.modules"), 1)
        self.assertLess(conf.index("protocol-native"), conf.index("filter-chain"))
        self.assertIsNone(sound.full_config("nothing here"))


class ChargeOnce(unittest.TestCase):
    def setUp(self):
        self.sent = []
        os.makedirs(os.path.dirname(main.SETTINGS), exist_ok=True)
        for p in (mock.patch.object(main, "_devs", lambda dev, v: self.sent.append(v)),
                  mock.patch.object(main.Plugin, "get_state", mock.AsyncMock(return_value={}))):
            p.start()
            self.addCleanup(p.stop)
        main._save({"charge_limit": True})
        self.plugin = main.Plugin()

    def go(self, coro):
        with mock.patch.object(main, "_wmi_lock", asyncio.Lock()), mock.patch.object(main, "_settings_lock", asyncio.Lock()):
            run(coro)

    def test_limit_returns_when_full_and_survives_a_restart(self):
        self.go(self.plugin.set_charge_once(True))
        self.assertEqual(self.sent, [0x64])
        self.go(self.plugin.reapply())
        self.assertEqual(self.sent, [0x64, 0x64])
        with mock.patch.object(extras, "battery_full", lambda: False):
            self.go(self.plugin._finish_charge_once())
        self.assertEqual(len(self.sent), 2)
        with mock.patch.object(extras, "battery_full", lambda: True):
            self.go(self.plugin._finish_charge_once())
        self.assertEqual(self.sent[2:], [0xD0, 0x50])
        self.assertEqual(main._load(), {"charge_limit": True, "charge_once": False})

    def test_nothing_happens_without_a_limit(self):
        main._save({"charge_limit": False})
        self.go(self.plugin.set_charge_once(True))
        self.assertEqual(self.sent, [])


class TdpModes(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.profile = "balanced"
        self.choices = "quiet balanced performance"
        self.source = "battery"
        self.has_dbg = True
        os.makedirs(os.path.dirname(main.SETTINGS), exist_ok=True)
        main._save({})
        self.plugin = main.Plugin()
        self.plugin.game_id = "default"
        self.plugin.game_name = ""
        self.plugin.applied = None
        self.plugin.ftbl3_active = False
        self.plugin.tdp_limits = None

        def fake_read(path, default=None):
            if path == main.PLATFORM_PROFILE:
                return self.profile
            if path == f"{main.PLATFORM_PROFILE}_choices":
                return self.choices
            if path == main.AC_ONLINE:
                return "1" if self.source == "ac" else "0"
            return default

        def fake_write(path, value):
            if path == main.PLATFORM_PROFILE:
                self.profile = str(value)
                self.events.append(("profile", str(value)))
            else:
                self.events.append(("write", os.path.basename(os.path.dirname(path)), value))

        def fake_devs(dev_id, value):
            self.events.append(("devs", dev_id, value))
            return "1"

        async def fake_fans_apply(cfg):
            self.events.append(("fans_apply", cfg["custom"]))

        orig_isdir = os.path.isdir
        real_sleep = asyncio.sleep
        for p in (
            mock.patch.object(main, "_read", fake_read),
            mock.patch.object(main, "_write", fake_write),
            mock.patch.object(main, "_devs", fake_devs),
            mock.patch.object(main, "_tdp_supported", lambda: True),
            mock.patch.object(main, "_range", lambda a: main.FALLBACK_RANGES[a]),
            mock.patch.object(main.os.path, "isdir", lambda path: self.has_dbg if path == main.DBG else orig_isdir(path)),
            mock.patch.object(main._fans, "apply", fake_fans_apply),
            mock.patch.object(main.Plugin, "get_state", mock.AsyncMock(return_value={})),
            mock.patch.object(main.asyncio, "sleep", lambda s: real_sleep(0)),
        ):
            p.start()
            self.addCleanup(p.stop)

    def go(self, coro):
        with mock.patch.object(main, "_wmi_lock", asyncio.Lock()), \
             mock.patch.object(main, "_settings_lock", asyncio.Lock()), \
             mock.patch.object(main, "_tdp_lock", asyncio.Lock()):
            return run(coro)

    def test_slider_debugfs_uses_ftbl3_and_mpmd_flat(self):
        self.go(self.plugin.set_tdp(20))
        self.assertEqual(self.events, [
            ("devs", main.THERMAL_DEV, main.THERMAL_MANUAL),
            ("devs", main.PPT_DEVS[main.FPPT], main.PPT_MPMD | 20),
            ("devs", main.PPT_DEVS[main.SPPT], main.PPT_MPMD | 20),
            ("devs", main.PPT_DEVS[main.SPL], main.PPT_MPMD | 20),
        ])
        self.assertTrue(self.plugin.ftbl3_active)
        self.assertEqual(self.plugin.tdp_limits, {main.SPL: 20, main.SPPT: 20, main.FPPT: 20})

        # Subsequent move on same source skips THERMAL_DEV and allows flat 7 W below 13/19 floors.
        self.events.clear()
        self.go(self.plugin.set_tdp(7))
        self.assertEqual(self.events, [
            ("devs", main.PPT_DEVS[main.FPPT], main.PPT_MPMD | 7),
            ("devs", main.PPT_DEVS[main.SPPT], main.PPT_MPMD | 7),
            ("devs", main.PPT_DEVS[main.SPL], main.PPT_MPMD | 7),
        ])

    def test_slider_from_quiet_resets_pmf_to_balanced_before_ftbl3(self):
        self.profile = "quiet"
        self.go(self.plugin.set_tdp(25))
        self.assertEqual(self.events[:2], [
            ("profile", "balanced"),
            ("devs", main.THERMAL_DEV, main.THERMAL_MANUAL),
        ])

    def test_slider_with_custom_fans_reapplies_curve_after_ftbl3(self):
        main._save({"fans": {"custom": True}})
        self.go(self.plugin._apply_tdp(force=True, reset_ec=True))
        self.assertEqual(self.events[:3], [
            ("devs", main.THERMAL_DEV, main.THERMAL_MANUAL),
            ("fans_apply", True),
            ("devs", main.PPT_DEVS[main.FPPT], main.PPT_MPMD | main.BATTERY_DEFAULT_TDP),
        ])

        # Disabling custom fans hands FTBL back to asus-wmi, so set_fans re-enters FTBL=3.
        self.events.clear()
        self.go(self.plugin.set_fans({"custom": False}))
        self.assertEqual(self.events[0], ("fans_apply", False))
        self.assertIn(("devs", main.THERMAL_DEV, main.THERMAL_MANUAL), self.events)

    def test_slider_without_debugfs_sets_profile_before_armoury_and_handles_low_power(self):
        self.has_dbg = False
        self.choices = "low-power balanced performance"
        self.go(self.plugin.set_tdp(10))
        self.assertEqual(self.events, [
            ("profile", "low-power"),
            ("write", main.FPPT, 19),
            ("write", main.SPPT, 13),
            ("write", main.SPL, 10),
        ])
        self.assertFalse(self.plugin.ftbl3_active)

    def test_profiles_mode_and_off_handback(self):
        self.go(self.plugin.set_tdp(22))
        self.events.clear()
        self.go(self.plugin.set_tdp_mode("profiles"))
        self.assertEqual(self.events, [("profile", "balanced")])
        self.assertFalse(self.plugin.ftbl3_active)

        self.events.clear()
        self.choices = "low-power balanced performance"
        self.go(self.plugin.set_power_profile("quiet"))
        self.assertEqual(self.events, [("profile", "low-power")])

        # Back to slider, then off: off hands EC back to platform_profile and ignores future applies.
        self.go(self.plugin.set_tdp_mode("slider"))
        self.assertTrue(self.plugin.ftbl3_active)
        self.events.clear()
        self.go(self.plugin.set_tdp_mode("off"))
        self.assertEqual(self.events, [("profile", "balanced")])
        self.assertFalse(self.plugin.ftbl3_active)

        self.events.clear()
        self.go(self.plugin._apply_tdp(force=True, reset_ec=True))
        self.assertEqual(self.events, [])


class State(unittest.TestCase):
    def test_get_state_without_hardware(self):
        main._save({})
        state = run(main.Plugin().get_state())
        json.dumps(state)
        for key in ("fans", "controller", "sound", "vibration", "cpu_boost", "firmware", "bios", "health", "tdp"):
            self.assertIn(key, state)
        self.assertEqual(state["tdp"]["mode"], "slider")
        self.assertEqual(state["tdp"]["profile"], "balanced")


if __name__ == "__main__":
    unittest.main()
