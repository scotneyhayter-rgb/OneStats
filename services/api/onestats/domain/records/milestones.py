"""Career milestones (Phase 13, Stage 13.5/13.14).

Compares a person's engine totals to workspace-configurable thresholds and assigns a state
(achieved-confirmed / achieved-known-minimum / upcoming / indeterminate). Runs and wickets carry a
known-minimum flag from the engine (unknown figures are never treated as zero), so a milestone is only
'confirmed' when the confirmed total meets it. Nothing is invented.
"""
from __future__ import annotations

from itertools import zip_longest
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

from onestats.domain.stats import engine

# RMCC-chosen ladders (configurable per workspace; see 26-milestones-and-achievements.md). Runs, wickets
# and fielding run in regular steps to a high ceiling so a long career always has a next target: runs every
# 1000 (after 100/500) to 100k, wickets every 100 (after 10/50) to 5000, fielding dismissals every 10 to 5000.
_RUNS_THRESHOLDS = [100, 500, *range(1000, 100_001, 1000)]
_WICKET_THRESHOLDS = [10, 50, *range(100, 5_001, 100)]
_FIELDING_THRESHOLDS = list(range(10, 5_001, 10))

DEFAULT_THRESHOLDS: dict[str, list[int]] = {
    "runs": _RUNS_THRESHOLDS,
    "wickets": _WICKET_THRESHOLDS,
    "matches": [50, 100, 200, 300, 400, 500, 600, 700, 800],
    "catches": [25, 50, 100],
    "stumpings": [10, 25, 50],
    "captaincy_matches": [25, 50, 100],
    "captaincy_wins": [25, 50, 100],
    # Combined fielding dismissals (catches + stumpings + run outs) — drives the Upcoming panel's
    # fielding row; the per-discipline "catches"/"stumpings" ladders above stay for the profile card.
    "fielding_dismissals": _FIELDING_THRESHOLDS,
}
# How close a player must be to a milestone to be flagged as "upcoming", per metric (RMCC-chosen): matches
# 10, wickets 10, fielding dismissals 5, and runs 50 — widening to 100 once a player passes 1000 career
# runs (runs accumulate fastest and the high milestones are further apart). A scalar `window` still
# overrides every metric. See ``_default_window`` for the runs banding.
DEFAULT_WINDOWS: dict[str, int] = {"runs": 50, "wickets": 10, "matches": 10,
                                   "catches": 5, "fielding_dismissals": 5}

# Word shown after the figure in the Upcoming panel (e.g. "100 runs"); the combined fielding tally needs
# a friendlier phrase than its internal key.
_UPCOMING_LABELS = {"runs": "runs", "wickets": "wickets", "matches": "matches",
                    "fielding_dismissals": "fielding dismissals"}


def _round_robin(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Reorder already-to_go-sorted rows so the metric categories take turns. Without this the commonest
    category (a club has far more bowlers '1 from 10 wickets' than anything else) crowds runs, matches and
    fielding out of the top of the panel, which only shows the first dozen. Order within each category is
    preserved (most imminent first), so the panel leads with the nearest of each kind."""
    buckets: dict[str, list[dict[str, Any]]] = {}
    for u in rows:
        buckets.setdefault(u["metric"], []).append(u)
    order = [m for m in ("runs", "wickets", "matches", "fielding dismissals") if m in buckets]
    order += [m for m in buckets if m not in order]  # any other metric, stable order
    return [u for cycle in zip_longest(*(buckets[m] for m in order)) for u in cycle if u is not None]


def _default_window(metric: str, total: int) -> int:
    """Per-metric 'upcoming' flagging window, given a player's current confirmed total. Runs use a wider
    window the higher the total: 50 up to 900 runs, 100 from 1000 runs onward (they accrue faster and the
    milestones above 1000 are spaced further apart). Every other metric uses its flat DEFAULT_WINDOWS value."""
    if metric == "runs":
        return 100 if total >= 1000 else 50
    return DEFAULT_WINDOWS.get(metric, 10)

_LABELS = {"runs": "Career runs", "wickets": "Career wickets", "matches": "Matches played",
           "catches": "Catches", "stumpings": "Stumpings", "captaincy_matches": "Matches captained",
           "captaincy_wins": "Wins as captain"}


def _states(total: int, known_min: bool, thresholds: list[int], window: int) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    achieved: list[dict[str, Any]] = []
    nxt: dict[str, Any] | None = None
    for t in sorted(thresholds):
        if total >= t:
            achieved.append({"threshold": t, "state": "achieved_known_minimum" if known_min else "achieved_confirmed"})
            continue
        gap = t - total
        if known_min:
            # a known-minimum total below the threshold cannot be confirmed as not-reached
            achieved.append({"threshold": t, "state": "indeterminate"})
        elif gap <= window:
            achieved.append({"threshold": t, "state": "upcoming", "to_go": gap})
        nxt = {"threshold": t, "to_go": gap, "known_minimum": known_min}
        break
    return achieved, nxt


def person_milestones(conn: Connection, workspace_id: UUID, person_id: UUID, *, window: int | None = None,
                      thresholds: dict[str, list[int]] | None = None,
                      organisation_id: UUID | None = None) -> dict[str, Any]:
    """Career milestones for one person. ``organisation_id`` scopes every figure (runs, wickets,
    matches, catches, stumpings, captaincy) to that club's teams, so a club-scoped profile shows the
    milestones reached for that club alone — never another club's figures."""
    th = thresholds or DEFAULT_THRESHOLDS
    f: dict[str, Any] = {"workspace_id": workspace_id}
    if organisation_id:
        f["organisation_id"] = organisation_id
    bat = engine.person_batting(conn, f, person_id)
    bowl = engine.person_bowling(conn, f, person_id)
    field = engine.person_fielding(conn, f, person_id)
    part = engine.person_participation(conn, f, person_id)
    capt = engine.person_captaincy(conn, f, person_id)

    totals = {
        "runs": (int(bat.get("runs", 0)), bool(bat.get("runs_known_minimum"))),
        "wickets": (int(bowl.get("wickets", 0)), bool(bowl.get("wickets_known_minimum"))),
        "matches": (int(part.get("matches", 0)), False),
        "catches": (int(field.get("catches", 0)), False),
        "stumpings": (int(field.get("stumpings", 0)), False),
        "captaincy_matches": (int(capt.get("captained", 0)), False),
        "captaincy_wins": (int(capt.get("wins", 0)), False),
    }
    out: dict[str, Any] = {"person_id": str(person_id), "metrics": {}}
    for metric, (total, known_min) in totals.items():
        win = window if window is not None else _default_window(metric, total)
        achieved, nxt = _states(total, known_min, th.get(metric, []), win)
        out["metrics"][metric] = {"label": _LABELS[metric], "total": total, "known_minimum": known_min,
                                  "milestones": achieved, "next": nxt}
    return out


def upcoming_for_workspace(conn: Connection, workspace_id: UUID, *, window: int | None = None,
                           thresholds: dict[str, list[int]] | None = None, limit: int = 50,
                           organisation_id: UUID | None = None) -> list[dict[str, Any]]:
    """Players approaching their next runs / wickets / matches / fielding-dismissals milestone — from
    confirmed totals only (a known-minimum total never drives a misleading prediction). Fielding dismissals
    combine catches + stumpings + run outs. Each metric has its own flagging window (matches 10, wickets 10,
    fielding 5, runs 50 — widening to 100 past 1000 career runs); a scalar ``window`` overrides all of them.
    Each row names the player so the list is actionable; ``organisation_id`` restricts to one club's players."""
    th = thresholds or DEFAULT_THRESHOLDS
    f: dict[str, Any] = {"workspace_id": workspace_id}
    if organisation_id:
        f["organisation_id"] = organisation_id
    names = {str(r["id"]): r["display_name"] for r in conn.execute(
        text("SELECT id, display_name FROM person WHERE workspace_id = :w"), {"w": workspace_id}).mappings()}
    out: list[dict[str, Any]] = []
    bat = {r["subject_id"]: r for r in engine.batting_leaders(conn, f, limit=1000)}
    bowl = {r["subject_id"]: r for r in engine.bowling_leaders(conn, f, limit=1000)}
    part = {r["subject_id"]: r for r in engine.participation_leaders(conn, f, limit=1000)}
    field = {r["subject_id"]: r for r in engine.fielding_leaders(conn, f, limit=1000)}

    def _flag(metric: str, pid: str, total: int) -> None:
        win = window if window is not None else _default_window(metric, total)
        for t in sorted(th.get(metric, [])):
            if total < t:
                if t - total <= win:
                    out.append({"person_id": pid, "player": names.get(str(pid), "Unknown"),
                                "metric": _UPCOMING_LABELS.get(metric, metric), "threshold": t,
                                "current": total, "to_go": t - total})
                break

    for metric, source, total_key, km_key in (("runs", bat, "runs", "runs_known_minimum"),
                                              ("wickets", bowl, "wickets", "wickets_known_minimum"),
                                              ("matches", part, "matches", None)):
        for pid, r in source.items():
            if km_key and r.get(km_key):
                continue  # don't predict from incomplete totals
            _flag(metric, pid, int(r.get(total_key, 0)))
    # Combined fielding dismissals = catches + stumpings + run outs (confirmed counts only).
    for pid, r in field.items():
        _flag("fielding_dismissals", pid,
              int(r.get("catches", 0)) + int(r.get("stumpings", 0)) + int(r.get("run_outs", 0)))
    out.sort(key=lambda x: x["to_go"])   # most imminent first within each metric
    return _round_robin(out)[:limit]     # then interleave so every category shows in the panel
