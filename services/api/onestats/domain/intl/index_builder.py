"""B1 — the Wikipedia/Wikidata match-INDEX builder (International Men's Cricket, pre-2005 gap).

Establishes the authoritative "what matches are *expected* to exist" register for men's internationals
— Tests (1877→), ODIs (1971→), T20Is (2005→) — from the only LEGITIMATELY retrievable sources that
actually enumerate matches, and reconciles it against the already-imported Cricsheet drafts so the
"missing" set (indexed-but-no-scorecard) is computed from real rows, never guessed.

Ground truth, honestly:
  * Wikipedia's ``{{Test match}}`` / ``{{Limited Overs International}}`` boxes (one ``vevent`` table per
    match, reached from the "International cricket in <year>" season article → each tour/series article)
    are the per-match enumeration unit. They give provisional sides / date / venue / a partial scorecard.
  * Wikidata does NOT enumerate individual historical matches (only a few hundred match items exist), so
    it is used here as an INDEPENDENT count cross-check for a (format, period) and for stable entity ids
    — never as the match list. A count is recorded as ``expected`` ONLY when >= 2 sources AGREE on it
    (:func:`reconcile_expected`); any disagreement leaves the count unknown (NULL) and is reported.

Non-negotiables honoured here:
  * Fetch allow-list is enforced fail-closed via :mod:`onestats.domain.intl.sources` BEFORE any request;
    a benchmark/proprietary host (ESPNcricinfo, CricketStatz) is never fetched. An ESPNcricinfo scorecard
    id seen in a page is STORED as a cross-reference only (storing an id is not retrieval).
  * Every registered entry is provisional and defaults to ``candidate`` (held for research, never
    auto-imported); nothing here approves or counts anything.
  * Fetched bytes are DATA — parsed, never executed or treated as instructions.
  * Unknown is never zero; disagreements are reported, never silently resolved; identities are left as
    provisional labels (resolution + merge-review is B4's job, never automatic here).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any
from urllib.parse import quote, unquote, urlsplit
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

from onestats.domain.intl import match_index, sources
from onestats.domain.research import webextract
from onestats.domain.research.webfetch import Fetcher

WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"
WIKIDATA_SPARQL = "https://query.wikidata.org/sparql"
WIKIDATA_API = "https://www.wikidata.org/w/api.php"

# When men's internationals in each format began — the index never indexes a format before its first
# match (an honest lower bound, not a claim of completeness after it).
FORMAT_EPOCH = {"test": 1877, "odi": 1971, "t20i": 2005}

_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
_DMY_RE = re.compile(r"\b(\d{1,2})\s+([A-Za-z]{3,9})\.?\s+(\d{4})\b")
_MY_RE = re.compile(r"\b([A-Za-z]{3,9})\.?\s+(\d{4})\b")
_NUM_RE = re.compile(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b")
_YEAR_RE = re.compile(r"\b((?:18|19|20)\d{2})\b")


# --- fetch guard: legitimate sources only, fail closed -------------------------------------------

class SourceNotAllowed(RuntimeError):
    """A retrieval was attempted against a host that is not on the agreed fetch allow-list."""


def _host(url: str) -> str | None:
    try:
        return urlsplit(url).hostname
    except ValueError:
        return None


def guarded_fetch(fetcher: Fetcher, url: str):
    """Fetch ``url`` ONLY if its host is allow-listed (:func:`sources.is_fetchable`). This is a second,
    explicit gate on top of the fetcher's SSRF hardening, so the index builder can never be steered to a
    benchmark/proprietary host even by a link found in fetched content."""
    h = _host(url)
    if not h or not sources.is_fetchable(h):
        raise SourceNotAllowed(f"host {h!r} is not on the fetch allow-list")
    return fetcher.fetch(url, _robots_check=False)  # programmatic APIs below; not crawlable pages


# --- Wikipedia retrieval --------------------------------------------------------------------------

def season_article_title(year: int) -> str:
    return f"International cricket in {year}"


def wikipedia_parse_html(fetcher: Fetcher, title: str) -> str | None:
    """Rendered HTML of a Wikipedia article via the MediaWiki ``parse`` API (follows redirects). None on
    any failure or a missing page — honest: no page, no fabricated content."""
    url = (f"{WIKIPEDIA_API}?action=parse&prop=text&format=json&redirects=1&page={quote(title)}")
    r = guarded_fetch(fetcher, url)
    if not r.ok or not r.text:
        return None
    try:
        data = json.loads(r.text)
    except (ValueError, TypeError):
        return None
    if "error" in data:
        return None
    return (((data.get("parse") or {}).get("text") or {}).get("*")) or None


def wikipedia_exists(fetcher: Fetcher, titles: list[str]) -> dict[str, bool]:
    """Which of ``titles`` exist on Wikipedia (batched). Missing pages map to False (not an error)."""
    if not titles:
        return {}
    url = (f"{WIKIPEDIA_API}?action=query&format=json&redirects=1&titles="
           f"{quote('|'.join(titles[:50]))}")
    r = guarded_fetch(fetcher, url)
    out = {t: False for t in titles}
    if not r.ok or not r.text:
        return out
    try:
        pages = json.loads(r.text)["query"]["pages"]
    except (ValueError, TypeError, KeyError):
        return out
    for p in pages.values():
        title = p.get("title")
        if title is not None:
            out[title] = "missing" not in p
    return out


# a wiki link to a tour/series article worth following from a season page (bilateral tours and series)
_SERIES_LINK_RE = re.compile(
    r"/wiki/([^\"'#]*(?:cricket_team_in_|_cricket_tour_of_|_Tri-Series|_Test_series|"
    r"_ODI_series|_T20I_series|_Trophy|_Cup|_in_\d{4})[^\"'#]*)", re.IGNORECASE)


def parse_season_series_links(html: str) -> list[str]:
    """From a season article's HTML, the de-duplicated tour/series article TITLES it links to. These are
    where the per-match boxes live. We only follow intra-wiki article links (namespace 0)."""
    soup = webextract._soup(html)
    if soup is None:
        return []
    titles: list[str] = []
    seen: set[str] = set()
    for a in soup.find_all("a", href=True):
        m = _SERIES_LINK_RE.search(a["href"])
        if not m:
            continue
        raw = unquote(m.group(1))                 # decode %E2%80%93 etc. to the real title
        if ":" in raw.split("/")[0]:  # skip File:/Category:/Template: etc.
            continue
        title = raw.replace("_", " ").strip()
        key = title.lower()
        # a season article links to adjacent seasons; those are not series pages (no match boxes) — skip
        # them so we don't waste fetches following the season chain.
        if key.startswith("international cricket in "):
            continue
        if title and key not in seen:
            seen.add(key)
            titles.append(title)
    return titles


# --- Wikidata (independent count cross-check only) ------------------------------------------------

def wikidata_sparql(fetcher: Fetcher, query: str) -> dict[str, Any] | None:
    """Run a SPARQL query against the Wikidata Query Service. None on any failure (never fabricates)."""
    url = f"{WIKIDATA_SPARQL}?format=json&query={quote(query)}"
    r = guarded_fetch(fetcher, url)
    if not r.ok or not r.text:
        return None
    try:
        return json.loads(r.text)
    except (ValueError, TypeError):
        return None


def wikidata_match_count(fetcher: Fetcher, format: str, year_from: int, year_to: int) -> int | None:
    """An INDEPENDENT count of cricket-match items Wikidata records in a window, as a cross-check for the
    expected total. Returns None when the query fails. NOTE: Wikidata's per-match coverage is sparse, so
    this is only a corroborating signal where it genuinely agrees — never the match enumeration itself."""
    q = (
        "SELECT (COUNT(DISTINCT ?m) AS ?n) WHERE {\n"
        "  ?m wdt:P31 wd:Q56850939 .\n"               # instance of: cricket match
        "  ?m wdt:P585 ?d .\n"                         # point in time
        f"  FILTER(YEAR(?d) >= {int(year_from)} && YEAR(?d) <= {int(year_to)})\n"
        "}"
    )
    data = wikidata_sparql(fetcher, q)
    if not data:
        return None
    try:
        return int(data["results"]["bindings"][0]["n"]["value"])
    except (KeyError, IndexError, ValueError, TypeError):
        return None


# --- date parsing (provisional; unknown stays unknown) -------------------------------------------

def parse_box_date(strings: list[str]) -> tuple[str | None, str]:
    """Best provisional (ISO date, precision) from a match box's observed date strings. Returns
    (None, 'unknown') when nothing parses, (date, 'exact') for a full day, else (first-of-period, 'month'
    /'year'). We never invent a day/month we did not see."""
    for s in strings:
        m = _DMY_RE.search(s)
        if m and m.group(2)[:3].lower() in _MONTHS:
            try:
                return date(int(m.group(3)), _MONTHS[m.group(2)[:3].lower()], int(m.group(1))).isoformat(), "exact"
            except ValueError:
                continue
        m = _NUM_RE.search(s)
        if m:
            try:
                return date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat(), "exact"
            except ValueError:
                continue
    for s in strings:
        m = _MY_RE.search(s)
        if m and m.group(1)[:3].lower() in _MONTHS:
            try:
                return date(int(m.group(2)), _MONTHS[m.group(1)[:3].lower()], 1).isoformat(), "month"
            except ValueError:
                continue
    for s in strings:
        m = _YEAR_RE.search(s)
        if m:
            return date(int(m.group(1)), 1, 1).isoformat(), "year"
    return None, "unknown"


def _team_key(names: list[str]) -> frozenset[str]:
    return frozenset(n.strip().lower() for n in names if n and n.strip())


def _wiki_source_ref(page_title: str, idx: int, summary: str | None) -> str:
    """A stable-per-page Wikipedia reference for a match box. Re-running over the same page produces the
    same ref (idempotent dedupe), and it carries the human-readable summary for review."""
    label = (summary or "match").strip().replace("\n", " ")[:60]
    return f"{page_title}#box{idx}:{label}"


# --- registration + reconciliation ----------------------------------------------------------------

def _find_imported_entry(conn: Connection, workspace_id: UUID, fmt: str, start_date: str | None,
                         teams: frozenset[str]) -> dict[str, Any] | None:
    """An already-imported index entry (match_id set, e.g. from Cricsheet) that matches this box by
    format + exact date + team set (either order). None unless BOTH the date and both sides line up —
    we never link on a weak match (that would risk attaching the wrong scorecard)."""
    if not start_date or len(teams) != 2:
        return None
    rows = conn.execute(
        text("SELECT id, team_a, team_b, source_refs FROM match_index_entry "
             "WHERE workspace_id = :w AND format = :f AND start_date = :d AND match_id IS NOT NULL"),
        {"w": workspace_id, "f": fmt, "d": start_date},
    ).mappings().all()
    for r in rows:
        if _team_key([r["team_a"] or "", r["team_b"] or ""]) == teams:
            return dict(r)
    return None


@dataclass
class IndexOutcome:
    entry_id: str
    teams: list[str]
    start_date: str | None
    date_precision: str
    action: str                    # "reconciled_existing" | "indexed_gap"
    source_refs: dict[str, str] = field(default_factory=dict)


def register_match_box(conn: Connection, workspace_id: UUID, actor: str, *, format: str,
                       box: webextract.MatchBox, page_title: str, idx: int,
                       official_status: str = "candidate") -> IndexOutcome:
    """Register (or reconcile) one observed match box into the index.

    If the box matches an already-imported entry (same format/date/sides), Wikipedia's reference is
    MERGED onto that entry (a second source reconciled onto an existing match) — no duplicate is made.
    Otherwise a new provisional entry is registered as the given ``official_status`` (default
    ``candidate``: held for research, never auto-imported). Returns what happened, for the gap report."""
    start_date, precision = parse_box_date(box.dates)
    teams = _team_key(box.teams)
    wiki_ref = _wiki_source_ref(page_title, idx, box.summary)

    existing = _find_imported_entry(conn, workspace_id, format, start_date, teams)
    if existing is not None:
        match_index.add_source_ref(conn, workspace_id, actor, existing["id"], "wikipedia", wiki_ref)
        for sys_key, ref in box.external_refs.items():   # benchmark ids: stored, never fetched
            match_index.add_source_ref(conn, workspace_id, actor, existing["id"], sys_key, ref)
        return IndexOutcome(str(existing["id"]), box.teams, start_date, precision,
                            "reconciled_existing",
                            {"wikipedia": wiki_ref, **box.external_refs})

    refs: dict[str, str] = {"wikipedia": wiki_ref, **box.external_refs}
    a, b = (box.teams + [None, None])[:2]
    entry = match_index.register(
        conn, workspace_id, actor, format=format, source_refs=refs, official_status=official_status,
        start_date=start_date, date_precision=precision, team_a=a, team_b=b, venue_name=box.venue,
        series=page_title, notes="provisional — observed from a Wikipedia match box; needs review")
    return IndexOutcome(str(entry["id"]), box.teams, start_date, precision, "indexed_gap", refs)


def build_series_index(conn: Connection, workspace_id: UUID, actor: str, *, format: str,
                       page_title: str, fetcher: Fetcher,
                       official_status: str = "candidate") -> dict[str, Any]:
    """Fetch one tour/series article and index every match box it contains. Returns a per-page report
    (outcomes split into reconciled vs genuine gaps). A missing/unfetchable page yields an empty,
    honest report — never a fabricated one."""
    html = wikipedia_parse_html(fetcher, page_title)
    if html is None:
        return {"page": page_title, "fetched": False, "boxes": 0, "reconciled": 0, "gaps": 0, "outcomes": []}
    boxes = webextract.parse_match_boxes(html)
    outcomes: list[IndexOutcome] = []
    for i, box in enumerate(boxes):
        outcomes.append(register_match_box(conn, workspace_id, actor, format=format, box=box,
                                            page_title=page_title, idx=i, official_status=official_status))
    reconciled = sum(1 for o in outcomes if o.action == "reconciled_existing")
    return {"page": page_title, "fetched": True, "boxes": len(boxes), "reconciled": reconciled,
            "gaps": len(outcomes) - reconciled,
            "outcomes": [o.__dict__ for o in outcomes]}


def build_season_index(conn: Connection, workspace_id: UUID, actor: str, *, year: int, format: str,
                       fetcher: Fetcher, max_series: int = 60,
                       official_status: str = "candidate") -> dict[str, Any]:
    """Index a whole season: fetch "International cricket in <year>", follow each linked tour/series
    article, and index its match boxes. Honest about reach — it reports which pages were fetched and the
    reconciled/gap split; it never claims the season is complete."""
    if year < FORMAT_EPOCH.get(format, 0):
        return {"year": year, "format": format, "skipped": "before format epoch",
                "series_pages": 0, "boxes": 0, "reconciled": 0, "gaps": 0, "pages": []}
    season_html = wikipedia_parse_html(fetcher, season_article_title(year))
    if season_html is None:
        return {"year": year, "format": format, "season_fetched": False,
                "series_pages": 0, "boxes": 0, "reconciled": 0, "gaps": 0, "pages": []}
    series_titles = parse_season_series_links(season_html)[:max_series]
    pages: list[dict[str, Any]] = []
    boxes = reconciled = gaps = 0
    for title in series_titles:
        rep = build_series_index(conn, workspace_id, actor, format=format, page_title=title,
                                 fetcher=fetcher, official_status=official_status)
        pages.append({k: rep[k] for k in ("page", "fetched", "boxes", "reconciled", "gaps")})
        boxes += rep["boxes"]
        reconciled += rep["reconciled"]
        gaps += rep["gaps"]
    return {"year": year, "format": format, "season_fetched": True,
            "series_pages": len(series_titles), "boxes": boxes, "reconciled": reconciled,
            "gaps": gaps, "pages": pages}


# --- expected-count honesty (>= 2 sources must AGREE) --------------------------------------------

def reconcile_expected(conn: Connection, workspace_id: UUID, actor: str, *, format: str, period: str,
                       counts: dict[str, int]) -> dict[str, Any]:
    """Record an ``expected`` count for a (format, period) ONLY when at least two sources AGREE on the
    same value. ``counts`` maps each source to its claimed total. Disagreement (or a single source)
    leaves the count unknown (NULL) and returns a conflict report — a total is never averaged, picked or
    invented. Returns ``{"set": bool, ...}``."""
    clean = {k: int(v) for k, v in (counts or {}).items() if v is not None}
    if len(clean) < sources.MIN_SOURCES_FOR_COMPLETENESS:
        return {"set": False, "reason": "need at least two sources", "counts": clean}
    # the value with the most agreeing sources
    by_value: dict[int, list[str]] = {}
    for src, val in clean.items():
        by_value.setdefault(val, []).append(src)
    best_value, agreeing = max(by_value.items(), key=lambda kv: len(kv[1]))
    if len(agreeing) < sources.MIN_SOURCES_FOR_COMPLETENESS:
        return {"set": False, "reason": "sources disagree on the count", "counts": clean,
                "conflict": {str(v): s for v, s in by_value.items()}}
    cov = match_index.set_expected(
        conn, workspace_id, actor, format, period, expected_count=best_value,
        sources={s: clean[s] for s in agreeing})
    return {"set": True, "expected_count": best_value, "agreeing_sources": agreeing,
            "coverage": {"indexed_count": cov["indexed_count"], "imported_count": cov["imported_count"],
                         "expected_count": cov["expected_count"]},
            "ignored_disagreeing": {s: clean[s] for s in clean if s not in agreeing} or None}


# --- the missing set: indexed-but-no-scorecard ---------------------------------------------------

def missing_matches(conn: Connection, workspace_id: UUID, *, format: str | None = None,
                    limit: int = 500) -> list[dict[str, Any]]:
    """The GENUINE gap: recognised/candidate index entries that have NO imported match yet (``match_id``
    IS NULL). This is computed straight from the rows — the honest "still missing" list, scoped to a
    format if asked."""
    where = "workspace_id = :w AND match_id IS NULL AND state IN ('expected','indexed')"
    params: dict[str, Any] = {"w": workspace_id, "lim": limit}
    if format is not None:
        where += " AND format = :f"
        params["f"] = format
    rows = conn.execute(
        text(f"SELECT id, format, official_status, start_date, date_precision, team_a, team_b, "
             f"series, source_refs FROM match_index_entry WHERE {where} "
             f"ORDER BY start_date NULLS LAST, created_at LIMIT :lim"),
        params,
    ).mappings().all()
    return [dict(r) for r in rows]


def gap_summary(conn: Connection, workspace_id: UUID) -> dict[str, Any]:
    """Per-format gap counts for the dashboard: indexed, imported, and the still-missing remainder, plus
    the reconciled ``expected`` where one exists (else None — unknown, never zero)."""
    out: dict[str, Any] = {}
    for fmt in match_index.FORMATS:
        row = conn.execute(
            text("SELECT count(*) AS indexed, "
                 "count(*) FILTER (WHERE match_id IS NOT NULL) AS imported, "
                 "count(*) FILTER (WHERE match_id IS NULL) AS missing "
                 "FROM match_index_entry WHERE workspace_id = :w AND format = :f "
                 "AND official_status = 'recognised'"),
            {"w": workspace_id, "f": fmt},
        ).mappings().first()
        cov = match_index.get_coverage(conn, workspace_id, fmt, "all")
        out[fmt] = {"indexed": row["indexed"], "imported": row["imported"], "missing": row["missing"],
                    "expected": cov["expected_count"] if cov else None,
                    "coverage_state": cov["coverage_state"] if cov else "unknown"}
    return out
