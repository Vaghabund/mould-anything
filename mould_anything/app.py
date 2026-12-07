"""The desktop window: pywebview (WebView2 on Windows) showing the local server's page.

  python main.py             native window
  python main.py --browser   same app in the default browser (dev; file pickers become text prompts)
  python main.py --debug     native window with the WebView2 dev tools

The page calls the native file dialogs through window.pywebview.api.<method>() (the Api class).
Closing the window ends webview.start(); the server thread is a daemon, so the process exits.
"""
from __future__ import annotations

import sys
import threading
from pathlib import Path

from . import APP_NAME, paths, server


class Api:
    """Exposed to the page as window.pywebview.api. Attributes starting with _ stay hidden
    (pywebview would otherwise try to expose the window object too)."""

    def __init__(self):
        self._window = None

    def _dialog(self, kind, setting: str, file_types=(), save_filename: str = ""):
        import webview
        start = paths.load_settings().get(setting, "")
        if start and not Path(start).is_dir():
            start = ""
        res = self._window.create_file_dialog(kind, directory=start, file_types=file_types,
                                              save_filename=save_filename)
        if not res:
            return None
        path = res if isinstance(res, str) else res[0]
        folder = path if kind == webview.FileDialog.FOLDER else str(Path(path).parent)
        paths.save_settings(**{setting: folder})
        return path

    def open_model(self):
        import webview
        return self._dialog(webview.FileDialog.OPEN, "model_dir", ("Meshes (*.stl;*.obj)", "All files (*.*)"))

    def open_config(self):
        import webview
        return self._dialog(webview.FileDialog.OPEN, "config_dir", ("Config (*.toml)", "All files (*.*)"))

    def choose_output(self):
        import webview
        return self._dialog(webview.FileDialog.FOLDER, "out_dir")

    def save_config_as(self, suggested: str = "params.toml"):
        import webview
        return self._dialog(webview.FileDialog.SAVE, "config_dir", ("Config (*.toml)",), save_filename=suggested)


def main() -> None:
    args = sys.argv[1:]
    if "--browser" in args:
        import webbrowser
        srv, url = server.start(8765)
        print(f"{APP_NAME} on {url}  (Ctrl+C to stop)")
        webbrowser.open(url)
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass
        return

    import webview
    _, url = server.start(0)
    api = Api()
    api._window = webview.create_window(APP_NAME, url, js_api=api, width=1440, height=920, min_size=(900, 600))
    webview.start(debug="--debug" in args, private_mode=True)
