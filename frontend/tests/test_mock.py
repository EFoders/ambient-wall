"""Mock signals (incl. the news and meeting presets), the mock fallback on file://, the menu's developer controls
(AW.controls.dev) and the HUD."""
import pytest

from conftest import poll, real_errors

WORK = "mode=work&at=2026-10-09T11:20"
NEWS_KEYS = {"headline", "source", "published", "critical", "rank", "count"}
NEWS = """(() => { const n = __AW_FRAME.signals.news; if (!n) return null;
  return { ...n, published: n.published instanceof Date ? 'Date' : typeof n.published,
           ageMin: (__AW_FRAME.now - n.published) / 60000 }; })()"""


def news(pg):
    pg.wait_for_timeout(60)
    return pg.evaluate(NEWS)


# ---------------------------------------------------------------- news mock
def test_news_default_shape(open_page):
    pg = open_page(WORK)
    n = news(pg)
    assert set(n) - {"ageMin"} == NEWS_KEYS
    assert n["published"] == "Date"
    assert isinstance(n["headline"], str) and n["headline"] and isinstance(n["source"], str) and n["source"]
    assert n["critical"] is False and n["rank"] == 1 and n["count"] >= 1
    assert 30 < n["ageMin"] < 40


@pytest.mark.parametrize("param,check", [
    ("top", lambda n: n and not n["critical"] and "transit" in n["headline"]),
    ("critical", lambda n: n and n["critical"] is True and "Tornado" in n["headline"] and n["ageMin"] < 10),
    ("long", lambda n: n and not n["critical"] and len(n["headline"]) > 100),
    ("0", lambda n: n is None),
    ("none", lambda n: n is None),
    ("nonsense", lambda n: n and "transit" in n["headline"]),  # unknown = the default preset
])
def test_news_url_param(open_page, param, check):
    pg = open_page(f"{WORK}&news={param}")
    n = news(pg)
    assert check(n), n
    if n:
        assert n["published"] == "Date"
    assert real_errors(pg) == []


def dev(pg, call):
    return pg.evaluate(f"AW.controls.dev.{call}")


def test_dev_news_presets(open_page):
    pg = open_page(WORK)
    assert dev(pg, "news.names") == ["top", "critical", "long", "none"]
    seq = []
    for name in ["top", "critical", "long", "none"]:
        assert dev(pg, f"news.set({name!r})") is True
        n = news(pg)
        seq.append(None if n is None else ("critical" if n["critical"] else ("long" if len(n["headline"]) > 100 else "top")))
        assert dev(pg, "news.get()") == name
    assert seq == ["top", "critical", "long", None]
    assert dev(pg, "news.set('nonsense')") is False and dev(pg, "news.get()") == "none"


@pytest.mark.parametrize("param, title", [("", "Ops sync"), ("short", "Ops sync"), ("long", "Quarterly planning review"),
                                          ("0", None), ("none", None)])
def test_meeting_presets(open_page, param, title):
    pg = open_page(WORK + (f"&cal={param}" if param else ""))
    got = pg.evaluate("__AW_FRAME.signals.calendar.next && __AW_FRAME.signals.calendar.next.title")
    assert (got is None) if title is None else got.startswith(title), got
    if param == "long":
        assert len(got) > 80


def test_mock_news_panel_follows_preset(open_page):
    pg = open_page(WORK + "&news=critical")
    items = pg.evaluate("AW._debug.overlay.mock('news').items")
    assert len(items) == 5 and items[0]["critical"] is True and sum(i["critical"] for i in items) == 1
    dev(pg, "news.set('top')")
    items = pg.evaluate("AW._debug.overlay.mock('news').items")
    assert not any(i["critical"] for i in items)


# ---------------------------------------------------------------- mock panels match the wire shapes
SHAPES = {
    "forecast": ("days", {"date", "label", "hiC", "loC", "condition"}, {"pop", "precipMm"}),
    "calendar": ("events", {"title", "start", "end", "allDay"}, {"location"}),
    "pulse": ("repos", {"name", "lastCommit", "pushedAt", "status"}, {"message"}),
    "news": ("items", {"headline", "source", "published", "critical"}, set()),
    "warnings": ("items", {"headline"}, {"severity", "issued", "expires"}),
}
ISO = r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d$"


@pytest.mark.parametrize("panel", ["forecast", "calendar", "pulse", "finance", "news", "warnings"])
def test_mock_panel_shapes(open_page, panel):
    import re
    pg = open_page(WORK)
    d = pg.evaluate(f"AW._debug.overlay.mock({panel!r})")
    assert d["panel"] == panel and isinstance(d["title"], str) and re.match(ISO, d["ts"])
    if panel == "finance":
        assert {"income", "spent", "net", "balance", "mood", "month", "categories"} <= set(d)
        assert d["net"] == d["income"] - d["spent"] and d["mood"] in ("calm", "drift", "warning")
        assert re.match(r"^\d{4}-\d\d$", d["month"])
        assert all(set(c) == {"name", "amount", "kind"} for c in d["categories"])
        assert len([c for c in d["categories"] if c["kind"] == "expense"]) >= 6
        return
    key, req, opt = SHAPES[panel]
    rows = d[key]
    assert rows and all(req <= set(r) <= req | opt for r in rows), rows
    for r in rows:
        for k in ("start", "end", "published", "issued", "expires", "lastCommit", "pushedAt"):
            if k in r:
                assert re.match(ISO, r[k]), (k, r[k])
    limits = {"forecast": 7, "calendar": 6, "pulse": 5, "news": 5, "warnings": 3}
    assert len(rows) <= limits[panel]
    if panel == "forecast":
        assert len(rows) == 7 and all(r["condition"] in ("clear", "cloudy", "fog", "rain", "storm", "snow") for r in rows)
    if panel == "pulse":
        assert {r["status"] for r in rows} == {"alive", "dormant"}


def test_shown_panel_dates_are_revived(open_page):
    pg = open_page(WORK)
    pg.evaluate("AW.controls.showPanel('calendar')")
    r = pg.evaluate("AW._debug.overlay.data.events.map((e) => e.start instanceof Date && e.end instanceof Date)")
    assert r and all(r)


def test_mock_finance_panel_follows_the_mood(open_page):
    pg = open_page(WORK)
    assert pg.evaluate("AW._debug.overlay.mock('finance').mood") == "calm"
    dev(pg, "finance.set('drift')")
    assert pg.evaluate("AW._debug.overlay.mock('finance').mood") == "drift"


# ---------------------------------------------------------------- regression: mock fallback + keys + HUD
def test_file_url_falls_back_to_mock(open_page):
    pg = open_page(WORK)
    assert pg.evaluate("AW._debug.live.url") is None
    assert pg.evaluate("AW._debug.source()") == "mock"
    s = pg.evaluate("Object.keys(__AW_FRAME.signals)")
    for k in ("time", "daylight", "calendar", "heartbeat", "finances", "weather", "news"):
        assert k in s
    assert pg.evaluate("__AW_FRAME.signals.time instanceof Date && __AW_FRAME.signals.daylight.sunrise instanceof Date")
    assert real_errors(pg) == []


def test_dev_controls_flip_the_mock_signals(open_page):
    pg = open_page(WORK)
    sig = lambda e: pg.evaluate(f"(() => {{ const s = __AW_FRAME.signals; return {e}; }})()")
    assert sig("s.heartbeat[0].up") is True and dev(pg, "hostDown()") is False
    dev(pg, "setHostDown(true)"); pg.wait_for_timeout(60)
    assert sig("s.heartbeat[0].up") is False and sig("s.heartbeat[0].downSince instanceof Date")
    assert sig("s.weather.condition") == "cloudy" and dev(pg, "weather.get()") == "overcast"
    dev(pg, "weather.set('clear')"); pg.wait_for_timeout(60)
    assert sig("s.weather.condition") == "clear" and sig("s.weather.actionable") is None
    assert sig("s.calendar.next && s.calendar.next.title") == "Ops sync"
    dev(pg, "meeting.set('none')"); pg.wait_for_timeout(60)
    assert sig("s.calendar.next") is None
    assert sig("s.finances.mood") == "calm"
    dev(pg, "finance.set('drift')"); pg.wait_for_timeout(60)
    assert sig("s.finances.mood") == "drift"
    assert dev(pg, "live()") == {"available": False, "mock": True}
    dev(pg, "setMock(false)"); pg.wait_for_timeout(60)  # no backend on file://: nothing to go live to
    assert pg.evaluate("AW._debug.source()") == "mock"
    assert real_errors(pg) == []


def test_dev_evening_nudge(open_page):
    pg = open_page("mode=ambient&at=2026-10-09T22:30&elapsed=600")
    e0 = pg.evaluate("__AW_FRAME.ambientElapsed")
    dev(pg, "nudgeEvening(30)"); dev(pg, "nudgeEvening(30)")
    assert dev(pg, "evening()") == 60
    pg.wait_for_timeout(60)
    assert abs(pg.evaluate("__AW_FRAME.ambientElapsed") - e0 - 3600) < 30
    dev(pg, "nudgeEvening(-30)")
    assert dev(pg, "evening()") == 30
    dev(pg, "nudgeEvening(0)")
    assert dev(pg, "evening()") == 0


# config.js assigns AW.config; this init script catches the assignment and switches the developer section off
NO_DEV = ("window.AW = window.AW || {}; Object.defineProperty(window.AW, 'config', { configurable: true, "
          "set(v) { v.devMenu = false; Object.defineProperty(window.AW, 'config', { value: v, writable: true, configurable: true }); } });")


def test_dev_section_can_be_turned_off(open_page):
    """config devMenu: false = no developer controls, and the menu leaves the section out."""
    pg = open_page(WORK, init=NO_DEV)
    assert pg.evaluate("AW.config.devMenu") is False
    assert pg.evaluate("AW.controls.dev") is None
    pg.keyboard.press("m")
    assert pg.evaluate("AW.menu.isOpen() && !AW.menu.el.querySelector('details')")
    assert real_errors(pg) == []


def test_hud(open_page):
    pg = open_page(WORK + "&hud=1&theme=cyberpunk&news=critical")
    text = pg.evaluate("document.getElementById('hud').textContent")
    assert pg.evaluate("getComputedStyle(document.getElementById('hud')).display") == "block"
    first = text.splitlines()[0]
    assert first.startswith("mock | cyberpunk | work (override)"), first
    assert "news CRITICAL 1/3" in first and "overlay -" in first, first
    dev(pg, "news.set('none')"); pg.wait_for_timeout(80)
    hud = pg.evaluate("document.getElementById('hud').textContent")
    assert "news none" in hud and "keys: M menu  , . scene  N panels  B mode" in hud
    assert dev(pg, "hud()") is True
    dev(pg, "setHud(false)"); pg.wait_for_timeout(60)
    assert pg.evaluate("getComputedStyle(document.getElementById('hud')).display") == "none"
