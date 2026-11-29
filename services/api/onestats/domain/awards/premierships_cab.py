"""Premiership Cabinet (Awards Centre Phase 8; Master Part 9/12).

Reads the EXISTING ``premiership`` / ``premiership_team`` records (migration 0023 — never a competing
store) for an organisation's premiership history, and attaches organisation-chosen recognition items
(cups / shields / pennants / flags / banners / medals) from ``premiership_recognition_item``. The
premiership COUNT is the number of distinct premierships — multiple recognition items on one premiership
never inflate it (Master §9/§12). Shared premierships (two winner rows on one record) stay one
premiership.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

from onestats.domain import audit

ITEM_TYPES = ("cup", "shield", "pennant", "flag", "banner", "medal", "plaque", "other")


def _s(d: dict[str, Any]) -> dict[str, Any]:
    return {k: (str(v) if isinstance(v, UUID) else v) for k, v in d.items()}


def add_recognition_item(conn: Connection, workspace_id: UUID, actor: str, premiership_id: UUID, *,
                         item_type: str, label: str | None = None, is_primary: bool = False,
                         trophy_graphic_asset_id: UUID | None = None,
                         media_asset_id: UUID | None = None, sort_order: int = 0) -> dict[str, Any]:
    if item_type not in ITEM_TYPES:
        raise ValueError("invalid_item_type")
    if conn.execute(text("SELECT 1 FROM premiership WHERE id=:p"), {"p": premiership_id}).first() is None:
        raise ValueError("premiership_not_found")
    rid = conn.execute(
        text("INSERT INTO premiership_recognition_item(workspace_id, premiership_id, item_type, label, "
             "is_primary, trophy_graphic_asset_id, media_asset_id, sort_order, created_by) "
             "VALUES (:w,:p,:t,:l,:pr,:g,:m,:so,:by) RETURNING id"),
        {"w": workspace_id, "p": premiership_id, "t": item_type, "l": label, "pr": is_primary,
         "g": trophy_graphic_asset_id, "m": media_asset_id, "so": sort_order, "by": actor}).scalar_one()
    audit.write_audit(conn, workspace_id, actor, "awards.premiership_item_added",
                      entity="premiership", entity_id=str(premiership_id), after={"item_type": item_type})
    return _s(dict(conn.execute(text("SELECT * FROM premiership_recognition_item WHERE id=:id"),
                                {"id": rid}).mappings().first()))


def _items_for(conn: Connection, premiership_id: Any) -> list[dict[str, Any]]:
    rows = conn.execute(
        text("SELECT i.*, a.shape, a.material, a.asset_kind, a.is_artwork_outstanding "
             "FROM premiership_recognition_item i "
             "LEFT JOIN trophy_graphic_asset a ON a.id = i.trophy_graphic_asset_id "
             "WHERE i.premiership_id=:p ORDER BY i.is_primary DESC, i.sort_order, i.created_at"),
        {"p": premiership_id}).mappings().all()
    return [_s(dict(r)) for r in rows]


def organisation_premierships(conn: Connection, workspace_id: UUID,
                              organisation_id: UUID) -> dict[str, Any]:
    rows = conn.execute(
        text("SELECT DISTINCT p.id, p.season_id, p.grade_id, p.competition_id, p.outcome, "
             "p.verification_status, s.label AS season_label, g.name AS grade_name, "
             "co.name AS competition_name "
             "FROM premiership p JOIN premiership_team pt ON pt.premiership_id = p.id "
             "JOIN team t ON t.id = pt.team_id "
             "LEFT JOIN season s ON s.id = p.season_id "
             "LEFT JOIN grade g ON g.id = p.grade_id "
             "LEFT JOIN competition co ON co.id = p.competition_id "
             "WHERE p.workspace_id=:w AND t.organisation_id=:o "
             "AND pt.role IN ('winner','shared_winner') "
             "ORDER BY s.label DESC NULLS LAST"),
        {"w": workspace_id, "o": organisation_id}).mappings().all()
    premierships = []
    for r in rows:
        teams = conn.execute(
            text("SELECT t.name, pt.role FROM premiership_team pt JOIN team t ON t.id = pt.team_id "
                 "WHERE pt.premiership_id=:p AND pt.role IN ('winner','shared_winner') ORDER BY t.name"),
            {"p": r["id"]}).mappings().all()
        d = _s(dict(r))
        d["winning_teams"] = [t["name"] for t in teams]
        d["shared"] = len(teams) > 1
        d["recognition_items"] = _items_for(conn, r["id"])
        premierships.append(d)
    # The count is distinct premierships — NOT recognition items.
    return {"premiership_count": len(premierships), "premierships": premierships}
