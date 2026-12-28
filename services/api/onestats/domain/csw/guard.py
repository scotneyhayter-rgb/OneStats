"""Publishing guard for licensed, non-distributable sources (CSW/TasStats).

``source_system='csw'`` marks licensed CSW/TasStats data. It may feed a workspace's OWN in-app
statistics, but it must NEVER be rendered into public (published) output. This module is the single
source of truth for *which* sources are non-publishable and the small predicates the publishing layer
uses to enforce that. The aggregate exclusion itself lives in the statistics engine
(:func:`onestats.domain.stats.engine.exclude_sources_from_public`), which the publishing layer enters
while building a public snapshot; these predicates cover the two direct-emission paths the engine scope
does not (a single match scorecard, and a player profile whose figures draw on a flagged source).
"""
from __future__ import annotations

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

# The CSW/TasStats source tag. Data imported from CSW carries this on every row it writes.
CSW_SOURCE = "csw"

# Sources whose data is licensed/third-party and must never reach public output. Kept as a tuple so
# the set can grow (e.g. other licensed feeds) without touching the publishing call sites.
NEVER_PUBLISH_SOURCES: tuple[str, ...] = (CSW_SOURCE,)


def match_source_system(conn: Connection, workspace_id: UUID, match_id: UUID) -> str | None:
    """The ``source_system`` of a match within the workspace, or ``None`` if unknown / not found."""
    return conn.execute(
        text("SELECT source_system FROM match WHERE id = :m AND workspace_id = :w"),
        {"m": match_id, "w": workspace_id},
    ).scalar_one_or_none()


def is_never_publish_match(conn: Connection, workspace_id: UUID, match_id: UUID) -> bool:
    """True when the match comes from a non-publishable (e.g. CSW) source."""
    return match_source_system(conn, workspace_id, match_id) in NEVER_PUBLISH_SOURCES


def person_has_never_publish_data(conn: Connection, workspace_id: UUID, person_id: UUID) -> bool:
    """True when the person appears (batting or bowling, including under a merged identity) in any
    match from a non-publishable source — i.e. their published profile could expose licensed data."""
    row = conn.execute(
        text(
            "SELECT 1 FROM match m WHERE m.workspace_id = :w AND m.source_system = ANY(:srcs) AND EXISTS ("
            "  SELECT 1 FROM innings i"
            "  LEFT JOIN batting_entry be ON be.innings_id = i.id"
            "  LEFT JOIN bowling_entry bo ON bo.innings_id = i.id"
            "  WHERE i.match_id = m.id AND ("
            "    be.person_id = :pid OR bo.person_id = :pid"
            "    OR be.person_id IN (SELECT id FROM person WHERE merged_into_id = :pid)"
            "    OR bo.person_id IN (SELECT id FROM person WHERE merged_into_id = :pid)"
            "  )"
            ") LIMIT 1"
        ),
        {"w": workspace_id, "srcs": list(NEVER_PUBLISH_SOURCES), "pid": person_id},
    ).first()
    return row is not None
