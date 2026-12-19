"""International reconstruction backfill state — resumable gap backfill from legitimate web sources.

One row per (workspace, format) drives the pre-2005 gap backfill: it walks the "International cricket in
<year>" season articles oldest-first, follows each tour/series page, and reconstructs the match boxes it
finds into UNAPPROVED drafts. Progress survives an app restart because it lives here — the ``cursor_year``
and the set of ``done_pages`` already crawled — so a resumed run picks up where it left off and never
re-crawls a page. Honest counts only; it never claims the web is a complete source.

Workspace-scoped with FORCE RLS; additive only.

Revision ID: 0087_intl_reconstruction_backfill
Revises: 0086_intl_rating_performance
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0087_intl_reconstruction_backfill"
down_revision = "0086_intl_rating_performance"
branch_labels = None
depends_on = None

_WS = "NULLIF(current_setting('onestats.workspace_id', true), '')::uuid"


def upgrade() -> None:
    op.create_table(
        "intl_reconstruction_backfill",
        sa.Column("id", postgresql.UUID(as_uuid=True),
                  server_default=sa.text("gen_random_uuid()"), primary_key=True),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("workspace.id", ondelete="CASCADE"), nullable=False),
        sa.Column("format", sa.Text(), nullable=False),              # test | odi | t20i
        sa.Column("status", sa.Text(), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("start_year", sa.Integer(), nullable=False),       # format epoch (first year to scan)
        sa.Column("end_year", sa.Integer(), nullable=False),         # last year to scan (e.g. 2004: the gap)
        sa.Column("cursor_year", sa.Integer(), nullable=False),      # the year currently being walked
        # the season/series article titles already crawled (so a resume never re-fetches them)
        sa.Column("done_pages", postgresql.JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("pages_crawled", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("boxes_seen", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("drafts_created", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("drafts_updated", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("reconciled", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("failed", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("last_page", sa.Text(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("started_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("finished_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.CheckConstraint("status in ('pending','running','paused','completed','cancelled','failed')",
                           name="intl_reconstruction_backfill_status"),
        sa.CheckConstraint("format in ('test','odi','t20i')", name="intl_reconstruction_backfill_format"),
        sa.CheckConstraint("end_year >= start_year", name="intl_reconstruction_backfill_year_order"),
        sa.UniqueConstraint("workspace_id", "format", name="uq_intl_reconstruction_backfill_format"),
    )
    op.execute("ALTER TABLE intl_reconstruction_backfill ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE intl_reconstruction_backfill FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY intl_reconstruction_backfill_workspace_isolation ON intl_reconstruction_backfill "
        f"USING (workspace_id = {_WS}) WITH CHECK (workspace_id = {_WS})"
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS intl_reconstruction_backfill_workspace_isolation "
               "ON intl_reconstruction_backfill")
    op.drop_table("intl_reconstruction_backfill")
