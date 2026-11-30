# ONESTATS — MANDATORY ADMINISTRATIVE AWARD ENTRY AND EXISTING RECOGNITION INTEGRATION

> **Provenance note (not part of the specification).** This file stores, verbatim, the
> Administrative Award Entry and Existing Recognition Integration specification supplied by the
> user (Scotney) on 2026-11-29. It supplements
> [AWARDS_CENTRE_MASTER_SPEC.md](AWARDS_CENTRE_MASTER_SPEC.md); all previous requirements remain
> in effect. Nothing below this line has been summarised or altered.

---

ONESTATS — MANDATORY ADMINISTRATIVE AWARD ENTRY AND EXISTING RECOGNITION INTEGRATION
This instruction supplements the complete OneStats Trophy Cabinet and Awards Centre Master Specification.
All previous requirements remain in effect.
1. Direct administrative award entry
Authorised administrators must be able to manually add, edit, correct and manage award recipients directly from the existing Records & Achievements page.
Do not require administrators to navigate to individual Player Profiles or People Management records to enter award winners.
Add prominent administrator-only actions:

* Add Award Winner.
* Calculate Award Winners.
* Historical Award Entry.
* Manage Awards.
* Import Award Winners.
* Edit Award History.

These actions must be integrated with the Organisation Trophy Cabinet.
2. Non-statistical awards
Support manual entry of all organisation-configured non-statistical awards, including but not limited to:

* Life Membership.
* Honorary Membership.
* Hall of Fame.
* Best Club Person.
* President's Award.
* Coach's Award.
* Captain's Award.
* Volunteer of the Year.
* Distinguished Service.
* Meritorious Service.
* Outstanding Service.
* Special Recognition.
* Memorial Trophies.
* Perpetual Trophies.
* Committee-selected awards.
* Voting-based awards.
* Other organisation-specific awards.

Do not require a linked statistical report for manually determined awards.
Allow manual entry of statistical award winners where historical records establish the official recipient independently of available statistics.
Clearly identify the determination method.
3. Add Award Winner interface
Create a simple guided form containing:

* Awarding organisation.
* Award selection.
* Applicable historical award version.
* Recipient type.
* Recipient selection.
* Competition, where applicable.
* Grade, where applicable.
* Season, where applicable.
* Presentation year.
* Presentation date.
* Date precision.
* Award determination method.
* Reason for recognition.
* Award citation.
* Relevant statistical achievement, where applicable.
* Supporting historical evidence.
* Supporting photographs.
* Supporting documents.
* Trophy design.
* Verification status.
* Public visibility.
* Administrative notes.

Only display fields relevant to the selected award.
Support exact dates, seasons, calendar years, approximate dates and unknown dates.
Do not force a cricket season for awards that are presented independently of the cricket season.
4. Recipient selection
Allow awards to be presented to:

* Existing players.
* Former players.
* Administrators.
* Volunteers.
* Coaches.
* Umpires.
* Scorers.
* Life Members.
* Honorary Members.
* Other non-playing contributors.
* Teams.
* Joint recipients.
* Other organisations where appropriate.

Use existing verified person identities.
Provide a searchable recipient selection interface.
If the recipient does not exist, allow an authorised administrator to create a Person Profile without leaving the award entry workflow.
Do not create duplicate identities.
Do not require non-playing contributors to have player records.
5. Existing People Management integration
Audit the existing People Management functionality, particularly:

* Club & Team Affiliations.
* Numbers.
* Leadership.
* Recognition.
* Existing Life Membership records.
* Existing Honorary Membership records.
* Existing service records.
* Existing historical identities.

The supplied People Management screenshot demonstrates an existing Life Member recognition record for Daniel Taylor in 2015.
Preserve this existing record.
Integrate existing recognition records with the new Awards Centre and Trophy Cabinet architecture.
Do not require administrators to manually re-enter existing verified recognition records.
Where migration or linking is required:

1. Identify existing recognition records.
2. Identify the relevant organisation.
3. Match the recognition to the appropriate configured award.
4. Identify the recipient.
5. Preserve the recorded date precision.
6. Preserve existing source information.
7. Preserve existing verification status.
8. Identify potential duplicates.
9. Preview proposed mappings.
10. Require authorised confirmation for ambiguous mappings.
11. Create or link the canonical award presentation record.
12. Verify that existing recognition remains accessible.

Do not automatically assign unknown historical information.
Do not automatically mark previously unverified recognition as verified.
6. Leadership versus awards
Preserve the distinction between administrative appointments and official awards.
For example:

* President — administrative appointment.
* Secretary — administrative appointment.
* Treasurer — administrative appointment.
* Life Member — formal membership honour.
* Distinguished Service Award — formal award.

Administrative appointments must not automatically become official trophy wins.
Where an organisation wishes to display leadership and service achievements graphically, provide a separately labelled Service & Leadership Recognition section.
Allow configurable graphical recognition of verified service without inflating official award totals.
7. Automatic historical trophy selection
When entering an award recipient:

* Identify the applicable historical award version.
* Identify the applicable historical official name.
* Identify the applicable historical design period.
* Recommend the organisation's configured trophy design.
* Display suitable alternative designs.
* Display actual trophy photographs where available.
* Allow authorised presentation-specific overrides.

For example, the Batting Average Award and Terry Bond Batting Average Trophy must retain their historically applicable names and graphics.
Where the applicable historical version is uncertain, require review rather than guessing.
8. Historical award entry
Provide a spreadsheet-style historical award entry interface directly accessible from Records & Achievements.
Support:

* One award across multiple years.
* Multiple awards for one season.
* Multiple awards across multiple seasons.
* Multiple recipients.
* Joint recipients.
* Unknown recipients.
* Awards not presented.
* Disputed recipients.
* Historical award versions.
* Historical award names.
* Supporting evidence.
* Bulk verification.
* Import previews.
* Duplicate detection.

Allow administrators to enter an entire historical honour board efficiently.
9. Direct trophy management
When an administrator clicks a trophy within the Organisation Trophy Cabinet, provide authorised actions:

* Add Winner.
* Edit Winner.
* Correct Historical Record.
* Add Joint Winner.
* Record Unknown Recipient.
* Record Award Not Presented.
* Add Supporting Evidence.
* Manage Trophy History.
* Manage Trophy Design.
* Manage Trophy Heritage Story.
* View Complete Honour Board.

Allow an administrator to add a recipient directly from the relevant trophy's profile.
Public visitors and read-only users must not see administrative editing controls.
10. Award record synchronisation
Use a single canonical award presentation record.
A confirmed manually entered award must automatically update all applicable internal displays:

* Player Trophy Cabinet.
* Person Trophy Cabinet.
* Organisation Trophy Cabinet.
* Records & Achievements.
* People Management Recognition.
* Perpetual Trophy Register.
* Historical Honour Boards.
* Annual Award Winners.
* Player Profile Reports.
* Organisation Awards Reports.
* Virtual Trophy Room.

Prepare eligible approved records for the existing public website publishing workflow.
Do not automatically publish changes.
Do not create duplicate award records for separate displays.
Editing an award through People Management or Records & Achievements must update the same underlying record.
11. Editing and correction
Authorised administrators must be able to:

* Correct the recipient.
* Correct the presentation year.
* Correct the season.
* Correct the presentation date.
* Correct the historical award version.
* Correct the trophy design.
* Add supporting evidence.
* Update the award citation.
* Add joint recipients.
* Correct verification status.
* Change publication eligibility.
* Withdraw an incorrect award record.

Preserve previous values and audit history.
Provide confirmation before consequential corrections.
Use reversible correction and withdrawal workflows wherever appropriate.
12. Permissions
Enforce all permissions at the backend.
Support separately configurable permissions for:

* Viewing awards.
* Creating award definitions.
* Recording award recipients.
* Editing award recipients.
* Verifying historical awards.
* Approving official awards.
* Managing trophy designs.
* Managing heritage stories.
* Approving public publication.

Maintain existing FORCE RLS, workspace isolation and organisation isolation.
Do not rely solely on hiding administrative buttons.
13. Acceptance testing
Demonstrate:

1. An administrator adding a non-statistical award from Records & Achievements.
2. An administrator adding a winner directly from a trophy profile.
3. Manual entry of a Life Membership award.
4. Manual entry of a service award.
5. Manual entry of a committee-selected award.
6. Recognition of a non-playing contributor.
7. Creation of a new Person Profile during award entry.
8. Existing People Management recognition integrated without duplicate entry.
9. Existing leadership records preserved without being counted as official awards.
10. Correct historical award name assignment.
11. Correct historical trophy design assignment.
12. Year-only award dates.
13. Joint award recipients.
14. Bulk historical honour board entry.
15. Duplicate detection.
16. Correction of an existing award recipient.
17. Automatic synchronisation between Player and Organisation Trophy Cabinets.
18. Correct Player Profile Report integration.
19. Correct Organisation Awards Report integration.
20. Prevention of unauthorised award editing.
21. Cross-organisation isolation.
22. Exclusion of confidential and unapproved records from public exports.

Use fictional test records for newly created awards and recipients.
Preserve existing genuine recognition records.
14. Implementation requirements
Incorporate these requirements into the initial Awards Centre implementation.
Update the existing implementation phases, database architecture, migration plan, user interface, reporting architecture and acceptance tests.
Do not defer direct administrative award entry to a future enhancement.
Do not rebuild the installer, publish a release or deploy to the live website without separate approval.
Provide implementation progress and screenshots of the actual working administrative award entry interface.
