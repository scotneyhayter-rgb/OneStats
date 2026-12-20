"""B5 — map a Wikipedia PARTIAL scorecard onto the OneStats scorecard tables as an UNAPPROVED draft.

Takes a :class:`PartialScorecard` (B2), resolves identities (B4), records fact-level provenance (B3),
and writes a match + innings + the batting/bowling entries we actually have onto the existing domain
(``match``/``innings``/``batting_entry``/``bowling_entry``), reusing the exact guarantees of the
Cricsheet importer:

  * Idempotent: the match carries ``source_system='wikipedia'`` + a stable source_ref, so re-importing
    the same match REPLACES the previous (unverified) draft rather than duplicating it.
  * Never overwrite verified work: if the existing match is already approved/verified, the import is
    SKIPPED and flagged — lower-quality partial data never clobbers a confirmed scorecard; a proposed
    amendment is surfaced instead.
  * Never auto-counted: the match is left a DRAFT / UNAPPROVED, so it does not enter official statistics
    until a person verifies it.
  * Honestly partial: only the innings total (via the official-total override, which exists for exactly
    this "known total the partial card cannot reproduce" case) and the one known top batter / bowler per
    innings are written — the rest is left unknown, never fabricated. Overs are converted with the
    caller's balls-per-over (6- vs 8-ball eras), and the raw overs text is preserved.
  * Home/away is unknown (Wikipedia boxes do not record it): a positional placeholder satisfies the
    one-home/one-away constraint but ``home_away_known`` is set false so stats exclude home/away splits.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

from onestats.domain import batting, bowling, matches
from onestats.domain import innings as inn
from onestats.domain.intl import identity_resolve, match_index, reconcile
from onestats.domain.intl.wikipedia_scorecard import PartialScorecard, _overs_to_balls

SOURCE_SYSTEM = "wikipedia"
_PROTECTED = ("approved", "verified")


def _existing_match(conn: Connection, workspace_id: UUID, source_ref: str) -> dict[str, Any] | None:
    r = conn.execute(
        text("SELECT id, approval_status FROM match WHERE workspace_id = :w "
             "AND source_system = :ss AND source_ref = :sr"),
        {"w": workspace_id, "ss": SOURCE_SYSTEM, "sr": source_ref},
    ).mappings().first()
    return dict(r) if r else None


def _set_result(conn: Connection, workspace_id: UUID, actor: str, match_id: UUID,
                card: PartialScorecard, teams: list[str], team_ids: dict[str, UUID],
                warnings: list[str]) -> None:
    r = card.result
    if not r:
        return
    outcome = r.get("outcome")
    if outcome in ("draw", "tie", "no_result"):
        matches.set_result(conn, workspace_id, actor, match_id,
                           result_type={"draw": "draw", "tie": "tie", "no_result": "no_result"}[outcome],
                           result_raw=str(r.get("text")))
        return
    if outcome == "win":
        winner = r.get("winner")
        margin = r.get("margin")
        unit = r.get("unit")
        if winner and winner in team_ids:
            # home/away is a positional placeholder only (home_away_known=false), mirroring Cricsheet
            rt = "home_win" if teams and winner == teams[0] else "away_win"
            matches.set_result(conn, workspace_id, actor, match_id, result_type=rt,
                               won_by_team_id=team_ids[winner],
                               margin_runs=margin if unit == "runs" else None,
                               margin_wickets=margin if unit == "wickets" else None,
                               result_raw=str(r.get("text")))
        else:
            warnings.append("result is a win but the winning side was not parsed from the source — "
                            "result left unset for review")


def import_partial_scorecard(conn: Connection, workspace_id: UUID, actor: str, *,
                             card: PartialScorecard, format: str, source_ref: str,
                             source_url: str | None = None, source_title: str | None = None,
                             balls_per_over: int = 6, official_status: str = "candidate",
                             wikidata_qids: dict[str, str] | None = None) -> dict[str, Any]:
    """Import (or re-import) one Wikipedia partial scorecard as an unapproved draft. Returns a summary
    with the match id, what happened, identity/review counts, and any warnings."""
    warnings: list[str] = list(card.warnings)
    existing = _existing_match(conn, workspace_id, source_ref)
    if existing is not None and existing["approval_status"] in _PROTECTED:
        return {"status": "skipped_verified", "match_id": str(existing["id"]),
                "reason": "an approved/verified scorecard already exists for this match; not overwriting "
                          "with partial Wikipedia data (flagged as a proposed amendment for review)."}
    if existing is not None:
        conn.execute(text("DELETE FROM match WHERE id = :id AND workspace_id = :w"),
                     {"id": existing["id"], "w": workspace_id})

    # B4: resolve sides + named players (never merges; ambiguity -> review queue)
    res = identity_resolve.resolve_scorecard_identities(conn, workspace_id, actor, card=card,
                                                        match_ref=source_ref, wikidata_qids=wikidata_qids)
    team_ids: dict[str, UUID] = {t: UUID(res.resolved[f"team:{t}"]) for t in card.teams}

    mid = matches.create_match(
        conn, workspace_id, actor, match_date=card.start_date or None,
        date_precision=card.date_precision if card.start_date else "unknown", format=format,
        status="draft", source_system=SOURCE_SYSTEM, source_ref=source_ref,
        notes="Partial scorecard reconstructed from Wikipedia — awaiting review.")
    for i, name in enumerate(card.teams):
        matches.set_team(conn, workspace_id, actor, mid, team_id=team_ids[name], is_home=(i == 0))
    if len(card.teams) == 2:
        conn.execute(text("UPDATE match SET home_away_known = false WHERE id = :m"), {"m": mid})
        warnings.append("home/away not provided by the source — stored as unknown and excluded from splits")

    def person(name: str | None) -> UUID | None:
        if not name:
            return None
        pid = res.resolved.get(name)
        if pid is None:  # a player not pre-resolved (e.g. appears only here) — resolve now, safely
            identity_resolve.resolve_person(conn, workspace_id, actor, name=name, match_ref=source_ref,
                                            wikipedia_title=card.person_links.get(name.lower()),
                                            wikidata_qid=(wikidata_qids or {}).get(name.lower()),
                                            resolution=res)
            pid = res.resolved.get(name)
        return UUID(pid) if pid else None

    for line in card.innings:
        batting_team = line.batting_team if line.batting_team in team_ids else None
        bowling_team = next((t for t in card.teams if t != batting_team), None) if batting_team else None
        status = "completed" if (line.runs is not None and not line.total_ambiguous) else "unknown"
        iid = inn.create_innings(
            conn, workspace_id, actor, match_id=mid, inns_number=line.sequence,
            batting_team_id=team_ids.get(batting_team) if batting_team else None,
            bowling_team_id=team_ids.get(bowling_team) if bowling_team else None,
            status=status, source_system=SOURCE_SYSTEM, source_ref=source_ref,
            notes=("batting side ASSUMED by alternation" if line.batting_team_assumed else None))
        # the source-known total the partial card cannot reproduce from entries -> official override
        if line.runs is not None and not line.total_ambiguous:
            inn.set_official_total(conn, workspace_id, actor, iid, total=line.runs, wickets=line.wickets,
                                   reason="innings total from the Wikipedia match box (partial card; "
                                          "full batting detail not available)",
                                   evidence=source_url)
        if line.top_scorer:
            batting.create_entry(
                conn, workspace_id, actor, innings_id=iid, person_id=person(line.top_scorer["name"]),
                runs=line.top_scorer.get("runs"), balls_faced=line.top_scorer.get("balls"),
                dismissal_type=("not_out" if line.top_scorer.get("not_out") else None),
                source_system=SOURCE_SYSTEM, source_ref=source_ref,
                notes="notable scorer from the Wikipedia match box (not the full batting card)")
        if line.top_bowler:
            tb = line.top_bowler
            batting_entry_overs = tb.get("overs")
            bowling.create_entry(
                conn, workspace_id, actor, innings_id=iid, person_id=person(tb["name"]),
                overs_text=batting_entry_overs,
                legal_balls=_overs_to_balls(batting_entry_overs, balls_per_over=balls_per_over),
                runs_conceded=tb.get("runs"), wickets=tb.get("wickets"),
                source_system=SOURCE_SYSTEM, source_ref=source_ref,
                notes="notable bowler from the Wikipedia match box (not the full bowling card)")

    _set_result(conn, workspace_id, actor, mid, card, card.teams, team_ids, warnings)

    # B3: record fact-level provenance against this match, from the registered source
    claims_recorded = 0
    if source_url:
        src = reconcile.register_wikipedia_source(conn, workspace_id, actor, url=source_url,
                                                  title=source_title or source_ref)
        rep = reconcile.record_scorecard_claims(conn, workspace_id, actor, match_id=mid,
                                                source_id=src["id"], card=card)
        claims_recorded = rep["claims_recorded"]

    # match-index: register + link (only a 'recognised' entry is importable; else held for review)
    entry = match_index.register(
        conn, workspace_id, actor, format=format, source_refs={SOURCE_SYSTEM: source_ref},
        official_status=official_status, start_date=card.start_date or None,
        date_precision=card.date_precision if card.start_date else "unknown",
        team_a=(card.teams[0] if card.teams else None),
        team_b=(card.teams[1] if len(card.teams) > 1 else None), venue_name=card.venue)
    indexed = False
    if entry["official_status"] == "recognised":
        match_index.link_match(conn, workspace_id, actor, entry["id"], mid)
        indexed = True
    else:
        warnings.append(f"match-index entry is '{entry['official_status']}', not linked (held for review)")

    return {
        "status": "updated" if existing is not None else "created",
        "match_id": str(mid), "index_entry_id": str(entry["id"]), "indexed": indexed,
        "approved": False, "partial": True, "innings": len(card.innings),
        "players_created": len(res.created), "identity_reviews_queued": len(res.reviews_queued),
        "provenance_claims": claims_recorded, "warnings": warnings,
    }
