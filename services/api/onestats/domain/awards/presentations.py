"""Award presentations — the single canonical record (Master §5, Admin §10).

One ``award_presentation`` row is the authoritative record of an award being presented; every display
reads it. It snapshots the historically applicable ``award_version`` (so it shows the correct era name)
and supports individual / joint / team / organisation / non-playing recipients, plus the explicit
states unknown-recipient, not-presented and disputed. Corrections are audited and reversible
(withdraw) — previous values are preserved in the audit trail (Admin §11).
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

from onestats.domain import audit
from onestats.domain.awards import definitions

DET_METHODS = ("statistical", "committee", "voting", "points", "hybrid", "historical_record", "other")
DATE_PRECISION = ("exact", "season", "year", "approx", "unknown")
VERIFICATION = ("unverified", "supported", "verified", "disputed", "corrected")
PRES_STATUS = ("presented", "not_presented", "unknown_recipient", "disputed")
RECIPIENT_TYPES = ("player", "former_player", "administrator", "volunteer", "coach", "umpire",
                   "scorer", "life_member", "honorary_member", "contributor", "team",
                   "organisation", "other")

_FIELDS = ("competition_id", "grade_id", "season_id", "season_label", "presentation_year",
           "presentation_date", "date_precision", "determination_method", "reason", "citation",
           "statistical_achievement", "saved_report_id", "physical_trophy_id", "trophy_graphic_asset_id",
           "presentation_status", "verification_status", "public_visible", "origin_recognition_id",
           "origin_honour_id", "source_system", "source_ref", "notes")


def _s(d: dict[str, Any]) -> dict[str, Any]:
    return {k: (str(v) if isinstance(v, UUID) else v) for k, v in d.items()}


def _validate_recipient(r: dict[str, Any]) -> None:
    entities = [r.get("person_id"), r.get("team_id"), r.get("organisation_id")]
    if sum(1 for e in entities if e) != 1:
        raise ValueError("recipient_needs_exactly_one_entity")
    if r.get("recipient_type", "player") not in RECIPIENT_TYPES:
        raise ValueError("invalid_recipient_type")
    if r.get("role", "recipient") not in ("recipient", "joint_recipient"):
        raise ValueError("invalid_recipient_role")


def _insert_recipients(conn: Connection, workspace_id: UUID, presentation_id: UUID,
                       recipients: list[dict[str, Any]]) -> None:
    for i, r in enumerate(recipients):
        _validate_recipient(r)
        conn.execute(
            text("INSERT INTO award_presentation_recipient(workspace_id, award_presentation_id, person_id, "
                 "team_id, organisation_id, recipient_type, role, sort_order) "
                 "VALUES (:w,:p,:pe,:t,:o,:rt,:role,:so)"),
            {"w": workspace_id, "p": presentation_id, "pe": r.get("person_id"), "t": r.get("team_id"),
             "o": r.get("organisation_id"), "rt": r.get("recipient_type", "player"),
             "role": r.get("role", "recipient"), "so": r.get("sort_order", i)},
        )


def create_presentation(conn: Connection, workspace_id: UUID, actor: str, *, organisation_id: UUID,
                        award_definition_id: UUID, award_version_id: UUID | None = None,
                        recipients: list[dict[str, Any]] | None = None, **meta: Any) -> dict[str, Any]:
    """Record an award presentation. If ``award_version_id`` is omitted it is resolved from the
    presentation year/season; when resolution is uncertain this raises ``version_uncertain`` so the
    caller can require an explicit choice rather than guessing (Admin §7)."""
    if definitions.get_definition(conn, award_definition_id) is None:
        raise ValueError("definition_not_found")
    for k, allowed in (("determination_method", DET_METHODS), ("date_precision", DATE_PRECISION),
                       ("verification_status", VERIFICATION), ("presentation_status", PRES_STATUS)):
        if meta.get(k) is not None and meta[k] not in allowed:
            raise ValueError(f"invalid_{k}")

    recipients = recipients or []
    status = meta.get("presentation_status", "presented")
    if status == "presented" and not recipients:
        raise ValueError("recipient_required")
    if status in ("not_presented", "unknown_recipient") and recipients:
        raise ValueError("recipients_not_allowed_for_status")

    if award_version_id is None:
        res = definitions.applicable_version(
            conn, award_definition_id, year=meta.get("presentation_year"),
            season=meta.get("season_label"))
        if not res["certain"]:
            raise ValueError("version_uncertain")   # Admin §7: require review, do not guess
        award_version_id = UUID(res["version"]["id"]) if res["version"] else None

    cols = ["workspace_id", "organisation_id", "award_definition_id", "award_version_id", "created_by"]
    vals = [":w", ":o", ":d", ":v", ":by"]
    params: dict[str, Any] = {"w": workspace_id, "o": organisation_id, "d": award_definition_id,
                              "v": award_version_id, "by": actor}
    for key in _FIELDS:
        if meta.get(key) is not None:
            cols.append(key)
            vals.append(f":{key}")
            params[key] = meta[key]
    pid = conn.execute(
        text(f"INSERT INTO award_presentation({', '.join(cols)}) VALUES ({', '.join(vals)}) RETURNING id"),
        params,
    ).scalar_one()
    _insert_recipients(conn, workspace_id, pid, recipients)

    audit.write_audit(conn, workspace_id, actor, "awards.presentation_created", entity="award_presentation",
                      entity_id=str(pid), after={"definition_id": str(award_definition_id),
                                                 "recipients": len(recipients), "status": status})
    return get_presentation(conn, pid)


def get_presentation(conn: Connection, presentation_id: UUID) -> dict[str, Any] | None:
    r = conn.execute(text("SELECT * FROM award_presentation WHERE id=:id"),
                     {"id": presentation_id}).mappings().first()
    if not r:
        return None
    d = _s(dict(r))
    d["recipients"] = _recipients_for(conn, presentation_id)
    return d


def _recipients_for(conn: Connection, presentation_id: UUID) -> list[dict[str, Any]]:
    rows = conn.execute(
        text("SELECT r.*, p.display_name AS person_name, t.name AS team_name, o.name AS organisation_name "
             "FROM award_presentation_recipient r "
             "LEFT JOIN person p ON p.id = r.person_id "
             "LEFT JOIN team t ON t.id = r.team_id "
             "LEFT JOIN organisation o ON o.id = r.organisation_id "
             "WHERE r.award_presentation_id=:p ORDER BY r.sort_order, r.created_at"),
        {"p": presentation_id},
    ).mappings().all()
    out = []
    for r in rows:
        d = _s(dict(r))
        d["name"] = r["person_name"] or r["team_name"] or r["organisation_name"]
        out.append(d)
    return out


def list_for_definition(conn: Connection, workspace_id: UUID, definition_id: UUID) -> list[dict[str, Any]]:
    """Honour board for one award — presentations with the historically correct version name and
    recipient names, newest first."""
    rows = conn.execute(
        text("SELECT ap.*, av.official_name AS version_name, av.short_name AS version_short_name "
             "FROM award_presentation ap "
             "LEFT JOIN award_version av ON av.id = ap.award_version_id "
             "WHERE ap.workspace_id=:w AND ap.award_definition_id=:d "
             "ORDER BY ap.presentation_year DESC NULLS LAST, ap.presentation_date DESC NULLS LAST, "
             "ap.created_at DESC"),
        {"w": workspace_id, "d": definition_id},
    ).mappings().all()
    out = []
    for r in rows:
        d = _s(dict(r))
        d["recipients"] = _recipients_for(conn, r["id"])
        out.append(d)
    return out


def list_for_person(conn: Connection, workspace_id: UUID, person_id: UUID) -> list[dict[str, Any]]:
    """Every presentation a person received — the basis of the Player/Person Trophy Cabinet (Phase 6)."""
    rows = conn.execute(
        text("SELECT DISTINCT ap.id FROM award_presentation ap "
             "JOIN award_presentation_recipient r ON r.award_presentation_id = ap.id "
             "WHERE ap.workspace_id=:w AND r.person_id=:p"),
        {"w": workspace_id, "p": person_id},
    ).scalars().all()
    return [get_presentation(conn, pid) for pid in rows]


def update_presentation(conn: Connection, workspace_id: UUID, actor: str, presentation_id: UUID,
                        *, reason: str | None = None, recipients: list[dict[str, Any]] | None = None,
                        **fields: Any) -> dict[str, Any]:
    """Correct a presentation (Admin §11). Changes are audited (previous values preserved). When
    ``recipients`` is provided it replaces the recipient set."""
    before = get_presentation(conn, presentation_id)
    if before is None:
        raise ValueError("presentation_not_found")
    allowed = ("award_version_id", *_FIELDS)
    for k, enum in (("determination_method", DET_METHODS), ("date_precision", DATE_PRECISION),
                    ("verification_status", VERIFICATION), ("presentation_status", PRES_STATUS)):
        if fields.get(k) is not None and fields[k] not in enum:
            raise ValueError(f"invalid_{k}")
    sets, params = [], {"id": presentation_id}
    for k in allowed:
        if k in fields and fields[k] is not None:
            sets.append(f"{k}=:{k}")
            params[k] = fields[k]
    if sets:
        sets.append("updated_at=now()")
        conn.execute(text(f"UPDATE award_presentation SET {', '.join(sets)} WHERE id=:id"), params)
    if recipients is not None:
        conn.execute(text("DELETE FROM award_presentation_recipient WHERE award_presentation_id=:p"),
                     {"p": presentation_id})
        _insert_recipients(conn, workspace_id, presentation_id, recipients)
    audit.write_audit(conn, workspace_id, actor, "awards.presentation_updated", entity="award_presentation",
                      entity_id=str(presentation_id),
                      before={k: before.get(k) for k in fields if k in before},
                      after={k: params[k] for k in params if k != "id"}, reason=reason)
    return get_presentation(conn, presentation_id)


def withdraw_presentation(conn: Connection, workspace_id: UUID, actor: str, presentation_id: UUID,
                          *, reason: str | None = None) -> None:
    """Reversible withdrawal of an incorrect record (Admin §11). Audited with the full prior value."""
    before = get_presentation(conn, presentation_id)
    if before is None:
        raise ValueError("presentation_not_found")
    conn.execute(text("DELETE FROM award_presentation WHERE id=:id"), {"id": presentation_id})
    audit.write_audit(conn, workspace_id, actor, "awards.presentation_withdrawn", entity="award_presentation",
                      entity_id=str(presentation_id), before=before, reason=reason)
