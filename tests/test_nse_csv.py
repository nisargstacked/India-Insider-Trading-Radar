from insider_radar.importers.nse_csv import parse_row


def test_nse_row_normalizes_purchase_and_provenance_fields():
    row = {
        "SYMBOL": "ABC",
        "Company": "ABC Limited",
        "Name of the Acquirer/Disposer": "A Person",
        "Category of Person": "Director",
        "Acquisition/Disposal Transaction Type": "Buy",
        "No. of securities acquired/disposed": "1,250",
        "Value of security acquired": "₹25,000",
        "Date of allotment/acquisition from": "17-Aug-2026",
        "Mode of Acquisition": "Market Purchase",
        "Broadcast Date": "18-Aug-2026 14:22:10",
        "XBRL": "https://example.test/filing",
    }
    result = parse_row(row)
    assert result["source_code"] == "ABC"
    assert result["side"] == "buy"
    assert result["quantity"] == 1250
    assert str(result["value"]) == "25000"
    assert result["trade_date"].isoformat() == "2026-08-17"
    assert result["disclosure_time"] == "14:22:10"
    assert result["xbrl_link"] == "https://example.test/filing"
