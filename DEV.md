# Developer setup (macOS)

The apps use **PySide6 (Qt6)**. PySide6 has no wheels for Python 3.14 yet, so the
dev venv is built on **python3.12** (you already have it via Homebrew).

## One-time setup

```bash
make setup        # creates .venv on python3.12 and installs PySide6
```

If `python3.12` isn't on your PATH:

```bash
brew install python@3.12
make setup PYTHON=python3.12
```

## See the GUI

```bash
make demo-bundle  # builds + imports a demo bundle (Copter + Plane) so it isn't empty
make run-tech     # opens the Technician health-check window (native macOS window)
```

On macOS the check engine uses **mock network adapters** (Ethernet 1 @
192.168.1.100/24, Ethernet 2 @ 192.168.2.100/24), so you can exercise the full
UI without Windows. The demo bundle's expectations match those mocks, so a
*Run Check* shows realistic results. Real adapter/IP/ping checks only run on
Windows.

`make run-dev` will launch the Developer bundle-builder app once it lands.

## Verify without a display

```bash
make test         # headless core self-tests (hashing, bundle, engine)
make smoke        # constructs the GUIs under Qt 'offscreen' — catches API errors
```

Both run in CI-style with no monitor required.

## Why not a devcontainer?

For **seeing the GUI on a Mac**, a local venv is the better tool. A devcontainer
runs Linux, so its Qt windows can't draw to the native macOS desktop — you'd
have to run a VNC server inside the container and view it through a browser tab
(noVNC). That's slower, fiddlier, and not a native window.

A devcontainer is worth adding if you later want a fully reproducible *headless*
environment (CI, onboarding a teammate, or pinning the toolchain regardless of
local Homebrew state). It would run `make test` / `make smoke`, not display the
GUI. Ask and it can be added for that purpose.

> The Windows `.exe` builds must still be produced on Windows (PyInstaller is not
> a cross-compiler); a Linux container can't produce them either.
