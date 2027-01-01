// X20 Control Center (was X20 Power) — hand-written Decky frontend (no build step).
// Uses the globals Decky Loader provides: window.SP_REACT, window.DFL and the loader API.
const manifest = { name: "X20 Control Center" };
const API_VERSION = 2;
const internalAPIConnection = window.__DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit;
if (!internalAPIConnection) {
    throw new Error("[X20 Control Center] Decky loader API not initialised");
}
let api;
try {
    api = internalAPIConnection.connect(API_VERSION, manifest.name);
} catch {
    api = internalAPIConnection.connect(1, manifest.name);
}
const callable = api.callable;
const definePlugin = (fn) => (...args) => fn(...args);

const React = window.SP_REACT;
const DFL = window.DFL;
const h = React.createElement;

const getState = callable("get_state");
const setChargeLimit = callable("set_charge_limit");
const setTravelMode = callable("set_travel_mode");
const setGame = callable("set_game");
const setTdp = callable("set_tdp");
const setTdpMode = callable("set_tdp_mode");
const setPowerProfile = callable("set_power_profile");
const resume = callable("resume");
const setLights = callable("set_lights");
const setVpn = callable("set_vpn");
const setHomeNetwork = callable("set_home_network");
const setChargeOnce = callable("set_charge_once");
const setFans = callable("set_fans");
const resetFans = callable("reset_fans");
const setController = callable("set_controller");
const reconnectController = callable("reconnect_controller");
const setSound = callable("set_sound");
const setVibration = callable("set_vibration");
const testVibration = callable("test_vibration");
const setCpuBoost = callable("set_cpu_boost");
const setFirmware = callable("set_firmware");
const checkBios = callable("check_bios");

// Which folded sections are open; kept while Steam runs, so the panel reopens the way you left it.
const openSections = {};

function currentGame() {
    const app = DFL.Router && DFL.Router.MainRunningApp;
    return {
        id: app && app.appid ? String(app.appid) : "default",
        name: (app && app.display_name) || "",
    };
}

function statusLine(st) {
    if (!st) return "…";
    const parts = [`${st.capacity ?? "?"}%`, st.status ?? "?"];
    if (st.current_ma) parts.push(`${(st.current_ma / 1000).toFixed(1)} A`);
    if (st.charger_w) parts.push(`${st.charger_w} W charger`);
    return parts.join(" · ");
}

function vpnLine(v) {
    if (v.message) return v.message;
    if (!v.active) return v.at_home ? "Not needed at home" : null;
    const p = v.probe;
    if (!p) return "Connecting…";
    if (p.stream === true) return "Connected · PC is on";
    const linked = p.handshake_s != null && p.handshake_s < 180;
    if (p.stream === false) return linked ? "Connected · PC not answering" : "VPN server not answering";
    return linked ? "Connected" : "On";
}

function tdpContext(t) {
    const who = t.game_id === "default" ? "Default" : (t.game_name || `App ${t.game_id}`);
    const where = t.source === "ac" ? "charger" : "battery";
    const own = t.game_id === "default" || t.own ? "" : " · default";
    return `${who} · ${where}${own}`;
}

const TDP_MODE_OPTIONS = [
    { data: "slider", label: "Slider" },
    { data: "profiles", label: "Profiles" },
    { data: "off", label: "Off" },
];
const POWER_PROFILE_OPTIONS = [
    { data: "quiet", label: "Silent" },
    { data: "balanced", label: "Balanced" },
    { data: "performance", label: "Turbo" },
];
const PROFILE_LABELS = { quiet: "Silent", "low-power": "Silent", balanced: "Balanced", performance: "Turbo" };

function limitsLine(t) {
    const l = t.limits || {};
    const apu = t.apu_w == null ? "" : ` · APU ${t.apu_w} W`;
    if (t.mode === "profiles") {
        return `${PROFILE_LABELS[t.platform_profile] || PROFILE_LABELS[t.profile] || t.profile}${apu}`;
    }
    if (t.flat) return `${l.ppt_pl1_spl} W flat${apu}`;
    return `${l.ppt_pl1_spl} / ${l.ppt_pl2_sppt} / ${l.ppt_pl3_fppt} W${apu}`;
}

function hsvColor(hue, saturation) {
    const s = saturation / 100;
    const f = (n) => {
        const k = (n + hue / 60) % 6;
        return Math.round(255 * (1 - s * Math.max(0, Math.min(k, 4 - k, 1))));
    };
    return `rgb(${f(5)}, ${f(3)}, ${f(1)})`;
}

function swatch(color) {
    return h("span", {
        style: {
            display: "inline-block", width: "0.9em", height: "0.9em", borderRadius: "50%",
            background: color, verticalAlign: "middle", marginRight: "0.4em",
            border: "1px solid rgba(255, 255, 255, 0.4)",
        },
    });
}

// A slider whose saves are debounced. It holds the position you chose until the save for your
// latest move lands, so a save finishing mid-adjustment can't snap it back (fixed in 0.2.1).
// `gen` is shared by every control: it changes on every move and every save, and a status poll
// or a save that was in flight across such a change doesn't overwrite newer state.
function useDraftSlider(send, gen, setSt, setErr, refresh) {
    const [draft, setDraft] = React.useState(null);
    const timer = React.useRef(null);
    const moves = React.useRef(0);
    React.useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);
    const onChange = (value) => {
        const move = ++moves.current;
        gen.current++;
        setDraft(value);
        if (timer.current) clearTimeout(timer.current);
        timer.current = setTimeout(async () => {
            timer.current = null;
            const started = ++gen.current;
            let next = null;
            let error = null;
            try {
                next = await send(value);
            } catch (e) {
                error = String(e);
            }
            const untouched = gen.current === started;
            gen.current++;
            if (move !== moves.current) return;  // moved on meanwhile; the newer save takes over
            if (next && untouched) setSt(next);
            else if (next) refresh();             // something else changed meanwhile; fetch fresh state
            setErr(error);
            setDraft(null);
        }, 400);
    };
    return [draft, onChange];
}

const sendLights = (group, key) => (value) => setLights({ [group]: { [key]: value } });

const RING_EFFECTS = [
    { data: "static", label: "Static" },
    { data: "breathe", label: "Breathing" },
    { data: "strobe", label: "Strobe" },
    { data: "cycle", label: "Colour cycle" },
    { data: "rainbow", label: "Rainbow" },
];
const RING_SPEEDS = ["slow", "medium", "fast"];
const sendRingSpeed = (value) => setLights({ rings: { speed: RING_SPEEDS[value - 1] || "medium" } });
const notches3 = (a, b, c) => [
    { notchIndex: 0, label: a, value: 1 },
    { notchIndex: 1, label: b, value: 2 },
    { notchIndex: 2, label: c, value: 3 },
];

const row = (key, el) => h(DFL.PanelSectionRow, { key }, el);

// A section behind one button; the line under it is live status only.
function Fold({ id, title, summary, children }) {
    const [open, setOpen] = React.useState(!!openSections[id]);
    return h(DFL.PanelSection, null,
        row("fold", h(DFL.ButtonItem, {
            layout: "below",
            description: open ? null : summary,
            onClick: () => { openSections[id] = !open; setOpen(!open); },
        }, `${title} ${open ? "▴" : "▾"}`)),
        open ? children : null);
}

// One slider per curve point. A component of its own, so each has its own draft state.
function CurvePoint({ index, fans, slider }) {
    const [draft, onChange] = slider((value) => {
        const curve = [...fans.curve];
        curve[index] = value;
        // Later points can't be lower, so push them up; the backend enforces the same.
        for (let i = index + 1; i < curve.length; i++) curve[i] = Math.max(curve[i], value);
        for (let i = index - 1; i >= 0; i--) curve[i] = Math.min(curve[i], value);
        return setFans({ curve });
    });
    return row(`p${index}`, h(DFL.SliderField, {
        label: `${fans.curve_temps[index]} °C`,
        value: draft ?? fans.curve[index], min: fans.curve_floor[index], max: 100, step: 1,
        showValue: true, valueSuffix: "%", onChange,
    }));
}

function fansLine(f) {
    const rpm = (f.rpm || []).filter((r) => r >= 0).join(" / ");
    return [rpm ? `${rpm} rpm` : "no fan reading", f.temp == null ? null : `${f.temp} °C`].filter(Boolean).join(" · ");
}

function biosLine(b) {
    if (!b.newest) return `Installed: ${b.installed || "?"}`;
    if (b.newest.error) return b.newest.error;
    return Number(b.newest.version) > Number(b.installed)
        ? `${b.newest.version} available (installed: ${b.installed})`
        : `${b.installed} is the newest`;
}

const BOOST_OPTIONS = [
    { data: "on", label: "On" },
    { data: "battery", label: "Off on battery" },
    { data: "off", label: "Off" },
];

function Content() {
    const [st, setSt] = React.useState(null);
    const [busy, setBusy] = React.useState(false);
    const [err, setErr] = React.useState(null);
    const gen = React.useRef(0);

    const refresh = async () => {
        const started = gen.current;
        try {
            const next = await getState();
            if (started !== gen.current) return;  // something changed meanwhile; the next poll catches up
            setSt(next);
            setErr(null);
        } catch (e) {
            setErr(String(e));
        }
    };

    React.useEffect(() => {
        refresh();
        const t = setInterval(refresh, 3000);
        return () => clearInterval(t);
    }, []);

    const run = (fn) => async (value) => {
        gen.current++;
        setBusy(true);
        try {
            const next = await fn(value);
            gen.current++;
            setSt(next);
            setErr(null);
        } catch (e) {
            setErr(String(e));
        } finally {
            setBusy(false);
        }
    };

    const slider = (send) => useDraftSlider(send, gen, setSt, setErr, refresh);
    const [tdpDraft, onTdp] = slider(setTdp);
    const [hueDraft, onHue] = slider(sendLights("rings", "hue"));
    const [satDraft, onSat] = slider(sendLights("rings", "saturation"));
    const [ringDraft, onRingBrightness] = slider(sendLights("rings", "brightness"));
    const [levelDraft, onLevel] = slider(sendLights("xbox_light", "level"));
    const [speedDraft, onSpeed] = slider(sendRingSpeed);
    const [strengthDraft, onStrength] = slider((v) => setVibration({ strength: v }));

    const t = st && st.tdp;
    const tdpMode = (t && t.mode) || "slider";
    const tdpSection = t && t.supported
        ? h(DFL.PanelSection, { title: "TDP" },
            row("tdp-mode", h(DFL.DropdownItem, {
                label: "Mode",
                description: tdpMode === "off" && t.apu_w != null ? `APU ${t.apu_w} W` : null,
                rgOptions: TDP_MODE_OPTIONS,
                selectedOption: tdpMode,
                disabled: busy,
                onChange: (opt) => run(setTdpMode)(opt.data),
            })),
            tdpMode === "slider" ? row("tdp-slider", h(DFL.SliderField, {
                label: "TDP",
                description: tdpContext(t),
                value: tdpDraft ?? t.value,
                min: t.min,
                max: t.max,
                step: 1,
                showValue: true,
                valueSuffix: " W",
                onChange: onTdp,
            })) : null,
            tdpMode === "profiles" ? row("tdp-profile", h(DFL.DropdownItem, {
                label: "Profile",
                description: tdpContext(t),
                rgOptions: POWER_PROFILE_OPTIONS,
                selectedOption: t.profile || "balanced",
                disabled: busy,
                onChange: (opt) => run(setPowerProfile)(opt.data),
            })) : null,
            tdpMode !== "off" ? row("tdp-now", h(DFL.Field, {
                label: tdpMode === "slider" ? "Limits" : "Now",
                focusable: true,
            }, limitsLine(t))) : null)
        : null;

    const lt = st && st.lights;
    let lightsSection = null;
    if (lt) {
        const rings = lt.rings;
        const xbox = lt.xbox_light;
        const hue = hueDraft ?? rings.hue;
        const sat = satDraft ?? rings.saturation;
        const effect = rings.effect || "static";
        const animated = effect !== "static";
        const coloured = effect === "static" || effect === "breathe" || effect === "strobe";
        const speedIndex = RING_SPEEDS.indexOf(rings.speed) + 1 || 2;
        const ringRows = rings.enabled && lt.pad_present ? [
            h(DFL.PanelSectionRow, { key: "effect" },
                h(DFL.DropdownItem, {
                    label: "Effect",
                    rgOptions: RING_EFFECTS,
                    selectedOption: effect,
                    disabled: busy,
                    onChange: (opt) => run((v) => setLights({ rings: { effect: v } }))(opt.data),
                })),
            coloured ? h(DFL.PanelSectionRow, { key: "hue" },
                h(DFL.SliderField, {
                    label: "Colour",
                    description: h("span", null, swatch(hsvColor(hue, sat)), `Hue ${hue}°`),
                    value: hue, min: 0, max: 359, step: 1,
                    onChange: onHue,
                })) : null,
            coloured ? h(DFL.PanelSectionRow, { key: "sat" },
                h(DFL.SliderField, {
                    label: "Saturation", value: sat, min: 0, max: 100, step: 1,
                    showValue: true, valueSuffix: "%", onChange: onSat,
                })) : null,
            h(DFL.PanelSectionRow, { key: "bright" },
                h(DFL.SliderField, {
                    label: "Ring brightness", value: ringDraft ?? rings.brightness, min: 0, max: 100, step: 1,
                    showValue: true, valueSuffix: "%", onChange: onRingBrightness,
                })),
            animated ? h(DFL.PanelSectionRow, { key: "speed" },
                h(DFL.SliderField, {
                    label: "Speed", value: speedDraft ?? speedIndex, min: 1, max: 3, step: 1,
                    notchCount: 3, notchLabels: notches3("Slow", "Medium", "Fast"), notchTicksVisible: true,
                    onChange: onSpeed,
                })) : null,
            effect === "cycle" || effect === "rainbow" ? h(DFL.PanelSectionRow, { key: "reverse" },
                h(DFL.ToggleField, {
                    label: "Reverse direction", checked: !!rings.reverse, disabled: busy,
                    onChange: run((v) => setLights({ rings: { reverse: v } })),
                })) : null,
        ].filter(Boolean) : [];
        const xboxRows = xbox.enabled && lt.pad_present ? [
            h(DFL.PanelSectionRow, { key: "level" },
                h(DFL.SliderField, {
                    label: "Button brightness", value: levelDraft ?? xbox.level, min: 1, max: 3, step: 1,
                    notchCount: 3, notchLabels: notches3("Low", "Medium", "High"),
                    notchTicksVisible: true, onChange: onLevel,
                })),
            h(DFL.PanelSectionRow, { key: "breathe" },
                h(DFL.ToggleField, {
                    label: "Breathing", checked: !!xbox.breathe, disabled: busy,
                    onChange: run((v) => setLights({ xbox_light: { breathe: v } })),
                })),
        ] : [];
        const lit = [rings.enabled ? "Rings" : null, xbox.enabled ? "Xbox button" : null].filter(Boolean).join(" · ");
        lightsSection = h(Fold, { id: "lights", title: "Lights", summary: lit || "Off" },
            h(DFL.PanelSectionRow, null,
                h(DFL.ToggleField, {
                    label: "Stick rings",
                    description: lt.pad_present ? null : "Controller not found",
                    checked: !!rings.enabled, disabled: busy || !lt.pad_present,
                    onChange: run((v) => setLights({ rings: { enabled: v } })),
                })),
            ...ringRows,
            h(DFL.PanelSectionRow, null,
                h(DFL.ToggleField, {
                    label: "Xbox button light",
                    checked: !!xbox.enabled, disabled: busy || !lt.pad_present,
                    onChange: run((v) => setLights({ xbox_light: { enabled: v } })),
                })),
            ...xboxRows,
            h(DFL.PanelSectionRow, null,
                h(DFL.ToggleField, {
                    label: "Pulse while asleep on charger",
                    checked: !!(lt.led_power && lt.led_power.sleep), disabled: busy || !lt.pad_present,
                    onChange: run((v) => setLights({ led_power: { sleep: v } })),
                })));
    }

    const inGame = !!(t && t.game_id !== "default");
    const c = st && st.controller;
    let controllerSection = null;
    if (c) {
        const options = Object.entries(c.modes).map(([data, label]) => ({ data, label }));
        if (inGame) options.unshift({ data: "", label: `Default (${c.modes[c.default] || c.default})` });
        controllerSection = h(Fold, {
            id: "controller", title: "Controller",
            summary: c.message || `${c.modes[c.now] || "Unknown"}${c.own ? " · this game" : ""}`,
        },
            row("type", h(DFL.DropdownItem, {
                label: inGame ? "Type for this game" : "Type",
                description: c.deckyplumber
                    ? "Uninstall DeckyPlumber first"
                    : c.message,
                rgOptions: options,
                selectedOption: inGame && !c.own ? "" : c.mode,
                disabled: busy || c.deckyplumber,
                onChange: (opt) => run(setController)(opt.data),
            })),
            row("reconnect", h(DFL.ButtonItem, {
                layout: "below", disabled: busy,
                onClick: () => run(() => reconnectController())(),
            }, "Reconnect controller")),
            row("strength", h(DFL.SliderField, {
                label: "Vibration strength",
                value: strengthDraft ?? st.vibration.strength ?? 100, min: 0, max: 100, step: 5,
                showValue: true, valueSuffix: "%", onChange: onStrength,
            })),
            row("test", h(DFL.ButtonItem, {
                layout: "below", disabled: busy, onClick: () => run(() => testVibration())(),
            }, "Test vibration")));
    }

    const f = st && st.fans;
    const fansSection = f && f.available ? h(Fold, { id: "fans", title: "Fans", summary: fansLine(f) },
        row("now", h(DFL.Field, { label: "Now", focusable: true }, fansLine(f))),
        row("fix", h(DFL.ToggleField, {
            label: "Fix loud fans after sleep",
            checked: !!f.fix, disabled: busy, onChange: run((v) => setFans({ fix: v })),
        })),
        row("reset", h(DFL.ButtonItem, {
            layout: "below", disabled: busy, onClick: () => run(() => resetFans())(),
        }, "Reset fans")),
        row("custom", h(DFL.ToggleField, {
            label: "Custom curve",
            checked: !!f.custom, disabled: busy, onChange: run((v) => setFans({ custom: v })),
        })),
        f.custom ? f.curve.map((_, index) => h(CurvePoint, { key: index, index, fans: f, slider })) : null) : null;

    const snd = st && st.sound;
    const soundSection = snd && snd.profiles.length ? h(DFL.PanelSection, { title: "Speakers" },
        row("sound", h(DFL.DropdownItem, {
            label: "Sound",
            description: snd.message,
            rgOptions: [{ data: "", label: "Plain" }, ...snd.profiles.map((p) => ({ data: p.id, label: p.name }))],
            selectedOption: snd.selected || "",
            disabled: busy,
            onChange: (opt) => run(setSound)(opt.data || null),
        }))) : null;

    const fw = st && st.firmware;
    const moreSection = fw ? h(Fold, { id: "more", title: "More" },
        row("boost", h(DFL.DropdownItem, {
            label: "CPU boost",
            rgOptions: BOOST_OPTIONS, selectedOption: st.cpu_boost.choice || "on", disabled: busy,
            onChange: (opt) => run(setCpuBoost)(opt.data),
        })),
        fw.mcu_powersave === null ? null : row("mcu", h(DFL.ToggleField, {
            label: "Controller power saving",
            checked: !!fw.mcu_powersave, disabled: busy, onChange: run((v) => setFirmware("mcu_powersave", v)),
        })),
        fw.boot_sound === null ? null : row("boot", h(DFL.ToggleField, {
            label: "Boot sound",
            checked: !!fw.boot_sound, disabled: busy, onChange: run((v) => setFirmware("boot_sound", v)),
        })),
        row("bios", h(DFL.ButtonItem, {
            layout: "below", disabled: busy, description: biosLine(st.bios),
            onClick: () => run(() => checkBios())(),
        }, "Check for BIOS update"))) : null;

    const health = st && st.health && st.health.now != null
        ? `${st.health.now}%`
            + (st.health.first && st.health.first[1] !== st.health.now ? ` (${st.health.first[1]}% on ${st.health.first[0]})` : "")
        : null;

    const vpn = st && st.vpn;
    const vpnSection = h(DFL.PanelSection, null,
        h(DFL.PanelSectionRow, null,
            h(DFL.ToggleField, {
                label: vpn ? vpn.connection : "VPN",
                description: !vpn ? null : vpn.present ? vpnLine(vpn) : "Not set up in NetworkManager",
                checked: !!(vpn && vpn.active),
                disabled: busy || !vpn || !vpn.present,
                onChange: run(setVpn),
            })),
        vpn && vpn.present ? h(DFL.PanelSectionRow, null,
            h(DFL.ToggleField, {
                label: "I'm at home",
                checked: !!vpn.at_home,
                disabled: busy || !vpn.gateway_known,
                onChange: run(setHomeNetwork),
            })) : null);

    return h(React.Fragment, null,
        tdpSection,
        h(DFL.PanelSection, { title: "Battery" },
            h(DFL.PanelSectionRow, null,
                h(DFL.ToggleField, {
                    label: "Limit charging to 80%",
                    description: st && !st.debugfs ? "Not available: debugfs is missing" : null,
                    checked: !!(st && st.charge_limit),
                    disabled: busy || !st || !st.debugfs,
                    onChange: run(setChargeLimit),
                })),
            st && st.charge_limit ? row("once", h(DFL.ToggleField, {
                label: "Charge to 100% once",
                checked: !!st.charge_once, disabled: busy || !st.debugfs, onChange: run(setChargeOnce),
            })) : null,
            h(DFL.PanelSectionRow, null,
                h(DFL.ToggleField, {
                    label: "Travel Mode",
                    description: st && st.travel_mode === null
                        ? "Not available"
                        : "Caps charging at 65 W",
                    checked: !!(st && st.travel_mode),
                    disabled: busy || !st || st.travel_mode === null,
                    onChange: run(setTravelMode),
                })),
            h(DFL.PanelSectionRow, null,
                h(DFL.Field, { label: "Now", focusable: true }, statusLine(st))),
            health ? row("health", h(DFL.Field, { label: "Health", focusable: true }, health)) : null),
        controllerSection,
        fansSection,
        soundSection,
        vpnSection,
        lightsSection,
        moreSection,
        err ? h(DFL.PanelSection, { title: "Error" },
            h(DFL.PanelSectionRow, null, h(DFL.Field, { label: "Error" }, err))) : null
    );
}

function Icon() {
    // Material "tune" icon
    return h("svg", { viewBox: "0 0 24 24", width: "1em", height: "1em", fill: "currentColor" },
        h("path", { d: "M3 17v2h6v-2H3zM3 5v2h10V5H3zm10 16v-2h8v-2h-8v-2h-2v6h2zM7 9v2H3v2h4v2h2V9H7zm14 4v-2H11v2h10zm-6-4h2V7h4V5h-4V3h-2v6z" }));
}

var index = definePlugin(() => {
    // Follow the running game so its TDP profile applies (same 2 s polling as SimpleDeckyTDP).
    let lastGame = null;
    const syncGame = (force) => {
        const g = currentGame();
        if (!force && lastGame === g.id) return;
        lastGame = g.id;
        setGame(g.id, g.name).catch((e) => console.error("[X20 Control Center] set_game failed", e));
    };
    syncGame(true);
    const gameTimer = setInterval(() => syncGame(false), 2000);

    let resumeReg = null;
    try {
        resumeReg = window.SteamClient?.System?.RegisterForOnResumeFromSuspend?.(() => {
            resume().catch((e) => console.error("[X20 Control Center] resume failed", e));
        });
    } catch (e) {
        console.error("[X20 Control Center] resume hook failed", e);
    }

    return {
        name: "X20 Control Center",
        titleView: h("div", { className: DFL.staticClasses?.Title }, "X20 Control Center"),
        content: h(Content, null),
        icon: h(Icon, null),
        onDismount() {
            clearInterval(gameTimer);
            try { resumeReg?.unregister?.(); } catch (e) { console.error(e); }
        },
    };
});

export { index as default };
