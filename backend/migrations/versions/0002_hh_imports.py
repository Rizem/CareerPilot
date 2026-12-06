"""Read-only HH import storage."""
import sqlalchemy as sa
from alembic import op

revision = "0002_hh_imports"
down_revision = "0001_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("hh_imported_records", sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("kind", sa.String(32), nullable=False), sa.Column("external_id", sa.String(120), nullable=False),
                    sa.Column("payload", sa.Text, nullable=False), sa.Column("provenance", sa.String(32), nullable=False),
                    sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("kind", "external_id"))


def downgrade() -> None:
    op.drop_table("hh_imported_records")
