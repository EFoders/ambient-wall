// Ambient Wall - the menu: a small pane on the left with every control that has no key of its own.
// M opens and closes it (Esc, a click outside it, or a minute untouched also close it). It reads and changes the
// wall only through AW.controls (core.js), and keeps itself in step while open, so keys, commands and the hello
// show up in it too. Colours follow the brightness rules: nothing white, nothing past 225.
window.AW = window.AW || {};

(function () {
  const C = () => AW.controls;
  const IDLE_MS = 60000;
  const PANEL_NAMES = { forecast: "Forecast", calendar: "Today", pulse: "Projects", finance: "Finances", news: "Headlines", warnings: "Warnings" };
  const cap = (s) => String(s).charAt(0).toUpperCase() + String(s).slice(1);

  const css = `
  #aw-menu {
    --m-bg: rgba(8, 11, 14, 0.9); --m-rule: #26303a; --m-ink: #aeb8c2; --m-dim: #6f7f8c; --m-lit: #d99a45;
    position: fixed; left: 16px; top: 16px; z-index: 10; box-sizing: border-box;
    width: min(300px, calc(100vw - 32px)); max-height: calc(100vh - 32px); overflow: auto; overscroll-behavior: contain;
    padding: 12px 14px 10px; border: 1px solid var(--m-rule); border-radius: 10px; background: var(--m-bg);
    color: var(--m-ink); font: 13px/1.35 system-ui, "Segoe UI", sans-serif; cursor: default;
    backdrop-filter: blur(6px); -webkit-backdrop-filter: blur(6px);
    opacity: 0; transform: translateX(-12px); pointer-events: none; visibility: hidden;
    transition: opacity 220ms ease, transform 220ms ease, visibility 0s linear 220ms;
    scrollbar-width: thin; scrollbar-color: var(--m-rule) transparent;
  }
  #aw-menu.open { opacity: 1; transform: none; pointer-events: auto; visibility: visible; transition-delay: 0s; }
  #aw-menu:focus { outline: none; }
  body.aw-menu-open { cursor: default; }
  #aw-menu .m-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; }
  #aw-menu h2 { margin: 0; font-size: 12px; font-weight: 600; letter-spacing: 0.14em; text-transform: uppercase; color: var(--m-dim); }
  #aw-menu .m-row { display: grid; grid-template-columns: 62px minmax(0, 1fr); gap: 8px; align-items: center; padding: 5px 0; }
  #aw-menu .m-row > span { color: var(--m-dim); font-size: 12px; }
  #aw-menu .m-ctl { display: flex; flex-wrap: wrap; gap: 4px; align-items: center; min-width: 0; }
  #aw-menu button, #aw-menu select {
    font: inherit; font-size: 12px; color: var(--m-ink); background: transparent; border: 1px solid var(--m-rule);
    border-radius: 999px; padding: 3px 9px; cursor: pointer; min-height: 24px;
  }
  #aw-menu select { border-radius: 6px; padding: 2px 6px; background: rgba(8, 11, 14, 0.9); flex: 1 1 auto; min-width: 0; }
  #aw-menu select option { background: #0b0f13; color: var(--m-ink); }
  #aw-menu button:hover, #aw-menu select:hover { border-color: var(--m-dim); }
  #aw-menu button[aria-pressed="true"] { color: var(--m-lit); border-color: var(--m-lit); }
  #aw-menu button:focus-visible, #aw-menu select:focus-visible, #aw-menu input:focus-visible { outline: 1px solid var(--m-lit); outline-offset: 1px; }
  #aw-menu .m-x { border: none; padding: 0 4px; font-size: 16px; line-height: 1; color: var(--m-dim); }
  #aw-menu .m-step { padding: 3px 8px; }
  #aw-menu input[type=range] { flex: 1 1 80px; min-width: 60px; accent-color: var(--m-lit); }
  #aw-menu .m-val { color: var(--m-dim); font-size: 12px; font-variant-numeric: tabular-nums; min-width: 34px; text-align: right; }
  #aw-menu details { margin-top: 6px; border-top: 1px solid var(--m-rule); padding-top: 6px; }
  #aw-menu summary { cursor: pointer; color: var(--m-dim); font-size: 12px; padding: 2px 0; }
  #aw-menu .m-keys { margin: 8px 0 0; padding-top: 7px; border-top: 1px solid var(--m-rule); color: var(--m-dim); font-size: 11px; }
  #aw-menu kbd { font: 11px ui-monospace, monospace; color: var(--m-ink); border: 1px solid var(--m-rule); border-radius: 4px; padding: 0 4px; }
  @media (prefers-reduced-motion: reduce) { #aw-menu { transition: none; } }`;

  // ---------------------------------------------------------------- tiny DOM helpers
  function el(tag, attrs = {}, kids = []) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (k === "on") for (const [ev, fn] of Object.entries(v)) e.addEventListener(ev, fn);
      else if (k === "text") e.textContent = v;
      else e.setAttribute(k, v);
    }
    for (const kid of [].concat(kids)) if (kid) e.appendChild(kid);
    return e;
  }
  const syncers = [];   // each refreshes one control from AW.controls
  const synced = (fn) => { syncers.push(fn); return fn; };
  function row(label, kids) {
    return el("div", { class: "m-row" }, [el("span", { text: label }), el("div", { class: "m-ctl" }, kids)]);
  }
  // a pressable chip: pressed() says whether it is lit
  function chip(text, act, pressed, attrs = {}) {
    const b = el("button", { type: "button", ...attrs, text, on: { click: () => { act(); sync(); } } });
    if (pressed) synced(() => b.setAttribute("aria-pressed", pressed() ? "true" : "false"));
    return b;
  }
  // a list picker: options [[value, label]], get() the current value
  function picker(name, options, get, set) {
    const s = el("select", { "aria-label": name, on: { change: () => { set(s.value); sync(); } } },
      options.map(([v, l]) => el("option", { value: v, text: l })));
    synced(() => { if (document.activeElement !== s) { const v = get(); if (v != null && s.value !== v) s.value = v; } });
    return s;
  }

  // ---------------------------------------------------------------- build
  let root = null, timer = null, idleAt = 0, lastFocus = null;
  function build() {
    const c = C();
    document.head.appendChild(el("style", { id: "aw-menu-css" })).textContent = css;
    root = el("aside", { id: "aw-menu", role: "dialog", "aria-label": "Wall menu", "aria-hidden": "true", tabindex: "-1" });

    root.appendChild(el("div", { class: "m-head" }, [
      el("h2", { text: "Menu" }),
      el("button", { type: "button", class: "m-x", "aria-label": "Close the menu", text: "×", on: { click: () => close() } }),
    ]));

    // scene: previous / list / next
    root.appendChild(row("Scene", [
      chip("‹", () => c.stepTheme(-1), null, { class: "m-step", "aria-label": "Previous scene" }),
      picker("Scene", c.themes().map((t) => [t.id, t.name]), c.theme, c.setTheme),
      chip("›", () => c.stepTheme(1), null, { class: "m-step", "aria-label": "Next scene" }),
    ]));

    // mode: the schedule, or held in work / ambient
    root.appendChild(row("Mode", [
      chip("Auto", () => c.setMode("auto"), () => !c.mode().override),
      chip("Work", () => c.setMode("work"), () => c.mode().override === "work"),
      chip("Ambient", () => c.setMode("ambient"), () => c.mode().override === "ambient"),
    ]));

    // info panels: one at a time; the lit one is on screen
    root.appendChild(row("Panels", c.panels.map((p) =>
      chip(PANEL_NAMES[p] || cap(p), () => (c.panel() === p ? c.closePanel() : c.showPanel(p)), () => c.panel() === p))));

    // sound: on / off and volume
    const vol = el("input", { type: "range", min: "0", max: "100", step: "5", "aria-label": "Volume",
      on: { input: () => { c.setVolume(+vol.value / 100); sync(); } } });
    const volVal = el("span", { class: "m-val" });
    synced(() => {
      const s = c.sound();
      vol.disabled = !s;
      if (s && document.activeElement !== vol) vol.value = String(Math.round(s.volume * 100));
      volVal.textContent = s ? `${Math.round(s.volume * 100)}%` : "";
    });
    const sndBtn = chip("Off", () => c.toggleSound(), () => { const s = c.sound(); return !!(s && s.on); }, { "aria-label": "Sound" });
    synced(() => { const s = c.sound(); sndBtn.textContent = !s ? "n/a" : s.on ? (s.locked ? "On (click)" : "On") : "Off"; });
    root.appendChild(row("Sound", [sndBtn, vol, volVal]));

    // projector boost
    root.appendChild(row("Boost", c.boostNames.map((n, i) =>
      chip(i === 2 ? "Med" : cap(n), () => c.setBoost(i), () => c.boost() === i, { "aria-label": `Projector boost ${n}` }))));

    // the cat: on / off and the coat
    const catBtn = chip("Off", () => c.setCat(!c.cat().on), () => c.cat().on, { "aria-label": "Cat" });
    synced(() => { catBtn.textContent = c.cat().on ? "On" : "Off"; });
    root.appendChild(row("Cat", [catBtn,
      picker("Cat coat", c.coats.map((k) => [k, cap(k)]), () => c.cat().coat, (v) => c.setCat(true, v))]));

    // screen
    const fsBtn = chip("Full screen", () => c.fullscreen(), () => c.isFullscreen());
    root.appendChild(row("Screen", [fsBtn]));

    // developer: mock states, the evening clock, the HUD
    if (c.dev) {
      const d = c.dev;
      const det = el("details", {}, [el("summary", { text: "Developer" })]);
      const lv = d.live();
      if (lv.available) det.appendChild(row("Data", [
        chip("Live", () => d.setMock(false), () => !d.live().mock),
        chip("Mock", () => d.setMock(true), () => d.live().mock),
      ]));
      const presetRow = (label, p) => row(label, [picker(label, p.names.map((n) => [n, cap(n)]), p.get, p.set)]);
      det.appendChild(presetRow("Meeting", d.meeting));
      det.appendChild(presetRow("Weather", d.weather));
      det.appendChild(presetRow("Headline", d.news));
      det.appendChild(presetRow("Music", d.music));
      det.appendChild(presetRow("Finance", d.finance));
      det.appendChild(row("Mock", [
        chip("Host down", () => d.setHostDown(!d.hostDown()), () => d.hostDown()),
      ]));
      const eve = el("span", { class: "m-val" });
      synced(() => { const m = d.evening(); eve.textContent = m ? `${m > 0 ? "+" : ""}${m}m` : "0"; });
      det.appendChild(row("Evening", [
        chip("−30m", () => d.nudgeEvening(-30), null, { "aria-label": "Evening back 30 minutes" }),
        chip("+30m", () => d.nudgeEvening(30), null, { "aria-label": "Evening on 30 minutes" }),
        chip("Reset", () => d.nudgeEvening(0)), eve,
      ]));
      det.appendChild(row("HUD", [chip("Show", () => d.setHud(!d.hud()), () => d.hud(), { "aria-label": "HUD" })]));
      root.appendChild(det);
    }

    const keys = el("p", { class: "m-keys" });
    for (const [k, what] of [["M", "menu"], [", .", "scene"], ["N", "panels"], ["B", "mode"]]) {
      keys.appendChild(el("kbd", { text: k })); keys.appendChild(document.createTextNode(` ${what}  `));
    }
    root.appendChild(keys);

    // any use of the menu keeps it open; a click outside it closes it
    for (const ev of ["pointerdown", "pointermove", "keydown", "input", "wheel"]) root.addEventListener(ev, () => { idleAt = performance.now(); }, { passive: true });
    window.addEventListener("pointerdown", (e) => { if (isOpen() && !root.contains(e.target)) close(); });
    document.addEventListener("fullscreenchange", sync);
    document.body.appendChild(root);
  }

  // ---------------------------------------------------------------- open / close
  const isOpen = () => !!root && root.classList.contains("open");
  function sync() {
    if (!root) return;
    for (const fn of syncers) { try { fn(); } catch (e) { console.error("menu:", e); } }
  }
  function open() {
    if (!C()) return false;
    if (!root) build();
    lastFocus = document.activeElement;
    sync();
    root.classList.add("open"); root.setAttribute("aria-hidden", "false");
    document.body.classList.add("aw-menu-open");
    root.focus({ preventScroll: true });   // the pane, not a control: Tab walks in, the wall keys keep working
    idleAt = performance.now();
    clearInterval(timer);
    timer = setInterval(() => {
      if (performance.now() - idleAt > AW.menu.idleMs) close(); else sync();
    }, 400);
    return true;
  }
  function close() {
    if (!isOpen()) return false;
    root.classList.remove("open"); root.setAttribute("aria-hidden", "true");
    document.body.classList.remove("aw-menu-open");
    clearInterval(timer); timer = null;
    if (root.contains(document.activeElement)) {
      if (lastFocus && lastFocus.focus && !root.contains(lastFocus)) lastFocus.focus({ preventScroll: true });
      else document.activeElement.blur();
    }
    return true;
  }
  const toggle = () => (isOpen() ? close() : open());

  // idleMs: how long the menu stays open untouched (tests shorten it)
  AW.menu = { open, close, toggle, isOpen, sync, get el() { return root; }, idleMs: IDLE_MS };
})();
