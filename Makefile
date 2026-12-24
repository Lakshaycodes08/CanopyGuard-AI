PYTHON ?= python

.PHONY: check test lint format format-check hygiene pip-check compile paper

check: lint format-check test pip-check compile

test:
	$(PYTHON) -m pytest

lint:
	$(PYTHON) -m ruff check .
	$(PYTHON) scripts/check_text_hygiene.py

format:
	$(PYTHON) -m ruff format .
	$(PYTHON) -m ruff check . --fix

format-check:
	$(PYTHON) -m ruff format --check .

hygiene:
	$(PYTHON) scripts/check_text_hygiene.py

pip-check:
	$(PYTHON) -m pip check

compile:
	$(PYTHON) -m compileall -q src tests scripts

paper:
	cd paper && latexmk -pdf main.tex
	cd paper/igarss && latexmk -pdf igarss_ieeetran.tex
