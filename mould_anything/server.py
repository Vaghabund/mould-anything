"""Local HTTP server between the page (web/ui.html) and the active mode.

The page POSTs JSON to /api/<action>. Every request carries the paths the user picked:
  model   the candle (STL/OBJ), picked by hand, never searched for
  config  a .toml, or null for the bundled default
  out     the output folder
  set     the parameter changes made in the page
GET serves the page, the vendored three.js and (for the 3D preview) the STLs of the last build.
"""
from __future__ import annotations

import contextlib
import dataclasses
import importlib
import io
import json
import mimetypes
import re
import shutil
import subprocess
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from . import paths
from .modes import DEFAULT, MODES

mode = MODES[DEFAULT]

PRUSA_CANDIDATES = [
    Path(r"C:\Program Files\Prusa3D\PrusaSlicer\prusa-slicer.exe"),
    Path(r"C:\Program Files (x86)\Prusa3D\PrusaSlicer\prusa-slicer.exe"),
]
MIME = {".js": "text/javascript", ".html": "text/html; charset=utf-8", ".stl": "model/stl"}

_lock = threading.Lock()
_cache: dict = {}                  # fit key -> fitted model
_session = {"out": None}           # output folder of the last build (preview STLs are served from it)


# ------------------------------------------------------------------ dev convenience
def _watched():
    return [Path(m.__file__) for m in (mode.tc,) if getattr(m, "__file__", None)]


_mtimes = {} if paths.FROZEN else {f: f.stat().st_mtime for f in _watched()}


def reload_if_changed():
    """Pick up edits to totem_candle.py without restarting (source runs only: when frozen,
    module __file__ points into the bundle, where no .py exists)."""
    if paths.FROZEN:
        return
    for f, t in list(_mtimes.items()):
        if f.stat().st_mtime != t:
            importlib.reload(mode.tc)
            _cache.clear()
            _mtimes[f] = f.stat().st_mtime
            print(f"{f.name} changed, reloaded")


# ------------------------------------------------------------------ helpers
def find_prusa() -> str | None:
    for c in PRUSA_CANDIDATES:
        if c.exists():
            return str(c)
    return shutil.which("prusa-slicer")


def default_config() -> Path:
    return paths.resource_dir() / mode.DEFAULT_CONFIG


def config_path(req: dict) -> Path:
    c = req.get("config")
    return Path(c) if c else default_config()


def model_path(req: dict) -> Path | None:
    m = req.get("model")
    if not m:
        return None
    p = Path(m)
    if not p.is_file():
        raise ValueError(f"Model file not found: {p}")
    return p


def params_from(req: dict):
    return mode.load_params(config_path(req), req.get("set") or {})


def fitted_model(p, model: Path):
    d = {k: v for k, v in dataclasses.asdict(p).items() if k not in mode.FIT_FREE_KEYS}
    key = json.dumps([mode.NAME, str(model), model.stat().st_mtime, d], sort_keys=True, default=str)
    if key not in _cache:
        _cache.clear()
        _cache[key] = mode.fit(p, model)
    return _cache[key]


def param_list(p) -> list[dict]:
    out = []
    for f in dataclasses.fields(p):
        v = getattr(p, f.name)
        out.append({"name": f.name, "value": list(v) if isinstance(v, tuple) else v, "type": type(v).__name__})
    return out


def inside(path: Path, folder: Path) -> bool:
    return folder.resolve() in path.resolve().parents


# ------------------------------------------------------------------ actions
def act_state(_req):
    s = paths.load_settings()
    out = s.get("out_dir")
    return {"title": mode.TITLE, "mode": mode.NAME, "prusa": find_prusa() is not None,
            "out": out if out and Path(out).is_dir() else None, "default_config": mode.DEFAULT_CONFIG}


def act_load(req):
    p = params_from(req)
    log = io.StringIO()
    res = {"params": param_list(p)}
    try:
        model = model_path(req)
        if model is None:
            return {**res, "nomodel": True}
        with contextlib.redirect_stdout(log):
            res.update(mode.preview(p, fitted_model(p, model)))
    except Exception as e:                     # still send the form so another model can be picked
        traceback.print_exc()
        res["error"] = f"Could not load {req.get('model')!r}: {type(e).__name__}: {e}"
    res["log"] = log.getvalue()
    return res


def act_build(req):
    p = params_from(req)
    model = model_path(req)
    if model is None:
        raise ValueError("Open a candle first.")
    out_root = Path(req.get("out") or "")
    if not req.get("out") or not out_root.is_dir():
        raise ValueError("Choose an output folder first.")
    log = io.StringIO()
    with contextlib.redirect_stdout(log):
        out, files = mode.build(p, fitted_model(p, model), out_root)
    _session["out"] = out_root
    return {"dir": str(out), "rel": out.relative_to(out_root).as_posix(), "files": files, "log": log.getvalue()}


def act_optimize(req):
    p = params_from(req)
    model = model_path(req)
    if model is None:
        raise ValueError("Open a candle first.")
    with contextlib.redirect_stdout(io.StringIO()):
        fitted = fitted_model(p, model)
    return mode.optimize(p, fitted, int(req.get("n") or p.slices))


def act_slicer(req):
    exe = find_prusa()
    if not exe:
        raise ValueError("PrusaSlicer not found. Install it or put prusa-slicer on the PATH.")
    root = _session["out"]
    if root is None:
        raise ValueError("nothing to open, build the STLs first")
    files = []
    for f in req.get("files", []):
        path = root / f
        if not inside(path, root) or not path.is_file():
            raise ValueError(f"not an output file: {f}")
        files.append(str(path.resolve()))
    if not files:
        raise ValueError("nothing to open, build the STLs first")
    subprocess.Popen([exe, *files], close_fds=True)
    return {"opened": len(files)}


def toml_value(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(toml_value(x) for x in v) + "]"
    return json.dumps(str(v))


def act_save(req):
    """Save As: the current config's text with the changed values put in (comments kept)."""
    target = req.get("target")
    if not target:
        raise ValueError("no file name given")
    target = Path(target)
    if target.suffix.lower() != ".toml":
        target = target.with_suffix(".toml")
    p = params_from(req)
    base = config_path(req)
    text = base.read_text(encoding="utf-8") if base.exists() else ""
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
    return {"saved": str(target)}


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

    def _file(self, f: Path, folder: Path):
        if inside(f, folder) and f.is_file():
            ctype = MIME.get(f.suffix.lower()) or mimetypes.guess_type(f.name)[0] or "application/octet-stream"
            return self._send(200, f.read_bytes(), ctype)
        self._send(404, b"not found", "text/plain")

    def do_GET(self):
        path = unquote(urlparse(self.path).path)
        web = paths.web_dir()
        if path in ("/", "/index.html"):
            return self._file(web / "ui.html", web)
        if path.startswith("/vendor/"):
            return self._file(web / path.lstrip("/"), web / "vendor")
        if path.startswith("/out/") and _session["out"]:
            return self._file(_session["out"] / path.removeprefix("/out/"), _session["out"])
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


def start(port: int = 0) -> tuple[ThreadingHTTPServer, str]:
    """Start the server in a daemon thread on 127.0.0.1. Port 0 = any free port.
    Daemon thread: it dies with the app when the window closes."""
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}/"
