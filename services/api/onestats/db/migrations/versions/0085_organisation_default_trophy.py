"""Organisation default trophy image (Awards Centre; Master §5/§9).

One organisation-level trophy image used wherever an award (or premiership) has no image of its own —
the "organisation image" an org can select as its house default. It links one organisation to a
``trophy_graphic_asset`` (a real uploaded photograph). ``resolve_design`` falls back to it after an
award's own snapshot / period / explicit assignment but before any recommended-category guess or the
generic placeholder, so award-specific choices always win and only truly image-less awards pick it up.
One image per organisation; uniqueness is enforced in code (delete-then-insert).

The *crest* shown in the Trophy Room is the existing per-organisation ``organisation.logo_ref`` (migration
0059) — this table is only the default-trophy fallback, not the crest.

Additive; workspace-FK + FORCE RLS like every table.

Revision ID: 0085_organisation_default_trophy
Revises: 0084_premiership_style
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0085_organisation_default_trophy"
down_revision = "0084_premiership_style"
branch_labels = None
depends_on = None

_WS = "NULLIF(current_setting('onestats.workspace_id', true), '')::uuid"


def upgrade() -> None:
    op.create_table(
        "organisation_default_trophy",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"),
                  primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("workspace.id", ondelete="CASCADE"), nullable=False),
        sa.Column("organisation_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("organisation.id", ondelete="CASCADE"), nullable=False),
        sa.Column("trophy_graphic_asset_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("trophy_graphic_asset.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by", sa.Text(), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_organisation_default_trophy_org", "organisation_default_trophy",
                    ["workspace_id", "organisation_id"], unique=True)
    op.execute("ALTER TABLE organisation_default_trophy ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE organisation_default_trophy FORCE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY organisation_default_trophy_workspace_isolation ON organisation_default_trophy "
               f"USING (workspace_id = {_WS}) WITH CHECK (workspace_id = {_WS})")


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS organisation_default_trophy_workspace_isolation "
               "ON organisation_default_trophy")
    op.drop_table("organisation_default_trophy")
