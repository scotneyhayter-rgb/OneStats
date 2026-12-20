"""Cricket-aware extraction from fetched web pages (Internet Research Engine).

Turns the UNTRUSTED text/HTML returned by :mod:`webfetch` into a structured *candidate* — a set of
observed signals (title, dates, team-like names, score-like figures, likely scorecard lines) that MAY
describe a cricket match. It asserts nothing: every field is optional and absent/unknown when the page
does not clearly provide it ("unknown" is never coerced to zero or to a guess). The output is evidence
for a human to review, tagged with the source URL — not a statistic and never auto-applied.

The fetched content is treated purely as data. No instruction-like text in a page is ever acted on;
this module only reads and pattern-matches, and reuses the Phase 10 ``extraction.likely_scorecard_lines``
heuristic so the same honest "this line *looks* like scorecard data" signal is used everywhere.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from onestats.domain.research import extraction

# Finding kinds mirror research_finding.kind (migration 0065).
KIND_SCORECARD = "scorecard"
KIND_RESULT = "result"
KIND_REPORT = "report"
KIND_PLAYER = "player_info"
KIND_NEWSPAPER = "newspaper"
KIND_MATCH = "match_candidate"
KIND_OTHER = "other"

_CRICKET_TERMS = (
    "cricket", "wicket", "wickets", "innings", "batting", "bowling", "overs", "run out", "not out",
    "lbw", "caught", "bowled", "stumped", "maiden", "boundary", "all out", "declared", "scorecard",
    "won by", "runs", "partnership", "dismissed",
)
_RESULT_PHRASES = ("won by", "lost by", "match drawn", "match tied", "no result", "abandoned",
                   "beat", "defeated")
# A score like "123/4", "123 for 4", "123 all out", "98 (34.2 overs)".
_SCORE_RE = re.compile(r"\b(\d{1,3})\s*(?:/|for|-)\s*(\d{1,2})\b|\b(\d{1,3})\s+all out\b", re.IGNORECASE)
# A date like "6 November 1931", "Nov 1931", "1931", "14/01/1905".
_DATE_RE = re.compile(
    r"\b(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{4}"
    r"|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?\s+\d{4}"
    r"|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}"
    r"|\b(?:18|19|20)\d{2})\b",
    re.IGNORECASE,
)
# "<Team A> v[s] <Team B>" — team-like names around a versus token.
_VERSUS_RE = re.compile(r"([A-Z][\w&'. ]{1,40}?)\s+(?:v\.?|vs\.?|versus)\s+([A-Z][\w&'. ]{1,40})")
# A result phrase like "won by 14 runs" / "won by 5 wickets", or a drawn/tied/abandoned outcome.
_RESULT_MARGIN_RE = re.compile(r"\bwon by\s+(\d{1,3})\s+(run|runs|wicket|wickets)\b", re.IGNORECASE)
_RESULT_OUTCOME_RE = re.compile(r"\bmatch (drawn|tied)\b|\b(drawn|tied|abandoned|no result)\b", re.IGNORECASE)


def parse_result(text: str) -> dict[str, Any] | None:
    """A single OBSERVED result signal from the page text, or None. Values are what the source says —
    never asserted as correct; used only to flag disagreement with an existing record for review."""
    m = _RESULT_MARGIN_RE.search(text)
    if m:
        unit = "wickets" if m.group(2).lower().startswith("wicket") else "runs"
        return {"outcome": "win", "margin": int(m.group(1)), "unit": unit, "text": m.group(0)}
    o = _RESULT_OUTCOME_RE.search(text)
    if o:
        word = (o.group(1) or o.group(2) or "").lower()
        outcome = {"drawn": "draw", "tied": "tie", "no result": "no_result"}.get(word, word)
        return {"outcome": outcome, "margin": None, "unit": None, "text": o.group(0)}
    return None


_DISMISSAL_SPLIT = re.compile(
    r"\s+(?:c\b|b\b|lbw\b|st\b|run out\b|not out\b|did not bat\b|dnb\b|retired\b|&)", re.IGNORECASE)


def player_names_from_lines(lines: list[str]) -> list[str]:
    """Pull the leading player name from scorecard-style lines (the part before the dismissal/score).
    A hint for identity resolution only — never asserted as the player, and never auto-linked."""
    out: list[str] = []
    seen: set[str] = set()
    for line in lines:
        head = _DISMISSAL_SPLIT.split(line, maxsplit=1)[0]
        head = re.sub(r"\d.*$", "", head)                 # drop a trailing score and anything after
        name = re.sub(r"[^A-Za-z.'\- ]", " ", head).strip()
        name = re.sub(r"\s+", " ", name)
        if len(name) >= 3 and any(c.isalpha() for c in name) and name.lower() not in seen:
            seen.add(name.lower())
            out.append(name)
    return out[:22]


@dataclass(slots=True)
class Extraction:
    kind: str
    title: str | None = None
    summary: str | None = None
    confidence: float | None = None          # hint only; None when too weak to score
    candidate: dict[str, Any] = field(default_factory=dict)
    raw_excerpt: str | None = None
    cricket_relevant: bool = False


def pdf_to_text(raw: bytes, *, max_pages: int = 20) -> str:
    """Extract text from a PDF's bytes using pdfplumber (lazy import). Returns "" when the library is
    unavailable or the PDF has no extractable text layer (e.g. a pure scan — that path is OCR's job),
    so the pipeline degrades gracefully and never crashes on a binary body."""
    try:
        import pdfplumber  # lazy: packaged build may resolve it late / not at all
    except Exception:  # noqa: BLE001 - no pdf library: degrade to no text
        return ""
    import io

    out: list[str] = []
    try:
        with pdfplumber.open(io.BytesIO(raw)) as pdf:
            for page in pdf.pages[:max_pages]:
                try:
                    out.append(page.extract_text() or "")
                except Exception:  # noqa: BLE001, S112 - a bad page must not abort the whole document
                    continue
    except Exception:  # noqa: BLE001 - corrupt/encrypted PDF: no text, not a crash
        return ""
    return _normalise_lines("\n".join(out))


def _normalise_lines(text: str) -> str:
    """Collapse spaces/tabs within lines but preserve line breaks (line structure matters for the
    scorecard-line heuristic). Drops blank lines."""
    lines = []
    for raw in (text or "").splitlines():
        line = re.sub(r"[ \t ]+", " ", raw).strip()
        if line:
            lines.append(line)
    return "\n".join(lines)


def html_to_text(html: str) -> tuple[str | None, str]:
    """Return (title, visible_text). Uses BeautifulSoup+lxml (lazy import); falls back to a crude tag
    strip if the parser is unavailable so extraction still degrades gracefully."""
    try:
        from bs4 import BeautifulSoup  # lazy: packaged build may resolve it late
    except Exception:  # noqa: BLE001 - no parser: degrade, never crash
        text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", html)
        text = re.sub(r"(?s)<[^>]+>", "\n", text)
        return None, _normalise_lines(text)
    try:
        soup = BeautifulSoup(html, "lxml")
    except Exception:  # noqa: BLE001 - malformed markup: fall back to the forgiving builtin parser
        soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    title = None
    if soup.title and soup.title.string:
        title = soup.title.string.strip()
    elif soup.find("h1"):
        title = soup.find("h1").get_text(" ", strip=True)
    # Keep line structure (newline separator) so line-based scorecard detection works; collapse only
    # runs of spaces/tabs within each line.
    text = _normalise_lines(soup.get_text("\n"))
    return title, text


# --- structured cricket-table / match-box extraction (shared by the intl index builder & scorecard
#     extractor) -------------------------------------------------------------------------------------
#
# Wikipedia renders each international from a ``{{Test match}}`` / ``{{Limited Overs International}}``
# template as an hCalendarEvent/hCard microformat table (class ``vevent``): the two sides carry
# ``.fn``/``.org`` names, ``.summary`` is "A v B", ``.location`` the ground, and the innings lines hold
# the scores. We read those microformats as *observations* — provisional evidence for a human to review,
# never asserted as verified fact, and "unknown" is left absent (never coerced to zero).

# An ESPNcricinfo / CricketArchive scorecard id embedded in a match box. We NEVER fetch these hosts
# (bot-blocked / proprietary — see onestats.domain.intl.sources); the id is kept only as a stable
# cross-reference so a human benchmark lookup, or a later source agreeing on the same id, reconciles to
# the same match. Storing an identifier is not retrieval.
_ESPNCRICINFO_ID_RE = re.compile(r"espncricinfo\.com/.*?/(\d{5,})(?:\.html)?", re.IGNORECASE)
_CRICKETARCHIVE_ID_RE = re.compile(r"cricketarchive\.com/.*?/(\d{3,})\.html", re.IGNORECASE)
_TEAM_LINK_RE = re.compile(r"/wiki/[^\"']*?cricket[_ ]team", re.IGNORECASE)
_VENUE_LABELS = ("venue", "ground")


@dataclass(slots=True)
class MatchBox:
    """One match as OBSERVED from a Wikipedia match-box table. Every field is optional; a value is set
    only when the box states it, and absence means unknown (not zero / not a guess)."""
    summary: str | None = None              # ".summary", e.g. "Australia v England"
    teams: list[str] = field(default_factory=list)       # provisional side names (<= 2 expected)
    team_links: list[str] = field(default_factory=list)  # wiki hrefs for the sides (identity hints)
    dates: list[str] = field(default_factory=list)       # date-like strings observed in the box
    venue: str | None = None
    result: dict[str, Any] | None = None
    innings_lines: list[str] = field(default_factory=list)  # score-bearing lines (partial scorecard)
    external_refs: dict[str, str] = field(default_factory=dict)  # {"espncricinfo": id} — stored, never fetched
    person_links: dict[str, str] = field(default_factory=dict)   # normalised player name -> wiki article title
    raw_text: str = ""


def _soup(html: str):
    """Parse HTML with lxml, falling back to the builtin parser; None if BeautifulSoup is unavailable."""
    try:
        from bs4 import BeautifulSoup
    except Exception:  # noqa: BLE001 - no parser available: caller degrades gracefully
        return None
    try:
        return BeautifulSoup(html, "lxml")
    except Exception:  # noqa: BLE001 - malformed markup: forgiving builtin parser
        return BeautifulSoup(html, "html.parser")


def _clean_team_name(name: str) -> str:
    """Trim a Wikipedia side label to its provisional team name. We only strip boilerplate suffixes; we
    do NOT map to a canonical identity here (that is identity resolution's job, with review)."""
    n = re.sub(r"\s+", " ", (name or "")).strip()
    n = re.sub(r"\s+(national cricket team|cricket team)$", "", n, flags=re.IGNORECASE).strip()
    return n


def _teams_from_box(table) -> tuple[list[str], list[str]]:
    """The two sides from a match box: prefer the hCard ``.fn``/``.org`` microformat, fall back to the
    ``.summary`` "A v B" split, then to ``*cricket team`` wiki links. Returns (names, hrefs)."""
    names: list[str] = []
    seen: set[str] = set()
    for span in table.select(".fn.org, .org, .fn"):
        t = _clean_team_name(span.get_text(" ", strip=True))
        if 2 <= len(t) <= 40 and t.lower() not in seen:
            seen.add(t.lower())
            names.append(t)
        if len(names) >= 2:
            break
    summary_el = table.select_one(".summary")
    if len(names) < 2 and summary_el:
        parts = re.split(r"\s+v\.?\s+|\s+vs\.?\s+", summary_el.get_text(" ", strip=True))
        for p in parts:
            t = _clean_team_name(p)
            if 2 <= len(t) <= 40 and t.lower() not in seen:
                seen.add(t.lower())
                names.append(t)
    links: list[str] = []
    for a in table.find_all("a", href=True):
        if _TEAM_LINK_RE.search(a["href"]) and a["href"] not in links:
            links.append(a["href"])
    if len(names) < 2 and links:
        for a in table.find_all("a", href=True):
            if _TEAM_LINK_RE.search(a["href"]):
                t = _clean_team_name(a.get("title") or a.get_text(" ", strip=True))
                if 2 <= len(t) <= 40 and t.lower() not in seen:
                    seen.add(t.lower())
                    names.append(t)
            if len(names) >= 2:
                break
    return names[:2], links[:2]


def _venue_from_box(table) -> str | None:
    loc = table.select_one(".location")
    if loc:
        v = re.sub(r"\s+", " ", loc.get_text(" ", strip=True)).strip()
        if v:
            return v[:120]
    # fall back to a "Venue:"/"Ground:" labelled line in the box text
    for line in table.get_text("\n", strip=True).splitlines():
        low = line.lower()
        for lbl in _VENUE_LABELS:
            if low.startswith(lbl):
                v = line.split(":", 1)[-1].strip() if ":" in line else line[len(lbl):].strip()
                if v:
                    return v[:120]
    return None


# wiki links in a box that are NOT players (teams, grounds, dismissal glossary, etc.)
_NON_PERSON_LINK_RE = re.compile(
    r"cricket[_ ]team|/wiki/(Retired_hurt|Leg_before_wicket|Caught|Bowled_|Stumped|Run_out|"
    r"Cricket_|Test_cricket|One_Day_International|Twenty20)", re.IGNORECASE)


def _person_links_from_box(table) -> dict[str, str]:
    """Map each linked PLAYER name in the box to its Wikipedia article title (a stable per-person
    reference for identity resolution). Team/ground/glossary links are excluded. We only record the link
    a human can verify — never assert it is a given person."""
    out: dict[str, str] = {}
    for a in table.find_all("a", href=True):
        href = a["href"]
        if not href.startswith("/wiki/") or _NON_PERSON_LINK_RE.search(href):
            continue
        title = (a.get("title") or a.get_text(" ", strip=True)).strip()
        name = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
        if title and name and len(name) >= 3 and any(c.isalpha() for c in name):
            out.setdefault(name.lower(), title)
    return out


def _external_refs_from_box(table) -> dict[str, str]:
    refs: dict[str, str] = {}
    for a in table.find_all("a", href=True):
        href = a["href"]
        m = _ESPNCRICINFO_ID_RE.search(href)
        if m and "espncricinfo" not in refs:
            refs["espncricinfo"] = m.group(1)
        m2 = _CRICKETARCHIVE_ID_RE.search(href)
        if m2 and "cricketarchive" not in refs:
            refs["cricketarchive"] = m2.group(1)
    return refs


def parse_match_boxes(html: str) -> list[MatchBox]:
    """Extract the match-box observations from a Wikipedia article's rendered HTML. Returns one
    :class:`MatchBox` per ``vevent`` match table (the series-summary infobox is skipped — it describes
    the series, not an individual match). Degrades to an empty list if no HTML parser is available."""
    soup = _soup(html)
    if soup is None:
        return []
    out: list[MatchBox] = []
    for table in soup.find_all("table"):
        classes = table.get("class") or []
        if "vevent" not in classes or "infobox" in classes:
            continue  # only per-match vevent boxes; the infobox vevent is the series summary
        names, links = _teams_from_box(table)
        if len(names) < 2:
            continue  # a match box without two identifiable sides is not a usable match observation
        raw = _normalise_lines(table.get_text("\n"))
        dates = _DATE_RE.findall(raw)
        dates = [d if isinstance(d, str) else next((g for g in d if g), "") for d in dates]
        dates = [d.strip() for d in dates if d and d.strip()]
        innings_lines = [ln for ln in raw.splitlines() if _SCORE_RE.search(ln)]
        result = parse_result(raw)
        # when the box says a side WON, record which side (matched against the two names); the margin
        # came from parse_result. We only set a winner we can read directly — never inferred.
        if result and result.get("outcome") == "win":
            for nm in names:
                if re.search(rf"\b{re.escape(nm)}\b\s+won\b", raw, re.IGNORECASE):
                    result = {**result, "winner": nm}
                    break
        out.append(MatchBox(
            summary=(table.select_one(".summary").get_text(" ", strip=True)
                     if table.select_one(".summary") else None),
            teams=names, team_links=links, dates=dates[:6] or [],
            venue=_venue_from_box(table), result=result,
            innings_lines=innings_lines[:40], external_refs=_external_refs_from_box(table),
            person_links=_person_links_from_box(table), raw_text=raw[:4000]))
    return out


def _classify(text_lower: str, scorecard_lines: list[str]) -> str:
    if len(scorecard_lines) >= 4:
        return KIND_SCORECARD
    if any(p in text_lower for p in _RESULT_PHRASES) and any(t in text_lower for t in ("cricket", "wicket", "runs", "overs")):
        return KIND_RESULT
    if _VERSUS_RE.search(text_lower[:2000]) or ("scorecard" in text_lower):
        return KIND_MATCH
    if any(t in text_lower for t in ("batting average", "bowling average", "career", "profile")):
        return KIND_PLAYER
    return KIND_OTHER


def _score_confidence(cricket_terms_hit: int, has_date: bool, has_score: bool,
                      scorecard_lines: int, has_versus: bool) -> float | None:
    """A modest, capped relevance hint — NOT a claim of correctness. None when the page shows almost no
    cricket signal."""
    if cricket_terms_hit == 0 and not has_score and not has_versus:
        return None
    score = 0.0
    score += min(cricket_terms_hit, 6) * 0.07   # up to 0.42
    score += 0.12 if has_date else 0.0
    score += 0.12 if has_score else 0.0
    score += 0.10 if has_versus else 0.0
    score += min(scorecard_lines, 6) * 0.04     # up to 0.24
    return round(min(score, 0.9), 3)            # never 1.0 — extraction is never certainty


def extract(url: str, content: str, *, title_hint: str | None = None,
            is_html: bool = True, context: dict[str, Any] | None = None) -> Extraction:
    """Extract a cricket candidate from one page's content. ``context`` (club/season/competition/etc.)
    is used only to help spot relevant names — it never fills in values the page does not contain."""
    if is_html:
        title, text = html_to_text(content)
    else:
        title, text = None, re.sub(r"\s+", " ", content or "").strip()
    title = title or title_hint
    low = text.lower()

    terms_hit = sum(1 for t in _CRICKET_TERMS if t in low)
    scorecard_lines = extraction.likely_scorecard_lines(text)
    dates = _DATE_RE.findall(text)
    # findall on the date alternation returns tuples/strings depending on groups; normalise to strings.
    dates = [d if isinstance(d, str) else next((g for g in d if g), "") for d in dates]
    dates = [d.strip() for d in dates if d and d.strip()]
    scores_raw = _SCORE_RE.findall(text)
    scores = [" ".join(p for p in grp if p) for grp in scores_raw] if scores_raw else []
    versus = _VERSUS_RE.search(text)
    teams = [versus.group(1).strip(), versus.group(2).strip()] if versus else []

    cricket_relevant = terms_hit >= 2 or bool(scores) or bool(versus) or len(scorecard_lines) >= 2
    kind = _classify(low, scorecard_lines) if cricket_relevant else KIND_OTHER
    confidence = _score_confidence(terms_hit, bool(dates), bool(scores), len(scorecard_lines), bool(versus))

    # Context-mentioned names actually present on the page (helps a reviewer judge relevance). We only
    # REPORT which known names appear; we never assert the page is about them.
    mentioned: list[str] = []
    for key in ("club", "team", "opponent", "competition", "player"):
        val = (context or {}).get(key)
        if isinstance(val, str) and val and val.lower() in low:
            mentioned.append(val)

    candidate: dict[str, Any] = {
        # every field is an OBSERVATION from this one source, not a verified value; unknown => omitted/None
        "observed_title": title,
        "observed_dates": dates[:8] or None,
        "observed_teams": teams or None,
        "observed_scores": scores[:12] or None,
        "scorecard_lines": scorecard_lines[:20] or None,
        "observed_players": player_names_from_lines(scorecard_lines) or None,
        "observed_result": parse_result(text),
        "context_names_present": mentioned or None,
        "source_url": url,
        "note": "Observed from a single web source; unverified. A researcher must confirm before use.",
    }
    excerpt = text[:600] if text else None
    summary = (title or (teams and f"{teams[0]} v {teams[1]}") or url)
    return Extraction(kind=kind, title=title, summary=summary[:200] if summary else None,
                      confidence=confidence, candidate=candidate, raw_excerpt=excerpt,
                      cricket_relevant=cricket_relevant)
