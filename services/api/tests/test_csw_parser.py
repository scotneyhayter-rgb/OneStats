"""Pure (no-DB) tests for the CSW scorecard parser. Uses only the synthetic fixture — never real CSW
data. Pins the format mapping and the 'unknown stays unknown' rule (blank => None, never 0)."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from onestats.domain.csw.parser import parse_csw_scorecard

FIXTURE = Path(__file__).parent / "fixtures" / "csw_sample.csv"


def _match():
    return parse_csw_scorecard(FIXTURE.read_text(encoding="utf-8"))


def test_header_teams_class_season():
    m = _match()
    assert m.match_number == "9001"
    assert m.team_a == "Alphaland"
    assert m.team_b == "Betavia"
    assert m.teams == ["Alphaland", "Betavia"]
    assert m.class_label == "1st Test"
    assert m.format_hint == "test"
    assert m.season == "2024-25"


def test_venue_dates_result():
    m = _match()
    assert m.venue == "Testburg"
    assert m.start_date == date(2025, 1, 4)
    assert m.end_date == date(2025, 1, 8)
    assert m.result_outcome == "win"
    assert m.winner == "Alphaland"
    assert m.margin == 7
    assert m.margin_unit == "wickets"


def test_innings_and_sides():
    m = _match()
    assert len(m.innings) == 2
    first = m.innings[0]
    assert first.sequence == 1
    assert first.batting_team == "Alphaland"
    assert first.bowling_team == "Betavia"   # derived from the two sides


def test_batting_markers_and_dismissals():
    first = _match().innings[0]
    able = first.batting[0]
    assert able.name == "AA Able" and able.is_captain and not able.is_keeper
    assert able.dismissal_type == "bowled" and able.bowler_name == "Zed"
    assert able.runs == 45 and able.balls == 98 and able.fours == 6
    assert able.sixes is None                 # blank 6s stays unknown, NOT zero

    best = first.batting[1]
    assert best.is_keeper and best.dismissal_type == "caught"
    assert best.fielder_name == "Yarn" and best.bowler_name == "Zed"

    dale = first.batting[3]
    assert dale.dismissal_type == "caught_and_bowled" and dale.bowler_name == "Young" and dale.fielder_name == "Young"

    egan = first.batting[4]
    assert egan.dismissal_type == "not_out"

    finn = first.batting[5]
    assert finn.dismissal_type == "run_out" and finn.fielder_name == "Wade"

    gill = first.batting[6]
    assert gill.dismissal_type == "dnb" and gill.runs is None   # did not bat — unknown, not 0


def test_extras_total_fall():
    first = _match().innings[0]
    assert first.extras.byes == 4 and first.extras.legbyes == 6 and first.extras.wides == 3
    assert first.extras.noballs == 2 and first.extras.penalty == 0 and first.extras.total == 15
    assert first.total_runs == 197 and first.all_out is True and first.declared is False
    assert first.overs_text == "90"
    assert len(first.fall) == 5
    assert first.fall[0].wicket == 1 and first.fall[0].score == 25 and first.fall[0].batter == "Best"
    assert first.fall[-1].wicket == 5 and first.fall[-1].score == 197


def test_declared_total_and_bowling_unknowns():
    second = _match().innings[1]
    assert second.sequence == 2
    assert second.declared is True and second.total_wickets == 6 and second.total_runs == 300
    # the bowling block that followed Betavia's innings is Alphaland's attack
    able_bowl = next(b for b in second.bowling if b.name == "AA Able")
    assert able_bowl.wickets == 2 and able_bowl.maidens == 10 and able_bowl.runs == 80
    # a 0-wicket spell has Ave/SR '-' (unknown, not parsed as a figure); blank wd/nb stay None
    egan_bowl = next(b for b in second.bowling if b.name == "EE Egan")
    assert egan_bowl.wickets == 0 and egan_bowl.wides is None and egan_bowl.noballs is None


def test_officials_toss_award():
    m = _match()
    assert m.umpires == ["QQ Quill", "RR Reed"]
    assert m.toss_winner == "Alphaland"
    assert m.player_of_match == "YY Young"
    assert m.captains.get("Alph") == "AA Able"


def test_robust_on_garbage():
    m = parse_csw_scorecard("not a scorecard\n\n,,,,\n")
    assert m.innings == []
    assert any("no innings" in w for w in m.warnings)
