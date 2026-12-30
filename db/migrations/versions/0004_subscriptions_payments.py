"""Pulli obuna va to'lovlar."""
from alembic import op
import sqlalchemy as sa
revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.create_table("subscriptions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.telegram_id", ondelete="CASCADE"), nullable=False),
        sa.Column("turi", sa.String(16), nullable=False),
        sa.Column("boshlanish", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tugash", sa.DateTime(timezone=True), nullable=False),
        sa.Column("eslatma_yuborilgan", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_index("ix_subscriptions_user_id", "subscriptions", ["user_id"])
    op.create_index("ix_subscriptions_tugash", "subscriptions", ["tugash"])
    op.create_table("payments",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.telegram_id", ondelete="CASCADE"), nullable=False),
        sa.Column("turi", sa.String(16), nullable=False),
        sa.Column("ref_id", sa.Integer(), nullable=True),
        sa.Column("summa", sa.Integer(), nullable=False),
        sa.Column("chek_file_id", sa.String(512), nullable=False),
        sa.Column("chek_turi", sa.String(16), nullable=False, server_default="photo"),
        sa.Column("holat", sa.String(24), nullable=False, server_default="kutilmoqda"),
        sa.Column("admin_id", sa.BigInteger(), nullable=True),
        sa.Column("rad_sababi", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("hal_qilingan", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_payments_user_id", "payments", ["user_id"])
    op.create_index("ix_payments_holat", "payments", ["holat"])

def downgrade() -> None:
    op.drop_index("ix_payments_holat", table_name="payments")
    op.drop_index("ix_payments_user_id", table_name="payments")
    op.drop_table("payments")
    op.drop_index("ix_subscriptions_tugash", table_name="subscriptions")
    op.drop_index("ix_subscriptions_user_id", table_name="subscriptions")
    op.drop_table("subscriptions")
