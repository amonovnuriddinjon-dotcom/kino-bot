"""Sharh sifati, sahna izohlari keshi va saboqlar."""
from alembic import op
import sqlalchemy as sa

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "movie_scene_notes",
        sa.Column("movie_id", sa.Integer(), sa.ForeignKey("movies.kod", ondelete="CASCADE"), primary_key=True),
        sa.Column("notes", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "reels_quality",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("job_id", sa.Integer(), sa.ForeignKey("reels_jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("movie_id", sa.Integer(), sa.ForeignKey("movies.kod", ondelete="CASCADE"), nullable=False),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("prompt_version", sa.String(64), nullable=False, server_default="whole-movie-v1"),
        sa.Column("script", sa.Text(), nullable=True),
        sa.Column("pipeline", sa.String(64), nullable=True),
        sa.Column("owner_vote", sa.Integer(), nullable=True),
        sa.Column("owner_comment", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_reels_quality_job_id", "reels_quality", ["job_id"])
    op.create_index("ix_reels_quality_movie_id", "reels_quality", ["movie_id"])
    op.create_table(
        "reels_lessons",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("lessons", sa.Text(), nullable=False, server_default=""),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("reels_lessons")
    op.drop_index("ix_reels_quality_movie_id", table_name="reels_quality")
    op.drop_index("ix_reels_quality_job_id", table_name="reels_quality")
    op.drop_table("reels_quality")
    op.drop_table("movie_scene_notes")
