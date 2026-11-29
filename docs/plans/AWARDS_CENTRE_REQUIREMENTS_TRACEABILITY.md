# Awards Centre — Requirements Traceability Matrix

Maps every requirement in both authoritative specs to an implementation phase and an acceptance test.
Living document — updated as phases land. IDs: **M-§n** = Master Spec section n; **A-§n** = Admin
Entry Spec section n. Acceptance tests **AT-1 … AT-22** are the Admin §13 scenarios; **ATx-** are
additional derived tests. "Phase" refers to
[the implementation plan](AWARDS_CENTRE_IMPLEMENTATION_PLAN.md) §6.

## Master Specification

| ID | Requirement | Phase | Acceptance test |
|---|---|---|---|
| M-§1.a | Permanent award identity independent of name/version/trophy/graphics/period/criteria/report/presentation/recipient/person/story | 2 | ATx-identity-stable (definition id unchanged across rename) |
| M-§1.b | Award continues while name/appearance/sponsor/criteria change | 2 | AT-10, ATx-version-resolve |
| M-§1.c | RMCC example: Batting Average Award → Terry Bond Batting Average Trophy (2015); both names independently represented, one history | 2 | AT-10, ATx-both-names |
| M-§1.d | Do not invent unconfirmed RMCC details (commencement, transition season, criteria, grades, trophy history, story) | 2 | ATx-unknown-null (unknowns stored NULL) |
| M-§1.e | Nine recommended, org-configurable historical design periods (names + boundaries editable) | 3 | ATx-design-periods-seed, ATx-period-edit |
| M-§1.f | ≥4 (prefer ≥6) distinct graphics per category per period, incl. premiership | 3 | ATx-graphics-count |
| M-§1.g | Real photographs / verified designs take precedence over representative artwork | 3 | ATx-photo-precedence |
| M-§1.h | Default-graphic updates must not silently change historical assignments | 3 | ATx-no-silent-change (presentation snapshot) |
| M-§1.i | Every org independently configures awards/names/dates/versions/graphics/periods/criteria/methods/reports/premiership styles/public prefs | 2–3,7–8,10 | ATx-org-config, AT-21 |
| M-§1.j | No RMCC specifics hardcoded into reusable architecture | all | ATx-no-hardcode (code review + seed is on-demand) |
| M-P1/P4/P9/P10 | Merged/amalgamated & predecessor orgs: awards stay bound to the awarding org; merged club's cabinet can include predecessor history; explicit continuation after merger | 2 (predecessor inclusion ✅), later (continuation link) | ATx-merger (`test_merged_club_shows_predecessor_awards_without_reassigning`) |
| M-§2.a | Player Trophy Cabinet on Player Profile + Reports | 6 | AT-17, AT-18 |
| M-§2.b | Person Trophy Cabinet (admins/volunteers/Life Members/non-playing) | 6 | AT-6 |
| M-§2.c | Organisation Trophy Cabinet prominent on Records & Achievements | 2 | AT-1, ATx-cabinet-render |
| M-§2.d | Display current/historical/retired/renamed org awards | 2 | ATx-cabinet-states |
| M-§2.e | Clickable trophy → honour boards/recipients/historical names/stats/stories/bios/photos/versions/evidence/linked profiles | 2 (board/recipients/names/versions), 6 (profiles), 9 (stories/bios/photos) | AT-2, ATx-trophy-detail |
| M-§2.f | Viewing modes: Trophy Cabinet / Honour Board / Season / Player / Historical Timeline / Most Decorated | 2 (cabinet/board), 9 (remaining) | ATx-view-modes |
| M-§2.g | Premiership Cabinet (cups/shields/pennants/flags/banners/medals); multiple items without inflating totals | 8 | ATx-premiership-items, ATx-no-total-inflation |
| M-§2.h | Virtual Trophy Room (does not replace Records-page cabinet) | 9 | ATx-vtr-separate |
| M-§3 | Admin award entry from Records (Add/Calculate/Historical/Manage/Import/Edit); winners from trophy profiles; no report required; multi-award/season; individual/joint/team/non-playing; all date precisions | 2 (Add/Manage), 4 (Historical/Import), 7 (Calculate) | AT-1,3,4,5,12,13,14 |
| M-§4 | Audit People Mgmt recognition/leadership; preserve Daniel Taylor 2015; integrate without re-entry; appointments ≠ awards; Service & Leadership section; inspect DB before migrate/link | 1 (audit ✅), 5 (integrate) | AT-8, AT-9 |
| M-§5 | Single canonical presentation record feeds all displays; no competing DB; preserve provenance/audit | 2 (core), 5–6,8–10 (each consumer) | AT-17,18,19, ATx-single-record |
| M-§6 | Custom Report Builder reusable, awards-independent; saved reports suggest winners; historical versions/nested filters/ranking/tie-breakers/points/voting/hybrid; candidates ≠ official | 7 | ATx-builder, ATx-candidates-not-official |
| M-§7 | Phase 1 audit & architecture items 1–22; preserve stack + FORCE RLS; no overwrite of verified data | 1 ✅ | this document + plan |
| M-§8 | Store both specs + plan + traceability in docs; maintain as authoritative | 1 ✅ | files present in `docs/specifications` & `docs/plans` |
| M-§9 | Progress report after every phase/stage (full checklist) | all | per-phase report |
| M-§10 | No installer rebuild / release / live deploy / auto-publish without approval | all | ATx-release-guard (none performed) |

## Administrative Award Entry Specification

| ID | Requirement | Phase | Acceptance test |
|---|---|---|---|
| A-§1 | Add/edit/correct/manage recipients directly from Records; prominent admin-only actions integrated with the Org Trophy Cabinet | 2 (Add/Manage/Edit), 4 (Historical/Import), 7 (Calculate) | AT-1, AT-20 |
| A-§2 | Manual entry of all non-statistical award types; no report required; manual statistical winners allowed; identify determination method | 2 | AT-3,4,5, ATx-method-labelled |
| A-§3 | Add Award Winner guided form (full field list); only relevant fields; all date precisions; no forced cricket season | 2 | AT-3, AT-12, ATx-form-fields |
| A-§4 | Recipient types incl. non-playing/teams/joint/orgs; searchable selection; create Person Profile inline; no duplicate identities; non-playing need no player record | 2 (select/joint/team), 2 (inline create) | AT-6, AT-7, AT-13 |
| A-§5 | Audit People Mgmt (affiliations/numbers/leadership/recognition/memberships/service/identities); preserve Daniel Taylor; integrate w/o re-entry; 12-step link workflow; no auto-assign unknowns; no auto-verify | 1 (audit ✅), 5 (link tool) | AT-8, ATx-link-preview, ATx-no-auto-verify |
| A-§6 | Leadership ≠ awards; Service & Leadership Recognition section; graphical service recognition without inflating award totals | 5–6 | AT-9 |
| A-§7 | Auto-select applicable historical version/name/period/design on entry; show alternatives + photos; allow override; uncertain → require review | 2 (version/name), 3 (design/alternatives/override) | AT-10, AT-11, ATx-uncertain-review |
| A-§8 | Spreadsheet-style Historical Award Entry from Records; multi-year/season/recipient; joint/unknown/not-presented/disputed; evidence; bulk verify; import previews; duplicate detection | 4 | AT-14, AT-15 |
| A-§9 | Trophy click → admin actions (Add/Edit/Correct/Joint/Unknown/Not-presented/Evidence/History/Design/Story/Honour Board); public/read-only see no edit controls | 2 (core actions + gating), 3 (design), 9 (story) | AT-2, AT-20 |
| A-§10 | Single canonical record auto-updates all displays; prepare approved for publishing; no auto-publish; no duplicate records; edit via People or Records hits same record | 2 (core), 5–6,8–10 (consumers), 10 (publish prep) | AT-17, ATx-single-record, ATx-no-autopublish |
| A-§11 | Edit/correct all fields; withdraw; preserve previous values + audit; confirm consequential; reversible | 2 (edit/withdraw + audit), expanded 4 | AT-16, ATx-audit-history |
| A-§12 | Backend-enforced, separately configurable permissions (9 keys); FORCE RLS + workspace + org isolation; not button-hiding alone | 2 (keys + enforcement) | AT-20, AT-21, ATx-perm-backend |
| A-§13 | 22 acceptance scenarios | per mapping above | AT-1 … AT-22 |
| A-§14 | Incorporate into initial implementation; do not defer admin entry; update phases/DB/UI/reports/tests; no installer/release/deploy without approval; provide screenshots | 2 (admin entry in first slice), all (docs updated) | per-phase report + screenshots |

## Acceptance test scenarios (Admin §13)

| AT | Scenario | Phase it first passes |
|---|---|---|
| AT-1 | Admin adds a non-statistical award from Records & Achievements | 2 |
| AT-2 | Admin adds a winner directly from a trophy profile | 2 |
| AT-3 | Manual entry of a Life Membership award | 2 |
| AT-4 | Manual entry of a service award | 2 |
| AT-5 | Manual entry of a committee-selected award | 2 |
| AT-6 | Recognition of a non-playing contributor | 2 |
| AT-7 | Create a new Person Profile during award entry | 2 |
| AT-8 | Existing People Mgmt recognition integrated without duplicate entry | 5 |
| AT-9 | Existing leadership records preserved, not counted as awards | 5 |
| AT-10 | Correct historical award name assignment | 2 |
| AT-11 | Correct historical trophy design assignment | 3 |
| AT-12 | Year-only award dates | 2 |
| AT-13 | Joint award recipients | 2 |
| AT-14 | Bulk historical honour board entry | 4 |
| AT-15 | Duplicate detection | 4 |
| AT-16 | Correction of an existing award recipient | 2 |
| AT-17 | Auto-sync between Player and Organisation Trophy Cabinets | 6 |
| AT-18 | Correct Player Profile Report integration | 6 |
| AT-19 | Correct Organisation Awards Report integration | 6 |
| AT-20 | Prevention of unauthorised award editing | 2 |
| AT-21 | Cross-organisation isolation | 2 |
| AT-22 | Exclusion of confidential/unapproved records from public exports | 10 |

Use fictional test records for new awards/recipients; preserve genuine recognition records (Admin §13).
