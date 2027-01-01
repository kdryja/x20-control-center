# X20 Control Center

[![Latest Release](https://img.shields.io/github/v/release/kdryja/x20-control-center)](https://github.com/kdryja/x20-control-center/releases/latest)
[![Build](https://github.com/kdryja/x20-control-center/actions/workflows/build.yml/badge.svg)](https://github.com/kdryja/x20-control-center/actions/workflows/build.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

An all-in-one [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) plugin for the **ASUS ROG Xbox Ally X20** (board `RC74XA`) on Linux.

Replaces `SimpleDeckyTDP`, `HueSync`, and `DeckyPlumber` (type switching) in one lightweight, zero-build Quick Access panel — plus X20-specific hardware fixes like a working **80% EC charge limit**, **Armoury Crate Travel Mode**, **Xbox button LED**, and **post-sleep stuck-fan recovery**.

[Features](#features) · [Install](#install) · [Requirements](#requirements) · [Status](#verification-status) · [Home VPN](#home-vpn) · [Speaker Sound](#speaker-sound) · [Hardware Notes](#hardware--protocol-notes) · [Development](#development)

> [!NOTE]
> Written and tested specifically for the **ROG Xbox Ally X20 (`RC74XA`)** on CachyOS Handheld Edition (`linux-ogc` 7.3.x, BIOS `RC74XA.303`, Decky Loader 3.x). Use at your own risk.

---

## Features

- **Per-game TDP (Flat Slider, Profiles, or Off)** — Separate battery and charger limits (`7–35 W` flat with zero boost via the X20 EC's `FTBL=3 + MPMD=1` mode, keeping firmware auto fans), built-in ASUS profiles (`Silent` / `Balanced` / `Turbo`), or `Off` to hand TDP to another tool; applied automatically when switching games, plugging/unplugging, or waking from sleep.
- **Working 80% charge limit** — Fixes the broken standard Linux `charge_control_end_threshold` on the X20 using the EC's bit-7 apply sequence (`0x00120057`), plus **Charge to 100% once** and daily battery health history.
- **Travel Mode** — Toggles Armoury Crate's 65 W charging cap (`0x00090034`) directly from Linux (stops 100 W charger connect/disconnect loops).
- **Lights (Stick Rings + Xbox Button)** — Full Aura stick-ring control (static, breathing, strobe, colour cycle, rainbow, brightness, speed, direction), green Xbox button LED (on/off, 3 brightness levels, breathing), and Armoury Crate's **Pulse while asleep on charger** toggle.
- **Controller & Vibration** — Global and per-game [InputPlumber](https://github.com/ShadowBlip/InputPlumber) controller target (Xbox, DualSense Edge, Steam Deck, etc.), **Reconnect** button, automatic dead-controller recovery, vibration strength slider (`0–100%`), and a buzz test.
- **Fans** — Automatic post-sleep stuck-fan unsticking (kicks the EC out of stale high-RPM states after wake) plus an optional custom fan curve with safety floors.
- **Home VPN** — On-demand NetworkManager WireGuard switch with home-router detection (**I'm at home**) and live streaming PC reachability probe while the panel is open.
- **Speaker Sound** — Loads custom PipeWire smart filter-chain profiles for the built-in speakers without affecting headphones, HDMI, or Bluetooth.
- **More** — CPU boost (`On` / `Off on battery` / `Off`), controller sleep power saving, boot sound toggle, and an on-demand ASUS BIOS update check.

### Replaces & Auto-Imports From

On first launch, X20 Control Center automatically imports existing settings from these plugins so you don't have to reconfigure your games:

| Previous Plugin | What's Imported | Notes |
|---|---|---|
| **SimpleDeckyTDP** | Per-game battery & AC TDP profiles | Uninstall SimpleDeckyTDP afterwards so the two don't fight over TDP. |
| **HueSync** | Stick-ring colour, brightness, on/off | Uninstall HueSync afterwards so the two don't fight over the rings. |
| **DeckyPlumber** | Default & per-game controller types | Left untouched while DeckyPlumber is installed. Run `sudo ./install.sh --replace-deckyplumber` (or uninstall DeckyPlumber in Decky) to hand over control. *(No button-mapping editor.)* |
| **X20 Power** *(v0.2.x)* | Per-game TDP & charge limit | Former name of this plugin. See [Upgrading from X20 Power](#upgrading-from-x20-power). |

---

## Install

### Option 1: Decky Loader (recommended)

X20 Control Center installs through Decky's developer settings:

1. In Decky, enable **Settings → General → Developer mode**.
2. In **Settings → Developer**, either:
   - Use **Install Plugin from URL** with:
     ```
     https://github.com/kdryja/x20-control-center/releases/latest/download/x20-control-center.zip
     ```
   - Or download `x20-control-center.zip` from [Releases](https://github.com/kdryja/x20-control-center/releases) and use **Install Plugin from ZIP File**.

Updating works the same way and preserves all settings in `~/homebrew/settings/x20-control-center/`.

### Option 2: From Source / CLI

```bash
git clone https://github.com/kdryja/x20-control-center.git
cd x20-control-center
sudo ./install.sh
# Or also remove DeckyPlumber while keeping its settings for automatic import:
sudo ./install.sh --replace-deckyplumber
```

`install.sh` installs to `~/homebrew/plugins/x20-control-center` (the same path as the ZIP install) and restarts Decky.

### Upgrading from X20 Power

Up to `v0.2.x`, this plugin was called **X20 Power**. X20 Control Center installs to `~/homebrew/plugins/x20-control-center` and copies your settings from `~/homebrew/settings/x20-power/` on first start (leaving the old settings folder as a backup):

- **`install.sh`** removes `~/homebrew/plugins/x20-power` automatically.
- **ZIP / URL install:** uninstall **X20 Power** in Decky afterwards so the two plugins don't both write TDP and charge limits.

---

## Requirements

- **Decky Loader 3.x** (runs with `"flags": ["root"]`).
- **TDP, 80% charge limit & Travel Mode:** `asus-nb-wmi` with debugfs enabled (`CONFIG_DEBUG_FS=y`, `/sys/kernel/debug/asus-nb-wmi/`), plus `asus-armoury` (`/sys/class/firmware-attributes/asus-armoury/`) for firmware toggles and debugfs-free fallback.
- **Lights:** `hid-asus-ally` (`linux-ogc` kernel, or mainline once upstreamed) and controller HID interface `0b05:1b4c`.
- **Fans:** `asus_custom_fan_curve` (part of `asus-wmi`).
- **Controller switching:** [InputPlumber](https://github.com/ShadowBlip/InputPlumber) over D-Bus.
- **Home VPN *(optional)*:** NetworkManager (`nmcli`), plus `wireguard-tools` for handshake checks.

---

## Verification Status

| Feature | Verified on real X20 hardware? |
|---|---|
| **Charge limit (80% / off)** | Yes — holds at 80% (including overnight on charger) and resumes charging when turned off. Holding across a full reboot isn't confirmed yet. |
| **Travel Mode** | Yes — stops 1 Hz connect/disconnect charging loops on a 100 W charger behind a dock. Exact 65 W ceiling hasn't been watt-metered. |
| **TDP** | Yes — verified under sustained AVX2 load on battery (`RC74XA.303`): `FTBL=3 + MPMD=1` holds flat **7.0 / 9.9 / 20.0 / 28.0 / 35.0 W** (zero boost, auto fans ramping cleanly to ~4000 rpm at 35 W); built-in profiles hold Silent (~14 W), Balanced (26 → 21 → 17 W), Turbo (36 → 30 → 25 W). |
| **Lights & Sleep pulse** | Yes — both stick rings follow colour/brightness/effects, Xbox LED toggles independently, sleep pulse works on charger and restores after short/long wakes. |
| **Home VPN** | Yes — tested over 5G hotspot streaming from PC; switch toggles cleanly and detects home vs away. *(Lower bitrate away from home: a 4K 120 fps 113 Mbps stream fell behind after ~10 s.)* |
| **Controller** | Partially — Xbox Elite ↔ DualSense Edge switching and Reconnect verified on X20 (~3 s each). Other target types and dead-controller recovery are tested against simulated InputPlumber. |
| **Vibration** | Yes — test buzz and strength slider down to 10% verified by feel. |
| **Fans** | Partially — custom curve changes measured RPM and hands back to auto cleanly. Post-wake reset runs and settles at ~3000 rpm, though the loud-fan fault hasn't recurred during testing. |
| **CPU boost & firmware toggles** | Yes — CPU boost off drops max clock from 3.3 to 2.0 GHz at 15 W; controller power saving and boot sound verified via readback. |
| **Charge to 100% once & Speaker sound** | Unit-tested against simulated hardware (`tests/`) and, for sound, in a PipeWire test harness. |

---

## Optional Setup

### Home VPN

The plugin never stores VPN keys or credentials — it simply toggles an existing NetworkManager WireGuard connection via `nmcli`:

```bash
sudo nmcli connection import type wireguard file wg_home.conf
sudo nmcli connection modify wg_home connection.id "Home VPN" connection.autoconnect no
```

Nothing runs in the background: status probes only run while the Quick Access panel is open and the VPN is on. Optional config under `"vpn"` in `~/homebrew/settings/x20-control-center/settings.json`:

| Key | Default | Purpose |
|---|---|---|
| `connection` | `"Home VPN"` | Name of the NetworkManager connection to toggle |
| `stream_host` | `""` | `"address:port"` of a Sunshine / Apollo / Vibepollo host reachable over VPN (HTTP port, usually `47989`) to show whether the PC is awake |
| `home_gateways` | `[]` | MAC addresses of your home router(s), managed via the panel's **I'm at home** switch |

With `wireguard-tools` installed, the panel uses the latest tunnel handshake to distinguish *"streaming PC not answering"* from *"VPN server not answering"*.

### Speaker Sound

The **Speakers** section appears automatically once you drop one or more PipeWire filter-chain configs into:

```
~/homebrew/settings/x20-control-center/sound/<id>.conf
```

Put `# name: Display Name` on line 1, and configure it as a WirePlumber smart filter (`filter.smart = true`) targeting the built-in speaker sink so headphones, HDMI, and Bluetooth stay untouched. Selecting **Plain** stops the filter process.

No default profile is bundled: the X20's two TAS2783 amplifiers already load ASUS's speaker tuning from `linux-firmware`, and ASUS's Dolby file for this model contains no speaker correction (converted to PipeWire, its Music preset measured nearly flat in tone with a heavy bass boost and aggressive levelling).

---

## Hardware & Protocol Notes

These notes document the X20 (`RC74XA`) firmware behaviours this plugin works around — useful if you're hacking on Linux support or kernel drivers for this device.

### Why Standard Linux Charge Limit Fails (`0x00120057`)

Writing `/sys/class/power_supply/BAT1/charge_control_end_threshold` (used by `upower`, Steam, and most Decky plugins) has no effect on the X20: the sysfs file echoes the value back, but the battery still charges to 100%.

In the X20's ACPI tables, the WMI handler for `0x00120057` stores the byte in EC RAM and only issues the EC's apply command (`ECMD 0xA3`) when **bit 7 of the previous write** was set. The Linux driver only writes `0–100`, so `ECMD 0xA3` is never sent. (By contrast, the 2024 ROG Ally X `RC72LA` passes the threshold straight to the EC.)

Verified by watching `charge_now` and `current_now`:

| Written via `asus-nb-wmi` debugfs (`0x00120057`) | Observed behaviour |
|---|---|
| Plain `90` *(what the kernel sends)* | No effect; charges to 100% |
| `0xDA` or `0xDF` *(bit 7 set)* | Stops charging |
| `0xDA` then `0x5A` *(flag, then plain 90)* | Charges from 78%, **stops at 80%** |
| `0xDF` then `0x5F` *(flag, then plain 95)* | Holds at 80% (even after replugging) |
| `0x64` (`100`) | Limit off; charging resumes within seconds |

The EC ignores the exact percentage and only supports **80% or no limit** (matching Armoury Crate SE on this model). The plugin writes `0xD0` then `0x50` for **80%**, and `0x64` for **off**, after which `_BST` reports `"Not charging"` cleanly. *(The proper upstream fix is teaching `asus-wmi` this sequence so debugfs is no longer needed.)*

### Travel Mode (`0x00090034`)

Found by dumping every side-effect-free WMI getter in Windows while toggling Travel Mode in Armoury Crate SE (see [`docs/travel-mode-reads.txt`](docs/travel-mode-reads.txt)):
- `DEVS` writes EC bit `TRED` (ERAM offset `0xA1`, bit 2).
- `DSTS` reads EC bit `TRSA` (ERAM offset `0xA1`, bit 6).
- Persists across reboots.

### Why Standard Linux TDP Sliders Fail on X20 (`FTBL=3 + MPMD=1` & `FMAE=1`)

On BIOS `RC74XA.303`, standard `asus-armoury` (`ppt_pl1_spl` / `ppt_pl2_sppt` / `ppt_pl3_fppt`) and legacy `asus-nb-wmi` PPT writes are **completely ignored by the EC** whenever the thermal policy is in a preset profile (`FTBL ∈ {0, 1, 2}`) with automatic fans (`FMAE = 0`). As a result, every Linux TDP slider that only writes `platform_profile` + `asus-armoury` runs ASUS's fixed profile presets instead (`Silent` ~14 W, `Balanced` 26 → 21 → 17 W, `Turbo` 36 → 30 → 25 W on battery) — which is why raising a slider past 19 W jumped straight to 35 W boost dropping to 25 W.

Disassembling the `RC74XA.303` DSDT and testing under sustained load revealed the two EC modes that actually enforce custom PPT limits (`0x001200A3` SPL, `0x001200A0` SPPT, `0x001200C1` FPPT; bit 16 sets `EC0.MPMD`):

| EC State (`FTBL`, `FMAE`, `MPMD`) | Interface | Fans | Behaviour (measured on battery, `RC74XA.303`) |
|---|---|---|---|
| `FTBL ∈ {0,1,2}`, `FMAE=0`, `MPMD=0` | Standard `platform_profile` + `asus-armoury` | Auto | **PPT writes ignored** — preset curves only |
| **`FTBL=3`, `FMAE=0`, `MPMD=1`** | `DEVS 0x00120075 3` + `DEVS 0x001200C1/A0/A3 (0x10000 \| W)` | **Firmware Auto** | **Exact flat TDP `7–35 W`** (`7.0 / 9.9 / 20.0 / 28.0 / 35.0 W`, zero boost, even below `asus-armoury`'s 13/19 W floors; auto fans ramp smoothly) |
| **`FTBL ∈ {0,1,2}`, `FMAE=1`, `MPMD=0`** | Custom fan curve (`pwm1_enable=1` → `0x00110024`) + `asus-armoury` | Custom curve | **Exact custom TDP `7–35 W`** (Armoury Crate Manual Mode; mainline `asus-armoury.h` omits `.requires_fan_curve = true` for `RC74XA`) |
| `FTBL=3`, `FMAE=1`, `MPMD=1` | `DEVS 0x00120075 3` + custom fan curve + `DEVS` bit 16 | Custom curve | **Exact custom TDP `7–35 W`** with custom fan curve |
| `FTBL ∈ {0,1,2}`, `FMAE=1`, `MPMD=1` | Built-in profile + custom fan curve + `DEVS` bit 16 | Custom curve | Follows the built-in profile instead of stale manual limits |

In **Slider** mode, X20 Control Center uses `FTBL=3 + MPMD=1` (setting `SPL = SPPT = FPPT = W` for flat, boost-free power across `7–35 W` while keeping firmware auto fans, and re-applying any custom fan curve cleanly). Without debugfs, it falls back to `platform_profile`-first `asus-armoury` writes. Default when unset: `15 W` on battery, `35 W` on charger (or `Balanced` / `Turbo` in **Profiles** mode).

### Lights (Stick Rings & Xbox Button HID Protocol)

**Stick rings:** Uses the controller's Aura feature report `5a b3 00 <effect> R G B <speed> <direction>` (`zone 0` = both rings; effects `00` static, `01` breathing, `02` colour cycle, `03` rainbow, `0a` strobe; speeds `e1`/`eb`/`f5`; direction `01`/`00`) followed by `5a b5`, sending `5a b4` (apply) only at startup, wake, and effect changes to avoid unnecessary flash writes. Animated effects dim via hardware level `5d ba c5 c4 <0–3>` while static scales in software at level 3.

The kernel LED device (`/sys/class/leds/ally:rgb:joystick_rings`) is intentionally bypassed because its per-zone report (`5a d1 08 0c`) only lights the left ring on the X20 (documented in [`ally-x20-steamos` — Solid dropout](https://github.com/cchulo/ally-x20-steamos/blob/main/patches/kernel/README-hid.md#solid-dropout)).

**Xbox button LED & sleep pulse:** Green-only LED on HID interface `0b05:1b4c` (report ID `0x5a`), documented by [`ally-x20-steamos`](https://github.com/cchulo/ally-x20-steamos/blob/main/docs/xbox-led-capture.md):

| Setting | Report | Bytes *(padded to 64 bytes)* |
|---|---|---|
| On/off & power mask | feature | `5a d1 09 01 <mask>` — boot `0x01`, awake `0x02`, sleep `0x04`, shutdown `0x08`, Xbox LED `0x10` |
| Breathing | feature | `5a d1 21 02 <0\|1> 08` |
| Brightness (`0–3`) | output | `5d d1 20 01 <level>` |

The sleep bit (`0x04`) controls Armoury Crate's **Pulse while asleep on charger** and is kept in sync with `hid-asus-ally`'s `sleep_animation` sysfs attribute. Because `hid-asus-ally` omits the Xbox LED bit on probe and the controller wakes with it dark, the plugin reapplies lights at startup, after wake, and on controller reprobe (volatile writes only).

### Fans & Post-Sleep Recovery

After sleep, the X20 EC can remain stuck at an outdated high fan speed on a cool chip (the OGC kernel workaround only targets `RC73XA`). On each wake — and up to 3× per wake if fans stay > 4800 rpm for 20 s with CPU < 55 °C — the plugin applies a temporary curve for 4 seconds to reset EC fan control, then hands control back to firmware.

Because the factory curve reported by the X20 is malformed (GPU temps all `0`, top four CPU temps `255`), custom curves enforce safety floors (`3%` @ 55 °C, `15%` @ 65 °C, `35%` @ 75 °C, `60%` @ 85 °C). Measured CPU fan duty vs speed (auto idles around ~3000 rpm):

| Duty | 0% | 1–6% | 10% | 15% | 25% | 40% | 60% | 85% |
|---|---|---|---|---|---|---|---|---|
| **RPM** | off | 3000 | 3300 | 3500 | 3900 | 4400 | 5250 | 6150 |

Fan reset & dead-controller recovery concepts adapted from lonsdaleite's Ally Fix and bassobr's [Decky-Ally-Companion](https://github.com/bassobr/Decky-Ally-Companion) (MIT).

### Controller (`InputPlumber`)

Sets the InputPlumber target device over D-Bus (global and per-game). Works around [InputPlumber#859](https://github.com/ShadowBlip/InputPlumber/issues/859) by detecting missing Xbox targets and reattaching a new virtual gamepad (falling back to restarting InputPlumber at most 3× in 15 min).

---

## Development

- **Zero-build frontend:** `dist/index.js` is a hand-written ES module using Decky's `window.SP_REACT` and `window.DFL` globals (`package.json` must keep `"type": "module"`).
- **Validate locally:**
  ```bash
  python3 -m py_compile main.py py_modules/x20cc/*.py
  python3 -m unittest discover -s tests -v
  node --check dist/index.js
  python3 tools/build_zip.py          # writes build/x20-control-center.zip + .sha256
  ```
- **Check in Steam's JS engine (on-device):** `python3 tools/cdp_compile.py dist/index.js` (syntax-checks via Steam CEF port `8080`).
- **Windows WMI capture helper:** `tools/x20-wmi-read.ps1` (read-only elevated PowerShell script used to identify Travel Mode).
- **Releasing:** Bump `version` in `package.json`, commit, and push a matching `vX.Y.Z` tag. The [Build workflow](.github/workflows/build.yml) validates Python/JS, runs unit tests, builds `x20-control-center.zip`, and publishes the GitHub Release.

## Companion Plugin

- **[XDNA Omni](https://github.com/kdryja/xdna-omni)** — AMD XDNA 2 NPU-powered `720p → 1080p` temporal neural upscaling, `2× / 3× / 4×` optical-flow frame generation, and single-pass fused SR + FG for the ROG Xbox Ally X / X20 and other XDNA 2 Linux handhelds.

## License

[MIT License](LICENSE). Not affiliated with ASUS or Microsoft.
