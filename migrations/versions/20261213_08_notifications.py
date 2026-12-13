"""Add private account notifications without backfilling historic events."""
from alembic import op
import sqlalchemy as sa

revision = "20261213_08"
down_revision = "20261213_07"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("notifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("recipient_id", sa.Integer(), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("read_at", sa.DateTime(), nullable=True))
    op.create_index("ix_notifications_recipient_id", "notifications", ["recipient_id"])


def downgrade():
    raise RuntimeError("Archive notifications and restore the protected pre-cutover backup if rollback is required")
