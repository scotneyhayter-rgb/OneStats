"""The publishing guard: CSW (licensed) data never reaches public output, but may still feed the
workspace's own in-app statistics. DB-backed (rolled back; skipped without a DB)."""
from __future__ import annotations

from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy import text

from onestats.core.config import get_settings
from onestats.domain import matches, publishing
from onestats.domain.csw import importer as csw_importer
from onestats.domain.csw.guard import NEVER_PUBLISH_SOURCES
from onestats.domain.csw.parser import parse_csw_scorecard
from onestats.domain.stats import engine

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


def _import_and_approve(conn, wid):
    match = parse_csw_scorecard(FIXTURE.read_text(encoding="utf-8"))
    res = csw_importer.import_match(conn, wid, ACTOR, match=match)
    matches.set_approval(conn, wid, ACTOR, UUID(res["match_id"]), status="approved")
    return res


def _person(conn, wid, source_ref):
    return conn.execute(
        text("SELECT person_id FROM person_source_identity WHERE source_system = 'csw' AND source_ref = :sr"),
        {"sr": source_ref}).scalar_one()


@dbmark
def test_csw_match_scorecard_is_not_publishable(conn):
    wid = _ws(conn, "guard-scorecard")
    match = parse_csw_scorecard(FIXTURE.read_text(encoding="utf-8"))
    res = csw_importer.import_match(conn, wid, ACTOR, match=match)
    with pytest.raises(ValueError, match="source_not_publishable"):
        publishing.render_scorecard_html(conn, wid, UUID(res["match_id"]))


@dbmark
def test_csw_player_profile_cannot_be_published(conn):
    wid = _ws(conn, "guard-profile")
    _import_and_approve(conn, wid)
    pid = _person(conn, wid, "aa able")
    with pytest.raises(ValueError, match="source_not_publishable"):
        publishing.create_publication(conn, settings, wid, ACTOR, kind="player_profile",
                                      title="AA Able", person_id=pid)


@dbmark
def test_csw_excluded_from_public_aggregates_but_kept_in_app(conn):
    wid = _ws(conn, "guard-aggregate")
    _import_and_approve(conn, wid)
    pid = _person(conn, wid, "aa able")
    flt = {"workspace_id": wid}

    in_app = engine.person_batting(conn, flt, pid)
    assert (in_app.get("innings") or 0) >= 1          # CSW data DOES count in the workspace's own stats
    assert (in_app.get("runs") or 0) >= 45

    with engine.exclude_sources_from_public(NEVER_PUBLISH_SOURCES):
        public = engine.person_batting(conn, flt, pid)
    assert (public.get("innings") or 0) == 0          # ...but is excluded from public (published) output
    assert (public.get("runs") or 0) == 0
