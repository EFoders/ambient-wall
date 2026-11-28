"""The keys (core.js) and the menu (js/menu.js). Only five keys do anything: M the menu, "," / "." the previous / next
scene, N the next info panel and then closed, B work / ambient. Esc closes an open menu. Everything else (sound,
volume, boost, the cat, full screen, the developer states) lives in the menu, a small pane on the left."""
import pytest

from conftest import metrics, poll, real_errors, shot

WORK = "mode=work&at=2026-10-09T11:20"   # a Friday, inside work hours
NIGHT = "at=2026-10-09T22:30"            # the schedule says ambient


def state(pg):
    return pg.evaluate("""({
      theme: AW.controls.theme(), mode: AW.controls.mode(), panel: AW.controls.panel(), boost: AW.controls.boost(),
      cat: AW.controls.cat(), sound: AW.controls.sound(), hud: AW.controls.dev.hud(), menu: AW.menu.isOpen(),
      mock: { ...AW._debug.mock, musicAt: 0 }, nudge: AW._debug.modeState.elapsedNudge,
      full: !!document.fullscreenElement,
    })""")


def menu_open(pg):
    return pg.evaluate("AW.menu.isOpen()")


# ---------------------------------------------------------------- only five keys
OLD_KEYS = ["s", "S", "g", "k", "Shift+K", "o", "t", "1", "2", "9", "w", "d", "c", "p", "h", "l", "f",
            "[", "]", "0", "+", "-", "Equal", "Escape", "Space", "Enter", "ArrowRight", "x"]


def test_old_keys_do_nothing(open_page):
    pg = open_page(WORK)
    before = state(pg)
    for k in OLD_KEYS:
        pg.keyboard.press(k)
    pg.wait_for_timeout(150)
    assert state(pg) == before
    assert real_errors(pg) == []


@pytest.mark.parametrize("combo", ["Control+.", "Control+,", "Alt+n", "Control+b", "Control+m"])
def test_keys_with_modifiers_stay_the_browsers(open_page, combo):
    pg = open_page(WORK)
    before = state(pg)
    pg.keyboard.press(combo)
    pg.wait_for_timeout(100)
    assert state(pg) == before


# ---------------------------------------------------------------- , and . : scenes
def test_period_and_comma_step_through_the_scenes(open_page):
    pg = open_page(WORK + "&theme=cyberpunk")
    ids = pg.evaluate("AW.controls.themes().map((t) => t.id)")
    assert ids[0] == "cyberpunk" and len(ids) == 10
    pg.keyboard.press(".")
    assert pg.evaluate("AW.controls.theme()") == ids[1]
    assert poll(pg, f"AW._debug.theme() === {ids[1]!r}", timeout=3)    # the fade lands on it
    pg.keyboard.press(",")
    pg.keyboard.press(",")                                               # back past the first: wraps to the last
    assert pg.evaluate("AW.controls.theme()") == ids[-1]
    assert poll(pg, f"AW._debug.theme() === {ids[-1]!r}", timeout=3)
    assert real_errors(pg) == []


def test_quick_presses_keep_stepping(open_page):
    """A press during the fade steps on from where the fade is going, not from the scene still on screen."""
    pg = open_page(WORK + "&theme=cyberpunk")
    ids = pg.evaluate("AW.controls.themes().map((t) => t.id)")
    pg.keyboard.press("."); pg.keyboard.press("."); pg.keyboard.press(".")
    assert poll(pg, f"AW._debug.theme() === {ids[3]!r}", timeout=4)


# ---------------------------------------------------------------- N : panels, then closed
def test_n_walks_the_panels_then_closes(open_page):
    pg = open_page(WORK)
    panels = pg.evaluate("AW.controls.panels")
    assert panels == ["forecast", "calendar", "pulse", "finance", "news", "warnings"]
    for p in panels:
        pg.keyboard.press("n")
        assert poll(pg, f"AW.controls.panel() === {p!r} && AW._debug.overlay.panel === {p!r}", timeout=2), p
    pg.keyboard.press("n")                                   # after the last: closed
    assert poll(pg, "AW.controls.panel() === null && ['out', 'idle'].includes(AW._debug.overlay.phase)", timeout=2)
    assert poll(pg, "AW._debug.overlay.phase === 'idle'", timeout=4)
    pg.keyboard.press("n")                                   # and round again from the first
    assert poll(pg, "AW.controls.panel() === 'forecast'", timeout=2)
    assert real_errors(pg) == []


def test_n_after_a_panel_times_out_starts_over(open_page):
    pg = open_page(WORK + "&showfor=0.3")
    pg.keyboard.press("n"); pg.keyboard.press("n")
    assert poll(pg, "AW.controls.panel() === 'calendar'", timeout=2)
    assert poll(pg, "AW._debug.overlay.phase === 'idle'", timeout=5)     # it held, then faded on its own
    pg.keyboard.press("n")
    assert poll(pg, "AW.controls.panel() === 'forecast'", timeout=2)


# ---------------------------------------------------------------- B : work / ambient
@pytest.mark.parametrize("q, first", [(WORK.replace("mode=work&", ""), "ambient"), (NIGHT, "work")])
def test_b_flips_the_mode_and_back_to_the_schedule(open_page, q, first):
    pg = open_page(q)
    m = pg.evaluate("AW.controls.mode()")
    assert m["override"] is None and m["mode"] != first
    pg.keyboard.press("b")
    assert pg.evaluate("AW.controls.mode()") == {"mode": first, "override": first}
    assert poll(pg, f"__AW_FRAME.mode === {first!r}", timeout=2)
    pg.keyboard.press("b")                                   # back to what the schedule says: the schedule again
    assert pg.evaluate("AW.controls.mode()")["override"] is None


def test_b_from_a_forced_mode(open_page):
    pg = open_page(WORK)                                     # ?mode=work on a work morning: forced work
    assert pg.evaluate("AW.controls.mode()") == {"mode": "work", "override": "work"}
    pg.keyboard.press("b")
    assert pg.evaluate("AW.controls.mode()") == {"mode": "ambient", "override": "ambient"}
    pg.keyboard.press("b")
    assert pg.evaluate("AW.controls.mode()") == {"mode": "work", "override": None}


# ---------------------------------------------------------------- M : the menu
def test_m_opens_and_closes_the_menu(open_page):
    pg = open_page(WORK)
    assert pg.evaluate("AW.menu.el") is None                 # built on first open
    pg.keyboard.press("m")
    assert menu_open(pg)
    box = pg.evaluate("(() => { const r = AW.menu.el.getBoundingClientRect(); return { x: r.x, y: r.y, w: r.width, h: r.height }; })()")
    assert box["x"] < 40 and box["y"] < 40 and box["w"] <= 320, box    # a small pane on the left
    assert pg.evaluate("AW.menu.el.getAttribute('aria-hidden')") == "false"
    assert pg.evaluate("getComputedStyle(document.body).cursor") == "default"
    pg.keyboard.press("m")
    assert not menu_open(pg)
    assert pg.evaluate("getComputedStyle(document.body).cursor") == "none"
    pg.keyboard.press("M")
    assert menu_open(pg)
    pg.keyboard.press("Escape")
    assert not menu_open(pg)
    assert real_errors(pg) == []


def test_menu_closes_on_a_click_outside_and_when_left_alone(open_page):
    pg = open_page(WORK)
    pg.keyboard.press("m")
    pg.mouse.click(1000, 400)
    assert not menu_open(pg)
    pg.evaluate("AW.menu.idleMs = 600")
    pg.keyboard.press("m")
    assert menu_open(pg)
    assert poll(pg, "!AW.menu.isOpen()", timeout=3)


def test_keys_still_work_with_the_menu_open(open_page):
    pg = open_page(WORK + "&theme=cyberpunk")
    pg.keyboard.press("m")
    pg.keyboard.press(".")
    assert pg.evaluate("AW.controls.theme()") == "nature"
    assert pg.evaluate("document.querySelector('#aw-menu select[aria-label=Scene]').value") == "nature"
    pg.keyboard.press("b")
    assert pg.evaluate("AW.controls.mode().mode") == "ambient"
    assert menu_open(pg)


def test_focused_scene_list_does_not_type_ahead(open_page):
    """With the scene list focused, N must open a panel, not jump the list to "Nature"."""
    pg = open_page(WORK + "&theme=cyberpunk")
    pg.keyboard.press("m")
    pg.focus("#aw-menu select[aria-label=Scene]")
    pg.keyboard.press("n")
    pg.wait_for_timeout(150)
    assert pg.evaluate("AW.controls.theme()") == "cyberpunk"
    assert poll(pg, "AW.controls.panel() === 'forecast'", timeout=2)


def click(pg, name):
    pg.locator("#aw-menu").get_by_role("button", name=name, exact=True).click()


def test_menu_controls(open_page):
    pg = open_page(WORK + "&theme=cyberpunk")
    pg.keyboard.press("m")
    m = pg.locator("#aw-menu")
    # scene: arrows and the list
    click(pg, "Next scene")
    assert pg.evaluate("AW.controls.theme()") == "nature"
    click(pg, "Previous scene")
    assert pg.evaluate("AW.controls.theme()") == "cyberpunk"
    m.get_by_label("Scene", exact=True).select_option("tower")
    assert pg.evaluate("AW.controls.theme()") == "tower"
    # mode
    click(pg, "Ambient")
    assert pg.evaluate("AW.controls.mode()") == {"mode": "ambient", "override": "ambient"}
    assert m.get_by_role("button", name="Ambient", exact=True).get_attribute("aria-pressed") == "true"
    click(pg, "Auto")
    assert pg.evaluate("AW.controls.mode().override") is None
    # panels: one lights while shown; pressing it again closes it
    click(pg, "Finances")
    assert poll(pg, "AW.controls.panel() === 'finance'", timeout=2)
    pg.evaluate("AW.menu.sync()")
    assert m.get_by_role("button", name="Finances", exact=True).get_attribute("aria-pressed") == "true"
    click(pg, "Finances")
    assert poll(pg, "AW.controls.panel() === null", timeout=2)
    # projector boost
    click(pg, "Projector boost high")
    assert pg.evaluate("AW.controls.boost()") == 3
    assert pg.evaluate("localStorage.getItem('ambient-wall.boost')") == "3"   # a wall choice, remembered
    click(pg, "Projector boost off")
    assert pg.evaluate("AW.controls.boost()") == 0
    # the cat and its coat
    click(pg, "Cat")
    assert pg.evaluate("AW.controls.cat()") == {"on": True, "coat": "tabby"}
    m.get_by_label("Cat coat", exact=True).select_option("ginger")
    assert pg.evaluate("AW.controls.cat()") == {"on": True, "coat": "ginger"}
    click(pg, "Cat")
    assert pg.evaluate("AW.controls.cat().on") is False
    assert menu_open(pg)                                     # using it keeps it open
    assert real_errors(pg) == []


def test_menu_sound(audio_page):
    pg = audio_page(WORK)
    pg.keyboard.press("m")
    m = pg.locator("#aw-menu")
    assert pg.evaluate("AW.controls.sound().on") is False
    m.get_by_role("button", name="Sound", exact=True).click()
    assert poll(pg, "AW.controls.sound().on && !AW.controls.sound().locked", timeout=3)
    m.get_by_label("Volume", exact=True).fill("80")
    assert abs(pg.evaluate("AW.controls.sound().volume") - 0.8) < 1e-6
    m.get_by_role("button", name="Sound", exact=True).click()
    assert pg.evaluate("AW.controls.sound().on") is False


def test_menu_follows_changes_made_elsewhere(open_page):
    pg = open_page(WORK + "&theme=cyberpunk")
    pg.keyboard.press("m")
    pg.evaluate("AW._debug.command('set_cat', { on: true, coat: 'calico' })")
    assert poll(pg, "document.querySelector('#aw-menu select[aria-label=\"Cat coat\"]').value === 'calico'", timeout=2)
    assert poll(pg, "document.querySelector('#aw-menu button[aria-label=Cat]').getAttribute('aria-pressed') === 'true'", timeout=2)


def test_menu_developer_section(open_page):
    pg = open_page(WORK)
    pg.keyboard.press("m")
    m = pg.locator("#aw-menu")
    m.locator("summary").click()
    m.get_by_label("Weather", exact=True).select_option("storm")
    assert pg.evaluate("__AW_FRAME.signals.weather.condition") == "storm" or poll(pg, "__AW_FRAME.signals.weather.condition === 'storm'", timeout=2)
    m.get_by_label("Meeting", exact=True).select_option("long")
    assert poll(pg, "__AW_FRAME.signals.calendar.next.title.startsWith('Quarterly')", timeout=2)
    click(pg, "Host down")
    assert poll(pg, "__AW_FRAME.signals.heartbeat[0].up === false", timeout=2)
    click(pg, "Evening on 30 minutes")
    assert pg.evaluate("AW.controls.dev.evening()") == 30
    click(pg, "HUD")
    assert pg.evaluate("getComputedStyle(document.getElementById('hud')).display") == "block" or \
        poll(pg, "getComputedStyle(document.getElementById('hud')).display === 'block'", timeout=2)
    assert real_errors(pg) == []


@pytest.mark.parametrize("q", [WORK, "mode=ambient&at=2026-10-09T22:30&elapsed=1200"])
def test_menu_keeps_the_brightness_rules(open_page, q):
    """Nothing white, nothing past 225, even with the pane open over the wall."""
    pg = open_page(q + "&theme=cyberpunk", w=1280, h=720)
    pg.keyboard.press("m")
    pg.locator("#aw-menu summary").click()               # the developer section open too
    pg.wait_for_timeout(400)                              # past the slide-in
    box = pg.evaluate("(() => { const r = AW.menu.el.getBoundingClientRect(); return { x: r.x, y: r.y, width: r.width, height: r.height }; })()")
    a = shot(pg, clip=box)
    mx, white, _ = metrics(a)
    assert mx <= 225 and white == 0, (mx, white)


def test_menu_fits_a_small_screen(open_page):
    pg = open_page(WORK, w=420, h=500)
    pg.keyboard.press("m")
    r = pg.evaluate("(() => { const r = AW.menu.el.getBoundingClientRect(); return [r.left, r.right, r.bottom, AW.menu.el.scrollHeight > AW.menu.el.clientHeight]; })()")
    assert r[0] >= 0 and r[1] <= 420 and r[2] <= 500, r


# ---------------------------------------------------------------- long meeting titles fit every scene
THEME_IDS = ["cyberpunk", "nature", "classical", "boreal", "campfire", "academia", "stainedglass", "lofi", "orbit", "tower"]
FIT_SPY = """() => {
  window.__fits = [];
  const orig = AW.util.fitLine;
  AW.util.fitLine = (text, maxW, px, measure, opts = {}) => {
    const r = orig(text, maxW, px, measure, opts);
    window.__fits.push({ key: opts.key || "", text: String(text), maxW, out: r.text, w: measure(r.text, r.px), scale: r.scale });
    return r;
  };
}"""


@pytest.mark.parametrize("theme", THEME_IDS)
@pytest.mark.parametrize("q, site", [("mode=work&at=2026-10-09T10:20&cal=long", "cal"),
                                     ("mode=ambient&at=2026-10-09T22:30&elapsed=1200&cal=long&calmin=10", "whisper")])
def test_long_meeting_title_is_fitted(open_page, theme, q, site):
    """Every theme fits the meeting title to the room it has (shrinking, then cutting), on the work face and in the
    ambient whisper, instead of running into its neighbours or off the wall."""
    pg = open_page(f"theme={theme}&{q}", w=1920, h=1080, wait=300)
    pg.evaluate(FIT_SPY)
    pg.set_viewport_size({"width": 1920, "height": 1079})   # a new size: every theme lays its text out again
    pg.wait_for_timeout(500)
    fits = [f for f in pg.evaluate("window.__fits") if f["key"] == f"{theme}-{site}"]
    assert fits, f"{theme}: the {site} title is not fitted"
    f = fits[-1]
    assert "quarterly planning" in f["text"].lower()
    assert f["w"] <= f["maxW"] + 1, f
    assert f["out"] != f["text"] or f["scale"] < 1, f    # the long title did need fitting
    assert real_errors(pg) == []
