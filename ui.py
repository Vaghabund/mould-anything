r"""
Small local UI for the totem candle generator.

  .\.venv\Scripts\python.exe ui.py          (opens http://localhost:8765 in the browser)

Shows the fitted candle in 3D with the wedge cuts and the surfaces that would catch in red,
lets you turn the cut angle live, builds the STLs and opens them in PrusaSlicer.
Everything runs through totem_candle.py, so the result is the same as on the command line.
"""
from __future__ import annotations

import base64
import contextlib
import dataclasses
import importlib
import io
import json
import re
import shutil
import subprocess
import sys
import threading
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

import numpy as np

import totem_candle as tc

HERE = tc.HERE
PORT = 8765
MESH_EXT = {".stl", ".obj"}
SKIP_DIRS = {".venv", ".git", "out", "__pycache__", "node_modules"}
# changing these only moves the cuts, so the fitted candle can be reused
PHASE_KEYS = {"slice_phase", "auto_phase", "catch_warn", "cut_angles", "auto_cuts", "min_wedge", "max_wedge"}
PRUSA_CANDIDATES = [
    Path(r"C:\Program Files\Prusa3D\PrusaSlicer\prusa-slicer.exe"),
    Path(r"C:\Program Files (x86)\Prusa3D\PrusaSlicer\prusa-slicer.exe"),
]

_lock = threading.Lock()
_cache: dict = {}          # key -> (Params, Manifold, Trimesh)
_script_mtime = Path(tc.__file__).stat().st_mtime


def reload_if_changed():
    """Pick up edits to totem_candle.py without restarting the UI."""
    global _script_mtime
    m = Path(tc.__file__).stat().st_mtime
    if m != _script_mtime:
        importlib.reload(tc)
        _cache.clear()
        _script_mtime = m
        print("totem_candle.py changed, reloaded")


def find_prusa() -> str | None:
    for c in PRUSA_CANDIDATES:
        if c.exists():
            return str(c)
    return shutil.which("prusa-slicer")


def list_configs() -> list[str]:
    return sorted(f.name for f in HERE.glob("params*.toml"))


def list_candles() -> list[str]:
    """STL/OBJ files in the repo and in the project folder above it (not in out/ or .venv)."""
    found = []
    for root in (HERE, HERE.parent):
        for f in root.rglob("*"):
            if f.suffix.lower() not in MESH_EXT or any(part in SKIP_DIRS for part in f.relative_to(root).parts):
                continue
            if root is HERE.parent and HERE in f.parents:
                continue                       # already listed from the repo
            try:
                found.append(f.relative_to(HERE).as_posix())
            except ValueError:
                found.append("../" + f.relative_to(HERE.parent).as_posix())
    return sorted(set(found))


def params_from(req: dict) -> tc.Params:
    config = HERE / req.get("config", "params.toml")
    sets = [f"{k}={json.dumps(v)}" for k, v in (req.get("set") or {}).items()]
    try:
        return tc.load_params(config, sets)
    except SystemExit as e:                    # load_params exits on unknown keys
        raise ValueError(str(e)) from None


def fit_key(p: tc.Params) -> str:
    d = {k: v for k, v in dataclasses.asdict(p).items() if k not in PHASE_KEYS}
    return json.dumps(d, sort_keys=True, default=str)


def fitted_candle(p: tc.Params):
    key = fit_key(p)
    if key not in _cache:
        _cache.clear()
        candle, tm = tc.load_candle(p)
        _cache[key] = (candle, tm)
    return _cache[key]


def b64(a: np.ndarray, dtype) -> str:
    return base64.b64encode(np.ascontiguousarray(a, dtype=dtype).tobytes()).decode()


def param_list(p: tc.Params) -> list[dict]:
    out = []
    for f in dataclasses.fields(p):
        v = getattr(p, f.name)
        out.append({"name": f.name, "value": list(v) if isinstance(v, tuple) else v,
                    "type": type(v).__name__})
    return out


# ------------------------------------------------------------------ actions
def act_state(_req):
    return {"configs": list_configs(), "candles": list_candles(), "prusa": find_prusa() is not None}


def act_load(req):
    p = params_from(req)
    log = io.StringIO()
    try:
        with contextlib.redirect_stdout(log):
            _, tm = fitted_candle(p)
            best = tc.best_phase(p, tm)
    except Exception as e:                     # still send the form so another candle can be picked
        traceback.print_exc()
        return {"params": param_list(p), "error": f"Could not load the candle {p.candle_file!r}: "
                f"{type(e).__name__}: {e}", "log": log.getvalue()}
    tri = tm.triangles.reshape(-1, 9)
    return {
        "params": param_list(p),
        "shell_r": p.shell_r,
        "best_phase": best,
        "stub_bottom": float(tm.metadata.get("stub_bottom", p.height - p.top_stub_h)),
        "base_top": float(tm.metadata.get("base_top", p.floor)),
        "faces": len(tri),
        "positions": b64(tri, np.float32),
        "normals": b64(tm.face_normals, np.float32),
        "areas": b64(tm.area_faces, np.float32),
        "keep": b64(tc.catch_mask(p, tm), np.uint8),
        "log": log.getvalue(),
    }


def act_build(req):
    p = params_from(req)
    log = io.StringIO()
    with contextlib.redirect_stdout(log):
        candle, tm = fitted_candle(p)
        out, files = tc.build(p, candle, tm)
    rel = out.relative_to(HERE).as_posix()
    return {"dir": rel, "files": files, "log": log.getvalue()}


def act_optimize(req):
    p = params_from(req)
    with contextlib.redirect_stdout(io.StringIO()):
        _, tm = fitted_candle(p)
    cuts = tc.optimize_cuts(p, tm, int(req.get("n") or p.slices))
    per = tc.undercut_report(p, tm, cuts)
    return {"cuts": cuts, "catch": per}


def act_slicer(req):
    exe = find_prusa()
    if not exe:
        raise ValueError("PrusaSlicer not found. Install it or put prusa-slicer on the PATH.")
    paths = []
    for f in req.get("files", []):
        path = (HERE / f).resolve()
        if HERE not in path.parents or not path.exists():
            raise ValueError(f"not an output file: {f}")
        paths.append(str(path))
    if not paths:
        raise ValueError("nothing to open, build the STLs first")
    subprocess.Popen([exe, *paths], close_fds=True)
    return {"opened": len(paths)}


def toml_value(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(toml_value(x) for x in v) + "]"
    return json.dumps(str(v))


def act_save(req):
    """Write the base config with the changed values into params_<year>.toml (comments kept)."""
    p = params_from(req)
    base = HERE / req.get("config", "params.toml")
    text = base.read_text(encoding="utf-8") if base.exists() else ""
    target = HERE / f"params_{p.year}.toml"
    if target.exists() and target != base and not req.get("overwrite"):
        return {"exists": target.name}
    changed = dict(req.get("set") or {})
    changed["year"] = p.year
    for k, v in changed.items():
        line = f"{k} = {toml_value(getattr(p, k))}"
        pat = re.compile(rf"^{re.escape(k)}\s*=\s*(\"[^\"]*\"|\[[^\]]*\]|[^#\n]*?)(\s*#.*)?$", re.M)
        if pat.search(text):
            text = pat.sub(lambda m: line + (m.group(2) or ""), text, count=1)
        else:
            text += f"\n{line}"
    target.write_text(text.rstrip() + "\n", encoding="utf-8")
    return {"saved": target.name}


ACTIONS = {"state": act_state, "load": act_load, "build": act_build, "optimize": act_optimize,
           "slicer": act_slicer, "save": act_save}


# ------------------------------------------------------------------ server
class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code: int, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = unquote(urlparse(self.path).path)
        if path in ("/", "/index.html"):
            return self._send(200, (HERE / "ui.html").read_bytes(), "text/html; charset=utf-8")
        if path.startswith("/out/"):
            f = (HERE / path.lstrip("/")).resolve()
            if (HERE / "out") in f.parents and f.is_file():
                return self._send(200, f.read_bytes(), "model/stl")
        self._send(404, b"not found", "text/plain")

    def do_POST(self):
        name = urlparse(self.path).path.removeprefix("/api/")
        if name not in ACTIONS:
            return self._send(404, b"not found", "text/plain")
        try:
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            with _lock:
                reload_if_changed()
                res = ACTIONS[name](req)
            self._send(200, json.dumps(res).encode(), "application/json")
        except Exception as e:  # report every failure to the page instead of dying
            traceback.print_exc()
            self._send(400, json.dumps({"error": f"{type(e).__name__}: {e}"}).encode(), "application/json")


def main():
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    url = f"http://localhost:{PORT}"
    print(f"Totem candle UI on {url}  (Ctrl+C to stop)")
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
