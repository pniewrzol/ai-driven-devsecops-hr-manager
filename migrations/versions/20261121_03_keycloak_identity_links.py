"""Clear legacy provider links and add issuer-scoped identity subjects."""
from typing import Sequence, Union

from alembic import context, op
import sqlalchemy as sa


revision: str = "20261121_03"
down_revision: Union[str, None] = "20261121_02"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


OLD_IDENTITY_UNIQUE = "uq_accounts_identity_uid"
IDENTITY_UNIQUE = "uq_accounts_identity_issuer_uid"
IDENTITY_CHECK = "ck_accounts_identity_link_complete"


def upgrade() -> None:
    connection = op.get_bind()
    has_legacy_links = connection.scalar(
        sa.text("SELECT 1 FROM accounts WHERE identity_uid IS NOT NULL LIMIT 1")
    )
    confirmed = context.get_x_argument(as_dictionary=True).get("confirm_identity_link_reset") == "true"
    if has_legacy_links and not confirmed:
        raise RuntimeError(
            "Back up the HR database and PDFs, review the cutover, then use "
            "-x confirm_identity_link_reset=true to clear legacy identity links"
        )

    columns = {column["name"] for column in sa.inspect(connection).get_columns("accounts")}
    if "identity_issuer" not in columns:
        op.add_column("accounts", sa.Column("identity_issuer", sa.String(length=255), nullable=True))

    if has_legacy_links:
        op.execute(sa.text("UPDATE accounts SET identity_uid = NULL WHERE identity_uid IS NOT NULL"))

    inspector = sa.inspect(op.get_bind())
    unique_constraints = {constraint.get("name") for constraint in inspector.get_unique_constraints("accounts")}
    indexes = {index.get("name") for index in inspector.get_indexes("accounts")}
    if connection.dialect.name == "sqlite":
        with op.batch_alter_table("accounts") as batch_op:
            if OLD_IDENTITY_UNIQUE in unique_constraints:
                batch_op.drop_constraint(OLD_IDENTITY_UNIQUE, type_="unique")
            elif OLD_IDENTITY_UNIQUE in indexes:
                batch_op.drop_index(OLD_IDENTITY_UNIQUE)
            batch_op.create_unique_constraint(IDENTITY_UNIQUE, ["identity_issuer", "identity_uid"])
            batch_op.create_check_constraint(
                IDENTITY_CHECK,
                "(identity_issuer IS NULL) = (identity_uid IS NULL)",
            )
    else:
        if OLD_IDENTITY_UNIQUE in unique_constraints:
            op.drop_constraint(OLD_IDENTITY_UNIQUE, "accounts", type_="unique")
        elif OLD_IDENTITY_UNIQUE in indexes:
            op.drop_index(OLD_IDENTITY_UNIQUE, table_name="accounts")
        op.create_unique_constraint(IDENTITY_UNIQUE, "accounts", ["identity_issuer", "identity_uid"])
        op.create_check_constraint(
            IDENTITY_CHECK,
            "accounts",
            "(identity_issuer IS NULL) = (identity_uid IS NULL)",
        )


def downgrade() -> None:
    raise RuntimeError("Identity links were cleared during cutover; restore the protected pre-cutover backup")
