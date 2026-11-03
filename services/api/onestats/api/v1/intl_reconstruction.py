"""International reconstruction (pre-2005 gap) endpoints — back the Import Management coverage view.

Reads (gap/coverage, backfill state) require ``match.view``; backfill controls (start/pause/resume/
cancel) require ``import.manage``. All figures are genuine (computed from rows / backfill state); an
unknown expected total is reported as null, never zero. Nothing here fetches synchronously — the
background worker crawls; controls only set state. Workspace-scoped (FORCE RLS), audited by the domain.
"""
from __future__ import annotations

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from onestats.api.deps import RequestContext, SettingsDep, require_permission
from onestats.db.session import get_engine
from onestats.db.workspace import workspace_transaction
from onestats.domain.intl import index_builder, match_index
from onestats.domain.intl import reconstruction_backfill as backfill

router = APIRouter(prefix="/workspaces/{workspace_id}/intl-reconstruction", tags=["intl-reconstruction"])

ViewCtx = Annotated[RequestContext, Depends(require_permission("match.view"))]
ManageCtx = Annotated[RequestContext, Depends(require_permission("import.manage"))]

_ACTIONS = ("start", "pause", "resume", "cancel")


def _engine(settings):
    eng = get_engine(settings)
    if eng is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Database not configured")
    return eng


@router.get("/gaps")
def gaps(workspace_id: UUID, settings: SettingsDep, ctx: ViewCtx) -> dict[str, Any]:
    """Per-format coverage/gap summary for the dashboard: indexed, imported, still-missing, and the
    reconciled expected total where one exists (else null — unknown, never zero), plus backfill state."""
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        return {"gaps": index_builder.gap_summary(conn, workspace_id),
                "index": match_index.summary(conn, workspace_id),
                "backfills": backfill.list_all(conn, workspace_id)}


@router.get("/missing")
def missing(workspace_id: UUID, settings: SettingsDep, ctx: ViewCtx,
            format: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
    """The GENUINE still-missing list: indexed matches with no imported scorecard yet."""
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        return index_builder.missing_matches(conn, workspace_id, format=format, limit=min(limit, 1000))


@router.get("/backfills")
def backfills(workspace_id: UUID, settings: SettingsDep, ctx: ViewCtx) -> list[dict[str, Any]]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        return backfill.list_all(conn, workspace_id)


@router.post("/backfills/{fmt}/{action}")
def control_backfill(workspace_id: UUID, fmt: str, action: str, settings: SettingsDep,
                     ctx: ManageCtx, end_year: int = backfill.DEFAULT_END_YEAR) -> dict[str, Any]:
    """Start / pause / resume / cancel the pre-2005 reconstruction backfill for a format. The worker
    performs the actual crawling; this only sets state."""
    if action not in _ACTIONS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown action")
    actor = str(ctx.user["id"])
    try:
        with workspace_transaction(_engine(settings), workspace_id) as conn:
            if action == "start":
                return backfill.start(conn, workspace_id, actor, fmt, end_year=end_year)
            return backfill.set_status(conn, workspace_id, actor, fmt, action)
    except ValueError as exc:
        code = status.HTTP_404_NOT_FOUND if str(exc) in ("invalid_format", "backfill_not_found") \
            else status.HTTP_400_BAD_REQUEST
        raise HTTPException(code, str(exc))
