from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from insider_radar.models import Base, CompanyAlias, Disclosure, DisclosureOccurrence
from insider_radar.services.imports import import_csv


BSE_CSV = """Security Code,Security Name,Name of Person,Category of person,Number of Securities Acquired/Disposed/Pledge etc.,Value of Securities Acquired/Disposed/Pledge etc,Transaction Type (Buy/Sale/Pledge/Revoke/Invoke),Date of acquisition of shares/sale of shares/Date of Allotment(From date),Mode of Acquisition,Reported to Exchange
500001,ABC Limited,A Person,Director,"1,250",25000,Buy,17-Aug-2026,Market Purchase,18-Aug-2026
"""


def test_import_is_idempotent_and_keeps_source_row(tmp_path):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    raw_dir = tmp_path / "raw"

    first = import_csv("bse.csv", BSE_CSV.encode(), sessions, raw_dir)
    second = import_csv("bse.csv", BSE_CSV.encode(), sessions, raw_dir)
    third = import_csv("bse-copy.csv", b"\xef\xbb\xbf" + BSE_CSV.encode(), sessions, raw_dir)

    assert first["status"] == "imported"
    assert first["added"] == 1
    assert first["duplicates"] == 0
    assert second["status"] == "already imported"
    assert third["status"] == "imported"
    assert third["added"] == 0
    assert third["duplicates"] == 1
    assert len(list((raw_dir / "bse").glob("*.csv"))) == 2

    with sessions() as session:
        record = session.scalars(select(Disclosure)).one()
        assert record.source == "BSE"
        assert record.source_row == 2
        assert record.company_name == "ABC Limited"
        alias = session.get(CompanyAlias, ("BSE", "500001"))
        assert alias.company_key == record.company_key
        assert alias.link_method == "exchange_code"
        occurrences = session.scalars(select(DisclosureOccurrence)).all()
        assert len(occurrences) == 2
        assert len({item.import_file_sha256 for item in occurrences}) == 2
        assert {item.source_row for item in occurrences} == {2}
