"""Load a parsed CSW scorecard into a workspace as an UNAPPROVED, ``source_system='csw'`` draft.

Mirrors the guarantees of the Wikipedia partial-scorecard importer
(:mod:`onestats.domain.intl.wikipedia_import`), writing through the existing domain services (never raw
SQL for entities) so the match enters the normal draft/verify flow:

  * **Draft / never auto-counted** — the match is created ``status='draft'`` and the import never calls
    ``set_approval``; it stays out of official statistics until a human verifies it.
  * **Private / licensed** — every row it writes is tagged ``source_system='csw'``; the publishing guard
    (:mod:`onestats.domain.csw.guard`) keeps that data out of all public output.
  * **Idempotent** — the match carries a stable ``source_ref``; re-importing REPLACES the previous
    unverified draft rather than duplicating it, and REFUSES to overwrite an already-verified match.
  * **Never auto-merges identities** — players/teams resolve by a CSW source identity (stable within the
    workspace) or are created fresh; an existing same-name person from another source is never merged,
    only surfaced as a weak duplicate-review for a human to resolve.
  * **Unknown stays unknown** — blank source fields are written as NULL, never 0; nothing is invented.
    Home/away is a positional placeholder (``home_away_known=false``) — CSW does not record it.
"""
from __future__ import annotations

import re
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

from onestats.domain import batting, bowling, matches, partnerships, people, person_resolution
from onestats.domain import innings as inn
from onestats.domain.csw.guard import CSW_SOURCE
from onestats.domain.csw.parser import CswBatting, CswMatch

_PROTECTED = matches.VERIFIED_STATUSES  # ("approved", "verified_partial")


def _norm(name: str) -> str:
    return re.sub(r"\s+", " ", (name or "").strip()).lower()


class _Resolver:
    """Resolves CSW team/player names to stable workspace identities (never cross-source auto-merge)."""

    def __init__(self, conn: Connection, workspace_id: UUID, actor: str) -> None:
        self.conn = conn
        self.workspace_id = workspace_id
        self.actor = actor
        self._teams: dict[str, UUID] = {}
        self._people: dict[str, UUID] = {}
        self.created: list[str] = []
        self.reviews_queued: list[str] = []
        # surname -> full name, for the match's known players. CSW writes dismissal/fall names as a
        # surname only (e.g. "b Zed"), while the batting/bowling lists carry the full name ("ZZ Zed");
        # this maps the short form back so the bowler/fielder resolves to the SAME person, not a duplicate.
        self.name_index: dict[str, str] = {}

    def player_token(self, token: str | None) -> UUID | None:
        """Resolve a dismissal/fall name token (often a bare surname) to a person via the match's name
        index, falling back to the token itself when it is unknown or ambiguous."""
        if not token:
            return None
        surname = _norm(token.split()[-1]) if token.split() else _norm(token)
        return self.person(self.name_index.get(surname, token.strip()))

    def team(self, name: str | None) -> UUID | None:
        if not name:
            return None
        key = _norm(name)
        if key in self._teams:
            return self._teams[key]
        hit = self.conn.execute(
            text("SELECT id FROM team WHERE workspace_id = :w AND source_system = :ss AND source_ref = :sr"),
            {"w": self.workspace_id, "ss": CSW_SOURCE, "sr": key},
        ).scalar_one_or_none()
        if hit is None:
            # a national/representative side; create its organisation + team, tagged csw (mirrors intl)
            org_id = self.conn.execute(
                text("INSERT INTO organisation(workspace_id, name, kind, source_system, source_ref) "
                     "VALUES (:w, :n, 'intl_team', :ss, :sr) RETURNING id"),
                {"w": self.workspace_id, "n": name.strip(), "ss": CSW_SOURCE, "sr": key},
            ).scalar_one()
            hit = self.conn.execute(
                text("INSERT INTO team(workspace_id, organisation_id, name, program, source_system, source_ref) "
                     "VALUES (:w, :o, :n, 'seniors', :ss, :sr) RETURNING id"),
                {"w": self.workspace_id, "o": org_id, "n": name.strip(), "ss": CSW_SOURCE, "sr": key},
            ).scalar_one()
        self._teams[key] = hit
        return hit

    def person(self, name: str | None, *, role: str = "player") -> UUID | None:
        if not name:
            return None
        key = _norm(name)
        if key in self._people:
            return self._people[key]
        hit = self.conn.execute(
            text("SELECT person_id FROM person_source_identity WHERE source_system = :ss AND source_ref = :sr"),
            {"ss": CSW_SOURCE, "sr": key},
        ).scalar_one_or_none()
        if hit is None:
            same_name = list(self.conn.execute(
                text("SELECT id FROM person WHERE workspace_id = :w AND lower(display_name) = :n "
                     "AND merged_into_id IS NULL"),
                {"w": self.workspace_id, "n": key},
            ).scalars().all())
            hit = people.create_person(self.conn, self.workspace_id, self.actor, display_name=name.strip(),
                                       roles=[role], source_system=CSW_SOURCE, source_ref=key)
            self.created.append(name.strip())
            # an existing same-name person from another source COULD be the same human — queue, never merge
            for other in same_name:
                person_resolution.create_review(
                    self.conn, self.workspace_id, self.actor, hit, other, confidence="weak",
                    evidence="shares a display name with a CSW-imported player",
                    notes="CSW import: possible same person — resolve before merging")
                self.reviews_queued.append(name.strip())
        self._people[key] = hit
        return hit


def _existing_match(conn: Connection, workspace_id: UUID, source_ref: str) -> dict[str, Any] | None:
    r = conn.execute(
        text("SELECT id, approval_status FROM match WHERE workspace_id = :w "
             "AND source_system = :ss AND source_ref = :sr"),
        {"w": workspace_id, "ss": CSW_SOURCE, "sr": source_ref},
    ).mappings().first()
    return dict(r) if r else None


def _team_captain_keeper(match: CswMatch, team: str) -> tuple[str | None, str | None]:
    """The captain (*) and keeper (+) for a side, taken from the batting markers across its innings."""
    captain = keeper = None
    for i in match.innings:
        if i.batting_team != team:
            continue
        for b in i.batting:
            if b.is_captain and captain is None:
                captain = b.name
            if b.is_keeper and keeper is None:
                keeper = b.name
    return captain, keeper


def _set_result(conn: Connection, workspace_id: UUID, actor: str, match_id: UUID,
                match: CswMatch, team_ids: dict[str, UUID], warnings: list[str]) -> None:
    outcome = match.result_outcome
    if outcome in ("draw", "tie", "no_result"):
        matches.set_result(conn, workspace_id, actor, match_id, result_type=outcome,
                           result_raw=match.result_raw)
        return
    if outcome == "win" and match.winner and match.winner in team_ids:
        teams = match.teams
        rt = "home_win" if teams and match.winner == teams[0] else "away_win"
        matches.set_result(conn, workspace_id, actor, match_id, result_type=rt,
                           won_by_team_id=team_ids[match.winner],
                           margin_runs=match.margin if match.margin_unit == "runs" else None,
                           margin_wickets=match.margin if match.margin_unit == "wickets" else None,
                           result_raw=match.result_raw)
    elif outcome == "win":
        warnings.append("result was a win but the winning side could not be matched to a team — left unset")


def _build_name_index(match: CswMatch) -> dict[str, str]:
    """Map each unambiguous surname to a full player name across the match's batting & bowling lists."""
    by_surname: dict[str, set[str]] = {}
    for line in match.innings:
        for nm in [b.name for b in line.batting] + [bw.name for bw in line.bowling]:
            parts = nm.split()
            if parts:
                by_surname.setdefault(_norm(parts[-1]), set()).add(nm.strip())
    return {s: next(iter(names)) for s, names in by_surname.items() if len(names) == 1}


def _write_batting(conn, workspace_id, actor, iid, b: CswBatting, res: _Resolver, source_ref: str) -> None:
    dt = b.dismissal_type
    bowler = res.player_token(b.bowler_name) if dt in batting.BOWLER_CREDIT else None
    fielder = res.player_token(b.fielder_name) if dt in batting.FIELDER_CREDIT else None
    batting.create_entry(
        conn, workspace_id, actor, innings_id=iid, person_id=res.person(b.name),
        batting_position=b.order, runs=b.runs, balls_faced=b.balls, fours=b.fours, sixes=b.sixes,
        minutes=b.minutes, dismissal_type=dt, dismissal_source_code=b.dismissal_raw,
        bowler_person_id=bowler, fielder_person_id=fielder,
        source_system=CSW_SOURCE, source_ref=source_ref)


def import_match(conn: Connection, workspace_id: UUID, actor: str, *, match: CswMatch,
                 source_ref: str | None = None, notes: str | None = None) -> dict[str, Any]:
    """Import (or re-import) one parsed CSW scorecard as an unapproved draft. Returns a summary with the
    match id, what happened, counts and any warnings. Never approves; never overwrites a verified match."""
    warnings: list[str] = list(match.warnings)
    ref = source_ref or (f"#{match.match_number}" if match.match_number else None)
    if not ref:
        raise ValueError("missing_source_ref")  # cannot import idempotently without a stable reference
    if len(match.teams) != 2:
        raise ValueError("both_teams_required")

    existing = _existing_match(conn, workspace_id, ref)
    if existing is not None and existing["approval_status"] in _PROTECTED:
        return {"status": "skipped_verified", "match_id": str(existing["id"]),
                "reason": "a verified scorecard already exists for this match; CSW import did not overwrite it."}
    if existing is not None:
        conn.execute(text("DELETE FROM match WHERE id = :id AND workspace_id = :w"),
                     {"id": existing["id"], "w": workspace_id})

    res = _Resolver(conn, workspace_id, actor)
    res.name_index = _build_name_index(match)
    team_ids = {name: res.team(name) for name in match.teams}

    detail_notes = [notes] if notes else []
    detail_notes.append("Imported from a CSW/TasStats scorecard export — licensed data, awaiting review.")
    for label, value in (("Class", match.class_label), ("Season", match.season), ("Venue", match.venue),
                         ("End date", match.end_date), ("Player of the match", match.player_of_match)):
        if value:
            detail_notes.append(f"{label}: {value}")
    if match.venue:
        warnings.append("venue recorded in notes only (CSW import does not resolve a venue record yet)")

    mid = matches.create_match(
        conn, workspace_id, actor, match_date=match.start_date,
        date_precision="exact" if match.start_date else "unknown",
        format=match.format_hint, status="draft", source_system=CSW_SOURCE, source_ref=ref,
        notes=" | ".join(detail_notes))

    for i, name in enumerate(match.teams):
        cap_name, keep_name = _team_captain_keeper(match, name)
        matches.set_team(conn, workspace_id, actor, mid, team_id=team_ids[name], is_home=(i == 0),
                         captain_person_id=res.person(cap_name) if cap_name else None,
                         wicketkeeper_person_id=res.person(keep_name) if keep_name else None)
    conn.execute(text("UPDATE match SET home_away_known = false WHERE id = :m"), {"m": mid})
    warnings.append("home/away is not recorded by CSW — stored as unknown and excluded from home/away splits")

    for line in match.innings:
        bteam = line.batting_team if line.batting_team in team_ids else None
        oteam = line.bowling_team if line.bowling_team in team_ids else None
        status = "declared" if line.declared else ("completed" if line.total_runs is not None else "unknown")
        ex = line.extras
        iid = inn.create_innings(
            conn, workspace_id, actor, match_id=mid, inns_number=line.sequence,
            batting_team_id=team_ids.get(bteam) if bteam else None,
            bowling_team_id=team_ids.get(oteam) if oteam else None,
            status=status,
            byes=ex.byes if ex else None, legbyes=ex.legbyes if ex else None,
            wides=ex.wides if ex else None, noballs=ex.noballs if ex else None,
            penalty=ex.penalty if ex else None,
            source_system=CSW_SOURCE, source_ref=ref)
        if line.total_runs is not None:
            wk = line.total_wickets if line.total_wickets is not None else (10 if line.all_out else None)
            inn.set_official_total(conn, workspace_id, actor, iid, total=line.total_runs, wickets=wk,
                                   reason="innings total from the CSW scorecard export")
        for b in line.batting:
            _write_batting(conn, workspace_id, actor, iid, b, res, ref)
        for bw in line.bowling:
            bowling.create_entry(
                conn, workspace_id, actor, innings_id=iid, person_id=res.person(bw.name),
                bowling_order=bw.order, overs_text=bw.overs_text, maidens=bw.maidens,
                runs_conceded=bw.runs, wickets=bw.wickets, wides=bw.wides, noballs=bw.noballs,
                source_system=CSW_SOURCE, source_ref=ref)
        for fw in line.fall:
            partnerships.create_fow(
                conn, workspace_id, actor, innings_id=iid, wicket_number=fw.wicket,
                team_score=fw.score, dismissed_person_id=res.player_token(fw.batter) if fw.batter else None,
                source_system=CSW_SOURCE, source_ref=ref)

    for idx, ump in enumerate(match.umpires):
        pid = res.person(ump, role="umpire")
        if pid is not None:
            matches.add_official(conn, workspace_id, actor, mid, person_id=pid, role="umpire", sort_order=idx)

    if match.toss_winner and match.toss_winner in team_ids:
        matches.set_toss(conn, workspace_id, actor, mid, toss_winner_team_id=team_ids[match.toss_winner])

    _set_result(conn, workspace_id, actor, mid, match, team_ids, warnings)

    return {
        "status": "updated" if existing is not None else "created",
        "match_id": str(mid), "approved": False, "source_system": CSW_SOURCE, "source_ref": ref,
        "innings": len(match.innings), "players_created": len(res.created),
        "identity_reviews_queued": len(res.reviews_queued), "warnings": warnings,
    }
