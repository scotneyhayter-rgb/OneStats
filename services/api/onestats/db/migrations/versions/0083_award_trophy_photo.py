"""Trophy photograph for an award (Awards Centre; Master §6.8 — real photographs over placeholders).

Adds an optional link from an award to an uploaded media asset: a real photograph of the medal/trophy,
stored and served through the existing media system. When present the Trophy Cabinet renders the
photograph in place of the representative SVG placeholder; when absent, the placeholder is shown. The
column is nullable with ``ON DELETE SET NULL``, so removing the underlying media asset simply reverts the
award to its placeholder — no award, version or presentation history is affected.

Additive; ``award_definition`` already carries FORCE RLS workspace isolation, unchanged here.

Revision ID: 0083_award_trophy_photo
Revises: 0082_award_decision_snapshot
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0083_award_trophy_photo"
down_revision = "0082_award_decision_snapshot"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "award_definition",
        sa.Column("photo_media_asset_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("media_asset.id", ondelete="SET NULL"), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("award_definition", "photo_media_asset_id")
