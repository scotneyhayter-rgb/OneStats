"""International player RATINGS — context-adjusted, qualification-gated, 0–1000 (International workspace).

An ICC-style merit rating, distinct from the domestic absolute index (:mod:`onestats.domain.stats.rankings`):

  * Every **performance** (one player's batting, and separately bowling, in one match) is scored as a
    CONTEXT-ADJUSTED number — weighted by opposition strength, match conditions ("pitch"), and the match
    result, then era-normalised by format. The per-performance maths lives in PURE functions below so it
    is unit-testable without a database.
  * A player's rating for ANY window (career, or a chosen season / date range / opponent) is simply the
    **qualification-gated MEAN of their in-window performance scores**, scaled to a 0–1000 display range.
    Windowing is therefore *just averaging the performances in range* — the board query reuses the exact
    same filter machinery (:func:`onestats.domain.stats.engine._where`) as every other report, so season/
    date/team/opposition windows behave identically everywhere.
  * **Recency decay is OFF by default** — this is a true-quality evaluation in which every qualifying
    performance counts equally. A CONFIG toggle (``RECENCY_ENABLED``) switches to an ICC-ladder-style
    "current form" view that weights recent performances more.
  * **Qualification floors** per format keep small samples off the top of the board: below the floor a
    player is marked *provisional* and damped, exactly like the domestic index.
  * **Allrounder = batting × bowling / 1000**, consistent with the domestic "Batting × Bowling" choice.

Honesty (unchanged from the rest of OneStats): only APPROVED, statistics-eligible scorecards feed the
ledger, so ratings reflect only verified matches and are legitimately sparse until the international
drafts are verified. Opposition/pitch factors fall back to neutral where inputs are missing, and that
is recorded as reduced ``confidence`` on the performance row — never faked. Nothing here is auto-counted
into any other statistic; the boards are a view.

The DISPLAY scale is a single tunable constant per (format, discipline) — Scotney may later calibrate it
to a CSW rating range; that is a one-line change in ``SCALE`` below.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

from onestats.domain import audit
from onestats.domain.stats.engine import _where

FORMATS = ("test", "odi", "t20i")
DISCIPLINES = ("batting", "bowling", "allrounder")

# ======================================================================================
# CONFIG — every tunable in one place. Change here only; the maths never hard-codes a number.
# ======================================================================================


@dataclass(frozen=True)
class Config:
    # Per-format reference points the context factors are measured against (neutral = a factor of 1.0).
    #   runs_per_wkt : the match aggregate runs-per-wicket a "normal" pitch produces in the format.
    #   bat_avg/bowl_avg : the batting/bowling average a "normal" international side posts — the baseline
    #                      the opposition-strength proxies are normalised to.
    #   run_rate : a normal team run-rate (for the economy term).
    BASELINE: dict[str, dict[str, float]] = field(default_factory=lambda: {
        "test": {"runs_per_wkt": 30.0, "bat_avg": 32.0, "bowl_avg": 30.0, "run_rate": 3.2},
        "odi":  {"runs_per_wkt": 30.0, "bat_avg": 33.0, "bowl_avg": 30.0, "run_rate": 5.2},
        "t20i": {"runs_per_wkt": 22.0, "bat_avg": 25.0, "bowl_avg": 25.0, "run_rate": 8.0},
    })

    # Context-factor exponents. 0 ⇒ ignore that factor entirely; 1 ⇒ linear; 0.5 ⇒ a damped (sqrt) effect
    # so one extreme match cannot dominate. These are the main "how ICC-like" dials.
    OPP_EXP: float = 0.5        # opposition strength (attack faced / batting dismissed)
    PITCH_EXP: float = 0.5      # match conditions
    NOT_OUT_BONUS: float = 0.33  # a not-out innings is credited this fraction extra (runs under-state it)
    WIN_BONUS: float = 0.10     # +10% for a performance in a won match (impact/result)
    BASE_PER_WICKET: float = 20.0   # bowling: points per wicket before factors
    CONTAIN_WEIGHT: float = 1.0     # bowling: points per over of beating (or conceding vs) the match run-rate

    # Opposition-strength proxy is clamped so a weak/strong side cannot produce an absurd multiplier.
    OPP_CLAMP: tuple[float, float] = (0.6, 1.6)

    # Normalisation → display. rating = SCALE[fmt][discipline] * mean(perf), soft-capped at CEILING.
    # SCALE is the one-line calibration dial (e.g. to match a CSW range); defaults are sensible starters
    # chosen so a strong international lands in the high-700s and an all-time great approaches the
    # ceiling, without anyone actually reaching 1000.
    CEILING: float = 1000.0
    SCALE: dict[str, dict[str, float]] = field(default_factory=lambda: {
        "test": {"batting": 15.5, "bowling": 2.4},
        "odi":  {"batting": 17.0, "bowling": 2.4},
        "t20i": {"batting": 22.0, "bowling": 2.6},
    })

    # Qualification floors (minimum in-window performances) per format, per discipline. Below the floor a
    # rating is provisional and damped by (count / floor).
    QUALIFY: dict[str, dict[str, int]] = field(default_factory=lambda: {
        "test": {"batting": 20, "bowling": 20},
        "odi":  {"batting": 25, "bowling": 25},
        "t20i": {"batting": 20, "bowling": 20},
    })

    # Recency decay — OFF by default (merit evaluation: every qualifying performance equal). When ON, a
    # performance N matches before the newest in the window is weighted 0.5 ** (N / HALF_LIFE).
    RECENCY_ENABLED: bool = False
    HALF_LIFE: dict[str, float] = field(default_factory=lambda: {"test": 30.0, "odi": 40.0, "t20i": 30.0})

    # Allrounder combines the two discipline ratings (consistent with domestic Batting × Bowling).
    ALLROUNDER_DIVISOR: float = 1000.0


CONFIG = Config()

# ======================================================================================
# PURE performance scoring (no DB) — unit-testable in isolation.
# ======================================================================================


def _clamp(x: float, lo: float, hi: float) -> float:
    return lo if x < lo else (min(x, hi))


def opposition_bowling_strength(team_bowl_avg: float | None, fmt: str, cfg: Config = CONFIG) -> float:
    """How strong the OPPOSITION attack is, as a multiplier around 1.0 (a lower bowling average ⇒ a
    stronger attack ⇒ > 1.0). ``None`` (unknown) ⇒ neutral 1.0. Clamped so extremes cannot dominate."""
    if not team_bowl_avg or team_bowl_avg <= 0:
        return 1.0
    return _clamp(cfg.BASELINE[fmt]["bowl_avg"] / team_bowl_avg, *cfg.OPP_CLAMP)


def opposition_batting_strength(team_bat_avg: float | None, fmt: str, cfg: Config = CONFIG) -> float:
    """How strong the OPPOSITION batting is, as a multiplier around 1.0 (a higher batting average ⇒ a
    stronger line-up ⇒ > 1.0). ``None`` ⇒ neutral 1.0. Clamped."""
    if not team_bat_avg or team_bat_avg <= 0:
        return 1.0
    return _clamp(team_bat_avg / cfg.BASELINE[fmt]["bat_avg"], *cfg.OPP_CLAMP)


def batting_performance(*, runs: float, innings: int, not_outs: int, opp_bowl_strength: float,
                        match_runs_per_wkt: float | None, won: bool, fmt: str,
                        cfg: Config = CONFIG) -> float:
    """Context-adjusted score for one batting performance (a player's batting in one match).

    ``match_runs_per_wkt`` is the WHOLE match's runs-per-wicket (a low value = a bowler-friendly pitch, so
    runs are worth more). ``opp_bowl_strength`` is :func:`opposition_bowling_strength`. Unknown pitch ⇒
    neutral. Never negative."""
    if runs < 0:
        runs = 0.0
    no_fraction = (not_outs / innings) if innings else 0.0
    base = runs * (1.0 + cfg.NOT_OUT_BONUS * no_fraction)
    opp_factor = opp_bowl_strength ** cfg.OPP_EXP
    if match_runs_per_wkt and match_runs_per_wkt > 0:
        pitch_factor = (cfg.BASELINE[fmt]["runs_per_wkt"] / match_runs_per_wkt) ** cfg.PITCH_EXP
    else:
        pitch_factor = 1.0
    result_factor = 1.0 + (cfg.WIN_BONUS if won else 0.0)
    return max(0.0, base * opp_factor * pitch_factor * result_factor)


def bowling_performance(*, wickets: float, overs: float, runs_conceded: float, opp_bat_strength: float,
                        match_runs_per_wkt: float | None, match_run_rate: float | None, won: bool,
                        fmt: str, cfg: Config = CONFIG) -> float:
    """Context-adjusted score for one bowling performance (a player's bowling in one match).

    Wickets dominate (``BASE_PER_WICKET``); a containment term credits beating the match run-rate (and
    debits being expensive). ``opp_bat_strength`` rewards dismissing a strong line-up; a high-scoring
    pitch (``match_runs_per_wkt`` above baseline) makes wickets worth more. Never negative."""
    wickets = max(0.0, wickets)
    overs = max(0.0, overs)
    bowler_rr = (runs_conceded / overs) if overs > 0 else None
    contain = 0.0
    if overs > 0 and match_run_rate is not None and bowler_rr is not None:
        contain = cfg.CONTAIN_WEIGHT * overs * (match_run_rate - bowler_rr)
    base = cfg.BASE_PER_WICKET * wickets + contain
    quality = opp_bat_strength ** cfg.OPP_EXP
    if match_runs_per_wkt and match_runs_per_wkt > 0:
        pitch_factor = (match_runs_per_wkt / cfg.BASELINE[fmt]["runs_per_wkt"]) ** cfg.PITCH_EXP
    else:
        pitch_factor = 1.0
    result_factor = 1.0 + (cfg.WIN_BONUS if won else 0.0)
    return max(0.0, base * quality * pitch_factor * result_factor)


def aggregate_rating(perfs: list[float], *, fmt: str, discipline: str, cfg: Config = CONFIG,
                     ages: list[float] | None = None) -> dict[str, Any]:
    """Turn a player's in-window performance scores into a 0–1000 rating: a qualification-gated MEAN,
    scaled and soft-capped. ``ages`` (performances-ago, newest = 0) are used only when recency decay is
    enabled. Returns the rating, the raw mean, the sample size and whether it is provisional."""
    n = len(perfs)
    if n == 0:
        return {"rating": 0, "mean_perf": 0.0, "performances": 0, "provisional": True, "qualified": False}
    if cfg.RECENCY_ENABLED and ages is not None and len(ages) == n:
        half = cfg.HALF_LIFE[fmt]
        weights = [0.5 ** (a / half) for a in ages]
        wsum = sum(weights) or 1.0
        mean_perf = sum(w * p for w, p in zip(weights, perfs)) / wsum
    else:
        mean_perf = sum(perfs) / n
    scale = cfg.SCALE[fmt][discipline]
    floor = cfg.QUALIFY[fmt][discipline]
    damping = min(1.0, n / floor) if floor > 0 else 1.0
    rating = min(cfg.CEILING, scale * mean_perf * damping)
    return {"rating": round(rating), "mean_perf": round(mean_perf, 3), "performances": n,
            "provisional": n < floor, "qualified": n >= floor}


def combine_allrounder(bat_rating: float, bowl_rating: float, cfg: Config = CONFIG) -> int:
    """Allrounder rating = batting × bowling / divisor (consistent with the domestic index). Zero in
    either discipline ⇒ zero, so a pure specialist never tops the all-rounder board."""
    return round(bat_rating * bowl_rating / cfg.ALLROUNDER_DIVISOR)


# ======================================================================================
# DB layer — recompute the per-performance snapshot from the approved ledger, then serve boards.
# ======================================================================================

_BAT_CAL = "player_batting"
_BOWL_CAL = "player_bowling"
_TEAM_CAL = "team_result"


def _team_strengths(conn: Connection, workspace_id: UUID, fmt: str) -> dict[str, dict[str, float]]:
    """Each team's batting & bowling average in this format, from the approved ledger — the non-circular
    opposition-strength proxy. Missing/undefined averages are simply absent (⇒ neutral at scoring time)."""
    out: dict[str, dict[str, float]] = {}
    for r in conn.execute(
        text("SELECT c.team_id AS tid, sum((c.metrics->>'runs')::numeric) AS runs, "
             "sum((c.metrics->>'dismissed')::numeric) AS outs "
             "FROM match_stat_contribution c JOIN match m ON m.id = c.match_id "
             "WHERE c.calculator = :cal AND c.workspace_id = :w AND m.format = :f AND c.team_id IS NOT NULL "
             "GROUP BY c.team_id"),
        {"cal": _BAT_CAL, "w": workspace_id, "f": fmt},
    ).mappings().all():
        if r["outs"] and float(r["outs"]) > 0:
            out.setdefault(str(r["tid"]), {})["bat_avg"] = float(r["runs"] or 0) / float(r["outs"])
    for r in conn.execute(
        text("SELECT c.team_id AS tid, sum((c.metrics->>'runs')::numeric) AS runs, "
             "sum((c.metrics->>'wickets')::numeric) AS wkts "
             "FROM match_stat_contribution c JOIN match m ON m.id = c.match_id "
             "WHERE c.calculator = :cal AND c.workspace_id = :w AND m.format = :f AND c.team_id IS NOT NULL "
             "GROUP BY c.team_id"),
        {"cal": _BOWL_CAL, "w": workspace_id, "f": fmt},
    ).mappings().all():
        if r["wkts"] and float(r["wkts"]) > 0:
            out.setdefault(str(r["tid"]), {})["bowl_avg"] = float(r["runs"] or 0) / float(r["wkts"])
    return out


def _match_context(conn: Connection, workspace_id: UUID, fmt: str) -> dict[str, dict[str, Any]]:
    """Per-match aggregate context for the format: runs-per-wicket and run-rate (for the pitch/economy
    factors), and each side's result (for the win bonus). Built entirely from the ledger."""
    ctx: dict[str, dict[str, Any]] = {}
    for r in conn.execute(
        text("SELECT c.match_id AS mid, sum((c.metrics->>'runs')::numeric) AS runs, "
             "sum((c.metrics->>'dismissed')::numeric) AS wkts "
             "FROM match_stat_contribution c JOIN match m ON m.id = c.match_id "
             "WHERE c.calculator = :cal AND c.workspace_id = :w AND m.format = :f GROUP BY c.match_id"),
        {"cal": _BAT_CAL, "w": workspace_id, "f": fmt},
    ).mappings().all():
        runs, wkts = float(r["runs"] or 0), float(r["wkts"] or 0)
        ctx[str(r["mid"])] = {"runs": runs, "wickets": wkts,
                              "runs_per_wkt": (runs / wkts) if wkts > 0 else None,
                              "overs": 0.0, "run_rate": None, "results": {}}
    for r in conn.execute(
        text("SELECT c.match_id AS mid, sum((c.metrics->>'overs')::numeric) AS overs "
             "FROM match_stat_contribution c JOIN match m ON m.id = c.match_id "
             "WHERE c.calculator = :cal AND c.workspace_id = :w AND m.format = :f GROUP BY c.match_id"),
        {"cal": _BOWL_CAL, "w": workspace_id, "f": fmt},
    ).mappings().all():
        if str(r["mid"]) in ctx:
            ctx[str(r["mid"])]["overs"] = float(r["overs"] or 0)
    for d in ctx.values():
        d["run_rate"] = (d["runs"] / d["overs"]) if d["overs"] > 0 else None
    for r in conn.execute(
        text("SELECT c.match_id AS mid, c.team_id AS tid, c.metrics->>'result' AS result "
             "FROM match_stat_contribution c JOIN match m ON m.id = c.match_id "
             "WHERE c.calculator = :cal AND c.workspace_id = :w AND m.format = :f"),
        {"cal": _TEAM_CAL, "w": workspace_id, "f": fmt},
    ).mappings().all():
        if str(r["mid"]) in ctx:
            ctx[str(r["mid"])]["results"][str(r["tid"])] = r["result"]
    return ctx


def _opponent(results: dict[str, str], own_team: str | None) -> str | None:
    if own_team is None:
        return None
    for tid in results:
        if tid != own_team:
            return tid
    return None


def recompute(conn: Connection, workspace_id: UUID, actor: str, *, cfg: Config = CONFIG) -> dict[str, Any]:
    """Rebuild the per-performance rating snapshot for a workspace from the APPROVED ledger. Idempotent:
    existing rows are replaced. Opposition strength is a per-team proxy from the same approved data (no
    per-player iteration), so this is a single pass per format. Returns per-format row counts."""
    conn.execute(text("DELETE FROM intl_rating_performance WHERE workspace_id = :w"), {"w": workspace_id})
    written = {fmt: 0 for fmt in FORMATS}
    for fmt in FORMATS:
        strengths = _team_strengths(conn, workspace_id, fmt)
        ctx = _match_context(conn, workspace_id, fmt)
        if not ctx:
            continue
        for r in conn.execute(
            text("SELECT c.match_id AS mid, c.subject_id AS pid, c.team_id AS tid, c.season_id AS se, "
                 "c.grade_id AS gr, c.competition_id AS co, c.metrics AS met, m.match_date AS md "
                 "FROM match_stat_contribution c JOIN match m ON m.id = c.match_id "
                 "WHERE c.calculator = :cal AND c.workspace_id = :w AND m.format = :f"),
            {"cal": _BAT_CAL, "w": workspace_id, "f": fmt},
        ).mappings().all():
            met = r["met"] or {}
            mc = ctx.get(str(r["mid"]))
            if mc is None:
                continue
            own = str(r["tid"]) if r["tid"] else None
            opp = _opponent(mc["results"], own)
            opp_avg = (strengths.get(opp) or {}).get("bowl_avg") if opp else None
            perf = batting_performance(
                runs=float(met.get("runs") or 0), innings=int(met.get("innings") or 0),
                not_outs=int(met.get("not_out") or 0),
                opp_bowl_strength=opposition_bowling_strength(opp_avg, fmt, cfg),
                match_runs_per_wkt=mc["runs_per_wkt"], won=(mc["results"].get(own) == "win"),
                fmt=fmt, cfg=cfg)
            conf = 1.0 if (opp_avg is not None and mc["runs_per_wkt"] is not None) else 0.5
            _insert_perf(conn, workspace_id, r, fmt, "batting", perf, conf, opp,
                         {"opp_bowl_strength": round(opposition_bowling_strength(opp_avg, fmt, cfg), 3),
                          "runs_per_wkt": mc["runs_per_wkt"]})
            written[fmt] += 1
        for r in conn.execute(
            text("SELECT c.match_id AS mid, c.subject_id AS pid, c.team_id AS tid, c.season_id AS se, "
                 "c.grade_id AS gr, c.competition_id AS co, c.metrics AS met, m.match_date AS md "
                 "FROM match_stat_contribution c JOIN match m ON m.id = c.match_id "
                 "WHERE c.calculator = :cal AND c.workspace_id = :w AND m.format = :f"),
            {"cal": _BOWL_CAL, "w": workspace_id, "f": fmt},
        ).mappings().all():
            met = r["met"] or {}
            mc = ctx.get(str(r["mid"]))
            if mc is None:
                continue
            own = str(r["tid"]) if r["tid"] else None
            opp = _opponent(mc["results"], own)
            opp_avg = (strengths.get(opp) or {}).get("bat_avg") if opp else None
            perf = bowling_performance(
                wickets=float(met.get("wickets") or 0), overs=float(met.get("overs") or 0),
                runs_conceded=float(met.get("runs") or 0),
                opp_bat_strength=opposition_batting_strength(opp_avg, fmt, cfg),
                match_runs_per_wkt=mc["runs_per_wkt"], match_run_rate=mc["run_rate"],
                won=(mc["results"].get(own) == "win"), fmt=fmt, cfg=cfg)
            conf = 1.0 if (opp_avg is not None and mc["run_rate"] is not None) else 0.5
            _insert_perf(conn, workspace_id, r, fmt, "bowling", perf, conf, opp,
                         {"opp_bat_strength": round(opposition_batting_strength(opp_avg, fmt, cfg), 3),
                          "run_rate": mc["run_rate"]})
            written[fmt] += 1
    audit.write_audit(conn, workspace_id, actor, "intl.ratings.recompute", entity="workspace",
                      entity_id=str(workspace_id), after={"rows": written})
    return {"written": written, "total": sum(written.values())}


def _insert_perf(conn: Connection, workspace_id: UUID, r: Any, fmt: str, discipline: str,
                 perf: float, confidence: float, opp: str | None, components: dict[str, Any]) -> None:
    conn.execute(
        text("INSERT INTO intl_rating_performance(workspace_id, match_id, person_id, team_id, "
             "opposition_team_id, season_id, grade_id, competition_id, format, discipline, "
             "match_date, perf_score, confidence, components) "
             "VALUES (:w, :mid, :pid, :tid, :opp, :se, :gr, :co, :f, :disc, :md, :perf, :conf, "
             "CAST(:comp AS jsonb))"),
        {"w": workspace_id, "mid": r["mid"], "pid": r["pid"], "tid": r["tid"], "opp": opp,
         "se": r["se"], "gr": r["gr"], "co": r["co"], "f": fmt, "disc": discipline, "md": r["md"],
         "perf": perf, "conf": confidence, "comp": json.dumps(components, default=str)},
    )


def maybe_recompute(conn: Connection, workspace_id: UUID, actor: str) -> dict[str, Any] | None:
    """Recompute ratings only for an INTERNATIONAL workspace — the hook the recalc backfill calls after
    rebuilding the ledger. A club workspace is a no-op (ratings are an international feature)."""
    wtype = conn.execute(text("SELECT type FROM workspace WHERE id = :w"),
                         {"w": workspace_id}).scalar_one_or_none()
    if wtype != "international":
        return None
    return recompute(conn, workspace_id, actor)


# --- boards (windowed, qualification-gated means over the snapshot) -------------------------------

def _discipline_board(conn: Connection, filters: dict[str, Any], discipline: str, *,
                      cfg: Config = CONFIG, limit: int = 100) -> list[dict[str, Any]]:
    fmt = filters.get("format")
    if fmt not in FORMATS:
        raise ValueError("format_required")      # a rating board is always for one format
    where, params = _where(filters)              # reuses every report's season/date/team/opposition window
    params["disc"] = discipline
    rows: list[dict[str, Any]] = []
    if cfg.RECENCY_ENABLED:
        # need per-row (perf, date) to weight; fetch rows and aggregate in Python
        sql = (f"SELECT c.person_id AS subject_id, c.perf_score AS perf, c.match_date AS md "
               f"FROM intl_rating_performance c JOIN match m ON m.id = c.match_id "
               f"WHERE c.discipline = :disc AND {where}")
        by_player: dict[str, list[tuple[float, Any]]] = {}
        for r in conn.execute(text(sql), params).mappings():
            by_player.setdefault(str(r["subject_id"]), []).append((float(r["perf"]), r["md"]))
        for sid, items in by_player.items():
            items.sort(key=lambda it: (it[1] is not None, it[1]), reverse=True)  # newest first
            perfs = [p for p, _ in items]
            ages = [float(i) for i in range(len(items))]
            agg = aggregate_rating(perfs, fmt=fmt, discipline=discipline, cfg=cfg, ages=ages)
            rows.append({"subject_id": sid, **agg})
    else:
        sql = (f"SELECT c.person_id AS subject_id, avg(c.perf_score) AS mean_perf, count(*) AS n "
               f"FROM intl_rating_performance c JOIN match m ON m.id = c.match_id "
               f"WHERE c.discipline = :disc AND {where} GROUP BY c.person_id")
        floor = cfg.QUALIFY[fmt][discipline]
        scale = cfg.SCALE[fmt][discipline]
        for r in conn.execute(text(sql), params).mappings():
            n = int(r["n"])
            mean_perf = float(r["mean_perf"] or 0.0)
            damping = min(1.0, n / floor) if floor > 0 else 1.0
            rating = min(cfg.CEILING, scale * mean_perf * damping)
            rows.append({"subject_id": str(r["subject_id"]), "rating": round(rating),
                         "mean_perf": round(mean_perf, 3), "performances": n,
                         "provisional": n < floor, "qualified": n >= floor})
    return _order(rows)[:limit]


def _order(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Qualified first (rating desc), then provisional (rating desc) with rank=None + a status note."""
    qualified = sorted((r for r in rows if r.get("qualified")), key=lambda r: -r["rating"])
    provisional = sorted((r for r in rows if not r.get("qualified")), key=lambda r: -r["rating"])
    for r in provisional:
        r["rank"] = None
        r["status"] = "provisional — below qualification"
    for r in qualified:
        r["status"] = ""
    return qualified + provisional


def board(conn: Connection, filters: dict[str, Any], *, discipline: str = "batting",
          cfg: Config = CONFIG, limit: int = 100) -> list[dict[str, Any]]:
    """A rating board for one format (``filters['format']``) and discipline over the selected window.

    ``batting`` / ``bowling`` average their per-performance scores (qualification-gated). ``allrounder``
    multiplies a player's batting and bowling ratings over the SAME window (÷1000), so it reflects both
    disciplines in that window, and a player missing either is excluded."""
    if discipline not in DISCIPLINES:
        raise ValueError("invalid_discipline")
    if discipline in ("batting", "bowling"):
        return _discipline_board(conn, filters, discipline, cfg=cfg, limit=limit)
    bat = {r["subject_id"]: r for r in _discipline_board(conn, filters, "batting", cfg=cfg, limit=1_000_000)}
    bowl = {r["subject_id"]: r for r in _discipline_board(conn, filters, "bowling", cfg=cfg, limit=1_000_000)}
    rows: list[dict[str, Any]] = []
    for sid in bat.keys() & bowl.keys():
        b, w = bat[sid], bowl[sid]
        rows.append({"subject_id": sid, "rating": combine_allrounder(b["rating"], w["rating"], cfg),
                     "batting_rating": b["rating"], "bowling_rating": w["rating"],
                     "performances": min(b["performances"], w["performances"]),
                     "qualified": b["qualified"] and w["qualified"]})
    return _order(rows)[:limit]
