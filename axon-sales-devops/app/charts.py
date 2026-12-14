"""Helper chart dan format angka."""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

ACCENT = "#1f4e79"
ACCENT_2 = "#2e8b57"
PALETTE = ["#1f4e79", "#2e8b57", "#d98c1f", "#8b3a62", "#4f6d7a", "#a33b20"]


def format_currency(value: float | int | None) -> str:
    return f"${float(value or 0):,.2f}"


def format_int(value: float | int | None) -> str:
    return f"{int(value or 0):,}"


def _layout(fig: go.Figure, height: int = 320) -> go.Figure:
    fig.update_layout(
        template="plotly_white",
        height=height,
        margin=dict(l=10, r=10, t=40, b=10),
        font=dict(family="Inter, system-ui, sans-serif", size=12),
        colorway=PALETTE,
        showlegend=False,
    )
    return fig


def bar(
    df: pd.DataFrame,
    x: str,
    y: str,
    title: str,
    horizontal: bool = False,
    money: bool = False,
) -> go.Figure:
    text = df[y].map(format_currency if money else format_int)
    if horizontal:
        fig = px.bar(df, x=y, y=x, orientation="h", title=title, text=text)
        fig.update_yaxes(categoryorder="total ascending")
        fig.update_traces(textposition="outside")
        fig.update_xaxes(range=[0, float(df[y].max()) * 1.45])
    else:
        fig = px.bar(df, x=x, y=y, title=title, text=text)
        fig.update_traces(textposition="outside")
        fig.update_yaxes(range=[0, float(df[y].max()) * 1.18])
    return _layout(fig)


def top_n(df: pd.DataFrame, name: str, value: str, n: int = 8) -> pd.DataFrame:
    """Ambil n teratas, sisanya digabung menjadi 'Other'."""
    if len(df) <= n:
        return df
    head = df.nlargest(n, value).copy()
    other = df.drop(head.index)[value].sum()
    head = pd.concat([head, pd.DataFrame([{name: "Other", value: other}])], ignore_index=True)
    return head


def pie(
    df: pd.DataFrame, names: str, values: str, title: str, hole: float = 0.0, legend: bool = False
) -> go.Figure:
    fig = px.pie(df, names=names, values=values, title=title, hole=hole)
    fig.update_traces(textposition="inside", textinfo="percent")
    _layout(fig)
    if legend:
        fig.update_layout(showlegend=True, legend=dict(orientation="h", y=-0.15, font=dict(size=10)))
    return fig


def line(df: pd.DataFrame, x: str, y: str, title: str) -> go.Figure:
    fig = px.area(df, x=x, y=y, title=title, markers=True)
    return _layout(fig)


def grouped_bar(df: pd.DataFrame, x: str, y: list[str], title: str) -> go.Figure:
    fig = px.bar(df, x=x, y=y, title=title, barmode="group")
    fig.update_layout(showlegend=True, legend=dict(orientation="h", y=-0.2))
    return _layout(fig)


def treemap(df: pd.DataFrame, path: list[str], values: str, title: str) -> go.Figure:
    fig = px.treemap(df, path=path, values=values, title=title)
    return _layout(fig, height=360)
