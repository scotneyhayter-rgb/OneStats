"""Pure parser for CSW / TasStats match-scorecard CSV exports.

Zero I/O: :func:`parse_csw_scorecard` takes the CSV *text* of one exported match and returns a typed
:class:`CswMatch`. It performs no database or file access, so it is cheap to unit-test with synthetic
fixtures. The guiding rule throughout is **unknown stays unknown** — a blank or ``-`` field becomes
``None``, never ``0``, and nothing is invented. The raw dismissal text, overs text and anything that
cannot be mapped cleanly are preserved verbatim for human review.

Format reference (one match per file)::

    #2647     New Zealand  v  India      1st Test      2026-27      <- match no, A v B, class, season
    at Wellington  19/11/2026  to  23/11/2026    Match Drawn        <- venue, start, end, result

    New Zealand,1st Innings,Runs,Mins,BF,4s,6s,ScRt                 <- batting header (team, innings)
    TWM Latham*,b Bumrah,0,3,2,,,0.00                               <- * captain, + keeper; blanks=unknown
     ,Extras [0b, 9lb, 5w, 6nb, 0p],20
    593 min   121 ov,Total ,368,554,721,21,1,30.93                 <- duration/overs, Total [N (dec) for]
    Fall:  1-2 (Latham),  2-12 (Conway), ...
    India - bowling
      ,O  ,  M,  R,  W,Ave, SR, ER, wd, nb                          <- bowling header
    JJ Bumrah,29  ,8,92,4,23.00,43.50,3.17,,2
    ...
    Captains:  TWM Latham (NZ),  Sh Gill (Ind)
    Toss:  India
    Umpires:  HDPK Dharmasena, RK Illingworth
    Award:   HM Nicholls (NZ)
"""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date

# --------------------------------------------------------------------------- dataclasses


@dataclass
class CswBatting:
    """One batting line. ``runs``/``balls``/etc. are ``None`` when the source left them blank."""
    order: int
    name: str
    is_captain: bool = False
    is_keeper: bool = False
    dismissal_raw: str | None = None
    dismissal_type: str | None = None   # canonical (see batting.DISMISSAL_TYPES) when unambiguous
    bowler_name: str | None = None
    fielder_name: str | None = None
    runs: int | None = None
    minutes: int | None = None
    balls: int | None = None
    fours: int | None = None
    sixes: int | None = None


@dataclass
class CswExtras:
    byes: int | None = None
    legbyes: int | None = None
    wides: int | None = None
    noballs: int | None = None
    penalty: int | None = None
    total: int | None = None


@dataclass
class CswFall:
    wicket: int
    score: int | None = None
    batter: str | None = None


@dataclass
class CswBowling:
    order: int
    name: str
    overs_text: str | None = None
    maidens: int | None = None
    runs: int | None = None
    wickets: int | None = None
    wides: int | None = None
    noballs: int | None = None


@dataclass
class CswInnings:
    sequence: int
    batting_team: str
    bowling_team: str | None = None
    batting: list[CswBatting] = field(default_factory=list)
    extras: CswExtras | None = None
    total_runs: int | None = None
    total_wickets: int | None = None
    declared: bool = False
    all_out: bool = False
    overs_text: str | None = None
    minutes: int | None = None
    fall: list[CswFall] = field(default_factory=list)
    bowling: list[CswBowling] = field(default_factory=list)


@dataclass
class CswMatch:
    match_number: str | None = None
    team_a: str | None = None
    team_b: str | None = None
    class_label: str | None = None          # e.g. "1st Test", "Only ODI"
    format_hint: str | None = None          # normalised: test / odi / t20i / first_class / list_a
    season: str | None = None
    venue: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    result_raw: str | None = None
    result_outcome: str | None = None       # win / draw / tie / no_result / None
    winner: str | None = None
    margin: int | None = None
    margin_unit: str | None = None          # runs / wickets / innings
    toss_winner: str | None = None
    captains: dict[str, str] = field(default_factory=dict)   # team-hint -> captain name
    umpires: list[str] = field(default_factory=list)
    player_of_match: str | None = None
    innings: list[CswInnings] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def teams(self) -> list[str]:
        return [t for t in (self.team_a, self.team_b) if t]


# --------------------------------------------------------------------------- small helpers

_INNINGS_HDR = re.compile(r"^\s*(\d+)(?:st|nd|rd|th)\s+innings\s*$", re.IGNORECASE)
_SEASON = re.compile(r"^\d{4}(?:[-/]\d{2,4})?$")
_DMY = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")
_FALL = re.compile(r"(\d+)\s*-\s*(\d+)\s*\(([^)]*)\)")
_OVERS = re.compile(r"([\d]+(?:\.\d+)?)\s*ov", re.IGNORECASE)
_MINUTES = re.compile(r"(\d+)\s*min", re.IGNORECASE)


def _opt(s: str | None) -> str | None:
    """Trim; treat blank or a lone ``-`` (CSW's not-applicable marker) as unknown."""
    if s is None:
        return None
    t = s.strip()
    return None if t in ("", "-") else t


def _int(s: str | None) -> int | None:
    t = _opt(s)
    if t is None:
        return None
    try:
        return int(t)
    except ValueError:
        return None


def _cells(line: str) -> list[str]:
    try:
        row = next(csv.reader(io.StringIO(line)))
    except StopIteration:
        return []
    return [c.strip() for c in row]


def _parse_date(s: str | None) -> tuple[date | None, bool]:
    """Return (date, ok). ``ok`` is False when a value was present but unparseable (a warning case)."""
    t = _opt(s)
    if t is None:
        return None, True
    m = _DMY.match(t)
    if not m:
        return None, False
    d, mo, y = (int(x) for x in m.groups())
    try:
        return date(y, mo, d), True
    except ValueError:
        return None, False


def _norm_format(class_label: str | None) -> str | None:
    if not class_label:
        return None
    low = class_label.lower()
    if "test" in low:
        return "test"
    if "t20" in low or "twenty20" in low:
        return "t20i" if "i" in low.replace("t20", "") or "int" in low else "t20"
    if "odi" in low or "one day international" in low:
        return "odi"
    if "list a" in low:
        return "list_a"
    if "first class" in low or "first-class" in low:
        return "first_class"
    return None


# --------------------------------------------------------------------------- header lines


def _parse_header(line: str, m: CswMatch) -> None:
    """``#2647  New Zealand  v  India  1st Test  2026-27`` — match no, A v B, class label, season."""
    mt = re.match(r"^\s*#(\S+)\s+(.*)$", line)
    if not mt:
        return
    m.match_number = mt.group(1)
    parts = [p for p in re.split(r"\s{2,}", mt.group(2).strip()) if p]
    if parts and _SEASON.match(parts[-1]):
        m.season = parts.pop()
    # class label: the teams portion is "<A> v <B>"; anything after B is the class label.
    lower_parts = [p.lower() for p in parts]
    if parts and parts[-1].lower() != "v" and "v" in lower_parts:
        vi = lower_parts.index("v")
        if vi + 2 <= len(parts) - 1:
            m.class_label = " ".join(parts[vi + 2:])
            parts = parts[:vi + 2]
    # teams: split on a standalone "v"
    low = [p.lower() for p in parts]
    if "v" in low:
        vi = low.index("v")
        m.team_a = " ".join(parts[:vi]).strip() or None
        m.team_b = " ".join(parts[vi + 1:]).strip() or None
    m.format_hint = _norm_format(m.class_label)


def _parse_venue_line(line: str, m: CswMatch) -> None:
    """``at Wellington  19/11/2026  to  23/11/2026    Match Drawn``."""
    body = line.strip()[3:].strip()  # drop leading "at "
    parts = [p for p in re.split(r"\s{2,}", body) if p]
    if parts:
        m.venue = parts[0]
    # dates: the first two dd/mm/yyyy tokens are start and (optional) end
    dates = [p for p in parts if _DMY.match(p)]
    if dates:
        d0, ok0 = _parse_date(dates[0])
        m.start_date = d0
        if not ok0:
            m.warnings.append(f"could not parse start date '{dates[0]}'")
    if len(dates) > 1:
        m.end_date, _ = _parse_date(dates[1])
    # result: the trailing token that is not a date and not the literal "to"
    tail = [p for p in parts[1:] if not _DMY.match(p) and p.lower() != "to"]
    if tail:
        _parse_result(tail[-1], m)


def _parse_result(textval: str, m: CswMatch) -> None:
    t = textval.strip()
    m.result_raw = t
    low = t.lower()
    if "no winner" in low or "no result" in low or "abandon" in low or "no decision" in low:
        m.result_outcome = "no_result"
        return
    if "draw" in low:
        m.result_outcome = "draw"
        return
    if "tie" in low or "tied" in low:
        m.result_outcome = "tie"
        return
    win = re.match(r"^(.*?)\s+won\s+by\s+(\d+)\s+(run|wicket|innings)", low)
    if win:
        m.result_outcome = "win"
        m.winner = win.group(1).strip().title() or None
        m.margin = int(win.group(2))
        m.margin_unit = {"run": "runs", "wicket": "wickets", "innings": "innings"}[win.group(3)]
        return
    if "won by an innings" in low:
        m.result_outcome = "win"
        m.margin_unit = "innings"


# --------------------------------------------------------------------------- dismissal


def _parse_dismissal(raw: str | None) -> tuple[str | None, str | None, str | None]:
    """Map a CSW dismissal string to ``(dismissal_type, bowler_name, fielder_name)``.

    Only maps cases that are unambiguous; otherwise returns ``("unknown_out", None, None)`` and the
    caller keeps the raw text. A blank string means the batter did not bat (``dnb``)."""
    t = (raw or "").strip()
    if t == "":
        return "dnb", None, None
    low = t.lower()
    if low in ("not out", "not out*", "retired not out", "retired hurt", "retired - not out"):
        return ("retired_not_out" if low.startswith("retired") else "not_out"), None, None
    if low.startswith("retired out"):
        return "retired_out", None, None
    if low.startswith("absent"):
        return "absent", None, None
    if low.startswith("timed out"):
        return "timed_out", None, None
    if "obstruct" in low:
        return "obstructing", None, None
    # caught and bowled (same player)
    cab = re.match(r"^c\s*(?:and|&)\s*b\s+(.*)$", t, re.IGNORECASE)
    if cab:
        who = _opt(cab.group(1))
        return "caught_and_bowled", who, who
    # stumped: st <keeper> b <bowler>
    st = re.match(r"^st\s+(.*?)\s+b\s+(.*)$", t, re.IGNORECASE)
    if st:
        return "stumped", _opt(st.group(2)), _opt(st.group(1))
    # caught: c <fielder> b <bowler>
    ct = re.match(r"^c\s+(.*?)\s+b\s+(.*)$", t, re.IGNORECASE)
    if ct:
        return "caught", _opt(ct.group(2)), _opt(ct.group(1))
    # lbw
    lbwb = re.match(r"^lbw\s+b\s+(.*)$", t, re.IGNORECASE)
    if lbwb:
        return "lbw", _opt(lbwb.group(1)), None
    if low == "lbw":
        return "lbw", None, None
    # hit wicket
    hw = re.match(r"^(?:hit\s*wicket|hw)\s+b\s+(.*)$", t, re.IGNORECASE)
    if hw:
        return "hit_wicket", _opt(hw.group(1)), None
    # run out (with optional fielder in parens)
    if low.startswith("run out"):
        paren = re.search(r"\(([^)]*)\)", t)
        return "run_out", None, _opt(paren.group(1)) if paren else None
    # bowled
    bw = re.match(r"^b\s+(.*)$", t, re.IGNORECASE)
    if bw:
        return "bowled", _opt(bw.group(1)), None
    return "unknown_out", None, None


# --------------------------------------------------------------------------- blocks


def _parse_batting_row(order: int, cells: list[str]) -> CswBatting:
    raw_name = cells[0].strip()
    is_captain = "*" in raw_name
    is_keeper = "+" in raw_name
    name = raw_name.replace("*", "").replace("+", "").strip()
    dismissal_raw = _opt(cells[1]) if len(cells) > 1 else None
    dtype, bowler, fielder = _parse_dismissal(cells[1] if len(cells) > 1 else "")
    return CswBatting(
        order=order, name=name, is_captain=is_captain, is_keeper=is_keeper,
        dismissal_raw=dismissal_raw, dismissal_type=dtype, bowler_name=bowler, fielder_name=fielder,
        runs=_int(cells[2]) if len(cells) > 2 else None,
        minutes=_int(cells[3]) if len(cells) > 3 else None,
        balls=_int(cells[4]) if len(cells) > 4 else None,
        fours=_int(cells[5]) if len(cells) > 5 else None,
        sixes=_int(cells[6]) if len(cells) > 6 else None,
    )


def _parse_extras(line: str) -> CswExtras:
    """Parse an extras line. The ``Extras [0b, 9lb, 5w, 6nb, 0p]`` bracket contains commas, so it is
    read from the RAW line (the CSV splitter would break the bracket across cells); the total is the
    number after the closing bracket."""
    ex = CswExtras()
    br = re.search(r"\[([^\]]*)\]", line)
    body = br.group(1) if br else ""
    for pat, attr in ((r"(\d+)\s*lb", "legbyes"), (r"(\d+)\s*nb", "noballs"),
                      (r"(\d+)\s*w", "wides"), (r"(\d+)\s*p\b", "penalty"), (r"(\d+)\s*b\b", "byes")):
        mt = re.search(pat, body, re.IGNORECASE)
        if mt:
            setattr(ex, attr, int(mt.group(1)))
    tail = line[br.end():] if br else ""
    mt = re.search(r"(\d+)", tail)
    ex.total = int(mt.group(1)) if mt else None
    return ex


def _parse_total(cells: list[str], inns: CswInnings) -> None:
    dur = cells[0] if cells else ""
    ov = _OVERS.search(dur)
    if ov:
        inns.overs_text = ov.group(1)
    mn = _MINUTES.search(dur)
    if mn:
        inns.minutes = int(mn.group(1))
    label = cells[1] if len(cells) > 1 else ""
    if "(dec)" in label.lower() or "dec" in label.lower():
        inns.declared = True
    wk = re.search(r"total\s+(\d+)", label, re.IGNORECASE)
    if wk:
        inns.total_wickets = int(wk.group(1))
    elif "for" not in label.lower():
        # "Total " with no number => the side was all out; the wicket count is a known fact, not zero.
        inns.all_out = True
    inns.total_runs = _int(cells[2]) if len(cells) > 2 else None


def _parse_bowling_row(order: int, cells: list[str]) -> CswBowling:
    return CswBowling(
        order=order,
        name=cells[0].strip(),
        overs_text=_opt(cells[1]) if len(cells) > 1 else None,
        maidens=_int(cells[2]) if len(cells) > 2 else None,
        runs=_int(cells[3]) if len(cells) > 3 else None,
        wickets=_int(cells[4]) if len(cells) > 4 else None,
        wides=_int(cells[8]) if len(cells) > 8 else None,
        noballs=_int(cells[9]) if len(cells) > 9 else None,
    )


def _is_bowling_header(cells: list[str]) -> bool:
    joined = ",".join(c.lower() for c in cells)
    return "o" in [c.lower() for c in cells] and "w" in [c.lower() for c in cells] and "ave" in joined


# --------------------------------------------------------------------------- trailer


def _parse_trailer_line(line: str, m: CswMatch) -> None:
    low = line.lower()
    if low.startswith("captains:"):
        for nm, hint in re.findall(r"([^,(]+?)\s*\(([^)]*)\)", line[line.index(":") + 1:]):
            m.captains[hint.strip()] = nm.strip()
    elif low.startswith("toss:"):
        m.toss_winner = _opt(line.split(":", 1)[1])
    elif low.startswith("umpires:"):
        m.umpires = [u.strip() for u in line.split(":", 1)[1].split(",") if u.strip()]
    elif low.startswith("award:"):
        award = line.split(":", 1)[1].strip()
        m.player_of_match = re.sub(r"\s*\([^)]*\)\s*$", "", award).strip() or None


# --------------------------------------------------------------------------- driver


def parse_csw_scorecard(text: str) -> CswMatch:
    """Parse one CSW/TasStats scorecard CSV export into a :class:`CswMatch`. Pure; never raises on
    partial/odd input — it records a warning and keeps going, preserving the unknown as unknown."""
    m = CswMatch()
    lines = text.splitlines()
    inns: CswInnings | None = None
    in_bowling = False
    collecting_fall = False
    bat_order = 0
    bowl_order = 0
    inns_seq = 0   # running match innings number (CSW labels "Nth Innings" PER SIDE, not per match)

    for raw_line in lines:
        line = raw_line.rstrip("\n")
        stripped = line.strip()

        # Fall-of-wicket lines may wrap across several physical lines.
        if collecting_fall:
            if _FALL.search(line):
                if inns is not None:
                    _append_fall(inns, line)
                continue
            collecting_fall = False  # fall through to normal handling

        if stripped == "":
            in_bowling = False
            continue

        if stripped.startswith("#") and m.match_number is None:
            _parse_header(line, m)
            continue
        if stripped.lower().startswith("at ") and m.venue is None:
            _parse_venue_line(line, m)
            continue

        low = stripped.lower()
        if low in ("summary",) or low.startswith("close of play"):
            inns = None
            in_bowling = False
            continue
        if low.startswith(("captains:", "toss:", "umpires:", "award:")):
            _parse_trailer_line(stripped, m)
            continue

        # "<Team> - bowling" starts the bowling block of the current innings.
        bowl_hdr = re.match(r"^(.*?)\s*-\s*bowling\s*$", stripped, re.IGNORECASE)
        if bowl_hdr:
            in_bowling = True
            bowl_order = 0
            if inns is not None and inns.bowling_team is None:
                inns.bowling_team = _opt(bowl_hdr.group(1))
            continue

        cells = _cells(line)
        if not cells:
            continue

        # Batting innings header: "<Team>,Nth Innings,Runs,..."
        if len(cells) >= 2 and _INNINGS_HDR.match(cells[1]):
            inns_seq += 1
            inns = CswInnings(sequence=inns_seq, batting_team=cells[0].strip())
            m.innings.append(inns)
            in_bowling = False
            bat_order = 0
            continue

        if stripped.lower().startswith("fall:"):
            if inns is not None:
                _append_fall(inns, line)
            collecting_fall = True
            continue

        if in_bowling:
            if _is_bowling_header(cells):
                continue
            if inns is not None and _opt(cells[0]):
                bowl_order += 1
                inns.bowling.append(_parse_bowling_row(bowl_order, cells))
            continue

        # Within a batting block: extras / total / batter rows.
        second = cells[1] if len(cells) > 1 else ""
        if second.lower().startswith("extras") or stripped.lower().startswith("extras"):
            if inns is not None:
                inns.extras = _parse_extras(line)
            continue
        if second.lower().startswith("total") or cells[0].lower().startswith("total"):
            if inns is not None:
                _parse_total(cells, inns)
            continue
        if _opt(cells[0]) and inns is not None:
            bat_order += 1
            inns.batting.append(_parse_batting_row(bat_order, cells))
            continue

    # Fill in each innings' bowling_team from the two sides when it was not stated explicitly.
    for i in m.innings:
        if i.bowling_team is None and len(m.teams) == 2 and i.batting_team in m.teams:
            i.bowling_team = next((t for t in m.teams if t != i.batting_team), None)

    if not m.innings:
        m.warnings.append("no innings were parsed from the file — check the export format")
    return m


def _append_fall(inns: CswInnings, line: str) -> None:
    for wk, score, who in _FALL.findall(line):
        w = int(wk)
        if any(f.wicket == w for f in inns.fall):
            continue
        inns.fall.append(CswFall(wicket=w, score=int(score), batter=_opt(who)))
