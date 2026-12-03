"""Playwright UI tests: filters, sorting, detail panel, compare, decide-for-me, and the live-ratings path
(mocked /api endpoints, so no keys are needed). Run: .venv/bin/python -m pytest tests/test_ui.py"""
import json
import socket
import sys
import threading
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
pw = pytest.importorskip("playwright.sync_api")

if not (ROOT / "web" / "data" / "restaurants.json").exists():
    pytest.skip("build the data first", allow_module_level=True)


@pytest.fixture(scope="module")
def base_url():
    import serve
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    srv = ThreadingHTTPServer(("127.0.0.1", port), partial(serve.Handler, directory=str(ROOT / "web")))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{port}/"
    srv.shutdown()


@pytest.fixture(scope="module")
def browser():
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def page(browser, base_url):
    ctx = browser.new_context(viewport={"width": 1300, "height": 900})
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(base_url)
    pg.wait_for_selector(".card", timeout=60000)
    yield pg
    assert not errors, errors
    ctx.close()


def count(pg):
    return int(pg.text_content("#count").split(" ")[0].replace(",", ""))


def test_loads_and_sorts_by_score(page):
    assert count(page) > 5000
    first = page.locator(".card .ring b").first.text_content()
    assert first.strip().isdigit()


def test_critics_preset_and_reset(page):
    total = count(page)
    page.click("[data-preset=critics]")
    page.wait_for_function(f"!document.querySelector('#count').textContent.startsWith('{total:,}')")
    n = count(page)
    assert 20 < n < 300
    assert page.locator(".card .bd.mi, .card .bd.cr").count() > 0
    page.click("[data-preset=reset]")
    page.wait_for_function(f"document.querySelector('#count').textContent.startsWith('{total:,}')")


def test_search_and_filters(page):
    total = count(page)
    page.fill("#q", "Quetzal")
    page.wait_for_function(f"!document.querySelector('#count').textContent.startsWith('{total:,}')", timeout=5000)
    assert count(page) < 10
    assert page.locator(".card h3").first.text_content() == "Quetzal"
    page.fill("#q", "")
    page.click("#filtersBtn")
    page.click("[data-bool=patio]")
    page.wait_for_timeout(300)
    n_patio = count(page)
    assert 100 < n_patio < 5000
    page.click("[data-bool=hideChains]")
    page.wait_for_timeout(300)
    assert count(page) <= n_patio
    page.click("#closeDrawer")


def test_sort_by_name(page):
    page.select_option("#sort", "name")
    page.wait_for_timeout(300)
    names = page.locator(".card h3").all_text_contents()[:10]
    assert names == sorted(names, key=str.lower) or names == sorted(names)


def test_detail_panel(page):
    page.fill("#q", "Sushi Masaki Saito")
    page.wait_for_timeout(500)
    page.click(".card")
    page.wait_for_selector("#sheet:not([hidden])")
    body = page.text_content("#sheetBody")
    assert "Michelin" in body and "Health inspections" in body and "Why this score" in body
    page.keyboard.press("Escape")
    assert page.locator("#sheet").is_hidden()


def test_compare(page):
    boxes = page.locator("[data-cmp]")
    for i in range(3):
        boxes.nth(i).check()
    assert page.locator("#compareTray").is_visible()
    boxes.nth(3).click()                      # a 4th is refused
    assert not boxes.nth(3).is_checked()
    page.click("#compareGo")
    assert page.locator("#sheetBody table th").count() >= 4
    page.keyboard.press("Escape")


def test_decide_for_me(page):
    page.click("[data-preset=critics]")
    page.wait_for_timeout(400)
    page.click("#decide")
    page.wait_for_selector("#sheet:not([hidden])")
    assert "Decided for you" in page.text_content("#sheetBody")


def test_about(page):
    page.click("#aboutLink")
    assert "How the score works" in page.text_content("#sheetBody")


def test_live_ratings_path(browser, base_url):
    """Mock the server: status says Google is on; /api/live returns ratings. Crowd bars must appear."""
    ctx = browser.new_context()
    pg = ctx.new_page()
    pg.route("**/api/status", lambda r: r.fulfill(json={"providers": {"google": True}, "shortlist_n": 40}))

    def live(route):
        ids = json.loads(route.request.post_data)["ids"]
        route.fulfill(json={"results": {i: {"google": {"rating": 4.6, "count": 800, "url": None,
                                                         "attribution": "Google Maps"}} for i in ids}, "note": None})
    pg.route("**/api/live", live)
    pg.goto(base_url)
    pg.wait_for_selector(".plat", timeout=60000)
    assert "Google Maps" in pg.text_content(".plat")
    assert "Live ratings on" in pg.text_content("#liveBar")
    ctx.close()


def test_insights_and_opening_soon(page):
    page.click("#insightsBtn")
    page.wait_for_selector("#sheet:not([hidden])")
    body = page.text_content("#sheetBody")
    assert "New openings per month" in body and "Cuisine mix" in body
    assert page.locator(".cols i").count() == 24
    page.keyboard.press("Escape")
    page.click("#soonBtn")
    assert page.locator(".soon li").count() > 10
    page.keyboard.press("Escape")


def test_long_standing_preset(page):
    page.click("[data-preset=classics]")
    page.wait_for_timeout(400)
    assert 100 < count(page) < 10000
    assert "Since " in page.locator(".card .badges").first.text_content()
