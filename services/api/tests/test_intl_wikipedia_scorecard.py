"""B2 — Wikipedia PARTIAL scorecard extractor.

Offline, over the real trimmed Wikipedia match-box fixture + targeted units. Proves the extractor reads
the genuine innings structure, is honest about what Wikipedia does NOT provide (wickets unknown, batting
team assumed), flags ambiguous totals rather than resolving them, and handles 6- vs 8-ball overs on the
caller's say-so (never assuming the era itself).
"""
from __future__ import annotations

from pathlib import Path

import pytest

from onestats.domain.intl import wikipedia_scorecard as ws
from onestats.domain.research import webextract

FIXTURES = Path(__file__).parent / "fixtures"


def _boxes():
    return webextract.parse_match_boxes((FIXTURES / "wp_tour_1876_77.html").read_text(encoding="utf-8"))


def test_first_test_1877_extracts_all_four_innings_and_the_first_century():
    card = ws.extract_scorecard(_boxes()[0], source_url="https://en.wikipedia.org/wiki/x",
                                start_date="1877-03-15", date_precision="exact")
    assert card.partial is True
    assert [inn.runs for inn in card.innings] == [245, 196, 104, 108]
    # Charles Bannerman's 165 — the first century in Test cricket — read straight from the box
    assert card.innings[0].top_scorer["name"] == "Charles Bannerman"
    assert card.innings[0].top_scorer["runs"] == 165
    assert card.innings[0].top_bowler == {"name": "Alfred Shaw", "wickets": 3, "runs": 51, "overs": "55.3"}
    assert card.provenance["source"] == "wikipedia"
    assert "partial" in card.provenance["completeness"]


def test_second_test_fourth_innings_total_oriented_correctly():
    card = ws.extract_scorecard(_boxes()[1], source_url="https://en.wikipedia.org/wiki/x")
    inn4 = card.innings[3]
    assert inn4.runs == 122 and inn4.wickets == 6 and inn4.total_ambiguous is False


def test_unknowns_stay_none_and_assumptions_are_flagged():
    card = ws.extract_scorecard(_boxes()[0], source_url="u")
    # Wikipedia's box does not say how many wickets fell in a completed-total innings -> unknown, not 0
    assert all(inn.wickets is None for inn in card.innings[:3])
    assert all(inn.batting_team_assumed for inn in card.innings)
    assert any("ASSUMED by alternation" in w for w in card.warnings)


@pytest.mark.parametrize("line,runs,wkts,amb", [
    ("245 (169.3 overs)", 245, None, False),
    ("196", 196, None, False),
    ("245 all out", 245, 10, False),          # "all out" => 10 down, now known
    ("122/6 (52 overs)", 122, 6, False),       # English runs/wickets
    ("6/122 (52.1 overs)", 122, 6, False),     # Australian wickets/runs
    ("6/8", None, None, True),                 # genuinely ambiguous: both <= 10, resolve nothing
])
def test_parse_total_orientation_and_ambiguity(line, runs, wkts, amb):
    r, w, _overs, ambiguous, _raw = ws._parse_total(line)
    assert (r, w, ambiguous) == (runs, wkts, amb)


def test_overs_to_balls_respects_era_balls_per_over():
    assert ws._overs_to_balls("55.3", balls_per_over=6) == 55 * 6 + 3
    assert ws._overs_to_balls("55.3", balls_per_over=8) == 55 * 8 + 3   # 8-ball-over era
    assert ws._overs_to_balls(None) is None
    assert ws._overs_to_balls("bad") is None


def test_empty_box_is_honest_not_fabricated():
    card = ws.extract_scorecard(webextract.MatchBox(teams=["A", "B"], raw_text="A\nv\nB"),
                                source_url="u")
    assert card.innings == []
    assert any("no innings totals" in w for w in card.warnings)
    assert card.partial is True
