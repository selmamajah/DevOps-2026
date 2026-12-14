"""Entry point dashboard Axon Sales."""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

import streamlit as st

# Streamlit menambahkan folder app/ ke sys.path; tambahkan root repo agar
# `import app.*` bekerja baik saat `streamlit run` maupun `pytest`.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import observability, pages  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

st.set_page_config(
    page_title="Axon Sales",
    page_icon="🚗",
    layout="wide",
    initial_sidebar_state="expanded",
)

if not os.getenv("PROMETHEUS_MULTIPROC_DIR"):
    observability.start_exporter()

st.sidebar.title("Axon Classic Cars")
st.sidebar.caption("Sales dashboard — DevOps demo")
page = st.sidebar.radio("Halaman", ["Home", "Products", "Sales"])
st.sidebar.divider()
st.sidebar.caption("Sumber: database classicmodels (2003–2005)")

observability.page_view(page)

if page == "Home":
    pages.render_home()
elif page == "Products":
    pages.render_products()
else:
    pages.render_sales()
