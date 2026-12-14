"""Query dashboard Axon Sales.

Semua filter memakai parameter terikat; tidak ada string SQL dari input pengguna.
"""
from __future__ import annotations

import inspect
from typing import Any, Iterable

from sqlalchemy import bindparam, text

from .db import get_engine
from .observability import track_query

CONTINENTS: dict[str, str] = {
    # North America
    "USA": "North America",
    "Canada": "North America",
    "Mexico": "North America",
    # Europe
    "France": "Europe",
    "Germany": "Europe",
    "Spain": "Europe",
    "UK": "Europe",
    "Italy": "Europe",
    "Norway": "Europe",
    "Denmark": "Europe",
    "Sweden": "Europe",
    "Finland": "Europe",
    "Poland": "Europe",
    "Portugal": "Europe",
    "Belgium": "Europe",
    "Austria": "Europe",
    "Switzerland": "Europe",
    "Ireland": "Europe",
    "Netherlands": "Europe",
    "Turkey": "Europe",
    # Asia
    "Singapore": "Asia",
    "Japan": "Asia",
    "Philippines": "Asia",
    "Indonesia": "Asia",
    "India": "Asia",
    "China": "Asia",
    "Hong Kong": "Asia",
    "Thailand": "Asia",
    "Malaysia": "Asia",
    "South Korea": "Asia",
    "Vietnam": "Asia",
    "Israel": "Asia",
    # Oceania
    "Australia": "Oceania",
    "New Zealand": "Oceania",
    # South America
    "Brazil": "South America",
    "Argentina": "South America",
    "Chile": "South America",
    "Colombia": "South America",
    "Peru": "South America",
    # Africa
    "South Africa": "Africa",
    "Egypt": "Africa",
    "Morocco": "Africa",
}


def continent_for(country: str) -> str:
    return CONTINENTS.get(country, "Other")


def _filters(years: Iterable[int] | None, countries: Iterable[str] | None) -> tuple[str, dict[str, Any]]:
    """Bangun klausa WHERE + params. List kosong = tanpa filter."""
    clauses: list[str] = []
    params: dict[str, Any] = {}
    if years:
        clauses.append("YEAR(o.orderDate) IN :years")
        params["years"] = tuple(int(y) for y in years)
    if countries:
        clauses.append("c.country IN :countries")
        params["countries"] = tuple(str(c) for c in countries)
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    return where, params


def _run(sql: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    stmt = text(sql)
    for key in ("years", "countries"):
        if params and key in params:
            stmt = stmt.bindparams(bindparam(key, expanding=True))
    query_name = inspect.stack()[1].function
    with track_query(query_name):
        with get_engine().connect() as conn:
            return [dict(row) for row in conn.execute(stmt, params or {}).mappings()]


def kpis(years: Iterable[int] | None = None, countries: Iterable[str] | None = None) -> dict[str, Any]:
    where, params = _filters(years, countries)
    sql = f"""
        SELECT
            COALESCE(SUM(od.quantityOrdered * od.priceEach), 0) AS sales,
            COUNT(DISTINCT o.orderNumber) AS orders,
            COALESCE(SUM(od.quantityOrdered), 0) AS units
        FROM orders o
        JOIN orderdetails od ON od.orderNumber = o.orderNumber
        JOIN customers c ON c.customerNumber = o.customerNumber
        {where}
    """
    row = _run(sql, params)[0]

    # Jumlah customer mengikuti definisi dashboard asli: seluruh customer yang
    # cocok dengan filter negara, tidak dibatasi tahun order.
    cust_where = ""
    cust_params: dict[str, Any] = {}
    if countries:
        cust_where = "WHERE country IN :countries"
        cust_params["countries"] = tuple(str(c) for c in countries)
    customers = _run(f"SELECT COUNT(*) AS customers FROM customers {cust_where}", cust_params)[0]["customers"]

    return {
        "sales": float(row["sales"] or 0),
        "orders": int(row["orders"] or 0),
        "customers": int(customers or 0),
        "units": int(row["units"] or 0),
    }


def sales_by_country(limit: int = 5) -> list[dict[str, Any]]:
    return _run(
        """
        SELECT c.country AS country,
               SUM(od.quantityOrdered * od.priceEach) AS sales
        FROM orders o
        JOIN orderdetails od ON od.orderNumber = o.orderNumber
        JOIN customers c ON c.customerNumber = o.customerNumber
        GROUP BY c.country
        ORDER BY sales DESC
        LIMIT :limit
        """,
        {"limit": int(limit)},
    )


def customers_by_country() -> list[dict[str, Any]]:
    return _run(
        """
        SELECT country, COUNT(*) AS customers
        FROM customers
        GROUP BY country
        ORDER BY customers DESC
        """
    )


def customers_by_continent() -> list[dict[str, Any]]:
    totals: dict[str, int] = {}
    for row in customers_by_country():
        key = continent_for(row["country"])
        totals[key] = totals.get(key, 0) + int(row["customers"])
    return [
        {"continent": k, "customers": v}
        for k, v in sorted(totals.items(), key=lambda item: -item[1])
    ]


def sales_by_year() -> list[dict[str, Any]]:
    return _run(
        """
        SELECT YEAR(o.orderDate) AS year,
               SUM(od.quantityOrdered * od.priceEach) AS sales,
               COUNT(DISTINCT o.orderNumber) AS orders
        FROM orders o
        JOIN orderdetails od ON od.orderNumber = o.orderNumber
        GROUP BY YEAR(o.orderDate)
        ORDER BY year
        """
    )


def sales_by_product_line() -> list[dict[str, Any]]:
    return _run(
        """
        SELECT p.productLine AS product_line,
               SUM(od.quantityOrdered * od.priceEach) AS sales,
               SUM(od.quantityOrdered) AS units
        FROM orderdetails od
        JOIN products p ON p.productCode = od.productCode
        GROUP BY p.productLine
        ORDER BY sales DESC
        """
    )


def top_vendors(limit: int = 5) -> list[dict[str, Any]]:
    return _run(
        """
        SELECT p.productVendor AS vendor,
               SUM(od.quantityOrdered * od.priceEach) AS sales
        FROM orderdetails od
        JOIN products p ON p.productCode = od.productCode
        GROUP BY p.productVendor
        ORDER BY sales DESC
        LIMIT :limit
        """,
        {"limit": int(limit)},
    )


def orders_by_month() -> list[dict[str, Any]]:
    return _run(
        """
        SELECT YEAR(o.orderDate) AS year,
               MONTH(o.orderDate) AS month,
               MONTHNAME(o.orderDate) AS month_name,
               COUNT(DISTINCT o.orderNumber) AS orders
        FROM orders o
        GROUP BY YEAR(o.orderDate), MONTH(o.orderDate), MONTHNAME(o.orderDate)
        ORDER BY year, month
        """
    )


def orders_by_year() -> list[dict[str, Any]]:
    return _run(
        """
        SELECT YEAR(orderDate) AS year, COUNT(*) AS orders
        FROM orders
        GROUP BY YEAR(orderDate)
        ORDER BY year
        """
    )


def product_sales(limit: int = 20) -> list[dict[str, Any]]:
    return _run(
        """
        SELECT p.productName AS product,
               SUM(od.quantityOrdered * od.priceEach) AS sales,
               SUM(od.quantityOrdered) AS units
        FROM orderdetails od
        JOIN products p ON p.productCode = od.productCode
        GROUP BY p.productCode, p.productName
        ORDER BY sales DESC
        LIMIT :limit
        """,
        {"limit": int(limit)},
    )


def yoy() -> list[dict[str, Any]]:
    return _run(
        """
        WITH per_year AS (
            SELECT YEAR(o.orderDate) AS year,
                   SUM(od.quantityOrdered * od.priceEach) AS sales
            FROM orders o
            JOIN orderdetails od ON od.orderNumber = o.orderNumber
            GROUP BY YEAR(o.orderDate)
        )
        SELECT year, sales,
               LAG(sales) OVER (ORDER BY year) AS previous,
               sales - LAG(sales) OVER (ORDER BY year) AS diff
        FROM per_year
        ORDER BY year
        """
    )


def mom() -> list[dict[str, Any]]:
    return _run(
        """
        WITH per_month AS (
            SELECT YEAR(o.orderDate) AS year,
                   MONTH(o.orderDate) AS month,
                   MONTHNAME(o.orderDate) AS month_name,
                   SUM(od.quantityOrdered * od.priceEach) AS sales
            FROM orders o
            JOIN orderdetails od ON od.orderNumber = o.orderNumber
            GROUP BY YEAR(o.orderDate), MONTH(o.orderDate), MONTHNAME(o.orderDate)
        )
        SELECT year, month, month_name, sales,
               LAG(sales) OVER (ORDER BY year, month) AS previous,
               sales - LAG(sales) OVER (ORDER BY year, month) AS diff
        FROM per_month
        ORDER BY year, month
        """
    )


def qoq() -> list[dict[str, Any]]:
    return _run(
        """
        WITH per_quarter AS (
            SELECT YEAR(o.orderDate) AS year,
                   QUARTER(o.orderDate) AS quarter,
                   SUM(od.quantityOrdered * od.priceEach) AS sales
            FROM orders o
            JOIN orderdetails od ON od.orderNumber = o.orderNumber
            GROUP BY YEAR(o.orderDate), QUARTER(o.orderDate)
        )
        SELECT year, quarter, sales,
               LAG(sales) OVER (ORDER BY year, quarter) AS previous,
               sales - LAG(sales) OVER (ORDER BY year, quarter) AS diff
        FROM per_quarter
        ORDER BY year, quarter
        """
    )


def available_years() -> list[int]:
    return [int(row["year"]) for row in _run("SELECT DISTINCT YEAR(orderDate) AS year FROM orders ORDER BY year")]


def available_countries() -> list[str]:
    return [row["country"] for row in _run("SELECT DISTINCT country FROM customers ORDER BY country")]
