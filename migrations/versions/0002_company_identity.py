"""Add canonical companies and exchange-code aliases."""

from alembic import op
import sqlalchemy as sa


revision = "0002_company_identity"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "companies",
        sa.Column("company_key", sa.String(255), primary_key=True),
        sa.Column("display_name", sa.String(255), nullable=False),
        sa.Column("isin", sa.String(12), nullable=True),
        sa.Column("created_at", sa.String(40), nullable=False),
    )
    op.create_index("ix_companies_isin", "companies", ["isin"], unique=True)
    op.create_table(
        "company_aliases",
        sa.Column("source", sa.String(3), primary_key=True),
        sa.Column("source_code", sa.String(32), primary_key=True),
        sa.Column("company_key", sa.String(255), sa.ForeignKey("companies.company_key"), nullable=False),
        sa.Column("observed_name", sa.String(255)),
        sa.Column("link_method", sa.String(24), nullable=False, server_default="exchange_code"),
    )
    op.create_index("ix_company_aliases_company_key", "company_aliases", ["company_key"])


def downgrade() -> None:
    op.drop_index("ix_company_aliases_company_key", table_name="company_aliases")
    op.drop_table("company_aliases")
    op.drop_index("ix_companies_isin", table_name="companies")
    op.drop_table("companies")
