"""B6 — resumable gap backfill of the pre-2005 internationals from legitimate web sources.

Walks a format's "International cricket in <year>" season articles oldest-first, follows each tour/series
page, and reconstructs the match boxes it finds into UNAPPROVED drafts (B2 -> B5). It mirrors the
Cricsheet backfill's state machine and the Cricsheet worker's tick discipline:

  * Resumable & controllable: all progress (``cursor_year`` + the set of ``done_pages`` crawled) lives in
    ``intl_reconstruction_backfill``; pause / resume / cancel via status; a paused/cancelled/completed
    backfill does no work. A resumed run never re-crawls a page.
  * Network OUTSIDE the transaction: like :mod:`cricsheet_worker`, the worker fetches season/series pages
    with no DB transaction open, then applies a bounded batch in a short transaction via
    :func:`run_batch` (which takes already-fetched HTML, exactly as the Cricsheet ``run_batch`` takes
    already-downloaded bytes).
  * Accurate over fast & honest: it reuses the idempotent, never-overwrite importer; drafts are
    ``candidate`` (held for review, never auto-counted); many years legitimately yield nothing (no season
    article, or boxes without enough detail) and that is recorded, never fabricated as coverage.
"""
from __future__ import annotations

import datetime as dt
import json
from collections.abc import Callable
from typing import Any
from urllib.parse import quote
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from onestats.db.workspace import workspace_transaction
from onestats.domain import audit
from onestats.domain.intl import index_builder as ib
from onestats.domain.intl import wikipedia_import, wikipedia_scorecard
from onestats.domain.research import webextract

DEFAULT_END_YEAR = 2004       # the pre-2005 gap Cricsheet does not cover
SYSTEM_ACTOR = "00000000-0000-0000-0000-000000000000"
_ACTIVE = ("pending", "running")


def _row(conn: Connection, workspace_id: UUID, fmt: str) -> dict[str, Any] | None:
    r = conn.execute(
        text("SELECT * FROM intl_reconstruction_backfill WHERE workspace_id = :w AND format = :f"),
        {"w": workspace_id, "f": fmt},
    ).mappings().first()
    return dict(r) if r else None


def wiki_url(title: str) -> str:
    return f"https://en.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}"


def start(conn: Connection, workspace_id: UUID, actor: str, fmt: str, *,
          end_year: int = DEFAULT_END_YEAR) -> dict[str, Any]:
    """Create or (re)start a backfill for a format. The scan runs from the format's first year to
    ``end_year`` (default 2004, the pre-2005 gap). A finished/cancelled one resets to pending from its
    start year; already-imported matches are still skipped by the idempotent importer."""
    if fmt not in ib.FORMAT_EPOCH:
        raise ValueError("invalid_format")
    start_year = ib.FORMAT_EPOCH[fmt]
    if end_year < start_year:
        raise ValueError("end_year_before_epoch")
    existing = _row(conn, workspace_id, fmt)
    if existing is None:
        conn.execute(
            text("INSERT INTO intl_reconstruction_backfill(workspace_id, format, status, start_year, "
                 "end_year, cursor_year, started_at) VALUES (:w, :f, 'pending', :sy, :ey, :sy, now())"),
            {"w": workspace_id, "f": fmt, "sy": start_year, "ey": end_year})
    else:
        conn.execute(
            text("UPDATE intl_reconstruction_backfill SET status = 'pending', last_error = NULL, "
                 "end_year = :ey, finished_at = NULL, started_at = COALESCE(started_at, now()), "
                 "updated_at = now() WHERE id = :id"),
            {"ey": end_year, "id": existing["id"]})
    audit.write_audit(conn, workspace_id, actor, "intl.reconstruction_backfill.start",
                      entity="intl_reconstruction_backfill", entity_id=fmt, after={"format": fmt})
    return _row(conn, workspace_id, fmt)  # type: ignore[return-value]


def set_status(conn: Connection, workspace_id: UUID, actor: str, fmt: str, status: str) -> dict[str, Any]:
    """pause / resume (-> pending) / cancel a backfill."""
    target = {"pause": "paused", "resume": "pending", "cancel": "cancelled"}.get(status)
    if target is None:
        raise ValueError("invalid_control")
    row = _row(conn, workspace_id, fmt)
    if row is None:
        raise ValueError("backfill_not_found")
    conn.execute(
        text("UPDATE intl_reconstruction_backfill SET status = :s, "
             "finished_at = CASE WHEN :s = 'cancelled' THEN now() ELSE finished_at END, "
             "updated_at = now() WHERE id = :id"),
        {"s": target, "id": row["id"]})
    audit.write_audit(conn, workspace_id, actor, f"intl.reconstruction_backfill.{status}",
                      entity="intl_reconstruction_backfill", entity_id=fmt)
    return _row(conn, workspace_id, fmt)  # type: ignore[return-value]


def plan(conn: Connection, workspace_id: UUID, fmt: str) -> dict[str, Any] | None:
    """The worker's short read: the current status, cursor year, end year and the already-crawled page
    set, so it can decide what to fetch next WITHOUT holding a transaction during the network calls."""
    row = _row(conn, workspace_id, fmt)
    if row is None:
        return None
    return {"status": row["status"], "cursor_year": row["cursor_year"], "end_year": row["end_year"],
            "start_year": row["start_year"], "done_pages": set(row["done_pages"] or [])}


def _reconstruct_page(conn: Connection, workspace_id: UUID, actor: str, fmt: str, title: str,
                      html: str, *, balls_per_over: int) -> dict[str, int]:
    """Reconstruct every match box on one fetched page into drafts. Returns per-page tallies. A single
    bad box is isolated and counted as failed — it never aborts the page or the batch."""
    boxes = webextract.parse_match_boxes(html)
    created = updated = failed = 0
    for i, box in enumerate(boxes):
        try:
            start_date, precision = ib.parse_box_date(box.dates)
            card = wikipedia_scorecard.extract_scorecard(box, source_url=wiki_url(title),
                                                         start_date=start_date, date_precision=precision)
            out = wikipedia_import.import_partial_scorecard(
                conn, workspace_id, actor, card=card, format=fmt, source_ref=f"{title}#box{i}",
                source_url=wiki_url(title), source_title=title, balls_per_over=balls_per_over,
                official_status="candidate")
            if out["status"] == "created":
                created += 1
            elif out["status"] == "updated":
                updated += 1
        except Exception as exc:  # noqa: BLE001 - isolate one bad box; record and continue
            failed += 1
            conn.execute(text("UPDATE intl_reconstruction_backfill SET last_error = :e, updated_at = now() "
                              "WHERE workspace_id = :w AND format = :f"),
                         {"e": f"{title}#box{i}: {type(exc).__name__}: {exc}"[:2000],
                          "w": workspace_id, "f": fmt})
    return {"boxes": len(boxes), "created": created, "updated": updated, "failed": failed}


def run_batch(conn: Connection, workspace_id: UUID, actor: str, fmt: str, *, year: int,
              season_available: bool, pages: list[tuple[str, str]], year_exhausted: bool,
              balls_per_over: int = 6) -> dict[str, Any]:
    """Apply one bounded batch of ALREADY-FETCHED series pages (``[(title, html), ...]``) for ``year``.
    No-op when the backfill is paused/cancelled/completed/absent. Imports each page's boxes as drafts,
    records the crawled pages so they are never re-fetched, and advances ``cursor_year`` when the year is
    exhausted — completing the backfill once past ``end_year``. Deterministic & testable offline."""
    row = _row(conn, workspace_id, fmt)
    if row is None or row["status"] in ("paused", "cancelled", "completed"):
        return {"ran": False, "status": (row or {}).get("status"), "pages": 0}

    done = list(row["done_pages"] or [])
    done_set = set(done)
    boxes = created = updated = failed = pages_done = 0
    last_page = row["last_page"]
    for title, html in pages:
        if title in done_set:
            continue
        rep = _reconstruct_page(conn, workspace_id, actor, fmt, title, html, balls_per_over=balls_per_over)
        boxes += rep["boxes"]
        created += rep["created"]
        updated += rep["updated"]
        failed += rep["failed"]
        pages_done += 1
        last_page = title
        done.append(title)
        done_set.add(title)

    # advance the year cursor when this year's undone pages are exhausted; complete past end_year
    next_cursor = year
    status = "running"
    if year_exhausted:
        next_cursor = year + 1
        if next_cursor > row["end_year"]:
            status = "completed"
    conn.execute(
        text("UPDATE intl_reconstruction_backfill SET status = :st, cursor_year = :cy, "
             "done_pages = CAST(:dp AS jsonb), pages_crawled = pages_crawled + :pc, "
             "boxes_seen = boxes_seen + :bx, drafts_created = drafts_created + :cr, "
             "drafts_updated = drafts_updated + :up, failed = failed + :fl, last_page = :lp, "
             "finished_at = CASE WHEN :st = 'completed' THEN now() ELSE finished_at END, "
             "updated_at = now() WHERE id = :id"),
        {"st": status, "cy": min(next_cursor, row["end_year"] + 1), "dp": json.dumps(done),
         "pc": pages_done, "bx": boxes, "cr": created, "up": updated, "fl": failed,
         "lp": last_page, "id": row["id"]})
    return {"ran": True, "status": status, "year": year, "pages": pages_done, "boxes": boxes,
            "drafts_created": created, "drafts_updated": updated, "failed": failed,
            "season_available": season_available}


def get(conn: Connection, workspace_id: UUID, fmt: str) -> dict[str, Any] | None:
    return _row(conn, workspace_id, fmt)


def list_all(conn: Connection, workspace_id: UUID) -> list[dict[str, Any]]:
    return [dict(r) for r in conn.execute(
        text("SELECT * FROM intl_reconstruction_backfill WHERE workspace_id = :w ORDER BY format"),
        {"w": workspace_id}).mappings().all()]


# --- worker tick (mirrors cricsheet_worker.run_due): network outside the DB transaction ----------

def _candidate_workspaces(engine: Engine, only_workspace: UUID | None) -> list[UUID]:
    sql = "SELECT id FROM workspace"
    params: dict[str, Any] = {}
    if only_workspace is not None:
        sql += " WHERE id = :w"
        params["w"] = only_workspace
    with engine.begin() as conn:
        return [r[0] for r in conn.execute(text(sql), params).all()]


def run_due(engine: Engine, *, max_pages: int = 5, fetcher_factory: Callable[[], Any] | None = None,
            only_workspace: UUID | None = None, now: dt.datetime | None = None) -> dict[str, Any]:
    """Advance every active reconstruction backfill by one bounded batch. Fetches the current year's
    season article and its next undone series pages OUTSIDE any transaction, then applies them in a short
    transaction. Safe to call every worker tick; errors are isolated per workspace/format."""
    from onestats.domain.intl import cricsheet_download as dl
    make = fetcher_factory or dl.make_fetcher
    ran: list[dict[str, Any]] = []
    for wid in _candidate_workspaces(engine, only_workspace):
        with workspace_transaction(engine, wid) as conn:
            plans = {r["format"]: plan(conn, wid, r["format"]) for r in list_all(conn, wid)}
        for fmt, p in plans.items():
            if p is None or p["status"] not in _ACTIVE:
                continue
            year = p["cursor_year"]
            try:
                fetcher = make()
                season_html = ib.wikipedia_parse_html(fetcher, ib.season_article_title(year))
                links = ib.parse_season_series_links(season_html) if season_html else []
                undone = [t for t in links if t not in p["done_pages"]]
                batch_titles = undone[:max_pages]
                year_exhausted = len(undone) <= max_pages      # nothing left for this year after this batch
                pages = [(t, ib.wikipedia_parse_html(fetcher, t)) for t in batch_titles]
                pages = [(t, h) for t, h in pages if h]          # drop pages that failed to fetch
            except Exception as exc:  # noqa: BLE001 - isolate per workspace/format
                _mark_error(engine, wid, fmt, str(exc))
                ran.append({"workspace_id": str(wid), "format": fmt, "ran": False, "error": str(exc)})
                continue
            try:
                with workspace_transaction(engine, wid) as conn:
                    out = run_batch(conn, wid, SYSTEM_ACTOR, fmt, year=year,
                                    season_available=bool(season_html), pages=pages,
                                    year_exhausted=year_exhausted, balls_per_over=6)
                ran.append({"workspace_id": str(wid), "format": fmt, **out})
            except Exception as exc:  # noqa: BLE001
                _mark_error(engine, wid, fmt, str(exc))
                ran.append({"workspace_id": str(wid), "format": fmt, "ran": False, "error": str(exc)})
    return {"ticked": len(ran), "runs": ran}


def _mark_error(engine: Engine, workspace_id: UUID, fmt: str, message: str) -> None:
    try:
        with workspace_transaction(engine, workspace_id) as conn:
            conn.execute(text("UPDATE intl_reconstruction_backfill SET last_error = :e, updated_at = now() "
                              "WHERE workspace_id = :w AND format = :f"),
                         {"e": message[:2000], "w": workspace_id, "f": fmt})
    except Exception:  # noqa: BLE001, S110 - never let error-logging mask the original failure
        pass
