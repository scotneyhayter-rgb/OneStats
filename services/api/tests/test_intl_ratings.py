"""International player ratings — pure scoring maths (no DB) + DB-backed recompute/boards (rolled back).

The pure tests pin the context-adjustment behaviour exactly: opposition/pitch/result factors, the
not-out bonus, the qualification-gated mean, damping below the floor, the 0–1000 ceiling, recency
weighting when toggled on, and the allrounder product. The DB tests build approved matches through the
real pipeline (like the intl-stats tests), recompute the snapshot, and check the boards + windowing.
"""
from __future__ import annotations

import datetime as dt

import pytest

from onestats.domain.intl import ratings as R

# ======================================================================================
# PURE scoring maths — no database.
# ======================================================================================


def test_opposition_strength_direction_and_clamp():
    # a miserly attack (low bowling average) is a STRONGER opposition -> factor > 1
    assert R.opposition_bowling_strength(20.0, "test") > 1.0
    # a weak attack (high average) -> factor < 1
    assert R.opposition_bowling_strength(50.0, "test") < 1.0
    # unknown -> neutral
    assert R.opposition_bowling_strength(None, "test") == 1.0
    # clamped both ends
    assert R.opposition_bowling_strength(1.0, "test") == R.CONFIG.OPP_CLAMP[1]
    assert R.opposition_bowling_strength(10_000.0, "test") == R.CONFIG.OPP_CLAMP[0]
    # batting strength is the mirror: a high batting average -> stronger line-up -> > 1
    assert R.opposition_batting_strength(50.0, "test") > 1.0
    assert R.opposition_batting_strength(10.0, "test") < 1.0
    assert R.opposition_batting_strength(None, "odi") == 1.0


def test_batting_performance_neutral_equals_runs():
    # neutral context (average attack, baseline pitch, a loss) leaves the score equal to the runs
    base = R.CONFIG.BASELINE["test"]["runs_per_wkt"]
    perf = R.batting_performance(runs=50, innings=1, not_outs=0, opp_bowl_strength=1.0,
                                 match_runs_per_wkt=base, won=False, fmt="test")
    assert perf == pytest.approx(50.0)


def test_batting_performance_factors_push_the_right_way():
    base = R.CONFIG.BASELINE["test"]["runs_per_wkt"]
    neutral = R.batting_performance(runs=50, innings=1, not_outs=0, opp_bowl_strength=1.0,
                                    match_runs_per_wkt=base, won=False, fmt="test")
    # a win adds the result bonus
    won = R.batting_performance(runs=50, innings=1, not_outs=0, opp_bowl_strength=1.0,
                                match_runs_per_wkt=base, won=True, fmt="test")
    assert won == pytest.approx(neutral * (1 + R.CONFIG.WIN_BONUS))
    # a bowler-friendly pitch (low runs-per-wicket) makes runs worth more
    tough = R.batting_performance(runs=50, innings=1, not_outs=0, opp_bowl_strength=1.0,
                                  match_runs_per_wkt=base / 2, won=False, fmt="test")
    assert tough > neutral
    # a stronger attack makes runs worth more
    strong = R.batting_performance(runs=50, innings=1, not_outs=0, opp_bowl_strength=1.4,
                                   match_runs_per_wkt=base, won=False, fmt="test")
    assert strong > neutral
    # a not-out innings is credited extra
    no = R.batting_performance(runs=50, innings=1, not_outs=1, opp_bowl_strength=1.0,
                               match_runs_per_wkt=base, won=False, fmt="test")
    assert no == pytest.approx(50.0 * (1 + R.CONFIG.NOT_OUT_BONUS))
    # zero runs -> zero
    assert R.batting_performance(runs=0, innings=1, not_outs=0, opp_bowl_strength=1.4,
                                 match_runs_per_wkt=base, won=True, fmt="test") == 0.0


def test_bowling_performance_wickets_containment_pitch():
    base = R.CONFIG.BASELINE["test"]["runs_per_wkt"]
    rr = R.CONFIG.BASELINE["test"]["run_rate"]
    # 5 wickets at the match run-rate, neutral pitch/opp, a loss -> exactly BASE_PER_WICKET*5
    neutral = R.bowling_performance(wickets=5, overs=20, runs_conceded=20 * rr, opp_bat_strength=1.0,
                                    match_runs_per_wkt=base, match_run_rate=rr, won=False, fmt="test")
    assert neutral == pytest.approx(R.CONFIG.BASE_PER_WICKET * 5)
    # beating the run-rate (economical) adds; being expensive subtracts
    economical = R.bowling_performance(wickets=5, overs=20, runs_conceded=20 * (rr - 1), opp_bat_strength=1.0,
                                       match_runs_per_wkt=base, match_run_rate=rr, won=False, fmt="test")
    assert economical > neutral
    expensive = R.bowling_performance(wickets=5, overs=20, runs_conceded=20 * (rr + 2), opp_bat_strength=1.0,
                                      match_runs_per_wkt=base, match_run_rate=rr, won=False, fmt="test")
    assert expensive < neutral
    # a high-scoring pitch makes the wickets worth MORE (inverse of batting)
    flat = R.bowling_performance(wickets=5, overs=20, runs_conceded=20 * rr, opp_bat_strength=1.0,
                                 match_runs_per_wkt=base * 2, match_run_rate=rr, won=False, fmt="test")
    assert flat > neutral
    # dismissing a stronger line-up is worth more
    strong = R.bowling_performance(wickets=5, overs=20, runs_conceded=20 * rr, opp_bat_strength=1.4,
                                   match_runs_per_wkt=base, match_run_rate=rr, won=False, fmt="test")
    assert strong > neutral
    # never negative, even when badly collared with no wickets
    assert R.bowling_performance(wickets=0, overs=10, runs_conceded=200, opp_bat_strength=1.4,
                                 match_runs_per_wkt=base, match_run_rate=rr, won=False, fmt="test") >= 0.0


def test_aggregate_is_a_gated_mean_with_ceiling():
    # plain mean of the performances, scaled; qualified at/above the floor
    cfg = R.Config(QUALIFY={"test": {"batting": 3, "bowling": 3}, "odi": {"batting": 3, "bowling": 3},
                            "t20i": {"batting": 3, "bowling": 3}})
    agg = R.aggregate_rating([40, 50, 60], fmt="test", discipline="batting", cfg=cfg)
    assert agg["performances"] == 3 and agg["qualified"] is True and agg["provisional"] is False
    assert agg["mean_perf"] == pytest.approx(50.0)
    assert agg["rating"] == round(cfg.SCALE["test"]["batting"] * 50.0)
    # below the floor -> provisional AND damped (rating scaled down by count/floor)
    small = R.aggregate_rating([50], fmt="test", discipline="batting", cfg=cfg)
    assert small["provisional"] is True and small["qualified"] is False
    assert small["rating"] < round(cfg.SCALE["test"]["batting"] * 50.0)
    # empty -> zero, provisional
    assert R.aggregate_rating([], fmt="test", discipline="batting", cfg=cfg)["rating"] == 0
    # ceiling caps the display
    huge = R.aggregate_rating([10_000, 10_000, 10_000], fmt="test", discipline="batting", cfg=cfg)
    assert huge["rating"] == round(cfg.CEILING)


def test_recency_toggle_weights_recent_more():
    cfg = R.Config(RECENCY_ENABLED=True, QUALIFY={"test": {"batting": 1, "bowling": 1},
                                                  "odi": {"batting": 1, "bowling": 1},
                                                  "t20i": {"batting": 1, "bowling": 1}})
    # newest first (age 0,1,2): a strong recent run over weak older form pulls the mean UP vs the plain mean
    perfs = [90.0, 10.0, 10.0]
    ages = [0.0, 1.0, 2.0]
    weighted = R.aggregate_rating(perfs, fmt="test", discipline="batting", cfg=cfg, ages=ages)
    plain = sum(perfs) / len(perfs)
    assert weighted["mean_perf"] > plain
    # and with recency OFF (default) it is exactly the plain mean
    off = R.aggregate_rating(perfs, fmt="test", discipline="batting")
    assert off["mean_perf"] == pytest.approx(plain, abs=0.01)   # mean_perf is reported to 3 dp


def test_allrounder_is_product_over_1000():
    assert R.combine_allrounder(800, 700) == round(800 * 700 / 1000)
    assert R.combine_allrounder(0, 900) == 0        # a pure specialist is never an all-rounder
    assert R.combine_allrounder(900, 0) == 0


# ======================================================================================
# DB-backed — recompute + boards (skipped without a live DB; rolled back).
# ======================================================================================

from onestats.core.config import get_settings

settings = get_settings()
pytestmark = pytest.mark.skipif(not settings.db_configured, reason="no live database credential configured")
ACTOR = "11111111-1111-1111-1111-111111111111"
# low qualification floors so a tiny synthetic sample can still qualify
LOW = R.Config(QUALIFY={"test": {"batting": 1, "bowling": 1}, "odi": {"batting": 1, "bowling": 1},
                        "t20i": {"batting": 1, "bowling": 1}})


@pytest.fixture
def conn():
    from sqlalchemy import create_engine, text
    eng = create_engine(settings.database_url, future=True)
    with eng.connect() as c:
        trans = c.begin()   # begin BEFORE any execute, else autobegin makes this raise
        # The DB tests need migration 0086. When the connected DB is behind (e.g. a dev DB not yet at
        # head) the table is absent — skip rather than fail; CI runs at head and exercises these.
        if c.execute(text("SELECT to_regclass('public.intl_rating_performance')")).scalar() is None:
            trans.rollback()
            eng.dispose()
            pytest.skip("intl_rating_performance not present (database below migration 0086)")
        try:
            yield c
        finally:
            trans.rollback()
    eng.dispose()


def _ws(conn, name):
    from sqlalchemy import text

    from onestats.db.workspace import set_workspace
    wid = conn.execute(text("INSERT INTO workspace(name, type) VALUES (:n,'international') RETURNING id"),
                       {"n": name}).scalar_one()
    conn.execute(text("INSERT INTO app_user(id, username) VALUES (:a, :u) ON CONFLICT (id) DO NOTHING"),
                 {"a": ACTOR, "u": f"actor-{name}"})
    set_workspace(conn, wid)
    return wid


def _team(conn, wid, name):
    from sqlalchemy import text
    org = conn.execute(text("INSERT INTO organisation(workspace_id,name,kind) VALUES (:w,:n,'intl_team') RETURNING id"),
                       {"w": wid, "n": name}).scalar_one()
    return conn.execute(text("INSERT INTO team(workspace_id,organisation_id,name) VALUES (:w,:o,:n) RETURNING id"),
                        {"w": wid, "o": org, "n": name}).scalar_one()


def _match(conn, wid, *, fmt, date, home, away, batter, bowler, runs, wkts, runs_conceded):
    from onestats.domain import batting, bowling, matches, recalc
    from onestats.domain import innings as inn
    mid = matches.create_match(conn, wid, ACTOR, format=fmt, match_date=date)
    matches.set_team(conn, wid, ACTOR, mid, team_id=home, is_home=True, captain_person_id=batter)
    matches.set_team(conn, wid, ACTOR, mid, team_id=away, is_home=False, captain_person_id=bowler)
    i1 = inn.create_innings(conn, wid, ACTOR, match_id=mid, inns_number=1, batting_team_id=home, bowling_team_id=away)
    batting.create_entry(conn, wid, ACTOR, innings_id=i1, person_id=batter, batting_position=1,
                         runs=runs, balls_faced=runs, dismissal_type="not_out")
    bowling.create_entry(conn, wid, ACTOR, innings_id=i1, person_id=bowler, legal_balls=60, maidens=0,
                         runs_conceded=runs_conceded, wickets=wkts)
    matches.set_result(conn, wid, ACTOR, mid, result_type="home_win", won_by_team_id=home)
    matches.set_approval(conn, wid, ACTOR, mid, status="approved")
    recalc.recompute_match(conn, wid, ACTOR, mid)
    return mid


@pytest.fixture
def world(conn):
    from onestats.domain import people
    wid = _ws(conn, "INTL RATINGS")
    home, away = _team(conn, wid, "Australia"), _team(conn, wid, "England")
    batter = people.create_person(conn, wid, ACTOR, display_name="Rater Opener")
    bowler = people.create_person(conn, wid, ACTOR, display_name="Rater Seamer")
    _match(conn, wid, fmt="test", date=dt.date(2024, 1, 10), home=home, away=away,
           batter=batter, bowler=bowler, runs=100, wkts=4, runs_conceded=30)
    _match(conn, wid, fmt="test", date=dt.date(2024, 6, 10), home=home, away=away,
           batter=batter, bowler=bowler, runs=60, wkts=3, runs_conceded=25)
    return {"wid": wid, "batter": str(batter), "bowler": str(bowler)}


def test_recompute_writes_one_row_per_player_match_discipline(conn, world):
    from sqlalchemy import text
    out = R.recompute(conn, world["wid"], ACTOR)
    # two Test matches × (one batting + one bowling performance) = 4 rows
    assert out["written"]["test"] == 4
    n = conn.execute(text("SELECT count(*) FROM intl_rating_performance WHERE workspace_id=:w"),
                     {"w": world["wid"]}).scalar_one()
    assert n == 4
    # idempotent: a second recompute replaces, never duplicates
    R.recompute(conn, world["wid"], ACTOR)
    n2 = conn.execute(text("SELECT count(*) FROM intl_rating_performance WHERE workspace_id=:w"),
                      {"w": world["wid"]}).scalar_one()
    assert n2 == 4


def test_board_rates_and_windows(conn, world):
    R.recompute(conn, world["wid"], ACTOR)
    f = {"workspace_id": world["wid"], "format": "test"}
    bat = R.board(conn, f, discipline="batting", cfg=LOW)
    row = next(r for r in bat if r["subject_id"] == world["batter"])
    assert row["rating"] > 0 and row["performances"] == 2 and row["qualified"] is True
    # window to only the later match -> a single performance counts
    windowed = R.board(conn, {**f, "date_from": dt.date(2024, 3, 1)}, discipline="batting", cfg=LOW)
    wrow = next(r for r in windowed if r["subject_id"] == world["batter"])
    assert wrow["performances"] == 1
    # bowling board rates the bowler
    bowl = R.board(conn, f, discipline="bowling", cfg=LOW)
    assert any(r["subject_id"] == world["bowler"] and r["rating"] > 0 for r in bowl)


def test_board_requires_a_format(conn, world):
    R.recompute(conn, world["wid"], ACTOR)
    with pytest.raises(ValueError):
        R.board(conn, {"workspace_id": world["wid"]}, discipline="batting", cfg=LOW)
    with pytest.raises(ValueError):
        R.board(conn, {"workspace_id": world["wid"], "format": "test"}, discipline="nonsense", cfg=LOW)


def test_maybe_recompute_is_noop_for_a_club_workspace(conn):
    from sqlalchemy import text

    from onestats.db.workspace import set_workspace
    wid = conn.execute(text("INSERT INTO workspace(name, type) VALUES ('CLUB WS','club') RETURNING id")).scalar_one()
    conn.execute(text("INSERT INTO app_user(id, username) VALUES (:a,'club-actor') ON CONFLICT (id) DO NOTHING"),
                 {"a": ACTOR})
    set_workspace(conn, wid)
    assert R.maybe_recompute(conn, wid, ACTOR) is None
