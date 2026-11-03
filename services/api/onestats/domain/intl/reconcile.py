"""B3 — multi-source reconciliation with fact-level provenance (International Men's Cricket).

Takes the PARTIAL scorecards that B2 extracts from different allow-listed sources for ONE indexed match
and records each material fact as a per-source CLAIM against a single draft match, reusing the existing
field-level provenance model (:mod:`onestats.domain.research.provenance`) and source registry
(:mod:`onestats.domain.research.sources`). There is no second provenance engine.

The honesty rules are the whole point:
  * Every fact is attributed to its source; multiple sources' claims are all kept.
  * When sources disagree on a field, the disagreement is SURFACED (``field_conflicts``) and routed to
    review — never averaged, picked or auto-resolved here. Acceptance is a human decision (B7/approval).
  * A value that is unknown, assumed (e.g. batting team by alternation) or ambiguous (an unorientable
    "X/Y" total) is recorded with its raw text but NO normalised value, so it is preserved and visible
    yet never silently creates or wins a conflict.
  * Confidence is a bounded hint (never 1.0): a lone source is modest; agreement across >= 2 sources
    raises it, but extraction is never certainty.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from onestats.domain.research import provenance, sources
from onestats.domain.intl.wikipedia_scorecard import PartialScorecard

# A bounded per-source base confidence for a Wikipedia-derived fact (a hint, not a claim of truth).
BASE_CONFIDENCE = {"wikipedia": 0.5, "wikidata": 0.5, "trove": 0.45}
DEFAULT_BASE_CONFIDENCE = 0.4
MAX_CONFIDENCE = 0.9      # extraction/agreement is never certainty


@dataclass(slots=True)
class Fact:
    field_path: str
    claimed_value: str | None      # the raw observation (always kept for provenance)
    normalised_value: str | None   # canonical form for comparison; None = don't auto-compare (unknown/
    #                                assumed/ambiguous — preserved but never creates or wins a conflict)
    note: str | None = None


def _norm_result(result: dict[str, Any] | None) -> str | None:
    if not result:
        return None
    return f"{result.get('outcome')}|{result.get('margin')}|{result.get('unit')}"


def scorecard_facts(card: PartialScorecard) -> list[Fact]:
    """The material facts of a partial scorecard as per-field claims. PURE (no DB) so the field scheme is
    unit-testable. Unknown/assumed/ambiguous values are recorded with their raw text but ``normalised_value
    = None`` so they are preserved without fabricating a comparable value."""
    facts: list[Fact] = []
    if card.venue:
        facts.append(Fact("venue", card.venue, card.venue.strip().lower()))
    if card.result:
        facts.append(Fact("result", str(card.result.get("text") or card.result), _norm_result(card.result)))
    if card.start_date and card.date_precision == "exact":
        facts.append(Fact("start_date", card.start_date, card.start_date))
    elif card.start_date:
        facts.append(Fact("start_date", card.start_date,
                          None, note=f"date precision is '{card.date_precision}', not exact"))
    for inn in card.innings:
        p = f"innings.{inn.sequence}"
        if inn.total_ambiguous:
            facts.append(Fact(f"{p}.total", inn.raw_total, None,
                              note="runs/wickets orientation ambiguous — review"))
        else:
            if inn.runs is not None:
                facts.append(Fact(f"{p}.runs", str(inn.runs), str(inn.runs)))
            if inn.wickets is not None:
                facts.append(Fact(f"{p}.wickets", str(inn.wickets), str(inn.wickets)))
        if inn.batting_team:
            facts.append(Fact(f"{p}.batting_team", inn.batting_team,
                              None if inn.batting_team_assumed else inn.batting_team.strip().lower(),
                              note="batting team ASSUMED by alternation" if inn.batting_team_assumed else None))
        if inn.top_scorer:
            facts.append(Fact(f"{p}.top_scorer", f"{inn.top_scorer['name']} {inn.top_scorer['runs']}",
                              f"{inn.top_scorer['name'].strip().lower()}|{inn.top_scorer['runs']}"))
        if inn.top_bowler:
            tb = inn.top_bowler
            facts.append(Fact(f"{p}.top_bowler", f"{tb['name']} {tb['wickets']}/{tb['runs']}",
                              f"{tb['name'].strip().lower()}|{tb['wickets']}/{tb['runs']}"))
    return facts


def register_wikipedia_source(conn, workspace_id: UUID, actor: str, *, url: str,
                              title: str) -> dict[str, Any]:
    """Register (idempotently, by URL) a Wikipedia page as a research source so its claims carry a
    source id. CC BY-SA licence and the URL are recorded for attribution."""
    from sqlalchemy import text as _text
    # explicit idempotency by URL so a re-run reconciles to the same source instead of duplicating it
    existing = conn.execute(
        _text("SELECT id FROM research_source WHERE workspace_id = :w AND original_url = :u LIMIT 1"),
        {"w": workspace_id, "u": url},
    ).scalar_one_or_none()
    if existing is not None:
        return sources.get_source(conn, existing)
    return sources.create_source(
        conn, workspace_id, actor, title=title[:200], source_type="archived_website",
        original_url=url, copyright_status="CC BY-SA",
        usage_restrictions="Wikipedia text is CC BY-SA; attribute and share-alike.",
        notes="Imported by the intl reconstruction engine (B3).")


def record_scorecard_claims(conn, workspace_id: UUID, actor: str, *, match_id: UUID,
                            source_id: UUID, card: PartialScorecard,
                            source_system: str = "wikipedia") -> dict[str, Any]:
    """Record every fact of ``card`` as a per-source claim against ``match_id``. Does NOT accept, merge
    or resolve anything — it only lays down attributed claims so conflicts can surface for review."""
    base = BASE_CONFIDENCE.get(source_system, DEFAULT_BASE_CONFIDENCE)
    recorded = 0
    for f in scorecard_facts(card):
        provenance.record_claim(
            conn, workspace_id, actor, match_id=match_id, field_path=f.field_path, source_id=source_id,
            claimed_value=f.claimed_value, normalised_value=f.normalised_value,
            confidence=(base if f.normalised_value is not None else None))
        recorded += 1
    return {"match_id": str(match_id), "source_id": str(source_id), "claims_recorded": recorded,
            "source_system": source_system}


def reconcile(conn, workspace_id: UUID, match_id: UUID) -> dict[str, Any]:
    """The reconciliation VIEW for one match: which fields are agreed, which are in conflict (surfaced for
    review, never resolved), and a bounded confidence per agreed field. Read-only — a pure report."""
    all_claims = provenance.list_for_match(conn, workspace_id, match_id)
    conflicts = provenance.field_conflicts(conn, workspace_id, match_id)
    conflict_paths = {c["field_path"] for c in conflicts}
    # group live, comparable claims by field
    by_field: dict[str, list[dict[str, Any]]] = {}
    for c in all_claims:
        if c["status"] in ("claimed", "accepted") and c["normalised_value"] is not None:
            by_field.setdefault(c["field_path"], []).append(c)
    agreed: list[dict[str, Any]] = []
    for path, claims in by_field.items():
        if path in conflict_paths:
            continue
        n_sources = len({str(c["source_id"]) for c in claims})
        # a bounded confidence: a lone source stays modest; >=2 agreeing sources raise it, capped.
        conf = min(MAX_CONFIDENCE, max((c["confidence"] or 0.0) for c in claims) + 0.2 * (n_sources - 1))
        agreed.append({"field_path": path, "value": claims[0]["normalised_value"],
                       "sources": n_sources, "confidence": round(conf, 3)})
    return {"match_id": str(match_id), "agreed_fields": sorted(agreed, key=lambda a: a["field_path"]),
            "conflicts": conflicts, "conflict_count": len(conflicts),
            "needs_review": len(conflicts) > 0}
