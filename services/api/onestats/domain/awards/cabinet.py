"""Organisation Trophy Cabinet read model (Master §2).

Aggregates each award for display on the Records & Achievements page: the current official name, every
historical name (so renamed awards appear under both names), the recorded recipient count and the most
recent winner. The per-trophy detail is the award's honour board — all presentations with their
historically correct names — plus physical trophies. Read-only; reads only recorded data, nothing
inferred (statistics come from the existing engine, never recomputed here).
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

from onestats.domain.awards import definitions, designs, heritage, presentations

# Lineage edges that make the *other* organisation a predecessor whose award history a merged club may
# display (Master Part 9: "explicitly selected predecessor orgs"; Part 4/10: continuation after merger).
_LINEAGE = ("merger", "amalgamation", "predecessor", "successor")


def _s(d: dict[str, Any]) -> dict[str, Any]:
    return {k: (str(v) if isinstance(v, UUID) else v) for k, v in d.items()}


def _trophy(conn: Connection, workspace_id: UUID, d: dict[str, Any],
            presentation: dict[str, Any]) -> dict[str, Any]:
    """Compact trophy badge for one presentation: the resolved per-period image (if any), else a
    placeholder shape/material — so each individual win can render its own era's trophy (Master §5)."""
    r = designs.resolve_design(conn, workspace_id, UUID(d["organisation_id"]),
                               award_definition_id=UUID(d["id"]), category=d.get("category"),
                               presentation=presentation)
    a = r.get("asset") or {}
    if a.get("asset_kind") == "photograph" and a.get("media_asset_id"):
        return {"has_image": True, "asset_id": a.get("id"), "photo_definition_id": None,
                "shape": None, "material": None, "outstanding": False}
    # Fall back to the award's own uploaded photograph (the "Add photo" image on the award) so a win
    # shows the real trophy on the player's cabinet / honour board, not just a placeholder, exactly as the
    # organisation cabinet already does. Served by definition id via the trophy-photo endpoint.
    if d.get("photo_media_asset_id"):
        return {"has_image": True, "asset_id": None, "photo_definition_id": d["id"],
                "shape": None, "material": None, "outstanding": False}
    svg = r.get("svg_key") or "cup:gold"
    shape = a.get("shape") or svg.split(":")[0]
    material = a.get("material") or (svg.split(":")[1] if ":" in svg else "gold")
    return {"has_image": False, "asset_id": None, "photo_definition_id": None, "shape": shape,
            "material": material, "outstanding": bool(a.get("is_artwork_outstanding", True))}


def _org_name(conn: Connection, org_id: UUID) -> str | None:
    return conn.execute(text("SELECT name FROM organisation WHERE id=:o"), {"o": org_id}).scalar_one_or_none()


def predecessor_org_ids(conn: Connection, organisation_id: UUID) -> list[UUID]:
    """Distinct organisations joined to this one by a non-void lineage edge (either direction).

    These are the merged club's predecessors (e.g. Moyston & Rhymney for Rhymney/Moyston). Their awards
    always stay bound to them — this only lets the merged club's cabinet *include* their history; nothing
    is reassigned. Direct edges only for now (multi-hop lineage is a later refinement)."""
    rows = conn.execute(
        text("SELECT from_org_id, to_org_id FROM organisation_relationship "
             "WHERE is_void = false AND rel_type = ANY(:types) "
             "AND (:o IN (from_org_id, to_org_id))"),
        {"types": list(_LINEAGE), "o": organisation_id},
    ).mappings().all()
    out: list[UUID] = []
    for r in rows:
        other = r["to_org_id"] if r["from_org_id"] == organisation_id else r["from_org_id"]
        if other != organisation_id and other not in out:
            out.append(other)
    return out


def _trophies_for_org(conn: Connection, workspace_id: UUID, organisation_id: UUID, *,
                      include_retired: bool, is_predecessor: bool) -> list[dict[str, Any]]:
    org_name = _org_name(conn, organisation_id)
    out: list[dict[str, Any]] = []
    for d in definitions.list_definitions(conn, workspace_id, organisation_id=organisation_id,
                                           include_retired=include_retired):
        pres = presentations.list_for_definition(conn, workspace_id, UUID(d["id"]))
        historical_names: list[str] = []
        for v in d["versions"]:
            if v["official_name"] not in historical_names:
                historical_names.append(v["official_name"])
        latest = pres[0] if pres else None
        design = designs.resolve_design(conn, workspace_id, UUID(d["organisation_id"]),
                                        award_definition_id=UUID(d["id"]), category=d.get("category"),
                                        presentation=latest)
        out.append({
            "id": d["id"],
            "code": d["code"],
            "organisation_id": d["organisation_id"],
            "organisation_name": org_name,
            "is_predecessor": is_predecessor,
            "design": design,
            "has_photo": bool(d.get("photo_media_asset_id")),
            "award_kind": d["award_kind"],
            "statistical_classification": d["statistical_classification"],
            "status": d["status"],
            "current_name": d["current_name"],
            "historical_names": historical_names,
            "renamed": len(historical_names) > 1,
            "version_count": len(d["versions"]),
            "presentation_count": len(pres),
            "latest": None if latest is None else {
                "presentation_year": latest.get("presentation_year"),
                "season_label": latest.get("season_label"),
                "version_name": latest.get("version_name"),
                "presentation_status": latest.get("presentation_status"),
                "recipients": [r.get("name") for r in latest.get("recipients", [])],
            },
        })
    return out


def organisation_cabinet(conn: Connection, workspace_id: UUID, organisation_id: UUID,
                         *, include_retired: bool = True,
                         include_predecessors: bool = False) -> list[dict[str, Any]]:
    """The organisation's own award cabinet. With ``include_predecessors`` it also appends the award
    history of merged predecessor organisations (each trophy tagged with its awarding org), so a merged
    club like Rhymney/Moyston can show Moyston's and Rhymney's pre-merger awards alongside its own —
    without ever reassigning those awards to the merged club."""
    out = _trophies_for_org(conn, workspace_id, organisation_id, include_retired=include_retired,
                            is_predecessor=False)
    if include_predecessors:
        for pid in predecessor_org_ids(conn, organisation_id):
            out.extend(_trophies_for_org(conn, workspace_id, pid, include_retired=include_retired,
                                         is_predecessor=True))
    # Own org first (active before retired), then predecessors; within a group, by current name.
    out.sort(key=lambda a: (a["is_predecessor"], (a.get("organisation_name") or "").lower(),
                            a["status"] == "retired", (a.get("current_name") or "").lower()))
    return out


def person_cabinet(conn: Connection, workspace_id: UUID, person_id: UUID) -> dict[str, Any]:
    """A person's Trophy Cabinet — every award presented to them, across every organisation (incl.
    predecessor clubs), reading the same canonical presentations as the Org Cabinet (single source of
    truth, Master §5). Each entry carries the historically correct award name for its year. Totals are
    broken down by award kind; nothing is inferred."""
    rows = presentations.list_for_person(conn, workspace_id, person_id)
    def_cache: dict[str, dict[str, Any]] = {}
    org_cache: dict[str, str | None] = {}
    out: list[dict[str, Any]] = []
    by_kind: dict[str, int] = {}
    for p in rows:
        if p is None:
            continue
        did = p["award_definition_id"]
        d = def_cache.get(did)
        if d is None:
            d = definitions.get_definition(conn, UUID(did))
            def_cache[did] = d
        if d is None:
            continue
        version_name = d["current_name"]
        if p.get("award_version_id"):
            v = next((v for v in d["versions"] if v["id"] == p["award_version_id"]), None)
            if v:
                version_name = v["official_name"]
        oid = p["organisation_id"]
        if oid not in org_cache:
            org_cache[oid] = _org_name(conn, UUID(oid))
        # This person's role on the presentation (recipient vs joint_recipient).
        role = next((r.get("role") for r in p.get("recipients", []) if r.get("person_id") == str(person_id)),
                    "recipient")
        by_kind[d["award_kind"]] = by_kind.get(d["award_kind"], 0) + 1
        out.append({
            "presentation_id": p["id"],
            "award_definition_id": did,
            "award_name": version_name,           # historically correct name for the year
            "current_name": d["current_name"],
            "award_kind": d["award_kind"],
            "organisation_id": oid,
            "organisation_name": org_cache[oid],
            "presentation_year": p.get("presentation_year"),
            "season_label": p.get("season_label"),
            "presentation_status": p.get("presentation_status"),
            "verification_status": p.get("verification_status"),
            "determination_method": p.get("determination_method"),
            "citation": p.get("citation"),
            "role": role,
            "joint_with": [r.get("name") for r in p.get("recipients", [])
                           if r.get("person_id") != str(person_id)],
            "trophy": _trophy(conn, workspace_id, d, p),
        })
    out.sort(key=lambda a: (a.get("presentation_year") or 0), reverse=True)
    return {"total": len(out), "by_kind": by_kind, "presentations": out}


VIEW_MODES = ("trophy_cabinet", "honour_board", "season", "player", "historical_timeline", "most_decorated")


def _org_set(conn: Connection, organisation_id: UUID, include_predecessors: bool) -> list[UUID]:
    orgs = [organisation_id]
    if include_predecessors:
        orgs += predecessor_org_ids(conn, organisation_id)
    return orgs


def org_view(conn: Connection, workspace_id: UUID, organisation_id: UUID, *, mode: str = "most_decorated",
             include_predecessors: bool = False, top: int = 20) -> dict[str, Any]:
    """Alternate Org Trophy Cabinet viewing modes (Master §2/§9) — Season, Most Decorated and Historical
    Timeline. (Trophy Cabinet = organisation_cabinet; Honour Board = trophy_detail per award.) Reads
    recorded presentations only; nothing inferred."""
    if mode not in VIEW_MODES:
        raise ValueError("invalid_view_mode")
    orgs = _org_set(conn, organisation_id, include_predecessors)

    if mode in ("most_decorated", "player"):
        rows = conn.execute(
            text("SELECT r.person_id, p.display_name AS name, count(DISTINCT ap.id) AS awards "
                 "FROM award_presentation ap "
                 "JOIN award_presentation_recipient r ON r.award_presentation_id = ap.id "
                 "JOIN person p ON p.id = r.person_id "
                 "WHERE ap.workspace_id=:w AND ap.organisation_id = ANY(:orgs) "
                 "AND ap.presentation_status='presented' "
                 "GROUP BY r.person_id, p.display_name ORDER BY awards DESC, name LIMIT :top"),
            {"w": workspace_id, "orgs": orgs, "top": top}).mappings().all()
        return {"mode": mode, "rows": [{"person_id": str(r["person_id"]), "name": r["name"],
                                        "awards": r["awards"]} for r in rows]}

    # Season and timeline both walk the presentations, newest (season) or oldest (timeline) first.
    order = "ASC" if mode == "historical_timeline" else "DESC"
    pres = conn.execute(
        text(f"SELECT ap.id, ap.presentation_year, ap.season_label, ap.presentation_status, "
             f"av.official_name AS award_name, d.code AS award_code "
             f"FROM award_presentation ap "
             f"LEFT JOIN award_version av ON av.id = ap.award_version_id "
             f"JOIN award_definition d ON d.id = ap.award_definition_id "
             f"WHERE ap.workspace_id=:w AND ap.organisation_id = ANY(:orgs) "
             f"ORDER BY ap.presentation_year {order} NULLS LAST, ap.season_label {order} NULLS LAST"),
        {"w": workspace_id, "orgs": orgs}).mappings().all()
    events = []
    for r in pres:
        d = _s(dict(r))
        d["recipients"] = [x.get("name") for x in presentations._recipients_for(conn, r["id"])]
        events.append(d)
    if mode == "season":
        grouped: dict[str, list[dict[str, Any]]] = {}
        for e in events:
            key = e.get("season_label") or (str(e["presentation_year"]) if e.get("presentation_year") else "Unknown")
            grouped.setdefault(key, []).append(e)
        return {"mode": mode, "seasons": [{"season": k, "winners": v} for k, v in grouped.items()]}
    return {"mode": mode, "events": events}


def trophy_detail(conn: Connection, workspace_id: UUID, definition_id: UUID) -> dict[str, Any] | None:
    d = definitions.get_definition(conn, definition_id)
    if d is None:
        return None
    d["presentations"] = presentations.list_for_definition(conn, workspace_id, definition_id)
    for pres in d["presentations"]:
        pres["trophy"] = _trophy(conn, workspace_id, d, pres)
    d["physical_trophies"] = _physical_trophies(conn, definition_id)
    d["heritage"] = heritage.get_story(conn, workspace_id, definition_id)
    return d


def _physical_trophies(conn: Connection, definition_id: UUID) -> list[dict[str, Any]]:
    from sqlalchemy import text
    rows = conn.execute(
        text("SELECT * FROM physical_trophy WHERE award_definition_id=:d ORDER BY acquired_date NULLS FIRST, "
             "created_at"),
        {"d": definition_id},
    ).mappings().all()
    return [{k: (str(v) if isinstance(v, UUID) else v) for k, v in dict(r).items()} for r in rows]
