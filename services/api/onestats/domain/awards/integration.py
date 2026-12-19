"""Existing-recognition integration (Awards Centre Phase 5; Master §4, Admin §5/§6).

Links the records OneStats already holds — ``person_recognition`` (what the People screen writes, e.g.
the Daniel Taylor 2015 Life Member record) and ``honour`` rows — to the canonical ``award_presentation``
without duplicate entry and without ever re-keying or deleting the source. The link is recorded on
``award_presentation.origin_recognition_id`` / ``origin_honour_id``; the original row is untouched.

Non-negotiables (Admin §5): preserve existing records and their recorded date precision; never auto-mark
previously unverified recognition as ``verified``; never auto-assign unknown information. And leadership
appointments (``person_leadership`` — President/Secretary/Treasurer) are NEVER turned into awards
(Admin §6); they are surfaced separately as Service & Leadership Recognition.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

from onestats.domain import audit
from onestats.domain.awards import presentations


def _s(d: dict[str, Any]) -> dict[str, Any]:
    return {k: (str(v) if isinstance(v, UUID) else v) for k, v in d.items()}


def _recipient_type(label: str) -> str:
    low = (label or "").lower()
    if "life member" in low or "life mem" in low:
        return "life_member"
    if "honorary" in low:
        return "honorary_member"
    return "contributor"


def list_linkable_recognition(conn: Connection, workspace_id: UUID, *,
                              organisation_id: UUID | None = None) -> list[dict[str, Any]]:
    """Existing recognition / honour records NOT yet linked to a canonical award presentation — the
    candidates an administrator can integrate. Leadership appointments are intentionally excluded."""
    rec_sql = (
        "SELECT r.id, r.person_id, p.display_name AS person, r.organisation_id, r.recognition_type, "
        "r.title, r.awarded_on, r.season_label, r.source_system, 'recognition' AS source "
        "FROM person_recognition r JOIN person p ON p.id = r.person_id "
        "LEFT JOIN award_presentation ap ON ap.origin_recognition_id = r.id "
        "WHERE r.workspace_id = :w AND ap.id IS NULL")
    params: dict[str, Any] = {"w": workspace_id}
    if organisation_id:
        rec_sql += " AND r.organisation_id = :o"
        params["o"] = organisation_id
    hon_sql = (
        "SELECT h.id, h.person_id, p.display_name AS person, h.awarding_organisation_id AS organisation_id, "
        "h.honour_type AS recognition_type, h.title, h.awarded_date AS awarded_on, "
        "h.awarded_season AS season_label, NULL AS source_system, 'honour' AS source "
        "FROM honour h LEFT JOIN person p ON p.id = h.person_id "
        "LEFT JOIN award_presentation ap ON ap.origin_honour_id = h.id "
        "WHERE h.workspace_id = :w AND ap.id IS NULL")
    if organisation_id:
        hon_sql += " AND h.awarding_organisation_id = :o"
    rows = list(conn.execute(text(rec_sql), params).mappings().all())
    rows += list(conn.execute(text(hon_sql), params).mappings().all())
    out = []
    for r in rows:
        d = _s(dict(r))
        d["suggested_recipient_type"] = _recipient_type(f"{r['recognition_type'] or ''} {r['title'] or ''}")
        out.append(d)
    return out


def _date_fields(awarded_on: Any, season_label: str | None) -> dict[str, Any]:
    if awarded_on is not None:
        year = int(str(awarded_on)[:4])
        return {"presentation_date": awarded_on, "presentation_year": year, "date_precision": "exact"}
    if season_label:
        return {"season_label": season_label, "date_precision": "season"}
    return {"date_precision": "unknown"}


def link_recognition(conn: Connection, workspace_id: UUID, actor: str, recognition_id: UUID, *,
                     award_definition_id: UUID, award_version_id: UUID | None = None,
                     organisation_id: UUID | None = None,
                     verification_status: str = "supported") -> dict[str, Any]:
    """Create a canonical presentation from an existing ``person_recognition`` row (idempotent). The
    source row is preserved; date precision is carried over; verification is never auto-set to
    ``verified``."""
    if verification_status == "verified":
        raise ValueError("cannot_auto_verify")   # Admin §5
    existing = conn.execute(
        text("SELECT id FROM award_presentation WHERE origin_recognition_id = :r"),
        {"r": recognition_id}).scalar()
    if existing:
        return presentations.get_presentation(conn, existing)  # already integrated — no duplicate
    rec = conn.execute(text("SELECT * FROM person_recognition WHERE id = :r"),
                       {"r": recognition_id}).mappings().first()
    if rec is None:
        raise ValueError("recognition_not_found")
    org = organisation_id or rec["organisation_id"]
    if org is None:
        raise ValueError("organisation_required")   # Admin §5 step 2 — don't guess the org
    meta = _date_fields(rec["awarded_on"], rec["season_label"])
    rtype = _recipient_type(f"{rec['recognition_type'] or ''} {rec['title'] or ''}")
    pres = presentations.create_presentation(
        conn, workspace_id, actor, organisation_id=org, award_definition_id=award_definition_id,
        award_version_id=award_version_id, determination_method="historical_record",
        verification_status=verification_status, origin_recognition_id=recognition_id,
        citation=rec["title"], recipients=[{"person_id": rec["person_id"], "recipient_type": rtype}],
        **meta)
    audit.write_audit(conn, workspace_id, actor, "awards.recognition_linked", entity="award_presentation",
                      entity_id=str(pres["id"]), after={"origin_recognition_id": str(recognition_id)})
    return pres


def link_honour(conn: Connection, workspace_id: UUID, actor: str, honour_id: UUID, *,
                award_definition_id: UUID, award_version_id: UUID | None = None,
                organisation_id: UUID | None = None,
                verification_status: str = "supported") -> dict[str, Any]:
    if verification_status == "verified":
        raise ValueError("cannot_auto_verify")
    existing = conn.execute(text("SELECT id FROM award_presentation WHERE origin_honour_id = :h"),
                            {"h": honour_id}).scalar()
    if existing:
        return presentations.get_presentation(conn, existing)
    h = conn.execute(text("SELECT * FROM honour WHERE id = :h"), {"h": honour_id}).mappings().first()
    if h is None:
        raise ValueError("honour_not_found")
    org = organisation_id or h["awarding_organisation_id"]
    if org is None:
        raise ValueError("organisation_required")
    meta = _date_fields(h["awarded_date"], h["awarded_season"])
    rtype = _recipient_type(f"{h['honour_type'] or ''} {h['title'] or ''}")
    recipients = [{"person_id": h["person_id"], "recipient_type": rtype}] if h["person_id"] else []
    status = "presented" if recipients else "unknown_recipient"
    pres = presentations.create_presentation(
        conn, workspace_id, actor, organisation_id=org, award_definition_id=award_definition_id,
        award_version_id=award_version_id, determination_method="historical_record",
        verification_status=verification_status, origin_honour_id=honour_id, presentation_status=status,
        citation=h["title"], recipients=recipients, **meta)
    audit.write_audit(conn, workspace_id, actor, "awards.honour_linked", entity="award_presentation",
                      entity_id=str(pres["id"]), after={"origin_honour_id": str(honour_id)})
    return pres


def service_leadership(conn: Connection, workspace_id: UUID, *, organisation_id: UUID | None = None,
                       person_id: UUID | None = None) -> list[dict[str, Any]]:
    """Service & Leadership Recognition (Admin §6): appointed roles from ``person_leadership`` —
    President/Secretary/Treasurer/committee/coach etc. Displayed SEPARATELY; never award wins."""
    sql = ("SELECT l.id, l.person_id, p.display_name AS person, l.organisation_id, l.role, "
           "l.season_label, l.valid_from, l.valid_to, l.note FROM person_leadership l "
           "JOIN person p ON p.id = l.person_id WHERE l.workspace_id = :w")
    params: dict[str, Any] = {"w": workspace_id}
    if organisation_id:
        sql += " AND l.organisation_id = :o"
        params["o"] = organisation_id
    if person_id:
        sql += " AND l.person_id = :pid"
        params["pid"] = person_id
    sql += " ORDER BY l.valid_from NULLS LAST, l.role"
    return [_s(dict(r)) for r in conn.execute(text(sql), params).mappings().all()]
