"""Read one NSE Regulation 7(2) XBRL filing as rows of the older NSE CSV export."""
from datetime import datetime
import re
from typing import Dict, List
from xml.etree import ElementTree

ARCHIVE_URL = "https://nsearchives.nseindia.in/corporate/xbrl/"
# NSE CSV column -> XBRL tag. The original tags are also kept, for provenance.
COLUMNS = {
    "SYMBOL": "Symbol",
    "COMPANY": "NameOfTheCompany",
    "NAME OF THE ACQUIRER/DISPOSER": "NameOfThePerson",
    "CATEGORY OF PERSON": "CategoryOfPerson",
    "NO. OF SECURITIES (ACQUIRED/DISPOSED)": "SecuritiesAcquiredOrDisposedNumberOfSecurity",
    "VALUE OF SECURITY (ACQUIRED/DISPOSED)": "SecuritiesAcquiredOrDisposedValueOfSecurity",
    "ACQUISITION/DISPOSAL TRANSACTION TYPE": "SecuritiesAcquiredOrDisposedTransactionType",
    "DATE OF ALLOTMENT/ACQUISITION FROM": "DateOfAllotmentAdviceOrAcquisitionOfSharesOrSaleOfSharesSpecifyFromDate",
    "MODE OF ACQUISITION": "ModeOfAcquisitionOrDisposal",
}


def _broadcast_time(filename: str, filing_date: str) -> str:
    """The broadcast time is only in NSE's file name; the filing itself has just a date."""
    stamp = re.search(r"_(\d{8}_\d{6})\d{3}", filename)
    try:
        return datetime.strptime(stamp.group(1), "%Y%m%d_%H%M%S").strftime("%d-%b-%Y %H:%M:%S")
    except (AttributeError, ValueError):
        return filing_date


def read_filing(filename: str, content: bytes) -> List[Dict[str, str]]:
    try:
        root = ElementTree.fromstring(content)
    except ElementTree.ParseError as exc:
        raise ValueError("This is not a readable XBRL (.xml) filing.") from exc

    contexts: Dict[str, Dict[str, str]] = {}
    for element in root:
        if element.get("contextRef"):
            tag = element.tag.rpartition("}")[2]
            contexts.setdefault(element.get("contextRef"), {})[tag] = (element.text or "").strip()

    company = next((facts for facts in contexts.values() if "NameOfTheCompany" in facts), {})
    people = [facts for facts in contexts.values() if facts.get("NameOfThePerson")]
    if not people:
        raise ValueError("No insider disclosures found. Choose an NSE Regulation 7(2) XBRL filing.")
    if company.get("Symbol", "").upper() in {"", "NOTLISTED"}:
        raise ValueError("This filing has no NSE symbol.")

    published = {
        "BROADCAST DATE AND TIME": _broadcast_time(filename, company.get("DateOfFiling", "")),
        "XBRL": ARCHIVE_URL + filename if re.fullmatch(r"IT_\w+\.xml", filename) else "",
    }
    rows = []
    for person in people:
        facts = {**company, **person}
        rows.append({**facts, **published, **{column: facts.get(tag, "") for column, tag in COLUMNS.items()}})
    return rows
