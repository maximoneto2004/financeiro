# Atalhos para quem tem `make`. No Windows sem make, use os comandos python direto.
PYTHON ?= python3

.PHONY: app dev setup check

app:
	$(PYTHON) scripts/dev.py --app

dev:
	$(PYTHON) scripts/dev.py

setup:
	$(PYTHON) scripts/dev.py --setup

check:
	$(PYTHON) scripts/check.py
