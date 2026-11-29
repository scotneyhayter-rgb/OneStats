"""Award winner determination — candidate calculation (Awards Centre Phase 7; Master Part 6/13/14).

Runs a saved report through the EXISTING statistics/report engine (``reports.catalogue.report_rows`` —
never a competing engine) to produce *suggested candidates* for an award. Calculated candidates are
explicitly NOT official winners (Master §6, Part 14): nothing is written until an administrator confirms
a recipient, which creates a canonical ``award_presentation`` carrying a snapshot of how it was
determined. Statistical determination defaults to approved/verified data via the engine's own filters;
this layer never invents data or auto-approves a winner.
"""
from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

from onestats.domain.awards import definitions, presentations
from onestats.reports import catalogue


def _linked_report_id(conn: Connection, definition: dict[str, Any]) -> str | None:
    cur = definitions.current_version(definition.get("versions", []))
    return cur.get("saved_report_id") if cur else None


def _saved_report(conn: Connection, report_id: str) -> dict[str, Any] | None:
    r = conn.execute(text("SELECT report, config FROM saved_report WHERE id=:id"),
                     {"id": report_id}).mappings().first()
    return dict(r) if r else None


def calculate_candidates(conn: Connection, workspace_id: UUID, award_definition_id: UUID, *,
                         saved_report_id: str | None = None, season_label: str | None = None,
                         presentation_year: int | None = None, top: int = 3,
                         extra_filters: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compute suggested candidates for an award from its linked saved report. Read-only — writes
    nothing. Returns ``official: False`` always; candidates are suggestions pending confirmation."""
    d = definitions.get_definition(conn, award_definition_id)
    if d is None:
        raise ValueError("definition_not_found")
    rid = saved_report_id or _linked_report_id(conn, d)
    if not rid:
        return {"award_definition_id": str(award_definition_id), "report": None, "official": False,
                "candidates": [], "message": "No statistical report is linked to this award — link one "
                "or determine the winner manually (Master §14)."}
    sr = _saved_report(conn, rid)
    if sr is None:
        return {"award_definition_id": str(award_definition_id), "report": None, "official": False,
                "candidates": [], "message": "Linked report not found."}
    filters: dict[str, Any] = dict(sr.get("config") or {})
    if extra_filters:
        filters.update({k: v for k, v in extra_filters.items() if v is not None})
    filters["workspace_id"] = workspace_id          # the engine scopes every query by this
    data = catalogue.report_rows(conn, workspace_id, sr["report"], filters)
    rows = data.get("rows", [])
    metric = None
    for c in data.get("columns", []):
        if c.get("align") == "right":          # first numeric column = the ranking metric
            metric = c["key"]; break
    candidates = []
    for i, row in enumerate(rows[:top]):
        candidates.append({
            "rank": i + 1,
            "person_id": row.get("person_id") and str(row["person_id"]),
            "name": row.get("player") or row.get("name") or row.get("display_name"),
            "metric": metric,
            "value": row.get(metric) if metric else None,
            "qualified": row.get("qualified", True),
        })
    return {"award_definition_id": str(award_definition_id), "report": sr["report"],
            "report_title": data.get("title"), "metric": metric, "official": False,
            "candidates": candidates, "season_label": season_label, "presentation_year": presentation_year,
            "note": "Suggested candidates computed from verified data — NOT official winners. An "
                    "administrator must confirm a recipient (Master §6/§14)."}


def confirm_candidate(conn: Connection, workspace_id: UUID, actor: str, award_definition_id: UUID, *,
                      person_id: UUID, saved_report_id: str | None = None, season_label: str | None = None,
                      presentation_year: int | None = None, award_version_id: UUID | None = None,
                      statistical_achievement: str | None = None, citation: str | None = None,
                      verification_status: str = "unverified") -> dict[str, Any]:
    """Confirm a calculated candidate as the official recipient — creates the canonical presentation with
    a snapshot of the determination. Never auto-verified (Master §14 keeps approval a human act)."""
    if verification_status == "verified":
        raise ValueError("cannot_auto_verify")
    d = definitions.get_definition(conn, award_definition_id)
    if d is None:
        raise ValueError("definition_not_found")
    rid = saved_report_id or _linked_report_id(conn, d)
    snapshot = json.dumps({"method": "statistical", "saved_report_id": str(rid) if rid else None,
                           "season_label": season_label, "presentation_year": presentation_year})
    return presentations.create_presentation(
        conn, workspace_id, actor, organisation_id=UUID(d["organisation_id"]),
        award_definition_id=award_definition_id, award_version_id=award_version_id,
        determination_method="statistical", saved_report_id=rid, season_label=season_label,
        presentation_year=presentation_year,
        date_precision="season" if season_label else ("year" if presentation_year else "unknown"),
        statistical_achievement=statistical_achievement or snapshot, citation=citation,
        verification_status=verification_status, source_system="award_calculation", source_ref=rid,
        recipients=[{"person_id": person_id, "recipient_type": "player"}])
