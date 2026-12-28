"""CSW / TasStats scorecard import endpoints.

Upload one CSW-exported match CSV and load it into the workspace as a PRIVATE, ``source_system='csw'``
UNAPPROVED draft (it then goes through the normal verify/approval flow). ``/preview`` parses only and
writes nothing. Both require ``import.manage``. CSW data is licensed for personal, non-distributed use;
it never reaches public output (see :mod:`onestats.domain.csw.guard`). Workspace-scoped (FORCE RLS);
the import is audited by the domain layer.
"""
from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from onestats.api.deps import RequestContext, SettingsDep, require_permission
from onestats.db.session import get_engine
from onestats.db.workspace import workspace_transaction
from onestats.domain.csw import importer as csw_importer
from onestats.domain.csw.parser import CswMatch, parse_csw_scorecard

router = APIRouter(prefix="/workspaces/{workspace_id}/csw", tags=["csw"])

ManageCtx = Annotated[RequestContext, Depends(require_permission("import.manage"))]


class CswImportBody(BaseModel):
    csv_text: str
    source_ref: str | None = None
    notes: str | None = None


def _engine(settings):
    eng = get_engine(settings)
    if eng is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Database not configured")
    return eng


def _summary(match: CswMatch) -> dict[str, Any]:
    """A compact, side-effect-free view of a parsed card (for the preview screen)."""
    return {
        "match_number": match.match_number, "teams": match.teams,
        "class_label": match.class_label, "format_hint": match.format_hint, "season": match.season,
        "venue": match.venue,
        "start_date": match.start_date.isoformat() if match.start_date else None,
        "end_date": match.end_date.isoformat() if match.end_date else None,
        "result": match.result_raw,
        "innings": [{"sequence": i.sequence, "batting_team": i.batting_team,
                     "total_runs": i.total_runs, "total_wickets": i.total_wickets,
                     "declared": i.declared, "batters": len(i.batting), "bowlers": len(i.bowling),
                     "fall_of_wickets": len(i.fall)} for i in match.innings],
        "umpires": match.umpires, "player_of_match": match.player_of_match,
        "warnings": match.warnings,
    }


@router.post("/preview")
def preview(workspace_id: UUID, body: CswImportBody, settings: SettingsDep, ctx: ManageCtx) -> dict[str, Any]:
    """Parse a CSW CSV and return a summary WITHOUT writing anything — lets the user check the parse
    (and the warnings) before importing."""
    return _summary(parse_csw_scorecard(body.csv_text))


@router.post("/import")
def import_scorecard(workspace_id: UUID, body: CswImportBody, settings: SettingsDep,
                     ctx: ManageCtx) -> dict[str, Any]:
    """Parse a CSW CSV and import it as an unapproved ``source_system='csw'`` draft (idempotent on its
    source reference; never overwrites an already-verified match)."""
    match = parse_csw_scorecard(body.csv_text)
    actor = str(ctx.user["id"])
    try:
        with workspace_transaction(_engine(settings), workspace_id) as conn:
            return csw_importer.import_match(conn, workspace_id, actor, match=match,
                                             source_ref=body.source_ref, notes=body.notes)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))
