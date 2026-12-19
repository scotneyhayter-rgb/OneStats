"""Premiership recognition items (Awards Centre Phase 8; Master Part 12).

A premiership may be recognised by several physical items — a cup AND a pennant AND medals — without
inflating the premiership count. ``premiership_recognition_item`` hangs those items off the EXISTING
``premiership`` record (migration 0023); the premiership itself is unchanged, so counting distinct
premierships is unaffected (Master §9/§12: "multiple recognition items don't inflate the premiership
count"). Each item may carry a trophy graphic or an actual photograph, with one marked primary.

Workspace-FK + FORCE RLS. Writes governed by ``trophy.design.manage``.

Revision ID: 0079_premiership_recognition
Revises: 0078_trophy_graphics
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0079_premiership_recognition"
down_revision = "0078_trophy_graphics"
branch_labels = None
depends_on = None

_WS = "NULLIF(current_setting('onestats.workspace_id', true), '')::uuid"


def upgrade() -> None:
    op.create_table(
        "premiership_recognition_item",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"),
                  primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("workspace.id", ondelete="CASCADE"), nullable=False),
        sa.Column("premiership_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("premiership.id", ondelete="CASCADE"), nullable=False),
        sa.Column("item_type", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=True),
        sa.Column("trophy_graphic_asset_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("trophy_graphic_asset.id", ondelete="SET NULL"), nullable=True),
        sa.Column("media_asset_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("media_asset.id", ondelete="SET NULL"), nullable=True),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_by", sa.Text(), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint(
            "item_type IN ('cup','shield','pennant','flag','banner','medal','plaque','other')",
            name="premiership_recognition_item_type"),
    )
    op.create_index("ix_premiership_recognition_item_prem", "premiership_recognition_item",
                    ["premiership_id"])
    op.execute("ALTER TABLE premiership_recognition_item ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE premiership_recognition_item FORCE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY premiership_recognition_item_workspace_isolation "
               f"ON premiership_recognition_item USING (workspace_id = {_WS}) "
               f"WITH CHECK (workspace_id = {_WS})")


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS premiership_recognition_item_workspace_isolation "
               "ON premiership_recognition_item")
    op.drop_table("premiership_recognition_item")
