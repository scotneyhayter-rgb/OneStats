"""Award winner determination — candidate calculation (Awards Centre Phase 7; Master Part 6/13/14).

Runs a saved report through the EXISTING statistics/report engine (``reports.catalogue.report_rows`` —
never a competing engine) to produce *suggested candidates* for an award. Calculated candidates are
explicitly NOT official winners (Master §6, Part 14): nothing is written until an administrator confirms
a recipient, which creates a canonical ``award_presentation`` carrying a snapshot of how it was
determined. Statistical determination defaults to approved/verified data via the engine's own filters;
this layer never invents data or auto-approves a winner.
"""
from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

from onestats.domain.awards import definitions, presentations
from onestats.reports import catalogue

# Saved-report config keys that the engine takes as keyword arguments (not scope filters). The report
# screen passes these as kwargs to report_rows; the award calc must too, or qualification/ordering is lost.
_REPORT_KWARGS = ("order_by", "min_runs", "min_wickets", "min_eligible", "min_innings",
                  "over_length", "month", "day")


def _report_args(config: dict[str, Any] | None, season_label: str | None,
                 extra_filters: dict[str, Any] | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """Split a saved report's config into (scope filters, engine kwargs) exactly as the report screen does.
    When scoping to a season, set ``season_label`` and drop any saved ``season_id``/``season_year`` so the
    chosen season isn't contradicted by the one baked into the saved report (which returns zero rows)."""
    cfg = dict(config or {})
    kw = {k: cfg.pop(k) for k in _REPORT_KWARGS if cfg.get(k) is not None}
    if season_label:
        cfg["season_label"] = season_label
        cfg.pop("season_id", None)
        cfg.pop("season_year", None)
    if extra_filters:
        cfg.update({k: v for k, v in extra_filters.items() if v is not None})
    return cfg, kw


def _linked_report_id(conn: Connection, definition: dict[str, Any]) -> str | None:
    cur = definitions.current_version(definition.get("versions", []))
    return cur.get("saved_report_id") if cur else None


def _saved_report(conn: Connection, report_id: str) -> dict[str, Any] | None:
    r = conn.execute(text("SELECT report, config FROM saved_report WHERE id=:id"),
                     {"id": report_id}).mappings().first()
    return dict(r) if r else None


def calculate_candidates(conn: Connection, workspace_id: UUID, award_definition_id: UUID, *,
                         saved_report_id: str | None = None, season_label: str | None = None,
                         presentation_year: int | None = None, top: int = 3,
                         extra_filters: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compute suggested candidates for an award from its linked saved report. Read-only — writes
    nothing. Returns ``official: False`` always; candidates are suggestions pending confirmation."""
    d = definitions.get_definition(conn, award_definition_id)
    if d is None:
        raise ValueError("definition_not_found")
    rid = saved_report_id or _linked_report_id(conn, d)
    if not rid:
        return {"award_definition_id": str(award_definition_id), "report": None, "official": False,
                "candidates": [], "message": "No statistical report is linked to this award — link one "
                "or determine the winner manually (Master §14)."}
    sr = _saved_report(conn, rid)
    if sr is None:
        return {"award_definition_id": str(award_definition_id), "report": None, "official": False,
                "candidates": [], "message": "Linked report not found."}
    # Replay the saved report exactly as the report screen does: scope filters vs engine kwargs, and a clean
    # season override (drops any saved season_id that would otherwise contradict the chosen season).
    filters, kw = _report_args(sr.get("config"), season_label, extra_filters)
    filters["workspace_id"] = workspace_id          # the engine scopes every query by this
    season_scoped = catalogue.report_supports_season(sr["report"])
    data = catalogue.report_rows(conn, workspace_id, sr["report"], filters, **kw)
    rows = data.get("rows", [])
    metric = None
    for c in data.get("columns", []):
        if c.get("align") == "right":          # first numeric column = the ranking metric
            metric = c["key"]; break
    candidates = []
    for i, row in enumerate(rows[:top]):
        candidates.append({
            "rank": i + 1,
            "person_id": row.get("person_id") and str(row["person_id"]),
            "name": row.get("player") or row.get("name") or row.get("display_name"),
            "metric": metric,
            "value": row.get(metric) if metric else None,
            "qualified": row.get("qualified", True),
        })
    note = ("Suggested candidates computed from verified data — NOT official winners. An administrator "
            "must confirm a recipient (Master §6/§14).")
    if season_label and not season_scoped:
        note = ("This report is not season-scoped, so the result is NOT limited to this season — link a "
                "season-aware report before confirming a season winner. " + note)
    return {"award_definition_id": str(award_definition_id), "report": sr["report"],
            "report_title": data.get("title"), "metric": metric, "official": False,
            "season_scoped": season_scoped, "candidates": candidates, "season_label": season_label,
            "presentation_year": presentation_year, "note": note}


def confirm_candidate(conn: Connection, workspace_id: UUID, actor: str, award_definition_id: UUID, *,
                      person_id: UUID, saved_report_id: str | None = None, season_label: str | None = None,
                      presentation_year: int | None = None, award_version_id: UUID | None = None,
                      statistical_achievement: str | None = None, citation: str | None = None,
                      verification_status: str = "unverified") -> dict[str, Any]:
    """Confirm a calculated candidate as the official recipient — creates the canonical presentation with
    a snapshot of the determination. Never auto-verified (Master §14 keeps approval a human act)."""
    if verification_status == "verified":
        raise ValueError("cannot_auto_verify")
    d = definitions.get_definition(conn, award_definition_id)
    if d is None:
        raise ValueError("definition_not_found")
    rid = saved_report_id or _linked_report_id(conn, d)
    # Compute the candidate basis (read-only) so the decision can be snapshotted immutably.
    basis = calculate_candidates(conn, workspace_id, award_definition_id, saved_report_id=rid,
                                 season_label=season_label, presentation_year=presentation_year)
    note = json.dumps({"method": "statistical", "saved_report_id": str(rid) if rid else None,
                       "season_label": season_label, "presentation_year": presentation_year})
    pres = presentations.create_presentation(
        conn, workspace_id, actor, organisation_id=UUID(d["organisation_id"]),
        award_definition_id=award_definition_id, award_version_id=award_version_id,
        determination_method="statistical", saved_report_id=rid, season_label=season_label,
        presentation_year=presentation_year,
        date_precision="season" if season_label else ("year" if presentation_year else "unknown"),
        statistical_achievement=statistical_achievement or note, citation=citation,
        verification_status=verification_status, source_system="award_calculation", source_ref=rid,
        recipients=[{"person_id": person_id, "recipient_type": "player"}])
    # Immutable decision snapshot (Master Part 14) — never updated afterwards.
    conn.execute(
        text("INSERT INTO award_decision_snapshot(workspace_id, award_presentation_id, "
             "award_definition_id, award_version_id, saved_report_id, season_label, method, "
             "selected_person_id, candidate_results, created_by) "
             "VALUES (:w,:p,:d,:v,:r,:s,'statistical',:sel,CAST(:c AS jsonb),:by)"),
        {"w": workspace_id, "p": pres["id"], "d": award_definition_id, "v": award_version_id, "r": rid,
         "s": season_label, "sel": person_id, "c": json.dumps(basis.get("candidates", [])), "by": actor})
    return pres


def _seasons_in_range(conn: Connection, workspace_id: UUID, from_label: str | None,
                      to_label: str | None) -> list[str]:
    """Distinct season labels recorded for the workspace, narrowed to the award's effective season range
    when it has one. Season labels (e.g. '1950-51') sort chronologically, so a string compare is correct.
    Only seasons that actually exist are returned — none is invented (Master §13)."""
    rows = conn.execute(
        text("SELECT DISTINCT label FROM season WHERE workspace_id=:w AND label IS NOT NULL "
             "ORDER BY label"), {"w": workspace_id}).mappings().all()
    labels = [r["label"] for r in rows]
    if from_label:
        labels = [x for x in labels if x >= from_label]
    if to_label:
        labels = [x for x in labels if x <= to_label]
    return labels


def _recorded_seasons(conn: Connection, workspace_id: UUID,
                      award_definition_id: UUID) -> dict[str, list[str]]:
    """Season label → names already recorded as winners for this award, so a batch run never silently
    double-records a season that has an existing presentation."""
    rows = conn.execute(
        text("SELECT ap.season_label, p.display_name AS name FROM award_presentation ap "
             "LEFT JOIN award_presentation_recipient r ON r.award_presentation_id = ap.id "
             "LEFT JOIN person p ON p.id = r.person_id "
             "WHERE ap.workspace_id=:w AND ap.award_definition_id=:d AND ap.season_label IS NOT NULL"),
        {"w": workspace_id, "d": award_definition_id}).mappings().all()
    out: dict[str, list[str]] = {}
    for r in rows:
        out.setdefault(r["season_label"], [])
        if r["name"]:
            out[r["season_label"]].append(r["name"])
    return out


def award_seasons(conn: Connection, workspace_id: UUID, award_definition_id: UUID) -> list[str]:
    """Season labels selectable for this award's winner calculation — the workspace's seasons within the
    award's effective range, newest first, so the admin picks a real season rather than typing one."""
    d = definitions.get_definition(conn, award_definition_id)
    if d is None:
        raise ValueError("definition_not_found")
    cur = definitions.current_version(d.get("versions", [])) or {}
    labels = _seasons_in_range(conn, workspace_id, cur.get("effective_from_season"),
                               cur.get("effective_to_season"))
    return list(reversed(labels))


def calculate_all_seasons(conn: Connection, workspace_id: UUID, award_definition_id: UUID, *,
                          saved_report_id: str | None = None, top: int = 3) -> dict[str, Any]:
    """Suggest candidates for EVERY season in the award's effective range, in one pass — so an admin can
    confirm a whole award's history at once. Read-only; writes nothing and marks nothing official. Each
    season already recorded is flagged so a later batch-confirm can skip it (Master §6/§13/§14)."""
    d = definitions.get_definition(conn, award_definition_id)
    if d is None:
        raise ValueError("definition_not_found")
    rid = saved_report_id or _linked_report_id(conn, d)
    if not rid:
        return {"award_definition_id": str(award_definition_id), "report": None, "official": False,
                "seasons": [], "message": "No statistical report is linked to this award — link one or "
                "determine winners manually (Master §14)."}
    sr = _saved_report(conn, rid)
    if sr is None:
        return {"award_definition_id": str(award_definition_id), "report": None, "official": False,
                "seasons": [], "message": "Linked report not found."}
    season_scoped = catalogue.report_supports_season(sr["report"])
    cur = definitions.current_version(d.get("versions", [])) or {}
    labels = _seasons_in_range(conn, workspace_id, cur.get("effective_from_season"),
                               cur.get("effective_to_season"))
    recorded = _recorded_seasons(conn, workspace_id, award_definition_id)
    seasons = []
    metric = None
    for label in labels:
        res = calculate_candidates(conn, workspace_id, award_definition_id, saved_report_id=rid,
                                   season_label=label, extra_filters={"season_label": label}, top=top)
        cands = res.get("candidates", [])
        metric = metric or res.get("metric")
        seasons.append({"season_label": label, "candidates": cands,
                        "top": cands[0] if cands else None,
                        "already_recorded": label in recorded,
                        "recorded_winners": recorded.get(label, [])})
    note = ("Suggested candidates per season computed from verified data — NOT official winners; confirm "
            "each recipient (Master §6/§14).")
    if not season_scoped:
        note = ("This report is not season-scoped, so every season shows the same ranking — link a "
                "season-aware report before confirming by season. " + note)
    return {"award_definition_id": str(award_definition_id), "report": sr["report"],
            "report_title": None, "official": False, "metric": metric, "season_scoped": season_scoped,
            "seasons": seasons, "note": note}


def confirm_candidates_batch(conn: Connection, workspace_id: UUID, actor: str,
                             award_definition_id: UUID, *, selections: list[dict[str, Any]],
                             saved_report_id: str | None = None,
                             skip_recorded: bool = True) -> dict[str, Any]:
    """Confirm several seasons' recipients at once. Each creates a canonical (unverified) presentation
    with its own immutable decision snapshot, exactly as a single confirm does; seasons already recorded
    are skipped by default so a re-run never duplicates. Never auto-verifies (Master §14)."""
    recorded = _recorded_seasons(conn, workspace_id, award_definition_id) if skip_recorded else {}
    created: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    for sel in selections:
        label = sel.get("season_label")
        if skip_recorded and label in recorded:
            skipped.append({"season_label": label, "reason": "already_recorded"})
            continue
        if not sel.get("person_id"):
            skipped.append({"season_label": label, "reason": "no_recipient"})
            continue
        pres = confirm_candidate(
            conn, workspace_id, actor, award_definition_id, person_id=UUID(str(sel["person_id"])),
            saved_report_id=saved_report_id, season_label=label,
            presentation_year=sel.get("presentation_year"),
            award_version_id=UUID(str(sel["award_version_id"])) if sel.get("award_version_id") else None,
            citation=sel.get("citation"))
        created.append({"season_label": label, "presentation_id": pres["id"]})
    return {"award_definition_id": str(award_definition_id), "created": created, "skipped": skipped,
            "created_count": len(created), "skipped_count": len(skipped)}


def get_snapshot(conn: Connection, workspace_id: UUID, presentation_id: UUID) -> dict[str, Any] | None:
    r = conn.execute(
        text("SELECT * FROM award_decision_snapshot WHERE workspace_id=:w AND award_presentation_id=:p"),
        {"w": workspace_id, "p": presentation_id}).mappings().first()
    return {k: (str(v) if isinstance(v, UUID) else v) for k, v in dict(r).items()} if r else None


def check_discrepancy(conn: Connection, workspace_id: UUID, presentation_id: UUID) -> dict[str, Any]:
    """Re-run the recorded report and compare the current top candidate to the snapshot's selected
    recipient. Never changes anything — just surfaces a discrepancy for human review (Master Part 14)."""
    snap = get_snapshot(conn, workspace_id, presentation_id)
    if snap is None:
        return {"has_snapshot": False, "discrepancy": False,
                "note": "No decision snapshot (not a calculated award)."}
    if not snap.get("saved_report_id"):
        return {"has_snapshot": True, "discrepancy": False, "note": "No linked report to re-check."}
    current = calculate_candidates(conn, workspace_id, UUID(snap["award_definition_id"]),
                                   saved_report_id=snap["saved_report_id"],
                                   season_label=snap.get("season_label"))
    cands = current.get("candidates", [])
    if not cands:
        return {"has_snapshot": True, "discrepancy": False,
                "recorded_winner": snap.get("selected_person_id"),
                "note": "Insufficient current data to re-evaluate — no discrepancy asserted."}
    top = cands[0]
    discrepancy = top.get("person_id") not in (None, snap.get("selected_person_id"))
    return {"has_snapshot": True, "discrepancy": discrepancy,
            "recorded_winner": snap.get("selected_person_id"),
            "current_top": {"person_id": top.get("person_id"), "name": top.get("name")},
            "note": ("Current data now ranks a different recipient first — review."
                     if discrepancy else "Current top candidate still matches the recorded winner.")}
