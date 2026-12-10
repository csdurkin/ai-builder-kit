# ai-builder-kit. `make demo` is the one command that must always work, offline, with the mock model.
PY := $(shell [ -x .venv/bin/python ] && echo .venv/bin/python || echo python3)
export PYTHONPATH := src

.PHONY: help install demo eval serve test clean seed

help:            ## list targets
	@grep -E '^[a-z]+:.*##' Makefile | sed 's/:.*##/\t/'

install:         ## create .venv and install core and dev requirements (needs network once)
	python3 -m venv .venv && .venv/bin/pip install -q --upgrade pip && .venv/bin/pip install -q -r requirements-dev.txt

demo:            ## load the seed data and run the tests (offline, mock)
	$(PY) -m kit.change.seed && $(PY) -m pytest -q

eval:            ## run the tests only; PLUGIN=name for one
	$(PY) -m kit.core.cli eval $(if $(PLUGIN),--plugin $(PLUGIN),)

serve:           ## start the page on http://localhost:5001
	$(PY) -m kit.core.cli serve --port 5001

test:            ## unit and parity tests
	$(PY) -m pytest -q

seed:            ## load the synthetic change register (12 requests) into results/state
	$(PY) -m kit.change.seed

clean:           ## remove results, state and caches
	rm -rf results .pytest_cache
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
