"""Reklama va yuborish navbati."""
from alembic import op
import sqlalchemy as sa

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ads",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.telegram_id", ondelete="CASCADE"), nullable=False),
        sa.Column("ombor_msg_id", sa.Integer(), nullable=False),
        sa.Column("holat", sa.String(24), nullable=False, server_default="kutilmoqda"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_ads_user_id", "ads", ["user_id"])
    op.create_table(
        "broadcasts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("turi", sa.String(16), nullable=False),
        sa.Column("ad_id", sa.Integer(), sa.ForeignKey("ads.id", ondelete="CASCADE"), nullable=True),
        sa.Column("ombor_msg_id", sa.Integer(), nullable=False),
        sa.Column("vaqt", sa.DateTime(timezone=True), nullable=False),
        sa.Column("holat", sa.String(24), nullable=False, server_default="kutilmoqda"),
        sa.Column("last_user_id", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("yetdi", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("yetmadi", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("boshlandi", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_broadcasts_ad_id", "broadcasts", ["ad_id"])
    op.create_index("ix_broadcasts_vaqt", "broadcasts", ["vaqt"])
    op.create_index("ix_broadcasts_holat", "broadcasts", ["holat"])


def downgrade() -> None:
    op.drop_table("broadcasts")
    op.drop_table("ads")
