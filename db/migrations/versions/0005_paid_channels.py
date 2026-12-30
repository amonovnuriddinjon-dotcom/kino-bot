"""Pulli majburiy kanallar va vaqtinchalik bandlar."""
from alembic import op
import sqlalchemy as sa

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.add_column("channels", sa.Column("owner_id", sa.BigInteger(), nullable=True))
    op.add_column("channels", sa.Column("boshlanish", sa.DateTime(timezone=True), nullable=True))
    op.add_column("channels", sa.Column("tugash", sa.DateTime(timezone=True), nullable=True))
    op.add_column("channels", sa.Column("eslatma_yuborilgan", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_index("ix_channels_owner_id", "channels", ["owner_id"])
    op.create_index("ix_channels_tugash", "channels", ["tugash"])
    op.create_table(
        "channel_requests",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("user_id", sa.BigInteger(), sa.ForeignKey("users.telegram_id", ondelete="CASCADE"), nullable=False),
        sa.Column("chat_id", sa.BigInteger(), nullable=True),
        sa.Column("nom", sa.String(255), nullable=False),
        sa.Column("havola", sa.String(512), nullable=False, server_default=""),
        sa.Column("holat", sa.String(24), nullable=False, server_default="band"),
        sa.Column("reserved_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_channel_requests_user_id", "channel_requests", ["user_id"])
    op.create_index("ix_channel_requests_chat_id", "channel_requests", ["chat_id"])
    op.create_index("ix_channel_requests_holat", "channel_requests", ["holat"])
    op.create_index("ix_channel_requests_reserved_until", "channel_requests", ["reserved_until"])

def downgrade() -> None:
    op.drop_index("ix_channel_requests_reserved_until", table_name="channel_requests")
    op.drop_index("ix_channel_requests_holat", table_name="channel_requests")
    op.drop_index("ix_channel_requests_chat_id", table_name="channel_requests")
    op.drop_index("ix_channel_requests_user_id", table_name="channel_requests")
    op.drop_table("channel_requests")
    op.drop_index("ix_channels_tugash", table_name="channels")
    op.drop_index("ix_channels_owner_id", table_name="channels")
    op.drop_column("channels", "eslatma_yuborilgan")
    op.drop_column("channels", "tugash")
    op.drop_column("channels", "boshlanish")
    op.drop_column("channels", "owner_id")
