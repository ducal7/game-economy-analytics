"""End-to-end test: build the dbt marts in a temp DuckDB and assert their shape.

Runs dbt in-process via dbtRunner against a throwaway database and profiles dir,
so it touches no network and does not disturb the committed warehouse.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pytest

from economy.generate import generate

PROJECT_ROOT = Path(__file__).resolve().parents[1]

EXPECTED_MARTS = {
    "mart_retention": {"cohort_date", "cohort_size", "retention_d1", "retention_d30"},
    "mart_retention_curve": {"day_offset", "eligible_users", "retention"},
    "mart_signup_cohorts": {"cohort_week", "cohort_size", "payers", "revenue_usd", "arpu"},
    "mart_funnel": {"stage_order", "stage", "users", "conversion_from_top"},
    "mart_dau_mau": {"activity_date", "dau", "mau", "stickiness"},
    "mart_economy_daily": {"flow_date", "coins_sourced", "coins_sunk", "circulating_float"},
}


@pytest.fixture(scope="module")
def built_db(tmp_path_factory: pytest.TempPathFactory) -> Path:
    tmp = tmp_path_factory.mktemp("warehouse")
    db_path = tmp / "test.duckdb"
    generate(db_path=str(db_path), seed=2024, n_users=400, n_days=50)

    profiles_dir = tmp / "profiles"
    profiles_dir.mkdir()
    (profiles_dir / "profiles.yml").write_text(
        "game_economy:\n"
        "  target: dev\n"
        "  outputs:\n"
        "    dev:\n"
        "      type: duckdb\n"
        f"      path: '{db_path}'\n"
        "      schema: main\n"
        "      threads: 4\n"
    )

    from dbt.cli.main import dbtRunner

    res = dbtRunner().invoke(
        [
            "build",
            "--project-dir",
            str(PROJECT_ROOT),
            "--profiles-dir",
            str(profiles_dir),
            "--target",
            "dev",
            "--no-partial-parse",
        ]
    )
    assert res.success, "dbt build failed in test environment"
    return db_path


@pytest.mark.parametrize("mart,columns", EXPECTED_MARTS.items())
def test_mart_exists_with_expected_columns_and_rows(
    built_db: Path, mart: str, columns: set[str]
) -> None:
    con = duckdb.connect(str(built_db))
    try:
        df = con.execute(f"select * from main.{mart} limit 5").fetchdf()
        n = con.execute(f"select count(*) from main.{mart}").fetchone()[0]
    finally:
        con.close()
    assert n > 0, f"{mart} is empty"
    assert columns <= set(df.columns), f"{mart} missing columns: {columns - set(df.columns)}"


def test_retention_curve_bounded_and_starts_at_one(built_db: Path) -> None:
    con = duckdb.connect(str(built_db))
    try:
        rows = con.execute(
            "select day_offset, retention from main.mart_retention_curve order by day_offset"
        ).fetchall()
    finally:
        con.close()
    by_offset = dict(rows)
    assert all(0.0 <= r <= 1.0 for _, r in rows)
    assert by_offset[0] == 1.0


def test_economy_balance_reconciles_in_marts(built_db: Path) -> None:
    con = duckdb.connect(str(built_db))
    try:
        src, sink, net = con.execute(
            "select sum(coins_sourced), sum(coins_sunk), sum(net_coins) "
            "from main.mart_economy_daily"
        ).fetchone()
    finally:
        con.close()
    assert src > sink > 0
    assert net == src - sink
