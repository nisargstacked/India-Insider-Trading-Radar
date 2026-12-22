import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from insider_radar.models import Base, Disclosure
from insider_radar.services.imports import import_csv


def disclosure(number, person, quantity, side="Buy", mode="Market Purchase"):
    context = 'contextRef="Disclosure{}"'.format(number)
    return """
<c:CategoryOfPerson {0}>Promoter</c:CategoryOfPerson>
<c:NameOfThePerson {0}>{1}</c:NameOfThePerson>
<c:SecuritiesAcquiredOrDisposedNumberOfSecurity {0}>{2}</c:SecuritiesAcquiredOrDisposedNumberOfSecurity>
<c:SecuritiesAcquiredOrDisposedValueOfSecurity {0}>12612600</c:SecuritiesAcquiredOrDisposedValueOfSecurity>
<c:SecuritiesAcquiredOrDisposedTransactionType {0}>{3}</c:SecuritiesAcquiredOrDisposedTransactionType>
<c:DateOfAllotmentAdviceOrAcquisitionOfSharesOrSaleOfSharesSpecifyFromDate {0}>2026-12-21</c:DateOfAllotmentAdviceOrAcquisitionOfSharesOrSaleOfSharesSpecifyFromDate>
<c:ModeOfAcquisitionOrDisposal {0}>{4}</c:ModeOfAcquisitionOrDisposal>""".format(context, person, quantity, side, mode)


def filing(*disclosures, symbol="ABC"):
    return """<?xml version="1.0" encoding="UTF-8"?><!--PIT V2.0-->
<xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:c="http://www.bseindia.com/xbrl/co/2017-09-15/in-bse-co">
<c:ScripCode contextRef="MainI">500001</c:ScripCode><c:Symbol contextRef="MainI">{}</c:Symbol>
<c:NameOfTheCompany contextRef="MainI">ABC LIMITED</c:NameOfTheCompany>
<c:DateOfFiling contextRef="MainI">2026-12-22</c:DateOfFiling>{}
</xbrli:xbrl>""".format(symbol, "".join(disclosures)).encode()


NAME = "IT_24042_WebXMLFile_20261222_192853858.xml"


@pytest.fixture
def sessions():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def test_each_disclosure_in_a_filing_becomes_a_record(sessions, tmp_path):
    content = filing(disclosure(1, "A Person", 336000), disclosure(2, "B Person", 50, "Sell", "Market Sale"))
    result = import_csv(NAME, content, sessions, tmp_path)
    assert (result["source"], result["added"], result["incomplete"]) == ("NSE", 2, 0)
    assert import_csv(NAME, content, sessions, tmp_path)["status"] == "already imported"

    with sessions() as session:
        first, second = session.scalars(select(Disclosure).order_by(Disclosure.source_row)).all()
    assert (first.source_row, second.source_row) == (1, 2)
    assert (first.source_code, first.company_name, first.person_name) == ("ABC", "ABC LIMITED", "A Person")
    assert (first.side, first.quantity, first.value, first.mode_key) == ("buy", 336000, 12612600, "market purchase")
    assert first.trade_date.isoformat() == "2026-12-21"
    assert (first.disclosure_date, first.disclosure_time) == ("2026-12-22", "19:28:53")
    assert first.xbrl_link == "https://nsearchives.nseindia.in/corporate/xbrl/" + NAME
    assert (second.side, second.quantity) == ("sell", 50)


def test_renamed_file_falls_back_to_filing_date(sessions, tmp_path):
    import_csv("saved.xml", filing(disclosure(1, "A Person", 10)), sessions, tmp_path)
    with sessions() as session:
        record = session.scalars(select(Disclosure)).one()
    assert (record.disclosure_date, record.disclosure_time, record.xbrl_link) == ("2026-12-22", None, "")


@pytest.mark.parametrize("content", [
    b"<html><body>Resource not found<br></body>",
    filing(),
    filing(disclosure(1, "A Person", 10), symbol="NOTLISTED"),
])
def test_unusable_xml_is_rejected_without_an_import_run(sessions, tmp_path, content):
    with pytest.raises(ValueError):
        import_csv(NAME, content, sessions, tmp_path)
    assert not list(tmp_path.iterdir())
