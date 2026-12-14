"""Test helper tampilan (tanpa browser)."""
from __future__ import annotations

from app import charts, pages


def test_format_currency() -> None:
    assert charts.format_currency(9_604_190.61) == "$9,604,190.61"
    assert charts.format_currency(None) == "$0.00"


def test_format_int() -> None:
    assert charts.format_int(105_516) == "105,516"


def test_build_kpi_rows() -> None:
    rows = pages.build_kpi_rows({"sales": 9604190.61, "orders": 326, "customers": 122, "units": 105516})
    assert [label for label, _ in rows] == ["Total Sales", "Orders", "Customers", "Units Sold"]
    assert rows[0][1] == "$9,604,190.61"


def test_prep_comparison_converts_numbers() -> None:
    df = pages.prep_comparison(
        [
            {"year": 2003, "sales": "100.5", "previous": None, "diff": None},
            {"year": 2004, "sales": "200", "previous": "100.5", "diff": "99.5"},
        ]
    )
    assert df["sales"].tolist() == [100.5, 200.0]
    assert df["diff"].iloc[1] == 99.5


def test_top_n_groups_rest_into_other() -> None:
    import pandas as pd

    df = pd.DataFrame({"country": list("abcd"), "customers": [10, 8, 6, 4]})
    out = charts.top_n(df, "country", "customers", 2)
    assert out["country"].tolist() == ["a", "b", "Other"]
    assert out["customers"].tolist() == [10, 8, 10]
