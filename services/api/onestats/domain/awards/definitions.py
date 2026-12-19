"""Award definitions & effective-dated versions (Master §1).

A ``award_definition`` is the PERMANENT identity of an award — it is never renamed and never re-keyed.
Its name over time lives on ``award_version`` rows. "Renaming" an award creates a NEW version (the old
one is marked ``superseded``), so earlier presentations keep the historically correct name. Retiring an
award sets ``status='retired'`` and a retirement date/season — the history stays intact.

Nothing is invented: unknown commencement/transition/criteria details stay NULL (Master §1).
"""
from __future__ import annotations

import re
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

from onestats.domain import audit

KINDS = ("statistical", "non_statistical", "hybrid", "service")
PRECISION = ("exact", "season", "year", "approx", "unknown")

_DEF_META = ("statistical_classification", "category", "commenced_season", "commenced_date",
             "commenced_precision", "notes")
_VER_FIELDS = ("short_name", "sponsor", "determination_method", "qualification_criteria",
               "applicable_grade_scope", "effective_from_season", "effective_from_date",
               "effective_to_season", "effective_to_date", "precision", "saved_report_id",
               "change_type", "change_reason")


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (s or "").strip().lower()).strip("-") or "award"


def _s(d: dict[str, Any]) -> dict[str, Any]:
    return {k: (str(v) if isinstance(v, UUID) else v) for k, v in d.items()}


# --------------------------------------------------------------------------- definitions

def create_definition(conn: Connection, workspace_id: UUID, actor: str, *, organisation_id: UUID,
                      official_name: str, award_kind: str = "non_statistical",
                      code: str | None = None, **meta: Any) -> dict[str, Any]:
    """Create a new award with its FIRST version (the given official name). The permanent identity
    (``award_definition``) and the era name (``award_version``) are created together."""
    if award_kind not in KINDS:
        raise ValueError("invalid_award_kind")
    if not (official_name or "").strip():
        raise ValueError("official_name_required")
    code = _slug(code or official_name)
    # Ensure a unique code per organisation (append -2, -3, ... on collision).
    base, n = code, 2
    while conn.execute(
        text("SELECT 1 FROM award_definition WHERE workspace_id=:w AND organisation_id=:o AND code=:c"),
        {"w": workspace_id, "o": organisation_id, "c": code},
    ).first():
        code = f"{base}-{n}"
        n += 1

    cols = ["workspace_id", "organisation_id", "code", "award_kind", "created_by"]
    vals = [":w", ":o", ":c", ":k", ":by"]
    params: dict[str, Any] = {"w": workspace_id, "o": organisation_id, "c": code,
                              "k": award_kind, "by": actor}
    for key in _DEF_META:
        if meta.get(key) is not None:
            cols.append(key)
            vals.append(f":{key}")
            params[key] = meta[key]
    did = conn.execute(
        text(f"INSERT INTO award_definition({', '.join(cols)}) VALUES ({', '.join(vals)}) RETURNING id"),
        params,
    ).scalar_one()

    # First version carries the official name + any era meta passed in.
    ver_meta = {k: meta[k] for k in _VER_FIELDS if meta.get(k) is not None}
    add_version(conn, workspace_id, actor, did, official_name=official_name, _audit=False, **ver_meta)

    audit.write_audit(conn, workspace_id, actor, "awards.definition_created", entity="award_definition",
                      entity_id=str(did), after={"official_name": official_name, "award_kind": award_kind,
                                                 "code": code})
    return get_definition(conn, did)


def get_definition(conn: Connection, definition_id: UUID) -> dict[str, Any] | None:
    r = conn.execute(text("SELECT * FROM award_definition WHERE id=:id"),
                     {"id": definition_id}).mappings().first()
    if not r:
        return None
    d = _s(dict(r))
    d["versions"] = list_versions(conn, definition_id)
    cur = current_version(d["versions"])
    d["current_name"] = cur["official_name"] if cur else None
    return d


def list_definitions(conn: Connection, workspace_id: UUID, *, organisation_id: UUID | None = None,
                     include_retired: bool = True) -> list[dict[str, Any]]:
    sql = "SELECT * FROM award_definition WHERE workspace_id=:w"
    params: dict[str, Any] = {"w": workspace_id}
    if organisation_id:
        sql += " AND organisation_id=:o"
        params["o"] = organisation_id
    if not include_retired:
        sql += " AND status <> 'retired'"
    sql += " ORDER BY created_at"
    out = []
    for r in conn.execute(text(sql), params).mappings().all():
        d = _s(dict(r))
        d["versions"] = list_versions(conn, r["id"])
        cur = current_version(d["versions"])
        d["current_name"] = cur["official_name"] if cur else None
        out.append(d)
    return out


def retire_definition(conn: Connection, workspace_id: UUID, actor: str, definition_id: UUID, *,
                      retired_season: str | None = None, retired_date: Any = None) -> dict[str, Any]:
    if get_definition(conn, definition_id) is None:
        raise ValueError("definition_not_found")
    conn.execute(
        text("UPDATE award_definition SET status='retired', retired_season=:rs, retired_date=:rd, "
             "updated_at=now() WHERE id=:id"),
        {"rs": retired_season, "rd": retired_date, "id": definition_id},
    )
    audit.write_audit(conn, workspace_id, actor, "awards.definition_retired", entity="award_definition",
                      entity_id=str(definition_id), after={"retired_season": retired_season})
    return get_definition(conn, definition_id)


def update_definition(conn: Connection, workspace_id: UUID, actor: str, definition_id: UUID,
                      **fields: Any) -> dict[str, Any]:
    if get_definition(conn, definition_id) is None:
        raise ValueError("definition_not_found")
    allowed = ("award_kind", "status", *_DEF_META, "retired_season", "retired_date")
    sets, params = [], {"id": definition_id}
    for k in allowed:
        if k in fields and fields[k] is not None:
            if k == "award_kind" and fields[k] not in KINDS:
                raise ValueError("invalid_award_kind")
            sets.append(f"{k}=:{k}")
            params[k] = fields[k]
    if sets:
        sets.append("updated_at=now()")
        conn.execute(text(f"UPDATE award_definition SET {', '.join(sets)} WHERE id=:id"), params)
        audit.write_audit(conn, workspace_id, actor, "awards.definition_updated", entity="award_definition",
                          entity_id=str(definition_id), after={k: params[k] for k in params if k != "id"})
    return get_definition(conn, definition_id)


def set_photo(conn: Connection, workspace_id: UUID, actor: str, definition_id: UUID,
              media_asset_id: UUID) -> dict[str, Any]:
    """Attach an uploaded photograph (a ``media_asset``) to the award so the cabinet shows the real
    trophy in place of the placeholder (Master §6.8). Replacing an existing photo just repoints the
    column — the previous media asset is preserved in the media archive, never deleted here."""
    if get_definition(conn, definition_id) is None:
        raise ValueError("definition_not_found")
    conn.execute(text("UPDATE award_definition SET photo_media_asset_id=:a, updated_at=now() WHERE id=:id"),
                 {"a": media_asset_id, "id": definition_id})
    audit.write_audit(conn, workspace_id, actor, "awards.photo_set", entity="award_definition",
                      entity_id=str(definition_id), after={"media_asset_id": str(media_asset_id)})
    return get_definition(conn, definition_id)


def clear_photo(conn: Connection, workspace_id: UUID, actor: str, definition_id: UUID) -> dict[str, Any]:
    """Remove the award's photograph (revert to the placeholder). The media asset itself is left intact."""
    if get_definition(conn, definition_id) is None:
        raise ValueError("definition_not_found")
    conn.execute(text("UPDATE award_definition SET photo_media_asset_id=NULL, updated_at=now() WHERE id=:id"),
                 {"id": definition_id})
    audit.write_audit(conn, workspace_id, actor, "awards.photo_cleared", entity="award_definition",
                      entity_id=str(definition_id))
    return get_definition(conn, definition_id)


# --------------------------------------------------------------------------- versions

def add_version(conn: Connection, workspace_id: UUID, actor: str, definition_id: UUID, *,
                official_name: str, supersede_current: bool = True, _audit: bool = True,
                **meta: Any) -> dict[str, Any]:
    """Add a new historical version (e.g. a rename). By default the previously-active version is marked
    ``superseded`` — but earlier presentations keep pointing at it, so their historical name is unchanged."""
    if not (official_name or "").strip():
        raise ValueError("official_name_required")
    if "precision" in meta and meta["precision"] is not None and meta["precision"] not in PRECISION:
        raise ValueError("invalid_precision")
    next_order = conn.execute(
        text("SELECT COALESCE(MAX(sort_order),0)+1 FROM award_version WHERE award_definition_id=:d"),
        {"d": definition_id},
    ).scalar_one()
    if supersede_current:
        conn.execute(
            text("UPDATE award_version SET status='superseded', updated_at=now() "
                 "WHERE award_definition_id=:d AND status='active'"),
            {"d": definition_id},
        )
    cols = ["workspace_id", "award_definition_id", "official_name", "sort_order", "created_by"]
    vals = [":w", ":d", ":n", ":so", ":by"]
    params: dict[str, Any] = {"w": workspace_id, "d": definition_id, "n": official_name,
                              "so": next_order, "by": actor}
    for key in _VER_FIELDS:
        if meta.get(key) is not None:
            cols.append(key)
            vals.append(f":{key}")
            params[key] = meta[key]
    vid = conn.execute(
        text(f"INSERT INTO award_version({', '.join(cols)}) VALUES ({', '.join(vals)}) RETURNING id"),
        params,
    ).scalar_one()
    if _audit:
        audit.write_audit(conn, workspace_id, actor, "awards.version_added", entity="award_version",
                          entity_id=str(vid), after={"official_name": official_name,
                                                     "definition_id": str(definition_id)})
    return _s(dict(conn.execute(text("SELECT * FROM award_version WHERE id=:id"),
                                {"id": vid}).mappings().first()))


def correct_version(conn: Connection, workspace_id: UUID, actor: str, version_id: UUID,
                    **fields: Any) -> dict[str, Any]:
    """Correct a version IN PLACE (Master Part 4) — e.g. fix a spelling in the official name. Unlike a
    rename this creates NO new version and does not supersede anything, so earlier presentations pointing
    at this version simply show the corrected text. Audited; previous values preserved in the audit log."""
    before = conn.execute(text("SELECT * FROM award_version WHERE id=:id"),
                          {"id": version_id}).mappings().first()
    if before is None:
        raise ValueError("version_not_found")
    if "official_name" in fields and not (fields["official_name"] or "").strip():
        raise ValueError("official_name_required")
    allowed = ("official_name", *_VER_FIELDS)
    sets, params = [], {"id": version_id}
    for k in allowed:
        if k in fields and fields[k] is not None:
            sets.append(f"{k}=:{k}")
            params[k] = fields[k]
    if sets:
        if "change_type" not in params:
            sets.append("change_type='correction'")
        sets.append("updated_at=now()")
        conn.execute(text(f"UPDATE award_version SET {', '.join(sets)} WHERE id=:id"), params)
        audit.write_audit(conn, workspace_id, actor, "awards.version_corrected", entity="award_version",
                          entity_id=str(version_id),
                          before={"official_name": before["official_name"]},
                          after={k: params[k] for k in params if k != "id"})
    return _s(dict(conn.execute(text("SELECT * FROM award_version WHERE id=:id"),
                                {"id": version_id}).mappings().first()))


def list_versions(conn: Connection, definition_id: UUID) -> list[dict[str, Any]]:
    return [_s(dict(r)) for r in conn.execute(
        text("SELECT * FROM award_version WHERE award_definition_id=:d ORDER BY sort_order, created_at"),
        {"d": definition_id},
    ).mappings().all()]


def current_version(versions: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The award's present-day name: the active version, else the highest sort_order."""
    active = [v for v in versions if v.get("status") == "active"]
    pool = active or versions
    return max(pool, key=lambda v: (v.get("sort_order") or 0)) if pool else None


def _year_of(version: dict[str, Any], which: str) -> int | None:
    """Best-effort year for an effective boundary (date year, else a 4-digit run in the season label)."""
    d = version.get(f"effective_{which}_date")
    if d:
        try:
            return int(str(d)[:4])
        except ValueError:
            pass
    s = version.get(f"effective_{which}_season")
    if s:
        m = re.search(r"\d{4}", str(s))
        if m:
            return int(m.group())
    return None


def applicable_version(conn: Connection, definition_id: UUID, *, year: int | None = None,
                       season: str | None = None) -> dict[str, Any]:
    """Resolve the historically applicable version for a presentation year (Admin §7).

    Returns ``{"version": <row|None>, "certain": bool, "candidates": [...]}``. When the year is unknown
    or more than one version plausibly applies, ``certain`` is False and the caller must require review
    rather than guessing (Admin §7). A single-version award is always certain.
    """
    versions = list_versions(conn, definition_id)
    if not versions:
        return {"version": None, "certain": False, "candidates": []}
    if len(versions) == 1:
        return {"version": versions[0], "certain": True, "candidates": versions}

    if year is None and season:
        m = re.search(r"\d{4}", season)
        year = int(m.group()) if m else None
    if year is None:
        return {"version": None, "certain": False, "candidates": versions}

    matches = []
    for v in versions:
        lo, hi = _year_of(v, "from"), _year_of(v, "to")
        if (lo is None or lo <= year) and (hi is None or year <= hi):
            matches.append(v)
    if len(matches) == 1:
        return {"version": matches[0], "certain": True, "candidates": matches}
    # Ambiguous (none or several) → require review; offer the latest-order as a non-binding suggestion.
    suggestion = current_version(matches or versions)
    return {"version": suggestion, "certain": False, "candidates": matches or versions}
