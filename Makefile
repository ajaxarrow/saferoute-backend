PY := .venv/bin/python

.PHONY: setup dev test

setup:
	python3 -m venv .venv
	$(PY) -m pip install --quiet --upgrade pip
	$(PY) -m pip install --quiet -r requirements-dev.txt
	@test -f .env || (cp .env.example .env && echo "Created .env - add your ORS_API_KEY")
	$(PY) manage.py check

dev:
	$(PY) manage.py runserver 0.0.0.0:8000

test:
	$(PY) -m pytest -q
