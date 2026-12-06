"""Persistent local scheduling and LLM run metadata."""
import sqlalchemy as sa
from alembic import op

revision = "0007_operations"
down_revision = "0006_inbox"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("jobs", sa.Column("id", sa.Integer, primary_key=True), sa.Column("kind", sa.String(40), nullable=False), sa.Column("payload", sa.JSON, nullable=False), sa.Column("interval_minutes", sa.Integer, nullable=False), sa.Column("enabled", sa.Boolean, nullable=False), sa.Column("status", sa.String(40), nullable=False), sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=False), sa.Column("lease_until", sa.DateTime(timezone=True)), sa.Column("attempts", sa.Integer, nullable=False), sa.Column("last_result", sa.Text))
    op.create_index("ix_jobs_next_run_at", "jobs", ["next_run_at"])
    op.create_table("model_runs", sa.Column("id", sa.Integer, primary_key=True), sa.Column("provider", sa.String(30), nullable=False), sa.Column("model", sa.String(160), nullable=False), sa.Column("prompt_version", sa.String(100), nullable=False), sa.Column("provenance", sa.JSON, nullable=False), sa.Column("status", sa.String(40), nullable=False), sa.Column("usage", sa.JSON, nullable=False), sa.Column("budget_tokens", sa.Integer, nullable=False), sa.Column("cost_microusd", sa.Integer), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))


def downgrade() -> None:
    op.drop_table("model_runs")
    op.drop_table("jobs")
