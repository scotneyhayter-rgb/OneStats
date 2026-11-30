"""Awards Centre & Trophy Cabinet API (Phase 2). Workspace-scoped, FORCE RLS, backend-enforced
permissions (Admin §12). Reads use ``award.view``; each mutation is gated by its own permission —
never by hiding buttons alone.

The canonical ``award_presentation`` created here is the single record every display reads (Master §5).
"""
from __future__ import annotations

from datetime import date
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from onestats.api.deps import RequestContext, SettingsDep, require_permission
from onestats.db.session import get_engine
from onestats.db.workspace import workspace_transaction
from onestats.domain.awards import (
    cabinet,
    candidates,
    definitions,
    design_periods,
    designs,
    heritage,
    historical,
    integration,
    premierships_cab,
    presentations,
    publish,
)
from onestats.domain.media import assets as media_assets
from onestats.domain.media import providers as media_providers

router = APIRouter(prefix="/workspaces/{workspace_id}/awards", tags=["awards"])

ViewCtx = Annotated[RequestContext, Depends(require_permission("award.view"))]
DefineCtx = Annotated[RequestContext, Depends(require_permission("award.define"))]
RecordCtx = Annotated[RequestContext, Depends(require_permission("award.record"))]
EditCtx = Annotated[RequestContext, Depends(require_permission("award.edit"))]
VerifyCtx = Annotated[RequestContext, Depends(require_permission("award.verify"))]
ApproveCtx = Annotated[RequestContext, Depends(require_permission("award.approve"))]
DesignCtx = Annotated[RequestContext, Depends(require_permission("trophy.design.manage"))]
HeritageCtx = Annotated[RequestContext, Depends(require_permission("heritage.manage"))]

_NOT_FOUND = {"definition_not_found", "presentation_not_found", "recognition_not_found",
              "honour_not_found", "premiership_not_found", "version_not_found"}


def _engine(settings):
    eng = get_engine(settings)
    if eng is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Database not configured")
    return eng


def _err(exc: ValueError) -> HTTPException:
    code = status.HTTP_404_NOT_FOUND if str(exc) in _NOT_FOUND else status.HTTP_400_BAD_REQUEST
    return HTTPException(code, str(exc))


# --------------------------------------------------------------------------- schemas

class Recipient(BaseModel):
    person_id: UUID | None = None
    team_id: UUID | None = None
    organisation_id: UUID | None = None
    recipient_type: str = "player"
    role: str = Field(default="recipient", pattern="^(recipient|joint_recipient)$")
    sort_order: int | None = None


class DefinitionCreate(BaseModel):
    organisation_id: UUID
    official_name: str
    award_kind: str = Field(default="non_statistical",
                            pattern="^(statistical|non_statistical|hybrid|service)$")
    code: str | None = None
    statistical_classification: str | None = None
    commenced_season: str | None = None
    commenced_date: date | None = None
    commenced_precision: str | None = Field(default=None, pattern="^(exact|season|year|approx|unknown)$")
    notes: str | None = None
    # era meta carried onto the first version
    sponsor: str | None = None
    determination_method: str | None = None
    qualification_criteria: str | None = None
    applicable_grade_scope: str | None = None
    effective_from_season: str | None = None
    effective_to_season: str | None = None
    saved_report_id: UUID | None = None


class DefinitionUpdate(BaseModel):
    award_kind: str | None = Field(default=None, pattern="^(statistical|non_statistical|hybrid|service)$")
    status: str | None = Field(default=None, pattern="^(proposed|active|retired)$")
    statistical_classification: str | None = None
    commenced_season: str | None = None
    commenced_date: date | None = None
    notes: str | None = None


class VersionCreate(BaseModel):
    official_name: str
    short_name: str | None = None
    sponsor: str | None = None
    determination_method: str | None = None
    qualification_criteria: str | None = None
    applicable_grade_scope: str | None = None
    effective_from_season: str | None = None
    effective_from_date: date | None = None
    effective_to_season: str | None = None
    effective_to_date: date | None = None
    precision: str | None = Field(default=None, pattern="^(exact|season|year|approx|unknown)$")
    saved_report_id: UUID | None = None
    change_type: str | None = None
    change_reason: str | None = None
    supersede_current: bool = True


class VersionCorrect(BaseModel):
    official_name: str | None = None
    short_name: str | None = None
    sponsor: str | None = None
    determination_method: str | None = None
    qualification_criteria: str | None = None
    applicable_grade_scope: str | None = None
    effective_from_season: str | None = None
    effective_to_season: str | None = None
    saved_report_id: UUID | None = None
    change_reason: str | None = None


class RetireBody(BaseModel):
    retired_season: str | None = None
    retired_date: date | None = None


class PresentationCreate(BaseModel):
    organisation_id: UUID
    award_definition_id: UUID
    award_version_id: UUID | None = None
    recipients: list[Recipient] = Field(default_factory=list)
    competition_id: UUID | None = None
    grade_id: UUID | None = None
    season_id: UUID | None = None
    season_label: str | None = None
    presentation_year: int | None = None
    presentation_date: date | None = None
    date_precision: str = Field(default="unknown", pattern="^(exact|season|year|approx|unknown)$")
    determination_method: str = Field(
        default="other", pattern="^(statistical|committee|voting|points|hybrid|historical_record|other)$")
    reason: str | None = None
    citation: str | None = None
    statistical_achievement: str | None = None
    saved_report_id: UUID | None = None
    physical_trophy_id: UUID | None = None
    presentation_status: str = Field(
        default="presented", pattern="^(presented|not_presented|unknown_recipient|disputed)$")
    verification_status: str = Field(
        default="unverified", pattern="^(unverified|supported|verified|disputed|corrected)$")
    public_visible: bool = False
    origin_recognition_id: UUID | None = None
    origin_honour_id: UUID | None = None
    notes: str | None = None


class PresentationUpdate(BaseModel):
    award_version_id: UUID | None = None
    recipients: list[Recipient] | None = None
    competition_id: UUID | None = None
    grade_id: UUID | None = None
    season_id: UUID | None = None
    season_label: str | None = None
    presentation_year: int | None = None
    presentation_date: date | None = None
    date_precision: str | None = Field(default=None, pattern="^(exact|season|year|approx|unknown)$")
    determination_method: str | None = Field(
        default=None, pattern="^(statistical|committee|voting|points|hybrid|historical_record|other)$")
    reason: str | None = None
    citation: str | None = None
    statistical_achievement: str | None = None
    physical_trophy_id: UUID | None = None
    presentation_status: str | None = Field(
        default=None, pattern="^(presented|not_presented|unknown_recipient|disputed)$")
    verification_status: str | None = Field(
        default=None, pattern="^(unverified|supported|verified|disputed|corrected)$")
    public_visible: bool | None = None
    notes: str | None = None
    correction_reason: str | None = None


class PeriodCreate(BaseModel):
    organisation_id: UUID
    name: str
    start_year: int | None = None
    end_year: int | None = None


class SeedPeriodsBody(BaseModel):
    organisation_id: UUID
    force: bool = False


class SeedLibraryBody(BaseModel):
    force: bool = False


class HeritageStoryBody(BaseModel):
    brief_story: str | None = None
    extended_story: str | None = None
    reason_established: str | None = None
    significance: str | None = None
    commemorated_person_id: UUID | None = None
    relationship_type: str | None = None
    first_presentation_season: str | None = None
    research_notes: str | None = None
    sources: str | None = None
    verification_status: str | None = Field(default=None,
                                            pattern="^(unverified|supported|verified|disputed|corrected)$")
    public_visible: bool | None = None


class PremiershipItemBody(BaseModel):
    item_type: str = Field(pattern="^(cup|shield|pennant|flag|banner|medal|plaque|other)$")
    label: str | None = None
    is_primary: bool = False
    trophy_graphic_asset_id: UUID | None = None
    media_asset_id: UUID | None = None
    sort_order: int = 0


class AssignDesignBody(BaseModel):
    award_definition_id: UUID
    trophy_graphic_asset_id: UUID
    design_period_id: UUID | None = None


class HistoricalRow(BaseModel):
    award_definition_id: UUID
    award_version_id: UUID | None = None
    person_id: UUID | None = None
    person_name: str | None = None
    recipient_type: str = "player"
    presentation_year: int | None = None
    season_label: str | None = None
    date_precision: str | None = None
    determination_method: str = "historical_record"
    presentation_status: str = Field(default="presented",
                                     pattern="^(presented|not_presented|unknown_recipient|disputed)$")
    citation: str | None = None


class HistoricalPreviewBody(BaseModel):
    rows: list[HistoricalRow]


class HistoricalCommitBody(BaseModel):
    organisation_id: UUID
    rows: list[HistoricalRow]
    skip_duplicates: bool = True


class BulkVerifyBody(BaseModel):
    presentation_ids: list[UUID]
    verification_status: str = Field(pattern="^(unverified|supported|verified|disputed|corrected)$")


class CalculateCandidatesBody(BaseModel):
    saved_report_id: UUID | None = None
    season_label: str | None = None
    presentation_year: int | None = None
    top: int = 3
    extra_filters: dict[str, Any] | None = None


class ConfirmCandidateBody(BaseModel):
    person_id: UUID
    saved_report_id: UUID | None = None
    award_version_id: UUID | None = None
    season_label: str | None = None
    presentation_year: int | None = None
    statistical_achievement: str | None = None
    citation: str | None = None
    verification_status: str = Field(default="unverified",
                                     pattern="^(unverified|supported|disputed|corrected)$")


class CalculateAllSeasonsBody(BaseModel):
    saved_report_id: UUID | None = None
    top: int = 3


class BatchSelection(BaseModel):
    season_label: str
    person_id: UUID
    presentation_year: int | None = None
    award_version_id: UUID | None = None
    citation: str | None = None


class ConfirmCandidatesBatchBody(BaseModel):
    selections: list[BatchSelection]
    saved_report_id: UUID | None = None
    skip_recorded: bool = True


class LinkRecognitionBody(BaseModel):
    award_definition_id: UUID
    award_version_id: UUID | None = None
    organisation_id: UUID | None = None
    verification_status: str = Field(default="supported",
                                     pattern="^(unverified|supported|disputed|corrected)$")


def _recipients(items: list[Recipient]) -> list[dict[str, Any]]:
    return [r.model_dump(exclude_none=True) for r in items]


# --------------------------------------------------------------------------- reads

@router.get("/cabinet")
def organisation_cabinet(workspace_id: UUID, organisation_id: UUID, settings: SettingsDep, ctx: ViewCtx,
                         include_retired: bool = True,
                         include_predecessors: bool = False) -> list[dict[str, Any]]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        return cabinet.organisation_cabinet(conn, workspace_id, organisation_id,
                                            include_retired=include_retired,
                                            include_predecessors=include_predecessors)


@router.get("/definitions")
def list_definitions(workspace_id: UUID, settings: SettingsDep, ctx: ViewCtx,
                     organisation_id: UUID | None = None, include_retired: bool = True) -> list[dict[str, Any]]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        return definitions.list_definitions(conn, workspace_id, organisation_id=organisation_id,
                                            include_retired=include_retired)


@router.get("/definitions/{definition_id}")
def get_definition(workspace_id: UUID, definition_id: UUID, settings: SettingsDep, ctx: ViewCtx) -> dict[str, Any]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        d = cabinet.trophy_detail(conn, workspace_id, definition_id)
    if d is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "definition_not_found")
    return d


def _serve_asset(settings, workspace_id: UUID, asset: dict[str, Any]):
    """Stream a media asset's original bytes, handling the internal and S3 providers (mirrors the Media
    Archive's own serving so viewers never need the media.manage permission for a public trophy photo)."""
    locator = asset.get("storage_locator")
    sp = asset.get("storage_provider")
    if not locator:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no_photo")
    if sp == "internal":
        path = media_providers.internal_provider().path(settings, workspace_id, locator)
        if path is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "no_photo")
        return FileResponse(str(path))
    if sp == "s3":
        try:
            raw = media_providers.get_provider("s3").get(settings, workspace_id, locator)
        except media_providers.ProviderUnavailable as exc:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "storage_unavailable") from exc
        except media_providers.MediaStorageError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "no_photo") from exc
        return Response(content=raw, media_type=asset.get("content_type") or "image/png")
    raise HTTPException(status.HTTP_409_CONFLICT, "unsupported_provider")


@router.post("/definitions/{definition_id}/photo", status_code=status.HTTP_201_CREATED)
async def upload_trophy_photo(workspace_id: UUID, definition_id: UUID, settings: SettingsDep,
                              ctx: DesignCtx, file: UploadFile) -> dict[str, Any]:
    """Upload a real photograph of the award/trophy. Stored via the media system and shown in the Trophy
    Cabinet in place of the SVG placeholder (Master §6.8 — real photographs over placeholders)."""
    raw = await file.read()
    if not raw:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "empty_file")
    if not (file.content_type or "").lower().startswith("image/"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "not_an_image")
    if len(raw) > settings.max_media_bytes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "file_too_large")
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        try:
            asset = media_assets.create_internal_asset(
                conn, settings, workspace_id, str(ctx.user["id"]), raw=raw,
                content_type=file.content_type or "image/png",
                original_filename=file.filename, kind="trophy_photo")
            definitions.set_photo(conn, workspace_id, str(ctx.user["id"]), definition_id, asset["id"])
        except ValueError as exc:
            raise _err(exc) from exc
    return {"ok": True, "has_photo": True, "media_asset_id": str(asset["id"])}


@router.delete("/definitions/{definition_id}/photo")
def clear_trophy_photo(workspace_id: UUID, definition_id: UUID, settings: SettingsDep,
                       ctx: DesignCtx) -> dict[str, Any]:
    """Remove the award's photograph (revert to the placeholder). The media asset is left intact."""
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        try:
            definitions.clear_photo(conn, workspace_id, str(ctx.user["id"]), definition_id)
        except ValueError as exc:
            raise _err(exc) from exc
    return {"ok": True, "has_photo": False}


@router.get("/definitions/{definition_id}/photo")
def get_trophy_photo(workspace_id: UUID, definition_id: UUID, settings: SettingsDep, ctx: ViewCtx):
    """Serve the award's photograph to any viewer with ``award.view`` so the cabinet can render it.
    404 when no photo is set."""
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        d = definitions.get_definition(conn, definition_id)
        if d is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "definition_not_found")
        aid = d.get("photo_media_asset_id")
        if not aid:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "no_photo")
        asset = media_assets.get_asset(conn, UUID(aid))
    if asset is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no_photo")
    return _serve_asset(settings, workspace_id, asset)


@router.get("/definitions/{definition_id}/applicable-version")
def applicable_version(workspace_id: UUID, definition_id: UUID, settings: SettingsDep, ctx: ViewCtx,
                       year: int | None = None, season: str | None = None) -> dict[str, Any]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        return definitions.applicable_version(conn, definition_id, year=year, season=season)


@router.get("/person/{person_id}/cabinet")
def person_cabinet(workspace_id: UUID, person_id: UUID, settings: SettingsDep, ctx: ViewCtx) -> dict[str, Any]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        return cabinet.person_cabinet(conn, workspace_id, person_id)


@router.get("/person/{person_id}/awards-named-for")
def awards_named_for(workspace_id: UUID, person_id: UUID, settings: SettingsDep,
                     ctx: ViewCtx) -> list[dict[str, Any]]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        return heritage.awards_named_for(conn, workspace_id, person_id)


@router.get("/view")
def org_view(workspace_id: UUID, organisation_id: UUID, settings: SettingsDep, ctx: ViewCtx,
             mode: str = "most_decorated", include_predecessors: bool = False, top: int = 20) -> dict[str, Any]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        try:
            return cabinet.org_view(conn, workspace_id, organisation_id, mode=mode,
                                    include_predecessors=include_predecessors, top=top)
        except ValueError as exc:
            raise _err(exc) from exc


@router.get("/definitions/{definition_id}/story")
def get_story(workspace_id: UUID, definition_id: UUID, settings: SettingsDep,
              ctx: ViewCtx) -> dict[str, Any] | None:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        return heritage.get_story(conn, workspace_id, definition_id)


@router.put("/definitions/{definition_id}/story")
def put_story(workspace_id: UUID, definition_id: UUID, body: HeritageStoryBody, settings: SettingsDep,
              ctx: HeritageCtx) -> dict[str, Any]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        try:
            if definitions.get_definition(conn, definition_id) is None:
                raise ValueError("definition_not_found")
            return heritage.upsert_story(conn, workspace_id, str(ctx.user["id"]), definition_id,
                                         **body.model_dump(exclude_none=True))
        except ValueError as exc:
            raise _err(exc) from exc


@router.get("/presentations")
def list_presentations(workspace_id: UUID, settings: SettingsDep, ctx: ViewCtx,
                       definition_id: UUID | None = None, person_id: UUID | None = None) -> list[dict[str, Any]]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        if person_id:
            return presentations.list_for_person(conn, workspace_id, person_id)
        if definition_id:
            return presentations.list_for_definition(conn, workspace_id, definition_id)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "definition_id or person_id required")


@router.get("/design-periods")
def list_design_periods(workspace_id: UUID, organisation_id: UUID, settings: SettingsDep,
                        ctx: ViewCtx) -> list[dict[str, Any]]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        return design_periods.list_periods(conn, workspace_id, organisation_id)


@router.get("/design-assets")
def list_design_assets(workspace_id: UUID, settings: SettingsDep, ctx: ViewCtx,
                       category: str | None = None, organisation_id: UUID | None = None) -> list[dict[str, Any]]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        return designs.list_assets(conn, workspace_id, category=category, organisation_id=organisation_id)


@router.get("/design-coverage")
def design_coverage(workspace_id: UUID, organisation_id: UUID, settings: SettingsDep,
                    ctx: DesignCtx) -> dict[str, Any]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        return designs.coverage_matrix(conn, workspace_id, organisation_id)


@router.post("/design-library/seed")
def seed_design_library(workspace_id: UUID, body: SeedLibraryBody, settings: SettingsDep,
                        ctx: DesignCtx) -> dict[str, Any]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        created = designs.seed_placeholder_library(conn, workspace_id, str(ctx.user["id"]), force=body.force)
    return {"created": created}


@router.post("/design-assignments")
def assign_design(workspace_id: UUID, body: AssignDesignBody, settings: SettingsDep,
                  ctx: DesignCtx) -> dict[str, Any]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        return designs.assign_design(conn, workspace_id, str(ctx.user["id"]),
                                     award_definition_id=body.award_definition_id,
                                     trophy_graphic_asset_id=body.trophy_graphic_asset_id,
                                     design_period_id=body.design_period_id)


@router.post("/design-periods", status_code=status.HTTP_201_CREATED)
def create_design_period(workspace_id: UUID, body: PeriodCreate, settings: SettingsDep,
                         ctx: DesignCtx) -> dict[str, Any]:
    """Add a custom design period (a year range, e.g. 1850–1900) for an organisation."""
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        try:
            return design_periods.create_period(conn, workspace_id, str(ctx.user["id"]), body.organisation_id,
                                                name=body.name, start_year=body.start_year, end_year=body.end_year)
        except ValueError as exc:
            raise _err(exc) from exc


@router.get("/definitions/{definition_id}/period-designs")
def period_designs(workspace_id: UUID, definition_id: UUID, organisation_id: UUID, settings: SettingsDep,
                   ctx: ViewCtx) -> list[dict[str, Any]]:
    """The award's trophy style for each of the organisation's design periods — which era shows which
    graphic. Used by the per-period trophy-style editor and to render the right trophy per winner year."""
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        return designs.period_designs(conn, workspace_id, organisation_id, definition_id)


@router.post("/definitions/{definition_id}/period-image", status_code=status.HTTP_201_CREATED)
async def upload_period_image(workspace_id: UUID, definition_id: UUID, design_period_id: UUID,
                              settings: SettingsDep, ctx: DesignCtx, file: UploadFile) -> dict[str, Any]:
    """Upload a trophy image for ONE design period of the award. Winners whose year falls in that period
    then show this image (Master §5 — a real photograph per era takes precedence over placeholders)."""
    raw = await file.read()
    if not raw:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "empty_file")
    if not (file.content_type or "").lower().startswith("image/"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "not_an_image")
    if len(raw) > settings.max_media_bytes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "file_too_large")
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        d = definitions.get_definition(conn, definition_id)
        if d is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "definition_not_found")
        try:
            media = media_assets.create_internal_asset(
                conn, settings, workspace_id, str(ctx.user["id"]), raw=raw,
                content_type=file.content_type or "image/png",
                original_filename=file.filename, kind="trophy_period_photo")
            asset = designs.create_photo_asset(
                conn, workspace_id, str(ctx.user["id"]), organisation_id=UUID(d["organisation_id"]),
                award_category=d.get("category") or d.get("award_kind") or "custom",
                media_asset_id=media["id"], label=f"{d.get('current_name') or 'Trophy'} photo",
                design_period_id=design_period_id)
            designs.assign_design(conn, workspace_id, str(ctx.user["id"]),
                                  award_definition_id=definition_id,
                                  trophy_graphic_asset_id=UUID(asset["id"]), design_period_id=design_period_id)
        except ValueError as exc:
            raise _err(exc) from exc
    return {"ok": True, "trophy_graphic_asset_id": str(asset["id"])}


@router.delete("/definitions/{definition_id}/period-image")
def clear_period_image(workspace_id: UUID, definition_id: UUID, design_period_id: UUID,
                       settings: SettingsDep, ctx: DesignCtx) -> dict[str, Any]:
    """Remove the award's trophy image for a period (that era reverts to the placeholder)."""
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        designs.remove_assignment(conn, workspace_id, str(ctx.user["id"]), definition_id, design_period_id)
    return {"ok": True}


@router.get("/design-assets/{asset_id}/image")
def get_design_asset_image(workspace_id: UUID, asset_id: UUID, settings: SettingsDep, ctx: ViewCtx):
    """Serve a trophy graphic asset's uploaded image to any viewer with ``award.view``."""
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        a = designs.get_asset(conn, asset_id)
        if a is None or not a.get("media_asset_id"):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "no_image")
        asset = media_assets.get_asset(conn, UUID(a["media_asset_id"]))
    if asset is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no_image")
    return _serve_asset(settings, workspace_id, asset)


@router.get("/public-export")
def public_export(workspace_id: UUID, organisation_id: UUID, settings: SettingsDep,
                  ctx: ViewCtx) -> dict[str, Any]:
    """Prepared public bundle (approved/public records only) for the existing publishing workflow.
    Read-only — nothing is published or deployed here."""
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        return publish.public_export(conn, workspace_id, organisation_id)


@router.get("/premiership-cabinet")
def premiership_cabinet(workspace_id: UUID, organisation_id: UUID, settings: SettingsDep,
                        ctx: ViewCtx) -> dict[str, Any]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        return premierships_cab.organisation_premierships(conn, workspace_id, organisation_id)


@router.get("/premiership-groups")
def premiership_groups(workspace_id: UUID, organisation_id: UUID, settings: SettingsDep,
                       ctx: ViewCtx) -> dict[str, Any]:
    """Premierships grouped by competition + grade (the unique premiership lines), each with its won
    seasons and chosen trophy image."""
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        return premierships_cab.grouped_premierships(conn, workspace_id, organisation_id)


@router.post("/premiership-style", status_code=status.HTTP_201_CREATED)
async def upload_premiership_style(workspace_id: UUID, organisation_id: UUID, settings: SettingsDep,
                                   ctx: DesignCtx, file: UploadFile, competition_id: UUID | None = None,
                                   grade_id: UUID | None = None) -> dict[str, Any]:
    """Upload a trophy image for one (competition, grade) — all its premierships then show it."""
    raw = await file.read()
    if not raw:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "empty_file")
    if not (file.content_type or "").lower().startswith("image/"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "not_an_image")
    if len(raw) > settings.max_media_bytes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "file_too_large")
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        media = media_assets.create_internal_asset(
            conn, settings, workspace_id, str(ctx.user["id"]), raw=raw,
            content_type=file.content_type or "image/png",
            original_filename=file.filename, kind="premiership_photo")
        asset = designs.create_photo_asset(
            conn, workspace_id, str(ctx.user["id"]), organisation_id=organisation_id,
            award_category="premiership", media_asset_id=media["id"], label="Premiership")
        premierships_cab.set_style(conn, workspace_id, str(ctx.user["id"]), organisation_id,
                                   competition_id=competition_id, grade_id=grade_id,
                                   trophy_graphic_asset_id=UUID(asset["id"]))
    return {"ok": True, "trophy_graphic_asset_id": str(asset["id"])}


@router.delete("/premiership-style")
def clear_premiership_style(workspace_id: UUID, organisation_id: UUID, settings: SettingsDep,
                            ctx: DesignCtx, competition_id: UUID | None = None,
                            grade_id: UUID | None = None) -> dict[str, Any]:
    """Remove the trophy image for a (competition, grade) — reverts it to the placeholder."""
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        premierships_cab.clear_style(conn, workspace_id, str(ctx.user["id"]), organisation_id,
                                     competition_id=competition_id, grade_id=grade_id)
    return {"ok": True}


@router.get("/organisations/{organisation_id}/default-trophy")
def get_org_default_trophy(workspace_id: UUID, organisation_id: UUID, settings: SettingsDep,
                           ctx: ViewCtx) -> dict[str, Any]:
    """The organisation's chosen default trophy image ("organisation image"), if any."""
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        a = designs.org_default_asset(conn, workspace_id, organisation_id)
    has_image = bool(a and a.get("asset_kind") == "photograph" and a.get("media_asset_id"))
    return {"has_image": has_image, "asset_id": a["id"] if has_image else None}


@router.post("/organisations/{organisation_id}/default-trophy", status_code=status.HTTP_201_CREATED)
async def upload_org_default_trophy(workspace_id: UUID, organisation_id: UUID, settings: SettingsDep,
                                    ctx: DesignCtx, file: UploadFile) -> dict[str, Any]:
    """Upload the organisation's default trophy image. Any award (or premiership) with no image of its
    own then shows it, ahead of a recommended-category guess or the generic placeholder."""
    raw = await file.read()
    if not raw:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "empty_file")
    if not (file.content_type or "").lower().startswith("image/"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "not_an_image")
    if len(raw) > settings.max_media_bytes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "file_too_large")
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        media = media_assets.create_internal_asset(
            conn, settings, workspace_id, str(ctx.user["id"]), raw=raw,
            content_type=file.content_type or "image/png",
            original_filename=file.filename, kind="org_default_trophy")
        asset = designs.create_photo_asset(
            conn, workspace_id, str(ctx.user["id"]), organisation_id=organisation_id,
            award_category="organisation", media_asset_id=media["id"], label="Organisation trophy image")
        designs.set_org_default(conn, workspace_id, str(ctx.user["id"]), organisation_id,
                                trophy_graphic_asset_id=UUID(asset["id"]))
    return {"ok": True, "has_image": True, "asset_id": str(asset["id"])}


@router.delete("/organisations/{organisation_id}/default-trophy")
def clear_org_default_trophy(workspace_id: UUID, organisation_id: UUID, settings: SettingsDep,
                             ctx: DesignCtx) -> dict[str, Any]:
    """Remove the organisation's default trophy image (awards revert to recommended/placeholder)."""
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        designs.clear_org_default(conn, workspace_id, str(ctx.user["id"]), organisation_id)
    return {"ok": True, "has_image": False}


@router.post("/premierships/{premiership_id}/recognition-items", status_code=status.HTTP_201_CREATED)
def add_premiership_item(workspace_id: UUID, premiership_id: UUID, body: PremiershipItemBody,
                         settings: SettingsDep, ctx: DesignCtx) -> dict[str, Any]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        try:
            return premierships_cab.add_recognition_item(conn, workspace_id, str(ctx.user["id"]),
                                                         premiership_id, **body.model_dump(exclude_none=True))
        except ValueError as exc:
            raise _err(exc) from exc


@router.get("/recognition/linkable")
def linkable_recognition(workspace_id: UUID, settings: SettingsDep, ctx: ViewCtx,
                         organisation_id: UUID | None = None) -> list[dict[str, Any]]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        return integration.list_linkable_recognition(conn, workspace_id, organisation_id=organisation_id)


@router.get("/service-leadership")
def service_leadership(workspace_id: UUID, settings: SettingsDep, ctx: ViewCtx,
                       organisation_id: UUID | None = None, person_id: UUID | None = None) -> list[dict[str, Any]]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        return integration.service_leadership(conn, workspace_id, organisation_id=organisation_id,
                                              person_id=person_id)


# --------------------------------------------------------------------------- writes

@router.post("/definitions", status_code=status.HTTP_201_CREATED)
def create_definition(workspace_id: UUID, body: DefinitionCreate, settings: SettingsDep,
                      ctx: DefineCtx) -> dict[str, Any]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        try:
            return definitions.create_definition(conn, workspace_id, str(ctx.user["id"]),
                                                 **body.model_dump(exclude_none=True))
        except ValueError as exc:
            raise _err(exc) from exc


@router.patch("/definitions/{definition_id}")
def update_definition(workspace_id: UUID, definition_id: UUID, body: DefinitionUpdate,
                      settings: SettingsDep, ctx: DefineCtx) -> dict[str, Any]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        try:
            return definitions.update_definition(conn, workspace_id, str(ctx.user["id"]), definition_id,
                                                 **body.model_dump(exclude_none=True))
        except ValueError as exc:
            raise _err(exc) from exc


@router.post("/definitions/{definition_id}/versions", status_code=status.HTTP_201_CREATED)
def add_version(workspace_id: UUID, definition_id: UUID, body: VersionCreate, settings: SettingsDep,
                ctx: DefineCtx) -> dict[str, Any]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        try:
            if definitions.get_definition(conn, definition_id) is None:
                raise ValueError("definition_not_found")
            return definitions.add_version(conn, workspace_id, str(ctx.user["id"]), definition_id,
                                           **body.model_dump(exclude_none=True))
        except ValueError as exc:
            raise _err(exc) from exc


@router.patch("/versions/{version_id}")
def correct_version(workspace_id: UUID, version_id: UUID, body: VersionCorrect, settings: SettingsDep,
                    ctx: DefineCtx) -> dict[str, Any]:
    """Correct a version in place (spelling fix etc.) — NOT a rename, so no new historical version."""
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        try:
            return definitions.correct_version(conn, workspace_id, str(ctx.user["id"]), version_id,
                                               **body.model_dump(exclude_none=True))
        except ValueError as exc:
            raise _err(exc) from exc


@router.post("/definitions/{definition_id}/retire")
def retire_definition(workspace_id: UUID, definition_id: UUID, body: RetireBody, settings: SettingsDep,
                      ctx: DefineCtx) -> dict[str, Any]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        try:
            return definitions.retire_definition(conn, workspace_id, str(ctx.user["id"]), definition_id,
                                                 **body.model_dump(exclude_none=True))
        except ValueError as exc:
            raise _err(exc) from exc


@router.post("/design-periods/seed")
def seed_design_periods(workspace_id: UUID, body: SeedPeriodsBody, settings: SettingsDep,
                        ctx: DesignCtx) -> list[dict[str, Any]]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        return design_periods.seed_default_periods(conn, workspace_id, str(ctx.user["id"]),
                                                   body.organisation_id, force=body.force)


@router.post("/recognition/{recognition_id}/link", status_code=status.HTTP_201_CREATED)
def link_recognition(workspace_id: UUID, recognition_id: UUID, body: LinkRecognitionBody,
                     settings: SettingsDep, ctx: RecordCtx) -> dict[str, Any]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        try:
            return integration.link_recognition(conn, workspace_id, str(ctx.user["id"]), recognition_id,
                                                **body.model_dump(exclude_none=True))
        except ValueError as exc:
            raise _err(exc) from exc


@router.post("/honours/{honour_id}/link", status_code=status.HTTP_201_CREATED)
def link_honour(workspace_id: UUID, honour_id: UUID, body: LinkRecognitionBody, settings: SettingsDep,
                ctx: RecordCtx) -> dict[str, Any]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        try:
            return integration.link_honour(conn, workspace_id, str(ctx.user["id"]), honour_id,
                                           **body.model_dump(exclude_none=True))
        except ValueError as exc:
            raise _err(exc) from exc


@router.post("/historical/preview")
def historical_preview(workspace_id: UUID, body: HistoricalPreviewBody, settings: SettingsDep,
                       ctx: RecordCtx) -> list[dict[str, Any]]:
    rows = [r.model_dump(exclude_none=True) for r in body.rows]
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        try:
            return historical.preview_bulk(conn, workspace_id, rows=rows)
        except ValueError as exc:
            raise _err(exc) from exc


@router.post("/historical/commit")
def historical_commit(workspace_id: UUID, body: HistoricalCommitBody, settings: SettingsDep,
                      ctx: RecordCtx) -> dict[str, Any]:
    rows = [r.model_dump(exclude_none=True) for r in body.rows]
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        try:
            return historical.commit_bulk(conn, workspace_id, str(ctx.user["id"]),
                                          organisation_id=body.organisation_id, rows=rows,
                                          skip_duplicates=body.skip_duplicates)
        except ValueError as exc:
            raise _err(exc) from exc


@router.get("/definitions/{definition_id}/seasons")
def award_seasons(workspace_id: UUID, definition_id: UUID, settings: SettingsDep,
                  ctx: ViewCtx) -> dict[str, Any]:
    """Season labels selectable for this award's winner calculation (within its effective range)."""
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        try:
            return {"seasons": candidates.award_seasons(conn, workspace_id, definition_id)}
        except ValueError as exc:
            raise _err(exc) from exc


@router.post("/definitions/{definition_id}/calculate-candidates")
def calculate_candidates(workspace_id: UUID, definition_id: UUID, body: CalculateCandidatesBody,
                         settings: SettingsDep, ctx: RecordCtx) -> dict[str, Any]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        try:
            return candidates.calculate_candidates(conn, workspace_id, definition_id,
                                                   **body.model_dump(exclude_none=True))
        except ValueError as exc:
            raise _err(exc) from exc


@router.post("/definitions/{definition_id}/confirm-candidate", status_code=status.HTTP_201_CREATED)
def confirm_candidate(workspace_id: UUID, definition_id: UUID, body: ConfirmCandidateBody,
                      settings: SettingsDep, ctx: ApproveCtx) -> dict[str, Any]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        try:
            return candidates.confirm_candidate(conn, workspace_id, str(ctx.user["id"]), definition_id,
                                                **body.model_dump(exclude_none=True))
        except ValueError as exc:
            raise _err(exc) from exc


@router.post("/definitions/{definition_id}/calculate-all-seasons")
def calculate_all_seasons(workspace_id: UUID, definition_id: UUID, body: CalculateAllSeasonsBody,
                          settings: SettingsDep, ctx: RecordCtx) -> dict[str, Any]:
    """Suggest candidates for every season in the award's effective range at once (read-only)."""
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        try:
            return candidates.calculate_all_seasons(conn, workspace_id, definition_id,
                                                    **body.model_dump(exclude_none=True))
        except ValueError as exc:
            raise _err(exc) from exc


@router.post("/definitions/{definition_id}/confirm-candidates-batch", status_code=status.HTTP_201_CREATED)
def confirm_candidates_batch(workspace_id: UUID, definition_id: UUID, body: ConfirmCandidatesBatchBody,
                             settings: SettingsDep, ctx: ApproveCtx) -> dict[str, Any]:
    """Confirm several seasons' recipients in one call; already-recorded seasons are skipped by default."""
    payload = body.model_dump(exclude_none=True)
    payload["selections"] = [s.model_dump(exclude_none=True) for s in body.selections]
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        try:
            return candidates.confirm_candidates_batch(conn, workspace_id, str(ctx.user["id"]),
                                                       definition_id, **payload)
        except ValueError as exc:
            raise _err(exc) from exc


@router.get("/presentations/{presentation_id}/decision-snapshot")
def decision_snapshot(workspace_id: UUID, presentation_id: UUID, settings: SettingsDep,
                      ctx: ViewCtx) -> dict[str, Any] | None:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        return candidates.get_snapshot(conn, workspace_id, presentation_id)


@router.get("/presentations/{presentation_id}/discrepancy")
def decision_discrepancy(workspace_id: UUID, presentation_id: UUID, settings: SettingsDep,
                         ctx: VerifyCtx) -> dict[str, Any]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        return candidates.check_discrepancy(conn, workspace_id, presentation_id)


@router.post("/presentations/bulk-verify")
def bulk_verify(workspace_id: UUID, body: BulkVerifyBody, settings: SettingsDep,
                ctx: VerifyCtx) -> dict[str, Any]:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        try:
            return historical.bulk_verify(conn, workspace_id, str(ctx.user["id"]),
                                          presentation_ids=body.presentation_ids,
                                          verification_status=body.verification_status)
        except ValueError as exc:
            raise _err(exc) from exc


@router.post("/presentations", status_code=status.HTTP_201_CREATED)
def create_presentation(workspace_id: UUID, body: PresentationCreate, settings: SettingsDep,
                        ctx: RecordCtx) -> dict[str, Any]:
    data = body.model_dump(exclude_none=True)
    recipients = _recipients(body.recipients)
    data.pop("recipients", None)
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        try:
            return presentations.create_presentation(conn, workspace_id, str(ctx.user["id"]),
                                                     recipients=recipients, **data)
        except ValueError as exc:
            raise _err(exc) from exc


@router.patch("/presentations/{presentation_id}")
def update_presentation(workspace_id: UUID, presentation_id: UUID, body: PresentationUpdate,
                        settings: SettingsDep, ctx: EditCtx) -> dict[str, Any]:
    data = body.model_dump(exclude_none=True)
    reason = data.pop("correction_reason", None)
    recipients = _recipients(body.recipients) if body.recipients is not None else None
    data.pop("recipients", None)
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        try:
            return presentations.update_presentation(conn, workspace_id, str(ctx.user["id"]),
                                                     presentation_id, reason=reason,
                                                     recipients=recipients, **data)
        except ValueError as exc:
            raise _err(exc) from exc


@router.delete("/presentations/{presentation_id}", status_code=status.HTTP_204_NO_CONTENT)
def withdraw_presentation(workspace_id: UUID, presentation_id: UUID, settings: SettingsDep,
                          ctx: EditCtx, reason: str | None = None) -> None:
    with workspace_transaction(_engine(settings), workspace_id) as conn:
        try:
            presentations.withdraw_presentation(conn, workspace_id, str(ctx.user["id"]),
                                                presentation_id, reason=reason)
        except ValueError as exc:
            raise _err(exc) from exc
