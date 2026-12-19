"""Historical Award Entry — bulk honour-board entry with preview & duplicate detection (Phase 4).

Lets an administrator enter an entire historical honour board efficiently (Master §3, Admin §8): one
award across many years, many recipients, joint/unknown/not-presented/disputed states. Everything is
previewed first — each row is resolved and classified (ok / duplicate / needs_review / error) so nothing
ambiguous is committed silently. Duplicate detection covers both existing records and repeats within the
submitted batch. Unknown recipients and awards-not-presented are explicit, never guessed; a recipient is
resolved only by an explicit id or an unambiguous exact name match (otherwise the row needs review).
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

from onestats.domain.awards import definitions, presentations

_PRESENTED = "presented"


def _resolve_person(conn: Connection, workspace_id: UUID, row: dict[str, Any]) -> dict[str, Any]:
    if row.get("person_id"):
        return {"person_id": str(row["person_id"])}
    name = (row.get("person_name") or "").strip()
    if not name:
        return {"person_id": None}
    matches = conn.execute(
        text("SELECT id FROM person WHERE workspace_id=:w AND lower(display_name)=lower(:n) "
             "AND merged_into_id IS NULL"),
        {"w": workspace_id, "n": name},
    ).scalars().all()
    if len(matches) == 1:
        return {"person_id": str(matches[0])}
    return {"person_id": None, "ambiguous": len(matches) > 1, "unresolved_name": name}


def _existing_duplicate(conn: Connection, workspace_id: UUID, definition_id: str, year: int | None,
                        season: str | None, person_id: str | None) -> bool:
    sql = ("SELECT 1 FROM award_presentation ap "
           "LEFT JOIN award_presentation_recipient r ON r.award_presentation_id = ap.id "
           "WHERE ap.workspace_id=:w AND ap.award_definition_id=:d "
           "AND ap.presentation_year IS NOT DISTINCT FROM :y "
           "AND ap.season_label IS NOT DISTINCT FROM :s "
           "AND r.person_id IS NOT DISTINCT FROM :p LIMIT 1")
    return conn.execute(text(sql), {"w": workspace_id, "d": definition_id, "y": year, "s": season,
                                    "p": person_id}).first() is not None


def preview_bulk(conn: Connection, workspace_id: UUID, *, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Resolve and classify each submitted row without writing anything."""
    out: list[dict[str, Any]] = []
    seen_in_batch: set[tuple[str, Any, Any, Any]] = set()
    for i, row in enumerate(rows):
        res: dict[str, Any] = {"index": i, "input": row}
        did = row.get("award_definition_id")
        if not did:
            res.update(status="error", message="award_definition_id required")
            out.append(res); continue
        if definitions.get_definition(conn, UUID(str(did))) is None:
            res.update(status="error", message="award not found")
            out.append(res); continue
        status = row.get("presentation_status", _PRESENTED)
        year = row.get("presentation_year")
        season = row.get("season_label")
        person = _resolve_person(conn, workspace_id, row) if status == _PRESENTED else {"person_id": None}
        res["resolved_person_id"] = person.get("person_id")
        if status == _PRESENTED and person.get("person_id") is None:
            if person.get("ambiguous"):
                res.update(status="needs_review", message=f"ambiguous name '{person.get('unresolved_name')}'")
            elif person.get("unresolved_name"):
                res.update(status="needs_review", message=f"no exact match for '{person.get('unresolved_name')}'")
            else:
                res.update(status="needs_review", message="recipient required for a presented award")
            out.append(res); continue
        key = (str(did), year, season, person.get("person_id"))
        if key in seen_in_batch:
            res.update(status="duplicate", message="duplicate within this batch")
            out.append(res); continue
        seen_in_batch.add(key)
        if _existing_duplicate(conn, workspace_id, str(did), year, season, person.get("person_id")):
            res.update(status="duplicate", message="a matching presentation already exists")
            out.append(res); continue
        res.update(status="ok", message="ready")
        out.append(res)
    return out


def commit_bulk(conn: Connection, workspace_id: UUID, actor: str, *, organisation_id: UUID,
                rows: list[dict[str, Any]], skip_duplicates: bool = True) -> dict[str, Any]:
    """Create presentations for rows that preview as ``ok``. Rows that are duplicates / need review /
    error are skipped and reported — never committed silently."""
    preview = preview_bulk(conn, workspace_id, rows=rows)
    created, skipped = [], []
    for p in preview:
        if p["status"] != "ok":
            skipped.append({"index": p["index"], "status": p["status"], "message": p["message"]})
            continue
        row = p["input"]
        recipients = []
        if row.get("presentation_status", _PRESENTED) == _PRESENTED and p.get("resolved_person_id"):
            recipients = [{"person_id": p["resolved_person_id"],
                           "recipient_type": row.get("recipient_type", "player")}]
        pres = presentations.create_presentation(
            conn, workspace_id, actor, organisation_id=organisation_id,
            award_definition_id=UUID(str(row["award_definition_id"])),
            award_version_id=row.get("award_version_id"),
            presentation_year=row.get("presentation_year"), season_label=row.get("season_label"),
            date_precision=row.get("date_precision", "year" if row.get("presentation_year") else "unknown"),
            determination_method=row.get("determination_method", "historical_record"),
            presentation_status=row.get("presentation_status", _PRESENTED),
            citation=row.get("citation"), recipients=recipients)
        created.append(pres["id"])
    return {"created": created, "created_count": len(created), "skipped": skipped}


def bulk_verify(conn: Connection, workspace_id: UUID, actor: str, *, presentation_ids: list[UUID],
                verification_status: str) -> dict[str, Any]:
    """Set verification status on many presentations at once (Admin §8 bulk verification)."""
    updated = []
    for pid in presentation_ids:
        presentations.update_presentation(conn, workspace_id, actor, pid,
                                          verification_status=verification_status)
        updated.append(str(pid))
    return {"updated": updated, "count": len(updated)}
