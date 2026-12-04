"""Store manually imported company context events."""
from alembic import op
import sqlalchemy as sa

revision = "0005_manual_context_events"
down_revision = "0004_incremental_alerts_and_match_queue"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "context_events",
        sa.Column("context_key", sa.String(64), primary_key=True),
        sa.Column("company_key", sa.String(255), sa.ForeignKey("companies.company_key"), nullable=False),
        sa.Column("event_date", sa.Date(), nullable=False),
        sa.Column("event_type", sa.String(100), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("source_url", sa.Text()),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("source_row", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.String(40), nullable=False),
    )
    op.create_index("ix_context_events_company_key", "context_events", ["company_key"])
    op.create_index("ix_context_events_event_date", "context_events", ["event_date"])


def downgrade() -> None:
    op.drop_index("ix_context_events_event_date", table_name="context_events")
    op.drop_index("ix_context_events_company_key", table_name="context_events")
    op.drop_table("context_events")
