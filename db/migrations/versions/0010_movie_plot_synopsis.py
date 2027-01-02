"""Wikipedia syujet keshi."""
from alembic import op
import sqlalchemy as sa

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "movie_plot_synopsis",
        sa.Column("movie_id", sa.Integer(), sa.ForeignKey("movies.kod", ondelete="CASCADE"), primary_key=True),
        sa.Column("lang", sa.String(8), nullable=False, server_default=""),
        sa.Column("page", sa.String(255), nullable=False, server_default=""),
        sa.Column("plot", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("movie_plot_synopsis")
