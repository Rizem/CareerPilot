"""Search profiles, normalized salary and evidence-backed local evaluations."""
import sqlalchemy as sa
from alembic import op

revision = "0003_search"
down_revision = "0002_hh_imports"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("vacancies", sa.Column("remote_known", sa.Boolean, nullable=False, server_default=sa.true()))
    op.add_column("vacancies", sa.Column("archived", sa.Boolean, nullable=False, server_default=sa.false()))
    op.add_column("vacancies", sa.Column("salary_raw", sa.JSON))
    op.add_column("vacancies", sa.Column("salary_visibility", sa.String(30), nullable=False, server_default="unknown"))
    op.create_table("search_profiles", sa.Column("id", sa.Integer, primary_key=True), sa.Column("name", sa.String(160), nullable=False),
                    sa.Column("enabled", sa.Boolean, nullable=False), sa.Column("config", sa.JSON, nullable=False), sa.Column("version", sa.Integer, nullable=False))
    op.create_table("search_runs", sa.Column("id", sa.Integer, primary_key=True), sa.Column("profile_id", sa.Integer, sa.ForeignKey("search_profiles.id"), nullable=False),
                    sa.Column("profile_version", sa.Integer, nullable=False), sa.Column("mode", sa.String(20), nullable=False), sa.Column("result_count", sa.Integer, nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_table("vacancy_evaluations", sa.Column("id", sa.Integer, primary_key=True), sa.Column("vacancy_id", sa.Integer, sa.ForeignKey("vacancies.id"), nullable=False),
                    sa.Column("profile_id", sa.Integer, sa.ForeignKey("search_profiles.id"), nullable=False), sa.Column("result", sa.JSON, nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("vacancy_id", "profile_id"))
    op.create_index("ix_vacancy_evaluations_vacancy_id", "vacancy_evaluations", ["vacancy_id"])


def downgrade() -> None:
    op.drop_table("vacancy_evaluations")
    op.drop_table("search_runs")
    op.drop_table("search_profiles")
    for column in ("salary_visibility", "salary_raw", "archived", "remote_known"):
        op.drop_column("vacancies", column)
