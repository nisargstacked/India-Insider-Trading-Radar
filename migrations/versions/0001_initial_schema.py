"""Initial disclosure and import provenance schema."""

from alembic import op
import sqlalchemy as sa


revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "import_runs",
        sa.Column("file_sha256", sa.String(64), primary_key=True),
        sa.Column("source", sa.String(3), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("imported_at", sa.String(40), nullable=False),
        sa.Column("total_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("added_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duplicate_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("incomplete_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("missing_mode_rows", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ix_import_runs_source", "import_runs", ["source"])

    op.create_table(
        "disclosures",
        sa.Column("record_hash", sa.String(64), primary_key=True),
        sa.Column("import_file_sha256", sa.String(64), sa.ForeignKey("import_runs.file_sha256"), nullable=False),
        sa.Column("source", sa.String(3), nullable=False),
        sa.Column("source_code", sa.String(32)),
        sa.Column("company_name", sa.String(255)),
        sa.Column("company_key", sa.String(255), nullable=False),
        sa.Column("person_name", sa.String(255)),
        sa.Column("person_key", sa.String(255)),
        sa.Column("category", sa.String(255)),
        sa.Column("transaction_type", sa.String(100)),
        sa.Column("side", sa.String(16)),
        sa.Column("mode", sa.String(100)),
        sa.Column("mode_key", sa.String(100)),
        sa.Column("trade_date", sa.Date()),
        sa.Column("disclosure_date", sa.String(10)),
        sa.Column("disclosure_time", sa.String(8)),
        sa.Column("disclosure_precision", sa.String(16)),
        sa.Column("quantity", sa.Integer()),
        sa.Column("value", sa.Numeric(20, 2)),
        sa.Column("source_row", sa.Integer(), nullable=False),
        sa.Column("xbrl_link", sa.Text()),
        sa.Column("raw_json", sa.Text(), nullable=False),
    )
    for column in ("import_file_sha256", "source", "company_key", "person_key", "trade_date", "disclosure_date"):
        op.create_index(f"ix_disclosures_{column}", "disclosures", [column])


def downgrade() -> None:
    op.drop_table("disclosures")
    op.drop_index("ix_import_runs_source", table_name="import_runs")
    op.drop_table("import_runs")
