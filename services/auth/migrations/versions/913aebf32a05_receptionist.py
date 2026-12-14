"""Add receptionist accounts scoped to one Catalog branch."""
from alembic import op
import sqlalchemy as sa

revision = "913aebf32a05"
down_revision = "1522999f3520"
branch_labels = None
depends_on = None


def upgrade():
    # PostgreSQL requires committing the enum change before a constraint uses it.
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE roleenum ADD VALUE IF NOT EXISTS 'RECEPTIONIST'")
    op.add_column("users", sa.Column("branch_id", sa.String(36)))
    op.create_check_constraint("ck_users_reception_branch", "users",
                               "(role = 'RECEPTIONIST' AND branch_id IS NOT NULL) OR "
                               "(role <> 'RECEPTIONIST' AND branch_id IS NULL)")


def downgrade():
    raise RuntimeError("Receptionist accounts require this revision; restore a backup for rollback.")
