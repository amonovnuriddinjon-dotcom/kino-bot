"""Reels worker, transkript va Telethon sessiyasi."""
from alembic import op
import sqlalchemy as sa

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("movies", sa.Column("source_url", sa.Text(), nullable=True))
    op.create_table(
        "transcripts",
        sa.Column("movie_id", sa.Integer(), sa.ForeignKey("movies.kod", ondelete="CASCADE"), primary_key=True),
        sa.Column("segments", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "reels_jobs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("movie_id", sa.Integer(), sa.ForeignKey("movies.kod", ondelete="CASCADE"), nullable=False),
        sa.Column("turi", sa.String(24), nullable=False),
        sa.Column("holat", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("payload", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("worker_id", sa.String(128), nullable=True),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_reels_jobs_movie_id", "reels_jobs", ["movie_id"])
    op.create_index("ix_reels_jobs_holat", "reels_jobs", ["holat"])
    op.create_index("ix_reels_jobs_locked_until", "reels_jobs", ["locked_until"])
    op.create_table(
        "worker_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("session_string", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("worker_sessions")
    op.drop_index("ix_reels_jobs_locked_until", table_name="reels_jobs")
    op.drop_index("ix_reels_jobs_holat", table_name="reels_jobs")
    op.drop_index("ix_reels_jobs_movie_id", table_name="reels_jobs")
    op.drop_table("reels_jobs")
    op.drop_table("transcripts")
    op.drop_column("movies", "source_url")
