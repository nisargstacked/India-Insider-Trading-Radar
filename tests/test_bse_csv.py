from insider_radar.importers.bse_csv import parse_row


def test_bse_row_normalizes_purchase_and_date_only_provenance():
    row = {
        "Security Code": "500001",
        "Security Name": "ABC Limited",
        "Name of Person": "A Person",
        "Category of person": "Director",
        "Number of Securities Acquired/Disposed/Pledge etc.": "1,250",
        "Value of Securities Acquired/Disposed/Pledge etc": "25000",
        "Transaction Type (Buy/Sale/Pledge/Revoke/Invoke)": "Buy",
        "Date of acquisition of shares/sale of shares/Date of Allotment(From date)": "17-Aug-2026",
        "Mode of Acquisition": "Market Purchase",
        "Reported to Exchange": "18-Aug-2026",
    }
    result = parse_row(row)
    assert result["source_code"] == "500001"
    assert result["side"] == "buy"
    assert result["quantity"] == 1250
    assert result["trade_date"].isoformat() == "2026-08-17"
    assert result["disclosure_date"] == "2026-08-18"
    assert result["disclosure_time"] is None
    assert result["disclosure_precision"] == "date"
