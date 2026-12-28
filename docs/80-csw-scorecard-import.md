# 80 — CSW / TasStats scorecard import (licensed, private)

Import match scorecards exported by the **CSW / TasStats** desktop app (Ric Finlay / Tastats) into a
OneStats workspace. CSW exports one match at a time to a CSV via its own Save feature.

> **Licensing.** CSW data is licensed third-party data for the owner's **personal, non-commercial,
> non-distributed** use only. It must stay private: every imported row is tagged `source_system='csw'`,
> enters as an **unapproved draft**, and is **never** published to the public website. The real CSW
> export is **never committed** to the repository — tests use synthetic fixtures that mimic the format.

## What it does

- **Parser** — `onestats/domain/csw/parser.py`, `parse_csw_scorecard(text) -> CswMatch`. Pure / zero-I/O:
  it turns one CSW CSV into a typed match object (header, teams, per-innings batting with captain `*` /
  keeper `+` markers and mapped dismissals, extras, totals, fall of wickets, bowling, umpires, toss,
  result, player of the match). **Unknown stays unknown** — a blank or `-` field becomes `None`, never
  `0`, and nothing is invented. It is generic across classes (Test / ODI / T20I / First Class), driven by
  the CSV content.
- **Importer** — `onestats/domain/csw/importer.py`, `import_match(conn, workspace_id, actor, *, match,
  source_ref=None, notes=None)`. Writes the parsed match into the **chosen workspace** through the
  existing domain services (match / innings / batting / bowling / fall-of-wicket / officials), as a
  `status='draft'`, `source_system='csw'`, **unapproved** record. It never calls `set_approval`, so the
  data enters the normal verify/review flow and does not count in official statistics until a human
  verifies it. Guarantees:
  - **Idempotent** on `source_ref` (defaults to `#<match number>`): re-importing replaces the previous
    unverified draft; an already-verified match is **never overwritten** (returns `skipped_verified`).
  - **Never auto-merges identities**: players/teams resolve by a CSW source identity (stable within the
    workspace) or are created fresh. An existing same-name person from another source is only surfaced as
    a weak duplicate-review (`person_resolution`) for a human — never merged automatically. Dismissal/fall
    short-names (e.g. `b Zed`) are matched back to the full name (`ZZ Zed`) within the match so they
    resolve to the same person, not a duplicate.
  - **Honest partial**: home/away is not recorded by CSW, so sides are a positional placeholder and
    `home_away_known=false` (excluded from home/away splits). Venue, end date, class label, season and
    player of the match are recorded in the match notes (not yet resolved to their own records).
- **API** — `POST /api/v1/workspaces/{id}/csw/preview` (parse only, writes nothing) and
  `.../csw/import` (parse + import). Both require the `import.manage` permission. Body:
  `{ "csv_text": "...", "source_ref": "...optional...", "notes": "...optional..." }`.

## The never-publish guard

`onestats/domain/csw/guard.py` is the single source of truth for non-publishable sources
(`NEVER_PUBLISH_SOURCES = ("csw",)`). CSW data may feed the workspace's **own in-app** statistics once
approved (personal use), but it must never reach **public** output. Three enforcement points:

1. **Published aggregates** — the statistics engine exposes
   `engine.exclude_sources_from_public(sources)`; `publishing._snapshot` enters that scope while building
   every public report/profile snapshot, so published aggregates exclude `source_system='csw'`. In-app
   statistics (computed outside the scope) are unaffected. The exclusion filters on `match.source_system`
   via the engine's shared `WHERE` builder — no stats-ledger schema change.
2. **Scorecards** — `publishing.render_scorecard_html` refuses a CSW-sourced match
   (`source_not_publishable`): a licensed scorecard is for in-app use only.
3. **Player profiles** — `publishing.create_publication(kind="player_profile", ...)` refuses a person
   whose figures draw on a CSW-sourced match.

Because published snapshots are built CSW-clean, the static site export (`publishing.site_export`,
GitHub Pages) carries no CSW data by construction.

## Retargeting to another workspace / class later

The parser and importer are generic. To load into a different workspace (e.g. an International One Day or
a First Class workspace), call `import_match` with that `workspace_id`; the class/format is taken from the
CSV header (`format_hint`), not hardcoded. The same guard applies in every workspace.

## Tests

- `tests/test_csw_parser.py` — pure parser (synthetic fixture `tests/fixtures/csw_sample.csv`).
- `tests/test_csw_import.py` — DB-backed: unapproved draft, scorecard body, dismissal mapping,
  idempotency, never-overwrite-verified.
- `tests/test_csw_publish_guard.py` — DB-backed: CSW excluded from public scorecards, profiles and
  published aggregates, while still counting in the workspace's own in-app stats.

## Limitations / follow-ups

- Venue, season and competition are recorded in notes, not resolved to their own records yet.
- Dismissal bowler/fielder names are matched to the match's own players by surname; a genuinely ambiguous
  surname falls back to the raw token (a reviewer can resolve it).
- A prod data load (e.g. the pre-2005 Test gap) is a separate, user-initiated action and is **out of
  scope** here — this change only adds the importer and its guard.
