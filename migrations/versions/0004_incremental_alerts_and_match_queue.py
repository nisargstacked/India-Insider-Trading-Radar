"""Cache per-company clusters and queue cross-exchange name candidates."""

from alembic import op
import sqlalchemy as sa


revision = "0004_incremental_alerts_and_match_queue"
down_revision = "0003_disclosure_occurrences"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "cluster_snapshots",
        sa.Column("company_key", sa.String(255), primary_key=True),
        sa.Column("alerts_json", sa.Text(), nullable=False),
        sa.Column("alert_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("latest_disclosure_date", sa.String(10)),
        sa.Column("updated_at", sa.String(40), nullable=False),
    )
    op.create_index(
        "ix_cluster_snapshots_latest_disclosure_date",
        "cluster_snapshots",
        ["latest_disclosure_date"],
    )
    op.create_table(
        "company_match_candidates",
        sa.Column("pair_key", sa.String(100), primary_key=True),
        sa.Column("left_source", sa.String(3), nullable=False),
        sa.Column("left_code", sa.String(32), nullable=False),
        sa.Column("left_name", sa.String(255), nullable=False),
        sa.Column("right_source", sa.String(3), nullable=False),
        sa.Column("right_code", sa.String(32), nullable=False),
        sa.Column("right_name", sa.String(255), nullable=False),
        sa.Column("normalized_name", sa.String(255), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.String(40), nullable=False),
        sa.Column("reviewed_at", sa.String(40)),
    )
    op.create_index(
        "ix_company_match_candidates_status",
        "company_match_candidates",
        ["status"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_company_match_candidates_status",
        table_name="company_match_candidates",
    )
    op.drop_table("company_match_candidates")
    op.drop_index(
        "ix_cluster_snapshots_latest_disclosure_date",
        table_name="cluster_snapshots",
    )
    op.drop_table("cluster_snapshots")
