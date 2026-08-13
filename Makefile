.PHONY: run test benchmark docker
run:
	PYTHONPATH=src python start_ui.py
test:
	PYTHONPATH=src python -m unittest discover -s tests -v
benchmark:
	PYTHONPATH=src python scripts/run_benchmark.py
docker:
	docker compose --profile enterprise up --build
