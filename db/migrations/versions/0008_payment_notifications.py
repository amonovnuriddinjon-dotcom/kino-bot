"""To'lov cheklarini adminlarga ishonchli yetkazish navbati."""
from alembic import op
import sqlalchemy as sa

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "admin_payment_notifications",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("payment_id", sa.Integer(), sa.ForeignKey("payments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("admin_id", sa.BigInteger(), nullable=False),
        sa.Column("holat", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("payment_id", "admin_id", name="uq_payment_notification_admin"),
    )
    op.create_index("ix_admin_payment_notifications_payment_id", "admin_payment_notifications", ["payment_id"])
    op.create_index("ix_admin_payment_notifications_admin_id", "admin_payment_notifications", ["admin_id"])
    op.create_index("ix_admin_payment_notifications_holat", "admin_payment_notifications", ["holat"])


def downgrade() -> None:
    op.drop_index("ix_admin_payment_notifications_holat", table_name="admin_payment_notifications")
    op.drop_index("ix_admin_payment_notifications_admin_id", table_name="admin_payment_notifications")
    op.drop_index("ix_admin_payment_notifications_payment_id", table_name="admin_payment_notifications")
    op.drop_table("admin_payment_notifications")
