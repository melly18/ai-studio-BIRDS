from pathlib import Path

import backend


FIXTURE_PATH = Path(__file__).resolve().parents[1] / "data" / "test_data" / "test_kpi_outlier.csv"


def test_kpi_amount_below_100_million_keeps_full_number():
    assert backend._format_compact_kpi_amount(99_999_999) == ("99,999,999원", "")


def test_kpi_amount_at_100_million_is_compacted_with_exact_amount():
    assert backend._format_compact_kpi_amount(100_000_000) == (
        "≈1억원",
        "정확한 금액: 100,000,000원",
    )


def test_kpi_amount_from_outlier_csv_is_compacted_without_truncation():
    with FIXTURE_PATH.open("rb") as uploaded_file:
        audit = backend.run_audit_from_df(backend.load_csv_with_fallback(uploaded_file))
    summary = backend.filter_and_summarize(audit["clean_df"], "전체", "전체")

    display_text, exact_text = backend._format_compact_kpi_amount(summary["total_cost"])

    assert summary["total_cost"] >= 999_999_999_999_999
    assert display_text == "≈1,000조원"
    assert exact_text == f"정확한 금액: {summary['total_cost']:,}원"
