"""Trophy design library, coverage & assignment (Awards Centre Phase 3; Master Part 5/6).

Honest posture (Master §6.8 / Part 25): the seeded library is clean, genuinely distinct **representative
SVG placeholders**, every one flagged ``is_artwork_outstanding`` and classified ``placeholder_svg`` — they
are NEVER presented as finished professional artwork or as authentic photographs. Real/period-specific
artwork and actual photographs are tracked as outstanding in the asset manifest
(docs/awards/ASSET_MANIFEST.md) and, once uploaded, take precedence via the assignment priority below.

Design assignment priority for a presentation (Master §5, simplified to what Phase 3 models):
 1. the presentation's own snapshot graphic (``award_presentation.trophy_graphic_asset_id``) —
    an actual photograph here is the highest-authenticity case;
 2. the award's configured graphic for the presentation's design period (``award_design_assignment``);
 3. the organisation's recommended suitable design for the category;
 4. a clearly-identified generic placeholder.
Confirmed presentations keep their snapshot graphic, so changing a default never rewrites history.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

from onestats.domain import audit
from onestats.domain.awards import design_periods

# Rich category list for the library & coverage matrix (Master Part 5 — applies to every category).
CATEGORIES = [
    "major", "batting", "bowling", "fielding", "wicketkeeping", "development", "club_champion",
    "best_and_fairest", "membership", "life_membership", "service", "admin", "volunteer", "milestone",
    "memorial", "perpetual", "premiership_cup", "premiership_shield", "premiership_pennant",
    "premiership_flag", "premiership_banner", "premiership_medal", "custom",
]

AUTHENTICITY = {
    "photograph": "Actual photograph",
    "verified_historical": "Verified historical design",
    "verified_reproduction": "Verified reproduction",
    "representative": "Organisation-approved representative design",
    "placeholder_svg": "Representative placeholder (artwork outstanding)",
}

# Genuinely distinct placeholder shapes the SVG renderer knows how to draw.
_BASE_SHAPES = [("cup", "gold"), ("shield", "timber"), ("figurine", "silver"), ("medal", "bronze"),
                ("plaque", "timber"), ("crystal", "glass")]
# Premiership categories lead with their own form, then distinct alternates — always >= 4 distinct.
_PREMIERSHIP_LEAD = {
    "premiership_cup": ("cup", "gold"), "premiership_shield": ("shield", "timber"),
    "premiership_pennant": ("pennant", "felt"), "premiership_flag": ("flag", "modern"),
    "premiership_banner": ("banner", "modern"), "premiership_medal": ("medal", "silver"),
}


def default_assets_for(category: str) -> list[dict[str, str]]:
    """Four genuinely distinct placeholder options for a category (Master Part 5 minimum of four)."""
    picks: list[tuple[str, str]] = []
    if category in _PREMIERSHIP_LEAD:
        lead = _PREMIERSHIP_LEAD[category]
        picks = [lead, (lead[0], "heritage"), ("cup", "gold"), ("shield", "timber")]
    else:
        picks = list(_BASE_SHAPES[:4])
    # Ensure distinctness and exactly >= 4.
    seen: list[tuple[str, str]] = []
    for p in picks + _BASE_SHAPES:
        if p not in seen:
            seen.append(p)
        if len(seen) >= 4:
            break
    return [{"shape": s, "material": m, "svg_key": f"{s}:{m}",
             "label": f"{s.title()} ({m})"} for s, m in seen]


def _s(d: dict[str, Any]) -> dict[str, Any]:
    return {k: (str(v) if isinstance(v, UUID) else v) for k, v in d.items()}


def seed_placeholder_library(conn: Connection, workspace_id: UUID, actor: str, *,
                             force: bool = False) -> int:
    """Seed the shared placeholder library (organisation_id NULL = available to every org). Idempotent.
    Returns the number of assets created. Everything seeded is a flagged placeholder."""
    existing = conn.execute(
        text("SELECT count(*) FROM trophy_graphic_asset WHERE workspace_id=:w "
             "AND organisation_id IS NULL AND asset_kind='placeholder_svg'"),
        {"w": workspace_id}).scalar_one()
    if existing and not force:
        return 0
    n = 0
    for category in CATEGORIES:
        for i, a in enumerate(default_assets_for(category)):
            conn.execute(
                text("INSERT INTO trophy_graphic_asset(workspace_id, organisation_id, award_category, "
                     "asset_kind, shape, material, svg_key, label, applicable_categories, "
                     "is_artwork_outstanding, sort_order, created_by) "
                     "VALUES (:w, NULL, :cat, 'placeholder_svg', :shape, :mat, :key, :label, "
                     "CAST(:apc AS jsonb), true, :so, :by)"),
                {"w": workspace_id, "cat": category, "shape": a["shape"], "mat": a["material"],
                 "key": a["svg_key"], "label": a["label"], "apc": f'["{category}"]', "so": i, "by": actor})
            n += 1
    audit.write_audit(conn, workspace_id, actor, "awards.design_library_seeded", entity="workspace",
                      entity_id=str(workspace_id), after={"assets": n})
    return n


def list_assets(conn: Connection, workspace_id: UUID, *, category: str | None = None,
                organisation_id: UUID | None = None) -> list[dict[str, Any]]:
    sql = ("SELECT * FROM trophy_graphic_asset WHERE workspace_id=:w "
           "AND (organisation_id IS NULL OR organisation_id=:o)")
    params: dict[str, Any] = {"w": workspace_id, "o": organisation_id}
    if category:
        sql += " AND award_category=:c"
        params["c"] = category
    # Actual photos / verified first, placeholders last (authenticity precedence).
    sql += (" ORDER BY CASE asset_kind WHEN 'photograph' THEN 0 WHEN 'verified_historical' THEN 1 "
            "WHEN 'verified_reproduction' THEN 2 WHEN 'representative' THEN 3 ELSE 4 END, sort_order")
    return [_s(dict(r)) for r in conn.execute(text(sql), params).mappings().all()]


def coverage_matrix(conn: Connection, workspace_id: UUID, organisation_id: UUID) -> dict[str, Any]:
    """Honest coverage report: per category × design period, how many designs are available and whether
    the Master Part 5 minimum of four is met — and whether any real (non-placeholder) artwork exists."""
    periods = design_periods.list_periods(conn, workspace_id, organisation_id)
    rows = conn.execute(
        text("SELECT award_category, asset_kind, count(*) AS n FROM trophy_graphic_asset "
             "WHERE workspace_id=:w AND (organisation_id IS NULL OR organisation_id=:o) "
             "GROUP BY award_category, asset_kind"),
        {"w": workspace_id, "o": organisation_id}).mappings().all()
    per_cat: dict[str, dict[str, int]] = {}
    for r in rows:
        per_cat.setdefault(r["award_category"], {})[r["asset_kind"]] = r["n"]
    matrix = []
    all_met = True
    any_real = False
    for cat in CATEGORIES:
        kinds = per_cat.get(cat, {})
        total = sum(kinds.values())
        real = sum(v for k, v in kinds.items() if k != "placeholder_svg")
        any_real = any_real or real > 0
        met = total >= 4
        all_met = all_met and met
        matrix.append({"category": cat, "available": total, "real_artwork": real,
                       "placeholders": kinds.get("placeholder_svg", 0), "meets_minimum": met,
                       # Period-agnostic placeholders count for every period; real per-period art outstanding.
                       "periods": [p["name"] for p in periods]})
    return {"categories": matrix, "all_categories_meet_minimum": all_met,
            "professional_artwork_outstanding": not any_real,
            "note": "Seeded designs are representative placeholders; period-specific professional "
                    "artwork and actual photographs remain outstanding (see docs/awards/ASSET_MANIFEST.md)."}


def assign_design(conn: Connection, workspace_id: UUID, actor: str, *, award_definition_id: UUID,
                  trophy_graphic_asset_id: UUID, design_period_id: UUID | None = None) -> dict[str, Any]:
    conn.execute(
        text("INSERT INTO award_design_assignment(workspace_id, award_definition_id, design_period_id, "
             "trophy_graphic_asset_id, created_by) VALUES (:w,:d,:p,:a,:by) "
             "ON CONFLICT (workspace_id, award_definition_id, design_period_id) "
             "DO UPDATE SET trophy_graphic_asset_id=:a"),
        {"w": workspace_id, "d": award_definition_id, "p": design_period_id,
         "a": trophy_graphic_asset_id, "by": actor})
    audit.write_audit(conn, workspace_id, actor, "awards.design_assigned", entity="award_definition",
                      entity_id=str(award_definition_id), after={"asset": str(trophy_graphic_asset_id)})
    return {"award_definition_id": str(award_definition_id), "trophy_graphic_asset_id": str(trophy_graphic_asset_id)}


def create_photo_asset(conn: Connection, workspace_id: UUID, actor: str, *, organisation_id: UUID,
                       award_category: str, media_asset_id: UUID, label: str,
                       design_period_id: UUID | None = None) -> dict[str, Any]:
    """Register an uploaded photograph as a trophy graphic asset (authenticity 'photograph' — the
    highest-precedence real image, never a placeholder). Master §6.8."""
    aid = conn.execute(
        text("INSERT INTO trophy_graphic_asset(workspace_id, organisation_id, award_category, "
             "design_period_id, asset_kind, media_asset_id, label, is_artwork_outstanding, created_by) "
             "VALUES (:w,:o,:c,:p,'photograph',:m,:l,false,:by) RETURNING id"),
        {"w": workspace_id, "o": organisation_id, "c": award_category or "custom", "p": design_period_id,
         "m": media_asset_id, "l": label or "Trophy photograph", "by": actor}).scalar_one()
    audit.write_audit(conn, workspace_id, actor, "awards.trophy_photo_added", entity="trophy_graphic_asset",
                      entity_id=str(aid), after={"media_asset_id": str(media_asset_id)})
    return _asset(conn, aid)


def period_designs(conn: Connection, workspace_id: UUID, organisation_id: UUID,
                   award_definition_id: UUID) -> list[dict[str, Any]]:
    """Each of the organisation's design periods with the award's assigned graphic for it (if any).
    Drives the per-period trophy-style editor: a real photograph per era shows an ``image`` flag."""
    periods = design_periods.list_periods(conn, workspace_id, organisation_id)
    out: list[dict[str, Any]] = []
    for p in periods:
        row = conn.execute(
            text("SELECT a.* FROM award_design_assignment ag JOIN trophy_graphic_asset a "
                 "ON a.id = ag.trophy_graphic_asset_id WHERE ag.workspace_id=:w "
                 "AND ag.award_definition_id=:d AND ag.design_period_id=:p"),
            {"w": workspace_id, "d": award_definition_id, "p": p["id"]}).mappings().first()
        asset = _s(dict(row)) if row else None
        out.append({"period": p, "asset": asset,
                    "has_image": bool(asset and asset.get("asset_kind") == "photograph"
                                      and asset.get("media_asset_id"))})
    return out


def remove_assignment(conn: Connection, workspace_id: UUID, actor: str, award_definition_id: UUID,
                      design_period_id: UUID | None) -> None:
    """Remove the award's design assignment for a period (reverts that era to the placeholder)."""
    conn.execute(
        text("DELETE FROM award_design_assignment WHERE workspace_id=:w AND award_definition_id=:d "
             "AND design_period_id IS NOT DISTINCT FROM :p"),
        {"w": workspace_id, "d": award_definition_id, "p": design_period_id})
    audit.write_audit(conn, workspace_id, actor, "awards.design_unassigned", entity="award_definition",
                      entity_id=str(award_definition_id), after={"design_period_id": str(design_period_id) if design_period_id else None})


def _asset(conn: Connection, asset_id: Any) -> dict[str, Any] | None:
    r = conn.execute(text("SELECT * FROM trophy_graphic_asset WHERE id=:id"), {"id": asset_id}).mappings().first()
    return _s(dict(r)) if r else None


def get_asset(conn: Connection, asset_id: Any) -> dict[str, Any] | None:
    """Public accessor for a trophy graphic asset (used to serve its uploaded image)."""
    return _asset(conn, asset_id)


def org_default_asset(conn: Connection, workspace_id: UUID, organisation_id: UUID) -> dict[str, Any] | None:
    """The organisation's chosen default trophy image ("organisation image"), or None. Used by
    ``resolve_design`` and the premiership cabinet as the house fallback when nothing more specific
    applies (never a placeholder — only a real uploaded image is stored here)."""
    r = conn.execute(
        text("SELECT a.* FROM organisation_default_trophy odt JOIN trophy_graphic_asset a "
             "ON a.id = odt.trophy_graphic_asset_id "
             "WHERE odt.workspace_id=:w AND odt.organisation_id=:o"),
        {"w": workspace_id, "o": organisation_id}).mappings().first()
    return _s(dict(r)) if r else None


def set_org_default(conn: Connection, workspace_id: UUID, actor: str, organisation_id: UUID, *,
                    trophy_graphic_asset_id: UUID) -> None:
    """Set the organisation's default trophy image (one per org — replaces any existing choice)."""
    conn.execute(
        text("DELETE FROM organisation_default_trophy WHERE workspace_id=:w AND organisation_id=:o"),
        {"w": workspace_id, "o": organisation_id})
    conn.execute(
        text("INSERT INTO organisation_default_trophy(workspace_id, organisation_id, "
             "trophy_graphic_asset_id, created_by) VALUES (:w,:o,:a,:by)"),
        {"w": workspace_id, "o": organisation_id, "a": trophy_graphic_asset_id, "by": actor})
    audit.write_audit(conn, workspace_id, actor, "awards.org_default_trophy_set", entity="organisation",
                      entity_id=str(organisation_id), after={"asset": str(trophy_graphic_asset_id)})


def clear_org_default(conn: Connection, workspace_id: UUID, actor: str, organisation_id: UUID) -> None:
    conn.execute(
        text("DELETE FROM organisation_default_trophy WHERE workspace_id=:w AND organisation_id=:o"),
        {"w": workspace_id, "o": organisation_id})
    audit.write_audit(conn, workspace_id, actor, "awards.org_default_trophy_cleared", entity="organisation",
                      entity_id=str(organisation_id))


def resolve_design(conn: Connection, workspace_id: UUID, organisation_id: UUID, *,
                   award_definition_id: UUID, category: str | None, presentation: dict[str, Any] | None
                   ) -> dict[str, Any]:
    """Resolve the graphic to show, returning the chosen asset plus the priority level and an
    authenticity label. Unknown presentation year → no period assumption (Master §5)."""
    # 1/2: the presentation's own snapshot graphic.
    if presentation and presentation.get("trophy_graphic_asset_id"):
        a = _asset(conn, presentation["trophy_graphic_asset_id"])
        if a:
            return {"asset": a, "level": "presentation", "authenticity": AUTHENTICITY.get(a["asset_kind"])}
    # Resolve the presentation's design period (if its year is known) for the award's assignment.
    period = None
    if presentation and presentation.get("presentation_year") is not None:
        periods = design_periods.list_periods(conn, workspace_id, organisation_id)
        period = design_periods.period_for_year(periods, presentation["presentation_year"])
    # 3: the award's configured graphic for that period (then any period assignment).
    row = None
    if period:
        row = conn.execute(
            text("SELECT trophy_graphic_asset_id FROM award_design_assignment "
                 "WHERE workspace_id=:w AND award_definition_id=:d AND design_period_id=:p"),
            {"w": workspace_id, "d": award_definition_id, "p": period["id"]}).mappings().first()
    if row is None:
        row = conn.execute(
            text("SELECT trophy_graphic_asset_id FROM award_design_assignment "
                 "WHERE workspace_id=:w AND award_definition_id=:d ORDER BY created_at LIMIT 1"),
            {"w": workspace_id, "d": award_definition_id}).mappings().first()
    if row:
        a = _asset(conn, row["trophy_graphic_asset_id"])
        if a:
            return {"asset": a, "level": "assignment", "authenticity": AUTHENTICITY.get(a["asset_kind"])}
    # 3.5: the organisation's own default trophy image ("organisation image") — a deliberate house
    # default shown for any award with no image of its own, ahead of a recommended-category guess.
    org_default = org_default_asset(conn, workspace_id, organisation_id)
    if org_default:
        return {"asset": org_default, "level": "organisation_default",
                "authenticity": AUTHENTICITY.get(org_default["asset_kind"])}
    # 4: a recommended suitable design for the category.
    if category:
        suitable = list_assets(conn, workspace_id, category=category, organisation_id=organisation_id)
        if suitable:
            a = suitable[0]
            return {"asset": a, "level": "recommended", "authenticity": AUTHENTICITY.get(a["asset_kind"])}
    # 5: generic placeholder.
    return {"asset": None, "level": "placeholder",
            "authenticity": AUTHENTICITY["placeholder_svg"], "svg_key": "cup:gold"}
