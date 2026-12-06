"""Persistent knowledge gaps and grounded agent runs."""
import sqlalchemy as sa
from alembic import op

revision = "0008_rag_agent"
down_revision = "0007_operations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("knowledge_questions", sa.Column("id", sa.Integer, primary_key=True), sa.Column("key", sa.String(64), nullable=False, unique=True), sa.Column("topic", sa.String(80), nullable=False), sa.Column("question", sa.Text, nullable=False), sa.Column("reason", sa.Text, nullable=False), sa.Column("source", sa.String(30), nullable=False), sa.Column("vacancy_id", sa.Integer, sa.ForeignKey("vacancies.id")), sa.Column("status", sa.String(30), nullable=False), sa.Column("answer_fact_id", sa.Integer, sa.ForeignKey("career_facts.id")), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))
    op.create_table("agent_runs", sa.Column("id", sa.Integer, primary_key=True), sa.Column("vacancy_id", sa.Integer, sa.ForeignKey("vacancies.id")), sa.Column("profile_id", sa.Integer, sa.ForeignKey("search_profiles.id")), sa.Column("query", sa.Text, nullable=False), sa.Column("provider", sa.String(30), nullable=False), sa.Column("model", sa.String(160)), sa.Column("evidence", sa.JSON, nullable=False), sa.Column("context_hash", sa.String(64), nullable=False), sa.Column("result", sa.JSON, nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))


def downgrade() -> None:
    op.drop_table("agent_runs")
    op.drop_table("knowledge_questions")
