<p align="center">
  <img src="docs/banner.svg" alt="X20 Control Center — All-in-One Hardware Decky Plugin for the ROG Xbox Ally X20" width="100%">
</p>

<p align="center">
  <a href="https://github.com/kdryja/x20-control-center/releases/latest"><img src="https://img.shields.io/github/v/release/kdryja/x20-control-center?style=flat-square&color=10b981" alt="Latest Release"></a>
  <a href="https://github.com/kdryja/x20-control-center/actions/workflows/build.yml"><img src="https://img.shields.io/github/actions/workflow/status/kdryja/x20-control-center/build.yml?style=flat-square" alt="Build Status"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-3b82f6?style=flat-square" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/Hardware-ROG%20Xbox%20Ally%20X20%20(RC74XA)-ef4444?style=flat-square" alt="ROG Xbox Ally X20">
</p>

<p align="center">
  <a href="#features">Features</a> ·
  <a href="#benchmarks--verification">Benchmarks</a> ·
  <a href="#install">Install</a> ·
  <a href="#replaces--auto-imports">Replaces</a> ·
  <a href="#optional-setup">Optional Setup</a> ·
  <a href="#hardware--protocol-notes">Hardware Notes</a>
</p>

An all-in-one [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) plugin for the **ASUS ROG Xbox Ally X20 (`RC74XA`)** on Linux.

Replaces `SimpleDeckyTDP`, `HueSync`, and `DeckyPlumber` (target switching) in one lightweight, zero-build Quick Access panel — while fixing X20 firmware bugs that break standard Linux tools: **real flat `7–35 W` TDP with auto fans**, a **working 80% EC charge limit**, **Armoury Crate Travel Mode (`65 W`)**, **both Aura stick rings + Xbox LED**, and **post-sleep stuck-fan recovery**.

> [!NOTE]
> Written and tested specifically for the **ROG Xbox Ally X20 (`RC74XA`)** on CachyOS Handheld Edition (`linux-ogc` 7.3.x, BIOS `RC74XA.303`, Decky Loader 3.x). Use at your own risk.

---

## Features

<p align="center">
  <img src="docs/features.svg" alt="X20 Control Center Subsystems Overview" width="100%">
</p>

---

## Benchmarks &amp; Verification

Measured on real **ROG Xbox Ally X20 (`RC74XA.303`)** hardware under sustained AVX2 load on battery:

<p align="center">
  <img src="docs/tdp_benchmark.svg" alt="Measured Sustained TDP on ROG Xbox Ally X20 and Verified Firmware Fixes" width="100%">
</p>

| Feature | Real X20 Status | Verified Result |
|---|---|---|
| **Flat TDP (`7–35 W`) &amp; Profiles** | Verified | `FTBL=3 + MPMD=1` holds **7.0 / 9.9 / 20.0 / 28.0 / 35.0 W** flat (zero boost, auto fans to ~4000 rpm); presets hold Silent (~14 W), Balanced (26→21→17 W), Turbo (36→30→25 W). |
| **80% Charge Limit** | Verified | Holds at 80% overnight on charger and resumes charging when turned off *(full reboot persistence not yet confirmed)*. |
| **Travel Mode (`65 W`)** | Verified | Eliminates 1 Hz connect/disconnect loops on a 100 W charger behind a dock *(65 W ceiling not watt-metered)*. |
| **Lights &amp; Sleep Pulse** | Verified | Both Aura stick rings follow colour/brightness/effects; Xbox LED toggles independently; sleep pulse restores after wake. |
| **Home WireGuard VPN** | Verified | Clean `nmcli` toggle + home/away detection tested over 5G hotspot streaming. |
| **Controller &amp; Vibration** | Verified / Partial | Xbox Elite ↔ DualSense Edge switching, Reconnect (~3 s), and `0–100%` rumble tested on X20; other targets &amp; dead-pad recovery simulated. |
| **Fans &amp; Wake Reset** | Verified / Partial | Custom curve changes measured RPM and hands back to auto cleanly; post-wake reset runs and settles at ~3000 rpm. |
| **CPU Boost &amp; Firmware Toggles** | Verified | CPU boost off drops max clock `3.3 → 2.0 GHz` at 15 W; controller power saving &amp; boot sound verified via readback. |
| **100% Once &amp; Speaker Sound** | Unit-tested | Verified against simulated hardware (`tests/`) and a PipeWire filter-chain harness. |

---

## Install

### Decky Loader (recommended)

1. In Decky, enable **Settings → General → Developer mode**.
2. In **Settings → Developer**, either:
   - choose **Install Plugin from URL** with:
     ```text
     https://github.com/kdryja/x20-control-center/releases/latest/download/x20-control-center.zip
     ```
   - or download `x20-control-center.zip` from [Releases](https://github.com/kdryja/x20-control-center/releases) and use **Install Plugin from ZIP File**.

Updating preserves all settings in `~/homebrew/settings/x20-control-center/`.

### CLI / From Source

```bash
git clone https://github.com/kdryja/x20-control-center.git
cd x20-control-center
sudo ./install.sh
# Optional: remove DeckyPlumber while keeping its settings for automatic import
sudo ./install.sh --replace-deckyplumber
```

<details>
<summary><strong>Upgrading from X20 Power (v0.2.x)</strong></summary>

Up to `v0.2.x`, this plugin was called **X20 Power**. X20 Control Center installs to `~/homebrew/plugins/x20-control-center` and automatically copies your settings from `~/homebrew/settings/x20-power/` on first start (leaving the old settings folder as a backup):

- **`install.sh`** removes `~/homebrew/plugins/x20-power` automatically.
- **ZIP / URL install:** uninstall **X20 Power** in Decky afterwards so the two plugins don't both write TDP and charge limits.

</details>

---

## Replaces &amp; Auto-Imports

On first launch, X20 Control Center imports existing settings automatically so you don't have to reconfigure your library:

| Previous Plugin | Imported Automatically | After Installing |
|---|---|---|
| **SimpleDeckyTDP** | Per-game battery &amp; AC TDP profiles | Uninstall SimpleDeckyTDP so they don't fight over TDP. |
| **HueSync** | Stick-ring colour, brightness, on/off | Uninstall HueSync so they don't fight over the rings. |
| **DeckyPlumber** | Default &amp; per-game controller targets | Untouched while DeckyPlumber is installed. Uninstall it (or pass `--replace-deckyplumber`) to hand over control. *(No button-mapping editor.)* |
| **X20 Power** *(v0.2.x)* | Per-game TDP &amp; charge limit | Uninstall X20 Power after ZIP/URL install (`install.sh` removes it automatically). |

### Requirements

- **Decky Loader 3.x** (`"flags": ["root"]`).
- **TDP, 80% Limit &amp; Travel Mode:** `asus-nb-wmi` with `CONFIG_DEBUG_FS=y` (`/sys/kernel/debug/asus-nb-wmi/`) + `asus-armoury` (`/sys/class/firmware-attributes/asus-armoury/`).
- **Lights:** `hid-asus-ally` (`linux-ogc` or upstreamed kernel) + HID interface `0b05:1b4c`.
- **Fans:** `asus_custom_fan_curve` (`asus-wmi`).
- **Controller:** [InputPlumber](https://github.com/ShadowBlip/InputPlumber) over D-Bus.
- **Home VPN *(optional)*:** NetworkManager (`nmcli`) + `wireguard-tools`.

---

## Optional Setup

<details>
<summary><strong>Home VPN (WireGuard via NetworkManager)</strong></summary>

The plugin never stores VPN keys or credentials — it toggles an existing NetworkManager WireGuard connection via `nmcli`:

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

</details>

<details>
<summary><strong>Speaker Sound (PipeWire Smart Filter Profiles)</strong></summary>

The **Speakers** section appears automatically once you drop one or more PipeWire filter-chain configs into:

```text
~/homebrew/settings/x20-control-center/sound/<id>.conf
```

Put `# name: Display Name` on line 1, and configure it as a WirePlumber smart filter (`filter.smart = true`) targeting the built-in speaker sink so headphones, HDMI, and Bluetooth stay untouched. Selecting **Plain** stops the filter process.

No default profile is bundled: the X20's two TAS2783 amplifiers already load ASUS's speaker tuning from `linux-firmware`, and ASUS's Dolby file for this model contains no speaker correction.

</details>

---

## Hardware &amp; Protocol Notes

Technical reference for the `RC74XA` firmware quirks this plugin works around (useful for Linux kernel / driver development):

<details>
<summary><strong>Why Standard Linux TDP Sliders Fail on X20 (<code>FTBL=3 + MPMD=1</code> &amp; <code>FMAE=1</code>)</strong></summary>

On BIOS `RC74XA.303`, standard `asus-armoury` (`ppt_pl1_spl` / `ppt_pl2_sppt` / `ppt_pl3_fppt`) and legacy `asus-nb-wmi` PPT writes are **completely ignored by the EC** whenever the thermal policy is in a preset profile (`FTBL ∈ {0, 1, 2}`) with automatic fans (`FMAE = 0`). Raising a standard slider past 19 W jumped straight to ASUS's Turbo curve (`36 → 30 → 25 W`).

Disassembling the `RC74XA.303` DSDT and testing under sustained load revealed the two EC modes that actually enforce custom PPT limits (`0x001200A3` SPL, `0x001200A0` SPPT, `0x001200C1` FPPT; bit 16 sets `EC0.MPMD`):

| EC State (`FTBL`, `FMAE`, `MPMD`) | Interface | Fans | Behaviour (measured on battery, `RC74XA.303`) |
|---|---|---|---|
| `FTBL ∈ {0,1,2}`, `FMAE=0`, `MPMD=0` | Standard `platform_profile` + `asus-armoury` | Auto | **PPT writes ignored** — preset curves only |
| **`FTBL=3`, `FMAE=0`, `MPMD=1`** | `DEVS 0x00120075 3` + `DEVS 0x001200C1/A0/A3 (0x10000 \| W)` | **Firmware Auto** | **Exact flat TDP `7–35 W`** (`7.0 / 9.9 / 20.0 / 28.0 / 35.0 W`, zero boost, even below `asus-armoury`'s 13/19 W floors; auto fans ramp smoothly) |
| **`FTBL ∈ {0,1,2}`, `FMAE=1`, `MPMD=0`** | Custom fan curve (`pwm1_enable=1` → `0x00110024`) + `asus-armoury` | Custom curve | **Exact custom TDP `7–35 W`** (Armoury Crate Manual Mode; mainline `asus-armoury.h` omits `.requires_fan_curve = true` for `RC74XA`) |
| `FTBL=3`, `FMAE=1`, `MPMD=1` | `DEVS 0x00120075 3` + custom fan curve + `DEVS` bit 16 | Custom curve | **Exact custom TDP `7–35 W`** with custom fan curve |
| `FTBL ∈ {0,1,2}`, `FMAE=1`, `MPMD=1` | Built-in profile + custom fan curve + `DEVS` bit 16 | Custom curve | Follows the built-in profile instead of stale manual limits |

In **Slider** mode, X20 Control Center uses `FTBL=3 + MPMD=1` (`SPL = SPPT = FPPT = W` for flat, boost-free power across `7–35 W` while keeping firmware auto fans). Without debugfs, it falls back to `platform_profile`-first `asus-armoury` writes. Default when unset: `15 W` battery, `35 W` AC (or `Balanced` / `Turbo` in **Profiles** mode).

</details>

<details>
<summary><strong>Why Standard Linux 80% Charge Limit Fails (<code>0x00120057</code>)</strong></summary>

Writing `/sys/class/power_supply/BAT1/charge_control_end_threshold` echoes the value back on the X20, but the battery still charges to 100%.

In the X20's ACPI tables, the WMI handler for `0x00120057` stores the byte in EC RAM and only issues the EC's apply command (`ECMD 0xA3`) when **bit 7 of the previous write** was set. The Linux driver only writes `0–100`, so `ECMD 0xA3` is never sent.

| Written via `asus-nb-wmi` debugfs (`0x00120057`) | Observed behaviour |
|---|---|
| Plain `90` *(what the kernel sends)* | No effect; charges to 100% |
| `0xDA` or `0xDF` *(bit 7 set)* | Stops charging |
| `0xDA` then `0x5A` *(flag, then plain 90)* | Charges from 78%, **stops at 80%** |
| `0xDF` then `0x5F` *(flag, then plain 95)* | Holds at 80% (even after replugging) |
| `0x64` (`100`) | Limit off; charging resumes within seconds |

The EC only supports **80% or no limit**. The plugin writes `0xD0` then `0x50` for **80%**, and `0x64` for **off**, after which `_BST` reports `"Not charging"` cleanly.

</details>

<details>
<summary><strong>Travel Mode (<code>0x00090034</code>)</strong></summary>

Found by dumping every side-effect-free WMI getter in Windows while toggling Travel Mode in Armoury Crate SE (see [`docs/travel-mode-reads.txt`](docs/travel-mode-reads.txt)):
- `DEVS` writes EC bit `TRED` (ERAM offset `0xA1`, bit 2).
- `DSTS` reads EC bit `TRSA` (ERAM offset `0xA1`, bit 6).
- Persists across reboots.

</details>

<details>
<summary><strong>Lights (Aura Stick Rings &amp; Xbox Button HID Protocol)</strong></summary>

**Stick rings:** Uses Aura feature report `5a b3 00 <effect> R G B <speed> <direction>` (`zone 0` = both rings; effects `00` static, `01` breathing, `02` colour cycle, `03` rainbow, `0a` strobe; speeds `e1`/`eb`/`f5`; direction `01`/`00`) followed by `5a b5`, sending `5a b4` (apply) only at startup, wake, and effect changes to avoid unnecessary flash writes. Animated effects dim via hardware level `5d ba c5 c4 <0–3>` while static scales in software at level 3.

The kernel LED device (`/sys/class/leds/ally:rgb:joystick_rings`) is bypassed because its per-zone report (`5a d1 08 0c`) only lights the left ring on the X20 ([`ally-x20-steamos` — Solid dropout](https://github.com/cchulo/ally-x20-steamos/blob/main/patches/kernel/README-hid.md#solid-dropout)).

**Xbox button LED &amp; sleep pulse:** Green-only LED on HID interface `0b05:1b4c` (report ID `0x5a`), documented by [`ally-x20-steamos`](https://github.com/cchulo/ally-x20-steamos/blob/main/docs/xbox-led-capture.md):

| Setting | Report | Bytes *(padded to 64 bytes)* |
|---|---|---|
| On/off &amp; power mask | feature | `5a d1 09 01 <mask>` — boot `0x01`, awake `0x02`, sleep `0x04`, shutdown `0x08`, Xbox LED `0x10` |
| Breathing | feature | `5a d1 21 02 <0\|1> 08` |
| Brightness (`0–3`) | output | `5d d1 20 01 <level>` |

The sleep bit (`0x04`) controls Armoury Crate's **Pulse while asleep on charger** and stays in sync with `hid-asus-ally`'s `sleep_animation` sysfs attribute. Lights are reapplied on startup, wake, and controller reprobe (volatile writes only).

</details>

<details>
<summary><strong>Fans, Post-Sleep Recovery &amp; Controller (<code>InputPlumber</code>)</strong></summary>

**Fans:** After sleep, the X20 EC can remain stuck at an outdated high fan speed on a cool chip (the OGC kernel workaround only targets `RC73XA`). On each wake — and up to 3× per wake if fans stay > 4800 rpm for 20 s with CPU < 55 °C — the plugin applies a temporary curve for 4 seconds to reset EC fan control, then hands control back to firmware.

Because the factory curve reported by the X20 is malformed (GPU temps all `0`, top four CPU temps `255`), custom curves enforce safety floors (`3%` @ 55 °C, `15%` @ 65 °C, `35%` @ 75 °C, `60%` @ 85 °C). Measured CPU fan duty vs speed:

| Duty | 0% | 1–6% | 10% | 15% | 25% | 40% | 60% | 85% |
|---|---|---|---|---|---|---|---|---|
| **RPM** | off | 3000 | 3300 | 3500 | 3900 | 4400 | 5250 | 6150 |

**Controller (`InputPlumber`):** Sets the InputPlumber target device over D-Bus (global and per-game). Works around [InputPlumber#859](https://github.com/ShadowBlip/InputPlumber/issues/859) by detecting missing Xbox targets and reattaching a new virtual gamepad (falling back to restarting InputPlumber at most 3× in 15 min).

Fan reset &amp; dead-controller recovery concepts adapted from lonsdaleite's Ally Fix and bassobr's [Decky-Ally-Companion](https://github.com/bassobr/Decky-Ally-Companion) (MIT).

</details>

<details>
<summary><strong>Development &amp; Releasing</strong></summary>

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
- **Releasing:** Bump `version` in `package.json`, commit, and push a matching `vX.Y.Z` tag. The [Build workflow](.github/workflows/build.yml) runs tests, builds `x20-control-center.zip`, attaches GitHub build provenance attestation (`actions/attest@v4`), and publishes the GitHub Release.

</details>

---

## Companion Plugin

- **[XDNA Omni](https://github.com/kdryja/xdna-omni)** — AMD XDNA 2 NPU-powered `540p/576p/720p → 1080p` temporal neural upscaling, `2× / 3× / 4×` optical-flow frame generation, and single-pass fused SR + FG for the ROG Xbox Ally X / X20 and other XDNA 2 Linux handhelds.

## License

[MIT License](LICENSE). Not affiliated with ASUS or Microsoft.
