"""B1 — Wikipedia/Wikidata match-INDEX builder.

Three layers, all genuine:
  * Offline UNIT tests over a REAL (trimmed) Wikipedia match-box fixture and synthetic HTML — the parser,
    date logic, allow-list gate and expected-count honesty, no network, no DB.
  * Offline FETCH-PATH tests through the real SSRF-hardened Fetcher with an httpx.MockTransport + fake
    resolver — proving wikipedia_parse_html / wikidata_sparql drive the real retrieval code.
  * DB-backed tests (rolled back per test, skipped without a DB) for register/reconcile/gap reporting.

A separate opt-in live test (test_intl_index_builder_live.py) runs against real Wikipedia/Wikidata.
"""
from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from onestats.core.config import get_settings
from onestats.domain.intl import index_builder as ib
from onestats.domain.intl import match_index as mi
from onestats.domain.research import webextract
from onestats.domain.research.webfetch import Fetcher

FIXTURES = Path(__file__).parent / "fixtures"
PUBLIC_IP = "93.184.216.34"


def public_resolver(_host: str) -> list[str]:
    return [PUBLIC_IP]


# ---- parser over a REAL Wikipedia match-box fixture ----------------------------------------------

def test_parse_match_boxes_real_fixture():
    html = (FIXTURES / "wp_tour_1876_77.html").read_text(encoding="utf-8")
    boxes = webextract.parse_match_boxes(html)
    # the fixture holds the series infobox (skipped) + the two 1876-77 Test match boxes
    assert len(boxes) == 2
    for b in boxes:
        assert {t.lower() for t in b.teams} == {"australia", "england"}
        assert b.summary and "australia" in b.summary.lower()
        assert b.innings_lines, "a Test match box should expose score-bearing innings lines"


def test_parse_match_boxes_skips_series_infobox_and_requires_two_sides():
    # an infobox vevent (series summary) and a one-sided box are both non-matches
    html = """
      <table class="infobox vevent"><tr><th class="summary">Australia v England Series</th></tr></table>
      <table class="vevent"><tr><td><span class="fn org">Australia</span></td></tr></table>
    """
    assert webextract.parse_match_boxes(html) == []


def test_parse_match_boxes_extracts_benchmark_id_without_fetching():
    # an ESPNcricinfo scorecard id in a box is captured as a cross-reference (never fetched).
    html = """
      <table class="vevent">
        <tr><td><span class="fn org">India</span> v <span class="fn org">Pakistan</span></td></tr>
        <tr><td>5 November 1952</td></tr>
        <tr><td class="location">Feroz Shah Kotla, Delhi</td></tr>
        <tr><td>India won by 7 wickets</td></tr>
        <tr><td>201 all out</td><td>156/4</td></tr>
        <tr><td><a href="https://www.espncricinfo.com/series/x/scorecard/63045/india-v-pakistan">Scorecard</a></td></tr>
      </table>
    """
    boxes = webextract.parse_match_boxes(html)
    assert len(boxes) == 1
    b = boxes[0]
    assert {t.lower() for t in b.teams} == {"india", "pakistan"}
    assert b.venue and "kotla" in b.venue.lower()
    assert b.external_refs == {"espncricinfo": "63045"}
    assert b.result and b.result["outcome"] == "win" and b.result["unit"] == "wickets"


# ---- date parsing (unknown stays unknown) --------------------------------------------------------

@pytest.mark.parametrize("strings,expected,precision", [
    (["15 March 1877"], "1877-03-15", "exact"),
    (["5 November 1952"], "1952-11-05", "exact"),
    (["14/01/1905"], "1905-01-14", "exact"),
    (["November 1931"], "1931-11-01", "month"),
    (["1877"], "1877-01-01", "year"),
    (["sometime last winter"], None, "unknown"),
    ([], None, "unknown"),
])
def test_parse_box_date(strings, expected, precision):
    assert ib.parse_box_date(strings) == (expected, precision)


def test_parse_box_date_rejects_impossible_day():
    # 31 February is not a real day: we must NOT coerce a fake day, but we DID observe the month —
    # so it honestly degrades to month precision (first of the month), never an invented 31 Feb.
    assert ib.parse_box_date(["31 February 1900"]) == ("1900-02-01", "month")


# ---- fetch allow-list gate (legitimate sources only, fail closed) --------------------------------

class _StubFetcher:
    def __init__(self):
        self.calls: list[str] = []

    def fetch(self, url, *, _robots_check=True):
        self.calls.append(url)
        return httpx.Response  # sentinel; never inspected in these tests


def test_guarded_fetch_blocks_benchmark_hosts():
    f = _StubFetcher()
    for url in ["https://www.espncricinfo.com/series/x/scorecard/1.html",
                "https://cricketstatz.example/match/1",
                "http://169.254.169.254/latest/meta-data/"]:
        with pytest.raises(ib.SourceNotAllowed):
            ib.guarded_fetch(f, url)
    assert f.calls == []  # nothing off-list ever reached the fetcher


def test_guarded_fetch_allows_wikipedia_and_wikidata():
    f = _StubFetcher()
    for url in ["https://en.wikipedia.org/w/api.php?x=1",
                "https://query.wikidata.org/sparql?x=1",
                "https://www.wikidata.org/w/api.php?x=1"]:
        ib.guarded_fetch(f, url)
    assert len(f.calls) == 3


# ---- fetch-path tests through the REAL Fetcher (offline via MockTransport) ------------------------

def _mock_fetcher(handler) -> Fetcher:
    from onestats.domain.research import webfetch
    return Fetcher(transport=httpx.MockTransport(handler), resolver=public_resolver, respect_robots=False,
                   allowed_content_types=(*webfetch.ALLOWED_CONTENT_TYPES, "application/json"))


def test_wikipedia_parse_html_drives_real_fetcher():
    body = json.dumps({"parse": {"title": "X", "text": {"*": "<table class='vevent'></table>"}}})

    def handler(request: httpx.Request) -> httpx.Response:
        assert "en.wikipedia.org" in str(request.url)
        return httpx.Response(200, headers={"content-type": "application/json"}, text=body)

    html = ib.wikipedia_parse_html(_mock_fetcher(handler), "Some tour 1900")
    assert html is not None and "vevent" in html


def test_wikipedia_parse_html_missing_page_returns_none():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "application/json"},
                              text=json.dumps({"error": {"code": "missingtitle"}}))

    assert ib.wikipedia_parse_html(_mock_fetcher(handler), "Nonexistent") is None


def test_wikidata_match_count_parses_or_none():
    ok = json.dumps({"results": {"bindings": [{"n": {"value": "12"}}]}})

    def handler(request: httpx.Request) -> httpx.Response:
        assert "query.wikidata.org" in str(request.url)
        return httpx.Response(200, headers={"content-type": "application/json"}, text=ok)

    assert ib.wikidata_match_count(_mock_fetcher(handler), "test", 1877, 1900) == 12

    def boom(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="server error")

    assert ib.wikidata_match_count(_mock_fetcher(boom), "test", 1877, 1900) is None


# ---- season link extraction ----------------------------------------------------------------------

def test_parse_season_series_links_follows_tours_skips_namespaces():
    html = """
      <a href="/wiki/English_cricket_team_in_Australia_in_1876%E2%80%9377">tour</a>
      <a href="/wiki/2004_ICC_Champions_Trophy">trophy</a>
      <a href="/wiki/File:Foo_cricket_team_in_bar.jpg">image</a>
      <a href="/wiki/Category:Cricket_tour_of_X">cat</a>
      <a href="/wiki/Unrelated_article">no</a>
    """
    links = ib.parse_season_series_links(html)
    assert any("English cricket team in Australia" in t for t in links)
    assert any("Champions Trophy" in t for t in links)
    assert not any(t.startswith(("File:", "Category:")) for t in links)
    assert not any("Unrelated" in t for t in links)


# ---- expected-count honesty (no DB needed for the refusal paths) ---------------------------------

def test_reconcile_expected_refuses_single_source():
    r = ib.reconcile_expected(None, None, "actor", format="test", period="all",
                              counts={"wikipedia": 2360})
    assert r["set"] is False and "two sources" in r["reason"]


def test_reconcile_expected_refuses_disagreement():
    r = ib.reconcile_expected(None, None, "actor", format="test", period="all",
                              counts={"wikipedia": 2360, "wikidata": 2355})
    assert r["set"] is False and "disagree" in r["reason"]
    assert r["conflict"]  # the differing claims are reported, never averaged or picked


# =================================================================================================
# DB-backed: rolled back per test, skipped without a live database.
# =================================================================================================

settings = get_settings()
dbmark = pytest.mark.skipif(not settings.db_configured, reason="no live database credential configured")
ACTOR = "22222222-2222-2222-2222-222222222222"


@pytest.fixture
def conn():
    from sqlalchemy import create_engine
    eng = create_engine(settings.database_url, future=True)
    with eng.connect() as c:
        trans = c.begin()
        try:
            yield c
        finally:
            trans.rollback()
    eng.dispose()


def _ws(conn, name):
    from sqlalchemy import text

    from onestats.db.workspace import set_workspace
    wid = conn.execute(text("INSERT INTO workspace(name, type) VALUES (:n,'international') RETURNING id"),
                       {"n": name}).scalar_one()
    conn.execute(text("INSERT INTO app_user(id, username) VALUES (:a, :u) ON CONFLICT (id) DO NOTHING"),
                 {"a": ACTOR, "u": f"idx-{name}"})
    set_workspace(conn, wid)
    return wid


def _box(teams, dates, summary=None, venue=None, refs=None):
    return webextract.MatchBox(summary=summary or f"{teams[0]} v {teams[1]}", teams=list(teams),
                               dates=list(dates), venue=venue, external_refs=refs or {})


@dbmark
def test_register_match_box_creates_gap_entry(conn):
    wid = _ws(conn, "IB GAP")
    out = ib.register_match_box(conn, wid, ACTOR, format="test",
                                box=_box(["Australia", "England"], ["15 March 1877"]),
                                page_title="English cricket team in Australia in 1876-77", idx=0)
    assert out.action == "indexed_gap"
    assert out.start_date == "1877-03-15" and out.date_precision == "exact"
    e = mi.find_by_source_ref(conn, wid, "wikipedia", out.source_refs["wikipedia"])
    assert e is not None and e["official_status"] == "candidate"  # held for research, not auto-imported


@dbmark
def test_register_match_box_is_idempotent_per_page(conn):
    wid = _ws(conn, "IB IDEMPOTENT")
    b = _box(["India", "Pakistan"], ["5 November 1952"])
    first = ib.register_match_box(conn, wid, ACTOR, format="test", box=b, page_title="Tour X", idx=2)
    again = ib.register_match_box(conn, wid, ACTOR, format="test", box=b, page_title="Tour X", idx=2)
    assert first.entry_id == again.entry_id  # same per-page ref reconciles, never duplicates


@dbmark
def test_reconcile_wikipedia_onto_imported_cricsheet_entry(conn):
    from sqlalchemy import text
    wid = _ws(conn, "IB RECONCILE")
    # simulate a Cricsheet-imported match + its linked index entry
    mid = conn.execute(text("INSERT INTO match(workspace_id, format, match_date) "
                            "VALUES (:w,'odi','1971-01-05') RETURNING id"), {"w": wid}).scalar_one()
    entry = mi.register(conn, wid, ACTOR, format="odi", source_refs={"cricsheet": "odi-1"},
                        start_date="1971-01-05", team_a="Australia", team_b="England")
    mi.link_match(conn, wid, ACTOR, entry["id"], mid)
    # the same match observed on Wikipedia should reconcile ONTO the existing entry, not duplicate
    out = ib.register_match_box(conn, wid, ACTOR, format="odi",
                                box=_box(["England", "Australia"], ["5 January 1971"],
                                         refs={"espncricinfo": "64148"}),
                                page_title="First ODI", idx=0)
    assert out.action == "reconciled_existing" and out.entry_id == str(entry["id"])
    refreshed = mi.find_by_source_ref(conn, wid, "cricsheet", "odi-1")
    assert refreshed["source_refs"].get("wikipedia")        # wiki ref merged on
    assert refreshed["source_refs"].get("espncricinfo") == "64148"  # benchmark id stored, not fetched
    assert conn.execute(text("SELECT count(*) FROM match_index_entry WHERE workspace_id=:w"),
                        {"w": wid}).scalar_one() == 1  # no duplicate created


@dbmark
def test_missing_matches_and_gap_summary(conn):
    wid = _ws(conn, "IB MISSING")
    # one recognised indexed-but-unimported, one imported
    from sqlalchemy import text
    mi.register(conn, wid, ACTOR, format="test", source_refs={"wikipedia": "A#box0"},
                official_status="recognised", start_date="1877-03-15", team_a="Australia", team_b="England")
    mid = conn.execute(text("INSERT INTO match(workspace_id, format, match_date) "
                            "VALUES (:w,'test','1877-03-31') RETURNING id"), {"w": wid}).scalar_one()
    e2 = mi.register(conn, wid, ACTOR, format="test", source_refs={"cricsheet": "t-2"},
                     official_status="recognised", start_date="1877-03-31",
                     team_a="Australia", team_b="England")
    mi.link_match(conn, wid, ACTOR, e2["id"], mid)
    missing = ib.missing_matches(conn, wid, format="test")
    assert len(missing) == 1 and missing[0]["start_date"].isoformat() == "1877-03-15"
    summ = ib.gap_summary(conn, wid)["test"]
    assert summ["indexed"] == 2 and summ["imported"] == 1 and summ["missing"] == 1
    assert summ["expected"] is None  # unknown until reconciled — never zero


@dbmark
def test_reconcile_expected_sets_only_on_agreement(conn):
    wid = _ws(conn, "IB EXPECTED")
    r = ib.reconcile_expected(conn, wid, ACTOR, format="test", period="all",
                              counts={"wikipedia": 2360, "wikidata": 2360})
    assert r["set"] is True and r["expected_count"] == 2360
    cov = mi.get_coverage(conn, wid, "test", "all")
    assert cov["expected_count"] == 2360 and cov["coverage_state"] == "reconciled"
