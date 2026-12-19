"""Public export preparation (Awards Centre Phase 10; Master Part 20).

Builds the PUBLIC-SAFE awards bundle for an organisation — what the EXISTING website-publishing workflow
would publish. It is strictly a read: it performs no deploy and publishes nothing (Master Part 10/26 —
auto-publish is prohibited). Only explicitly public records are included and only non-confidential fields
are emitted (AT-22): presentations must have ``public_visible = true``; heritage stories must be
``public_visible``; administrative notes, research notes, sources, evidence and private custody details
are never included. Recipients are emitted by public display name only.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy.engine import Connection

from onestats.domain.awards import definitions, heritage, premierships_cab, presentations


def public_export(conn: Connection, workspace_id: UUID, organisation_id: UUID) -> dict[str, Any]:
    trophies: list[dict[str, Any]] = []
    for d in definitions.list_definitions(conn, workspace_id, organisation_id=organisation_id):
        did = UUID(d["id"])
        board = [p for p in presentations.list_for_definition(conn, workspace_id, did)
                 if p.get("public_visible")]
        story = heritage.get_story(conn, workspace_id, did)
        public_story = None
        if story and story.get("public_visible"):
            public_story = {"brief_story": story.get("brief_story"),
                            "extended_story": story.get("extended_story"),
                            "commemorated_person": story.get("commemorated_person"),
                            "relationship_type": story.get("relationship_type")}
        if not board and not public_story:
            continue   # nothing approved for public display on this award
        trophies.append({
            "current_name": d["current_name"],
            "historical_names": [v["official_name"] for v in d["versions"]],
            "category": d.get("category"),
            "status": d["status"],
            "heritage": public_story,
            "honour_board": [{
                "presentation_year": p.get("presentation_year"),
                "season_label": p.get("season_label"),
                "award_name": p.get("version_name"),            # historically correct name
                "recipients": [r.get("name") for r in p.get("recipients", [])],
                "citation": p.get("citation"),
                "verification_status": p.get("verification_status"),
            } for p in board],
        })
    # Premierships are public by nature and carry no confidential fields.
    prem = premierships_cab.organisation_premierships(conn, workspace_id, organisation_id)
    return {
        "organisation_id": str(organisation_id),
        "generated_for": "public_website_publishing_workflow",
        "auto_published": False,          # never; this is a prepared bundle only
        "trophies": trophies,
        "trophy_count": len(trophies),
        "premierships": prem["premierships"],
        "premiership_count": prem["premiership_count"],
        "note": "Approved public records only (public_visible). No private notes, research, sources or "
                "unapproved records are included. Publishing is a separate, manually-approved step.",
    }
