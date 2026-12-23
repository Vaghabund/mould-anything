# Building and releasing

[Back to the README](../README.md)

## From source

Windows, Python 3.14:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

`--browser` opens the same app in the browser, where the file pickers become text prompts;
`--debug` adds the dev tools to the window.

Tests (a few seconds; they build the example candle and go through the app's local API):

```powershell
.\.venv\Scripts\python.exe -m unittest discover tests
```

## Portable app

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1 -Zip
```

creates or refreshes `.venv`, installs the requirements and PyInstaller, and writes
`dist\mould-anything\` and `dist\mould-anything-<version>-portable.zip`.

## Installer

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1 -Installer
```

also writes `dist\mould-anything-setup.exe` from `installer.iss`. It needs
[Inno Setup 6](https://jrsoftware.org/isinfo.php) once (`winget install JRSoftware.InnoSetup`).
The wizard asks whether to install for all users (Program Files, needs admin) or just for you
(no admin), offers a desktop shortcut, adds a Start menu entry and an uninstaller in Windows
Settings → Apps. The version comes from `__version__` in `mould_anything/__init__.py`; raise it
for each release and installing over an older one updates it in place. The settings in
`%APPDATA%\mould-anything` are kept on uninstall. The app needs the Edge WebView2 runtime,
which Windows 11 and up-to-date Windows 10 already have.

## Release

1. Raise `__version__` in `mould_anything/__init__.py` and merge to `main`.
2. Tag that commit with the same number and push the tag: `git tag v1.0.0`, `git push origin v1.0.0`.
3. The `release` workflow runs the tests, builds the zip and the installer and attaches both to
   a **draft** release. Check it on GitHub and publish.

## How it fits together

| Part | Job |
|---|---|
| `main.py` | entry point (also what PyInstaller bundles) |
| `mould_anything/app.py` | the window (pywebview, i.e. Edge WebView2) and the native file dialogs |
| `mould_anything/server.py` | local HTTP server on a free port: the page, three.js, the actions |
| `mould_anything/paths.py` | bundled files (source folder, or `_internal` when frozen) and `settings.json` |
| `mould_anything/modes/` | one module per mould type; `candle.py` adapts `totem_candle.py` |
| `web/ui.html`, `web/vendor/three/` | the page and three.js r160, so it works offline |
| `tests/`, `examples/` | the tests and the candle they (and you) can try |
