"""Store private onboarding fields without changing existing accounts."""
from alembic import op
import sqlalchemy as sa

revision = "a3f89d5681c0"
down_revision = "913aebf32a05"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("date_of_birth", sa.Date()))
    for name, length in (("phone", 10), ("gender", 20), ("province", 100), ("ward", 100), ("address", 255)):
        op.add_column("users", sa.Column(name, sa.String(length)))


def downgrade():
    for name in ("address", "ward", "province", "gender", "phone", "date_of_birth"):
        op.drop_column("users", name)
