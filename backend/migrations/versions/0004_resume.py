"""Master profile and immutable resume versions."""
import sqlalchemy as sa
from alembic import op

revision = "0004_resume"
down_revision = "0003_search"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("career_facts", sa.Column("id", sa.Integer, primary_key=True), sa.Column("kind", sa.String(60), nullable=False), sa.Column("value", sa.Text, nullable=False), sa.Column("evidence", sa.Text, nullable=False), sa.Column("confidence", sa.String(30), nullable=False), sa.Column("visibility", sa.String(30), nullable=False), sa.Column("provenance", sa.String(30), nullable=False), sa.Column("confirmed_at", sa.DateTime(timezone=True)))
    op.create_table("profile_documents", sa.Column("id", sa.Integer, primary_key=True), sa.Column("name", sa.String(240), nullable=False), sa.Column("checksum", sa.String(64), nullable=False, unique=True), sa.Column("text", sa.Text, nullable=False), sa.Column("provenance", sa.String(30), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_table("resumes", sa.Column("id", sa.Integer, primary_key=True), sa.Column("family", sa.String(160), nullable=False), sa.Column("hh_resume_id", sa.String(160)), sa.Column("active", sa.Boolean, nullable=False))
    op.create_table("resume_versions", sa.Column("id", sa.Integer, primary_key=True), sa.Column("resume_id", sa.Integer, sa.ForeignKey("resumes.id"), nullable=False), sa.Column("parent_id", sa.Integer, sa.ForeignKey("resume_versions.id")), sa.Column("content", sa.JSON, nullable=False), sa.Column("content_hash", sa.String(64), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("resume_id", "content_hash"))
    op.create_index("ix_resume_versions_resume_id", "resume_versions", ["resume_id"])
    op.create_table("resume_changes", sa.Column("id", sa.Integer, primary_key=True), sa.Column("resume_id", sa.Integer, sa.ForeignKey("resumes.id"), nullable=False), sa.Column("base_version_id", sa.Integer, sa.ForeignKey("resume_versions.id")), sa.Column("proposed", sa.JSON, nullable=False), sa.Column("diff", sa.Text, nullable=False), sa.Column("status", sa.String(30), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))


def downgrade() -> None:
    for table in ("resume_changes", "resume_versions", "resumes", "profile_documents", "career_facts"):
        op.drop_table(table)
