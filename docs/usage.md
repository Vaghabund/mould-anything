# Using the app

[Back to the README](../README.md)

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
