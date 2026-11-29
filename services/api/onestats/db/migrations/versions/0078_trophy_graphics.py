"""Trophy graphics & design assignment (Awards Centre Phase 3; Master Part 5/6).

``trophy_graphic_asset`` is the graphical design library — representative SVG placeholders, org-approved
representative designs, verified reproductions, or actual photographs (``media_asset``). Each asset
carries an authenticity classification and an ``is_artwork_outstanding`` flag so placeholders are never
passed off as finished professional artwork (Master §6.8). ``award_design_assignment`` records an
organisation's chosen graphic for an award within a design period (explicit, so updating a default never
silently rewrites history). ``award_presentation.trophy_graphic_asset_id`` lets a single presentation
snapshot its own graphic (priority 2 in the §5 assignment order) — a confirmed presentation keeps the
graphic it was given.

Workspace-FK + FORCE RLS like every table. Governed by ``trophy.design.manage`` for writes.

Revision ID: 0078_trophy_graphics
Revises: 0077_award_identity
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0078_trophy_graphics"
down_revision = "0077_award_identity"
branch_labels = None
depends_on = None

_WS = "NULLIF(current_setting('onestats.workspace_id', true), '')::uuid"
_TABLES = ("trophy_graphic_asset", "award_design_assignment")


def _enable_rls(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY {table}_workspace_isolation ON {table} "
               f"USING (workspace_id = {_WS}) WITH CHECK (workspace_id = {_WS})")


def upgrade() -> None:
    op.create_table(
        "trophy_graphic_asset",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"),
                  primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("workspace.id", ondelete="CASCADE"), nullable=False),
        # NULL organisation_id = shared library available to every org in the workspace.
        sa.Column("organisation_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("organisation.id", ondelete="CASCADE"), nullable=True),
        sa.Column("award_category", sa.Text(), nullable=False),
        sa.Column("design_period_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("design_period.id", ondelete="SET NULL"), nullable=True),
        sa.Column("asset_kind", sa.Text(), nullable=False, server_default=sa.text("'placeholder_svg'")),
        sa.Column("shape", sa.Text(), nullable=True),     # cup/shield/pennant/... for the SVG renderer
        sa.Column("material", sa.Text(), nullable=True),  # gold/silver/bronze/timber/... (tint)
        sa.Column("svg_key", sa.Text(), nullable=True),   # renderer key for placeholder/representative art
        sa.Column("media_asset_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("media_asset.id", ondelete="SET NULL"), nullable=True),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("applicable_categories", postgresql.JSONB(), nullable=True),  # reuse across categories
        sa.Column("is_artwork_outstanding", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_by", sa.Text(), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint(
            "asset_kind IN ('placeholder_svg','representative','verified_reproduction','photograph',"
            "'verified_historical')", name="trophy_graphic_asset_kind"),
    )
    op.create_index("ix_trophy_graphic_asset_cat", "trophy_graphic_asset",
                    ["workspace_id", "award_category"])

    op.create_table(
        "award_design_assignment",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"),
                  primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("workspace.id", ondelete="CASCADE"), nullable=False),
        sa.Column("award_definition_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("award_definition.id", ondelete="CASCADE"), nullable=False),
        sa.Column("design_period_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("design_period.id", ondelete="SET NULL"), nullable=True),
        sa.Column("trophy_graphic_asset_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("trophy_graphic_asset.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by", sa.Text(), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("workspace_id", "award_definition_id", "design_period_id",
                            name="uq_award_design_assignment"),
    )
    op.create_index("ix_award_design_assignment_def", "award_design_assignment", ["award_definition_id"])

    # A presentation may snapshot its own chosen graphic (priority 2 in the §5 assignment order).
    op.add_column("award_presentation",
                  sa.Column("trophy_graphic_asset_id", postgresql.UUID(as_uuid=True),
                            sa.ForeignKey("trophy_graphic_asset.id", ondelete="SET NULL"), nullable=True))
    # A free-text design/library category on the award (Master §3 "category", separate from award_kind).
    op.add_column("award_definition", sa.Column("category", sa.Text(), nullable=True))

    for tbl in _TABLES:
        _enable_rls(tbl)


def downgrade() -> None:
    op.drop_column("award_definition", "category")
    op.drop_column("award_presentation", "trophy_graphic_asset_id")
    for tbl in reversed(_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {tbl}_workspace_isolation ON {tbl}")
    for tbl in reversed(_TABLES):
        op.drop_table(tbl)
