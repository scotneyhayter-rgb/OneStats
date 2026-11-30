"""Awards Centre & Trophy Cabinet — canonical award-identity foundation (Phase 2).

Implements the "one award, many historical versions" model from the Awards Centre Master
Specification §1. A permanent ``award_definition`` carries the stable identity (and the statistical
*classification*, separate from any display name); effective-dated ``award_version`` rows hold the
official name / sponsor / criteria of each era, so earlier winners keep the historically correct name
(e.g. "Batting Average Award" → "Terry Bond Batting Average Trophy", 2015). ``physical_trophy`` records
the real objects; ``design_period`` holds the nine configurable historical periods. ``award_presentation``
is the SINGLE canonical record every display reads (Master §5, Admin §10); ``award_presentation_recipient``
supports individual / joint / team / organisation / non-playing recipients (Admin §4).

Nothing is inferred or invented: unknown stays NULL (Master §1), unknown-recipient / not-presented /
disputed are explicit presentation states, and existing ``person_recognition`` / ``honour`` records are
only *linked* (``origin_*`` columns), never re-keyed here. Appointed leadership (``person_leadership``)
is never referenced — it stays Service & Leadership, not a trophy (Admin §6).

Every table is workspace-FK + ``ENABLE``/``FORCE ROW LEVEL SECURITY`` with a workspace-isolation policy
on the ``onestats.workspace_id`` GUC — identical to every other OneStats table. Nine separately
configurable permissions are seeded (Admin §12); ``award.view`` is granted to every role that already
holds ``match.view``, the management permissions to Super/Workspace Admin.

Revision ID: 0077_award_identity
Revises: 0076_media_provider_s3
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0077_award_identity"
down_revision = "0076_media_provider_s3"
branch_labels = None
depends_on = None

_WS = "NULLIF(current_setting('onestats.workspace_id', true), '')::uuid"

_PRECISION = "('exact','season','year','approx','unknown')"
_VERIFICATION = "('unverified','supported','verified','disputed','corrected')"
_DET_METHOD = "('statistical','committee','voting','points','hybrid','historical_record','other')"

_AWARD_PERMISSIONS = [
    ("award.view", "View awards, trophy cabinets and honour boards"),
    ("award.define", "Create, rename (new version) and retire award definitions"),
    ("award.record", "Record award recipients (presentations)"),
    ("award.edit", "Edit and correct award recipients"),
    ("award.verify", "Verify historical award records"),
    ("award.approve", "Approve official award records"),
    ("trophy.design.manage", "Manage trophy designs, graphics and design periods"),
    ("heritage.manage", "Manage Trophy Heritage Stories"),
    ("award.publish.approve", "Approve public publication of award records"),
]
_MANAGE_KEYS = [k for k, _ in _AWARD_PERMISSIONS if k != "award.view"]

_TABLES = ("award_definition", "award_version", "physical_trophy", "design_period",
           "award_presentation", "award_presentation_recipient")


def _enable_rls(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {table}_workspace_isolation ON {table} "
        f"USING (workspace_id = {_WS}) WITH CHECK (workspace_id = {_WS})"
    )


def _id():
    return sa.Column("id", postgresql.UUID(as_uuid=True),
                     server_default=sa.text("gen_random_uuid()"), primary_key=True)


def _ws():
    return sa.Column("workspace_id", postgresql.UUID(as_uuid=True),
                     sa.ForeignKey("workspace.id", ondelete="CASCADE"), nullable=False)


def _ts(name):
    return sa.Column(name, sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text("now()"))


def upgrade() -> None:
    # --- award_definition: the PERMANENT identity (no display name here; names live on versions) ---
    op.create_table(
        "award_definition",
        _id(), _ws(),
        sa.Column("organisation_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("organisation.id", ondelete="CASCADE"), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),  # stable slug, never the display name
        sa.Column("award_kind", sa.Text(), nullable=False, server_default=sa.text("'non_statistical'")),
        sa.Column("statistical_classification", sa.Text(), nullable=True),  # engine category, not a name
        sa.Column("commenced_season", sa.Text(), nullable=True),
        sa.Column("commenced_date", sa.Date(), nullable=True),
        sa.Column("commenced_precision", sa.Text(), nullable=False, server_default=sa.text("'unknown'")),
        sa.Column("retired_season", sa.Text(), nullable=True),
        sa.Column("retired_date", sa.Date(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False, server_default=sa.text("'active'")),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Text(), nullable=True),
        _ts("created_at"), _ts("updated_at"),
        sa.CheckConstraint("award_kind IN ('statistical','non_statistical','hybrid','service')",
                           name="award_definition_kind"),
        sa.CheckConstraint("status IN ('proposed','active','retired')", name="award_definition_status"),
        sa.CheckConstraint(f"commenced_precision IN {_PRECISION}", name="award_definition_commenced_precision"),
        sa.UniqueConstraint("workspace_id", "organisation_id", "code", name="uq_award_definition_code"),
    )
    op.create_index("ix_award_definition_org", "award_definition", ["workspace_id", "organisation_id"])

    # --- award_version: effective-dated historical version (official name/sponsor/criteria of the era) ---
    op.create_table(
        "award_version",
        _id(), _ws(),
        sa.Column("award_definition_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("award_definition.id", ondelete="CASCADE"), nullable=False),
        sa.Column("official_name", sa.Text(), nullable=False),
        sa.Column("short_name", sa.Text(), nullable=True),
        sa.Column("sponsor", sa.Text(), nullable=True),
        sa.Column("determination_method", sa.Text(), nullable=True),
        sa.Column("qualification_criteria", sa.Text(), nullable=True),
        sa.Column("applicable_grade_scope", sa.Text(), nullable=True),
        sa.Column("effective_from_season", sa.Text(), nullable=True),
        sa.Column("effective_from_date", sa.Date(), nullable=True),
        sa.Column("effective_to_season", sa.Text(), nullable=True),
        sa.Column("effective_to_date", sa.Date(), nullable=True),
        sa.Column("precision", sa.Text(), nullable=False, server_default=sa.text("'unknown'")),
        sa.Column("saved_report_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("saved_report.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.Text(), nullable=False, server_default=sa.text("'active'")),
        sa.Column("sort_order", sa.Integer(), nullable=True),
        sa.Column("created_by", sa.Text(), nullable=True),
        _ts("created_at"), _ts("updated_at"),
        sa.CheckConstraint("status IN ('draft','active','superseded')", name="award_version_status"),
        sa.CheckConstraint(f"precision IN {_PRECISION}", name="award_version_precision"),
    )
    op.create_index("ix_award_version_definition", "award_version", ["award_definition_id"])

    # --- physical_trophy: the real cup/shield/medal objects over time ---
    op.create_table(
        "physical_trophy",
        _id(), _ws(),
        sa.Column("award_definition_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("award_definition.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("trophy_type", sa.Text(), nullable=False, server_default=sa.text("'cup'")),
        sa.Column("acquired_season", sa.Text(), nullable=True),
        sa.Column("acquired_date", sa.Date(), nullable=True),
        sa.Column("retired", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("retired_season", sa.Text(), nullable=True),
        sa.Column("provenance", sa.Text(), nullable=True),
        sa.Column("media_asset_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("media_asset.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_by", sa.Text(), nullable=True),
        _ts("created_at"),
        sa.CheckConstraint(
            "trophy_type IN ('cup','shield','pennant','flag','banner','medal','plaque','other')",
            name="physical_trophy_type"),
    )
    op.create_index("ix_physical_trophy_definition", "physical_trophy", ["award_definition_id"])

    # --- design_period: nine configurable historical periods (names + boundaries editable; Master §1) ---
    op.create_table(
        "design_period",
        _id(), _ws(),
        sa.Column("organisation_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("organisation.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("start_year", sa.Integer(), nullable=True),
        sa.Column("end_year", sa.Integer(), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("source", sa.Text(), nullable=False, server_default=sa.text("'seed_default'")),
        _ts("created_at"),
        sa.CheckConstraint("source IN ('seed_default','custom')", name="design_period_source"),
    )
    op.create_index("ix_design_period_org", "design_period", ["workspace_id", "organisation_id"])

    # --- award_presentation: THE single canonical record every display reads (Master §5, Admin §10) ---
    op.create_table(
        "award_presentation",
        _id(), _ws(),
        sa.Column("organisation_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("organisation.id", ondelete="CASCADE"), nullable=False),
        sa.Column("award_definition_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("award_definition.id", ondelete="CASCADE"), nullable=False),
        sa.Column("award_version_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("award_version.id", ondelete="SET NULL"), nullable=True),
        sa.Column("competition_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("competition.id", ondelete="SET NULL"), nullable=True),
        sa.Column("grade_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("grade.id", ondelete="SET NULL"), nullable=True),
        sa.Column("season_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("season.id", ondelete="SET NULL"), nullable=True),
        sa.Column("season_label", sa.Text(), nullable=True),
        sa.Column("presentation_year", sa.Integer(), nullable=True),
        sa.Column("presentation_date", sa.Date(), nullable=True),
        sa.Column("date_precision", sa.Text(), nullable=False, server_default=sa.text("'unknown'")),
        sa.Column("determination_method", sa.Text(), nullable=False, server_default=sa.text("'other'")),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("citation", sa.Text(), nullable=True),
        sa.Column("statistical_achievement", sa.Text(), nullable=True),
        sa.Column("saved_report_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("saved_report.id", ondelete="SET NULL"), nullable=True),
        sa.Column("physical_trophy_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("physical_trophy.id", ondelete="SET NULL"), nullable=True),
        sa.Column("presentation_status", sa.Text(), nullable=False, server_default=sa.text("'presented'")),
        sa.Column("verification_status", sa.Text(), nullable=False, server_default=sa.text("'unverified'")),
        sa.Column("public_visible", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        # Non-destructive links to existing recognition (Phase 5 integration; never re-keyed here).
        sa.Column("origin_recognition_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("person_recognition.id", ondelete="SET NULL"), nullable=True),
        sa.Column("origin_honour_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("honour.id", ondelete="SET NULL"), nullable=True),
        sa.Column("source_system", sa.Text(), nullable=True),
        sa.Column("source_ref", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Text(), nullable=True),
        _ts("created_at"), _ts("updated_at"),
        sa.CheckConstraint(f"date_precision IN {_PRECISION}", name="award_presentation_date_precision"),
        sa.CheckConstraint(f"determination_method IN {_DET_METHOD}", name="award_presentation_det_method"),
        sa.CheckConstraint(
            "presentation_status IN ('presented','not_presented','unknown_recipient','disputed')",
            name="award_presentation_status"),
        sa.CheckConstraint(f"verification_status IN {_VERIFICATION}", name="award_presentation_verification"),
    )
    op.create_index("ix_award_presentation_definition", "award_presentation",
                    ["workspace_id", "award_definition_id"])
    op.create_index("ix_award_presentation_org", "award_presentation", ["organisation_id"])

    # --- award_presentation_recipient: individual / joint / team / organisation / non-playing (Admin §4) ---
    op.create_table(
        "award_presentation_recipient",
        _id(), _ws(),
        sa.Column("award_presentation_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("award_presentation.id", ondelete="CASCADE"), nullable=False),
        sa.Column("person_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("person.id", ondelete="SET NULL"), nullable=True),
        sa.Column("team_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("team.id", ondelete="SET NULL"), nullable=True),
        sa.Column("organisation_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("organisation.id", ondelete="SET NULL"), nullable=True),
        sa.Column("recipient_type", sa.Text(), nullable=False, server_default=sa.text("'player'")),
        sa.Column("role", sa.Text(), nullable=False, server_default=sa.text("'recipient'")),
        sa.Column("sort_order", sa.Integer(), nullable=True),
        _ts("created_at"),
        sa.CheckConstraint(
            "recipient_type IN ('player','former_player','administrator','volunteer','coach','umpire',"
            "'scorer','life_member','honorary_member','contributor','team','organisation','other')",
            name="award_presentation_recipient_type"),
        sa.CheckConstraint("role IN ('recipient','joint_recipient')", name="award_presentation_recipient_role"),
        # Each recipient row names exactly one entity (person OR team OR organisation).
        sa.CheckConstraint(
            "(CASE WHEN person_id IS NOT NULL THEN 1 ELSE 0 END) + "
            "(CASE WHEN team_id IS NOT NULL THEN 1 ELSE 0 END) + "
            "(CASE WHEN organisation_id IS NOT NULL THEN 1 ELSE 0 END) = 1",
            name="award_presentation_recipient_one_entity"),
    )
    op.create_index("ix_award_presentation_recipient_presentation", "award_presentation_recipient",
                    ["award_presentation_id"])

    for tbl in _TABLES:
        _enable_rls(tbl)

    # --- Permissions (Admin §12 — separately configurable, backend-enforced) ---
    for key, desc in _AWARD_PERMISSIONS:
        op.execute(sa.text("INSERT INTO permission(key, description) VALUES (:k, :d) "
                           "ON CONFLICT (key) DO NOTHING").bindparams(k=key, d=desc))
    # award.view → every (system) role that can already view matches.
    op.execute(
        "INSERT INTO role_permission(role_id, permission_id) "
        "SELECT r.id, pv.id FROM role r "
        "JOIN role_permission rp ON rp.role_id = r.id "
        "JOIN permission mv ON mv.id = rp.permission_id AND mv.key = 'match.view' "
        "JOIN permission pv ON pv.key = 'award.view' "
        "WHERE r.workspace_id IS NULL ON CONFLICT DO NOTHING"
    )
    # Management permissions → Super Admin / Workspace Admin (individually re-assignable afterwards).
    for key in _MANAGE_KEYS:
        op.execute(sa.text(
            "INSERT INTO role_permission(role_id, permission_id) "
            "SELECT r.id, p.id FROM role r, permission p WHERE p.key = :k "
            "AND r.workspace_id IS NULL AND r.key IN ('super_admin','workspace_admin') "
            "ON CONFLICT DO NOTHING").bindparams(k=key))


def downgrade() -> None:
    all_keys = [k for k, _ in _AWARD_PERMISSIONS]
    op.execute(sa.text("DELETE FROM role_permission WHERE permission_id IN "
                       "(SELECT id FROM permission WHERE key = ANY(:keys))").bindparams(keys=all_keys))
    op.execute(sa.text("DELETE FROM permission WHERE key = ANY(:keys)").bindparams(keys=all_keys))
    for tbl in reversed(_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {tbl}_workspace_isolation ON {tbl}")
    for tbl in reversed(_TABLES):
        op.drop_table(tbl)
