"""Awards Centre & Trophy Cabinet — domain tests (Phase 2).

Rolled back per test; skipped without a live DB; runs under FORCE RLS via ``set_workspace``. Proves the
canonical award-identity model and its honesty guarantees: a permanent identity across renames, correct
historical-name resolution, joint/team/non-playing recipients, year-only and unknown dates, unknown /
not-presented states, workspace isolation, idempotent design-period seeding, and audited corrections.
"""
from __future__ import annotations

from uuid import UUID

import pytest
from sqlalchemy import create_engine, text

from onestats.core.config import get_settings
from onestats.db.workspace import set_workspace
from onestats.domain import competitions, organisations, people, relationships, teams
from onestats.domain.awards import (
    cabinet,
    candidates,
    definitions,
    design_periods,
    designs,
    heritage,
    historical,
    integration,
    premierships_cab,
    presentations,
    publish,
)

settings = get_settings()
pytestmark = pytest.mark.skipif(not settings.db_configured, reason="no live database credential configured")
ACTOR = "11111111-1111-1111-1111-111111111111"


@pytest.fixture
def conn():
    eng = create_engine(settings.database_url, future=True)
    with eng.connect() as c:
        trans = c.begin()
        try:
            yield c
        finally:
            trans.rollback()
    eng.dispose()


def _ws(conn, name):
    wid = conn.execute(text("INSERT INTO workspace(name, type) VALUES (:n,'club') RETURNING id"),
                       {"n": name}).scalar_one()
    conn.execute(text("INSERT INTO app_user(id, username) VALUES (:a,:u) ON CONFLICT (id) DO NOTHING"),
                 {"a": ACTOR, "u": f"actor-{name}"})
    set_workspace(conn, wid)
    return wid


def _org(conn, wid, name="Fictional CC"):
    return organisations.create_organisation(conn, wid, ACTOR, name=name)


# --------------------------------------------------------------------------- identity & versioning

def test_award_identity_is_permanent_across_rename(conn):
    """M-§1.a/c: renaming creates a NEW version; the definition id never changes; both names persist."""
    wid = _ws(conn, "AW IDENTITY")
    oid = _org(conn, wid)
    d = definitions.create_definition(conn, wid, ACTOR, organisation_id=oid,
                                      official_name="Batting Average Award", award_kind="statistical",
                                      statistical_classification="batting_average")
    did = d["id"]
    assert d["current_name"] == "Batting Average Award"
    # Rename (2015) — a new version, old one superseded.
    definitions.add_version(conn, wid, ACTOR, did, official_name="Terry Bond Batting Average Trophy",
                            effective_from_season="2015")
    again = definitions.get_definition(conn, did)
    assert again["id"] == did                                   # identity unchanged
    assert again["current_name"] == "Terry Bond Batting Average Trophy"
    names = [v["official_name"] for v in again["versions"]]
    assert names == ["Batting Average Award", "Terry Bond Batting Average Trophy"]  # both retained
    assert again["statistical_classification"] == "batting_average"  # classification separate from name


def test_unknowns_stay_null_not_invented(conn):
    """M-§1.d: unconfirmed details are NOT invented."""
    wid = _ws(conn, "AW UNKNOWN")
    oid = _org(conn, wid)
    d = definitions.create_definition(conn, wid, ACTOR, organisation_id=oid, official_name="Mystery Award")
    assert d["commenced_date"] is None and d["commenced_season"] is None
    assert d["commenced_precision"] == "unknown"


def test_historical_version_resolution(conn):
    """M-§1.c / AT-10: the historically applicable version resolves by year."""
    wid = _ws(conn, "AW RESOLVE")
    oid = _org(conn, wid)
    d = definitions.create_definition(conn, wid, ACTOR, organisation_id=oid,
                                      official_name="Batting Average Award",
                                      effective_to_season="2014")
    did = d["id"]
    definitions.add_version(conn, wid, ACTOR, did, official_name="Terry Bond Batting Average Trophy",
                            effective_from_season="2015")
    old = definitions.applicable_version(conn, did, year=2008)
    new = definitions.applicable_version(conn, did, year=2019)
    assert old["certain"] and old["version"]["official_name"] == "Batting Average Award"
    assert new["certain"] and new["version"]["official_name"] == "Terry Bond Batting Average Trophy"


def test_presentation_keeps_historical_name(conn):
    """A 2008 presentation shows the OLD name even after the 2015 rename (honour board correctness)."""
    wid = _ws(conn, "AW HIST NAME")
    oid = _org(conn, wid)
    d = definitions.create_definition(conn, wid, ACTOR, organisation_id=oid,
                                      official_name="Batting Average Award", effective_to_season="2014")
    did = d["id"]
    p = people.create_person(conn, wid, ACTOR, display_name="Olde Timer")
    pres = presentations.create_presentation(
        conn, wid, ACTOR, organisation_id=oid, award_definition_id=did, presentation_year=2008,
        date_precision="year", recipients=[{"person_id": p}])
    definitions.add_version(conn, wid, ACTOR, did, official_name="Terry Bond Batting Average Trophy",
                            effective_from_season="2015")
    board = presentations.list_for_definition(conn, wid, did)
    row = next(b for b in board if b["id"] == pres["id"])
    assert row["version_name"] == "Batting Average Award"       # not retroactively renamed
    assert row["recipients"][0]["name"] == "Olde Timer"


def test_version_uncertain_requires_review(conn):
    """A-§7: when the applicable version is ambiguous, creation refuses to guess."""
    wid = _ws(conn, "AW UNCERTAIN")
    oid = _org(conn, wid)
    d = definitions.create_definition(conn, wid, ACTOR, organisation_id=oid, official_name="A")
    did = d["id"]
    definitions.add_version(conn, wid, ACTOR, did, official_name="B")  # no effective dates → ambiguous
    p = people.create_person(conn, wid, ACTOR, display_name="Who")
    with pytest.raises(ValueError, match="version_uncertain"):
        presentations.create_presentation(conn, wid, ACTOR, organisation_id=oid, award_definition_id=did,
                                           recipients=[{"person_id": p}])


# --------------------------------------------------------------------------- recipients

def test_joint_team_and_nonplaying_recipients(conn):
    """AT-6/AT-13 / A-§4: joint, team, organisation and non-playing recipients."""
    wid = _ws(conn, "AW RECIPIENTS")
    oid = _org(conn, wid)
    d = definitions.create_definition(conn, wid, ACTOR, organisation_id=oid, official_name="Best Club Person")
    did = d["id"]
    a = people.create_person(conn, wid, ACTOR, display_name="Vol Unteer")
    b = people.create_person(conn, wid, ACTOR, display_name="Co Winner")
    pres = presentations.create_presentation(
        conn, wid, ACTOR, organisation_id=oid, award_definition_id=did, presentation_year=2020,
        determination_method="committee",
        recipients=[{"person_id": a, "recipient_type": "volunteer", "role": "recipient"},
                    {"person_id": b, "recipient_type": "administrator", "role": "joint_recipient"}])
    got = presentations.get_presentation(conn, pres["id"])
    assert {r["name"] for r in got["recipients"]} == {"Vol Unteer", "Co Winner"}
    assert {r["role"] for r in got["recipients"]} == {"recipient", "joint_recipient"}

    tid = teams.create_team(conn, wid, ACTOR, organisation_id=oid, name="First XI")
    team_pres = presentations.create_presentation(
        conn, wid, ACTOR, organisation_id=oid, award_definition_id=did, presentation_year=2021,
        recipients=[{"team_id": tid, "recipient_type": "team"}])
    assert presentations.get_presentation(conn, team_pres["id"])["recipients"][0]["name"] == "First XI"


def test_recipient_requires_exactly_one_entity(conn):
    wid = _ws(conn, "AW ENTITY")
    oid = _org(conn, wid)
    d = definitions.create_definition(conn, wid, ACTOR, organisation_id=oid, official_name="X")
    with pytest.raises(ValueError, match="recipient_needs_exactly_one_entity"):
        presentations.create_presentation(conn, wid, ACTOR, organisation_id=oid,
                                           award_definition_id=d["id"], presentation_year=2020,
                                           recipients=[{}])


def test_year_only_and_unknown_recipient_states(conn):
    """AT-12 (year-only) and the unknown-recipient / not-presented states with no recipients."""
    wid = _ws(conn, "AW STATES")
    oid = _org(conn, wid)
    d = definitions.create_definition(conn, wid, ACTOR, organisation_id=oid, official_name="Perpetual")
    did = d["id"]
    p = people.create_person(conn, wid, ACTOR, display_name="Year Only")
    yp = presentations.create_presentation(conn, wid, ACTOR, organisation_id=oid, award_definition_id=did,
                                           presentation_year=1975, date_precision="year",
                                           recipients=[{"person_id": p}])
    assert yp["presentation_year"] == 1975 and yp["date_precision"] == "year"
    unk = presentations.create_presentation(conn, wid, ACTOR, organisation_id=oid, award_definition_id=did,
                                            presentation_year=1976, date_precision="year",
                                            presentation_status="unknown_recipient", recipients=[])
    assert unk["presentation_status"] == "unknown_recipient" and unk["recipients"] == []
    with pytest.raises(ValueError, match="recipient_required"):
        presentations.create_presentation(conn, wid, ACTOR, organisation_id=oid, award_definition_id=did,
                                           presentation_year=1977, recipients=[])


# --------------------------------------------------------------------------- corrections

def test_correct_and_withdraw_presentation(conn):
    """AT-16 / A-§11: correction replaces recipients; withdrawal removes the record (both audited)."""
    wid = _ws(conn, "AW CORRECT")
    oid = _org(conn, wid)
    d = definitions.create_definition(conn, wid, ACTOR, organisation_id=oid, official_name="Coach's Award")
    did = d["id"]
    wrong = people.create_person(conn, wid, ACTOR, display_name="Wrong Name")
    right = people.create_person(conn, wid, ACTOR, display_name="Right Name")
    pres = presentations.create_presentation(conn, wid, ACTOR, organisation_id=oid, award_definition_id=did,
                                             presentation_year=2019, recipients=[{"person_id": wrong}])
    fixed = presentations.update_presentation(conn, wid, ACTOR, pres["id"], reason="wrong recipient",
                                              verification_status="corrected",
                                              recipients=[{"person_id": right}])
    assert fixed["recipients"][0]["name"] == "Right Name" and fixed["verification_status"] == "corrected"
    n_audit = conn.execute(text("SELECT count(*) FROM audit_log WHERE entity_id=:e"),
                           {"e": pres["id"]}).scalar_one()
    assert n_audit >= 2
    presentations.withdraw_presentation(conn, wid, ACTOR, pres["id"], reason="duplicate")
    assert presentations.get_presentation(conn, pres["id"]) is None


# --------------------------------------------------------------------------- design periods

def test_seed_design_periods_idempotent(conn):
    """M-§1.e: nine defaults; seeding twice does not duplicate."""
    wid = _ws(conn, "AW PERIODS")
    oid = _org(conn, wid)
    first = design_periods.seed_default_periods(conn, wid, ACTOR, oid)
    assert len(first) == 9 and first[0]["name"] == "Before 1850" and first[-1]["name"] == "2015 onwards"
    again = design_periods.seed_default_periods(conn, wid, ACTOR, oid)
    assert len(again) == 9                                       # idempotent
    assert design_periods.period_for_year(first, 2010)["name"] == "2000–2014"
    assert design_periods.period_for_year(first, 2024)["name"] == "2015 onwards"


# --------------------------------------------------------------------------- cabinet + isolation

def test_cabinet_shows_both_names_and_renamed_flag(conn):
    wid = _ws(conn, "AW CABINET")
    oid = _org(conn, wid)
    d = definitions.create_definition(conn, wid, ACTOR, organisation_id=oid,
                                      official_name="Batting Average Award", effective_to_season="2014")
    definitions.add_version(conn, wid, ACTOR, d["id"], official_name="Terry Bond Batting Average Trophy",
                            effective_from_season="2015")
    rows = cabinet.organisation_cabinet(conn, wid, oid)
    row = next(r for r in rows if r["id"] == d["id"])
    assert row["renamed"] is True
    assert "Batting Average Award" in row["historical_names"]
    assert "Terry Bond Batting Average Trophy" in row["historical_names"]
    assert row["current_name"] == "Terry Bond Batting Average Trophy"


def test_person_cabinet_spans_orgs_same_canonical_records(conn):
    """Phase 6 / Master §5: a person's Trophy Cabinet reads the same canonical presentations as the Org
    Cabinet, across organisations, with the historically correct name for each year."""
    wid = _ws(conn, "AW PERSON CAB")
    club_a = organisations.create_organisation(conn, wid, ACTOR, name="Alpha CC")
    club_b = organisations.create_organisation(conn, wid, ACTOR, name="Beta CC")
    person = people.create_person(conn, wid, ACTOR, display_name="Multi Club")
    other = people.create_person(conn, wid, ACTOR, display_name="Team Mate")
    da = definitions.create_definition(conn, wid, ACTOR, organisation_id=club_a,
                                       official_name="Alpha Batting Award", effective_to_season="2014")
    definitions.add_version(conn, wid, ACTOR, da["id"], official_name="Alpha Memorial Batting Trophy",
                            effective_from_season="2015")
    db = definitions.create_definition(conn, wid, ACTOR, organisation_id=club_b,
                                       official_name="Beta Club Champion")
    # 2008 Alpha award (resolves to the OLD name); 2020 Beta joint award.
    presentations.create_presentation(conn, wid, ACTOR, organisation_id=club_a, award_definition_id=da["id"],
                                       presentation_year=2008, date_precision="year",
                                       recipients=[{"person_id": person}])
    presentations.create_presentation(conn, wid, ACTOR, organisation_id=club_b, award_definition_id=db["id"],
                                       presentation_year=2020, determination_method="committee",
                                       recipients=[{"person_id": other, "role": "recipient"},
                                                   {"person_id": person, "role": "joint_recipient"}])
    cab = cabinet.person_cabinet(conn, wid, person)
    assert cab["total"] == 2
    by_year = {e["presentation_year"]: e for e in cab["presentations"]}
    assert by_year[2008]["award_name"] == "Alpha Batting Award"      # historical name, not the 2015 one
    assert by_year[2008]["organisation_name"] == "Alpha CC"
    assert by_year[2020]["role"] == "joint_recipient"
    assert "Team Mate" in by_year[2020]["joint_with"]


def test_merged_club_shows_predecessor_awards_without_reassigning(conn):
    """Merged clubs (e.g. Moyston + Rhymney -> Rhymney/Moyston, 1994/95): predecessor awards stay bound
    to the predecessor org, and the merged club's cabinet can optionally include them, labelled."""
    wid = _ws(conn, "AW MERGER")
    moyston = organisations.create_organisation(conn, wid, ACTOR, name="Moyston CC")
    rhymney = organisations.create_organisation(conn, wid, ACTOR, name="Rhymney CC")
    merged = organisations.create_organisation(conn, wid, ACTOR, name="Rhymney/Moyston CC")
    relationships.create_relationship(conn, wid, ACTOR, from_org_id=moyston, to_org_id=merged,
                                      rel_type="amalgamation", valid_to="1994-06-30")
    relationships.create_relationship(conn, wid, ACTOR, from_org_id=rhymney, to_org_id=merged,
                                      rel_type="amalgamation", valid_to="1994-06-30")
    # Each club's own historical award.
    md = definitions.create_definition(conn, wid, ACTOR, organisation_id=moyston,
                                       official_name="Moyston Batting Average Award")
    definitions.create_definition(conn, wid, ACTOR, organisation_id=merged,
                                  official_name="Rhymney/Moyston Club Champion")
    p = people.create_person(conn, wid, ACTOR, display_name="Pre Merger Player")
    presentations.create_presentation(conn, wid, ACTOR, organisation_id=moyston,
                                       award_definition_id=md["id"], presentation_year=1990,
                                       date_precision="year", recipients=[{"person_id": p}])

    # The merged club's own cabinet excludes predecessor awards by default.
    own = cabinet.organisation_cabinet(conn, wid, merged)
    assert [t["current_name"] for t in own] == ["Rhymney/Moyston Club Champion"]

    # With predecessors included, Moyston's award appears — tagged to Moyston, NOT reassigned.
    full = cabinet.organisation_cabinet(conn, wid, merged, include_predecessors=True)
    names = {t["current_name"] for t in full}
    assert "Moyston Batting Average Award" in names and "Rhymney/Moyston Club Champion" in names
    moyston_row = next(t for t in full if t["current_name"] == "Moyston Batting Average Award")
    assert moyston_row["is_predecessor"] is True
    assert moyston_row["organisation_id"] == str(moyston)        # still a Moyston award
    assert moyston_row["organisation_name"] == "Moyston CC"
    # predecessor_org_ids resolves both predecessors regardless of edge direction.
    preds = set(cabinet.predecessor_org_ids(conn, merged))
    assert preds == {moyston, rhymney}
    # Moyston's own cabinet is unchanged and never shows the merged club's awards.
    assert [t["current_name"] for t in cabinet.organisation_cabinet(conn, wid, moyston)] \
        == ["Moyston Batting Average Award"]


def _recognition(conn, wid, org, person, rtype, title, season=None):
    return conn.execute(text(
        "INSERT INTO person_recognition(workspace_id, person_id, organisation_id, recognition_type, "
        "title, season_label) VALUES (:w,:p,:o,:rt,:t,:s) RETURNING id"),
        {"w": wid, "p": person, "o": org, "rt": rtype, "t": title, "s": season}).scalar_one()


def _leadership(conn, wid, org, person, role, season=None):
    return conn.execute(text(
        "INSERT INTO person_leadership(workspace_id, person_id, organisation_id, role, season_label) "
        "VALUES (:w,:p,:o,:r,:s) RETURNING id"),
        {"w": wid, "p": person, "o": org, "r": role, "s": season}).scalar_one()


def test_link_existing_recognition_without_duplicate(conn):
    """Admin §5 / AT-8: an existing Life Member recognition integrates into the Awards Centre without
    re-entry or duplication; the source row is preserved; linking is idempotent; never auto-verified."""
    wid = _ws(conn, "AW RECOG")
    oid = _org(conn, wid)
    person = people.create_person(conn, wid, ACTOR, display_name="Daniel Taylor")  # fictional stand-in
    rec = _recognition(conn, wid, oid, person, "Life Member", "Life Member", season="2015")
    award = definitions.create_definition(conn, wid, ACTOR, organisation_id=oid,
                                          official_name="Life Membership", award_kind="service")

    # Appears as a linkable candidate before linking.
    assert any(c["id"] == str(rec) for c in integration.list_linkable_recognition(conn, wid))

    pres = integration.link_recognition(conn, wid, ACTOR, rec, award_definition_id=award["id"])
    assert pres["origin_recognition_id"] == str(rec)
    assert pres["recipients"][0]["name"] == "Daniel Taylor"
    assert pres["recipients"][0]["recipient_type"] == "life_member"
    assert pres["verification_status"] == "supported"           # NOT verified
    assert pres["season_label"] == "2015" and pres["date_precision"] == "season"

    # No longer linkable; original recognition row preserved; second link is idempotent (no duplicate).
    assert not any(c["id"] == str(rec) for c in integration.list_linkable_recognition(conn, wid))
    assert conn.execute(text("SELECT 1 FROM person_recognition WHERE id=:r"), {"r": rec}).first() is not None
    again = integration.link_recognition(conn, wid, ACTOR, rec, award_definition_id=award["id"])
    assert again["id"] == pres["id"]
    assert conn.execute(text("SELECT count(*) FROM award_presentation WHERE origin_recognition_id=:r"),
                        {"r": rec}).scalar_one() == 1


def test_recognition_link_never_auto_verifies(conn):
    wid = _ws(conn, "AW NOVERIFY")
    oid = _org(conn, wid)
    person = people.create_person(conn, wid, ACTOR, display_name="Some One")
    rec = _recognition(conn, wid, oid, person, "Honorary Member", "Honorary Member")
    award = definitions.create_definition(conn, wid, ACTOR, organisation_id=oid, official_name="Honorary Membership")
    with pytest.raises(ValueError, match="cannot_auto_verify"):
        integration.link_recognition(conn, wid, ACTOR, rec, award_definition_id=award["id"],
                                     verification_status="verified")


def test_leadership_is_service_not_award(conn):
    """Admin §6 / AT-9: appointments are Service & Leadership, never awards; excluded from linkable."""
    wid = _ws(conn, "AW LEADERSHIP")
    oid = _org(conn, wid)
    person = people.create_person(conn, wid, ACTOR, display_name="The President")
    _leadership(conn, wid, oid, person, "President", season="2020")
    svc = integration.service_leadership(conn, wid, organisation_id=oid)
    assert len(svc) == 1 and svc[0]["role"] == "President" and svc[0]["person"] == "The President"
    # Leadership never appears as a linkable award candidate and creates no presentation.
    assert integration.list_linkable_recognition(conn, wid) == []
    assert conn.execute(text("SELECT count(*) FROM award_presentation WHERE workspace_id=:w"),
                        {"w": wid}).scalar_one() == 0


def test_historical_bulk_entry_with_duplicate_detection(conn):
    """AT-14/AT-15 / Admin §8: bulk honour-board entry previews + classifies rows (ok / duplicate /
    needs_review), detects duplicates (existing + within-batch), and commits only the ok rows."""
    wid = _ws(conn, "AW BULK")
    oid = _org(conn, wid)
    d = definitions.create_definition(conn, wid, ACTOR, organisation_id=oid, official_name="Best & Fairest")
    did = d["id"]
    alice = people.create_person(conn, wid, ACTOR, display_name="Alice")
    # Pre-existing presentation (1979, Alice) so a bulk row for it is caught as a duplicate.
    presentations.create_presentation(conn, wid, ACTOR, organisation_id=oid, award_definition_id=did,
                                       presentation_year=1979, date_precision="year",
                                       recipients=[{"person_id": alice}])
    rows = [
        {"award_definition_id": did, "presentation_year": 1980, "person_name": "Alice"},          # ok
        {"award_definition_id": did, "presentation_year": 1980, "person_name": "Alice"},          # batch dup
        {"award_definition_id": did, "presentation_year": 1981, "person_name": "Nobody Here"},    # needs_review
        {"award_definition_id": did, "presentation_year": 1982, "presentation_status": "unknown_recipient"},  # ok
        {"award_definition_id": did, "presentation_year": 1979, "person_name": "Alice"},          # existing dup
    ]
    preview = historical.preview_bulk(conn, wid, rows=rows)
    statuses = [p["status"] for p in preview]
    assert statuses == ["ok", "duplicate", "needs_review", "ok", "duplicate"]

    result = historical.commit_bulk(conn, wid, ACTOR, organisation_id=oid, rows=rows)
    assert result["created_count"] == 2                 # the 1980/Alice and 1982/unknown rows
    assert len(result["skipped"]) == 3
    board = presentations.list_for_definition(conn, wid, did)
    assert {p["presentation_year"] for p in board} == {1979, 1980, 1982}


def test_bulk_verify(conn):
    wid = _ws(conn, "AW BULKVERIFY")
    oid = _org(conn, wid)
    d = definitions.create_definition(conn, wid, ACTOR, organisation_id=oid, official_name="Clubman")
    a = people.create_person(conn, wid, ACTOR, display_name="One")
    b = people.create_person(conn, wid, ACTOR, display_name="Two")
    p1 = presentations.create_presentation(conn, wid, ACTOR, organisation_id=oid, award_definition_id=d["id"],
                                           presentation_year=2001, recipients=[{"person_id": a}])
    p2 = presentations.create_presentation(conn, wid, ACTOR, organisation_id=oid, award_definition_id=d["id"],
                                           presentation_year=2002, recipients=[{"person_id": b}])
    res = historical.bulk_verify(conn, wid, ACTOR, presentation_ids=[UUID(p1["id"]), UUID(p2["id"])],
                                 verification_status="verified")
    assert res["count"] == 2
    assert all(presentations.get_presentation(conn, UUID(p["id"]))["verification_status"] == "verified"
               for p in (p1, p2))


def test_design_library_coverage_is_honest(conn):
    """Master Part 5/§6.8: >=4 distinct placeholder designs per category; all flagged as placeholders
    with real professional artwork reported outstanding (never passed off as finished)."""
    wid = _ws(conn, "AW DESIGNS")
    oid = _org(conn, wid)
    design_periods.seed_default_periods(conn, wid, ACTOR, oid)
    n = designs.seed_placeholder_library(conn, wid, ACTOR)
    assert n == 4 * len(designs.CATEGORIES)
    assert designs.seed_placeholder_library(conn, wid, ACTOR) == 0      # idempotent
    cov = designs.coverage_matrix(conn, wid, oid)
    assert cov["all_categories_meet_minimum"] is True
    assert cov["professional_artwork_outstanding"] is True             # honest: no real art yet
    for cat in cov["categories"]:
        assert cat["available"] >= 4 and cat["placeholders"] >= 4 and cat["real_artwork"] == 0
    # Four genuinely distinct options for a premiership category (not just recoloured).
    opts = designs.default_assets_for("premiership_pennant")
    assert len({(o["shape"], o["material"]) for o in opts}) == 4


def test_resolve_design_priority(conn):
    wid = _ws(conn, "AW RESOLVE DESIGN")
    oid = _org(conn, wid)
    designs.seed_placeholder_library(conn, wid, ACTOR)
    d = definitions.create_definition(conn, wid, ACTOR, organisation_id=oid,
                                      official_name="Batting Award", category="batting")
    did = UUID(d["id"])
    # No assignment yet → recommended suitable placeholder for the category.
    r0 = designs.resolve_design(conn, wid, oid, award_definition_id=did, category="batting", presentation=None)
    assert r0["level"] == "recommended" and r0["asset"]["award_category"] == "batting"
    assert r0["authenticity"].startswith("Representative placeholder")
    # Assign an explicit design → assignment wins.
    assets = designs.list_assets(conn, wid, category="batting", organisation_id=oid)
    designs.assign_design(conn, wid, ACTOR, award_definition_id=did,
                          trophy_graphic_asset_id=UUID(assets[1]["id"]))
    r1 = designs.resolve_design(conn, wid, oid, award_definition_id=did, category="batting", presentation=None)
    assert r1["level"] == "assignment" and r1["asset"]["id"] == assets[1]["id"]
    # A presentation that snapshots its own graphic wins over everything.
    pres = {"trophy_graphic_asset_id": assets[2]["id"], "presentation_year": 2000}
    r2 = designs.resolve_design(conn, wid, oid, award_definition_id=did, category="batting", presentation=pres)
    assert r2["level"] == "presentation" and r2["asset"]["id"] == assets[2]["id"]


def test_calculate_candidates_never_official(conn):
    """Master §6/§14: a statistical award with no linked report asks for one; with a linked report the
    result is explicitly NOT official — candidates are suggestions requiring confirmation."""
    from onestats.domain.stats import saved_reports
    wid = _ws(conn, "AW CANDIDATES")
    oid = _org(conn, wid)
    d = definitions.create_definition(conn, wid, ACTOR, organisation_id=oid, official_name="Leading Run Scorer",
                                      award_kind="statistical")
    # No linked report yet.
    r0 = candidates.calculate_candidates(conn, wid, UUID(d["id"]))
    assert r0["official"] is False and r0["candidates"] == [] and "report" in r0["message"].lower()
    # Link a saved report (reuses the existing engine); with no match data, zero candidates, still official False.
    sr = saved_reports.create(conn, wid, ACTOR, name="Runs", report="batting", config={})
    definitions.add_version(conn, wid, ACTOR, UUID(d["id"]), official_name="Leading Run Scorer",
                            saved_report_id=sr["id"])
    r1 = candidates.calculate_candidates(conn, wid, UUID(d["id"]), season_label="2023")
    assert r1["official"] is False and r1["report"] == "batting"
    assert "not official" in r1["note"].lower()
    # A season-aware report reports it is season-scoped, so the UI knows the result is limited to a season.
    assert r1["season_scoped"] is True


def test_award_seasons_for_calculation(conn):
    """The season picker lists the workspace's seasons within the award's effective range, newest first."""
    wid = _ws(conn, "AW SEASON LIST")
    oid = _org(conn, wid)
    cid = competitions.create_competition(conn, wid, ACTOR, name="District League")
    for label in ("2021-22", "2022-23", "2023-24"):
        competitions.create_season(conn, wid, ACTOR, cid, label=label)
    d = definitions.create_definition(conn, wid, ACTOR, organisation_id=oid, official_name="Batting Average",
                                      award_kind="statistical", effective_from_season="2022-23")
    assert candidates.award_seasons(conn, wid, UUID(d["id"])) == ["2023-24", "2022-23"]


def test_report_args_replays_saved_config(conn):
    """A saved report's config is replayed like the report screen: engine kwargs (min_runs) are routed out
    of the scope filters, and scoping to a season drops any saved season_id that would otherwise contradict
    the chosen season and return zero rows."""
    filters, kw = candidates._report_args(
        {"season_id": "stale-uuid", "season_label": "2024/25", "organisation_id": "org-1", "min_runs": 200},
        "2025/26")
    assert filters["season_label"] == "2025/26"          # chosen season wins
    assert "season_id" not in filters                    # stale season dropped (was the zero-rows cause)
    assert filters["organisation_id"] == "org-1"         # scope filters preserved
    assert kw == {"min_runs": 200}                       # qualification routed to the engine as a kwarg


def test_calculate_all_seasons_and_batch_confirm(conn):
    """Calculate every season in one pass, confirm several at once, and never re-record a season."""
    from onestats.domain.stats import saved_reports
    wid = _ws(conn, "AW ALL SEASONS")
    oid = _org(conn, wid)
    cid = competitions.create_competition(conn, wid, ACTOR, name="District League")
    competitions.create_season(conn, wid, ACTOR, cid, label="2021-22")
    competitions.create_season(conn, wid, ACTOR, cid, label="2022-23")
    competitions.create_season(conn, wid, ACTOR, cid, label="2023-24")
    sr = saved_reports.create(conn, wid, ACTOR, name="Runs", report="batting", config={})
    # Single version, report linked, effective from 2022-23 — the 2021-22 season is outside the range.
    d = definitions.create_definition(conn, wid, ACTOR, organisation_id=oid,
                                      official_name="Leading Run Scorer", award_kind="statistical",
                                      saved_report_id=sr["id"], effective_from_season="2022-23")
    did = UUID(d["id"])

    allc = candidates.calculate_all_seasons(conn, wid, did)
    labels = [s["season_label"] for s in allc["seasons"]]
    assert labels == ["2022-23", "2023-24"]          # 2021-22 excluded by effective range
    assert allc["official"] is False and allc["season_scoped"] is True
    assert all(s["already_recorded"] is False for s in allc["seasons"])

    # Confirm both seasons in one batch (explicit recipients — candidate data is not required to record).
    person = people.create_person(conn, wid, ACTOR, display_name="Top Bat")
    res = candidates.confirm_candidates_batch(conn, wid, ACTOR, did, selections=[
        {"season_label": "2022-23", "person_id": str(person)},
        {"season_label": "2023-24", "person_id": str(person)}])
    assert res["created_count"] == 2 and res["skipped_count"] == 0

    # Re-running shows both seasons recorded, and a re-confirm skips them (never double-records).
    allc2 = candidates.calculate_all_seasons(conn, wid, did)
    assert all(s["already_recorded"] and "Top Bat" in s["recorded_winners"] for s in allc2["seasons"])
    res2 = candidates.confirm_candidates_batch(conn, wid, ACTOR, did, selections=[
        {"season_label": "2022-23", "person_id": str(person)},
        {"season_label": "2023-24", "person_id": str(person)}])
    assert res2["created_count"] == 0 and res2["skipped_count"] == 2


def test_confirm_candidate_creates_unverified_presentation(conn):
    wid = _ws(conn, "AW CONFIRM")
    oid = _org(conn, wid)
    d = definitions.create_definition(conn, wid, ACTOR, organisation_id=oid, official_name="Batting Average",
                                      award_kind="statistical")
    person = people.create_person(conn, wid, ACTOR, display_name="Top Bat")
    pres = candidates.confirm_candidate(conn, wid, ACTOR, UUID(d["id"]), person_id=person,
                                        season_label="2023", statistical_achievement="avg 61.2")
    assert pres["determination_method"] == "statistical"
    assert pres["verification_status"] == "unverified"       # approval stays a human act
    assert pres["recipients"][0]["name"] == "Top Bat"
    with pytest.raises(ValueError, match="cannot_auto_verify"):
        candidates.confirm_candidate(conn, wid, ACTOR, UUID(d["id"]), person_id=person,
                                     verification_status="verified")


def test_premiership_cabinet_items_do_not_inflate_count(conn):
    """Master §9/§12: multiple recognition items on one premiership never inflate the premiership count."""
    wid = _ws(conn, "AW PREM")
    oid = _org(conn, wid)
    cid = competitions.create_competition(conn, wid, ACTOR, name="District League")
    tid = teams.create_team(conn, wid, ACTOR, organisation_id=oid, name="First XI")
    pid = conn.execute(text("INSERT INTO premiership(workspace_id, competition_id, outcome) "
                            "VALUES (:w,:c,'awarded') RETURNING id"), {"w": wid, "c": cid}).scalar_one()
    conn.execute(text("INSERT INTO premiership_team(workspace_id, premiership_id, team_id, role) "
                      "VALUES (:w,:p,:t,'winner')"), {"w": wid, "p": pid, "t": tid})
    for it in ("cup", "pennant", "medal"):
        premierships_cab.add_recognition_item(conn, wid, ACTOR, pid, item_type=it,
                                              is_primary=(it == "cup"))
    cab = premierships_cab.organisation_premierships(conn, wid, oid)
    assert cab["premiership_count"] == 1                     # ONE premiership despite 3 items
    assert len(cab["premierships"][0]["recognition_items"]) == 3
    assert cab["premierships"][0]["winning_teams"] == ["First XI"]
    assert cab["premierships"][0]["recognition_items"][0]["item_type"] == "cup"  # primary first


def test_heritage_story_and_awards_named_for(conn):
    """Master §11: a story may commemorate a person; that is NOT a win (separate 'named in honour' read)."""
    wid = _ws(conn, "AW HERITAGE")
    oid = _org(conn, wid)
    d = definitions.create_definition(conn, wid, ACTOR, organisation_id=oid,
                                      official_name="Terry Bond Batting Average Trophy")
    terry = people.create_person(conn, wid, ACTOR, display_name="Terry Bond")
    story = heritage.upsert_story(conn, wid, ACTOR, UUID(d["id"]), brief_story="Named for a club great.",
                                  commemorated_person_id=terry, relationship_type="in_honour_of")
    assert story["commemorated_person"] == "Terry Bond" and story["verification_status"] == "unverified"
    # Update is idempotent on the same award (one story per award).
    heritage.upsert_story(conn, wid, ACTOR, UUID(d["id"]), significance="Highest H&A average.")
    assert heritage.get_story(conn, wid, UUID(d["id"]))["brief_story"] == "Named for a club great."
    named = heritage.awards_named_for(conn, wid, terry)
    assert len(named) == 1 and named[0]["relationship_type"] == "in_honour_of"
    # Being commemorated is not a win: Terry's trophy cabinet is empty.
    assert cabinet.person_cabinet(conn, wid, terry)["total"] == 0


def test_cabinet_view_modes(conn):
    """Master §2/§9 viewing modes: most-decorated ranking, season grouping, chronological timeline."""
    wid = _ws(conn, "AW VIEWS")
    oid = _org(conn, wid)
    d = definitions.create_definition(conn, wid, ACTOR, organisation_id=oid, official_name="Clubman")
    star = people.create_person(conn, wid, ACTOR, display_name="Star")
    other = people.create_person(conn, wid, ACTOR, display_name="Other")
    for yr in (2018, 2019, 2020):
        presentations.create_presentation(conn, wid, ACTOR, organisation_id=oid, award_definition_id=d["id"],
                                           presentation_year=yr, date_precision="year",
                                           recipients=[{"person_id": star}])
    presentations.create_presentation(conn, wid, ACTOR, organisation_id=oid, award_definition_id=d["id"],
                                       presentation_year=2021, date_precision="year",
                                       recipients=[{"person_id": other}])
    md = cabinet.org_view(conn, wid, oid, mode="most_decorated")
    assert md["rows"][0]["name"] == "Star" and md["rows"][0]["awards"] == 3
    season = cabinet.org_view(conn, wid, oid, mode="season")
    assert {s["season"] for s in season["seasons"]} == {"2018", "2019", "2020", "2021"}
    timeline = cabinet.org_view(conn, wid, oid, mode="historical_timeline")
    assert [e["presentation_year"] for e in timeline["events"]] == [2018, 2019, 2020, 2021]


def test_public_export_excludes_unapproved_and_private(conn):
    """AT-22 / Master Part 20: the public bundle includes only public_visible records and no private
    fields; it never auto-publishes."""
    wid = _ws(conn, "AW PUBLISH")
    oid = _org(conn, wid)
    d = definitions.create_definition(conn, wid, ACTOR, organisation_id=oid, official_name="Best & Fairest")
    pub_person = people.create_person(conn, wid, ACTOR, display_name="Public Winner")
    priv_person = people.create_person(conn, wid, ACTOR, display_name="Private Winner")
    presentations.create_presentation(conn, wid, ACTOR, organisation_id=oid, award_definition_id=d["id"],
                                       presentation_year=2020, date_precision="year", public_visible=True,
                                       citation="Outstanding season", notes="internal admin note",
                                       recipients=[{"person_id": pub_person}])
    presentations.create_presentation(conn, wid, ACTOR, organisation_id=oid, award_definition_id=d["id"],
                                       presentation_year=2021, date_precision="year", public_visible=False,
                                       recipients=[{"person_id": priv_person}])
    exp = publish.public_export(conn, wid, oid)
    assert exp["auto_published"] is False
    board = exp["trophies"][0]["honour_board"]
    years = {b["presentation_year"] for b in board}
    assert years == {2020}                                   # only the public record
    assert "Public Winner" in board[0]["recipients"]
    # No private fields leaked anywhere in the bundle.
    import json as _json
    blob = _json.dumps(exp)
    assert "internal admin note" not in blob and "Private Winner" not in blob


def test_version_correction_is_in_place_not_a_rename(conn):
    """Master Part 4: a spelling correction edits the current version in place (no new version), whereas a
    rename creates a distinct historical version."""
    wid = _ws(conn, "AW CORRECT VER")
    oid = _org(conn, wid)
    d = definitions.create_definition(conn, wid, ACTOR, organisation_id=oid,
                                      official_name="Bating Average Award")  # typo
    did = UUID(d["id"])
    assert len(d["versions"]) == 1
    vid = UUID(d["versions"][0]["id"])
    # Correction: fix the spelling IN PLACE — still one version.
    definitions.correct_version(conn, wid, ACTOR, vid, official_name="Batting Average Award")
    after = definitions.get_definition(conn, did)
    assert len(after["versions"]) == 1 and after["current_name"] == "Batting Average Award"
    assert after["versions"][0]["change_type"] == "correction"
    # Rename: a NEW historical version.
    definitions.add_version(conn, wid, ACTOR, did, official_name="Terry Bond Batting Average Trophy",
                            change_type="rename")
    after2 = definitions.get_definition(conn, did)
    assert len(after2["versions"]) == 2
    assert [v["official_name"] for v in after2["versions"]] == \
        ["Batting Average Award", "Terry Bond Batting Average Trophy"]


def test_confirmed_candidate_writes_immutable_decision_snapshot(conn):
    """Master Part 14: confirming a calculated winner records an immutable decision snapshot; the
    discrepancy check re-evaluates without changing anything."""
    wid = _ws(conn, "AW SNAPSHOT")
    oid = _org(conn, wid)
    d = definitions.create_definition(conn, wid, ACTOR, organisation_id=oid, official_name="Batting Average",
                                      award_kind="statistical")
    person = people.create_person(conn, wid, ACTOR, display_name="Top Bat")
    pres = candidates.confirm_candidate(conn, wid, ACTOR, UUID(d["id"]), person_id=person,
                                        season_label="2023")
    snap = candidates.get_snapshot(conn, wid, UUID(pres["id"]))
    assert snap is not None and snap["selected_person_id"] == str(person)
    assert snap["method"] == "statistical" and snap["season_label"] == "2023"
    # No linked report → discrepancy check is honest (nothing to re-check), never mutates.
    disc = candidates.check_discrepancy(conn, wid, UUID(pres["id"]))
    assert disc["has_snapshot"] is True and disc["discrepancy"] is False


def test_workspace_isolation(conn):
    """AT-21: an award in one workspace is invisible from another (FORCE RLS)."""
    wid_a = _ws(conn, "AW WS A")
    oid_a = _org(conn, wid_a, "Org A")
    d = definitions.create_definition(conn, wid_a, ACTOR, organisation_id=oid_a, official_name="Secret Award")
    assert definitions.list_definitions(conn, wid_a) != []
    wid_b = _ws(conn, "AW WS B")                                 # switches the RLS GUC to B
    assert definitions.list_definitions(conn, wid_b) == []       # cannot see A's award
    assert definitions.get_definition(conn, d["id"]) is None


def test_trophy_photo_set_clear_surfaces_in_cabinet(conn):
    """A real photograph attached to an award surfaces as ``has_photo`` in the cabinet and reverts to the
    placeholder when cleared — the media asset itself is never destroyed (Master §6.8)."""
    wid = _ws(conn, "AW PHOTO")
    oid = _org(conn, wid)
    d = definitions.create_definition(conn, wid, ACTOR, organisation_id=oid, official_name="Robinson Medal")
    did = d["id"]
    # A media asset standing in for an uploaded photograph (no file IO in the unit test).
    aid = conn.execute(text(
        "INSERT INTO media_asset(workspace_id, storage_provider, storage_locator, content_type, kind, "
        "created_by) VALUES (:w,'internal','trophy/x.png','image/png','trophy_photo',:by) RETURNING id"),
        {"w": wid, "by": ACTOR}).scalar_one()
    # Before: cabinet reports no photo.
    assert any(t["id"] == did and t["has_photo"] is False
               for t in cabinet.organisation_cabinet(conn, wid, oid))
    # Attach the photograph.
    definitions.set_photo(conn, wid, ACTOR, UUID(did), aid)
    assert any(t["id"] == did and t["has_photo"] is True
               for t in cabinet.organisation_cabinet(conn, wid, oid))
    assert definitions.get_definition(conn, UUID(did))["photo_media_asset_id"] == str(aid)
    # The award photo also flows onto a player's win badge (honour board / player cabinet), not just the
    # org cabinet, so the player profile shows the real trophy instead of a placeholder.
    person = people.create_person(conn, wid, ACTOR, display_name="Medallist")
    presentations.create_presentation(conn, wid, ACTOR, organisation_id=oid, award_definition_id=UUID(did),
                                      presentation_year=2015, date_precision="year",
                                      recipients=[{"person_id": person}])
    badge = cabinet.person_cabinet(conn, wid, person)["presentations"][0]["trophy"]
    assert badge["has_image"] is True and badge["photo_definition_id"] == did and badge["asset_id"] is None
    detail = cabinet.trophy_detail(conn, wid, UUID(did))["presentations"][0]["trophy"]
    assert detail["has_image"] is True and detail["photo_definition_id"] == did
    # Clear → back to placeholder; the media asset still exists.
    definitions.clear_photo(conn, wid, ACTOR, UUID(did))
    assert definitions.get_definition(conn, UUID(did))["photo_media_asset_id"] is None
    assert conn.execute(text("SELECT 1 FROM media_asset WHERE id=:a"), {"a": aid}).scalar_one() == 1


def test_award_setup_fields_land_on_version(conn):
    """Award setup form path: criteria, sponsor, first-awarded season and a linked statistical report
    persist on the award's current version (create), and correct_version can re-link the report in place."""
    wid = _ws(conn, "AW SETUP")
    oid = _org(conn, wid)
    rid = conn.execute(text(
        "INSERT INTO saved_report(workspace_id, name, report, created_by) "
        "VALUES (:w,'Batting Average','batting_average',:by) RETURNING id"),
        {"w": wid, "by": ACTOR}).scalar_one()
    d = definitions.create_definition(
        conn, wid, ACTOR, organisation_id=oid, official_name="Terry Bond Batting Average",
        award_kind="statistical",
        qualification_criteria="Highest batting average in home & away matches, min 200 runs",
        sponsor="Terry Bond", effective_from_season="1994-95", effective_to_season="2019-20",
        saved_report_id=rid)
    cur = definitions.current_version(d["versions"])
    assert cur["qualification_criteria"].startswith("Highest batting average")
    assert cur["sponsor"] == "Terry Bond"
    assert cur["effective_from_season"] == "1994-95"
    assert cur["effective_to_season"] == "2019-20"
    assert cur["saved_report_id"] == str(rid)
    # "Still current": clear the end season in place (edit form sends "").
    definitions.correct_version(conn, wid, ACTOR, UUID(cur["id"]), effective_to_season="")
    assert (definitions.current_version(definitions.get_definition(conn, UUID(d["id"]))["versions"])
            ["effective_to_season"] or "") == ""
    # Edit-in-place can re-link the report without creating a new version.
    rid2 = conn.execute(text(
        "INSERT INTO saved_report(workspace_id, name, report, created_by) "
        "VALUES (:w,'Bowling Average','bowling_average',:by) RETURNING id"),
        {"w": wid, "by": ACTOR}).scalar_one()
    definitions.correct_version(conn, wid, ACTOR, UUID(cur["id"]), saved_report_id=rid2)
    assert (definitions.current_version(definitions.get_definition(conn, UUID(d["id"]))["versions"])
            ["saved_report_id"]) == str(rid2)
    assert len(definitions.get_definition(conn, UUID(d["id"]))["versions"]) == 1  # no new version


def test_per_period_trophy_style(conn):
    """A different trophy image per design period: a winner's year selects the image for its period."""
    wid = _ws(conn, "AW PERIODS")
    oid = _org(conn, wid)
    d = definitions.create_definition(conn, wid, ACTOR, organisation_id=oid, official_name="Club Champion")
    did = UUID(d["id"])
    p1 = design_periods.create_period(conn, wid, ACTOR, oid, name="1850-1900", start_year=1850, end_year=1900)
    p2 = design_periods.create_period(conn, wid, ACTOR, oid, name="1901-1920", start_year=1901, end_year=1920)

    def _photo(tag, pid):
        mid = conn.execute(text(
            "INSERT INTO media_asset(workspace_id, storage_provider, storage_locator, content_type, kind, "
            "created_by) VALUES (:w,'internal',:loc,'image/png','trophy_period_photo',:by) RETURNING id"),
            {"w": wid, "loc": f"trophy/{tag}.png", "by": ACTOR}).scalar_one()
        a = designs.create_photo_asset(conn, wid, ACTOR, organisation_id=oid, award_category="major",
                                       media_asset_id=mid, label=tag, design_period_id=UUID(pid))
        designs.assign_design(conn, wid, ACTOR, award_definition_id=did,
                              trophy_graphic_asset_id=UUID(a["id"]), design_period_id=UUID(pid))
        return a["id"]

    a1 = _photo("era1", p1["id"])
    a2 = _photo("era2", p2["id"])
    by_name = {x["period"]["name"]: x for x in designs.period_designs(conn, wid, oid, did)}
    assert by_name["1850-1900"]["has_image"] and by_name["1901-1920"]["has_image"]
    # A 1875 winner shows era1's image; a 1910 winner shows era2's — selected automatically by year.
    assert designs.resolve_design(conn, wid, oid, award_definition_id=did, category="major",
                                  presentation={"presentation_year": 1875})["asset"]["id"] == a1
    assert designs.resolve_design(conn, wid, oid, award_definition_id=did, category="major",
                                  presentation={"presentation_year": 1910})["asset"]["id"] == a2
    # Removing era2's image reverts that period (no longer has its own image).
    designs.remove_assignment(conn, wid, ACTOR, did, UUID(p2["id"]))
    assert {x["period"]["name"]: x["has_image"]
            for x in designs.period_designs(conn, wid, oid, did)}["1901-1920"] is False
    # Each individual win resolves its own era's trophy on the honour board / player cabinet.
    person = people.create_person(conn, wid, ACTOR, display_name="Old Timer")
    presentations.create_presentation(conn, wid, ACTOR, organisation_id=oid, award_definition_id=did,
                                      presentation_year=1875, date_precision="year",
                                      recipients=[{"person_id": person}])
    row = cabinet.trophy_detail(conn, wid, did)["presentations"][0]
    assert row["trophy"]["has_image"] is True and row["trophy"]["asset_id"] == a1
    pcab = cabinet.person_cabinet(conn, wid, person)
    assert pcab["presentations"][0]["trophy"]["asset_id"] == a1


def test_premiership_style_per_competition_grade(conn):
    """A premiership trophy image is stored per (competition, grade), read back, and cleared."""
    wid = _ws(conn, "AW PREM STYLE")
    oid = _org(conn, wid)
    mid = conn.execute(text(
        "INSERT INTO media_asset(workspace_id, storage_provider, storage_locator, content_type, kind, "
        "created_by) VALUES (:w,'internal','prem/a.png','image/png','premiership_photo',:by) RETURNING id"),
        {"w": wid, "by": ACTOR}).scalar_one()
    asset = designs.create_photo_asset(conn, wid, ACTOR, organisation_id=oid, award_category="premiership",
                                       media_asset_id=mid, label="A Grade")
    premierships_cab.set_style(conn, wid, ACTOR, oid, competition_id=None, grade_id=None,
                               trophy_graphic_asset_id=UUID(asset["id"]))
    got = premierships_cab._style_asset(conn, wid, oid, None, None)
    assert got and got["id"] == asset["id"] and got["asset_kind"] == "photograph"
    premierships_cab.clear_style(conn, wid, ACTOR, oid, competition_id=None, grade_id=None)
    assert premierships_cab._style_asset(conn, wid, oid, None, None) is None
    g = premierships_cab.grouped_premierships(conn, wid, oid)
    assert g["groups"] == [] and g["premiership_count"] == 0


def test_org_default_trophy_is_house_fallback(conn):
    """The organisation's default image shows for awards/premierships with no image of their own, but
    never overrides an award's own period/explicit image; premiership groups fall back to it too."""
    wid = _ws(conn, "AW ORG IMG")
    oid = _org(conn, wid)

    def _photo(tag):
        mid = conn.execute(text(
            "INSERT INTO media_asset(workspace_id, storage_provider, storage_locator, content_type, kind, "
            "created_by) VALUES (:w,'internal',:loc,'image/png','org_default_trophy',:by) RETURNING id"),
            {"w": wid, "loc": f"org/{tag}.png", "by": ACTOR}).scalar_one()
        return designs.create_photo_asset(conn, wid, ACTOR, organisation_id=oid,
                                          award_category="organisation", media_asset_id=mid, label=tag)

    house = _photo("house")
    designs.set_org_default(conn, wid, ACTOR, oid, trophy_graphic_asset_id=UUID(house["id"]))
    assert designs.org_default_asset(conn, wid, oid)["id"] == house["id"]

    # An award with no image of its own resolves to the house default (level organisation_default).
    d = definitions.create_definition(conn, wid, ACTOR, organisation_id=oid, official_name="Best Clubman")
    did = UUID(d["id"])
    r = designs.resolve_design(conn, wid, oid, award_definition_id=did, category="service",
                               presentation={"presentation_year": 1990})
    assert r["level"] == "organisation_default" and r["asset"]["id"] == house["id"]

    # An award's own explicit image still wins over the house default.
    own = _photo("own")
    designs.assign_design(conn, wid, ACTOR, award_definition_id=did, trophy_graphic_asset_id=UUID(own["id"]))
    r2 = designs.resolve_design(conn, wid, oid, award_definition_id=did, category="service",
                                presentation={"presentation_year": 1990})
    assert r2["level"] == "assignment" and r2["asset"]["id"] == own["id"]

    # A second award (no image) shows the house default on the cabinet honour board.
    d2 = definitions.create_definition(conn, wid, ACTOR, organisation_id=oid, official_name="Rookie")
    did2 = UUID(d2["id"])
    person = people.create_person(conn, wid, ACTOR, display_name="Newcomer")
    presentations.create_presentation(conn, wid, ACTOR, organisation_id=oid, award_definition_id=did2,
                                      presentation_year=1995, date_precision="year",
                                      recipients=[{"person_id": person}])
    row = cabinet.trophy_detail(conn, wid, did2)["presentations"][0]
    assert row["trophy"]["has_image"] is True and row["trophy"]["asset_id"] == house["id"]

    # A premiership group with no per-(competition, grade) style falls back to the house default.
    cid = competitions.create_competition(conn, wid, ACTOR, name="Saturday League")
    tid = teams.create_team(conn, wid, ACTOR, organisation_id=oid, name="First XI")
    pid = conn.execute(text("INSERT INTO premiership(workspace_id, competition_id, outcome) "
                            "VALUES (:w,:c,'awarded') RETURNING id"), {"w": wid, "c": cid}).scalar_one()
    conn.execute(text("INSERT INTO premiership_team(workspace_id, premiership_id, team_id, role) "
                      "VALUES (:w,:p,:t,'winner')"), {"w": wid, "p": pid, "t": tid})
    grp = premierships_cab.grouped_premierships(conn, wid, oid)["groups"][0]
    assert grp["has_image"] is True and grp["style_asset"]["id"] == house["id"]

    # Clearing the house default reverts those awards/premierships to no image.
    designs.clear_org_default(conn, wid, ACTOR, oid)
    assert designs.org_default_asset(conn, wid, oid) is None
    assert cabinet.trophy_detail(conn, wid, did2)["presentations"][0]["trophy"]["has_image"] is False
    assert premierships_cab.grouped_premierships(conn, wid, oid)["groups"][0]["has_image"] is False
