# ONESTATS — AWARDS CENTRE & TROPHY CABINET IMPLEMENTATION AUTHORISATION

> **Provenance note (not part of the specification).** This file stores, verbatim, the
> Implementation Authorisation supplied by the user (Scotney) on 2026-11-29. The authorisation
> states that the complete 27-part Trophy Cabinet and Awards Centre Master Specification, together
> with the Administrative Award Entry and Existing Recognition Integration specification
> ([AWARDS_ADMIN_ENTRY_SPEC.md](AWARDS_ADMIN_ENTRY_SPEC.md)), constitute the authoritative
> implementation requirements. If the longer verbatim 27-part source text is supplied later it
> should be added here without abbreviation. Nothing below this line has been summarised or altered.

---

ONESTATS — AWARDS CENTRE & TROPHY CABINET IMPLEMENTATION AUTHORISATION
The complete 27-part Trophy Cabinet and Awards Centre Master Specification, together with the subsequent Administrative Award Entry and Existing Recognition Integration specification, constitutes the authoritative implementation requirements.
Both specifications are mandatory.
Do not substitute the condensed task brief for these specifications.
1. Mandatory architectural principles
The following architectural requirements must be established during Phase 1.
One award, many historical versions
Maintain a permanent underlying award identity independently of:

* Historical award names.
* Historical award versions.
* Physical trophies.
* Graphical trophy designs.
* Historical design periods.
* Qualification criteria.
* Statistical report configurations.
* Individual award presentations.
* Award recipients.
* Commemorated individuals.
* Trophy Heritage Stories.

An award may continue throughout an organisation's history while its name, physical appearance, sponsor and qualification criteria change.
Confirmed RMCC example
Organisation: Rhymney/Moyston Cricket Club.
Original award: Batting Average Award.
Subsequent award: Terry Bond Batting Average Trophy.
Year of name change: 2015.
Determination method: Highest batting average during the Home & Away season, excluding finals.
Both historical award names must remain independently represented within the Trophy Cabinets while retaining a continuous underlying award history.
The original commencement date, exact transition season, qualification requirements, applicable grades, physical trophy history and commemorative story remain unconfirmed.
Do not invent these details.
Historical trophy designs
Provide nine recommended historical design periods:

* Before 1850.
* 1850–1899.
* 1900–1919.
* 1920–1939.
* 1940–1959.
* 1960–1979.
* 1980–1999.
* 2000–2014.
* 2015 onwards.

All historical period names and date boundaries must be configurable by the organisation.
Provide a minimum of four genuinely distinct graphical alternatives per applicable award category per historical period, with six or more preferred.
This requirement applies to all trophy categories, including premiership recognition.
Actual trophy photographs and verified historical designs must take precedence over representative artwork.
Historical graphical assignments must not silently change when organisation defaults are updated.
Organisation-specific configuration
Every organisation must independently determine:

* Which awards it uses.
* Official award names.
* Award commencement and retirement dates.
* Historical name changes.
* Historical award versions.
* Trophy graphics.
* Historical design periods.
* Qualification criteria.
* Award determination methods.
* Custom statistical reports.
* Premiership recognition styles.
* Public display preferences.

Do not hardcode RMCC-specific requirements into the reusable application architecture.
2. Mandatory Trophy Cabinet placements
The initial development programme must include:
Player Trophy Cabinet
Integrated into the existing Player Profile and Player Profile Reports.
Person Trophy Cabinet
Supporting administrators, volunteers, Life Members and non-playing contributors.
Organisation Trophy Cabinet
Integrated prominently into the existing Records & Achievements page.
Display all applicable current, historical, retired and renamed organisation awards.
Each trophy must be clickable and provide access to:

* Complete historical honour boards.
* All recorded recipients.
* Historically correct award names.
* Relevant statistical achievements.
* Trophy Heritage Stories.
* Commemorative biographies.
* Historical photographs.
* Historical trophy versions.
* Supporting historical evidence.
* Linked Player Profiles and Person Profiles.

Provide Trophy Cabinet, Honour Board, Season, Player, Historical Timeline and Most Decorated viewing modes.
Premiership Cabinet
Support organisation-selected, historically appropriate Premiership Cups, Shields, Pennants, Flags, Banners and Medals.
Allow multiple recognition items for a single premiership without inflating premiership totals.
Virtual Trophy Room
Provide the broader digital museum experience.
The Virtual Trophy Room must not replace the Organisation Trophy Cabinet on Records & Achievements.
3. Mandatory administrative award entry
Authorised administrators must be able to manually enter non-statistical award winners directly from Records & Achievements.
Provide:

* Add Award Winner.
* Calculate Award Winners.
* Historical Award Entry.
* Manage Awards.
* Import Award Winners.
* Edit Award History.

Allow administrators to add winners directly from individual trophy profiles.
Support manual awards without requiring a linked statistical report.
Support historical honour board entry across multiple awards and seasons.
Support individual recipients, joint recipients, teams and non-playing contributors.
Support year-only dates, cricket seasons, exact dates, approximate dates and unknown dates.
4. Existing People Management integration
Audit the existing People Management Recognition and Leadership functionality.
The existing Daniel Taylor Life Member recognition from 2015 must be preserved.
Existing recognition records must integrate with the new Awards Centre without unnecessary duplicate entry.
Administrative appointments such as President, Secretary and Treasurer must remain distinct from official award wins.
Where appropriate, display these separately as Service & Leadership Recognition.
Do not automatically convert leadership appointments into trophies.
Inspect the actual database architecture before determining whether existing recognition records should be migrated, linked or exposed through a shared canonical data model.
5. Single source of truth
Award information must be entered once and displayed consistently throughout OneStats.
The same canonical award presentation records must support:

* People Management Recognition.
* Player Trophy Cabinets.
* Person Trophy Cabinets.
* Organisation Trophy Cabinets.
* Records & Achievements.
* Historical Honour Boards.
* Perpetual Trophy Registers.
* Annual Award Winners.
* Player Profile Reports.
* Organisation Reports.
* Virtual Trophy Rooms.
* Approved public website exports.

Do not create competing award databases.
Preserve existing verified information, historical provenance and audit history.
6. Custom Report Builder
The Advanced Custom Statistical Report Builder is a mandatory reusable OneStats core feature.
It must support custom statistical reports independently of awards, while allowing compatible saved reports to determine suggested award winners.
Support historical report versions, configurable qualification criteria, nested filters, ranking, tie-breakers, points systems, voting systems, hybrid awards and historical award candidate calculations.
Calculated historical candidates must not automatically become official historical winners.
7. Phase 1 instructions
Commence with the existing system audit and architecture phase.
Before implementing the first functional slice:

1. Audit existing OneStats functionality.
2. Identify reusable components.
3. Inspect existing award, recognition, leadership and premiership records.
4. Inspect the existing Records & Achievements page.
5. Inspect Player Profiles and Player Profile Reports.
6. Inspect the existing statistical and reporting engines.
7. Define the canonical award identity model.
8. Define historical award versioning.
9. Define physical trophy identities.
10. Define historical design period configuration.
11. Define graphical asset architecture.
12. Define award presentation records.
13. Define existing recognition migration and integration requirements.
14. Define the Custom Report Builder architecture.
15. Define Organisation Trophy Cabinet integration.
16. Define direct administrative award entry.
17. Define public website publishing integration.
18. Define database migrations.
19. Define security and permission requirements.
20. Coordinate with other active development sessions.
21. Produce the complete implementation plan.
22. Produce a requirements traceability matrix mapping every requirement in both specifications to an implementation phase and acceptance test.

Preserve the existing OneStats technology stack and PostgreSQL FORCE RLS architecture.
Do not overwrite existing verified statistics or historical information.
8. Specification management
Store the complete original 27-part master specification and the subsequent Administrative Award Entry specification in the OneStats project documentation.
Suggested filenames:

* docs/specifications/AWARDS_CENTRE_MASTER_SPEC.md
* docs/specifications/AWARDS_ADMIN_ENTRY_SPEC.md
* docs/plans/AWARDS_CENTRE_IMPLEMENTATION_PLAN.md
* docs/plans/AWARDS_CENTRE_REQUIREMENTS_TRACEABILITY.md

Follow existing repository documentation conventions where applicable.
Maintain these documents as the authoritative references throughout development.
Do not replace the original specifications with abbreviated summaries.
Update the implementation plan and requirements traceability matrix as development progresses.
9. Progress reporting
After every phase and significant implementation stage, report:

* Current phase and stage.
* Completed requirements.
* Outstanding requirements.
* Database migrations.
* Tests performed.
* Test results.
* Identified defects.
* Statistical accuracy.
* Historical accuracy.
* Security status.
* Visual quality.
* Outstanding graphical assets.
* Dependencies.
* Next implementation stage.

Proceed systematically through the complete implementation programme.
Only request further decisions where a genuine ambiguity, architectural blocker or user-specific configuration decision exists.
10. Release restrictions
Do not rebuild the Windows installer.
Do not publish a GitHub release.
Do not deploy to the live website.
Do not automatically publish award records.
These actions require separate approval.
Commence Phase 1 using the complete specifications supplied below.
