# X20 Control Center

A [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) plugin for the **ASUS ROG Xbox Ally X20** (board RC74XA) on Linux. It adds these to the Quick Access menu:

- **TDP per game.** Separate values on battery and on the charger, applied when the running game changes, when you plug in or unplug, and after sleep.
- **Charge limit.** 80% or off. That is all the X20 firmware supports (see below). **Charge to 100% once** lifts it until the battery is full. Battery health is shown with its history.
- **Travel Mode.** Armoury Crate's 65 W charging cap, toggled from Linux.
- **Home VPN.** A switch for a WireGuard connection set up in NetworkManager (see [Home VPN](#home-vpn)). While it's on and the panel is open, it can show whether your streaming PC answers.
- **Lights.** The stick rings (static colour, breathing, strobe, colour cycle or rainbow, with brightness and speed) and the green Xbox button light (on/off, three brightness levels, breathing), plus Armoury Crate's "Sleep" lighting option (the lights pulse while the X20 sleeps on the charger).

- **Controller.** Which controller Steam and games see (Xbox, DualSense Edge, Steam Deck and so on), overall and per game, a **Reconnect** button, vibration strength and a vibration test. Replaces [DeckyPlumber](https://github.com/aarron-lee/DeckyPlumber) for choosing the type; it has no button-mapping editor.
- **Fans.** Un-sticks fans that stay loud after sleep, and an optional custom curve.
- **Speaker sound.** Your own PipeWire filter chains for the built-in speakers (see [Speaker sound](#speaker-sound)).
- **More.** CPU boost, controller power saving in sleep, boot sound, and a BIOS update check that only runs when you press it.

Up to version 0.2.x it was called **X20 Power**. See [Upgrading from X20 Power](#upgrading-from-x20-power).

It was written for one device and tested on that device only:
- CachyOS (handheld edition) with the `linux-ogc` 7.3.4 kernel
- BIOS RC74XA.303
- Decky Loader 3.3.1

Use at your own risk.

## Status

| Feature | How far it's verified |
|---|---|
| Charge limit on/off | By charging behaviour: holds at 80%, also overnight on the charger, and resumes charging when switched off. Holding after a reboot isn't confirmed yet. |
| Travel Mode | By behaviour: on a 100 W charger that makes the X20 connect and disconnect it about once a second instead of charging, switching Travel Mode on stops the loop. The 65 W cap itself hasn't been measured. |
| Lights | By eye: both stick rings follow the colour and brightness sliders, the ring effects work, and the Xbox button turns on and off with the rings staying lit. Lights while asleep: the rings pulse in sleep on the charger with it on and stay dark with it off, and they come back after a wake, short naps included. |
| Home VPN | On the X20 over a phone hotspot (5G): picture, sound and controls streamed from the PC through the VPN. A 4K, 120 fps, 113 Mbps stream fell behind after about 10 s, so use a lower bitrate away from home. The switch turns the connection on and off, and the panel tells home from elsewhere. |
| Controller | On the X20: switching between Xbox Elite and DualSense Edge and back, and Reconnect, about 3 s each. The other types and the recovery from a dead controller are only tested against a simulated InputPlumber. |
| Vibration | By feel: the test buzz, and the strength slider down to 10%. |
| Fans | The custom curve changes the measured speed, and automatic control comes back afterwards. The reset after a wake runs and the fans settle at their normal 3000 rpm, but the loud-fan fault didn't occur during testing, so curing it isn't confirmed. |
| CPU boost, firmware switches | CPU boost off drops the top clock from 3.3 to 2.0 GHz (at 15 W). Controller power saving and boot sound are checked by reading the setting back. |
| Charge to 100% once, speaker sound | Tested only against simulated hardware (`tests/`) and, for sound, in a PipeWire test setup. |
| TDP | By power draw: in Hades II, APU power held flat at about 10 W with a 10 W setting and rose to 22–25 W at 20 W. The limits follow the slider, power source and running game. A light, frame-capped game (Spelunky 2 at about 8 W) didn't drop to a 7 W setting within 6 minutes. |

## Why the standard Linux charge limit doesn't work on the X20

On the X20, writing `/sys/class/power_supply/BAT1/charge_control_end_threshold` (what upower, Steam and most Decky plugins use) does nothing. The file just echoes the last value written, and the battery still charges to 100%.

The reason is in the X20's ACPI tables. The WMI handler for device `0x00120057` stores the value in EC RAM. It only sends the EC its "apply" command (`ECMD 0xA3`) when bit 7 of the *previous* write was set. The Linux driver only sends 0–100, so the apply command is never sent. By comparison, the 2024 ROG Ally X (RC72LA) tables pass the value straight to the EC, which is why the same setting works on older models.

All of this was tested by watching `charge_now` and `current_now`, not by reading the setting back:

| Sent through asus-nb-wmi debugfs (`0x00120057`) | Result |
|---|---|
| plain `90` (what the kernel does) | no effect, charges to 100% |
| `0xDA` or `0xDF` (bit 7 set) | stops charging |
| `0xDA` then `0x5A` (flag, then plain 90) | charges from 78%, **stops at 80%** |
| `0xDF` then `0x5F` (flag, then plain 95) | stays at 80%, also after unplugging and replugging |
| `0x64` (100) | limit off, charging resumes within seconds |

So the EC ignores the number and only does **80% or no limit**, which matches Armoury Crate SE offering only an 80% option on this model. The plugin sends `0xD0` then `0x50` for "on" and `0x64` for "off". With the value at 80, the firmware's `_BST` reports the hold properly ("Not charging").

## Home VPN

The plugin doesn't hold any VPN keys or addresses itself. It switches a NetworkManager WireGuard
connection on and off with `nmcli`, so that connection has to exist first, for example:

    sudo nmcli connection import type wireguard file wg_home.conf
    sudo nmcli connection modify wg_home connection.id "Home VPN" connection.autoconnect no

Nothing runs in the background for it: the plugin only looks at the connection while its panel is
open and the VPN is on. Settings, in `~/homebrew/settings/x20-control-center/settings.json` under
`"vpn"` (all optional):

| Key | Default | What it does |
|---|---|---|
| `connection` | `"Home VPN"` | Name of the NetworkManager connection to switch |
| `stream_host` | `""` | `"address:port"` of a Sunshine/Apollo/Vibepollo host reachable over the VPN (HTTP port, usually 47989). The panel then shows whether it answers. |
| `home_gateways` | `[]` | MAC addresses of your home router(s). Set with the panel's **I'm at home** switch; the panel then says the VPN isn't needed there. |

With `wireguard-tools` installed, the panel also uses the tunnel's last handshake to tell "the
streaming PC doesn't answer" from "the VPN server doesn't answer".

## Travel Mode

Travel Mode is WMI device `0x00090034`:
- `DEVS` writes EC bit `TRED` (ERAM offset 0xA1, bit 2).
- `DSTS` reads `TRSA` (0xA1, bit 6).

It was found by reading every side-effect-free WMI getter in Windows while toggling Travel Mode on, off and on again in Armoury Crate (see [docs/travel-mode-reads.txt](docs/travel-mode-reads.txt)). The setting persists across reboots. From Linux, the status follows the toggle, and the toggle has a real effect. Some X20s, this one included, don't charge from some 100 W chargers: the console connects and disconnects the charger about once a second, and vibrates each time. On this X20, with such a charger behind the dock, switching Travel Mode on from the plugin stops the loop. The 65 W cap itself hasn't been measured.

## TDP

TDP goes through the kernel's `asus-armoury` firmware attributes, the same way [SimpleDeckyTDP](https://github.com/aarron-lee/SimpleDeckyTDP) does it on ROG Ally devices. The chosen value is written to `ppt_pl3_fppt`, `ppt_pl2_sppt` and `ppt_pl1_spl`, each clamped to the range the firmware reports:

| Attribute | X20 range |
|---|---|
| `ppt_pl1_spl` (sustained) | 7–35 W |
| `ppt_pl2_sppt` (slow) | 13–45 W |
| `ppt_pl3_fppt` (fast) | 19–55 W |

The slider covers the SPL range. The platform profile follows the TDP: `quiet` below 13 W, `balanced` below 20 W, `performance` otherwise.

- Moving the slider saves the value for the current game and power source.
- Games without their own value use the default.
- With no value set, the default is 15 W on battery and the maximum on the charger.

On first start, the plugin imports the per-game battery TDP values from SimpleDeckyTDP's settings, if they're there. It also imports SimpleDeckyTDP's charger values, unless its "max TDP on AC" option was on: in that case SimpleDeckyTDP never applied them. Uninstall SimpleDeckyTDP afterwards, or the two will fight over TDP.

## Lights

**Stick rings.** The plugin sets one colour (hue and saturation) for both rings, plus a brightness, using the controller's own Aura "static" effect, as Armoury Crate, g-helper and hhd do: feature report `5a b3 00 00 R G B 00 00` (zone 0 = both rings, effect 0 = static, colour already scaled by brightness), then `5a b5` to set it. At start and after a wake it also sends `5a b4` (apply). It skips that on slider moves, because apply may write to the controller's flash. Turning the rings off sends black.

**Ring effects** use the same report, `5a b3 00 <effect> R G B <speed> <direction>`, with effect `00` static, `01` breathing, `02` colour cycle, `03` rainbow and `0a` strobe; speed `e1`, `eb` or `f5` (slow, medium, fast); and direction `01` forward or `00` reverse. These come from ally-x20-steamos's patch notes, which took them from kndclark/ally_module and g-helper. Animated effects are dimmed with the controller's 0–3 hardware level (feature report `5d ba c5 c4 <level>`), which is sent only when it changes, because the controller may store it. The static colour is scaled in software at level 3. `5a b4` (apply) is sent when the effect changes, which a new effect needs in order to take.

It doesn't use the kernel's LED device (`/sys/class/leds/ally:rgb:joystick_rings`). That device sets the colour with a per-zone report (`5a d1 08 0c` + 4 × RGB), which on the X20 lights only the left ring. ally-x20-steamos documents the same thing as the [Solid dropout](https://github.com/cchulo/ally-x20-steamos/blob/main/patches/kernel/README-hid.md#solid-dropout).

**Xbox button light.** It's green only, and no kernel driver exposes it. Its commands were captured from Armoury Crate 3.1.5 on an X20 by the [ally-x20-steamos](https://github.com/cchulo/ally-x20-steamos/blob/main/docs/xbox-led-capture.md) project. They go to the controller interface (`0b05:1b4c`) whose report descriptor declares report ID `0x5a`:

| Setting | Report | Bytes (64-byte report, rest zero) |
|---|---|---|
| On/off | feature | `5a d1 09 01 <mask>`. The LED power mask: boot `0x01`, awake `0x02`, sleep `0x04`, shutdown `0x08`, Xbox button `0x10` |
| Breathing | feature | `5a d1 21 02 <0 or 1> 08` |
| Brightness 0–3 | output | `5d d1 20 01 <level>` |

**Pulse while asleep on charger** is the mask's sleep bit (`0x04`), which is Armoury Crate's lighting option "Sleep" ("available when the computer is plugged in"): with it on, the lights pulse while the X20 sleeps on the charger. `hid-asus-ally` keeps its own copy of that bit as the `sleep_animation` attribute of the ring LED device and writes it when it probes the controller, so the plugin keeps the attribute in sync as well.

`hid-asus-ally` writes the mask when it probes the controller, without the Xbox bit, and the controller comes back from sleep with the light dark. So the plugin sends the lights again at start, a few seconds after every wake, and whenever the controller is probed again. It keeps the driver's own mask bits, including `sleep_animation`. These reports are volatile: nothing is written to the controller's flash.

On first start the plugin imports the stick-ring colour, brightness and on/off state from [HueSync](https://github.com/honjow/HueSync)'s default profile, if HueSync's settings are there. Uninstall HueSync afterwards, or the two will fight over the rings.

## Fans

After a sleep, the X20's embedded controller can carry on with an outdated automatic fan speed, so both fans stay loud on a cool chip. The OGC kernel works around the same fault on board RC73XA only. The plugin loads a fan curve for 4 seconds after each wake, which makes the controller work the speed out again, and then hands the fans back to the firmware. It does the same, at most three times per wake, when the fans stay above 4800 rpm for 20 seconds with the CPU below 55 °C.

It never keeps the factory curve pinned, because the table the X20 reports isn't a usable curve: every GPU temperature in it is 0 and the CPU's top four are 255. The custom curve can't go below 3% at 55 °C, 15% at 65 °C, 35% at 75 °C and 60% at 85 °C. The percentages are fan duty, which isn't linear in speed (CPU fan, measured):

| Duty | 0% | 1–6% | 10% | 15% | 25% | 40% | 60% | 85% |
|---|---|---|---|---|---|---|---|---|
| rpm | off | 3000 | 3300 | 3500 | 3900 | 4400 | 5250 | 6150 |

ASUS's automatic control idles at about 3000 rpm.

The idea comes from lonsdaleite's Ally Fix and bassobr's [Decky-Ally-Companion](https://github.com/bassobr/Decky-Ally-Companion) (both MIT).

## Controller

The type is an [InputPlumber](https://github.com/ShadowBlip/InputPlumber) target device, set over D-Bus. On first start the plugin copies DeckyPlumber's default and per-game types. While DeckyPlumber is installed, the plugin leaves the controller alone, so the two can't fight. `sudo ./install.sh --replace-deckyplumber` removes DeckyPlumber and keeps its settings folder.

InputPlumber's Xbox targets can stop working when a game that uses them directly exits ([InputPlumber#859](https://github.com/ShadowBlip/InputPlumber/issues/859)). The plugin notices the missing controller and attaches a new one. If that fails it restarts InputPlumber, at most three times in 15 minutes. The method follows Decky-Ally-Companion.

## Speaker sound

The section appears once there is a profile in `~/homebrew/settings/x20-control-center/sound/`: a PipeWire filter-chain config named `<id>.conf`, with `# name: Shown Name` as its first line. The chain must be a WirePlumber smart filter (`filter.smart = true`) aimed at the speaker sink; headphones, HDMI and Bluetooth then stay untouched. The plugin runs it as your user in its own process. **Plain** ends that process.

No profile is included. The X20's two TAS2783 amplifiers already load ASUS's speaker tuning from `linux-firmware`, and ASUS's Dolby file for this model holds no speaker correction. Converted for PipeWire, its Music mode measured nearly flat in tone, with a very large bass boost and heavy levelling.

## Requirements

- A kernel with `asus-armoury` (`/sys/class/firmware-attributes/asus-armoury/`).
- `asus-nb-wmi` with debugfs (`CONFIG_DEBUG_FS=y`; `/sys/kernel/debug/asus-nb-wmi/` must exist). The plugin runs as root (`"flags": ["root"]`).
- Decky Loader 3.x.
- For the controller type, InputPlumber. For the fans, `asus_custom_fan_curve` (part of `asus-wmi`).
- For the lights, `hid-asus-ally` (OGC kernel, or upstream once it lands there).

## Install

X20 Control Center isn't in the Decky store, so it installs through Decky's developer settings:

1. In Decky, turn on **Settings → General → Developer mode**.
2. In **Settings → Developer**, either:
   - use **Install Plugin from URL** with `https://github.com/kdryja/x20-control-center/releases/latest/download/x20-control-center.zip`, or
   - download `x20-control-center.zip` from [Releases](https://github.com/kdryja/x20-control-center/releases) and use **Install Plugin from ZIP File**.

Decky warns that it hasn't reviewed third-party plugins. To update, install the newer ZIP the same way; your settings are kept. To uninstall, use Decky's plugin settings.

From a clone instead:

```bash
git clone https://github.com/kdryja/x20-control-center.git
cd x20-control-center
sudo ./install.sh
```

`install.sh` copies the plugin to `~/homebrew/plugins/x20-control-center` and restarts Decky. That's the same folder the ZIP installs to, so you can switch between the two.

### Upgrading from X20 Power

X20 Control Center installs to a new folder, `x20-control-center`, so Decky treats it as a new plugin. On its first start it copies X20 Power's settings (per-game TDP, charge limit) from `~/homebrew/settings/x20-power/`.

- With `install.sh`, the old `~/homebrew/plugins/x20-power` folder is removed for you. Its settings folder stays as a backup.
- With a ZIP or URL install, uninstall X20 Power in Decky afterwards. Until you do, both plugins set TDP and the charge limit.

## Notes for hacking on it

- The frontend (`dist/index.js`) is hand-written, so there's no Node build step. It uses the globals Decky provides (`window.SP_REACT`, `window.DFL`) and the loader API connection used by `@decky/api`. `package.json` must keep `"type": "module"`. Without it, Decky loads the file as a legacy script and fails with "Unexpected token export".
- `tools/cdp_compile.py` syntax-checks `dist/index.js` in Steam's own JS engine. It compiles but doesn't run the file, through the CEF debug port Decky enables. Run it on the device: `python3 tools/cdp_compile.py dist/index.js`.
- `python3 tools/build_zip.py` builds the Decky ZIP (`x20-control-center.zip`) into `build/`. The [Build workflow](.github/workflows/build.yml) runs it on every push and pull request, after checking that the Python compiles, the tests pass and `dist/index.js` parses. The ZIP is kept as a workflow artifact.
- `python3 -m unittest discover -s tests` runs the backend against simulated hardware.
- To release, bump `version` in `package.json`, commit, then push a matching tag (`git tag v0.3.0 && git push origin v0.3.0`). The workflow publishes a release with the ZIP and its SHA-256, and refuses a tag that doesn't match `package.json`.
- `tools/x20-wmi-read.ps1` is the read-only Windows script used to find Travel Mode. Run it in an elevated PowerShell.
- The debugfs interface is meant for debugging, not as a stable API. The proper fix is for the kernel's `asus-wmi` driver to learn the X20's charge-limit sequence.

Not affiliated with ASUS or Microsoft.
