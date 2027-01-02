"""Original film title and year for plot lookup."""
from alembic import op
import sqlalchemy as sa

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("movies", sa.Column("original_title", sa.String(255), nullable=True))
    op.add_column("movies", sa.Column("original_year", sa.String(8), nullable=True))


def downgrade() -> None:
    op.drop_column("movies", "original_year")
    op.drop_column("movies", "original_title")
