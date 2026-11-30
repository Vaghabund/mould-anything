# Totem candle mould generator

`totem_candle.py` rebuilds the **Kerzen MASTER** Fusion design as a script and writes
print-ready STLs to `out/<year>/`:

| File | What it is |
|---|---|
| `wedge_01_of_04.stl` … | the shell (Ø100 cylinder minus the candle) cut into pizza wedges |
| `bottom_plug_<year>.stl` | Ø44 plug that forms the bottom recess, with the raised year and magnet pockets |
| `wick_holder.stl` | bar that clips over the pipe rim, keyhole for the wick |
| `preview_candle_<year>.stl` | the wax candle you will get (for checking only, don't print) |

## Each year

1. **Put the new candle model in the folder**, for example `Kerze2026.stl` (STL or OBJ, any
   size, any position). It must be a closed solid. Exported from Fusion it lies on its side, so
   set `candle_up_axis = "y"`; from Blender/ZBrush and most others use `"z"`.
2. **Copy `params.toml`** to `params_2026.toml` and change two lines:
   `year = "2026"` and `candle_file = "Kerze2026.stl"`.
3. **Run it** in PowerShell inside the folder (takes a few seconds):

```powershell
.\.venv\Scripts\python.exe totem_candle.py --config params_2026.toml
```

4. **Read the printout.** It tells you how the model was scaled, the wall thickness, the cut
   angle and how much each wedge catches. Any line starting with `WARNING` needs a look.
5. **Check `out/2026/preview_candle_2026.stl`** in a viewer or the slicer (that is the wax
   candle you'll get), and if you like `undercut_check.py` for the picture.
6. **Print** `out/2026/wedge_*.stl` and `bottom_plug_2026.stl`. `wick_holder.stl` only changes
   if the pipe changes.

Try a setting without editing the file:

```powershell
.\.venv\Scripts\python.exe totem_candle.py --config params_2026.toml --set slices=5 pipe_gap=0.15
```

### Auto fit (`candle_fit = "auto"`)

Any model is scaled (keeping its proportions) so it is exactly as tall as the candle
(`floor` to `candle_top`). If it is then too wide for the pipe it is squeezed sideways to keep
`fit_wall`, with a warning. The mould axis is placed where the wedges catch least, within
`fit_search` mm of the model's middle, while the bottom plug and top stub still sit fully on
the candle's bottom and top faces. `fit_center = "circle"` gives the most even wall instead,
`"keep"` uses the model's own position. `candle_fit = "none"` turns all of this off.

### Warnings

| Warning | Meaning |
|---|---|
| wedge N catches X mm2 | that wedge would hook on the candle more than `catch_warn` (60). 2025 at its best angle: 35. Try more slices or `candle_rotate_z`. |
| squeezed sideways | the model was too wide at full height |
| plug or top stub sticks out | the candle's bottom or top face is smaller than the stub |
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
.\.venv\Scripts\python.exe undercut_check.py
```

writes `out/<year>/undercut_report.png` (curve over all angles, best vs. worst cut with the
catching surfaces in red). `make_test_candle.py` builds `test/test_candle.stl`, a round
candle with three square ears, to try it on:

```powershell
.\.venv\Scripts\python.exe undercut_check.py --set candle_file=test/test_candle.stl candle_up_axis=z year=TEST slices=3 out_dir=test/slices_3
```

## Main parameters (mm)

| Key | Default (from master) | Meaning |
|---|---|---|
| `pipe_id` | 100 | inner Ø of the PVC pipe, = wedge outer Ø |
| `pipe_wall` | 2 | PVC wall, used for the wick holder clip |
| `pipe_gap` | 0 | gap per side between wedges and pipe (wedge OD = pipe_id − 2 × pipe_gap) |
| `height` | 65 | shell height |
| `floor` | 5 | floor thickness = candle bottom |
| `candle_top` | 61.8 | candle mesh is cut flat here |
| `slices` | 4 | number of wedges |
| `catch_warn` | 60 | warn when one wedge catches more than this |
| `candle_fit` / `fit_wall` | auto / 3 | auto scaling, thinnest wall it leaves |
| `top_stub_d` / `top_stub_h` | 40 / 6 | stacking stub on top (also the pour opening) |
| `plug_d` / `plug_h` | 44 / 8 | bottom recess / plug |
| `plug_clearance` | 0 | radial gap plug ↔ shell |
| `text_height` / `text_raise` | 7 / 1 | year digit height / relief depth |
| `text_mirror` | true | true = reads correctly on the wax (the 2025 plug was not mirrored) |
| `magnet_d` / `magnet_clearance` | 4 / 0.2 | magnet Ø and radial clearance |
| `wick_clip_clearance` | 0.2 | radial gap clip ↔ pipe OD |

All parameters are listed with comments at the top of `totem_candle.py`.

## Setup on a new machine

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

`reference/` holds the 2025 candle, plug and wick holder exported from the Fusion master,
used to check the script reproduces it.
