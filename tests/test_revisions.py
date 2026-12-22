import csv
import io

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from insider_radar.models import Base, Disclosure
from insider_radar.services.baselines import get_activity_baselines
from insider_radar.services.clusters import get_latest_clusters
from insider_radar.services.imports import import_csv

HEADERS = [
    "Security Code", "Security Name", "Name of Person", "Category of person",
    "Transaction Type ( Buy/Sale/Pledge/Revoke/Invoke)",
    "Number of Securities Acquired/Disposed/Pledge etc.",
    "Value of Securities Acquired/Disposed/Pledge etc",
    "Date of acquisition of shares/sale of shares/Date of Allotment(From date)",
    "Mode of Acquisition", "Reported to Exchange",
    "Number of Securities held Prior to acquisition/Disposed",
    "Number of Securities held Post acquisition/Disposed/Pledge etc",
]


def row(person, quantity, traded="10 Dec 2026", reported="11 Dec 2026", prior=0, post=None, mode="Market Purchase"):
    return ["500001", "ABC Ltd", person, "Promoter", "Acquisition", quantity, 1000, traded, mode,
            reported, prior, prior + quantity if post is None else post]


OTHERS = [row("B Person", 10), row("C Person", 10)]


@pytest.fixture
def sessions():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def alerts(sessions, tmp_path, *rows):
    output = io.StringIO()
    csv.writer(output).writerows([HEADERS, *rows])
    import_csv("bse.csv", output.getvalue().encode(), sessions, tmp_path)
    return get_latest_clusters(sessions)


def shares(alert):
    return {person["name"]: person["net_shares"] for person in alert["participants"]}


def test_revision_is_not_an_extra_person_and_records_are_kept(sessions, tmp_path):
    assert alerts(sessions, tmp_path, row("A Person", 100), row("A Person Revised", 100), OTHERS[0]) == []
    with sessions() as session:
        assert session.scalar(select(func.count()).select_from(Disclosure)) == 3


@pytest.mark.parametrize("original,revision,expected", [
    (row("A Person", 100), row("A Person Revised", 100, reported="15 Dec 2026"), 100),
    (row("A Person", 100, traded="9 Dec 2026"), row("A Person Revised", 100), 100),
    (row("A Person", 100), row("A Person Revised", 1), 1),
])
def test_revision_replaces_its_original(sessions, tmp_path, original, revision, expected):
    alert, = alerts(sessions, tmp_path, original, revision, *OTHERS)
    assert shares(alert) == {"A Person": expected, "B Person": 10, "C Person": 10}


def test_revision_without_an_original_still_counts(sessions, tmp_path):
    alert, = alerts(sessions, tmp_path, row("A Person Revised", 100), *OTHERS)
    assert shares(alert)["A Person"] == 100


def test_other_trades_by_the_same_person_are_kept(sessions, tmp_path):
    alert, = alerts(
        sessions, tmp_path, row("A Person", 100, prior=0), row("A Person", 100, prior=100),
        row("A Person", 7, prior=200), row("A Person Revised", 100, prior=100), *OTHERS,
    )
    assert shares(alert)["A Person"] == 207


def test_second_revision_replaces_the_first(sessions, tmp_path):
    alert, = alerts(
        sessions, tmp_path, row("A Person", 100), row("A Person Revised", 90, reported="12 Dec 2026"),
        row("A Person Revised", 80, reported="14 Dec 2026"), *OTHERS,
    )
    assert shares(alert)["A Person"] == 80


def test_revision_to_a_non_market_mode_removes_the_purchase(sessions, tmp_path):
    assert alerts(
        sessions, tmp_path, row("A Person", 100), row("A Person Revised", 100, mode="Off Market"), *OTHERS,
    ) == []


def test_baseline_does_not_count_a_revision_as_another_buyer(sessions, tmp_path):
    alerts(sessions, tmp_path, row("A Person", 100), row("A Person Revised", 100), *OTHERS)
    with sessions() as session:
        key = session.scalars(select(Disclosure.company_key)).first()
    baseline = get_activity_baselines([{"company_key": key, "window_start": "2026-12-20"}], sessions)
    assert baseline[key]["prior_365d_peak_buyers"] == 3


def test_nse_xbrl_revised_flag_replaces_the_original(sessions, tmp_path):
    def filing(person, quantity, revised):
        facts = {
            "NameOfThePerson": person, "SecuritiesAcquiredOrDisposedNumberOfSecurity": quantity,
            "SecuritiesAcquiredOrDisposedTransactionType": "Buy", "ModeOfAcquisitionOrDisposal": "Market Purchase",
            "DateOfAllotmentAdviceOrAcquisitionOfSharesOrSaleOfSharesSpecifyFromDate": "2026-12-10",
            "SecuritiesHeldPriorToAcquisitionOrDisposalNumberOfSecurity": 0,
        }
        main = {"Symbol": "ABC", "NameOfTheCompany": "ABC", "DateOfFiling": "2026-12-11", "RevisedFilling": revised}
        tags = "".join('<{0} contextRef="{1}">{2}</{0}>'.format(tag, context, value)
                       for context, group in (("MainI", main), ("Disclosure1", facts)) for tag, value in group.items())
        return "<x>{}</x>".format(tags).encode()

    for person, quantity, revised in (("A", 100, "false"), ("A", 90, "true"), ("B", 10, "false"), ("C", 10, "false")):
        import_csv("a.xml", filing(person, quantity, revised), sessions, tmp_path)
    alert, = get_latest_clusters(sessions)
    assert shares(alert) == {"A": 90, "B": 10, "C": 10}
