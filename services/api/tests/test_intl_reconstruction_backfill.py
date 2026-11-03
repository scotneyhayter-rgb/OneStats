"""B6 — resumable gap backfill.

Offline unit for the URL helper; DB-backed (roll back; skip without a DB) for the state machine: start,
draft creation from a fetched page, resumability (a crawled page is never re-processed), year-cursor
advancement, completion past end_year, and pause being a true no-op.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from onestats.core.config import get_settings
from onestats.domain.intl import reconstruction_backfill as rb

FIXTURES = Path(__file__).parent / "fixtures"
PAGE_HTML = (FIXTURES / "wp_tour_1876_77.html").read_text(encoding="utf-8")


def test_wiki_url_builds_encoded_article_url():
    assert rb.wiki_url("English cricket team in Australia in 1876–77").startswith(
        "https://en.wikipedia.org/wiki/English_cricket_team_in_Australia")


settings = get_settings()
dbmark = pytest.mark.skipif(not settings.db_configured, reason="no live database credential configured")
ACTOR = "66666666-6666-6666-6666-666666666666"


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
                 {"a": ACTOR, "u": f"rb-{name}"})
    set_workspace(conn, wid)
    return wid


@dbmark
def test_start_initialises_cursor_at_format_epoch(conn):
    wid = _ws(conn, "RB START")
    row = rb.start(conn, wid, ACTOR, "test", end_year=1878)
    assert row["status"] == "pending" and row["start_year"] == 1877 and row["cursor_year"] == 1877
    assert row["end_year"] == 1878


@dbmark
def test_run_batch_creates_drafts_and_records_crawled_page(conn):
    from sqlalchemy import text
    wid = _ws(conn, "RB DRAFTS")
    rb.start(conn, wid, ACTOR, "test", end_year=1877)
    out = rb.run_batch(conn, wid, ACTOR, "test", year=1877, season_available=True,
                       pages=[("English cricket team in Australia in 1876-77", PAGE_HTML)],
                       year_exhausted=True)
    assert out["ran"] is True and out["boxes"] == 2 and out["drafts_created"] == 2
    # the two Test drafts exist, unapproved, from Wikipedia
    n = conn.execute(text("SELECT count(*) FROM match WHERE workspace_id=:w AND source_system='wikipedia' "
                          "AND approval_status <> 'approved'"), {"w": wid}).scalar_one()
    assert n == 2
    row = rb.get(conn, wid, "test")
    assert "English cricket team in Australia in 1876-77" in (row["done_pages"] or [])
    # 1877 exhausted and it is the end_year -> completed
    assert row["status"] == "completed"


@dbmark
def test_crawled_page_is_not_reprocessed(conn):
    wid = _ws(conn, "RB RESUME")
    rb.start(conn, wid, ACTOR, "test", end_year=1878)
    page = ("Tour page", PAGE_HTML)
    first = rb.run_batch(conn, wid, ACTOR, "test", year=1877, season_available=True,
                         pages=[page], year_exhausted=False)
    assert first["drafts_created"] == 2
    # same page again: already in done_pages -> processed as 0 (resumability), no duplicate drafts
    second = rb.run_batch(conn, wid, ACTOR, "test", year=1877, season_available=True,
                          pages=[page], year_exhausted=True)
    assert second["pages"] == 0 and second["drafts_created"] == 0


@dbmark
def test_year_cursor_advances_and_completes(conn):
    wid = _ws(conn, "RB CURSOR")
    rb.start(conn, wid, ACTOR, "test", end_year=1879)
    rb.run_batch(conn, wid, ACTOR, "test", year=1877, season_available=False, pages=[], year_exhausted=True)
    assert rb.get(conn, wid, "test")["cursor_year"] == 1878
    rb.run_batch(conn, wid, ACTOR, "test", year=1878, season_available=False, pages=[], year_exhausted=True)
    rb.run_batch(conn, wid, ACTOR, "test", year=1879, season_available=False, pages=[], year_exhausted=True)
    row = rb.get(conn, wid, "test")
    assert row["status"] == "completed"


@dbmark
def test_paused_backfill_is_a_noop(conn):
    wid = _ws(conn, "RB PAUSE")
    rb.start(conn, wid, ACTOR, "test", end_year=1878)
    rb.set_status(conn, wid, ACTOR, "test", "pause")
    out = rb.run_batch(conn, wid, ACTOR, "test", year=1877, season_available=True,
                       pages=[("p", PAGE_HTML)], year_exhausted=True)
    assert out["ran"] is False and out["status"] == "paused"
