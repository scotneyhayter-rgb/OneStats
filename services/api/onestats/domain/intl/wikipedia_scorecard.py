"""B2 — Wikipedia scorecard extractor (International Men's Cricket).

Turns one Wikipedia match box (parsed by :func:`webextract.parse_match_boxes`) into a structured but
deliberately PARTIAL scorecard: the data Wikipedia actually publishes for a match — innings totals, the
notable batter/bowler per innings, overs, result — not a fabricated ball-by-ball. Wikipedia rarely
carries full historical scorecards, so a partial result is the honest, expected output; the gaps are
left explicit (None), never filled with zeros or guesses.

Every value carries provenance (the source URL) and honesty flags where the source is ambiguous:
  * ``batting_team_assumed`` — the box does not label which side batted each innings; we provisionally
    assign by strict alternation (side A bats odd innings), which a follow-on breaks, so it is FLAGGED
    for review, never asserted.
  * ``total_ambiguous`` — an "X/Y" total is written runs-first by some editors and wickets-first by
    others; when we cannot tell, both numbers are kept raw and the fact is flagged, not resolved.

Nothing here approves, counts or merges anything. The output is reviewable evidence for B3 (reconcile),
B4 (identity) and B5 (draft mapping).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from onestats.domain.research import webextract

# A full innings total: "245 (169.3 overs)", "196", "6/122 (52.1 overs)", "122/6 (52 overs)".
_TOTAL_RE = re.compile(
    r"^(?:(?P<a>\d{1,3})(?:/(?P<b>\d{1,3}))?)(?:\s*\((?P<overs>[\d.]+)\s*overs?\))?\s*(?:\*)?\s*$",
    re.IGNORECASE)
# A batter's score line following their name: "165 (241)", "63", "31*".
_BAT_RE = re.compile(r"^(?P<runs>\d{1,3})\*?\s*(?:\((?P<balls>\d{1,3})(?:\s*balls?)?\))?", re.IGNORECASE)
# A bowler's figures following their name: "3/51 (55.3 overs)", "5/38".
_BOWL_RE = re.compile(
    r"^(?P<wkts>\d{1,2})/(?P<runs>\d{1,3})(?:\s*\((?P<overs>[\d.]+)\s*overs?\))?", re.IGNORECASE)
_ALL_OUT_RE = re.compile(r"\ball out\b", re.IGNORECASE)
_DECLARED_RE = re.compile(r"\b(declared|dec\b)", re.IGNORECASE)


def _overs_to_balls(overs: str | None, *, balls_per_over: int = 6) -> int | None:
    """Convert an "overs.balls" figure to legal balls. ``balls_per_over`` is 6 by default but MUST be set
    per match for the 8-ball-over eras (the caller decides from the match date — we never assume here)."""
    if not overs:
        return None
    try:
        if "." in overs:
            whole, part = overs.split(".", 1)
            return int(whole) * balls_per_over + int(part or 0)
        return int(overs) * balls_per_over
    except ValueError:
        return None


@dataclass(slots=True)
class InningsLine:
    sequence: int
    batting_team: str | None = None          # provisional (see batting_team_assumed)
    batting_team_assumed: bool = True
    runs: int | None = None
    wickets: int | None = None               # None = unknown (NOT zero)
    overs_text: str | None = None
    total_ambiguous: bool = False            # an "X/Y" total we could not orient
    raw_total: str | None = None
    top_scorer: dict[str, Any] | None = None   # {"name","runs","balls"}
    top_bowler: dict[str, Any] | None = None   # {"name","wickets","runs","overs"}
    note: str | None = None


@dataclass(slots=True)
class PartialScorecard:
    teams: list[str]
    source_url: str | None
    partial: bool = True                     # always true: Wikipedia boxes are summaries, never full
    start_date: str | None = None
    date_precision: str = "unknown"
    venue: str | None = None
    result: dict[str, Any] | None = None
    innings: list[InningsLine] = field(default_factory=list)
    external_refs: dict[str, str] = field(default_factory=dict)
    person_links: dict[str, str] = field(default_factory=dict)   # normalised player name -> wiki title
    provenance: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def _parse_total(line: str) -> tuple[int | None, int | None, str | None, bool, str] | None:
    """Parse a total line → (runs, wickets, overs_text, ambiguous, raw) or None if it is not a total."""
    raw = line.strip()
    all_out = bool(_ALL_OUT_RE.search(raw))
    # strip a trailing "all out"/"declared"/"dec" annotation so the numeric total still parses
    stripped = re.sub(r"\s+(all out|declared|dec\.?|d)\b.*$", "", raw, flags=re.IGNORECASE).strip()
    m = _TOTAL_RE.match(stripped)
    if not m:
        return None
    a = int(m.group("a"))
    b = m.group("b")
    overs = m.group("overs")
    if b is None:
        # a plain total "245": runs known; wickets known only if the source says "all out" (=> 10).
        # "declared" can be any number down, so it stays unknown — we never guess it.
        wickets = 10 if all_out else None
        return a, wickets, overs, False, raw
    bn = int(b)
    # "X/Y": orient only when unambiguous. A value > 10 must be runs; a value <= 10 could be wickets.
    if a > 10 and bn <= 10:
        return a, bn, overs, False, raw                  # runs/wickets (English convention)
    if bn > 10 and a <= 10:
        return bn, a, overs, False, raw                  # wickets/runs (Australian convention)
    # both <= 10 (e.g. "6/8") or both > 10: genuinely ambiguous — keep raw, flag, assert neither.
    return None, None, overs, True, raw


def _parse_batter(name: str, score_line: str) -> dict[str, Any] | None:
    m = _BAT_RE.match(score_line.strip())
    if not m:
        return None
    return {"name": name.strip(), "runs": int(m.group("runs")),
            "balls": int(m.group("balls")) if m.group("balls") else None,
            "not_out": score_line.strip().split()[0].endswith("*")}


def _parse_bowler(name: str, fig_line: str) -> dict[str, Any] | None:
    m = _BOWL_RE.match(fig_line.strip())
    if not m:
        return None
    return {"name": name.strip(), "wickets": int(m.group("wkts")), "runs": int(m.group("runs")),
            "overs": m.group("overs")}


def _looks_like_name(line: str) -> bool:
    """A scorecard name line: has letters, no leading digit, not the 'v' separator."""
    s = line.strip()
    return bool(s) and s not in ("v", "vs") and s[0].isalpha() and any(c.isalpha() for c in s)


def _merge_paren_continuations(lines: list[str]) -> list[str]:
    """Re-join lines that a template split mid-parenthesis, e.g. ``["165 (", "r/h", ")"]`` → ``"165
    (r/h)"``. Wikipedia renders an annotation like "(retired hurt)" onto its own lines, which otherwise
    desyncs the fixed total/batter/bowler rhythm. Purely structural — no values are changed."""
    out: list[str] = []
    buf: str | None = None
    depth = 0
    for ln in lines:
        s = ln.strip()
        if buf is None:
            depth = s.count("(") - s.count(")")
            if depth > 0:
                buf = s
            else:
                out.append(s)
        else:
            buf = f"{buf} {s}".strip()
            depth += s.count("(") - s.count(")")
            if depth <= 0:
                out.append(re.sub(r"\(\s+", "(", re.sub(r"\s+\)", ")", buf)))
                buf = None
    if buf is not None:
        out.append(buf)
    return out


def extract_innings(innings_lines: list[str], teams: list[str]) -> tuple[list[InningsLine], list[str]]:
    """Walk a match box's lines into innings blocks. Each block is a total line, then (optionally) a
    top-scorer name+score and a top-bowler name+figures. Batting team is assigned provisionally by
    alternation and FLAGGED. Returns (innings, warnings)."""
    innings: list[InningsLine] = []
    warnings: list[str] = []
    innings_lines = _merge_paren_continuations(innings_lines)
    i = 0
    n = len(innings_lines)
    seq = 0
    while i < n:
        parsed = _parse_total(innings_lines[i])
        if parsed is None:
            i += 1
            continue
        runs, wickets, overs, ambiguous, raw = parsed
        seq += 1
        inn = InningsLine(sequence=seq, runs=runs, wickets=wickets, overs_text=overs,
                          total_ambiguous=ambiguous, raw_total=raw)
        if ambiguous:
            inn.note = f"total {raw!r} is ambiguous (runs/wickets orientation unclear) — needs review"
            warnings.append(inn.note)
        # provisional batting team by alternation (side A bats odd innings); flagged, never asserted.
        if len(teams) == 2:
            inn.batting_team = teams[(seq - 1) % 2]
            inn.batting_team_assumed = True
        i += 1
        # optional top scorer: name line then a score line
        if i + 1 < n and _looks_like_name(innings_lines[i]):
            bat = _parse_batter(innings_lines[i], innings_lines[i + 1])
            if bat is not None:
                inn.top_scorer = bat
                i += 2
        # optional top bowler: name line then a figures line
        if i + 1 < n and _looks_like_name(innings_lines[i]):
            bowl = _parse_bowler(innings_lines[i], innings_lines[i + 1])
            if bowl is not None:
                inn.top_bowler = bowl
                i += 2
        innings.append(inn)
    return innings, warnings


def extract_scorecard(box: webextract.MatchBox, *, source_url: str | None = None,
                      start_date: str | None = None, date_precision: str = "unknown") -> PartialScorecard:
    """Assemble a PARTIAL scorecard from one match box. The caller supplies the reconciled date (from the
    index builder) since old boxes often carry no in-box date. Honest throughout: unknown stays None, the
    card is always marked ``partial``, and every ambiguity is flagged in ``warnings`` for review."""
    # Parse the FULL box body (box.innings_lines is score-filtered and drops totals/names), skipping the
    # leading "TeamA / v / TeamB" header so a team name is never mistaken for a scorecard line.
    body = box.raw_text.splitlines()
    start = 0
    for j, ln in enumerate(body[:6]):
        if ln.strip() in box.teams or ln.strip() in ("v", "vs"):
            start = j + 1
    innings, warnings = extract_innings(body[start:], box.teams)
    card = PartialScorecard(
        teams=list(box.teams), source_url=source_url, start_date=start_date,
        date_precision=date_precision, venue=box.venue, result=box.result, innings=innings,
        external_refs=dict(box.external_refs), person_links=dict(box.person_links),
        warnings=list(warnings))
    card.provenance = {
        "source": "wikipedia",
        "source_url": source_url,
        "extracted_from": "match-box summary (hCalendar/hCard microformat)",
        "completeness": "partial — innings totals and notable performers only; not ball-by-ball",
        "benchmark_refs": dict(box.external_refs) or None,  # stored cross-refs; never fetched
    }
    if not innings:
        card.warnings.append("no innings totals could be parsed from the box")
    # a box that shows batting-team by alternation is only a provisional guess on every innings
    if any(inn.batting_team_assumed for inn in innings):
        card.warnings.append("batting team per innings is ASSUMED by alternation (follow-ons break this)"
                             " — confirm before trusting")
    return card
