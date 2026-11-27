.PHONY: install run test lint
install:
	python -m pip install -e '.[dev]'
run:
	uvicorn ai_company.api:app --reload
test:
	pytest -q
lint:
	ruff check src tests
