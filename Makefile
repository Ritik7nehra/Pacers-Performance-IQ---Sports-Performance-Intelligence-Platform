.PHONY: setup setup-dev demo quick dashboard test lint sql notebooks r docker clean

PYTHON ?= python

setup:
	$(PYTHON) -m pip install -r requirements.txt

setup-dev:
	$(PYTHON) -m pip install -r requirements-dev.txt

demo:
	$(PYTHON) -m src.run_pipeline

quick:
	$(PYTHON) -m src.run_pipeline --quick

dashboard:
	$(PYTHON) -m streamlit run dashboard/app.py

test:
	$(PYTHON) -m pytest --cov=src --cov-report=term

lint:
	$(PYTHON) -m ruff check .

sql:
	dbt build --project-dir dbt --profiles-dir dbt

notebooks:
	for n in notebooks/*.ipynb; do $(PYTHON) -m jupyter execute --inplace $$n || exit 1; done

r:
	Rscript r/test_reliability.R

docker:
	docker compose up --build

clean:
	rm -rf data/raw/*.csv data/clean data/quality data/processed/*.csv data/ground_truth outputs warehouse.sqlite warehouse.duckdb dbt/target dbt/logs
