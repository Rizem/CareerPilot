"""Independent, versioned candidate writing style."""
import sqlalchemy as sa
from alembic import op

revision = '0009_style_profile'
down_revision = '0008_rag_agent'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('style_revisions', sa.Column('id', sa.Integer, primary_key=True), sa.Column('rules', sa.Text, nullable=False), sa.Column('source', sa.Text, nullable=False), sa.Column('analysis', sa.JSON, nullable=False), sa.Column('application_id', sa.Integer, sa.ForeignKey('applications.id')), sa.Column('created_at', sa.DateTime(timezone=True), nullable=False))


def downgrade() -> None:
    op.drop_table('style_revisions')
