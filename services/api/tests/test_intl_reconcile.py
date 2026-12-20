"""B3 — multi-source reconciliation + fact-level provenance.

Offline unit tests pin the fact scheme and the honesty of normalisation (unknown/assumed/ambiguous ->
no comparable value). DB-backed tests (rolled back; skipped without a DB) prove claims are attributed
per source, agreement raises bounded confidence, and disagreement is surfaced for review — never
auto-resolved.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from onestats.core.config import get_settings
from onestats.domain.intl import reconcile as rc
from onestats.domain.intl import wikipedia_scorecard as ws
from onestats.domain.research import webextract

FIXTURES = Path(__file__).parent / "fixtures"


def _card():
    box = webextract.parse_match_boxes((FIXTURES / "wp_tour_1876_77.html").read_text(encoding="utf-8"))[0]
    return ws.extract_scorecard(box, source_url="https://en.wikipedia.org/wiki/x",
                                start_date="1877-03-15", date_precision="exact")


# ---- fact scheme (pure) --------------------------------------------------------------------------

def test_scorecard_facts_scheme_and_values():
    facts = {f.field_path: f for f in rc.scorecard_facts(_card())}
    assert facts["start_date"].normalised_value == "1877-03-15"
    assert facts["innings.1.runs"].normalised_value == "245"
    assert facts["innings.1.top_scorer"].normalised_value == "charles bannerman|165"
    assert facts["innings.1.top_bowler"].normalised_value == "alfred shaw|3/51"


def test_assumed_and_unknown_facts_have_no_comparable_value():
    facts = {f.field_path: f for f in rc.scorecard_facts(_card())}
    # batting team is assumed by alternation -> preserved raw, but NOT comparable (normalised None)
    bt = facts["innings.1.batting_team"]
    assert bt.claimed_value == "Australia" and bt.normalised_value is None and "ASSUMED" in bt.note
    # a completed innings' wickets are unknown -> no wickets fact at all (never recorded as 0)
    assert "innings.1.wickets" not in facts


def test_ambiguous_total_recorded_raw_without_normalised():
    card = ws.PartialScorecard(teams=["A", "B"], source_url="u",
                               innings=[ws.InningsLine(sequence=1, total_ambiguous=True, raw_total="6/8")])
    facts = {f.field_path: f for f in rc.scorecard_facts(card)}
    assert "innings.1.total" in facts
    assert facts["innings.1.total"].claimed_value == "6/8"
    assert facts["innings.1.total"].normalised_value is None   # never oriented/guessed


def test_partial_date_is_preserved_but_not_comparable():
    card = ws.PartialScorecard(teams=["A", "B"], source_url="u", start_date="1931-11-01",
                               date_precision="month")
    facts = {f.field_path: f for f in rc.scorecard_facts(card)}
    assert facts["start_date"].claimed_value == "1931-11-01"
    assert facts["start_date"].normalised_value is None  # month precision isn't an exact-date claim


# =================================================================================================
# DB-backed: rolled back per test, skipped without a live database.
# =================================================================================================

settings = get_settings()
dbmark = pytest.mark.skipif(not settings.db_configured, reason="no live database credential configured")
ACTOR = "33333333-3333-3333-3333-333333333333"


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
                 {"a": ACTOR, "u": f"rc-{name}"})
    set_workspace(conn, wid)
    return wid


def _draft_match(conn, wid):
    from onestats.domain import matches
    return matches.create_match(conn, wid, ACTOR, format="test", match_date="1877-03-15", status="draft")


@dbmark
def test_register_wikipedia_source_is_idempotent(conn):
    wid = _ws(conn, "RC SRC")
    url = "https://en.wikipedia.org/wiki/English_cricket_team_in_Australia_in_1876-77"
    s1 = rc.register_wikipedia_source(conn, wid, ACTOR, url=url, title="Tour 1876-77")
    s2 = rc.register_wikipedia_source(conn, wid, ACTOR, url=url, title="Tour 1876-77")
    assert str(s1["id"]) == str(s2["id"])
    assert s1["copyright_status"] == "CC BY-SA"


@dbmark
def test_single_source_claims_are_agreed_not_conflicted(conn):
    wid = _ws(conn, "RC SINGLE")
    mid = _draft_match(conn, wid)
    src = rc.register_wikipedia_source(conn, wid, ACTOR, url="https://en.wikipedia.org/wiki/x", title="x")
    rc.record_scorecard_claims(conn, wid, ACTOR, match_id=mid, source_id=src["id"], card=_card())
    view = rc.reconcile(conn, wid, mid)
    assert view["needs_review"] is False and view["conflict_count"] == 0
    runs = next(a for a in view["agreed_fields"] if a["field_path"] == "innings.1.runs")
    assert runs["value"] == "245" and runs["sources"] == 1 and runs["confidence"] <= rc.MAX_CONFIDENCE


@dbmark
def test_agreement_across_two_sources_raises_confidence(conn):
    wid = _ws(conn, "RC AGREE")
    mid = _draft_match(conn, wid)
    s1 = rc.register_wikipedia_source(conn, wid, ACTOR, url="https://en.wikipedia.org/wiki/a", title="a")
    s2 = rc.register_wikipedia_source(conn, wid, ACTOR, url="https://en.wikipedia.org/wiki/b", title="b")
    rc.record_scorecard_claims(conn, wid, ACTOR, match_id=mid, source_id=s1["id"], card=_card())
    rc.record_scorecard_claims(conn, wid, ACTOR, match_id=mid, source_id=s2["id"], card=_card())
    view = rc.reconcile(conn, wid, mid)
    runs = next(a for a in view["agreed_fields"] if a["field_path"] == "innings.1.runs")
    assert runs["sources"] == 2 and runs["confidence"] > rc.BASE_CONFIDENCE["wikipedia"]
    assert runs["confidence"] <= rc.MAX_CONFIDENCE


@dbmark
def test_disagreement_is_surfaced_for_review_not_resolved(conn):
    wid = _ws(conn, "RC CONFLICT")
    mid = _draft_match(conn, wid)
    s1 = rc.register_wikipedia_source(conn, wid, ACTOR, url="https://en.wikipedia.org/wiki/a", title="a")
    s2 = rc.register_wikipedia_source(conn, wid, ACTOR, url="https://en.wikipedia.org/wiki/b", title="b")
    card_a = ws.PartialScorecard(teams=["A", "B"], source_url="a",
                                 innings=[ws.InningsLine(sequence=1, runs=245)])
    card_b = ws.PartialScorecard(teams=["A", "B"], source_url="b",
                                 innings=[ws.InningsLine(sequence=1, runs=246)])  # one run different
    rc.record_scorecard_claims(conn, wid, ACTOR, match_id=mid, source_id=s1["id"], card=card_a)
    rc.record_scorecard_claims(conn, wid, ACTOR, match_id=mid, source_id=s2["id"], card=card_b)
    view = rc.reconcile(conn, wid, mid)
    assert view["needs_review"] is True and view["conflict_count"] == 1
    conflict = view["conflicts"][0]
    assert conflict["field_path"] == "innings.1.runs"
    # both claims are kept side by side; neither is picked
    values = {c["normalised_value"] for c in conflict["claims"]}
    assert values == {"245", "246"}
    assert not any(a["field_path"] == "innings.1.runs" for a in view["agreed_fields"])
