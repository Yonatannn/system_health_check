# Developer convenience targets (macOS / Linux).
# The GUI needs PySide6, which has no wheels for Python 3.14 yet — so the venv
# is built on python3.12. Adjust PYTHON below if your interpreter differs.
#
# The venv lives OUTSIDE the project tree on purpose: in a git worktree, tools
# that reset untracked files would otherwise half-delete an in-tree .venv and
# break the Qt plugins ("Could not find the Qt platform plugin 'cocoa'").

PYTHON ?= python3.12
VENV ?= $(HOME)/.local/share/GroundStationHealthCheck/venv
PY := $(VENV)/bin/python

.PHONY: help setup run-tech run-dev test smoke demo-bundle clean

help:
	@echo "Targets:"
	@echo "  setup        Create the venv (python3.12) and install PySide6"
	@echo "  run-tech     Launch the Technician health-check app (native window)"
	@echo "  run-dev      Launch the Developer bundle-builder app (coming soon)"
	@echo "  demo-bundle  Build + import a demo bundle so the tech app isn't empty"
	@echo "  test         Run the headless core self-tests"
	@echo "  smoke        Construct the GUIs offscreen (no display needed)"
	@echo "  clean        Remove the venv and local app data"

setup:
	$(PYTHON) -m venv $(VENV)
	$(PY) -m pip install --upgrade pip
	$(PY) -m pip install -r requirements.txt
	@echo "\nDone. Now: make run-tech"

run-tech:
	$(PY) tech_main.py

run-dev:
	$(PY) dev_main.py

test:
	$(PY) scripts/selftest_bundle.py
	$(PY) scripts/selftest_engine.py

smoke:
	$(PY) scripts/smoke_gui.py

demo-bundle:
	$(PY) scripts/make_demo_bundle.py

clean:
	rm -rf $(VENV)
	rm -rf "$$HOME/.local/share/GroundStationHealthCheck"
