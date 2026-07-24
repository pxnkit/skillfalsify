.PHONY: setup lint typecheck test test-mutations test-sandbox test-replay test-calibration test-concurrency smoke benchmark-small paper-smoke demo docker-up docker-test reproduce-mini

PYTHON ?= python

setup:
	$(PYTHON) scripts/task.py setup

lint:
	$(PYTHON) scripts/task.py lint

typecheck:
	$(PYTHON) scripts/task.py typecheck

test:
	$(PYTHON) scripts/task.py test

test-mutations:
	$(PYTHON) scripts/task.py test-mutations

test-sandbox:
	$(PYTHON) scripts/task.py test-sandbox

test-replay:
	$(PYTHON) scripts/task.py test-replay

test-calibration:
	$(PYTHON) scripts/task.py test-calibration

test-concurrency:
	$(PYTHON) scripts/task.py test-concurrency

smoke:
	$(PYTHON) scripts/task.py smoke

benchmark-small:
	$(PYTHON) scripts/task.py benchmark-small

paper-smoke:
	$(PYTHON) scripts/task.py paper-smoke

demo:
	$(PYTHON) scripts/task.py demo

docker-up:
	$(PYTHON) scripts/task.py docker-up

docker-test:
	$(PYTHON) scripts/task.py docker-test

reproduce-mini:
	$(PYTHON) scripts/task.py reproduce-mini
