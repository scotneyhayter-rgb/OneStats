"""B5 — map a Wikipedia partial scorecard to an UNAPPROVED draft.

DB-backed (rolled back; skipped without a DB). Proves the draft is created unapproved and partial, the
known innings total is stored as an official override (not fabricated batting entries), re-import is
idempotent, an approved/verified match is never overwritten, and the match-index links only a recognised
entry.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from onestats.core.config import get_settings
from onestats.domain.intl import wikipedia_import as wi
from onestats.domain.intl import wikipedia_scorecard as ws
from onestats.domain.research import webextract

FIXTURES = Path(__file__).parent / "fixtures"


def _card(idx=0, start_date="1877-03-15"):
    box = webextract.parse_match_boxes((FIXTURES / "wp_tour_1876_77.html").read_text(encoding="utf-8"))[idx]
    return ws.extract_scorecard(box, source_url="https://en.wikipedia.org/wiki/tour",
                                start_date=start_date, date_precision="exact")


settings = get_settings()
dbmark = pytest.mark.skipif(not settings.db_configured, reason="no live database credential configured")
ACTOR = "55555555-5555-5555-5555-555555555555"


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
                 {"a": ACTOR, "u": f"wi-{name}"})
    set_workspace(conn, wid)
    return wid


@dbmark
def test_import_creates_unapproved_partial_draft_with_official_totals(conn):
    from sqlalchemy import text

    from onestats.domain import innings as inn
    wid = _ws(conn, "WI DRAFT")
    r = wi.import_partial_scorecard(conn, wid, ACTOR, card=_card(0), format="test",
                                    source_ref="tour-1877#box0",
                                    source_url="https://en.wikipedia.org/wiki/tour", official_status="recognised")
    assert r["status"] == "created" and r["approved"] is False and r["partial"] is True
    mid = r["match_id"]
    # match is a draft, not approved; home/away unknown
    row = conn.execute(text("SELECT status, approval_status, home_away_known FROM match WHERE id = :m"),
                       {"m": mid}).mappings().first()
    assert row["status"] == "draft" and row["home_away_known"] is False
    # the innings totals are stored as official overrides (not fabricated batting entries)
    inns = inn.list_innings(conn, mid)
    assert [i["official_total"] for i in inns] == [245, 196, 104, 108]
    # only the KNOWN top scorer/bowler are written — a partial card, not a full XI
    bat = conn.execute(text("SELECT count(*) FROM batting_entry be JOIN innings i ON i.id=be.innings_id "
                            "WHERE i.match_id = :m"), {"m": mid}).scalar_one()
    assert bat == 4  # one notable scorer per innings
    assert r["provenance_claims"] > 0


@dbmark
def test_reimport_is_idempotent_replaces_draft(conn):
    from sqlalchemy import text
    wid = _ws(conn, "WI IDEMPOTENT")
    a = wi.import_partial_scorecard(conn, wid, ACTOR, card=_card(0), format="test",
                                    source_ref="tour-1877#box0", official_status="recognised")
    b = wi.import_partial_scorecard(conn, wid, ACTOR, card=_card(0), format="test",
                                    source_ref="tour-1877#box0", official_status="recognised")
    assert b["status"] == "updated"
    n = conn.execute(text("SELECT count(*) FROM match WHERE workspace_id = :w AND source_system='wikipedia' "
                          "AND source_ref = 'tour-1877#box0'"), {"w": wid}).scalar_one()
    assert n == 1  # replaced, not duplicated


@dbmark
def test_import_never_overwrites_approved_match(conn):
    from sqlalchemy import text
    wid = _ws(conn, "WI PROTECT")
    wi.import_partial_scorecard(conn, wid, ACTOR, card=_card(0), format="test",
                                source_ref="tour-1877#box0", official_status="recognised")
    conn.execute(text("UPDATE match SET approval_status='approved' WHERE workspace_id=:w "
                      "AND source_ref='tour-1877#box0'"), {"w": wid})
    r = wi.import_partial_scorecard(conn, wid, ACTOR, card=_card(0), format="test",
                                    source_ref="tour-1877#box0", official_status="recognised")
    assert r["status"] == "skipped_verified"


@dbmark
def test_result_winner_set_when_known(conn):
    # the 2nd Test box: "England won by 4 wickets" — winner should be read and set
    from sqlalchemy import text
    wid = _ws(conn, "WI RESULT")
    card = _card(1, start_date="1877-03-31")
    # inject a result with a winner the way the box would carry it
    card.result = {"outcome": "win", "margin": 4, "unit": "wickets", "winner": "England", "text": "England won by 4 wickets"}
    r = wi.import_partial_scorecard(conn, wid, ACTOR, card=card, format="test",
                                    source_ref="tour-1877#box1", official_status="recognised")
    row = conn.execute(text("SELECT result_type, margin_wickets FROM match WHERE id=:m"),
                       {"m": r["match_id"]}).mappings().first()
    assert row["result_type"] in ("home_win", "away_win") and row["margin_wickets"] == 4


@dbmark
def test_candidate_status_is_not_linked(conn):
    wid = _ws(conn, "WI CANDIDATE")
    r = wi.import_partial_scorecard(conn, wid, ACTOR, card=_card(0), format="test",
                                    source_ref="tour-1877#box0", official_status="candidate")
    assert r["indexed"] is False
    assert any("held for review" in w for w in r["warnings"])
