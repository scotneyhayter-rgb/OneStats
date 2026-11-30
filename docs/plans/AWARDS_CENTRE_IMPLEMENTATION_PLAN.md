# Awards Centre & Trophy Cabinet — Architecture & Phased Implementation Plan

**Status:** Phases 1–11 delivered on this branch (migrations `0077`–`0080`, `domain/awards/*`, the
`/workspaces/{id}/awards` API, and `features/awards/*` on Records & Achievements + profiles). 27 award
domain tests pass; the full backend suite is green except one pre-existing failure unrelated to this
work; `tsc` + `vite build` clean. See [AWARDS_CENTRE_FINAL_REPORT.md](AWARDS_CENTRE_FINAL_REPORT.md) for
the honest completion register and what remains outstanding (live visual QA/screenshots, professional
artwork, advanced report-builder breadth, lifecycle wizard, QR codes, Virtual Room page, research/OCR
extensions, and the publish step). No installer/release/deploy/auto-publish performed.
**Branch:** `claude/awards-centre-foundation`.
**Authoritative specs:** [AWARDS_CENTRE_MASTER_SPEC.md](../specifications/AWARDS_CENTRE_MASTER_SPEC.md) and
[AWARDS_ADMIN_ENTRY_SPEC.md](../specifications/AWARDS_ADMIN_ENTRY_SPEC.md). This plan and the
[requirements traceability matrix](AWARDS_CENTRE_REQUIREMENTS_TRACEABILITY.md) are living documents,
updated after every phase. They never replace the specs.

---

## 1. Phase 1 audit — what already exists (reuse, do not rebuild)

Inspected on `main` at `0076_media_provider_s3` (migration head). Findings, with the exact reusable
building blocks:

| Area | Where | Reuse decision |
|---|---|---|
| **Life Members / honorary / club awards** | `honour` table (migration [0048](../../services/api/onestats/db/migrations/versions/0048_honours.py)); domain `records/honours.py`; API `records.py` (`honour.manage`). Largely empty in practice. | Relate to, do **not** replace. `award_presentation` becomes canonical; `honour` rows link in via the integration tool (Phase 5). |
| **Per-person recognition (the People screen)** | `person_recognition` (free-text `recognition_type`/`title`, org-scoped, `awarded_on`/`season_label`), migration [0016](../../services/api/onestats/db/migrations/versions/0016_player_profiles.py). **The Daniel Taylor 2015 Life Member record lives here.** | Preserve. Non-destructive link to `award_presentation`; never re-key or auto-verify. |
| **Leadership appointments** | `person_leadership` (President/Secretary/Treasurer, free-text `role`, org-scoped). | Stays **Service & Leadership Recognition** — never converted to a trophy (Master §4, Admin §6). |
| **Unified read already exists** | `honours.list_honorary_members()` already merges `honour` + `person_recognition` and de-dupes. | Model the canonical read the same way; this proves the "single source of truth" read pattern (Master §5). |
| **Premierships** | `premiership` + `premiership_team` (shared = 2 winner rows on ONE record), migration [0023](../../services/api/onestats/db/migrations/versions/0023_premiership.py). | Premiership Cabinet (Phase 8) adds *recognition items* (cup/shield/pennant/flag/banner/medal) over the existing record — **no change to premiership totals**. |
| **Records & Achievements** | API `api/v1/records.py` (prefix `/workspaces/{id}/records`, `match.view`); Records Engine `reports/record_book.py`, `domain/records/*`. Frontend: see §7. | Organisation Trophy Cabinet is a new section on this page + new endpoints under the same router family. |
| **Player profiles & reports** | `person_profile` et al. (0016); `reports/player_pdf.py`. `verification_status` vocab = `unverified/supported/verified/disputed/corrected`. | Player Trophy Cabinet (Phase 6) is a profile section reading the canonical presentations. |
| **Report Builder + saved reports** | `saved_report` (migration [0049](../../services/api/onestats/db/migrations/versions/0049_saved_report.py), name + report-key + JSONB `config`); `reports/builder.py`, `reports/catalogue.py` (91-report catalogue incl. scoped rankings), `domain/stats/saved_reports.py`. | Custom Report Builder (Phase 7) **extends** `saved_report`; never a competing engine (Master §6). |
| **Statistics engine** | `domain/stats/*`, `reports/*`. Honesty guarantees (unknown ≠ zero, known-minimum, qualified flags). | Awards read through it; never recompute stats independently. |
| **Media** | `media_asset` (+ `media_provider_s3`, 0076). | Trophy photographs and supporting documents reference `media_asset`. |

**Conventions confirmed and adopted verbatim:** every table is workspace-FK + `ENABLE`/`FORCE ROW LEVEL
SECURITY` + a `*_workspace_isolation` policy on the `onestats.workspace_id` GUC; permissions are seeded
in-migration and granted to `super_admin`/`workspace_admin`; routers use `require_permission(...)`,
`workspace_transaction`, `_s()` UUID-stringify, and `audit.write_audit(... ctx.audit_kwargs())`.

---

## 2. Canonical data model (Master §1; Phase 1 items 7–12)

The model separates **permanent identity** from everything that changes over time. One award keeps a
single `award_definition.id` for its whole life while names, trophies, sponsors, criteria and graphics
change around it.

```
organisation
   └─ award_definition            (PERMANENT identity: never renamed, never re-keyed)
        ├─ award_version*          (effective-dated: official name, sponsor, criteria of THAT era)
        │     └─ saved_report?     (statistical awards link a report config; optional)
        ├─ physical_trophy*        (the actual cup/shield/medal objects over time)
        ├─ award_design_assignment* (per design-period default graphic; explicit, not silent)
        └─ award_presentation*     (CANONICAL single source of truth — one award given, one season)
               ├─ award_presentation_recipient*   (individual / joint / team / org / non-playing)
               └─ (snapshots its own version_id + chosen graphic → history never shifts)

organisation
   ├─ design_period*              (9 configurable historical periods; names + boundaries editable)
   └─ trophy_graphic_asset*       (≥4 distinct per award-category per period; photo > artwork)

trophy_heritage_story             (narrative per definition/trophy/version; Phase 9)
```

### 2.1 `award_definition` — permanent identity
`id, workspace_id, organisation_id, code (stable slug), award_kind
(statistical|non_statistical|hybrid|service), statistical_classification (nullable, e.g.
'batting_average' — the engine category, SEPARATE from any display name), commenced_season,
commenced_date, commenced_precision, retired_season, retired_date, status
(proposed|active|retired), notes, created_*`.
- The official **name is never stored here** — it lives on versions, so renames never rewrite history.
- `statistical_classification` is the engine mapping; the official name is a separate, human-facing
  concept (Master §1 "custom-named awards vs statistical classification").

### 2.2 `award_version` — effective-dated historical version
`id, workspace_id, award_definition_id, official_name, short_name, sponsor, determination_method,
qualification_criteria, applicable_grade_scope (text/json), effective_from_season,
effective_from_date, effective_to_season, effective_to_date, precision, saved_report_id (nullable),
status, created_*`.
- **RMCC worked example (unknown fields stay NULL — not invented):**
  definition `code=batting-average`, classification `batting_average`;
  version A `official_name="Batting Average Award"`, effective_to ≈ 2014 (exact season unconfirmed →
  NULL/precision=approx); version B `official_name="Terry Bond Batting Average Trophy"`,
  effective_from 2015. A presentation for 2008 resolves to version A → shows the *old* name; a 2019
  presentation resolves to version B. Both names appear independently in the cabinet, one continuous
  history. Commencement date, exact transition season, criteria, grades, trophy history and heritage
  story are **left unknown** per Master §1.

### 2.3 `physical_trophy`
`id, workspace_id, award_definition_id, name, description, trophy_type
(cup|shield|pennant|flag|banner|medal|plaque|other), acquired_season, acquired_date, retired_season,
retired, provenance, media_asset_id (photograph, nullable), created_*`.

### 2.4 `design_period` (Master §1 "nine recommended periods", org-configurable)
`id, workspace_id, organisation_id, name, start_year (nullable), end_year (nullable), sort_order,
source (seed_default|custom), created_*`.
- Seeded on demand with the nine defaults (Before 1850 / 1850–1899 / 1900–1919 / 1920–1939 /
  1940–1959 / 1960–1979 / 1980–1999 / 2000–2014 / 2015 onwards); names + boundaries fully editable.

### 2.5 `trophy_graphic_asset` (Phase 3)
`id, workspace_id, organisation_id (nullable = shared library), award_category, design_period_id,
asset_kind (placeholder_svg|representative|photograph|verified_historical), media_asset_id (nullable),
svg_key (nullable), label, is_artwork_outstanding (bool), sort_order, created_*`.
- ≥4 (prefer ≥6) genuinely distinct alternatives per category per period, incl. premiership categories.
- **Honesty (Master §1 / §6.8):** generated SVG/placeholder art is shipped with
  `is_artwork_outstanding=true` and recorded in an asset manifest; **real photographs / verified
  historical designs take precedence** (`asset_kind` ordering). Generated icons/emoji are never
  presented as finished professional trophy art.

### 2.6 `award_design_assignment` (Phase 3)
`id, workspace_id, award_definition_id (or version_id), design_period_id, trophy_graphic_asset_id,
created_*`. Explicit per-period default. **Updating an org default must not silently change historical
assignments** (Master §1): each `award_presentation` *snapshots* its chosen graphic, so changing a
default only affects new/unassigned presentations.

### 2.7 `award_presentation` — THE canonical record (Master §5, Admin §10)
`id, workspace_id, organisation_id, award_definition_id, award_version_id (the historically applicable
version → correct historical name), competition_id (nullable), grade_id (nullable), season_id
(nullable), season_label (nullable), presentation_year (nullable), presentation_date (nullable),
date_precision (exact|season|year|approx|unknown), determination_method
(statistical|committee|voting|points|hybrid|historical_record|other), reason, citation,
statistical_achievement (text/json, nullable), saved_report_id (nullable), trophy_graphic_asset_id
(nullable snapshot), physical_trophy_id (nullable), presentation_status
(presented|not_presented|unknown_recipient|disputed), verification_status
(unverified|supported|verified|disputed|corrected), public_visible (default false),
source_system, source_ref, notes, created_*, updated_*`.
- Every internal display reads this one record (Admin §10). No competing per-display tables.
- `date_precision` covers exact / season / calendar-year-only / approximate / unknown (Admin §3).

### 2.8 `award_presentation_recipient` — joint / team / non-playing (Admin §4)
`id, workspace_id, award_presentation_id, person_id (nullable), team_id (nullable), organisation_id
(nullable), recipient_type (player|former_player|administrator|volunteer|coach|umpire|scorer|
life_member|honorary_member|contributor|team|organisation|other), role (recipient|joint_recipient),
sort_order, created_*`. Exactly one of person/team/org set per row; multiple rows = joint recipients.

### 2.9 Linking to existing recognition (Phase 5; non-destructive)
`award_presentation.origin_recognition_id` / `origin_honour_id` (nullable) record that a presentation
was created from, or linked to, an existing `person_recognition` / `honour` row — so existing records
are **exposed, not duplicated** (Master §5, Admin §5). Leadership (`person_leadership`) is never linked
here.

---

## 3. Custom Report Builder architecture (Master §6; Phase 7)

Extends `saved_report` (no new engine). A statistical `award_version` references a `saved_report_id`.
"Calculate Award Winners" runs the linked report through the existing deterministic engine and returns
**candidates** — never official winners. Calculated historical candidates are stored (or presented) as
suggestions and require explicit administrator confirmation to become an `award_presentation`
(Master §6, Admin §7 "require review rather than guessing"). Builder additions (Phase 7): historical
report versions, nested filters, ranking, tie-breakers, points systems, voting systems, hybrid awards.

---

## 4. Permissions (Admin §12 — separately configurable, backend-enforced)

New permission keys (seeded in-migration; granted to `super_admin`/`workspace_admin`, then
individually re-assignable):

| Key | Governs |
|---|---|
| `award.view` | Viewing awards / cabinets (public & read-only users) |
| `award.define` | Creating/retiring award definitions & versions |
| `award.record` | Recording award recipients (presentations) |
| `award.edit` | Editing/correcting recipients |
| `award.verify` | Verifying historical awards |
| `award.approve` | Approving official awards |
| `trophy.design.manage` | Managing trophy designs / assignments |
| `heritage.manage` | Managing Trophy Heritage Stories |
| `award.publish.approve` | Approving public publication of award records |

FORCE RLS + workspace isolation + organisation isolation preserved. **Never rely on hiding buttons** —
every mutating endpoint is gated server-side (Admin §12). Read endpoints use `award.view`; public
export excludes non-`public_visible` / unapproved records (Admin §13.22).

---

## 5. Database migrations

| Migration | Phase | Contents |
|---|---|---|
| `0077_award_identity` | 2 | `award_definition`, `award_version`, `physical_trophy`, `design_period`, `award_presentation`, `award_presentation_recipient` + the 9 permissions. FORCE RLS on all. **down_revision pinned at commit time to the then-current head** (see §8 coordination). |
| `0078_trophy_graphics` | 3 | `trophy_graphic_asset`, `award_design_assignment`. |
| `0079_award_candidates` | 7 | candidate storage for Calculate Award Winners (if stored). |
| `0080_trophy_heritage` | 9 | `trophy_heritage_story`. |

Additive only. No existing verified statistics or historical records are overwritten (Master §7, §10).

---

## 6. Phase sequence (one PR per increment)

- **Phase 1 — Audit & Architecture (this branch, docs only).** Specs stored; this plan; traceability
  matrix. ✅ done.
- **Phase 2 — ✅ delivered on this branch.** Migration `0077_award_identity` (6 tables + 9 permissions,
  FORCE RLS); `domain/awards/` (definitions/versions, presentations/recipients, design-period seeding,
  cabinet read); `/workspaces/{id}/awards` API (10 endpoints); `features/awards/OrganisationTrophyCabinet.tsx`
  mounted on Records & Achievements with Manage Awards, the guided Add Award Winner (live historical-version
  resolution, joint/non-playing recipients, inline person create), and clickable honour boards. 12 DB
  tests green; migration up+down verified on a copy of the dev DB; `tsc` + `vite build` clean.
- **Phase 2 — Award identity foundation + Organisation config + Org Trophy Cabinet (first vertical
  slice).** Migration `0077`; domain `domain/awards/*`; API `/workspaces/{id}/awards`; create / rename
  (new version) / retire definitions; effective-dated versions; create an `award_presentation` with
  recipients; seed the 9 default design periods on demand. **Organisation Trophy Cabinet** section on
  Records & Achievements (read, clickable trophy → honour board) **plus** a working **Add Award
  Winner** guided form and **Manage Awards** (Admin §1/§3 — direct admin entry is *not* deferred).
  Fictional demo data. `pytest` green; cabinet renders in `apps/desktop`.
- **Phase 3 — Trophy graphics & design periods.** `trophy_graphic_asset` library + SVG placeholder set
  (≥4/category/period) + asset manifest + design assignment + automatic historical design selection +
  presentation-specific override. Real artwork flagged outstanding.
- **Phase 4 — Historical Award Entry.** Spreadsheet-style bulk entry, Import Award Winners, import
  previews, duplicate detection, bulk verification, unknown/not-presented/disputed states.
- **Phase 5 — Existing recognition integration.** Non-destructive link/migration tool
  (`person_recognition`/`honour` → presentation): identify → match award → preview → confirm ambiguous
  → link. Preserve Daniel Taylor 2015; preserve verification status; Service & Leadership Recognition
  section for `person_leadership`.
- **Phase 6 — Player & Person Trophy Cabinets.** Profile sections + Player Profile Report integration;
  cross-display synchronisation (one record, many views).
- **Phase 7 — Custom Report Builder extension.** Candidates / Calculate Award Winners / tie-breakers /
  points / voting / hybrid / historical report versions.
- **Phase 8 — Premiership Cabinet.** Recognition items over existing premiership records without
  inflating totals.
- **Phase 9 — Heritage Stories, viewing modes, Virtual Trophy Room.** Trophy Heritage Stories,
  commemorative biographies, historical photographs; Honour Board / Season / Player / Historical
  Timeline / Most Decorated modes; Virtual Trophy Room (does not replace the Records-page cabinet).
- **Phase 10 — Public website publishing integration.** Approved + `public_visible` records prepared
  for the existing publishing workflow; never auto-published.
- **Phase 11 — Acceptance test pass.** All 22 Admin §13 scenarios + Master acceptance items; polish.

---

## 7. Frontend integration (confirmed against the live `apps/desktop` tree)

*(This section is finalised from the frontend audit; see the traceability matrix for per-requirement
component mapping.)* Organisation Trophy Cabinet mounts as a prominent section on the existing Records
& Achievements page; admin actions (Add Award Winner, Calculate Award Winners, Historical Award Entry,
Manage Awards, Import Award Winners, Edit Award History) render only when the user holds the relevant
permission — gating is cosmetic on top of backend enforcement. A new typed API client module and a new
`features/awards/` folder follow the most recent feature folder as the template.

---

## 8. Coordination & constraints (Master §7 item 20, release restrictions §10)

- **Migration revision race:** six sibling sessions share the `main` checkout and add migrations. Head
  was `0076` at audit. `0077_award_identity`'s `down_revision` is pinned to the **actual current head**
  immediately before committing the migration, and `alembic heads` is re-checked then. If a sibling has
  taken `0077`, this feature renumbers — no merge-time multi-head.
- Work happens in an **isolated git worktree** (`claude/awards-centre-foundation`); the shared `main`
  checkout is never switched or reset.
- **Do not:** rebuild the installer, publish a GitHub release, deploy to the live site, or auto-publish
  award records (Master §10, Admin §14). All require separate approval.
- **Do not invent** historical facts, recipients, dates, criteria or trophy photographs — unknown stays
  unknown (Master §1). Demos use fictional organisations/players/stats.
- Preserve FORCE RLS, workspace + organisation isolation, audit trails, and the existing statistics
  engine (never a competing one).
- No RMCC-specific requirement is hardcoded into the reusable architecture (Master §1).

---

## 9. Reconciliation with the full 27-part master spec

The complete 27-part spec ([AWARDS_CENTRE_MASTER_SPEC.md](../specifications/AWARDS_CENTRE_MASTER_SPEC.md))
was supplied after Phase 2 was built. The Phase-2 architecture is consistent with it — the Part 2
concept separation (identity / versions / physical trophy / graphics / periods / presentations /
recipients / stories / commemorated / decision snapshots) maps directly onto the data model in §2. The
phase sequence in §6 aligns with the spec's **Part 23** phases (my Phase 2 = Part 23 P2; graphics =
P6; bulk historical entry = P2 guided entry; recognition linking relates to Part 15; player/person
cabinets = P7; report builder = P3/P4; premiership = P10; heritage = P9; public publishing = P14;
acceptance pass = P15/Part 24). Deliberate **Phase-2 simplifications to revisit** (recorded honestly, not
defects):

- **Org Cabinet display granularity (Part 9).** The spec's stated *default* is one graphical trophy per
  distinct historical **version** (the RMCC example shows *both* "Batting Average Award" and "Terry Bond
  Batting Average Trophy" as separate entries), with grouping by identity/version/physical/category as
  alternatives. Phase 2 shows **one card per award identity** with former names listed — a sound
  text-first MVP before graphics exist. The per-version graphical entries + grouping modes land with the
  design library (Phase 3 / Part 23 P6–P8), which is also where "don't inflate counts from versions"
  gets its visual test.
- **`award_version` fields.** Part 4 lists more version fields than Phase 2 stores. To be added as their
  phases land: `design_period_id`, `physical_trophy_id`, commemorated-person link, heritage-story link,
  donor, `reason_for_change`, linked report **config version**, `verification_status`, `public_visible`.
- **Award lifecycle wizard (Part 4).** Phase 2 "Rename" always creates a new version. The full wizard
  (correction vs rename vs sponsor/dedication/qualification/physical-trophy/retirement/… with
  in-place correction that does *not* spawn a version) is Phase 2-completion / config work.
- **Official decision snapshots (Part 14)** — immutable versioned calculation snapshots — are Phase 7
  (calculations), per the spec.
- **Security roles (Part 22).** The spec lists ten roles (Super Admin / Org Admin / Researcher /
  Verifier / Award Editor / Report Creator / Report User / Voting Admin / Authorised Voter / Read-only).
  Phase 2 adds nine *permission keys* that attach to the existing RBAC role model; mapping keys onto
  these named roles (and the voting ones) is done as voting/report features land.
### Merged / amalgamated organisations (Part 1 "merged/predecessor", Part 4/10 "continuation after merger", Part 9 "predecessor orgs")

Worked case: **Moyston CC** and **Rhymney CC** each ran their own awards to 1993/94; **Rhymney/Moyston
CC** started its awards in 1994/95. These are **three distinct `organisation` identities** in one
workspace, linked by the existing `organisation_relationship` lineage model (migration 0009;
`merger`/`amalgamation`/`predecessor`/`successor` edges, time-bounded, reversible) — reused, not
reinvented.

- **Awards never move.** Each `award_definition`/`award_presentation` stays bound to the org that
  actually awarded it, so a 1990 Moyston award is forever a Moyston award — never retrospectively
  attributed to the merged club (upholds Part 4 "do not retrospectively rename/reassign").
- **Delivered in Phase 2:** `cabinet.organisation_cabinet(..., include_predecessors=True)` (and the
  `/awards/cabinet?include_predecessors=` param + a UI toggle "Include predecessor clubs") pulls the
  award history of lineage-linked predecessor orgs into the merged club's Org Trophy Cabinet, each
  trophy **tagged with its awarding org** (`organisation_name`, `is_predecessor`). The predecessor's own
  cabinet is unchanged, and the merged club's default view excludes them (explicit opt-in, per Part 9).
  `cabinet.predecessor_org_ids()` resolves lineage edges in either direction. Tested
  (`test_merged_club_shows_predecessor_awards_without_reassigning`).
- **Deferred (later phase):** an explicit **award continuation** link (`award_definition
  .continues_award_definition_id` self-FK) so an admin can record that, e.g., the merged club's Batting
  Average Award *continues* a predecessor's — an admin decision, never auto-combined by similar name
  (Part 4/10). Also: multi-hop lineage traversal, and per-org grouping headers in the cabinet UI.

- **Part 26 repo caution** confirmed: app repo `github.com/scotneyhayter-rgb/OneStats`; the RMCC public
  site repo `scotneyhayter-rgb/rmcc-stats` is separate and only touched in the publishing phase.
