"""Draft application queue, scoped approvals and durable dry-run outbox."""
import sqlalchemy as sa
from alembic import op

revision = "0005_applications"
down_revision = "0004_resume"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("applications", sa.Column("id", sa.Integer, primary_key=True), sa.Column("account_id", sa.Integer, sa.ForeignKey("accounts.id"), nullable=False), sa.Column("vacancy_id", sa.Integer, sa.ForeignKey("vacancies.id"), nullable=False), sa.Column("provider", sa.String(30), nullable=False), sa.Column("external_vacancy_id", sa.String(100), nullable=False), sa.Column("resume_version_id", sa.Integer, sa.ForeignKey("resume_versions.id"), nullable=False), sa.Column("profile_id", sa.Integer, sa.ForeignKey("search_profiles.id")), sa.Column("technical_state", sa.String(40), nullable=False), sa.Column("hh_state", sa.String(40)), sa.Column("salary_snapshot", sa.JSON, nullable=False), sa.Column("resume_hash", sa.String(64), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("account_id", "provider", "external_vacancy_id"))
    op.create_table("cover_letters", sa.Column("id", sa.Integer, primary_key=True), sa.Column("application_id", sa.Integer, sa.ForeignKey("applications.id"), nullable=False), sa.Column("content", sa.Text, nullable=False), sa.Column("content_hash", sa.String(64), nullable=False), sa.Column("fact_ids", sa.JSON, nullable=False), sa.Column("prompt_version", sa.String(80), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_table("approvals", sa.Column("id", sa.Integer, primary_key=True), sa.Column("application_id", sa.Integer, sa.ForeignKey("applications.id"), nullable=False), sa.Column("action_hash", sa.String(64), nullable=False), sa.Column("status", sa.String(30), nullable=False), sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False))
    op.create_table("action_outbox", sa.Column("id", sa.Integer, primary_key=True), sa.Column("application_id", sa.Integer, sa.ForeignKey("applications.id"), nullable=False), sa.Column("operation_key", sa.String(100), nullable=False, unique=True), sa.Column("payload_hash", sa.String(64), nullable=False), sa.Column("status", sa.String(40), nullable=False), sa.Column("receipt", sa.JSON, nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_table("application_events", sa.Column("id", sa.Integer, primary_key=True), sa.Column("application_id", sa.Integer, sa.ForeignKey("applications.id"), nullable=False), sa.Column("event_type", sa.String(40), nullable=False), sa.Column("source", sa.String(40), nullable=False), sa.Column("payload", sa.JSON, nullable=False), sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_application_events_application_id", "application_events", ["application_id"])
    op.create_table("application_policy", sa.Column("id", sa.Integer, primary_key=True), sa.Column("daily", sa.Integer, nullable=False), sa.Column("weekly", sa.Integer, nullable=False), sa.Column("per_company", sa.Integer, nullable=False), sa.Column("no_salary_percent", sa.Integer, nullable=False))


def downgrade() -> None:
    for table in ("application_policy", "application_events", "action_outbox", "approvals", "cover_letters", "applications"):
        op.drop_table(table)
