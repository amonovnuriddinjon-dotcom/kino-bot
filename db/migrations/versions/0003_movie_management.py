"""Serial va kino postlari uchun kengaytirilgan maydonlar."""
from alembic import op
import sqlalchemy as sa
revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.create_table("series",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("nom", sa.String(255), nullable=False, unique=True))
    op.add_column("movies", sa.Column("post_msg_id", sa.Integer(), nullable=True))
    op.add_column("movies", sa.Column("series_id", sa.Integer(), nullable=True))
    op.add_column("movies", sa.Column("qism", sa.Integer(), nullable=True))
    op.add_column("movies", sa.Column("huquq_holati", sa.String(32), nullable=False, server_default="own_content"))
    op.create_foreign_key("fk_movies_series_id_series", "movies", "series", ["series_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_movies_series_qism", "movies", ["series_id", "qism"])

def downgrade() -> None:
    op.drop_index("ix_movies_series_qism", table_name="movies")
    op.drop_constraint("fk_movies_series_id_series", "movies", type_="foreignkey")
    op.drop_column("movies", "huquq_holati")
    op.drop_column("movies", "qism")
    op.drop_column("movies", "series_id")
    op.drop_column("movies", "post_msg_id")
    op.drop_table("series")
