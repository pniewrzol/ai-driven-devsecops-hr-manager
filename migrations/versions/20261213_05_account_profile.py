"""Add optional self-service contact fields without changing identity links."""
from alembic import op
import sqlalchemy as sa

revision = "20261213_05"
down_revision = "20261127_04"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.add_column("accounts", sa.Column("contact_phone", sa.String(32), nullable=True))
    op.add_column("accounts", sa.Column("contact_email", sa.String(255), nullable=True))

def downgrade() -> None:
    raise RuntimeError("Archive contact data and restore the protected pre-cutover backup if rollback is required")
