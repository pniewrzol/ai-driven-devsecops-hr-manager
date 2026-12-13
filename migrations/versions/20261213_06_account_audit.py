"""Add administrative audit metadata without copying personal data or credentials."""
from alembic import op
import sqlalchemy as sa

revision = "20261213_06"
down_revision = "20261213_05"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.create_table(
        "account_audit",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("target_type", sa.String(20), nullable=False),
        sa.Column("target_id", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("changed_fields", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )

def downgrade() -> None:
    raise RuntimeError("Archive audit records and restore the protected pre-cutover backup if rollback is required")
