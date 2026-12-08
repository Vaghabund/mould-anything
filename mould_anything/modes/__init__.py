"""Mould modes.

A mode is a module that knows one kind of mould. The app shell (window, dialogs, viewer,
slicer, settings, server) only talks to a mode through these names:

  NAME, TITLE          id and window/heading text
  DEFAULT_CONFIG       file name of the bundled default config (in the resource folder)
  FIT_FREE_KEYS        params that do not change the fitted model (no refit needed)
  load_params(config: Path | None, sets: dict) -> params object (a dataclass)
  fit(params, model_path) -> fitted         the loaded and fitted model, cached by the shell
  preview(params, fitted) -> dict           what the viewer needs (JSON-able)
  optimize(params, fitted, n) -> dict       the cut optimisation
  build(params, fitted, out_root) -> (Path, [file names])

The candle mould is the only mode so far; a cement mould would be a second module here.
"""
from . import candle

MODES = {candle.NAME: candle}
DEFAULT = candle.NAME
