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

from sqlalchemy.engine import Connection

from onestats.domain.awards import definitions, presentations


def organisation_cabinet(conn: Connection, workspace_id: UUID, organisation_id: UUID,
                         *, include_retired: bool = True) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for d in definitions.list_definitions(conn, workspace_id, organisation_id=organisation_id,
                                           include_retired=include_retired):
        pres = presentations.list_for_definition(conn, workspace_id, UUID(d["id"]))
        historical_names: list[str] = []
        for v in d["versions"]:
            if v["official_name"] not in historical_names:
                historical_names.append(v["official_name"])
        latest = pres[0] if pres else None
        out.append({
            "id": d["id"],
            "code": d["code"],
            "organisation_id": d["organisation_id"],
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
    # Active awards first, then by current name.
    out.sort(key=lambda a: (a["status"] == "retired", (a.get("current_name") or "").lower()))
    return out


def trophy_detail(conn: Connection, workspace_id: UUID, definition_id: UUID) -> dict[str, Any] | None:
    d = definitions.get_definition(conn, definition_id)
    if d is None:
        return None
    d["presentations"] = presentations.list_for_definition(conn, workspace_id, definition_id)
    d["physical_trophies"] = _physical_trophies(conn, definition_id)
    return d


def _physical_trophies(conn: Connection, definition_id: UUID) -> list[dict[str, Any]]:
    from sqlalchemy import text
    rows = conn.execute(
        text("SELECT * FROM physical_trophy WHERE award_definition_id=:d ORDER BY acquired_date NULLS FIRST, "
             "created_at"),
        {"d": definition_id},
    ).mappings().all()
    return [{k: (str(v) if isinstance(v, UUID) else v) for k, v in dict(r).items()} for r in rows]
