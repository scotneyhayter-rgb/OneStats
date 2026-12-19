"""International player-ratings per-performance snapshot.

One row per (match, player, discipline) holding a CONTEXT-ADJUSTED performance score (opposition,
pitch, result, era-normalised). A player's rating for any window (career, season, date range, opponent)
is the qualification-gated MEAN of these scores over that window — so windowing is just averaging the
in-range rows, using the same filter machinery as every other report. Rebuilt from the APPROVED ledger
by ``domain.intl.ratings.recompute`` (idempotent; rows replaced), so it only ever reflects verified
matches. Scoping columns (season/grade/competition/team) mirror the ledger so the shared report filters
apply unchanged.

Workspace-scoped with FORCE RLS; additive only.

Revision ID: 0086_intl_rating_performance
Revises: 0085_organisation_default_trophy
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0086_intl_rating_performance"
down_revision = "0085_organisation_default_trophy"
branch_labels = None
depends_on = None

_WS = "NULLIF(current_setting('onestats.workspace_id', true), '')::uuid"


def upgrade() -> None:
    op.create_table(
        "intl_rating_performance",
        sa.Column("id", postgresql.UUID(as_uuid=True),
                  server_default=sa.text("gen_random_uuid()"), primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("workspace.id", ondelete="CASCADE"), nullable=False),
        sa.Column("match_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("match.id", ondelete="CASCADE"), nullable=False),
        sa.Column("person_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("team_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("opposition_team_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("season_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("grade_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("competition_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("format", sa.Text(), nullable=False),               # test | odi | t20i
        sa.Column("discipline", sa.Text(), nullable=False),           # batting | bowling
        sa.Column("match_date", sa.Date(), nullable=True),            # for windowing / recency
        sa.Column("perf_score", sa.Numeric(), nullable=False),        # context-adjusted performance score
        sa.Column("confidence", sa.Numeric(), nullable=False, server_default=sa.text("1.0")),
        sa.Column("components", postgresql.JSONB(), nullable=True),   # factor breakdown (transparency)
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint("discipline in ('batting','bowling')", name="intl_rating_performance_discipline"),
        sa.CheckConstraint("format in ('test','odi','t20i')", name="intl_rating_performance_format"),
        sa.UniqueConstraint("match_id", "person_id", "discipline",
                            name="uq_intl_rating_performance"),
    )
    op.create_index("ix_intl_rating_perf_board", "intl_rating_performance",
                    ["workspace_id", "format", "discipline", "person_id"])
    op.create_index("ix_intl_rating_perf_match", "intl_rating_performance", ["match_id"])
    op.execute("ALTER TABLE intl_rating_performance ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE intl_rating_performance FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY intl_rating_performance_workspace_isolation ON intl_rating_performance "
        f"USING (workspace_id = {_WS}) WITH CHECK (workspace_id = {_WS})"
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS intl_rating_performance_workspace_isolation ON intl_rating_performance")
    op.drop_table("intl_rating_performance")
