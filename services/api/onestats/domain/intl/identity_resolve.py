"""B4 — identity resolution for Wikipedia-sourced matches (International Men's Cricket).

Resolve the players and sides observed in a Wikipedia match box to STABLE OneStats identities, by the
strongest available evidence and NEVER by auto-merging two people who merely share a name. The safe
ladder (mirrors :mod:`onestats.domain.intl.cricsheet_import` so every source reconciles to the same
identity model):

  1. Wikidata Q-id — a cross-source stable identifier: resolve/create by it, confidently, no review.
  2. Wikipedia article title — stable WITHIN Wikipedia (e.g. "John Selby (cricketer)"): resolve/create by
     it. A different title is a different person, so no review between titles; but an existing same-NAME
     person that carries no stable id COULD be the same, so a weak duplicate-review is QUEUED for a human.
  3. Name + match context only — create a per-(match, name) person so re-import is idempotent, and QUEUE a
     duplicate-review against every existing same-name person. The import never merges them itself.

Teams resolve by Wikidata id or exact name, else a new national-side identity is created — an unknown
side is never merged into an existing differently-named one.

Nothing here merges identities; ambiguity always becomes a review item in the existing
``person_resolution`` queue, for a person to decide.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

from onestats.domain import people, person_resolution
from onestats.domain.intl.wikipedia_scorecard import PartialScorecard

WIKIDATA_SS = "wikidata"          # a Q-id — stable across sources
WIKIPEDIA_SS = "wikipedia"        # a Wikipedia article title — stable within Wikipedia
NAME_SS = "wiki-name"             # per-(match, name) fallback key — idempotent, never a cross-match merge


def _by_identity(conn: Connection, source_system: str, source_ref: str) -> UUID | None:
    return conn.execute(
        text("SELECT person_id FROM person_source_identity WHERE source_system = :ss AND source_ref = :sr"),
        {"ss": source_system, "sr": source_ref},
    ).scalar_one_or_none()


def _same_name_people(conn: Connection, workspace_id: UUID, name: str) -> list[UUID]:
    return list(conn.execute(
        text("SELECT id FROM person WHERE workspace_id = :w AND lower(display_name) = lower(:n) "
             "AND merged_into_id IS NULL"),
        {"w": workspace_id, "n": name},
    ).scalars().all())


@dataclass
class Resolution:
    created: list[str] = field(default_factory=list)          # names of newly-created people
    reviews_queued: list[str] = field(default_factory=list)   # names that raised a duplicate-review
    resolved: dict[str, str] = field(default_factory=dict)    # observed name -> person id (str)


def resolve_person(conn: Connection, workspace_id: UUID, actor: str, *, name: str, match_ref: str,
                   wikipedia_title: str | None = None, wikidata_qid: str | None = None,
                   resolution: Resolution) -> UUID:
    """Resolve one player name to a stable person id along the safe ladder above, recording any created
    person and any queued duplicate-review into ``resolution``. Never merges."""
    name = (name or "").strip()

    # 1. Wikidata id — strongest, cross-source.
    if wikidata_qid:
        hit = _by_identity(conn, WIKIDATA_SS, wikidata_qid)
        if hit is not None:
            resolution.resolved[name] = str(hit)
            return hit
        pid = people.create_person(conn, workspace_id, actor, display_name=name)
        people.add_source_identity(conn, workspace_id, actor, pid, source_system=WIKIDATA_SS,
                                   source_ref=wikidata_qid, source_display_name=name)
        if wikipedia_title:
            people.add_source_identity(conn, workspace_id, actor, pid, source_system=WIKIPEDIA_SS,
                                       source_ref=wikipedia_title, source_display_name=name)
        resolution.created.append(name)
        resolution.resolved[name] = str(pid)
        return pid

    # 2. Wikipedia article title — stable within Wikipedia.
    if wikipedia_title:
        hit = _by_identity(conn, WIKIPEDIA_SS, wikipedia_title)
        if hit is not None:
            resolution.resolved[name] = str(hit)
            return hit
        pid = people.create_person(conn, workspace_id, actor, display_name=name)
        people.add_source_identity(conn, workspace_id, actor, pid, source_system=WIKIPEDIA_SS,
                                   source_ref=wikipedia_title, source_display_name=name)
        resolution.created.append(name)
        # an existing same-name person without a stable id COULD be the same human — queue, don't merge
        for other in _same_name_people(conn, workspace_id, name):
            if other == pid:
                continue
            person_resolution.create_review(
                conn, workspace_id, actor, pid, other, confidence="weak",
                evidence=f"shares the name but one is linked to Wikipedia article '{wikipedia_title}'",
                notes="intl Wikipedia import: possible same player — resolve before merging")
            resolution.reviews_queued.append(name)
        resolution.resolved[name] = str(pid)
        return pid

    # 3. name + match context: idempotent per (match, name); queue review vs each existing same-name person.
    key = f"{match_ref}:{name.lower()}"
    hit = _by_identity(conn, NAME_SS, key)
    if hit is not None:
        resolution.resolved[name] = str(hit)
        return hit
    same_name = _same_name_people(conn, workspace_id, name)
    pid = people.create_person(conn, workspace_id, actor, display_name=name)
    people.add_source_identity(conn, workspace_id, actor, pid, source_system=NAME_SS,
                               source_ref=key, source_display_name=name)
    resolution.created.append(name)
    for other in same_name:
        person_resolution.create_review(
            conn, workspace_id, actor, pid, other, confidence="weak",
            evidence="shares a display name; the Wikipedia box carried no stable id for this player",
            notes="intl Wikipedia import: possible same player — resolve before merging")
        resolution.reviews_queued.append(name)
    resolution.resolved[name] = str(pid)
    return pid


def resolve_team(conn: Connection, workspace_id: UUID, actor: str, *, name: str,
                 resolution: Resolution) -> UUID:
    """Resolve a national side by exact (case-insensitive) name, else create a new side identity. Never
    merges an unknown side into an existing differently-named one."""
    name = (name or "").strip()
    row = conn.execute(
        text("SELECT id FROM team WHERE workspace_id = :w AND lower(name) = lower(:n) "
             "ORDER BY created_at LIMIT 1"),
        {"w": workspace_id, "n": name},
    ).scalar_one_or_none()
    if row is not None:
        return row
    oid = conn.execute(
        text("INSERT INTO organisation(workspace_id, name, kind) VALUES (:w, :n, 'intl_team') RETURNING id"),
        {"w": workspace_id, "n": name},
    ).scalar_one()
    tid = conn.execute(
        text("INSERT INTO team(workspace_id, organisation_id, name, program) "
             "VALUES (:w, :o, :n, 'seniors') RETURNING id"),
        {"w": workspace_id, "o": oid, "n": name},
    ).scalar_one()
    resolution.created.append(name)
    return tid


def resolve_scorecard_identities(conn: Connection, workspace_id: UUID, actor: str, *,
                                 card: PartialScorecard, match_ref: str,
                                 wikidata_qids: dict[str, str] | None = None) -> Resolution:
    """Resolve every side and named player in a partial scorecard. ``wikidata_qids`` optionally maps a
    (lowercased) player name to a known Q-id. Returns a :class:`Resolution` report — created people, any
    queued reviews, and the name→person map — having merged nothing."""
    res = Resolution()
    qids = {k.lower(): v for k, v in (wikidata_qids or {}).items()}
    team_ids = {t: str(resolve_team(conn, workspace_id, actor, name=t, resolution=res)) for t in card.teams}
    res.resolved.update({f"team:{t}": tid for t, tid in team_ids.items()})

    def _player(name: str) -> None:
        if not name:
            return
        resolve_person(conn, workspace_id, actor, name=name, match_ref=match_ref,
                       wikipedia_title=card.person_links.get(name.lower()) if card.person_links else None,
                       wikidata_qid=qids.get(name.lower()), resolution=res)

    for inn in card.innings:
        if inn.top_scorer:
            _player(inn.top_scorer.get("name"))
        if inn.top_bowler:
            _player(inn.top_bowler.get("name"))
    return res
