"""Candle mould mode: a thin adapter from the app shell to totem_candle.py."""
from __future__ import annotations

import base64
import json
from pathlib import Path

import numpy as np

import totem_candle as tc                     # the geometry; also runs on its own as the CLI

NAME = "candle"
TITLE = "Totem candle mould"
DEFAULT_CONFIG = "params.toml"
# changing these only moves the cuts, so the fitted candle can be reused
FIT_FREE_KEYS = {"slice_phase", "auto_phase", "catch_warn", "cut_angles", "auto_cuts", "min_wedge", "max_wedge"}


def load_params(config: Path | None, sets: dict) -> tc.Params:
    overrides = [f"{k}={json.dumps(v)}" for k, v in (sets or {}).items()]
    try:
        return tc.load_params(config, overrides)
    except SystemExit as e:                    # load_params exits on unknown keys
        raise ValueError(str(e)) from None


def fit(p: tc.Params, model_path: Path):
    return tc.load_candle(p, model_path)       # (Manifold, Trimesh)


def _b64(a: np.ndarray, dtype) -> str:
    return base64.b64encode(np.ascontiguousarray(a, dtype=dtype).tobytes()).decode()


def preview(p: tc.Params, fitted) -> dict:
    _, tm = fitted
    tri = tm.triangles.reshape(-1, 9)
    return {
        "shell_r": p.shell_r,
        "best_phase": tc.best_phase(p, tm),
        "stub_bottom": float(tm.metadata.get("stub_bottom", p.height - p.top_stub_h)),
        "base_top": float(tm.metadata.get("base_top", p.floor)),
        "faces": len(tri),
        "positions": _b64(tri, np.float32),
        "normals": _b64(tm.face_normals, np.float32),
        "areas": _b64(tm.area_faces, np.float32),
        "keep": _b64(tc.catch_mask(p, tm), np.uint8),
    }


def optimize(p: tc.Params, fitted, n: int) -> dict:
    _, tm = fitted
    cuts = tc.optimize_cuts(p, tm, n)
    return {"cuts": cuts, "catch": tc.undercut_report(p, tm, cuts)}


def build(p: tc.Params, fitted, out_root: Path):
    candle, tm = fitted
    return tc.build(p, out_root, candle=candle, candle_tm=tm)
