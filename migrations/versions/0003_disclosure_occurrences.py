"""Keep every source-file row for deduplicated disclosures."""

from alembic import op
import sqlalchemy as sa


revision = "0003_disclosure_occurrences"
down_revision = "0002_company_identity"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "disclosure_occurrences",
        sa.Column(
            "record_hash",
            sa.String(64),
            sa.ForeignKey("disclosures.record_hash"),
            primary_key=True,
        ),
        sa.Column(
            "import_file_sha256",
            sa.String(64),
            sa.ForeignKey("import_runs.file_sha256"),
            primary_key=True,
        ),
        sa.Column("source_row", sa.Integer(), primary_key=True),
    )
    op.execute(
        """
        INSERT INTO disclosure_occurrences (record_hash, import_file_sha256, source_row)
        SELECT record_hash, import_file_sha256, source_row FROM disclosures
        """
    )
    op.create_index(
        "ix_disclosure_occurrences_file_row",
        "disclosure_occurrences",
        ["import_file_sha256", "source_row"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_disclosure_occurrences_file_row",
        table_name="disclosure_occurrences",
    )
    op.drop_table("disclosure_occurrences")
