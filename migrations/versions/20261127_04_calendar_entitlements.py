"""Add annual leave entitlements and organization-wide extra days off.

Non-destructive: existing HR records, attachments and Keycloak links are untouched.
"""
from alembic import op
import sqlalchemy as sa

revision = "20261127_04"
down_revision = "20261121_03"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.create_table(
        "extra_days_off",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("day", sa.Date(), nullable=False, unique=True),
        sa.Column("description", sa.String(length=200), nullable=False),
    )
    op.create_table(
        "leave_entitlements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("employee_id", sa.Integer(), sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("days", sa.Integer(), nullable=False),
        sa.UniqueConstraint("employee_id", "year", name="uq_leave_entitlement_employee_year"),
        sa.CheckConstraint("days >= 0 AND days <= 366", name="ck_leave_entitlement_days"),
    )
    op.create_index("ix_leave_entitlements_employee_year", "leave_entitlements", ["employee_id", "year"])

def downgrade() -> None:
    # Non-destructive rollback by default: retain vacation entitlements and holiday data.
    raise RuntimeError("Archive annual entitlements and days-off data, then restore the protected pre-cutover backup if rollback is required")
