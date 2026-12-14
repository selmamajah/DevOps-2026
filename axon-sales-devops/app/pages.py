"""Tiga halaman dashboard Axon Sales."""
from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from . import charts, queries

CACHE_TTL = 60


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def _kpis(years: tuple[int, ...], countries: tuple[str, ...]) -> dict[str, Any]:
    return queries.kpis(years=list(years), countries=list(countries))


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def _sales_by_country(limit: int = 5) -> list[dict[str, Any]]:
    return queries.sales_by_country(limit=limit)


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def _customers_by_country() -> list[dict[str, Any]]:
    return queries.customers_by_country()


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def _customers_by_continent() -> list[dict[str, Any]]:
    return queries.customers_by_continent()


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def _sales_by_year() -> list[dict[str, Any]]:
    return queries.sales_by_year()


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def _product_lines() -> list[dict[str, Any]]:
    return queries.sales_by_product_line()


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def _vendors(limit: int = 5) -> list[dict[str, Any]]:
    return queries.top_vendors(limit=limit)


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def _orders_by_month() -> list[dict[str, Any]]:
    return queries.orders_by_month()


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def _orders_by_year() -> list[dict[str, Any]]:
    return queries.orders_by_year()


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def _products(limit: int = 20) -> list[dict[str, Any]]:
    return queries.product_sales(limit=limit)


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def _yoy() -> list[dict[str, Any]]:
    return queries.yoy()


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def _mom() -> list[dict[str, Any]]:
    return queries.mom()


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def _qoq() -> list[dict[str, Any]]:
    return queries.qoq()


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def _years() -> list[int]:
    return queries.available_years()


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def _countries() -> list[str]:
    return queries.available_countries()


def build_kpi_rows(k: dict[str, Any]) -> list[tuple[str, str]]:
    return [
        ("Total Sales", charts.format_currency(k["sales"])),
        ("Orders", charts.format_int(k["orders"])),
        ("Customers", charts.format_int(k["customers"])),
        ("Units Sold", charts.format_int(k["units"])),
    ]


def prep_comparison(rows: list[dict[str, Any]]) -> pd.DataFrame:
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    for col in ("sales", "previous", "diff"):
        if col in df:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def _money_text(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    out = df.copy()
    for col in cols:
        if col in out:
            out[col] = out[col].map(lambda v: "" if pd.isna(v) else f"${float(v):,.2f}")
    return out


def render_home() -> None:
    st.subheader("Ringkasan penjualan")
    years = _years()
    countries = _countries()

    col1, col2 = st.columns(2)
    sel_years = col1.multiselect("Tahun order", years, default=years)
    sel_countries = col2.multiselect("Negara", countries, default=[])

    k = _kpis(tuple(sel_years), tuple(sel_countries))
    cols = st.columns(4)
    for col, (label, value) in zip(cols, build_kpi_rows(k)):
        col.metric(label, value)

    st.caption(
        "Filter tahun memengaruhi sales/order/unit. Jumlah customer mengikuti filter negara, "
        "sesuai definisi dashboard asli."
    )

    left, right = st.columns(2)
    with left:
        df = pd.DataFrame(_sales_by_country())
        st.plotly_chart(
            charts.bar(df, "country", "sales", "Top 5 negara by sales", money=True),
            use_container_width=True,
        )
    with right:
        df = charts.top_n(pd.DataFrame(_customers_by_country()), "country", "customers", 8)
        st.plotly_chart(
            charts.pie(df, "country", "customers", "Customer per negara (top 8 + Other)", legend=True),
            use_container_width=True,
        )

    left, right = st.columns(2)
    with left:
        df = pd.DataFrame(_customers_by_continent())
        st.plotly_chart(
            charts.pie(df, "continent", "customers", "Customer per benua", hole=0.45, legend=True),
            use_container_width=True,
        )
    with right:
        df = pd.DataFrame(_sales_by_year())
        df["year"] = df["year"].astype(str)
        st.plotly_chart(
            charts.bar(df, "year", "sales", "Sales per tahun", money=True),
            use_container_width=True,
        )


def render_products() -> None:
    st.subheader("Produk dan vendor")
    df_lines = pd.DataFrame(_product_lines())
    selected = st.multiselect(
        "Product line", df_lines["product_line"].tolist(), default=df_lines["product_line"].tolist()
    )
    view = df_lines[df_lines["product_line"].isin(selected)] if selected else df_lines

    total_sales = float(view["sales"].sum())
    total_units = int(view["units"].sum())
    top_line = view.iloc[0]["product_line"] if not view.empty else "-"
    cols = st.columns(4)
    cols[0].metric("Product Lines", len(view))
    cols[1].metric("Sales", charts.format_currency(total_sales))
    cols[2].metric("Units", charts.format_int(total_units))
    cols[3].metric("Top Line", str(top_line))

    left, right = st.columns(2)
    with left:
        st.plotly_chart(
            charts.bar(view, "product_line", "sales", "Sales by product line", horizontal=True, money=True),
            use_container_width=True,
        )
    with right:
        df = pd.DataFrame(_vendors())
        st.plotly_chart(
            charts.bar(df, "vendor", "sales", "Top 5 vendor by sales", horizontal=True, money=True),
            use_container_width=True,
        )

    left, right = st.columns(2)
    with left:
        df = pd.DataFrame(_orders_by_month())
        df["period"] = df["year"].astype(str) + "-" + df["month"].astype(str).str.zfill(2)
        st.plotly_chart(charts.line(df, "period", "orders", "Order per bulan"), use_container_width=True)
    with right:
        df = pd.DataFrame(_orders_by_year())
        st.plotly_chart(charts.treemap(df, ["year"], "orders", "Order per tahun"), use_container_width=True)

    st.markdown("**Top 20 produk by sales**")
    df = pd.DataFrame(_products())
    st.dataframe(
        df.rename(columns={"product": "Produk", "sales": "Sales", "units": "Units"}),
        use_container_width=True,
        hide_index=True,
        column_config={
            "Sales": st.column_config.NumberColumn(format="$%.2f"),
            "Units": st.column_config.NumberColumn(format="%d"),
        },
    )


def render_sales() -> None:
    st.subheader("Perbandingan periode")
    years = _years()
    selected = st.multiselect("Tahun", years, default=years)

    df = pd.DataFrame(_sales_by_year())
    df["year"] = df["year"].astype(str)
    view = df[df["year"].isin([str(y) for y in selected])] if selected else df
    st.plotly_chart(charts.bar(view, "year", "sales", "Sales per tahun", money=True), use_container_width=True)

    yoy = prep_comparison(_yoy())
    mom = prep_comparison(_mom())
    qoq = prep_comparison(_qoq())
    if selected:
        yoy = yoy[yoy["year"].isin(selected)]
        mom = mom[mom["year"].isin(selected)]
        qoq = qoq[qoq["year"].isin(selected)]

    st.markdown("**Year over Year**")
    yoy_table = _money_text(
        yoy[["year", "sales", "previous", "diff"]].rename(
            columns={"year": "Year", "sales": "Sales", "previous": "Previous Year", "diff": "Diff"}
        ),
        ["Sales", "Previous Year", "Diff"],
    )
    yoy_table["Year"] = yoy_table["Year"].astype(str)
    st.dataframe(yoy_table, use_container_width=True, hide_index=True)

    st.markdown("**Month over Month**")
    mom_table = _money_text(
        mom[["year", "month_name", "sales", "previous", "diff"]].rename(
            columns={
                "year": "Year",
                "month_name": "Month",
                "sales": "Sales",
                "previous": "Previous Month",
                "diff": "Diff",
            }
        ),
        ["Sales", "Previous Month", "Diff"],
    )
    mom_table["Year"] = mom_table["Year"].astype(str)
    st.dataframe(mom_table, use_container_width=True, hide_index=True, height=420)

    st.markdown("**Quarter over Quarter**")
    qoq_table = _money_text(
        qoq[["year", "quarter", "sales", "previous", "diff"]].rename(
            columns={
                "year": "Year",
                "quarter": "Quarter",
                "sales": "Sales",
                "previous": "Previous Quarter",
                "diff": "Diff",
            }
        ),
        ["Sales", "Previous Quarter", "Diff"],
    )
    qoq_table["Year"] = qoq_table["Year"].astype(str)
    st.dataframe(qoq_table, use_container_width=True, hide_index=True)
