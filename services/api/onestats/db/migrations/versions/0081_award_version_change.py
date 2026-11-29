"""Award version change metadata — lifecycle distinctions (Awards Centre; Master Part 4).

Records WHY a version exists (``change_type``: rename / dedication / sponsor_change / qualification_change
/ continuation / …) and a free-text ``change_reason``. This supports the lifecycle rule that an official
**rename** creates a new historical version, while a **spelling correction** edits the current version in
place (no new version, so it is not treated as a distinct historical name). Additive, nullable columns on
``award_version``; no RLS change (the table already enforces it).

Revision ID: 0081_award_version_change
Revises: 0080_trophy_heritage
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0081_award_version_change"
down_revision = "0080_trophy_heritage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("award_version", sa.Column("change_type", sa.Text(), nullable=True))
    op.add_column("award_version", sa.Column("change_reason", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("award_version", "change_reason")
    op.drop_column("award_version", "change_type")
