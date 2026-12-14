"""Test lapisan query terhadap database classicmodels."""
from __future__ import annotations

from sqlalchemy import text

from app import queries
from app.db import get_engine


def test_kpis_totals() -> None:
    k = queries.kpis()
    assert k["orders"] == 326
    assert k["customers"] == 122
    assert abs(k["sales"] - 9_604_190.61) < 1
    assert k["units"] == 105_516


def test_kpis_year_filter() -> None:
    k = queries.kpis(years=[2004])
    assert k["orders"] == 151
    assert k["sales"] > 0


def test_kpis_empty_filters_mean_no_filter() -> None:
    assert queries.kpis(years=[], countries=[]) == queries.kpis()


def test_top_country_by_sales() -> None:
    rows = queries.sales_by_country(limit=5)
    assert rows[0]["country"] == "USA"


def test_country_by_customers() -> None:
    rows = queries.customers_by_country()
    assert rows[0]["country"] == "USA"
    assert rows[0]["customers"] == 36


def test_continent_mapping() -> None:
    assert queries.continent_for("USA") == "North America"
    assert queries.continent_for("Sweden") == "Europe"
    assert queries.continent_for("Atlantis") == "Other"


def test_non_ascii_city_is_readable() -> None:
    assert "Sweden" in queries.available_countries()
    with get_engine().connect() as conn:
        rows = conn.execute(
            text("SELECT customerName FROM customers WHERE city = :city"), {"city": "Luleå"}
        ).all()
    assert rows, "kota Luleå harus ditemukan"


def test_year_series_and_comparisons() -> None:
    years = [row["year"] for row in queries.sales_by_year()]
    assert years == [2003, 2004, 2005]
    assert queries.yoy()[-1]["previous"] is not None
    assert queries.mom()
    assert queries.qoq()


def test_product_queries_non_empty() -> None:
    assert queries.sales_by_product_line()
    assert queries.top_vendors()
    assert queries.product_sales(limit=5)
    assert queries.orders_by_month()
    assert queries.orders_by_year()
    assert queries.available_years() == [2003, 2004, 2005]
