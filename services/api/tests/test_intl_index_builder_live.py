"""Live-source acceptance for the B1 index builder — GENUINE Wikipedia + Wikidata, no mocks.

OPT-IN only: skipped unless ``ONESTATS_LIVE_INTL_TEST=1``, so normal CI never touches the network. When
enabled it drives the REAL retrieval path (SSRF-hardened Fetcher → allow-list gate → MediaWiki/Wikidata
APIs) against live data, proving the parser extracts real match boxes and the allow-list truly blocks a
benchmark host. It asserts STRUCTURE (matches were found, allow-list enforced), never a fabricated exact
count — live pages change.

Run it manually:
    ONESTATS_LIVE_INTL_TEST=1 .venv/Scripts/python -m pytest tests/test_intl_index_builder_live.py -s
"""
from __future__ import annotations

import os

import pytest

from onestats.domain.intl import index_builder as ib
from onestats.domain.intl import sources
from onestats.domain.research import webextract
from onestats.domain.research.webfetch import Fetcher

_enabled = os.environ.get("ONESTATS_LIVE_INTL_TEST") == "1"
pytestmark = pytest.mark.skipif(not _enabled, reason="set ONESTATS_LIVE_INTL_TEST=1 to run live")


def _fetcher() -> Fetcher:
    # accept JSON from the programmatic APIs; real DNS + real network
    from onestats.domain.research import webfetch
    return Fetcher(respect_robots=True,
                   allowed_content_types=(*webfetch.ALLOWED_CONTENT_TYPES, "application/json"))


def test_live_wikipedia_tour_article_yields_real_match_boxes():
    f = _fetcher()
    html = ib.wikipedia_parse_html(f, "English cricket team in Australia in 1876–77")
    assert html, "live Wikipedia fetch failed"
    boxes = webextract.parse_match_boxes(html)
    print("\nLIVE match boxes:", [(b.teams, b.dates[:1], b.venue) for b in boxes])
    assert boxes, "no match boxes parsed from a real tour article"
    # the first Test ever: Australia v England, 1877 — assert the STRUCTURE, not a fixed count
    assert any({t.lower() for t in b.teams} == {"australia", "england"} for b in boxes)
    for b in boxes:
        assert len(b.teams) == 2


def test_live_season_links_and_wikidata_count_are_honest():
    f = _fetcher()
    season = ib.wikipedia_parse_html(f, ib.season_article_title(2004))
    assert season, "live season fetch failed"
    links = ib.parse_season_series_links(season)
    print("LIVE 2004 series links (sample):", links[:8], "… total", len(links))
    assert links, "a real season article should link to tour/series pages"
    # Wikidata count is a genuine query; it may legitimately be sparse — assert it is an int or None,
    # never fabricated.
    n = ib.wikidata_match_count(f, "test", 2004, 2004)
    print("LIVE Wikidata cricket-match items in 2004:", n)
    assert n is None or isinstance(n, int)


def test_live_allowlist_blocks_benchmark_host():
    f = _fetcher()
    # even with a real fetcher, a benchmark host is refused BEFORE any request leaves
    with pytest.raises(ib.SourceNotAllowed):
        ib.guarded_fetch(f, "https://www.espncricinfo.com/ci/engine/match/62395.html")
    assert not sources.is_fetchable("espncricinfo.com")
