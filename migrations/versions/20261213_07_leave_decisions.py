"""Preserve leave transition history."""
from alembic import op
import sqlalchemy as sa
revision = "20261213_07"
down_revision = "20261213_06"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("leave_decisions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("leave_id", sa.Integer(), sa.ForeignKey("leave_requests.id"), nullable=False),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("previous_status", sa.String(20), nullable=False),
        sa.Column("new_status", sa.String(20), nullable=False),
        sa.Column("reason", sa.String(1000), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False))
    op.create_index("ix_leave_decisions_leave_id", "leave_decisions", ["leave_id"])

def downgrade():
    raise RuntimeError("Archive decisions and restore the protected pre-cutover backup if rollback is required")
