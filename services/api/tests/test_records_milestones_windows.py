"""Deterministic unit tests for the milestone trigger windows and thresholds (no DB needed).

These cover the RMCC-chosen "Upcoming milestones" triggers:
  - Matches: milestones at 50/100/200.../800, flagged within 10.
  - Runs: 100, 500, then every 1000 to 100,000; flagged within 50 up to 900 career runs, within 100 from 1000.
  - Wickets: 10, 50, then every 100 to 5,000; flagged within 10.
  - Fielding dismissals (catches + stumpings + run outs): every 10 to 5,000; flagged within 5.
The engine-backed behaviour (which players actually appear) is covered in test_records_milestones.py,
which needs a live database; the pure windowing/threshold logic is pinned here so it runs everywhere.
"""
from __future__ import annotations

from onestats.domain.records import milestones


def test_matches_thresholds_are_the_round_hundreds_from_fifty():
    assert milestones.DEFAULT_THRESHOLDS["matches"] == [50, 100, 200, 300, 400, 500, 600, 700, 800]
    # the old 25 / 150 / 250 rungs are intentionally gone
    assert 25 not in milestones.DEFAULT_THRESHOLDS["matches"]
    assert 150 not in milestones.DEFAULT_THRESHOLDS["matches"]


def test_runs_ladder_runs_in_thousands_to_one_hundred_thousand():
    runs = milestones.DEFAULT_THRESHOLDS["runs"]
    assert runs[:3] == [100, 500, 1000]
    assert runs[-1] == 100_000
    for t in (2000, 3000, 5000, 20_000, 50_000, 100_000):
        assert t in runs
    assert 2500 not in runs       # the old 2500 rung is gone — the ladder is clean thousands now


def test_wicket_ladder_runs_in_hundreds_to_five_thousand():
    wk = milestones.DEFAULT_THRESHOLDS["wickets"]
    assert wk[:3] == [10, 50, 100]
    assert wk[-1] == 5_000
    for t in (200, 400, 1000, 5000):
        assert t in wk
    assert 250 not in wk


def test_fielding_dismissals_ladder_runs_in_tens_to_five_thousand():
    fd = milestones.DEFAULT_THRESHOLDS["fielding_dismissals"]
    assert fd[0] == 10 and fd[-1] == 5_000
    for t in (10, 20, 100, 1000, 5000):
        assert t in fd
    assert 25 not in fd           # every 10, so 25 is not a rung


def test_runs_window_widens_past_one_thousand():
    assert milestones._default_window("runs", 0) == 50
    assert milestones._default_window("runs", 900) == 50
    assert milestones._default_window("runs", 999) == 50     # still the 50 band below 1000
    assert milestones._default_window("runs", 1000) == 100   # 1000 and up → 100
    assert milestones._default_window("runs", 5321) == 100


def test_flat_windows_for_other_metrics():
    assert milestones._default_window("matches", 12) == 10
    assert milestones._default_window("wickets", 480) == 10
    assert milestones._default_window("fielding_dismissals", 3) == 5
    assert milestones.DEFAULT_WINDOWS["fielding_dismissals"] == 5


def test_round_robin_interleaves_categories_so_each_shows_first():
    # 10 wicket rows would otherwise bury the single runs / matches / fielding rows past the panel's top 12
    rows = [{"metric": "wickets", "to_go": i} for i in range(10)]
    rows += [{"metric": "runs", "to_go": 1}, {"metric": "matches", "to_go": 2},
             {"metric": "fielding dismissals", "to_go": 3}]
    rows.sort(key=lambda x: x["to_go"])
    got = milestones._round_robin(rows)
    # the first four entries cover all four categories, not four wickets
    assert {r["metric"] for r in got[:4]} == {"runs", "wickets", "matches", "fielding dismissals"}
    # nothing is lost, and each category stays most-imminent-first internally
    assert len(got) == len(rows)
    wk = [r["to_go"] for r in got if r["metric"] == "wickets"]
    assert wk == sorted(wk)


def test_states_flags_upcoming_inside_the_given_window_only():
    # a batter on 960 is 40 from 1000 — inside the 50 window → upcoming
    achieved, nxt = milestones._states(960, known_min=False,
                                       thresholds=milestones.DEFAULT_THRESHOLDS["runs"], window=50)
    assert nxt == {"threshold": 1000, "to_go": 40, "known_minimum": False}
    assert any(m.get("state") == "upcoming" and m["threshold"] == 1000 for m in achieved)

    # a fielder on 96 combined dismissals is 4 from 100 — inside the 5 window → upcoming
    achieved, nxt = milestones._states(96, known_min=False,
                                       thresholds=milestones.DEFAULT_THRESHOLDS["fielding_dismissals"], window=5)
    assert nxt == {"threshold": 100, "to_go": 4, "known_minimum": False}
    assert any(m.get("state") == "upcoming" and m["threshold"] == 100 for m in achieved)

    # one on 94 is 6 from 100 — outside the 5 window → next known, but not flagged upcoming
    achieved, nxt = milestones._states(94, known_min=False,
                                       thresholds=milestones.DEFAULT_THRESHOLDS["fielding_dismissals"], window=5)
    assert nxt == {"threshold": 100, "to_go": 6, "known_minimum": False}
    assert not any(m.get("state") == "upcoming" for m in achieved)
