"""Sanity invariants on the generated economy + a thin Python KPI re-implementation."""

from __future__ import annotations

import pandas as pd

from economy.generate import GenConfig, generate_tables

CFG = GenConfig(seed=42, n_users=600, n_days=60)


def _tables() -> dict[str, pd.DataFrame]:
    return generate_tables(CFG)


def test_purchase_coins_reconcile_with_currency_ledger() -> None:
    t = _tables()
    purchase_coins = int(t["purchases"]["coins_granted"].sum())
    flow = t["currency_flows"]
    ledger_purchase_coins = int(flow.loc[flow["category"] == "purchase", "coins"].sum())
    assert purchase_coins == ledger_purchase_coins


def test_all_currency_flows_are_strictly_positive_magnitudes() -> None:
    coins = _tables()["currency_flows"]["coins"]
    assert (coins > 0).all()


def test_economy_retains_a_positive_float() -> None:
    flow = _tables()["currency_flows"]
    sources = int(flow.loc[flow["direction"] == "source", "coins"].sum())
    sinks = int(flow.loc[flow["direction"] == "sink", "coins"].sum())
    assert sources > 0 and sinks > 0
    # House retains currency: sinks never exceed sources, net float is positive.
    assert sinks < sources
    assert sources - sinks > 0


def _retention_curve(tables: dict[str, pd.DataFrame]) -> pd.Series:
    """Thin re-implementation of mart_retention_curve in pandas (one KPI).

    Returns retention indexed by day_offset over eligible users.
    """
    users = tables["users"][["user_id", "signup_date"]]
    sessions = tables["sessions"][["user_id", "session_date"]]
    max_date = sessions["session_date"].max()

    merged = sessions.merge(users, on="user_id")
    merged["day_offset"] = (
        merged["session_date"] - merged["signup_date"]
    ).dt.days
    active = merged.drop_duplicates(["user_id", "day_offset"])

    out = {}
    for d in range(0, 31):
        eligible = users.loc[users["signup_date"] + pd.Timedelta(days=d) <= max_date]
        if eligible.empty:
            continue
        act = active.loc[active["day_offset"] == d, "user_id"]
        retained = eligible["user_id"].isin(set(act)).sum()
        out[d] = retained / len(eligible)
    return pd.Series(out, name="retention")


def test_retention_is_bounded_in_unit_interval() -> None:
    curve = _retention_curve(_tables())
    assert ((curve >= 0.0) & (curve <= 1.0)).all()
    # Day 0 is the install day: everyone is active.
    assert curve.loc[0] == 1.0
    # Retention should generally decay (D1 below D0).
    assert curve.loc[1] < curve.loc[0]
