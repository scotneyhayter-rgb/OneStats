# Awards Centre & Trophy Cabinet — Implementation Report

Per Master Spec Part 27. Honest status: what is **implemented and tested**, **partial**,
**awaiting assets/approval**, or **not yet implemented**. Nothing is claimed complete beyond what the
tests and build actually demonstrate. Branch: `claude/awards-centre-foundation`.

## Executive summary

A working, tested Awards Centre foundation across the full stack: the canonical award-identity model
("one award, many historical versions"), direct administrative award entry, bulk historical entry,
existing-recognition integration, Player/Person and Organisation Trophy Cabinets, a trophy design
library with honest placeholder artwork, award-winner calculation over the existing report engine,
a Premiership Cabinet, Trophy Heritage Stories, cabinet viewing modes, the award lifecycle (rename vs
in-place correction), immutable official decision snapshots, and public-export preparation.
Six additive migrations (`0077`–`0082`), all FORCE-RLS; **29 award domain tests pass**; the **full
backend suite is green except one pre-existing failure** unrelated to this work
(`test_workspaces::test_create_and_duplicate_prevention`, which also fails on `main @ 0076`); frontend
`tsc` + `vite build` clean throughout.

## Feature-by-feature completion register

| Phase | Area | Status |
|---|---|---|
| 1 | Audit, specs stored verbatim, architecture plan, traceability matrix | **Implemented** (docs) |
| 2 | Award identity (`award_definition`→`award_version`→`physical_trophy`/`design_period`→`award_presentation`→recipients); 9 permissions; Org Trophy Cabinet on Records & Achievements; Manage Awards; guided Add Award Winner | **Implemented & tested** |
| — | Merged/predecessor clubs (Moyston + Rhymney → Rhymney/Moyston): awards stay bound to the awarding club; cabinet includes predecessors on opt-in | **Implemented & tested** |
| 3 | Design periods (9, configurable), trophy design library, coverage matrix, assignment, resolution priority, SVG renderer | **Implemented & tested** — artwork is representative placeholders (real art outstanding) |
| 4 | Historical Award Entry (bulk) with preview, duplicate detection, bulk verify | **Implemented & tested** |
| 5 | Existing recognition integration (link `person_recognition`/`honour`, non-destructive, never auto-verified); Service & Leadership Recognition | **Implemented & tested** |
| 6 | Player & Person Trophy Cabinets on profiles; single-source-of-truth across displays | **Implemented & tested** |
| 7 | Award-winner determination: Calculate Candidates over the existing report engine; confirm → presentation; candidates never auto-official | **Implemented & tested** (extends the existing builder; advanced builder breadth is partial — see outstanding) |
| 8 | Premiership Cabinet: recognition items without inflating the premiership count | **Implemented & tested** |
| 9 | Trophy Heritage Stories; "Awards Named in Their Honour"; viewing modes (Trophy Cabinet / Honour Board / Season / Player / Timeline / Most Decorated) | **Implemented & tested** |
| 10 | Public export preparation (approved/public only; excludes confidential; no auto-publish) | **Implemented & tested** |
| 11 | Acceptance pass + this report | **Implemented** |

## Database migrations

| Migration | Adds |
|---|---|
| `0077_award_identity` | award_definition, award_version, physical_trophy, design_period, award_presentation, award_presentation_recipient + 9 permissions |
| `0078_trophy_graphics` | trophy_graphic_asset, award_design_assignment, award_presentation.trophy_graphic_asset_id, award_definition.category |
| `0079_premiership_recognition` | premiership_recognition_item |
| `0080_trophy_heritage` | trophy_heritage_story |
| `0081_award_version_change` | award_version.change_type / change_reason (rename vs in-place correction) |
| `0082_award_decision_snapshot` | award_decision_snapshot (immutable record of a calculated determination) |

All additive, FORCE RLS + workspace-isolation, applied `0076→0082` and cleanly downgraded during testing
so the shared dev DB was left at `0076`. No existing verified statistics or historical records altered.

## Acceptance-test coverage (Admin §13 AT-1…22)

Covered by `services/api/tests/test_awards.py` (29 tests) + the permission/RLS tests. Highlights:
AT-1/3/4/5 non-statistical & manual awards from Records; AT-2/9 trophy-profile actions; AT-6 non-playing
recipient; AT-10 correct historical name (pre-rename winner keeps old name); AT-12 year-only dates;
AT-13 joint recipients; AT-14/15 bulk entry + duplicate detection; AT-16 correction; AT-8/§6 recognition
integration without duplication; AT-9 leadership ≠ award; AT-17/18 cross-cabinet single record; AT-20/21
backend permissions + cross-workspace isolation; AT-22 public export excludes confidential/unapproved.
AT-11 (trophy design assignment) is covered at the placeholder level. UI-screenshot acceptance (Part 25)
is **outstanding** (see below).

## Security

FORCE RLS + workspace + organisation isolation on every new table; nine separately-configurable,
backend-enforced permissions; mutations gated server-side (never button-hiding alone); every mutation
audited via the existing audit trail; verification/approval always a human act (never auto-verified).

## Statistical & historical accuracy

The existing statistics/report engine is reused (`reports.catalogue.report_rows`) — no competing
engine. Unknown stays unknown (nullable dates/precision; explicit unknown-recipient/not-presented/
disputed states); the RMCC Terry Bond example's unconfirmed details were not invented; calculated
candidates are suggestions, never official.

## Outstanding / not yet implemented

- **Live visual QA & screenshots (Part 25/27)** — needs the app running this branch's code with sign-in;
  not performed here. The PR is also not yet opened (`gh` unauthenticated in the build environment).
- **Professional trophy artwork & actual photos** — only representative SVG placeholders ship; see
  `docs/awards/ASSET_MANIFEST.md`. Period-specific art and photo uploads via a Design Studio are outstanding.
- **Advanced Report Builder breadth (Part 13)** — points/voting/hybrid/nested-logic/weighted formulas,
  comparison (Most Improved) and reusable season params are not yet built; Phase 7 links a saved report
  and computes/confirms candidates over the existing engine. **Immutable decision snapshots (Part 14) ARE
  implemented** (migration `0082`: `award_decision_snapshot`, written on confirm; a read-only discrepancy
  check re-evaluates without ever rewriting the recorded winner).
- **Award lifecycle wizard (Part 4)** — in-place version **correction vs rename** is now implemented
  (migration `0081`: `change_type`/`change_reason`; `definitions.correct_version`; a rename-vs-correction
  choice in the UI). The fuller wizard branching (dedication / sponsor change / qualification change /
  physical-trophy replacement, each with a preview of affected presentations) is still outstanding.
- **Per-historical-version cabinet graphics (Part 9)**, QR codes (Part 19), Virtual Trophy Room page
  (Part 19), OCR/Trove research extensions (Part 17), perpetual-register-specific screens (Part 10),
  and static public-site generation/GitHub publishing (Part 20) — the export payload is prepared but the
  publish step is intentionally not wired.

## Release restrictions honoured (Part 26)

No installer rebuilt, no GitHub release, no deploy to the live site, no auto-publish of award records,
no verified statistics overwritten, no invented historical facts, no credentials exposed. Work is on an
isolated branch in a git worktree; the shared `main` checkout was never switched or reset.
