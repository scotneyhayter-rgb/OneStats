"""Official award decision snapshots (Awards Centre; Master Part 14).

An immutable record of HOW a calculated award winner was determined: the award version, the linked
report, the season, the candidate results at the time, and the selected recipient. The snapshot is never
updated — so if verified statistics later change, the official winner is NOT silently rewritten; instead
a discrepancy can be surfaced for human review by re-running the report and comparing. One snapshot per
presentation.

Workspace-FK + FORCE RLS.

Revision ID: 0082_award_decision_snapshot
Revises: 0081_award_version_change
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0082_award_decision_snapshot"
down_revision = "0081_award_version_change"
branch_labels = None
depends_on = None

_WS = "NULLIF(current_setting('onestats.workspace_id', true), '')::uuid"


def upgrade() -> None:
    op.create_table(
        "award_decision_snapshot",
        sa.Column("id", postgresql.UUID(as_uuid=True), server_default=sa.text("gen_random_uuid()"),
                  primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("workspace.id", ondelete="CASCADE"), nullable=False),
        sa.Column("award_presentation_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("award_presentation.id", ondelete="CASCADE"), nullable=False),
        sa.Column("award_definition_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("award_definition.id", ondelete="CASCADE"), nullable=False),
        sa.Column("award_version_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("award_version.id", ondelete="SET NULL"), nullable=True),
        sa.Column("saved_report_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("saved_report.id", ondelete="SET NULL"), nullable=True),
        sa.Column("season_label", sa.Text(), nullable=True),
        sa.Column("method", sa.Text(), nullable=True),
        sa.Column("selected_person_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("person.id", ondelete="SET NULL"), nullable=True),
        sa.Column("candidate_results", postgresql.JSONB(), nullable=True),
        sa.Column("created_by", sa.Text(), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("workspace_id", "award_presentation_id", name="uq_award_decision_snapshot"),
    )
    op.create_index("ix_award_decision_snapshot_pres", "award_decision_snapshot", ["award_presentation_id"])
    op.execute("ALTER TABLE award_decision_snapshot ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE award_decision_snapshot FORCE ROW LEVEL SECURITY")
    op.execute("CREATE POLICY award_decision_snapshot_workspace_isolation ON award_decision_snapshot "
               f"USING (workspace_id = {_WS}) WITH CHECK (workspace_id = {_WS})")


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS award_decision_snapshot_workspace_isolation ON award_decision_snapshot")
    op.drop_table("award_decision_snapshot")
