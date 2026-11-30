"""Premiership trophy style per competition + grade (Awards Centre; Master §9/§12).

An organisation's premierships are unique to the competition and grade they were played in, so the
trophy image/style is chosen per (competition, grade) rather than per individual premiership — e.g. one
pennant for A Grade, another for B Grade. This links one organisation's (competition, grade) to a
``trophy_graphic_asset`` (a real uploaded image or a placeholder). ``competition_id`` / ``grade_id`` may
be NULL for premierships without one; uniqueness per (org, competition, grade) is enforced in code
(NULLs make a DB unique constraint unreliable).

Additive; workspace-FK + FORCE RLS like every table.

Revision ID: 0084_premiership_style
Revises: 0083_award_trophy_photo
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0084_premiership_style"
down_revision = "0083_award_trophy_photo"
branch_labels = None
depends_on = None

_WS = "NULLIF(current_setting('onestats.workspace_id', true), '')::uuid"


def upgrade() -> None:
    op.create_table(
        "premiership_style",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"),
                  primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("workspace.id", ondelete="CASCADE"), nullable=False),
        sa.Column("organisation_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("organisation.id", ondelete="CASCADE"), nullable=False),
        sa.Column("competition_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("competition.id", ondelete="CASCADE"), nullable=True),
        sa.Column("grade_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("grade.id", ondelete="CASCADE"), nullable=True),
        sa.Column("trophy_graphic_asset_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("trophy_graphic_asset.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by", sa.Text(), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_premiership_style_org", "premiership_style", ["workspace_id", "organisation_id"])
    op.execute("ALTER TABLE premiership_style ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE premiership_style FORCE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY premiership_style_workspace_isolation ON premiership_style "
               f"USING (workspace_id = {_WS}) WITH CHECK (workspace_id = {_WS})")


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS premiership_style_workspace_isolation ON premiership_style")
    op.drop_table("premiership_style")
