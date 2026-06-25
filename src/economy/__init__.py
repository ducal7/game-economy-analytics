"""Synthetic game-economy analytics package.

Provides a seeded synthetic data generator (`economy.generate`) and plotting
utilities (`economy.plots`) for a free, local analytics warehouse built on
DuckDB + dbt-core, with a Streamlit dashboard on top.
"""

__version__ = "1.0.0"

DEFAULT_DB_PATH = "data/economy.duckdb"
