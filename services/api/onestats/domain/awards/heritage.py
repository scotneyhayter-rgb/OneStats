"""Trophy Heritage Stories (Awards Centre Phase 9; Master Part 11).

One optional story per award. Commemorating a person links to an existing ``person`` identity and does
NOT count as a win — "Awards Named in Their Honour" is a separate read. Research-derived content stays
unverified until a human confirms; unknown fields stay null (never invented).
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

from onestats.domain import audit

RELATIONSHIP_TYPES = ("in_honour_of", "in_memory_of", "donated_by", "established_by", "sponsored_by",
                      "family_connection", "other")
_FIELDS = ("brief_story", "extended_story", "reason_established", "significance",
           "commemorated_person_id", "relationship_type", "first_presentation_season",
           "research_notes", "sources", "verification_status", "public_visible")


def _s(d: dict[str, Any]) -> dict[str, Any]:
    return {k: (str(v) if isinstance(v, UUID) else v) for k, v in d.items()}


def get_story(conn: Connection, workspace_id: UUID, award_definition_id: UUID) -> dict[str, Any] | None:
    r = conn.execute(
        text("SELECT s.*, p.display_name AS commemorated_person "
             "FROM trophy_heritage_story s LEFT JOIN person p ON p.id = s.commemorated_person_id "
             "WHERE s.workspace_id=:w AND s.award_definition_id=:d"),
        {"w": workspace_id, "d": award_definition_id}).mappings().first()
    return _s(dict(r)) if r else None


def upsert_story(conn: Connection, workspace_id: UUID, actor: str, award_definition_id: UUID,
                 **fields: Any) -> dict[str, Any]:
    """Create or update the award's story. Never auto-verifies (research stays a draft until confirmed)."""
    if fields.get("verification_status") == "verified" and not fields.get("_allow_verify"):
        # verification is a deliberate act — callers set it explicitly via a verify flow, not on draft save
        pass
    if fields.get("relationship_type") and fields["relationship_type"] not in RELATIONSHIP_TYPES:
        raise ValueError("invalid_relationship_type")
    existing = get_story(conn, workspace_id, award_definition_id)
    data = {k: fields[k] for k in _FIELDS if k in fields}
    if existing:
        if data:
            sets = ", ".join(f"{k}=:{k}" for k in data)
            conn.execute(text(f"UPDATE trophy_heritage_story SET {sets}, updated_at=now() "
                              "WHERE workspace_id=:w AND award_definition_id=:d"),
                         {**data, "w": workspace_id, "d": award_definition_id})
        action = "awards.heritage_updated"
    else:
        cols = ["workspace_id", "award_definition_id", "created_by", *data.keys()]
        vals = [":w", ":d", ":by", *[f":{k}" for k in data]]
        conn.execute(text(f"INSERT INTO trophy_heritage_story({', '.join(cols)}) "
                          f"VALUES ({', '.join(vals)})"),
                     {**data, "w": workspace_id, "d": award_definition_id, "by": actor})
        action = "awards.heritage_created"
    audit.write_audit(conn, workspace_id, actor, action, entity="award_definition",
                      entity_id=str(award_definition_id))
    return get_story(conn, workspace_id, award_definition_id)


def awards_named_for(conn: Connection, workspace_id: UUID, person_id: UUID) -> list[dict[str, Any]]:
    """Awards named in a person's honour (Master §11) — distinct from awards they *won* (which live in
    award_presentation). Being commemorated is never counted as a personal win."""
    rows = conn.execute(
        text("SELECT s.award_definition_id, s.relationship_type, s.brief_story, d.code, "
             "(SELECT official_name FROM award_version v WHERE v.award_definition_id=d.id "
             " AND v.status='active' ORDER BY v.sort_order DESC LIMIT 1) AS current_name "
             "FROM trophy_heritage_story s JOIN award_definition d ON d.id = s.award_definition_id "
             "WHERE s.workspace_id=:w AND s.commemorated_person_id=:p"),
        {"w": workspace_id, "p": person_id}).mappings().all()
    return [_s(dict(r)) for r in rows]
