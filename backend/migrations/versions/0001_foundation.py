"""Foundation: local account, catalog, snapshots, capabilities and audit."""
import sqlalchemy as sa
from alembic import op

revision = "0001_foundation"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("accounts", sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("timezone", sa.String(80), nullable=False),
                    sa.Column("paused", sa.Boolean, nullable=False))
    op.create_table("capabilities", sa.Column("feature", sa.String(80), primary_key=True),
                    sa.Column("status", sa.String(40), nullable=False),
                    sa.Column("enabled", sa.Boolean, nullable=False),
                    sa.Column("endpoint", sa.String(300)), sa.Column("method", sa.String(12)),
                    sa.Column("doc_ref", sa.Text), sa.Column("verified_at", sa.DateTime(timezone=True)),
                    sa.Column("fallback", sa.Text, nullable=False))
    op.create_table("vacancies", sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("provider", sa.String(30), nullable=False),
                    sa.Column("external_id", sa.String(100), nullable=False),
                    sa.Column("title", sa.String(300), nullable=False),
                    sa.Column("employer", sa.String(300), nullable=False),
                    sa.Column("area", sa.String(100), nullable=False),
                    sa.Column("remote", sa.Boolean, nullable=False),
                    sa.Column("salary_from_net", sa.Integer), sa.Column("salary_to_net", sa.Integer),
                    sa.Column("description", sa.Text, nullable=False),
                    sa.Column("provenance", sa.String(30), nullable=False),
                    sa.Column("content_hash", sa.String(64), nullable=False),
                    sa.Column("fit_score", sa.Integer), sa.Column("explanation", sa.Text),
                    sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
                    sa.UniqueConstraint("provider", "external_id"))
    op.create_table("vacancy_snapshots", sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("vacancy_id", sa.Integer, sa.ForeignKey("vacancies.id"), nullable=False),
                    sa.Column("content_hash", sa.String(64), nullable=False),
                    sa.Column("payload", sa.Text, nullable=False),
                    sa.Column("provenance", sa.String(30), nullable=False),
                    sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
                    sa.UniqueConstraint("vacancy_id", "content_hash"))
    op.create_index("ix_vacancy_snapshots_vacancy_id", "vacancy_snapshots", ["vacancy_id"])
    op.create_table("favorites", sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("account_id", sa.Integer, sa.ForeignKey("accounts.id"), nullable=False),
                    sa.Column("vacancy_id", sa.Integer, sa.ForeignKey("vacancies.id"), nullable=False),
                    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
                    sa.UniqueConstraint("account_id", "vacancy_id"))
    op.create_table("audit_log", sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("action", sa.String(80), nullable=False),
                    sa.Column("decision", sa.String(40), nullable=False),
                    sa.Column("reason", sa.Text, nullable=False),
                    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))


def downgrade() -> None:
    for table in ("audit_log", "favorites", "vacancy_snapshots", "vacancies", "capabilities", "accounts"):
        op.drop_table(table)
