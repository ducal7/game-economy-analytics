# Game Economy Analytics -- reproducible local pipeline.
# Usage: make all   (data -> build -> plots)
.PHONY: all data build plots dashboard test lint clean

# Use the repo as the dbt profiles dir so the committed profiles.yml is found
# and the DuckDB path stays relative -- no secrets, no global config.
export DBT_PROFILES_DIR := $(CURDIR)

PY ?= python

data: ## Generate synthetic raw tables into the DuckDB warehouse
	$(PY) -m economy.generate

build: ## Run dbt build (staging -> marts + tests)
	dbt build

plots: ## Render committed result plots (PNG) from the marts
	$(PY) -m economy.plots

dashboard: ## Launch the Streamlit dashboard
	streamlit run streamlit_app.py

test: ## Run the pytest suite
	pytest

lint: ## Run ruff
	ruff check .

all: data build plots ## Full pipeline: data -> dbt build -> plots

clean: ## Remove generated artifacts (keeps committed plots)
	rm -rf data/*.duckdb target logs dbt_packages
