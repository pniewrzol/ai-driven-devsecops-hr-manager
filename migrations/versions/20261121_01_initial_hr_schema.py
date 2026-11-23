"""Create the initial HR schema and external identity link."""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261121_01"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


TABLES = {"employees", "accounts", "leave_requests", "attachments", "login_sessions"}


def _create_schema(dialect_name: str) -> None:
    employee_constraints = []
    account_constraints = [sa.UniqueConstraint("identity_uid", name="uq_accounts_identity_uid")]
    if dialect_name == "sqlite":
        employee_constraints.append(
            sa.ForeignKeyConstraint(
                ["manager_account_id"], ["accounts.id"], name="fk_employees_manager_account_id_accounts"
            )
        )
        account_constraints.append(
            sa.ForeignKeyConstraint(["employee_id"], ["employees.id"], name="fk_accounts_employee_id_employees")
        )

    op.create_table(
        "employees",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("first_name", sa.String(length=100), nullable=False),
        sa.Column("last_name", sa.String(length=100), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False, unique=True),
        sa.Column("manager_account_id", sa.Integer(), nullable=True),
        *employee_constraints,
    )
    op.create_table(
        "accounts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(length=255), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(length=300), nullable=True),
        sa.Column("identity_uid", sa.String(length=128), nullable=True),
        sa.Column("role", sa.String(length=20), server_default="EMPLOYEE", nullable=False),
        sa.Column("employee_id", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        *account_constraints,
    )
    if dialect_name != "sqlite":
        op.create_foreign_key(
            "fk_accounts_employee_id_employees", "accounts", "employees", ["employee_id"], ["id"]
        )
        op.create_foreign_key(
            "fk_employees_manager_account_id_accounts",
            "employees",
            "accounts",
            ["manager_account_id"],
            ["id"],
        )

    op.create_table(
        "leave_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("employee_id", sa.Integer(), sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("leave_type", sa.String(length=30), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="PENDING", nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "attachments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("leave_id", sa.Integer(), sa.ForeignKey("leave_requests.id"), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("stored_filename", sa.String(length=80), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "login_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column("csrf_token", sa.String(length=100), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
    )


def _upgrade_existing_sqlite_schema() -> None:
    inspector = sa.inspect(op.get_bind())
    existing_tables = set(inspector.get_table_names())
    if existing_tables.intersection(TABLES) and not TABLES.issubset(existing_tables):
        raise RuntimeError("Existing database has an incomplete HR schema; inspect it before migrating")

    account_columns = {column["name"] for column in inspector.get_columns("accounts")}
    if "identity_uid" not in account_columns:
        op.add_column("accounts", sa.Column("identity_uid", sa.String(length=128), nullable=True))
    account_indexes = {index["name"] for index in inspector.get_indexes("accounts")}
    account_constraints = {constraint.get("name") for constraint in inspector.get_unique_constraints("accounts")}
    if "uq_accounts_identity_uid" not in account_indexes | account_constraints:
        op.create_index("uq_accounts_identity_uid", "accounts", ["identity_uid"], unique=True)

    employee_columns = {column["name"] for column in inspector.get_columns("employees")}
    if "manager_account_id" not in employee_columns:
        with op.batch_alter_table("employees") as batch_op:
            batch_op.add_column(
                sa.Column("manager_account_id", sa.Integer(), nullable=True)
            )
            batch_op.create_foreign_key(
                "fk_employees_manager_account_id_accounts",
                "accounts",
                ["manager_account_id"],
                ["id"],
            )


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    existing_tables = set(inspector.get_table_names())
    if not existing_tables.intersection(TABLES):
        _create_schema(op.get_bind().dialect.name)
    elif op.get_bind().dialect.name == "sqlite":
        _upgrade_existing_sqlite_schema()
    else:
        raise RuntimeError("Refusing to alter a non-empty database without a reviewed migration")


def downgrade() -> None:
    dialect_name = op.get_bind().dialect.name
    if dialect_name != "sqlite":
        op.drop_constraint("fk_employees_manager_account_id_accounts", "employees", type_="foreignkey")
        op.drop_constraint("fk_accounts_employee_id_employees", "accounts", type_="foreignkey")
    op.drop_table("login_sessions")
    op.drop_table("attachments")
    op.drop_table("leave_requests")
    op.drop_table("accounts")
    op.drop_table("employees")