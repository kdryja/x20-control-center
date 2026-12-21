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
const resume = callable("resume");
const setLights = callable("set_lights");
const setVpn = callable("set_vpn");
const setHomeNetwork = callable("set_home_network");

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
    parts.push(st.charger_w ? `charger ${st.charger_w} W` : "no charger");
    return parts.join(" · ");
}

function vpnLine(v) {
    const home = v.at_home ? " This is your home network, so it isn't needed here." : "";
    if (!v.active) return "Off." + home;
    const p = v.probe;
    if (!p) return "On · checking…" + home;
    if (p.stream === true) return `On · the streaming PC (${v.stream_host}) answers.` + home;
    const linked = p.handshake_s != null && p.handshake_s < 180;
    if (p.stream === false) {
        return (linked ? "On · connected, but the streaming PC doesn't answer. It may be asleep."
                       : "On, but the VPN server doesn't answer.") + home;
    }
    if (linked) return "On · connected." + home;
    return "On." + home;
}

function tdpContext(t) {
    const who = t.game_id === "default" ? "Default" : (t.game_name || `App ${t.game_id}`);
    const where = t.source === "ac" ? "on charger" : "on battery";
    const own = t.game_id === "default" ? "" : (t.own ? "" : " (using default)");
    return `${who} · ${where}${own}`;
}

function limitsLine(t) {
    const l = t.limits || {};
    const apu = t.apu_w == null ? "" : ` · APU ${t.apu_w} W`;
    return `SPL ${l.ppt_pl1_spl} / SPPT ${l.ppt_pl2_sppt} / FPPT ${l.ppt_pl3_fppt} W · ${t.platform_profile}${apu}`;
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

    let desc = "Holds the battery at 80%. The X20 firmware only supports 80% or full.";
    if (st && st.charge_limit === null) desc += " Not set from here yet.";
    if (st && !st.debugfs) desc = "asus-nb-wmi debugfs is missing, so the limit can't be set.";

    const t = st && st.tdp;
    const tdpSection = t && t.supported
        ? h(DFL.PanelSection, { title: "TDP" },
            h(DFL.PanelSectionRow, null,
                h(DFL.SliderField, {
                    label: "TDP",
                    description: tdpContext(t),
                    value: tdpDraft ?? t.value,
                    min: t.min,
                    max: t.max,
                    step: 1,
                    showValue: true,
                    valueSuffix: " W",
                    onChange: onTdp,
                })),
            h(DFL.PanelSectionRow, null,
                h(DFL.Field, { label: "Limits now", focusable: true }, limitsLine(t))))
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
                    description: animated ? "Effects have three brightness steps." : null,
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
        lightsSection = h(DFL.PanelSection, { title: "Lights" },
            h(DFL.PanelSectionRow, null,
                h(DFL.ToggleField, {
                    label: "Stick rings",
                    description: lt.pad_present ? null : "The controller's HID interface isn't there.",
                    checked: !!rings.enabled, disabled: busy || !lt.pad_present,
                    onChange: run((v) => setLights({ rings: { enabled: v } })),
                })),
            ...ringRows,
            h(DFL.PanelSectionRow, null,
                h(DFL.ToggleField, {
                    label: "Xbox button light",
                    description: lt.pad_present ? "Green only, like on Windows." : "The controller's HID interface isn't there.",
                    checked: !!xbox.enabled, disabled: busy || !lt.pad_present,
                    onChange: run((v) => setLights({ xbox_light: { enabled: v } })),
                })),
            ...xboxRows,
            h(DFL.PanelSectionRow, null,
                h(DFL.ToggleField, {
                    label: "Lights while asleep",
                    description: "Pulses the lights while the X20 sleeps on the charger, like Armoury Crate's Sleep lighting option.",
                    checked: !!(lt.led_power && lt.led_power.sleep), disabled: busy || !lt.pad_present,
                    onChange: run((v) => setLights({ led_power: { sleep: v } })),
                })));
    }

    const vpn = st && st.vpn;
    const vpnSection = h(DFL.PanelSection, { title: "VPN" },
        h(DFL.PanelSectionRow, null,
            h(DFL.ToggleField, {
                label: vpn ? vpn.connection : "VPN",
                description: !vpn ? "…" : !vpn.present
                    ? `No WireGuard connection named "${vpn.connection}" in NetworkManager.`
                    : vpnLine(vpn),
                checked: !!(vpn && vpn.active),
                disabled: busy || !vpn || !vpn.present,
                onChange: run(setVpn),
            })),
        vpn && vpn.present ? h(DFL.PanelSectionRow, null,
            h(DFL.ToggleField, {
                label: "This is my home network",
                description: vpn.gateway_known
                    ? "Remembers this network's router, so the panel can tell you when the VPN isn't needed."
                    : "Not connected to a network with a router.",
                checked: !!vpn.at_home,
                disabled: busy || !vpn.gateway_known,
                onChange: run(setHomeNetwork),
            })) : null,
        vpn && vpn.message ? h(DFL.PanelSectionRow, null, h(DFL.Field, { label: "VPN", focusable: true }, vpn.message)) : null);

    return h(React.Fragment, null,
        tdpSection,
        h(DFL.PanelSection, { title: "Battery" },
            h(DFL.PanelSectionRow, null,
                h(DFL.ToggleField, {
                    label: "Limit charging to 80%",
                    description: desc,
                    checked: !!(st && st.charge_limit),
                    disabled: busy || !st || !st.debugfs,
                    onChange: run(setChargeLimit),
                })),
            h(DFL.PanelSectionRow, null,
                h(DFL.ToggleField, {
                    label: "Travel Mode",
                    description: st && st.travel_mode === null
                        ? "Couldn't read Travel Mode."
                        : "Caps charging at 65 W. Same setting as in Armoury Crate; it stays set across reboots.",
                    checked: !!(st && st.travel_mode),
                    disabled: busy || !st || st.travel_mode === null,
                    onChange: run(setTravelMode),
                })),
            h(DFL.PanelSectionRow, null,
                h(DFL.Field, { label: "Now", focusable: true }, statusLine(st)))),
        vpnSection,
        lightsSection,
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
