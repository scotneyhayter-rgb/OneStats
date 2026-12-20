"""B4 — identity resolution for Wikipedia-sourced matches.

DB-backed (rolled back; skipped without a DB): proves the safe resolution ladder — Wikidata id, then
Wikipedia title, then name+context — resolves stably and idempotently, and that ambiguity ALWAYS becomes
a duplicate-review (never an auto-merge). One offline test pins that a partial scorecard carries the
per-player Wikipedia links identity uses.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from onestats.core.config import get_settings
from onestats.domain.intl import identity_resolve as ir
from onestats.domain.intl import wikipedia_scorecard as ws
from onestats.domain.research import webextract

FIXTURES = Path(__file__).parent / "fixtures"


def test_partial_scorecard_carries_person_links_for_identity():
    box = webextract.parse_match_boxes((FIXTURES / "wp_tour_1876_77.html").read_text(encoding="utf-8"))[0]
    card = ws.extract_scorecard(box, source_url="u")
    assert card.person_links.get("john selby") == "John Selby (cricketer)"
    assert card.person_links.get("charles bannerman") == "Charles Bannerman"


# =================================================================================================
settings = get_settings()
dbmark = pytest.mark.skipif(not settings.db_configured, reason="no live database credential configured")
ACTOR = "44444444-4444-4444-4444-444444444444"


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
                 {"a": ACTOR, "u": f"ir-{name}"})
    set_workspace(conn, wid)
    return wid


@dbmark
def test_wikidata_id_resolves_confidently_and_idempotently(conn):
    wid = _ws(conn, "IR WIKIDATA")
    r1 = ir.Resolution()
    p1 = ir.resolve_person(conn, wid, ACTOR, name="Charles Bannerman", match_ref="m1",
                           wikidata_qid="Q2963480", resolution=r1)
    r2 = ir.Resolution()
    p2 = ir.resolve_person(conn, wid, ACTOR, name="Charlie Bannerman", match_ref="m2",
                           wikidata_qid="Q2963480", resolution=r2)
    assert p1 == p2                          # same Q-id -> same person, even with a different display name
    assert r2.created == [] and r2.reviews_queued == []   # confident, no duplicate-review


@dbmark
def test_wikipedia_title_resolves_and_queues_review_vs_bare_same_name(conn):
    from onestats.domain import people
    wid = _ws(conn, "IR WPTITLE")
    # a pre-existing bare "John Selby" (no stable id)
    people.create_person(conn, wid, ACTOR, display_name="John Selby")
    res = ir.Resolution()
    pid = ir.resolve_person(conn, wid, ACTOR, name="John Selby", match_ref="m1",
                            wikipedia_title="John Selby (cricketer)", resolution=res)
    # resolving the SAME title again returns the same person, no new review
    res2 = ir.Resolution()
    again = ir.resolve_person(conn, wid, ACTOR, name="John Selby", match_ref="m2",
                              wikipedia_title="John Selby (cricketer)", resolution=res2)
    assert again == pid
    assert "John Selby" in res.reviews_queued   # the bare same-name person raised a review (not a merge)
    assert res2.reviews_queued == []
    reviews = person_resolution_reviews(conn)
    assert len(reviews) == 1 and reviews[0]["status"] == "pending"


@dbmark
def test_name_only_creates_distinct_people_and_queues_review(conn):
    wid = _ws(conn, "IR NAMEONLY")
    res = ir.Resolution()
    # same name, two different matches, no stable id -> two DISTINCT people + a review (never merged)
    a = ir.resolve_person(conn, wid, ACTOR, name="A. Smith", match_ref="match-1", resolution=res)
    b = ir.resolve_person(conn, wid, ACTOR, name="A. Smith", match_ref="match-2", resolution=res)
    assert a != b
    assert res.reviews_queued.count("A. Smith") >= 1
    # re-resolving match-1 is idempotent
    again = ir.resolve_person(conn, wid, ACTOR, name="A. Smith", match_ref="match-1", resolution=ir.Resolution())
    assert again == a


@dbmark
def test_resolve_scorecard_identities_uses_links_and_never_merges(conn):
    wid = _ws(conn, "IR CARD")
    box = webextract.parse_match_boxes((FIXTURES / "wp_tour_1876_77.html").read_text(encoding="utf-8"))[0]
    card = ws.extract_scorecard(box, source_url="u")
    res = ir.resolve_scorecard_identities(conn, wid, ACTOR, card=card, match_ref="1877-1")
    # both sides + each named player resolved; the Wikipedia title was used as the stable ref
    assert res.resolved.get("team:Australia") and res.resolved.get("team:England")
    from onestats.domain.intl.identity_resolve import WIKIPEDIA_SS, _by_identity
    assert _by_identity(conn, WIKIPEDIA_SS, "John Selby (cricketer)") is not None


def person_resolution_reviews(conn):
    from onestats.domain import person_resolution
    return person_resolution.list_reviews(conn, status="pending")
