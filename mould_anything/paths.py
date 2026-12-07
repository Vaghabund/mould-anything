"""Where things live.

Bundled read-only resources (web UI, three.js, default params.toml) sit next to the source when
run from Python, and in PyInstaller's unpack folder (sys._MEIPASS, i.e. the _internal folder of
the dist) when frozen. Nothing is ever written there: user settings go to %APPDATA%.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from . import APP_NAME

FROZEN = getattr(sys, "frozen", False)


def resource_dir() -> Path:
    if FROZEN:
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent      # the repo root


def web_dir() -> Path:
    return resource_dir() / "web"


def data_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    return Path(base) / APP_NAME


SETTINGS_FILE = data_dir() / "settings.json"


def load_settings() -> dict:
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_settings(**changes) -> dict:
    s = load_settings()
    s.update({k: v for k, v in changes.items() if v is not None})
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps(s, indent=2), encoding="utf-8")
    return s
