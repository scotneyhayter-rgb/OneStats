"""DB-backed tests for the CSW importer (rolled back; skipped without a DB).

Proves the import creates an UNAPPROVED, ``source_system='csw'`` draft via the service layer, writes the
scorecard body (innings totals, batting with mapped dismissals, bowling, fall of wickets), is idempotent
on its source reference, and never overwrites an already-verified match. Uses the SYNTHETIC fixture only.
"""
from __future__ import annotations

from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy import text

from onestats.core.config import get_settings
from onestats.domain.csw import importer as csw_importer
from onestats.domain.csw.parser import parse_csw_scorecard

FIXTURE = Path(__file__).parent / "fixtures" / "csw_sample.csv"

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
    from onestats.db.workspace import set_workspace
    wid = conn.execute(text("INSERT INTO workspace(name, type) VALUES (:n,'international') RETURNING id"),
                       {"n": name}).scalar_one()
    conn.execute(text("INSERT INTO app_user(id, username) VALUES (:a, :u) ON CONFLICT (id) DO NOTHING"),
                 {"a": ACTOR, "u": f"csw-{name}"})
    set_workspace(conn, wid)
    return wid


def _import(conn, wid):
    match = parse_csw_scorecard(FIXTURE.read_text(encoding="utf-8"))
    return csw_importer.import_match(conn, wid, ACTOR, match=match)


@dbmark
def test_import_creates_unapproved_csw_draft(conn):
    wid = _ws(conn, "csw-draft")
    res = _import(conn, wid)
    assert res["status"] == "created" and res["approved"] is False
    assert res["source_system"] == "csw" and res["innings"] == 2

    row = conn.execute(
        text("SELECT status, approval_status, source_system, source_ref, home_away_known "
             "FROM match WHERE id = :m"), {"m": res["match_id"]}).mappings().one()
    assert row["status"] == "draft"
    assert row["approval_status"] == "draft"          # UNAPPROVED — not in a verified state
    assert row["source_system"] == "csw" and row["source_ref"] == "#9001"
    assert row["home_away_known"] is False            # CSW does not record home/away

    # scorecard body landed, all tagged csw
    innings = conn.execute(text("SELECT id, official_total, official_wickets FROM innings "
                                "WHERE match_id = :m ORDER BY inns_number"), {"m": res["match_id"]}).mappings().all()
    assert [i["official_total"] for i in innings] == [197, 300]
    assert innings[1]["official_wickets"] == 6         # declared "6 (dec) for"
    bat = conn.execute(text("SELECT count(*) FROM batting_entry be JOIN innings i ON i.id = be.innings_id "
                            "WHERE i.match_id = :m AND be.source_system = 'csw'"), {"m": res["match_id"]}).scalar_one()
    assert bat >= 10
    fow = conn.execute(text("SELECT count(*) FROM fall_of_wicket fw JOIN innings i ON i.id = fw.innings_id "
                            "WHERE i.match_id = :m"), {"m": res["match_id"]}).scalar_one()
    assert fow == 8                                     # 5 + 3 fall entries


@dbmark
def test_dismissal_mapping_and_bowler_attribution(conn):
    wid = _ws(conn, "csw-dismiss")
    res = _import(conn, wid)
    # AA Able was "b Zed" (bowled); the bowler short-name "Zed" resolves to the same person as the
    # bowling list's "ZZ Zed" via the match name index — not a duplicate.
    able = conn.execute(
        text("SELECT be.dismissal_type, be.dismissal_source_code, p2.display_name AS bowler "
             "FROM batting_entry be JOIN innings i ON i.id = be.innings_id "
             "JOIN person p1 ON p1.id = be.person_id "
             "LEFT JOIN person p2 ON p2.id = be.bowler_person_id "
             "WHERE i.match_id = :m AND p1.display_name = 'AA Able' AND be.dismissal_type <> 'dnb'"),
        {"m": res["match_id"]}).mappings().first()
    assert able["dismissal_type"] == "bowled"
    assert able["dismissal_source_code"] == "b Zed"
    assert able["bowler"] == "ZZ Zed"


@dbmark
def test_reimport_is_idempotent(conn):
    wid = _ws(conn, "csw-idem")
    first = _import(conn, wid)
    second = _import(conn, wid)
    assert second["status"] == "updated"
    n = conn.execute(text("SELECT count(*) FROM match WHERE workspace_id = :w AND source_system = 'csw' "
                          "AND source_ref = '#9001'"), {"w": wid}).scalar_one()
    assert n == 1                                       # replaced, not duplicated
    assert first["match_id"] != second["match_id"]      # the stale draft was deleted and rebuilt


@dbmark
def test_never_overwrites_a_verified_match(conn):
    wid = _ws(conn, "csw-verified")
    res = _import(conn, wid)
    from onestats.domain import matches
    matches.set_approval(conn, wid, ACTOR, UUID(res["match_id"]), status="approved")
    again = _import(conn, wid)
    assert again["status"] == "skipped_verified"
    assert again["match_id"] == res["match_id"]
