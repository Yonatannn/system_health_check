"""Where the apps keep their data on the local machine.

The technician app stores the imported bundle in a per-user, writable location
that never requires administrator rights and is never a system directory:

  * Windows : %LOCALAPPDATA%\\GroundStationHealthCheck\\bundle
  * other   : ~/.local/share/GroundStationHealthCheck/bundle   (dev convenience)

This is the *only* place the technician app writes. The health check itself
writes nothing; importing a bundle writes only here. An override env var
(GSHC_HOME) makes development and testing easy.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR_NAME = "GroundStationHealthCheck"
_ENV_OVERRIDE = "GSHC_HOME"


def app_home() -> Path:
    override = os.environ.get(_ENV_OVERRIDE)
    if override:
        return Path(override)
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return Path(base) / APP_DIR_NAME
    return Path.home() / ".local" / "share" / APP_DIR_NAME


def bundle_store_dir() -> Path:
    """The installed-bundle directory the technician check reads from."""
    return app_home() / "bundle"


def ensure_home() -> Path:
    home = app_home()
    home.mkdir(parents=True, exist_ok=True)
    return home
