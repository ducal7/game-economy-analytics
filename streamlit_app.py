"""Streamlit dashboard over the DuckDB marts.

Run with:  streamlit run streamlit_app.py
(after `make data && make build`). Reads the marts read-only.
"""

from __future__ import annotations

import os

import duckdb
import pandas as pd
import streamlit as st

DB_PATH = os.environ.get("ECONOMY_DB_PATH", "data/economy.duckdb")

st.set_page_config(page_title="Game Economy Analytics", layout="wide")


@st.cache_data(show_spinner=False)
def load(sql: str) -> pd.DataFrame:
    con = duckdb.connect(DB_PATH, read_only=True)
    try:
        return con.execute(sql).fetchdf()
    finally:
        con.close()


def main() -> None:
    st.title("Game Economy Analytics")
    st.caption(
        "Synthetic game economy modelled in DuckDB + dbt. "
        "Production analog: BigQuery + ClickHouse + Metabase/Looker."
    )

    if not os.path.exists(DB_PATH):
        st.error(
            f"DuckDB warehouse not found at `{DB_PATH}`.\n\n"
            "Run `make data && make build` first."
        )
        st.stop()

    funnel = load("select * from main.mart_funnel order by stage_order")
    retention = load("select * from main.mart_retention_curve order by day_offset")
    dau = load("select * from main.mart_dau_mau order by activity_date")
    econ = load("select * from main.mart_economy_daily order by flow_date")
    cohorts = load("select * from main.mart_signup_cohorts order by cohort_week")

    # --- headline KPIs ---
    total_users = int(funnel.loc[funnel["stage"] == "signed_up", "users"].iloc[0])
    payers = int(funnel.loc[funnel["stage"] == "first_purchase", "users"].iloc[0])
    revenue = float(cohorts["revenue_usd"].sum())
    sink_ratio = float(econ["coins_sunk"].sum() / max(econ["coins_sourced"].sum(), 1))

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Signups", f"{total_users:,}")
    c2.metric("Payer conversion", f"{payers / total_users:.1%}")
    c3.metric("Revenue (USD)", f"${revenue:,.0f}")
    c4.metric("Economy sink ratio", f"{sink_ratio:.1%}")

    st.divider()
    left, right = st.columns(2)

    with left:
        st.subheader("Retention curve (D0-D30)")
        st.line_chart(retention, x="day_offset", y="retention")

        st.subheader("Lifecycle funnel")
        st.bar_chart(funnel, x="stage", y="users")

    with right:
        st.subheader("DAU / MAU")
        st.line_chart(dau, x="activity_date", y=["dau", "mau"])

        st.subheader("Economy balance (coins in vs out)")
        st.line_chart(econ, x="flow_date", y=["coins_sourced", "coins_sunk"])

    st.subheader("Circulating soft-currency float (house edge)")
    st.area_chart(econ, x="flow_date", y="circulating_float")

    with st.expander("Weekly signup cohorts"):
        st.dataframe(cohorts, use_container_width=True)


if __name__ == "__main__":
    main()
