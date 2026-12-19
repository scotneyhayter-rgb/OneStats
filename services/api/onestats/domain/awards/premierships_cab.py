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
from onestats.domain.awards import designs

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


def _style_asset(conn: Connection, workspace_id: UUID, organisation_id: UUID,
                 competition_id: UUID | None, grade_id: UUID | None) -> dict[str, Any] | None:
    r = conn.execute(
        text("SELECT a.* FROM premiership_style ps JOIN trophy_graphic_asset a "
             "ON a.id = ps.trophy_graphic_asset_id WHERE ps.workspace_id=:w AND ps.organisation_id=:o "
             "AND ps.competition_id IS NOT DISTINCT FROM :c AND ps.grade_id IS NOT DISTINCT FROM :g"),
        {"w": workspace_id, "o": organisation_id, "c": competition_id, "g": grade_id}).mappings().first()
    return _s(dict(r)) if r else None


def grouped_premierships(conn: Connection, workspace_id: UUID, organisation_id: UUID) -> dict[str, Any]:
    """Premierships grouped by (competition, grade) — the unique premiership 'lines' for an organisation,
    each with its won seasons and its chosen trophy style/image (Master §9: a premiership is unique to the
    competition and grade it was played in)."""
    flat = organisation_premierships(conn, workspace_id, organisation_id)["premierships"]
    groups: dict[tuple[Any, Any], dict[str, Any]] = {}
    order: list[tuple[Any, Any]] = []
    for p in flat:
        key = (p.get("competition_id"), p.get("grade_id"))
        if key not in groups:
            groups[key] = {"competition_id": p.get("competition_id"), "grade_id": p.get("grade_id"),
                           "competition_name": p.get("competition_name"), "grade_name": p.get("grade_name"),
                           "seasons": [], "count": 0}
            order.append(key)
        g = groups[key]
        g["seasons"].append({"premiership_id": p["id"], "season_label": p.get("season_label"),
                             "winning_teams": p.get("winning_teams", []), "shared": p.get("shared")})
        g["count"] += 1
    # House default ("organisation image") — any group with no per-(competition, grade) style falls back
    # to it, so a club can set one image that covers every premiership line at once.
    org_default = designs.org_default_asset(conn, workspace_id, organisation_id)
    out = []
    for key in order:
        g = groups[key]
        asset = _style_asset(conn, workspace_id, organisation_id,
                             UUID(g["competition_id"]) if g["competition_id"] else None,
                             UUID(g["grade_id"]) if g["grade_id"] else None)
        if asset is None and org_default:
            asset = org_default
        g["style_asset"] = asset
        g["has_image"] = bool(asset and asset.get("asset_kind") == "photograph" and asset.get("media_asset_id"))
        out.append(g)
    return {"groups": out, "premiership_count": len(flat)}


def set_style(conn: Connection, workspace_id: UUID, actor: str, organisation_id: UUID, *,
              competition_id: UUID | None, grade_id: UUID | None, trophy_graphic_asset_id: UUID) -> None:
    """Set the trophy style/image for one (competition, grade) — all its premierships then show it."""
    conn.execute(
        text("DELETE FROM premiership_style WHERE workspace_id=:w AND organisation_id=:o "
             "AND competition_id IS NOT DISTINCT FROM :c AND grade_id IS NOT DISTINCT FROM :g"),
        {"w": workspace_id, "o": organisation_id, "c": competition_id, "g": grade_id})
    conn.execute(
        text("INSERT INTO premiership_style(workspace_id, organisation_id, competition_id, grade_id, "
             "trophy_graphic_asset_id, created_by) VALUES (:w,:o,:c,:g,:a,:by)"),
        {"w": workspace_id, "o": organisation_id, "c": competition_id, "g": grade_id,
         "a": trophy_graphic_asset_id, "by": actor})
    audit.write_audit(conn, workspace_id, actor, "awards.premiership_style_set", entity="organisation",
                      entity_id=str(organisation_id),
                      after={"competition_id": str(competition_id) if competition_id else None,
                             "grade_id": str(grade_id) if grade_id else None})


def clear_style(conn: Connection, workspace_id: UUID, actor: str, organisation_id: UUID, *,
                competition_id: UUID | None, grade_id: UUID | None) -> None:
    conn.execute(
        text("DELETE FROM premiership_style WHERE workspace_id=:w AND organisation_id=:o "
             "AND competition_id IS NOT DISTINCT FROM :c AND grade_id IS NOT DISTINCT FROM :g"),
        {"w": workspace_id, "o": organisation_id, "c": competition_id, "g": grade_id})
    audit.write_audit(conn, workspace_id, actor, "awards.premiership_style_cleared", entity="organisation",
                      entity_id=str(organisation_id))
