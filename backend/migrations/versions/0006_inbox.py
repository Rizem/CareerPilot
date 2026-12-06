"""Local inbox and verified answer bank."""
import sqlalchemy as sa
from alembic import op

revision = "0006_inbox"
down_revision = "0005_applications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("conversations", sa.Column("id", sa.Integer, primary_key=True), sa.Column("application_id", sa.Integer, sa.ForeignKey("applications.id")), sa.Column("subject", sa.String(240), nullable=False), sa.Column("state", sa.String(40), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_table("messages", sa.Column("id", sa.Integer, primary_key=True), sa.Column("conversation_id", sa.Integer, sa.ForeignKey("conversations.id"), nullable=False), sa.Column("direction", sa.String(20), nullable=False), sa.Column("content", sa.Text, nullable=False), sa.Column("content_hash", sa.String(64), nullable=False), sa.Column("category", sa.String(40), nullable=False), sa.Column("provenance", sa.String(40), nullable=False), sa.Column("status", sa.String(40), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("conversation_id", "content_hash", "direction"))
    op.create_index("ix_messages_conversation_id", "messages", ["conversation_id"])
    op.create_table("answer_bank", sa.Column("id", sa.Integer, primary_key=True), sa.Column("question", sa.Text, nullable=False), sa.Column("answer", sa.Text, nullable=False), sa.Column("applicability", sa.Text, nullable=False), sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=False))


def downgrade() -> None:
    for table in ("answer_bank", "messages", "conversations"):
        op.drop_table(table)
