"""Seeded synthetic game-economy generator.

Emits four raw tables into a DuckDB database (schema ``raw``):

* ``users``           one row per registered player
* ``sessions``        one row per play session
* ``purchases``       one row per real-money (USD) purchase
* ``currency_flows``  one row per in-game soft-currency event (source or sink)

The generator is fully deterministic for a given ``seed`` so that the warehouse,
tests, and committed plots are reproducible. No external data is read.

The economy is intentionally modelled with *sinks slightly below sources* so the
"house" retains a positive float of currency over time -- analogous to a casino
house edge -- which the marts surface as an economy-balance KPI.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

START_DATE = pd.Timestamp("2025-01-01")

COUNTRIES = ["US", "BR", "IN", "DE", "GB", "JP", "MX", "FR"]
COUNTRY_W = [0.28, 0.14, 0.16, 0.08, 0.08, 0.10, 0.08, 0.08]

PLATFORMS = ["ios", "android", "web"]
PLATFORM_W = [0.40, 0.45, 0.15]

CHANNELS = ["organic", "paid_social", "paid_search", "referral", "influencer"]
CHANNEL_W = [0.35, 0.25, 0.18, 0.12, 0.10]

# product_id -> (usd_price, coins_granted, selection_weight)
PRODUCTS = {
    "starter_pack": (0.99, 120, 0.34),
    "coin_pile": (4.99, 700, 0.30),
    "coin_chest": (9.99, 1500, 0.20),
    "coin_vault": (19.99, 3300, 0.11),
    "whale_bundle": (49.99, 9000, 0.05),
}

SOURCE_CATEGORIES = ["daily_login_bonus", "quest_reward", "ad_reward", "purchase"]
SINK_CATEGORIES = ["item_purchase", "hero_upgrade", "gacha_pull", "arena_entry_fee"]


@dataclass(frozen=True)
class GenConfig:
    """Configuration for a synthetic generation run."""

    seed: int = 7
    n_users: int = 2500
    n_days: int = 140


def _allocate_signups(rng: np.random.Generator, n_users: int, n_days: int) -> np.ndarray:
    """Return a sorted array (length ``n_users``) of signup day-offsets [0, n_days).

    Demand grows mildly over the window with weekly seasonality (weekends hot).
    """
    days = np.arange(n_days)
    growth = 1.0 + 0.004 * days
    weekday = (START_DATE.dayofweek + days) % 7
    seasonal = np.where(weekday >= 5, 1.35, 1.0)
    weights = growth * seasonal
    weights = weights / weights.sum()
    signup_day = rng.choice(days, size=n_users, replace=True, p=weights)
    return np.sort(signup_day)


def _build_users(rng: np.random.Generator, cfg: GenConfig) -> pd.DataFrame:
    signup_day = _allocate_signups(rng, cfg.n_users, cfg.n_days)
    n = cfg.n_users
    user_id = np.arange(1, n + 1)

    country = rng.choice(COUNTRIES, size=n, p=COUNTRY_W)
    platform = rng.choice(PLATFORMS, size=n, p=PLATFORM_W)
    channel = rng.choice(CHANNELS, size=n, p=CHANNEL_W)

    signup_ts = (
        START_DATE
        + pd.to_timedelta(signup_day, unit="D")
        + pd.to_timedelta(rng.integers(0, 86400, size=n), unit="s")
    )

    return pd.DataFrame(
        {
            "user_id": user_id,
            "signup_day": signup_day,  # internal helper, dropped before persisting
            "signup_ts": signup_ts,
            "signup_date": signup_ts.normalize(),
            "country": country,
            "platform": platform,
            "acquisition_channel": channel,
        }
    )


def _simulate_activity(
    rng: np.random.Generator, users: pd.DataFrame, cfg: GenConfig
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Sample active user-days from a per-user retention decay model.

    Returns parallel arrays ``(user_id, abs_day, day_offset)`` for every day a
    user was active (day 0 = signup day, always active).
    """
    n = len(users)
    # Per-user latent engagement. Beta gives a realistic skew of casual vs core.
    base_ret = rng.beta(2.0, 3.0, size=n)
    tau = rng.uniform(3.0, 16.0, size=n)
    signup_day = users["signup_day"].to_numpy()

    uid_list: list[np.ndarray] = []
    absday_list: list[np.ndarray] = []
    offset_list: list[np.ndarray] = []

    for i in range(n):
        horizon = cfg.n_days - signup_day[i]
        if horizon <= 0:
            continue
        offs = np.arange(horizon)
        p = base_ret[i] * np.exp(-offs / tau[i])
        p[0] = 1.0  # install/day-0 is always observed
        active = rng.random(horizon) < p
        act_offs = offs[active]
        if act_offs.size == 0:
            continue
        uid_list.append(np.full(act_offs.size, users["user_id"].iat[i]))
        absday_list.append(signup_day[i] + act_offs)
        offset_list.append(act_offs)

    return (
        np.concatenate(uid_list),
        np.concatenate(absday_list),
        np.concatenate(offset_list),
    )


def _build_sessions(
    rng: np.random.Generator, uid: np.ndarray, abs_day: np.ndarray
) -> pd.DataFrame:
    n_sessions = rng.integers(1, 4, size=uid.size)
    s_uid = np.repeat(uid, n_sessions)
    s_absday = np.repeat(abs_day, n_sessions)
    total = s_uid.size

    start_ts = (
        START_DATE
        + pd.to_timedelta(s_absday, unit="D")
        + pd.to_timedelta(rng.integers(0, 86400, size=total), unit="s")
    )
    duration = np.round(rng.gamma(2.2, 6.0, size=total) + 0.5, 2)

    return pd.DataFrame(
        {
            "session_id": np.arange(1, total + 1),
            "user_id": s_uid,
            "session_start_ts": start_ts,
            "session_date": start_ts.normalize(),
            "duration_minutes": duration,
        }
    )


def _build_purchases(
    rng: np.random.Generator, users: pd.DataFrame, uid: np.ndarray, abs_day: np.ndarray
) -> pd.DataFrame:
    n = len(users)
    # Channel lifts payer propensity a little (paid users monetise better).
    channel_lift = {
        "organic": 0.9,
        "paid_social": 1.1,
        "paid_search": 1.15,
        "referral": 1.05,
        "influencer": 1.25,
    }
    lift = users["acquisition_channel"].map(channel_lift).to_numpy()
    pay_prop = np.clip(rng.beta(1.3, 11.0, size=n) * lift, 0, 1)
    is_payer = pay_prop > 0.10
    payer_by_uid = dict(zip(users["user_id"].to_numpy(), is_payer, strict=True))

    prod_ids = list(PRODUCTS.keys())
    prod_w = np.array([PRODUCTS[p][2] for p in prod_ids])
    prod_w = prod_w / prod_w.sum()

    rows_uid: list[int] = []
    rows_absday: list[int] = []
    rows_prod: list[str] = []
    # Each payer active-day has a small chance to convert.
    for u, d in zip(uid, abs_day, strict=True):
        if not payer_by_uid[u]:
            continue
        if rng.random() < 0.05:
            rows_uid.append(int(u))
            rows_absday.append(int(d))
            rows_prod.append(rng.choice(prod_ids, p=prod_w))

    total = len(rows_uid)
    if total == 0:
        return pd.DataFrame(
            columns=[
                "purchase_id",
                "user_id",
                "purchase_ts",
                "purchase_date",
                "product_id",
                "usd_amount",
                "coins_granted",
            ]
        )

    absday_arr = np.array(rows_absday)
    purchase_ts = (
        START_DATE
        + pd.to_timedelta(absday_arr, unit="D")
        + pd.to_timedelta(rng.integers(0, 86400, size=total), unit="s")
    )
    usd = np.array([PRODUCTS[p][0] for p in rows_prod])
    coins = np.array([PRODUCTS[p][1] for p in rows_prod])

    return pd.DataFrame(
        {
            "purchase_id": np.arange(1, total + 1),
            "user_id": np.array(rows_uid),
            "purchase_ts": purchase_ts,
            "purchase_date": purchase_ts.normalize(),
            "product_id": rows_prod,
            "usd_amount": usd,
            "coins_granted": coins,
        }
    )


def _build_currency_flows(
    rng: np.random.Generator,
    uid: np.ndarray,
    abs_day: np.ndarray,
    purchases: pd.DataFrame,
) -> pd.DataFrame:
    """Build the soft-currency ledger.

    Per active user-day: a login bonus, a quest reward, a chance of an ad reward
    (sources), and a sink whose magnitude is a fraction of that day's sources --
    so the house retains a positive float (house edge).
    """
    n = uid.size
    base_ts = START_DATE + pd.to_timedelta(abs_day, unit="D")

    def jitter(size: int) -> pd.TimedeltaIndex:
        return pd.to_timedelta(rng.integers(0, 86400, size=size), unit="s")

    frames: list[pd.DataFrame] = []

    # --- sources ---
    login = rng.integers(40, 160, size=n)
    frames.append(
        pd.DataFrame(
            {
                "user_id": uid,
                "flow_ts": base_ts + jitter(n),
                "direction": "source",
                "category": "daily_login_bonus",
                "coins": login,
            }
        )
    )

    quest = rng.integers(20, 220, size=n)
    frames.append(
        pd.DataFrame(
            {
                "user_id": uid,
                "flow_ts": base_ts + jitter(n),
                "direction": "source",
                "category": "quest_reward",
                "coins": quest,
            }
        )
    )

    # ad reward: drawn for every active day, kept only ~30% of the time.
    ad_full = rng.integers(15, 90, size=n)
    ad_mask = rng.random(n) < 0.30
    ad_coins_per_day = np.where(ad_mask, ad_full, 0)
    if ad_mask.any():
        frames.append(
            pd.DataFrame(
                {
                    "user_id": uid[ad_mask],
                    "flow_ts": base_ts[ad_mask] + jitter(int(ad_mask.sum())),
                    "direction": "source",
                    "category": "ad_reward",
                    "coins": ad_full[ad_mask],
                }
            )
        )

    # purchase sources are derived directly from the purchases table so the two
    # tables reconcile exactly (a tested invariant).
    if not purchases.empty:
        frames.append(
            pd.DataFrame(
                {
                    "user_id": purchases["user_id"].to_numpy(),
                    "flow_ts": purchases["purchase_ts"].to_numpy(),
                    "direction": "source",
                    "category": "purchase",
                    "coins": purchases["coins_granted"].to_numpy(),
                }
            )
        )

    # --- sinks ---
    # Size each day's spend as a fraction of that day's soft-currency sources
    # (login + quest + ad), so the house always retains a positive float.
    day_source = login + quest + ad_coins_per_day
    spend_ratio = rng.uniform(0.55, 0.92, size=n)
    sink_total = np.maximum((day_source * spend_ratio).astype(np.int64), 0)
    sink_cat = rng.choice(SINK_CATEGORIES, size=n)
    frames.append(
        pd.DataFrame(
            {
                "user_id": uid,
                "flow_ts": base_ts + jitter(n),
                "direction": "sink",
                "category": sink_cat,
                "coins": sink_total,
            }
        )
    )

    flows = pd.concat(frames, ignore_index=True)
    flows = flows[flows["coins"] > 0].reset_index(drop=True)
    flows.insert(0, "flow_id", np.arange(1, len(flows) + 1))
    flows["flow_date"] = pd.DatetimeIndex(flows["flow_ts"]).normalize()
    flows["coins"] = flows["coins"].astype(np.int64)
    return flows


def generate_tables(cfg: GenConfig) -> dict[str, pd.DataFrame]:
    """Generate all raw tables in-memory and return them keyed by table name."""
    rng = np.random.default_rng(cfg.seed)

    users = _build_users(rng, cfg)
    uid, abs_day, _offset = _simulate_activity(rng, users, cfg)
    sessions = _build_sessions(rng, uid, abs_day)
    purchases = _build_purchases(rng, users, uid, abs_day)
    flows = _build_currency_flows(rng, uid, abs_day, purchases)

    users_out = users.drop(columns=["signup_day"]).copy()
    return {
        "users": users_out,
        "sessions": sessions,
        "purchases": purchases,
        "currency_flows": flows,
    }


def write_to_duckdb(tables: dict[str, pd.DataFrame], db_path: str) -> None:
    """Persist raw tables into the ``raw`` schema of a DuckDB database."""
    # Ensure the parent directory exists. On a fresh checkout ``data/`` is
    # gitignored and absent, so DuckDB would otherwise fail to create the file.
    parent = Path(db_path).parent
    if parent != Path(""):
        parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(db_path)
    try:
        con.execute("CREATE SCHEMA IF NOT EXISTS raw;")
        for name, df in tables.items():
            con.register("_tmp_df", df)
            con.execute(f"CREATE OR REPLACE TABLE raw.{name} AS SELECT * FROM _tmp_df;")
            con.unregister("_tmp_df")
    finally:
        con.close()


def generate(
    db_path: str = "data/economy.duckdb",
    seed: int = 7,
    n_users: int = 2500,
    n_days: int = 140,
) -> dict[str, int]:
    """Generate synthetic raw tables and write them to ``db_path``.

    Returns a dict of table -> row count.
    """
    cfg = GenConfig(seed=seed, n_users=n_users, n_days=n_days)
    tables = generate_tables(cfg)
    write_to_duckdb(tables, db_path)
    return {name: len(df) for name, df in tables.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic game-economy data.")
    parser.add_argument("--db-path", default="data/economy.duckdb")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--n-users", type=int, default=2500)
    parser.add_argument("--n-days", type=int, default=140)
    args = parser.parse_args()

    counts = generate(
        db_path=args.db_path,
        seed=args.seed,
        n_users=args.n_users,
        n_days=args.n_days,
    )
    print(f"Wrote synthetic raw tables to {args.db_path} (schema: raw)")
    for name, count in counts.items():
        print(f"  raw.{name:<16} {count:>8,} rows")


if __name__ == "__main__":
    main()
