"""Generate static result plots (PNG) from the DuckDB marts.

These images are committed so the README can show results without launching the
Streamlit dashboard. Run via ``python -m economy.plots`` (or ``make plots``)
*after* ``make data && make build``.
"""

from __future__ import annotations

import argparse
import os

import duckdb
import matplotlib

matplotlib.use("Agg")  # headless / CI-safe backend
import matplotlib.pyplot as plt  # noqa: E402

plt.rcParams.update(
    {
        "figure.dpi": 110,
        "axes.grid": True,
        "grid.alpha": 0.25,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "font.size": 10,
    }
)

ACCENT = "#2563eb"
ACCENT_2 = "#f59e0b"
SINK_C = "#dc2626"


def _q(con: duckdb.DuckDBPyConnection, sql: str):
    return con.execute(sql).fetchdf()


def plot_retention_curve(con: duckdb.DuckDBPyConnection, path: str) -> None:
    df = _q(con, "select day_offset, retention from main.mart_retention_curve order by day_offset")
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot(df["day_offset"], df["retention"], marker="o", color=ACCENT, lw=2, ms=4)
    for d in (1, 7, 30):
        row = df.loc[df["day_offset"] == d]
        if not row.empty:
            y = float(row["retention"].iloc[0])
            ax.annotate(
                f"D{d}: {y:.0%}",
                (d, y),
                textcoords="offset points",
                xytext=(6, 8),
                fontsize=9,
                color=ACCENT,
            )
    ax.set_title("Pooled retention curve (D0-D30)")
    ax.set_xlabel("Days since signup")
    ax.set_ylabel("Retention")
    ax.set_ylim(0, 1.02)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def plot_funnel(con: duckdb.DuckDBPyConnection, path: str) -> None:
    df = _q(
        con,
        "select stage, users, conversion_from_top from main.mart_funnel order by stage_order",
    )
    fig, ax = plt.subplots(figsize=(7, 4))
    bars = ax.barh(df["stage"], df["users"], color=ACCENT)
    ax.invert_yaxis()
    for bar, users, conv in zip(bars, df["users"], df["conversion_from_top"], strict=True):
        ax.text(
            bar.get_width(),
            bar.get_y() + bar.get_height() / 2,
            f"  {int(users):,} ({conv:.1%})",
            va="center",
            fontsize=9,
        )
    ax.set_title("Player lifecycle funnel")
    ax.set_xlabel("Users")
    ax.margins(x=0.18)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def plot_dau_mau(con: duckdb.DuckDBPyConnection, path: str) -> None:
    df = _q(
        con,
        "select activity_date, dau, mau, stickiness from main.mart_dau_mau order by activity_date",
    )
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(df["activity_date"], df["mau"], color=ACCENT, lw=2, label="MAU (30d)")
    ax.plot(df["activity_date"], df["dau"], color=ACCENT_2, lw=1.5, label="DAU")
    ax.set_ylabel("Active users")
    ax.set_xlabel("Date")
    ax.set_title("DAU / MAU trend and stickiness")
    ax.legend(loc="upper left")

    ax2 = ax.twinx()
    ax2.plot(df["activity_date"], df["stickiness"], color="#6b7280", lw=1, ls="--", alpha=0.7)
    ax2.set_ylabel("Stickiness (DAU/MAU)", color="#6b7280")
    ax2.set_ylim(0, max(0.5, float(df["stickiness"].max()) * 1.2))
    ax2.grid(False)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def plot_economy_balance(con: duckdb.DuckDBPyConnection, path: str) -> None:
    df = _q(
        con,
        """
        select flow_date, coins_sourced, coins_sunk, circulating_float
        from main.mart_economy_daily order by flow_date
        """,
    )
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(8, 6), sharex=True)
    ax1.plot(df["flow_date"], df["coins_sourced"], color=ACCENT, lw=1.6, label="Sources (coins in)")
    ax1.plot(df["flow_date"], df["coins_sunk"], color=SINK_C, lw=1.6, label="Sinks (coins out)")
    ax1.fill_between(
        df["flow_date"], df["coins_sunk"], df["coins_sourced"], color=ACCENT, alpha=0.10
    )
    ax1.set_ylabel("Coins / day")
    ax1.set_title("Economy balance: sources vs sinks")
    ax1.legend(loc="upper left")

    ax2.plot(df["flow_date"], df["circulating_float"], color="#059669", lw=2)
    ax2.set_ylabel("Circulating float")
    ax2.set_xlabel("Date")
    ax2.set_title("Cumulative circulating soft-currency (house float)")
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def generate_plots(db_path: str = "data/economy.duckdb", out_dir: str = "reports") -> list[str]:
    """Render all committed plots from the marts; returns written file paths."""
    os.makedirs(out_dir, exist_ok=True)
    con = duckdb.connect(db_path, read_only=True)
    try:
        targets = {
            "retention_curve.png": plot_retention_curve,
            "funnel.png": plot_funnel,
            "dau_mau.png": plot_dau_mau,
            "economy_balance.png": plot_economy_balance,
        }
        written = []
        for name, fn in targets.items():
            path = os.path.join(out_dir, name)
            fn(con, path)
            written.append(path)
        return written
    finally:
        con.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Render mart plots to PNG.")
    parser.add_argument("--db-path", default="data/economy.duckdb")
    parser.add_argument("--out-dir", default="reports")
    args = parser.parse_args()
    written = generate_plots(db_path=args.db_path, out_dir=args.out_dir)
    print("Wrote plots:")
    for path in written:
        print(f"  {path}")


if __name__ == "__main__":
    main()
