"""Dodanie dni wolnych i limitów urlopowych bez modyfikacji istniejących danych."""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "20261127_04"
down_revision: Union[str, None] = "20261121_03"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "extra_days_off",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("day", sa.Date(), nullable=False, unique=True),
        sa.Column("name", sa.String(length=160), nullable=False),
    )
    op.create_table(
        "leave_entitlements",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("employee_id", sa.Integer(), sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("days", sa.Integer(), nullable=False),
        sa.UniqueConstraint("employee_id", "year", name="uq_leave_entitlement_employee_year"),
        sa.CheckConstraint("year >= 2000 AND year <= 2100", name="ck_leave_entitlement_year"),
        sa.CheckConstraint("days >= 0 AND days <= 366", name="ck_leave_entitlement_days"),
    )


def downgrade() -> None:
    raise RuntimeError("Cannot safely roll back leave balances; restore the protected pre-cutover backup")
