from pathlib import Path

import streamlit as st

from radar import get_coverage, get_imports, get_latest_clusters, get_stats, import_csv, init_db


ROOT = Path(__file__).resolve().parent
EXISTING_DATA = ROOT / "datasetnsebse"


def show_import_results(results: list[dict[str, object]]) -> None:
    for result in results:
        if result.get("status") == "error":
            st.error(f"{result['filename']}: {result['message']}")
            continue
        if result.get("status") == "already imported":
            st.info(f"{result['source']} · {result['filename']}: already imported; no changes.")
            continue
        st.success(
            f"{result['source']} · {result['filename']}: "
            f"{result['added']:,} new rows, {result['duplicates']:,} duplicates, "
            f"{result['incomplete']:,} incomplete rows, "
            f"{result['missing_mode']:,} rows with missing mode."
        )


def main() -> None:
    st.set_page_config(page_title="India Insider Radar", page_icon="📡", layout="wide")
    init_db()

    st.title("India Insider Radar")
    st.caption(
        "Automatic scan of uploaded public disclosures. A cluster is a review lead, "
        "not proof of wrongdoing or an investment recommendation."
    )

    with st.expander("Import disclosures"):
        if EXISTING_DATA.exists():
            existing_files = list(EXISTING_DATA.glob("*.csv"))
            if existing_files and st.button(f"Import existing project CSVs ({len(existing_files)})"):
                results = []
                for path in existing_files:
                    try:
                        results.append(import_csv(path.name, path.read_bytes()))
                    except Exception as exc:
                        results.append({"filename": path.name, "status": "error", "message": str(exc)})
                show_import_results(results)

        uploads = st.file_uploader(
            "Or choose new NSE/BSE CSV exports",
            type=["csv"],
            accept_multiple_files=True,
        )
        if uploads and st.button("Import files and scan all companies"):
            results = []
            for upload in uploads:
                try:
                    results.append(import_csv(upload.name, upload.getvalue()))
                except Exception as exc:
                    results.append({"filename": upload.name, "status": "error", "message": str(exc)})
            show_import_results(results)

    coverage = get_coverage()
    if coverage:
        latest_by_source = {row["source"]: row["latest_date"] for row in coverage}
        coverage_text = " · ".join(
            f"{source}: through {latest_by_source[source]}" for source in sorted(latest_by_source)
        )
        st.info(f"Uploaded-data coverage · {coverage_text} · Manual imports; not live.")
    else:
        st.info("Import NSE/BSE CSVs to scan every company and create cluster alerts.")

    stats = get_stats()
    alerts = get_latest_clusters()
    first, second, third = st.columns(3)
    first.metric("Disclosures loaded", f"{stats['records']:,}")
    second.metric("Companies scanned", f"{stats['companies']:,}")
    third.metric("Latest qualifying clusters", f"{len(alerts):,}")

    st.subheader("Cluster alerts")
    st.caption(
        "Rule: at least 3 distinct people with net positive market-purchase shares "
        "for one company within a rolling 30-calendar-day window. Pledges, ESOPs, "
        "off-market trades, and rows with unknown mode do not count."
    )
    if not alerts:
        st.info("No qualifying clusters found in the imported records.")
    else:
        st.caption("Showing the latest qualifying cluster per company, newest disclosures first.")
        for alert in alerts:
            with st.container():
                st.markdown(f"### {alert['company_name'] or 'Unknown company'}")
                st.caption(
                    f"Code {alert['company_code'] or '—'} · "
                    f"Trade window {alert['window_start']} to {alert['window_end']}"
                )
                a, b, c, d = st.columns(4)
                a.metric("Distinct people", alert["distinct_people"])
                b.metric("Market-purchase rows", alert["purchase_rows"])
                c.metric("Net shares", f"{alert['net_shares']:,}")
                value = alert["purchase_value"]
                d.metric("Reported purchase value", f"₹{float(value):,.0f}" if value else "Incomplete")
                st.write(
                    f"Latest qualifying disclosure: "
                    f"{alert['latest_disclosure_date'] or 'date unavailable'}"
                    + (f" at {alert['latest_disclosure_time']}" if alert["latest_disclosure_time"] else "")
                )

                with st.expander("People and source rows"):
                    participant_rows = [
                        {
                            "Person": person["name"],
                            "Disclosed category": person["category"],
                            "Net shares": person["net_shares"],
                            "Market-purchase shares": person["buy_shares"],
                            "Market-sale shares": person["sell_shares"],
                        }
                        for person in alert["participants"]
                    ]
                    st.dataframe(participant_rows, hide_index=True, use_container_width=True)

                    evidence = [
                        {
                            "Trade date": row["trade_date"],
                            "Person": row["person_name"],
                            "Side": row["side"],
                            "Mode": row["mode"],
                            "Shares": row["quantity"],
                            "Reported value (₹)": row["value"],
                            "Disclosure date": row["disclosure_date"],
                            "Time precision": row["disclosure_precision"],
                            "Source": " + ".join(row["sources"]),
                            "File": row["filename"],
                            "Row": row["source_row"],
                            "Filing link": row["xbrl_link"],
                        }
                        for row in alert["evidence"]
                    ]
                    st.dataframe(evidence, hide_index=True, use_container_width=True)

    imports = get_imports()
    if imports:
        with st.expander("Import history"):
            st.dataframe(imports, hide_index=True, use_container_width=True)


if __name__ == "__main__":
    main()
