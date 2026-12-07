# Atalhos para quem tem `make`. No Windows sem make, use os comandos python direto.
PYTHON ?= python3

.PHONY: dev setup check

dev:
	$(PYTHON) scripts/dev.py

setup:
	$(PYTHON) scripts/dev.py --setup

check:
	$(PYTHON) scripts/check.py
