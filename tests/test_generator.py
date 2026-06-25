"""Generator determinism and shape tests (fast, no network, no dbt)."""

from __future__ import annotations

import pandas as pd

from economy.generate import GenConfig, generate_tables

SMALL = GenConfig(seed=123, n_users=300, n_days=45)


def test_generation_is_deterministic_for_a_seed() -> None:
    a = generate_tables(SMALL)
    b = generate_tables(SMALL)
    assert a.keys() == b.keys()
    for name in a:
        pd.testing.assert_frame_equal(a[name], b[name])


def test_different_seeds_diverge() -> None:
    a = generate_tables(SMALL)
    b = generate_tables(GenConfig(seed=999, n_users=300, n_days=45))
    # Row counts (or content) should differ for a different seed.
    assert (len(a["sessions"]) != len(b["sessions"])) or not a["sessions"].equals(
        b["sessions"]
    )


def test_expected_tables_and_columns() -> None:
    tables = generate_tables(SMALL)
    assert set(tables) == {"users", "sessions", "purchases", "currency_flows"}
    assert {"user_id", "signup_date", "country", "acquisition_channel"} <= set(
        tables["users"].columns
    )
    assert {"direction", "category", "coins", "flow_date"} <= set(
        tables["currency_flows"].columns
    )


def test_user_ids_are_unique_and_referential() -> None:
    tables = generate_tables(SMALL)
    users = tables["users"]
    assert users["user_id"].is_unique
    user_ids = set(users["user_id"])
    for child in ("sessions", "purchases", "currency_flows"):
        assert set(tables[child]["user_id"]).issubset(user_ids)
