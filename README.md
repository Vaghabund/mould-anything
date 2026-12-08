# mould-anything

A Windows desktop app that turns a model into a printable mould. The only mode so far is the
**totem candle mould**: `totem_candle.py` rebuilds the **Kerzen MASTER** Fusion design as a
script and writes print-ready STLs to `<output folder>/<year>/`:

| File | What it is |
|---|---|
| `wedge_01_of_04.stl` … | the shell (Ø104 cylinder minus the candle) cut into pizza wedges, each with a pin socket |
| `baseplate_<year>.stl` | floor, Ø42 plug with the raised year, wick pocket and magnet hole, the lowest 4 mm of the shell, outer rim and one pin per wedge |
| `wick_holder.stl` | bar that clips over the pipe rim, keyhole for the wick |
| `preview_candle_<year>.stl` | the wax candle you will get (for checking only, don't print) |

## The app

Double-click `mould-anything.exe` (from the zip, or `dist\mould-anything\` after a build). It
needs no Python and no internet. It is not signed, so the first start may show a SmartScreen
warning: **More info → Run anyway**.

From the source instead:

```powershell
.\.venv\Scripts\python.exe main.py
```

(`--browser` opens the same app in the browser, where the file pickers become text prompts;
`--debug` adds the dev tools to the window.) It runs the same code as the command line.

The app searches for nothing; you pick every file:

- **Candle → Open…**: the STL/OBJ. Nothing is shown until you open one.
- **Config → Open…**: a `.toml`. Without one the built-in default (`params.toml`) is used.
- **Output → Choose…**: the folder the STLs go to (in a `<year>` subfolder). Remembered for next time.
- **Save config as…** writes the config with your changes and the cut angles, comments kept,
  wherever you like. That file is then the open config.

The last folders used are kept in `%APPDATA%\mould-anything\settings.json`; the app never
writes into its own folder.

- change the year and other settings, then **Update preview**. Changed fields get an orange border.
- the candle is shown in the pipe with the cuts. Each wedge has its own tint, **red** is
  surface that would catch its wedge, grey is the plug recess, base and top stub (no wedge touches it).
  The see-through blue cylinders are the top stub and base cylinder (added) and the plug recess (removed).
- **Turn model** puts rotate rings on the candle: drag a ring to turn it any way you like. When
  you let go it is refitted (scaled, axis searched) and the turn is written to `candle_rotate_x/y/z`.
  Press **Done turning** to drag cuts again. With a tilted model use `fit_center = "least_catch"`.
- **Move model** gives arrows to slide the candle sideways (x, y or both with the square). It
  stops at the dashed circle, `move_wall` (4 mm) inside the pipe, and the slide is added to
  `candle_offset` when you let go. The base cylinder and top stub stay on the axis: move far off
  it and the base no longer fits fully inside the candle and a sliver of its top may show.
- **Slices** re-fits the candle. The cuts can be moved one by one: **drag a cut** by its line or
  the dot on the rim, or type its angle in the list. **Turn all** rotates every cut together; the
  chart shows the worst wedge (line) and the total (dashed) for every turn, green dot = best.
- **Equal cuts** sets same-width wedges at the best angle. **Optimize cuts** searches unequal
  cuts for the smallest worst wedge (wedges stay between `min_wedge` and `max_wedge`).
- **Build STLs** writes `<output>/<year>/` with exactly the cuts shown and shows the wedges pulled
  apart. **Open in PrusaSlicer** sends the ticked files (wedges and baseplate by default). The
  baseplate is shown below the wedges.

## Each year

In the app: open the candle, open last year's config (or start from the default), set `year`,
check the cuts, **Build STLs**, **Save config as…** `params_2026.toml`. On the command line:

1. **The new candle model**, for example `Kerze2026.stl` (STL or OBJ, any size, any position,
   anywhere). It must be a closed solid. Exported from Fusion it lies on its side, so set
   `candle_up_axis = "y"`; from Blender/ZBrush and most others use `"z"`.
2. **Copy `params.toml`** to `params_2026.toml` and set `year = "2026"`. The candle is not in
   the config; it is always given separately.
3. **Run it** in PowerShell inside the folder (takes a few seconds; `--out` defaults to `out`):

```powershell
.\.venv\Scripts\python.exe totem_candle.py Kerze2026.stl --config params_2026.toml --out out
```

4. **Read the printout.** It tells you how the model was scaled, the wall thickness, the cut
   angle and how much each wedge catches. Any line starting with `WARNING` needs a look.
5. **Check `out/2026/preview_candle_2026.stl`** in a viewer or the slicer (that is the wax
   candle you'll get), and if you like `undercut_check.py` for the picture.
6. **Print** `out/2026/wedge_*.stl` and `baseplate_2026.stl`. `wick_holder.stl` only changes
   if the pipe changes.

Try a setting without editing the file:

```powershell
.\.venv\Scripts\python.exe totem_candle.py Kerze2026.stl --config params_2026.toml --set slices=5 pipe_gap=0.15
```

### Auto fit (`candle_fit = "auto"`)

Any model is scaled (keeping its proportions) so it is exactly as tall as the candle
(`floor` to `candle_top`). If it is then too wide for the pipe it is squeezed sideways to keep
`fit_wall`, with a warning. The mould axis is placed where the wedges catch least, within
`fit_search` mm of the model's middle, while the bottom plug still sits fully on the candle's
bottom face. `fit_center = "circle"` gives the most even wall instead, `"keep"` uses the model's
own position (use it when you modelled the base on the origin). `candle_fit = "none"` turns all
of this off.

### Top stub

The top stub (Ø`top_stub_d`, the stacking stub and pour opening) is always added to the candle,
like the plug recess is always cut from the bottom. Normally it is `top_stub_h` deep. When the
candle's top is not flat (a head, ears), it reaches further down by itself until its whole
circle is inside the candle, so it never floats. The printout says how far.

### Base cylinder

The candle bottom is built by the script too, like the top stub: a cylinder of
`plug_d + 2 × base_wall` (42 + 2 × 4 = Ø50) is always added around the plug recess, so the wax
wall around the recess is `base_wall` thick and the model needs no hand-made base. It is at least
as high as the recess plus a roof of `base_wall`, and grows higher by itself until its whole top
face is inside the model with `join_embed` (1 mm) to spare, so it always joins the candle as one
solid. If the model never covers it fully (narrower than the base, turned or moved off
the axis), it stops at the height where the least of its top face shows; the printout says how
much (a few mm² is a sliver). The top stub joins the same way from above. The printout says how
high. `base_wall = 0` switches it off (then the model must bring its own flat base, as before).

### Baseplate and pins

Like the Fusion master, the bottom is one part: the floor (`floor`, 5 mm), the plug with the
year, and the lowest `base_band_h` (4 mm) of the shell around the candle. On its edge sits a rim
(`rim_w` × `rim_h`, 2 × 3.5 mm); the wedges have a matching step and stand inside it, so they
cannot slide outwards. Each wedge also gets one tapered pin (Ø`pin_d`, `pin_h` high) on the band,
as far out as the wall allows, which goes into a socket in the wedge, so the wedges cannot slide
sideways or turn. `fit_clearance` (0.15) is the gap per side at rim and pins.

Demoulding: lift the wedges off the baseplate (straight up, the pins let go), pull them outwards,
then lift the candle off the plug. The wedges have nothing locking them to each other on purpose:
a key across a cut would stop the wedge from being pulled outwards. The pipe holds them
together.

The printout lists each pin and warns if a wedge has no room for one (narrow wedge with the
candle close to the wall: lower `pin_d` or move the cut), and if the candle overhangs in the
band (`band catch`), which would make the baseplate hard to take off.

### Free cuts

By default the wedges are equal and only their angle is searched (`auto_phase`). The cuts can
also sit anywhere:

```powershell
.\.venv\Scripts\python.exe totem_candle.py Kerze2026.stl --config params_2026.toml --set auto_cuts=true
.\.venv\Scripts\python.exe totem_candle.py Kerze2026.stl --config params_2026.toml --set "cut_angles=[46, 139, 195, 341]"
```

`auto_cuts` keeps the number of `slices` and moves each cut (whole degrees, every wedge between
`min_wedge` and `max_wedge` wide) until the worst wedge catches least. `cut_angles` uses your
own positions; the number of cuts is the number of wedges.

### Warnings

| Warning | Meaning |
|---|---|
| wedge N catches X mm2 | that wedge would hook on the candle more than `catch_warn` (60). 2025 at its best angle: 35. Try `auto_cuts`, more slices or `candle_rotate_z`. |
| wedge N is X deg wide | over 180° a wedge cannot be pulled out |
| squeezed sideways | the model was too wide at full height |
| bottom plug sticks out | only with `base_wall = 0`: the candle's bottom face is smaller than the plug + 1 mm rim |
| never … wide at the axis; the base cylinder … | the model is narrower than the base cylinder everywhere; use a smaller `base_wall` |
| never … wide at the axis | the candle is narrower than the top stub everywhere; use a smaller `top_stub_d` |
| wedge N: no room for a pin | that wedge has no spot on the band for its pin; smaller `pin_d` or move the cuts |
| band catch | the candle overhangs in the baseplate band, the baseplate would stick |
| wall to shell OD is under … | the candle comes closer than `min_wall` to the outside |

### How the slice detection works

Each wedge comes off by being pulled straight outwards along its centre line. For every
triangle of the candle surface the script checks which wedge it belongs to and whether the
surface faces away from that wedge's pull direction. If it does, the wedge would catch on it.
"Catch" is that area weighted by how directly it faces back (a wall facing straight back
counts fully, a gentle slope a little). The cuts are rotated in 1° steps and the angle with the
smallest total wins. Wax gives a bit, so small numbers are fine.

To see it:

```powershell
.\.venv\Scripts\python.exe undercut_check.py Kerze2026.stl --config params_2026.toml
```

writes `out/<year>/undercut_report.png` (`--out` for another folder) (curve over all angles, best vs. worst cut with the
catching surfaces in red). `make_test_candle.py` builds `test/test_candle.stl`, a round
candle with three square ears, to try it on:

```powershell
.\.venv\Scripts\python.exe make_test_candle.py
.\.venv\Scripts\python.exe undercut_check.py test/test_candle.stl --out test/slices_3 --set candle_up_axis=z year=TEST slices=3
```

## Main parameters (mm)

| Key | Default (from master) | Meaning |
|---|---|---|
| `pipe_id` | 104 | inner Ø of the PVC pipe, = wedge outer Ø |
| `pipe_wall` | 3 | PVC wall, used for the wick holder clip |
| `pipe_gap` | 0 | gap per side between wedges and pipe (wedge OD = pipe_id − 2 × pipe_gap) |
| `seam_gap` | 0 | gap between neighbouring wedges (each cut face moves in by half). With 0, sand off the small bulges the printer leaves at the corners of the cut faces. Takes up the extra width a printer adds to every wall, so the closed ring still slides into the pipe. Each 0.1 mm makes the ring about slices × 0.1 / π smaller in diameter. Raise it if the ring is still too tight |
| `height` | 68 | shell height |
| `floor` | 5 | floor thickness = candle bottom |
| `candle_top` | 61.8 | candle mesh is cut flat here |
| `slices` | 4 | number of wedges |
| `cut_angles` / `auto_cuts` | [] / false | free cut positions / search them |
| `min_wedge` / `max_wedge` | 30 / 175 | narrowest / widest wedge in degrees |
| `catch_warn` | 60 | warn when one wedge catches more than this |
| `candle_fit` / `fit_wall` | auto / 3 | auto scaling, thinnest wall it leaves |
| `top_stub_d` / `top_stub_h` | 40 / 8 | stacking stub on top (also the pour opening) |
| `plug_d` / `plug_h` | 42 / 8 | bottom recess / plug; the next candle's Ø40 stub goes in with 1 mm play per side (master 44) |
| `plug_clearance` | 0 | radial gap plug ↔ shell |
| `candle_rotate_x/y/z` | 0 | turn the model (deg, about X, then Y, then Z); the UI's Turn model sets them |
| `candle_offset` / `move_wall` | 0,0,0 / 4 | nudge after the fit; x/y are kept `move_wall` inside the shell OD |
| `join_embed` | 1 | how far base cylinder and top stub reach into the model |
| `base_wall` | 4 | wax wall around the recess; base cylinder Ø = plug_d + 2 × base_wall (0 = off) |
| `base_band_h` | 4 | lowest shell band that belongs to the baseplate |
| `rim_w` / `rim_h` | 2 / 3.5 | rim on the baseplate the wedges stand inside |
| `pin_d` / `pin_h` | 6 / 4 | one locating pin per wedge |
| `fit_clearance` | 0.15 | gap per side wedge ↔ rim and pin ↔ socket |
| `text_height` / `text_raise` | 7 / 1 | year digit height / relief depth |
| `text_radius` / `text_angle` / `text_up` | 0 / 90 / out | the year is bent along the plug; 0 = centred in the ring between magnet pocket and plug edge |
| `text_mirror` | true | true = reads correctly on the wax (the 2025 plug was not mirrored) |
| `magnet_pocket_d` | 13 | pocket in the plug that holds the foot of the wick |
| `magnet_count` | 1 | 1 = one magnet hole, off centre by half of `magnet_spacing`; 2 = a pair |
| `magnet_d` / `magnet_clearance` | 5 / 0.1 | magnet Ø and radial clearance (5.2 mm hole, snug) |
| `wick_clip_clearance` | 0.2 | radial gap clip ↔ pipe OD |

All parameters are listed with comments at the top of `totem_candle.py`.

## Setup on a new machine

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Building the app

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1
```

creates or refreshes `.venv`, installs the requirements and PyInstaller, and writes
`dist\mould-anything\` (about 170 MB, mostly scipy and matplotlib). Zip that folder to hand
it on; it runs from anywhere. An `icon.ico` next to `build.ps1` is used if there is one.

### Installer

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

How it fits together:

| Part | Job |
|---|---|
| `main.py` | entry point (also what PyInstaller bundles) |
| `mould_anything/app.py` | the window (pywebview, i.e. Edge WebView2) and the native file dialogs |
| `mould_anything/server.py` | local HTTP server on a free port: the page, three.js, the actions |
| `mould_anything/paths.py` | bundled files (source folder, or `_internal` when frozen) and `settings.json` |
| `mould_anything/modes/` | one module per mould type; `candle.py` adapts `totem_candle.py` |
| `web/ui.html`, `web/vendor/three/` | the page and three.js r160, so it works offline |

`reference/` holds the 2025 candle, plug and wick holder exported from the Fusion master,
used to check the script reproduces it.
