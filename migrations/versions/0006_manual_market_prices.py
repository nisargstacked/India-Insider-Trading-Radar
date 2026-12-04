"""Store manually imported daily price and benchmark context."""
from alembic import op
import sqlalchemy as sa

revision = "0006_manual_market_prices"
down_revision = "0005_manual_context_events"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "market_prices",
        sa.Column("price_key", sa.String(64), primary_key=True),
        sa.Column("company_key", sa.String(255), sa.ForeignKey("companies.company_key"), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("close_price", sa.Numeric(20, 4), nullable=False),
        sa.Column("nifty50_close", sa.Numeric(20, 4)),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("source_row", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.String(40), nullable=False),
    )
    op.create_index("ix_market_prices_company_key", "market_prices", ["company_key"])
    op.create_index("ix_market_prices_trade_date", "market_prices", ["trade_date"])


def downgrade() -> None:
    op.drop_index("ix_market_prices_trade_date", table_name="market_prices")
    op.drop_index("ix_market_prices_company_key", table_name="market_prices")
    op.drop_table("market_prices")
