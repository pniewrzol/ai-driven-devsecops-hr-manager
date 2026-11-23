"""Remove local password hashes and legacy browser sessions after cutover."""
from alembic import context, op
import sqlalchemy as sa

revision = "20261121_02"
down_revision = "20261121_01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    has_hashes = connection.scalar(sa.text("SELECT 1 FROM accounts WHERE password_hash IS NOT NULL LIMIT 1"))
    has_sessions = connection.scalar(sa.text("SELECT 1 FROM login_sessions LIMIT 1"))
    confirmed = context.get_x_argument(as_dictionary=True).get("confirm_credential_removal") == "true"
    if (has_hashes or has_sessions) and not confirmed:
        raise RuntimeError("Protect and validate the backup, then use -x confirm_credential_removal=true")
    op.drop_table("login_sessions")
    with op.batch_alter_table("accounts") as batch_op:
        batch_op.drop_column("password_hash")


def downgrade() -> None:
    raise RuntimeError("Credential cutover is irreversible; restore the protected pre-cutover backup")