from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy import Date, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class ImportRun(Base):
    __tablename__ = "import_runs"

    file_sha256: Mapped[str] = mapped_column(String(64), primary_key=True)
    source: Mapped[str] = mapped_column(String(3), nullable=False, index=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    imported_at: Mapped[str] = mapped_column(String(40), nullable=False)
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    added_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicate_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    incomplete_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    missing_mode_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class DisclosureOccurrence(Base):
    __tablename__ = "disclosure_occurrences"

    record_hash: Mapped[str] = mapped_column(
        ForeignKey("disclosures.record_hash"), primary_key=True
    )
    import_file_sha256: Mapped[str] = mapped_column(
        ForeignKey("import_runs.file_sha256"), primary_key=True
    )
    source_row: Mapped[int] = mapped_column(Integer, primary_key=True)


class Company(Base):
    __tablename__ = "companies"

    company_key: Mapped[str] = mapped_column(String(255), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    isin: Mapped[Optional[str]] = mapped_column(String(12), unique=True, index=True)
    created_at: Mapped[str] = mapped_column(String(40), nullable=False)


class CompanyAlias(Base):
    __tablename__ = "company_aliases"

    source: Mapped[str] = mapped_column(String(3), primary_key=True)
    source_code: Mapped[str] = mapped_column(String(32), primary_key=True)
    company_key: Mapped[str] = mapped_column(ForeignKey("companies.company_key"), nullable=False, index=True)
    observed_name: Mapped[Optional[str]] = mapped_column(String(255))
    link_method: Mapped[str] = mapped_column(String(24), nullable=False, default="exchange_code")


class Disclosure(Base):
    __tablename__ = "disclosures"

    record_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    import_file_sha256: Mapped[str] = mapped_column(
        ForeignKey("import_runs.file_sha256"), nullable=False, index=True
    )
    source: Mapped[str] = mapped_column(String(3), nullable=False, index=True)
    source_code: Mapped[Optional[str]] = mapped_column(String(32))
    company_name: Mapped[Optional[str]] = mapped_column(String(255))
    company_key: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    person_name: Mapped[Optional[str]] = mapped_column(String(255))
    person_key: Mapped[Optional[str]] = mapped_column(String(255), index=True)
    category: Mapped[Optional[str]] = mapped_column(String(255))
    transaction_type: Mapped[Optional[str]] = mapped_column(String(100))
    side: Mapped[Optional[str]] = mapped_column(String(16))
    mode: Mapped[Optional[str]] = mapped_column(String(100))
    mode_key: Mapped[Optional[str]] = mapped_column(String(100))
    trade_date: Mapped[Optional[date]] = mapped_column(Date, index=True)
    disclosure_date: Mapped[Optional[str]] = mapped_column(String(10), index=True)
    disclosure_time: Mapped[Optional[str]] = mapped_column(String(8))
    disclosure_precision: Mapped[Optional[str]] = mapped_column(String(16))
    quantity: Mapped[Optional[int]] = mapped_column(Integer)
    value: Mapped[Optional[Decimal]] = mapped_column(Numeric(20, 2))
    source_row: Mapped[int] = mapped_column(Integer, nullable=False)
    xbrl_link: Mapped[Optional[str]] = mapped_column(Text)
    raw_json: Mapped[str] = mapped_column(Text, nullable=False)
