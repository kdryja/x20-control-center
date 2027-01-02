<p align="center">
  <img src="docs/banner.png" alt="X20 Control Center — ROG Xbox Ally X20 Linux Decky Plugin" width="100%">
</p>

<p align="center">
  <a href="https://github.com/kdryja/x20-control-center/releases/latest"><img src="https://img.shields.io/github/v/release/kdryja/x20-control-center?style=flat-square&color=10b981" alt="Latest Release"></a>
  <a href="https://github.com/kdryja/x20-control-center/actions/workflows/build.yml"><img src="https://img.shields.io/github/actions/workflow/status/kdryja/x20-control-center/build.yml?style=flat-square" alt="Build Status"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-3b82f6?style=flat-square" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/Board-RC74XA%20(Ally%20X20)-334155?style=flat-square" alt="Board RC74XA">
</p>

<p align="center">
  <a href="#why-this-exists">Why This Exists</a> ·
  <a href="#also-included">Also Included</a> ·
  <a href="#install">Install</a> ·
  <a href="#replaces--auto-imports">Replaces</a> ·
  <a href="#requirements">Requirements</a> ·
  <a href="#technical--hardware-notes">Hardware Notes</a>
</p>

A [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) plugin for the **ASUS ROG Xbox Ally X20 (`RC74XA`)** on Linux.

**Currently the only Decky plugin where the TDP slider actually works on the X20.** Other Linux TDP tools write `asus-armoury` PPT values that the X20 EC silently ignores on auto fans. X20 Control Center uses the EC's `FTBL=3 + MPMD=1` mode for flat `7–35 W` power with firmware auto fans, and also fixes the broken 80% charge limit, right-stick RGB dropout, Travel Mode, and stuck post-sleep fans.

> [!NOTE]
> Built and tested for the **ROG Xbox Ally X20 (`RC74XA`)** on CachyOS Handheld Edition (`linux-ogc` 7.3.x, BIOS `RC74XA.303`, Decky Loader 3.x). Use at your own risk.

---

## Why This Exists

| Feature | Other Linux / Decky tools on X20 | X20 Control Center |
|---|---|---|
| **TDP slider** | `SimpleDeckyTDP` and `asus-armoury` PPT writes are ignored by the EC on auto fans (falls back to ASUS Silent / Balanced / Turbo boost curves) | Flat **`7–35 W`** per-game (battery &amp; AC) with zero boost and firmware auto fans (`FTBL=3 + MPMD=1`), plus Profiles or Off |
| **80% charge limit** | `charge_control_end_threshold` echoes `80`, battery still charges to 100% | Sends the EC's bit-7 apply sequence (`0x00120057`), actually stops at 80% (+ Charge to 100% once) |
| **Travel Mode (65 W)** | Windows Armoury Crate SE only; 100 W docks can 1 Hz disconnect-loop | Direct EC toggle (`0x00090034`), persists across reboots |
| **Aura RGB &amp; Xbox LED** | Kernel LED sysfs (`HueSync`) only lights the left ring; Xbox LED wakes dark | Direct HID (`0b05:1b4c`) drives both rings, effects, Xbox LED, and charger sleep pulse |
| **Post-sleep fans** | OGC kernel workaround only targets `RC73XA`, leaving X20 fans stuck loud | Automatic wake reset + optional custom fan curve with safety floors |

---

## Also Included

Replaces `SimpleDeckyTDP`, `HueSync`, and `DeckyPlumber` (target switching) in a single zero-build Quick Access panel:

- **Controller &amp; rumble:** Global and per-game [InputPlumber](https://github.com/ShadowBlip/InputPlumber) target switching, **Reconnect**, dead-controller recovery, `0–100%` vibration slider, and buzz test.
- **Home VPN:** On-demand NetworkManager WireGuard toggle (`nmcli`) with home-router detection and live Sunshine/Apollo reachability probe while the panel is open.
- **Speakers &amp; firmware:** PipeWire smart filter-chain speaker profiles, CPU boost (`On` / `Off on battery` / `Off`), controller sleep power saving, boot sound, daily battery health log, and ASUS BIOS update check.

---

## Install

### Decky Loader (recommended)

1. Enable **Settings → General → Developer mode** in Decky.
2. In **Settings → Developer**, either:
   - use **Install Plugin from URL** with:
     ```text
     https://github.com/kdryja/x20-control-center/releases/latest/download/x20-control-center.zip
     ```
   - or download `x20-control-center.zip` from [Releases](https://github.com/kdryja/x20-control-center/releases) and use **Install Plugin from ZIP File**.

Updates preserve all settings in `~/homebrew/settings/x20-control-center/`.

### CLI / From Source

```bash
git clone https://github.com/kdryja/x20-control-center.git
cd x20-control-center
sudo ./install.sh
# Or also remove DeckyPlumber while keeping its settings for import:
sudo ./install.sh --replace-deckyplumber
```

<details>
<summary>Upgrading from X20 Power (v0.2.x)</summary>

Up to `v0.2.x`, this plugin was named **X20 Power**. First launch copies settings from `~/homebrew/settings/x20-power/` automatically (leaving the old folder as backup). `install.sh` removes the old plugin automatically; after a ZIP/URL install, uninstall **X20 Power** in Decky so both plugins don't write TDP and charge limits.

</details>

---

## Replaces &amp; Auto-Imports

Existing profiles are imported on first launch:

| Previous Plugin | Imported | Next Step |
|---|---|---|
| **SimpleDeckyTDP** | Per-game battery &amp; AC TDP | Uninstall afterwards so it doesn't fight over TDP |
| **HueSync** | Stick-ring colour, brightness, on/off | Uninstall afterwards so it doesn't fight over the rings |
| **DeckyPlumber** | Default &amp; per-game controller targets | Untouched while installed; uninstall or pass `--replace-deckyplumber` to switch *(no button-mapping editor)* |
| **X20 Power** *(v0.2.x)* | Per-game TDP &amp; charge limit | Uninstall after ZIP/URL install |

---

## Requirements

- **Decky Loader 3.x** (`"flags": ["root"]`).
- **TDP, 80% limit &amp; Travel Mode:** `asus-nb-wmi` with `CONFIG_DEBUG_FS=y` (`/sys/kernel/debug/asus-nb-wmi/`) and `asus-armoury` (`/sys/class/firmware-attributes/asus-armoury/`).
- **Lights:** `hid-asus-ally` (`linux-ogc` or upstreamed kernel) and HID interface `0b05:1b4c`.
- **Fans:** `asus_custom_fan_curve` (`asus-wmi`).
- **Controller:** [InputPlumber](https://github.com/ShadowBlip/InputPlumber) over D-Bus.
- **Home VPN *(optional)*:** NetworkManager (`nmcli`) and `wireguard-tools`.

---

## Technical &amp; Hardware Notes

<details>
<summary><strong>Verification status on real X20 hardware</strong></summary>

| Feature | Tested on X20? | Notes |
|---|---|---|
| **TDP (`7–35 W` &amp; profiles)** | Yes | Sustained AVX2 on battery (`RC74XA.303`): `FTBL=3 + MPMD=1` holds **7.0 / 9.9 / 20.0 / 28.0 / 35.0 W** flat (zero boost, auto fans to ~4000 rpm). Built-in profiles: Silent ~14 W, Balanced 26→21→17 W, Turbo 36→30→25 W. |
| **80% charge limit** | Yes | Holds at 80% overnight on charger and resumes charging when off. Full reboot hold not yet confirmed. |
| **Travel Mode** | Yes | Stops 1 Hz connect/disconnect loops on a 100 W charger behind a dock. Exact 65 W ceiling not watt-metered. |
| **Lights &amp; sleep pulse** | Yes | Both rings follow colour/brightness/effects; Xbox LED toggles independently; sleep pulse restores after wake. |
| **Home VPN** | Yes | Tested over 5G hotspot streaming from PC; clean toggle and home/away detection. |
| **Controller &amp; rumble** | Partial | Xbox Elite ↔ DualSense Edge switching, Reconnect (~3 s), and `0–100%` vibration tested on X20. Other targets and dead-pad recovery simulated. |
| **Fans** | Partial | Custom curve changes RPM and returns to auto cleanly; post-wake reset runs and settles at ~3000 rpm. |
| **CPU boost &amp; firmware** | Yes | CPU boost off drops max clock `3.3 → 2.0 GHz` at 15 W; controller sleep saving and boot sound verified by readback. |
| **100% once &amp; speaker EQ** | Unit-tested | Tested against simulated hardware (`tests/`) and a PipeWire test harness. |

</details>

<details>
<summary><strong>Optional setup: Home VPN &amp; Speaker Sound</strong></summary>

#### Home VPN

No keys or credentials are stored — the plugin toggles an existing NetworkManager WireGuard connection via `nmcli`:

```bash
sudo nmcli connection import type wireguard file wg_home.conf
sudo nmcli connection modify wg_home connection.id "Home VPN" connection.autoconnect no
```

Status probes only run while the Quick Access panel is open and VPN is on. Optional `"vpn"` keys in `~/homebrew/settings/x20-control-center/settings.json`:

| Key | Default | Purpose |
|---|---|---|
| `connection` | `"Home VPN"` | NetworkManager connection name |
| `stream_host` | `""` | `"address:port"` of a Sunshine / Apollo / Vibepollo host (HTTP port, usually `47989`) |
| `home_gateways` | `[]` | Home router MACs (managed via the panel's **I'm at home** toggle) |

With `wireguard-tools` installed, the latest handshake distinguishes *"streaming PC not answering"* from *"VPN server not answering"*.

#### Speaker Sound

The **Speakers** section appears once you drop PipeWire filter-chain configs into `~/homebrew/settings/x20-control-center/sound/<id>.conf`. Put `# name: Display Name` on line 1 and set `filter.smart = true` targeting the built-in speaker sink so headphones, HDMI, and Bluetooth stay untouched. **Plain** stops the filter process.

No default profile is bundled: the X20's two TAS2783 amplifiers already load ASUS's speaker tuning from `linux-firmware`, and ASUS's Dolby file for this model contains no speaker correction.

</details>

<details>
<summary><strong>Why standard Linux TDP sliders fail on X20 (<code>FTBL=3 + MPMD=1</code> &amp; <code>FMAE=1</code>)</strong></summary>

On BIOS `RC74XA.303`, standard `asus-armoury` (`ppt_pl1_spl` / `ppt_pl2_sppt` / `ppt_pl3_fppt`) and legacy `asus-nb-wmi` PPT writes are **ignored by the EC** whenever the thermal policy is a preset profile (`FTBL ∈ {0, 1, 2}`) with automatic fans (`FMAE = 0`). Raising a standard slider past 19 W jumps straight to ASUS Turbo (`36 → 30 → 25 W`).

Disassembling the `RC74XA.303` DSDT and testing under sustained load showed two EC modes that actually enforce custom PPT (`0x001200A3` SPL, `0x001200A0` SPPT, `0x001200C1` FPPT; bit 16 sets `EC0.MPMD`):

| EC State (`FTBL`, `FMAE`, `MPMD`) | Interface | Fans | Behaviour (battery, `RC74XA.303`) |
|---|---|---|---|
| `FTBL ∈ {0,1,2}`, `FMAE=0`, `MPMD=0` | `platform_profile` + `asus-armoury` | Auto | **PPT writes ignored** — preset curves only |
| **`FTBL=3`, `FMAE=0`, `MPMD=1`** | `DEVS 0x00120075 3` + `DEVS 0x001200C1/A0/A3 (0x10000 \| W)` | **Firmware Auto** | **Exact flat TDP `7–35 W`** (`7.0 / 9.9 / 20.0 / 28.0 / 35.0 W`, zero boost, even below `asus-armoury`'s 13/19 W floors) |
| **`FTBL ∈ {0,1,2}`, `FMAE=1`, `MPMD=0`** | Custom fan curve (`pwm1_enable=1` → `0x00110024`) + `asus-armoury` | Custom curve | **Exact custom TDP `7–35 W`** (mainline `asus-armoury.h` omits `.requires_fan_curve = true` for `RC74XA`) |
| `FTBL=3`, `FMAE=1`, `MPMD=1` | `DEVS 0x00120075 3` + custom fan curve + `DEVS` bit 16 | Custom curve | **Exact custom TDP `7–35 W`** with custom fan curve |
| `FTBL ∈ {0,1,2}`, `FMAE=1`, `MPMD=1` | Built-in profile + custom fan curve + `DEVS` bit 16 | Custom curve | Follows built-in profile instead of stale manual limits |

In **Slider** mode, the plugin uses `FTBL=3 + MPMD=1` (`SPL = SPPT = FPPT = W`) and falls back to `platform_profile`-first `asus-armoury` writes if debugfs is absent. Defaults: `15 W` battery, `35 W` AC (or `Balanced` / `Turbo` in **Profiles** mode).

</details>

<details>
<summary><strong>Why standard Linux 80% charge limit fails (<code>0x00120057</code>) &amp; Travel Mode (<code>0x00090034</code>)</strong></summary>

#### 80% Charge Limit (`0x00120057`)

Writing `/sys/class/power_supply/BAT1/charge_control_end_threshold` echoes the value back on the X20, but the battery still charges to 100%. The ACPI WMI handler only issues `ECMD 0xA3` when **bit 7 of the previous write** was set; Linux only writes `0–100`.

| Written via `asus-nb-wmi` debugfs (`0x00120057`) | Observed behaviour |
|---|---|
| Plain `90` *(kernel write)* | No effect; charges to 100% |
| `0xDA` or `0xDF` *(bit 7 set)* | Stops charging |
| `0xDA` then `0x5A` *(flag, then 90)* | Charges from 78%, **stops at 80%** |
| `0xDF` then `0x5F` *(flag, then 95)* | Holds at 80% (even after replugging) |
| `0x64` (`100`) | Limit off; charging resumes within seconds |

The EC only supports **80% or off**. The plugin writes `0xD0` then `0x50` for **80%**, and `0x64` for **off**.

#### Travel Mode (`0x00090034`)

Found by dumping side-effect-free Windows WMI getters while toggling Travel Mode in Armoury Crate SE ([`docs/travel-mode-reads.txt`](docs/travel-mode-reads.txt)):
- `DEVS` writes EC bit `TRED` (ERAM `0xA1`, bit 2).
- `DSTS` reads EC bit `TRSA` (ERAM `0xA1`, bit 6).
- Persists across reboots.

</details>

<details>
<summary><strong>Lights HID protocol (<code>0b05:1b4c</code>), Fans &amp; InputPlumber</strong></summary>

#### Lights

**Stick rings:** Aura feature report `5a b3 00 <effect> R G B <speed> <direction>` (`zone 0` = both rings; effects `00` static, `01` breathing, `02` colour cycle, `03` rainbow, `0a` strobe; speeds `e1`/`eb`/`f5`; direction `01`/`00`) followed by `5a b5`, sending `5a b4` only at startup, wake, and effect changes. Animated effects dim via `5d ba c5 c4 <0–3>`; static scales in software at level 3. Kernel LED sysfs (`/sys/class/leds/ally:rgb:joystick_rings`) is bypassed because `5a d1 08 0c` only lights the left ring ([`ally-x20-steamos` — Solid dropout](https://github.com/cchulo/ally-x20-steamos/blob/main/patches/kernel/README-hid.md#solid-dropout)).

**Xbox LED &amp; sleep pulse:** Green-only LED on `0b05:1b4c` (report `0x5a`, [`ally-x20-steamos`](https://github.com/cchulo/ally-x20-steamos/blob/main/docs/xbox-led-capture.md)):

| Setting | Report | Bytes *(padded to 64 bytes)* |
|---|---|---|
| On/off &amp; power mask | feature | `5a d1 09 01 <mask>` — boot `0x01`, awake `0x02`, sleep `0x04`, shutdown `0x08`, Xbox LED `0x10` |
| Breathing | feature | `5a d1 21 02 <0\|1> 08` |
| Brightness (`0–3`) | output | `5d d1 20 01 <level>` |

Sleep bit `0x04` controls **Pulse while asleep on charger** and stays synced with `hid-asus-ally`'s `sleep_animation` sysfs. Reapplied on startup, wake, and controller reprobe (volatile writes only).

#### Fans &amp; Controller

**Fans:** On wake — and up to 3× if fans stay > 4800 rpm for 20 s with CPU < 55 °C — applies a 4 s temporary curve to reset stuck EC fan state, then returns to auto. Because the X20's factory curve is malformed (GPU temps `0`, top four CPU temps `255`), custom curves enforce safety floors (`3%` @ 55 °C, `15%` @ 65 °C, `35%` @ 75 °C, `60%` @ 85 °C). Measured CPU fan duty vs speed:

| Duty | 0% | 1–6% | 10% | 15% | 25% | 40% | 60% | 85% |
|---|---|---|---|---|---|---|---|---|
| **RPM** | off | 3000 | 3300 | 3500 | 3900 | 4400 | 5250 | 6150 |

**Controller:** Switches [InputPlumber](https://github.com/ShadowBlip/InputPlumber) target over D-Bus and works around [InputPlumber#859](https://github.com/ShadowBlip/InputPlumber/issues/859) by reattaching missing virtual Xbox targets (restarting InputPlumber at most 3× in 15 min). Fan reset and dead-controller recovery adapted from lonsdaleite's Ally Fix and bassobr's [Decky-Ally-Companion](https://github.com/bassobr/Decky-Ally-Companion) (MIT).

</details>

<details>
<summary><strong>Development &amp; releasing</strong></summary>

- **Zero-build frontend:** `dist/index.js` is a plain ES module using `window.SP_REACT` and `window.DFL` (`package.json` must keep `"type": "module"`).
- **Validate locally:**
  ```bash
  python3 -m py_compile main.py py_modules/x20cc/*.py
  python3 -m unittest discover -s tests -v
  node --check dist/index.js
  python3 tools/build_zip.py
  ```
- **On-device JS check:** `python3 tools/cdp_compile.py dist/index.js` (Steam CEF port `8080`).
- **Windows WMI reader:** `tools/x20-wmi-read.ps1`.
- **Release:** Bump `version` in `package.json`, commit, and push tag `vX.Y.Z`. [`.github/workflows/build.yml`](.github/workflows/build.yml) runs tests, builds and attests `x20-control-center.zip`, and publishes the GitHub Release.

</details>

---

## Companion Plugin

- **[XDNA Omni](https://github.com/kdryja/xdna-omni)** — AMD XDNA 2 NPU-powered `540p/576p/720p → 1080p` upscaling, `2× / 3× / 4×` frame generation, and single-pass fused SR + FG for XDNA 2 Linux handhelds.

## License

[MIT License](LICENSE). Not affiliated with ASUS or Microsoft.
