"""Historical design periods (Master §1).

Nine recommended periods are provided as defaults; names and boundaries are fully org-configurable.
Seeding is idempotent and per organisation — nothing is seeded automatically or globally, so no
organisation-specific assumption is baked into the reusable architecture.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

from onestats.domain import audit

# (name, start_year, end_year). None = open-ended. These are DEFAULTS; an org may rename/re-bound them.
DEFAULT_PERIODS: list[tuple[str, int | None, int | None]] = [
    ("Before 1850", None, 1849),
    ("1850–1899", 1850, 1899),
    ("1900–1919", 1900, 1919),
    ("1920–1939", 1920, 1939),
    ("1940–1959", 1940, 1959),
    ("1960–1979", 1960, 1979),
    ("1980–1999", 1980, 1999),
    ("2000–2014", 2000, 2014),
    ("2015 onwards", 2015, None),
]


def _s(d: dict[str, Any]) -> dict[str, Any]:
    return {k: (str(v) if isinstance(v, UUID) else v) for k, v in d.items()}


def list_periods(conn: Connection, workspace_id: UUID, organisation_id: UUID) -> list[dict[str, Any]]:
    return [_s(dict(r)) for r in conn.execute(
        text("SELECT * FROM design_period WHERE workspace_id=:w AND organisation_id=:o "
             "ORDER BY sort_order, start_year NULLS FIRST"),
        {"w": workspace_id, "o": organisation_id},
    ).mappings().all()]


def seed_default_periods(conn: Connection, workspace_id: UUID, actor: str, organisation_id: UUID,
                         *, force: bool = False) -> list[dict[str, Any]]:
    """Seed the nine default periods for an organisation. Idempotent: does nothing if periods already
    exist (unless ``force``). Returns the organisation's current period list."""
    existing = list_periods(conn, workspace_id, organisation_id)
    if existing and not force:
        return existing
    for i, (name, start, end) in enumerate(DEFAULT_PERIODS):
        conn.execute(
            text("INSERT INTO design_period(workspace_id, organisation_id, name, start_year, end_year, "
                 "sort_order, source) VALUES (:w,:o,:n,:s,:e,:so,'seed_default')"),
            {"w": workspace_id, "o": organisation_id, "n": name, "s": start, "e": end, "so": i},
        )
    audit.write_audit(conn, workspace_id, actor, "awards.design_periods_seeded", entity="organisation",
                      entity_id=str(organisation_id), after={"count": len(DEFAULT_PERIODS)})
    return list_periods(conn, workspace_id, organisation_id)


def create_period(conn: Connection, workspace_id: UUID, actor: str, organisation_id: UUID, *,
                  name: str, start_year: int | None = None, end_year: int | None = None) -> dict[str, Any]:
    """Add a custom design period (a year range) for an organisation, e.g. '1850-1900'."""
    if not (name or "").strip():
        raise ValueError("name_required")
    if start_year is not None and end_year is not None and start_year > end_year:
        raise ValueError("invalid_period_range")
    nxt = conn.execute(
        text("SELECT COALESCE(MAX(sort_order),0)+1 FROM design_period WHERE workspace_id=:w AND organisation_id=:o"),
        {"w": workspace_id, "o": organisation_id}).scalar_one()
    pid = conn.execute(
        text("INSERT INTO design_period(workspace_id, organisation_id, name, start_year, end_year, "
             "sort_order, source) VALUES (:w,:o,:n,:s,:e,:so,'custom') RETURNING id"),
        {"w": workspace_id, "o": organisation_id, "n": name.strip(), "s": start_year, "e": end_year, "so": nxt},
    ).scalar_one()
    audit.write_audit(conn, workspace_id, actor, "awards.design_period_created", entity="design_period",
                      entity_id=str(pid), after={"name": name, "start_year": start_year, "end_year": end_year})
    return _s(dict(conn.execute(text("SELECT * FROM design_period WHERE id=:id"), {"id": pid}).mappings().first()))


def period_for_year(periods: list[dict[str, Any]], year: int | None) -> dict[str, Any] | None:
    """The design period a given presentation year falls in (for automatic historical design selection)."""
    if year is None:
        return None
    for p in periods:
        lo, hi = p.get("start_year"), p.get("end_year")
        if (lo is None or lo <= year) and (hi is None or year <= hi):
            return p
    return None
