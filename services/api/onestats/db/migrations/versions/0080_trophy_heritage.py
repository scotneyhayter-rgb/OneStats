"""Trophy Heritage Stories (Awards Centre Phase 9; Master Part 11).

"The Story Behind the Trophy" — an optional narrative per award: why it was established, its significance,
the person it commemorates (linked to an existing ``person`` identity, never a duplicate), relationship
type, and research/verification state. Every field may be unknown; nothing is invented, and
research-derived drafts stay unverified until a human confirms. Commemorating a person does NOT make them
a winner (that distinction lives in award_presentation), so "Awards Named in Their Honour" is a separate,
read-only view.

Workspace-FK + FORCE RLS. Writes governed by ``heritage.manage``.

Revision ID: 0080_trophy_heritage
Revises: 0079_premiership_recognition
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0080_trophy_heritage"
down_revision = "0079_premiership_recognition"
branch_labels = None
depends_on = None

_WS = "NULLIF(current_setting('onestats.workspace_id', true), '')::uuid"


def upgrade() -> None:
    op.create_table(
        "trophy_heritage_story",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"),
                  primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("workspace.id", ondelete="CASCADE"), nullable=False),
        sa.Column("award_definition_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("award_definition.id", ondelete="CASCADE"), nullable=False),
        sa.Column("brief_story", sa.Text(), nullable=True),       # short cabinet caption
        sa.Column("extended_story", sa.Text(), nullable=True),    # full page
        sa.Column("reason_established", sa.Text(), nullable=True),
        sa.Column("significance", sa.Text(), nullable=True),
        sa.Column("commemorated_person_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("person.id", ondelete="SET NULL"), nullable=True),
        sa.Column("relationship_type", sa.Text(), nullable=True),  # in_honour_of / in_memory_of / donated_by / ...
        sa.Column("first_presentation_season", sa.Text(), nullable=True),
        sa.Column("research_notes", sa.Text(), nullable=True),
        sa.Column("sources", sa.Text(), nullable=True),
        sa.Column("verification_status", sa.Text(), nullable=False, server_default=sa.text("'unverified'")),
        sa.Column("public_visible", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_by", sa.Text(), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint(
            "verification_status IN ('unverified','supported','verified','disputed','corrected')",
            name="trophy_heritage_story_verification"),
        sa.UniqueConstraint("workspace_id", "award_definition_id", name="uq_trophy_heritage_story"),
    )
    op.create_index("ix_trophy_heritage_story_person", "trophy_heritage_story", ["commemorated_person_id"])
    op.execute("ALTER TABLE trophy_heritage_story ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE trophy_heritage_story FORCE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY trophy_heritage_story_workspace_isolation ON trophy_heritage_story "
               f"USING (workspace_id = {_WS}) WITH CHECK (workspace_id = {_WS})")


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS trophy_heritage_story_workspace_isolation ON trophy_heritage_story")
    op.drop_table("trophy_heritage_story")
