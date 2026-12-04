import json
from pathlib import Path
from urllib.parse import urlparse

import streamlit as st

from insider_radar.db import SessionLocal
from insider_radar.services.clusters import get_latest_clusters
from insider_radar.services.company_identity import (
    get_company_identity,
    link_company_alias,
)
from insider_radar.services.imports import (
    get_coverage,
    get_import_history,
    get_stats,
    import_csv,
)
from insider_radar.services.search import search_disclosures


ROOT = Path(__file__).resolve().parents[2]


def _is_exchange_url(value):
    host = urlparse(value).hostname or ""
    return urlparse(value).scheme == "https" and any(
        host == domain or host.endswith("." + domain)
        for domain in ("nseindia.com", "bseindia.com")
    )
EXISTING_DATA = ROOT / "datasetnsebse"


def _show_import_results(results):
    for result in results:
        if result.get("status") == "error":
            st.error("{}: {}".format(result["filename"], result["message"]))
        elif result["status"] == "already imported":
            st.info("{}: file already imported; no changes.".format(result["filename"]))
        else:
            st.success(
                "{} · {}: {:,} rows, {:,} new, {:,} duplicates, "
                "{:,} incomplete, {:,} missing mode".format(
                    result["source"],
                    result["filename"],
                    result["rows"],
                    result["added"],
                    result["duplicates"],
                    result["incomplete"],
                    result["missing_mode"],
                )
            )


def _show_import_page():
    st.subheader("Import disclosures")
    st.caption(
        "Manual imports only. The original CSV is archived, and every stored row "
        "keeps its source filename and row number."
    )

    if EXISTING_DATA.exists():
        existing_files = sorted(EXISTING_DATA.glob("*.csv"))
        if existing_files and st.button(
            "Import CSVs from project folder ({})".format(len(existing_files))
        ):
            results = []
            progress = st.progress(0)
            for index, path in enumerate(existing_files, start=1):
                try:
                    results.append(import_csv(path.name, path.read_bytes()))
                except Exception as exc:
                    results.append({"filename": path.name, "status": "error", "message": str(exc)})
                progress.progress(index / len(existing_files))
            _show_import_results(results)

    uploads = st.file_uploader(
        "Or select NSE/BSE CSV exports",
        type=["csv"],
        accept_multiple_files=True,
    )
    if uploads and st.button("Import selected files"):
        results = []
        for upload in uploads:
            try:
                results.append(import_csv(upload.name, upload.getvalue()))
            except Exception as exc:
                results.append({"filename": upload.name, "status": "error", "message": str(exc)})
        _show_import_results(results)

    history = get_import_history()
    if history:
        with st.expander("Import history"):
            st.dataframe(history, hide_index=True, width="stretch")


def _show_disclosure_page():
    st.subheader("Disclosure feed")
    query = st.text_input("Search company, exchange code, or person")
    left, center, right = st.columns(3)
    source_label = left.selectbox("Exchange", ("All", "NSE", "BSE"))
    side_label = center.selectbox("Trade side", ("All", "Buy", "Sell"))
    page = right.number_input("Page", min_value=1, value=1, step=1)

    date_left, date_right = st.columns(2)
    from_date = date_left.date_input("Trade date from", value=None)
    to_date = date_right.date_input("Trade date to", value=None)
    if from_date and to_date and from_date > to_date:
        st.error("The start date must be before the end date.")
        return

    result = search_disclosures(
        query=query,
        source=None if source_label == "All" else source_label,
        side=None if side_label == "All" else side_label.lower(),
        from_date=from_date,
        to_date=to_date,
        limit=50,
        offset=(int(page) - 1) * 50,
    )
    records = result["records"]
    total = result["total"]
    st.caption("Showing {}–{} of {:,} matching disclosures.".format(
        (int(page) - 1) * 50 + 1 if total else 0,
        min(int(page) * 50, total),
        total,
    ))
    if not records:
        st.info("No disclosures match these filters.")
        return

    st.dataframe(
        [
            {
                "Disclosure date": record["disclosure_date"] or "Unknown",
                "Trade date": record["trade_date"] or "Unknown",
                "Exchange": record["source"],
                "Company": record["company"] or "Unknown",
                "Code": record["company_code"] or "—",
                "Person": record["person"] or "Unknown",
                "Category": record["category"] or "—",
                "Side": record["side"] or "Unknown",
                "Mode": record["mode"] or "Unknown",
                "Shares": record["quantity"],
                "Reported value (₹)": record["value"],
            }
            for record in records
        ],
        hide_index=True,
        width="stretch",
    )

    by_hash = {record["record_hash"]: record for record in records}
    labels = {
        record["record_hash"]: "{} · {} · {} · {}".format(
            record["disclosure_date"] or "Unknown date",
            record["company"] or "Unknown company",
            record["person"] or "Unknown person",
            record["source"],
        )
        for record in records
    }
    selected_hash = st.selectbox(
        "Disclosure evidence",
        options=list(by_hash),
        format_func=lambda record_hash: labels[record_hash],
    )
    selected = by_hash[selected_hash]
    origins = selected["provenance"] or [{
        "source": selected["source"],
        "filename": selected["filename"],
        "source_row": selected["source_row"],
    }]
    st.write(
        "Source locations: " + " · ".join(
            "{} · {} · row {}".format(
                origin["source"], origin["filename"], origin["source_row"]
            )
            for origin in origins
        )
    )
    st.caption("Time precision: {}".format(selected["disclosure_precision"] or "unknown"))
    if _is_exchange_url(selected["filing_link"]):
        st.link_button("Open exchange filing", selected["filing_link"])
    with st.expander("Original source fields"):
        st.json(json.loads(selected["raw_json"]))


def _show_company_identity_page():
    st.subheader("Company identity")
    st.caption(
        "Same-name listings stay separate by default. Link a listing only when you "
        "have a reliable match, such as an ISIN or verified exchange record."
    )
    identity = get_company_identity(SessionLocal)
    aliases = identity["aliases"]
    companies = identity["companies"]
    if not aliases:
        st.info("Import disclosures first; exchange-code aliases will appear here.")
        return

    alias_query = st.text_input("Find a listing by name, exchange code, or current company key")
    matches = [
        item for item in aliases
        if not alias_query
        or alias_query.casefold() in "{} {} {} {}".format(
            item["company_name"], item["source_code"], item["company_key"], item["source"]
        ).casefold()
    ]
    st.caption("{} matching listings · showing at most 50.".format(len(matches)))
    st.dataframe(
        [
            {
                "Exchange": alias["source"],
                "Listing code": alias["source_code"],
                "Reported name": alias["company_name"],
                "Canonical company": alias["company_key"],
                "Match method": alias["link_method"],
                "ISIN": alias["isin"] or "Not available",
            }
            for alias in matches[:50]
        ],
        hide_index=True,
        width="stretch",
    )
    if not companies:
        return

    alias_keys = ["{}:{}".format(item["source"], item["source_code"]) for item in matches[:100]]
    alias_lookup = {
        "{}:{}".format(item["source"], item["source_code"]): item for item in matches[:100]
    }
    target_query = st.text_input("Find the canonical company to link to")
    target_matches = [
        item for item in companies
        if target_query
        and target_query.casefold() in "{} {}".format(
            item["display_name"], item["company_key"]
        ).casefold()
    ][:100]
    if not alias_query or not alias_keys or not target_matches:
        st.info("Search for a listing and a canonical company to enable manual linking.")
        return

    company_keys = [item["company_key"] for item in target_matches]
    company_lookup = {item["company_key"]: item for item in target_matches}
    st.markdown("#### Manually link a listing")
    st.caption("This changes the canonical company key on that listing’s existing disclosure rows.")
    with st.form("manual_company_link"):
        selected_alias = st.selectbox(
            "Listing to link",
            alias_keys,
            format_func=lambda key: "{} · {} · {}".format(
                key, alias_lookup[key]["company_name"], alias_lookup[key]["company_key"]
            ),
        )
        selected_company = st.selectbox(
            "Canonical company",
            company_keys,
            format_func=lambda key: "{} · {}".format(
                company_lookup[key]["display_name"], key
            ),
        )
        submitted = st.form_submit_button("Link listing")
    if submitted:
        alias = alias_lookup[selected_alias]
        if alias["company_key"] == selected_company:
            st.info("This listing already uses that canonical company.")
        else:
            with SessionLocal.begin() as session:
                link_company_alias(
                    session,
                    alias["source"],
                    alias["source_code"],
                    selected_company,
                    alias["company_name"],
                )
            st.success("Listing linked. Existing disclosure rows now use the selected company.")
            st.rerun()


def _show_alert_page():
    st.subheader("Cluster alerts")
    st.caption("These are historical review leads within imported coverage; this app has no live monitoring or notifications.")
    st.caption(
        "Rule: at least 3 distinct people with positive net market-purchase shares "
        "within one rolling 30-calendar-day window. Market sales reduce net shares. "
        "Other or unknown modes do not count. Alerts are review leads, not proof of wrongdoing."
    )
    alerts = get_latest_clusters()
    if not alerts:
        st.info("No qualifying clusters found in the imported records.")
        return

    page_size = 25
    page = st.number_input(
        "Alert page",
        min_value=1,
        max_value=max(1, (len(alerts) + page_size - 1) // page_size),
        value=1,
        step=1,
    )
    start = (int(page) - 1) * page_size
    st.caption("Showing {}–{} of {:,} latest company clusters.".format(
        start + 1, min(start + page_size, len(alerts)), len(alerts)
    ))
    for alert in alerts[start:start + page_size]:
        with st.container():
            st.markdown("### {}".format(alert["company_name"] or "Unknown company"))
            codes = " · ".join(
                "{} {}".format(exchange, code)
                for exchange, code in sorted(alert["company_codes"].items())
            ) or "No exchange code"
            st.caption(
                "{} · Trade window {} to {}".format(
                    codes, alert["window_start"], alert["window_end"]
                )
            )
            first, second, third, fourth = st.columns(4)
            first.metric("Distinct people", alert["distinct_people"])
            second.metric("Purchase rows", alert["purchase_rows"])
            third.metric("Net shares", "{:,}".format(alert["net_shares"]))
            amount = alert["purchase_value"]
            fourth.metric("Reported purchase value", "₹{}".format(amount) if amount else "Incomplete")
            st.caption("Why flagged: {}".format(alert["rule"]))
            st.write(
                "Latest purchase disclosure: {}{}".format(
                    alert["latest_disclosure_date"] or "unknown date",
                    " at " + alert["latest_disclosure_time"]
                    if alert["latest_disclosure_time"] else "",
                )
            )
            people = [
                {
                    "Person": person["name"],
                    "Category": person["category"],
                    "Net shares": person["net_shares"],
                    "Bought": person["buy_shares"],
                    "Sold": person["sell_shares"],
                }
                for person in alert["participants"]
            ]
            st.dataframe(people, hide_index=True, width="stretch")
            evidence = [
                {
                    "Trade date": row["trade_date"],
                    "Person": row["person_name"],
                    "Side": row["side"],
                    "Mode": row["mode"],
                    "Shares": row["quantity"],
                    "Value (₹)": str(row["value"]) if row["value"] is not None else None,
                    "Disclosed": row["disclosure_date"],
                    "Exchange": " + ".join(row["sources"]),
                    "File": row["filename"],
                    "Row": row["source_row"],
                    "All source locations": " · ".join(
                        "{} {} row {}".format(origin["source"], origin["filename"], origin["source_row"])
                        for origin in row["occurrences"]
                    ),
                    "Filing": row["filing_link"],
                }
                for row in alert["evidence"]
            ]
            with st.expander("Source rows and filing evidence"):
                st.dataframe(evidence, hide_index=True, width="stretch")


def main() -> None:
    st.set_page_config(page_title="India Insider Radar", page_icon="📡", layout="wide")
    st.title("India Insider Radar")
    st.caption("Manual NSE/BSE imports · transparent signals · original filing evidence")

    coverage = get_coverage()
    stats = get_stats()
    first, second = st.columns(2)
    first.metric("Disclosures loaded", "{:,}".format(stats["records"]))
    second.metric("Companies scanned", "{:,}".format(stats["companies"]))
    if coverage:
        text = " · ".join(
            "{}: {} to {}".format(item["source"], item["first_date"], item["latest_date"])
            for item in coverage
        )
        st.info("Imported-data coverage (not live): " + text)
    else:
        st.info("No disclosures loaded yet. Import NSE/BSE CSV files to begin.")

    page = st.sidebar.radio("Radar", ("Cluster alerts", "Disclosure feed", "Company identity", "Import"))
    if page == "Import":
        _show_import_page()
    elif page == "Disclosure feed":
        _show_disclosure_page()
    elif page == "Company identity":
        _show_company_identity_page()
    else:
        _show_alert_page()


if __name__ == "__main__":
    main()
