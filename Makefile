.PHONY: setup demo dashboard report test clean

setup:
	python -m pip install -r requirements.txt

demo:
	python -m src.run_pipeline

dashboard:
	streamlit run dashboard/app.py

report:
	python -m src.export_static_dashboard

test:
	python -m pytest

clean:
	rm -f data/processed/*.csv warehouse.sqlite outputs/*.html outputs/*.csv
