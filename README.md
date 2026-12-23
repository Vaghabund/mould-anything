# mould-anything

[![test](https://github.com/Vaghabund/mould-anything/actions/workflows/test.yml/badge.svg)](https://github.com/Vaghabund/mould-anything/actions/workflows/test.yml)

Generates a 3D-printable, multi-part casting mould from a closed triangle mesh. The mould is a
cylinder cut into radial wedges that stand on a baseplate inside a PVC pipe. The positions of the
cuts are optimized so that undercuts on the model block demoulding as little as possible.

It comes as a Windows desktop app and as a Python command-line script. The only mould type so far
is a stackable candle, with a peg on top and a matching recess underneath.

![App window: candle model with four cut planes, tinted by wedge, undercut surface in red](docs/images/app.webp)

## Contents

- [Installation](#installation)
- [Quick start](#quick-start)
- [Command line](#command-line)
- [Input](#input)
- [Output](#output)
- [Configuration](#configuration)
- [How it works](#how-it-works)
- [Limitations](#limitations)
- [Development](#development)
- [License](#license)

## Installation

### Prebuilt app

Requires 64-bit Windows 10 or 11 with the Edge WebView2 runtime, which Windows 11 and up-to-date
Windows 10 already have. Python is not needed. Download from
[Releases](https://github.com/Vaghabund/mould-anything/releases):

| File | Use |
|---|---|
| `mould-anything-setup.exe` | installer, per user or for all users |
| `mould-anything-<version>-portable.zip` | unzip and run `mould-anything.exe` |

The binaries are not signed. If SmartScreen blocks the first start, choose **More info → Run anyway**.

### From source

Requires Windows and Python 3.14.

```powershell
git clone https://github.com/Vaghabund/mould-anything.git
cd mould-anything
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

| Flag for `main.py` | Effect |
|---|---|
| `--browser` | serves the app on `http://127.0.0.1:8765` and opens the default browser |
| `--debug` | opens the window with the WebView2 dev tools |

## Quick start

1. **Candle → Open…** and pick `examples/three_ears.stl`.
2. Set `candle_up_axis` to `z` and press **Update preview**.
3. Press **Optimize cuts**. Every wedge should end at 0 mm² of catch (undercut area).
4. **Output → Choose…** a folder, then **Build STLs**.

Every control is described in [docs/usage.md](docs/usage.md).

## Command line

`totem_candle.py` runs the same generator without the app:

```powershell
.\.venv\Scripts\python.exe totem_candle.py examples/three_ears.stl --out out --set candle_up_axis=z year=TEST auto_cuts=true
```

| Argument | Default | Meaning |
|---|---|---|
| `candle` | required | input mesh, STL or OBJ |
| `--config` | `params.toml` next to the script | parameter file |
| `--out` | `out` | output folder; files go to `<out>/<year>/` |
| `--set KEY=VALUE …` | none | overrides single parameters from the config |

It prints the fit, the cut angles, the catch per wedge and any warnings. `undercut_check.py` takes
the same arguments and writes a plot of catch against cut angle to `undercut_report.png`.

## Input

- STL or OBJ. The mesh must be a closed solid. Small holes are filled where possible; otherwise the
  run stops with an error.
- Any size or position. With `candle_fit = "auto"` the model is scaled to the mould height and
  centred where the wedges catch least.
- `candle_up_axis` has to match the file: `"y"` (default) for Fusion exports, `"z"` for most others.

## Output

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/images/mould-light.webp">
  <img src="docs/images/mould.webp" alt="Exploded view: wick holder on top, four wedges around the candle, baseplate with pins below" width="640">
</picture>

| File | Part |
|---|---|
| `wedge_01_of_04.stl` … | mould wall, one file per wedge |
| `baseplate_<year>.stl` | floor, plug with raised year and magnet hole, one locating pin per wedge |
| `wick_holder.stl` | bar that clips over the pipe and centres the wick |
| `preview_candle_<year>.stl` | the resulting candle, for checking only |

## Configuration

Parameters are read from a TOML file; anything left out keeps its default. Lengths are in
millimetres, angles in degrees. [`params.toml`](params.toml) is the commented default and
[`params_2026.toml`](params_2026.toml) a real example. The most used ones:

| Key | Default | Meaning |
|---|---|---|
| `year` | `"2025"` | text on the baseplate, also the output subfolder |
| `candle_up_axis` | `"y"` | up axis of the input file |
| `pipe_id` | 104 | inner diameter of the PVC pipe |
| `height` | 68 | height of the mould shell |
| `slices` | 4 | number of wedges |
| `auto_cuts` | `false` | search for unequal cuts instead of equal ones |
| `cut_angles` | `[]` | fixed cut positions; overrides `slices` |
| `catch_warn` | 60 | warn when a wedge catches more than this (mm²) |
| `seam_gap` | 0 | gap between neighbouring wedges |
| `fit_clearance` | 0.15 | gap per side at the rim and pins |

More parameters and all warnings are explained in [docs/how-it-works.md](docs/how-it-works.md).

## How it works

1. **Fit.** The mesh is rotated, scaled and placed on the mould axis. A base cylinder and a top peg
   are added, and the recess is cut from the bottom.
2. **Undercuts.** Each wedge is pulled straight outwards along its centre line `d`. A triangle with
   area `A` and normal `n` hooks its wedge when `n · d < 0`, and adds `A · −(n · d)` to that wedge's
   *catch*. Triangles that no wedge touches are left out.
3. **Cuts.** By default the wedges are equal and only their common angle is searched. With
   `auto_cuts`, coordinate descent moves each cut in 1° steps, from several equal-cut starts, to
   minimize the worst wedge's catch plus 0.1 × the total. Wedges stay between `min_wedge` and
   `max_wedge` wide.
4. **Solids.** The candle is subtracted from the shell, and the shell is split into wedges with pin
   sockets. The baseplate and wick holder are built alongside. All booleans use Manifold.

## Limitations

- Windows only. The app uses WebView2, and the year is set in Arial Bold from `C:/Windows/Fonts`.
  The font can be changed with `text_font`.
- Wedges are cut by vertical planes through the mould axis and pulled out horizontally. Undercuts
  that no set of such cuts can clear are reported, not resolved.
- Catch is a geometric estimate. It does not model wax shrinkage or flexibility.
- **Open in PrusaSlicer** needs PrusaSlicer in its default folder or on the `PATH`. Other slicers
  can open the STLs directly.

## Development

```powershell
.\.venv\Scripts\python.exe -m unittest discover tests
powershell -ExecutionPolicy Bypass -File build.ps1 -Zip
```

The first command runs the tests; the second builds the portable app into `dist\`.

| Path | Contents |
|---|---|
| `totem_candle.py` | geometry, cut optimization, command line |
| `undercut_check.py` | catch plot |
| `main.py`, `mould_anything/` | desktop window, local HTTP server, mould types (`modes/`) |
| `web/` | user interface and bundled three.js r160 |
| `tests/`, `examples/` | tests and the example mesh |
| `build.ps1`, `installer.iss` | PyInstaller and Inno Setup builds |

New mould types are added as modules in `mould_anything/modes/`; the interface is documented in its
[`__init__.py`](mould_anything/modes/__init__.py). The installer and release process are in
[docs/development.md](docs/development.md).

Main dependencies: [Manifold](https://github.com/elalish/manifold), [trimesh](https://trimesh.org),
[pywebview](https://pywebview.flowrl.com) and [three.js](https://threejs.org).

## License

[MIT](LICENSE)
