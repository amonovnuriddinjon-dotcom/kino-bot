"""Majburiy kanallar va kino yetkazish jadvallari."""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "channels",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("chat_id", sa.BigInteger(), nullable=False, unique=True),
        sa.Column("nom", sa.String(255), nullable=False),
        sa.Column("havola", sa.String(512), nullable=False),
        sa.Column("tartib", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("doimiy", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("holat", sa.String(32), nullable=False, server_default="faol"),
    )
    op.create_table(
        "movies",
        sa.Column("kod", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("nom", sa.String(255), nullable=False),
        sa.Column("ombor_msg_id", sa.Integer(), nullable=False),
        sa.Column("holat", sa.String(32), nullable=False, server_default="faol"),
        sa.Column("sorov_soni", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("movies")
    op.drop_table("channels")
