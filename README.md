# mould-anything

**Turn a 3D model into a 3D-printable mould for a stackable candle.**

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/images/stack-light.webp">
  <img src="docs/images/stack.webp" alt="Render of two candles stacked: a pink cat with closed eyes on top of a pale worried face between two paws" width="720">
</picture>

Every year I make a new totem candle: a small wax figure with a round peg on top and a matching
recess underneath, so each year's candle can stand on the one before it.

Figures like these are hard to cast, because ears, noses and paws lock into a rigid mould. So the
mould is printed in wedges, like slices of a cake, that stand on a baseplate inside a piece of PVC
pipe. Once the wax has set, the pipe comes off and every wedge is pulled straight outwards.

I used to rebuild that mould by hand in Fusion for each figure. This Windows app does it in seconds.
More about the candles on [my website](https://www.tenenberg.work/#totem-candle).

## What it does

![The app: a candle model with four cut planes, tinted by wedge, with red spots where the surface would catch](docs/images/app.webp)

1. **Open** any closed STL or OBJ. It is scaled to fit the pipe, and gets its peg and recess.
2. **Check the cuts.** The app measures how much of the surface would catch on its wedge, marks it
   red, and finds the cut angles that let go most easily. You can also drag the cuts yourself.
3. **Build** the STLs and send them to PrusaSlicer.

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/images/mould-light.webp">
  <img src="docs/images/mould.webp" alt="Exploded render of the mould: four wedges around the candle, the baseplate with pins and the year below, the wick holder above" width="720">
</picture>

*The 2025 candle in a four-wedge mould (3D render of the generated parts).*

| File | What it is |
|---|---|
| `wedge_01_of_04.stl` … | the mould itself, one file per wedge |
| `baseplate_<year>.stl` | floor with a pin for each wedge, the raised year and a magnet hole for the wick |
| `wick_holder.stl` | bar that clips over the pipe and holds the wick in the middle |
| `preview_candle_<year>.stl` | the candle you will get, for checking only |

And the real thing, the 2026 candle fresh out of its mould:

<img src="docs/images/photo.webp" alt="Photo of the pink cat candle on its baseplate, surrounded by five black 3D-printed wedges" width="720">

## Get the app

Download from [Releases](https://github.com/Vaghabund/mould-anything/releases):

- **`mould-anything-setup.exe`** installs it, with a Start menu entry and an uninstaller.
- **`mould-anything-<version>-portable.zip`** needs no installation: unzip and start `mould-anything.exe`.

It runs on 64-bit Windows 10 and 11, without Python or an internet connection. The app is not
signed, so Windows may warn on the first start: **More info → Run anyway**.

To try it, open `examples/three_ears.stl`, set `candle_up_axis` to `z`, press **Update preview**
and then **Optimize cuts**.

## What you need to cast one

- a 3D printer
- a piece of PVC pipe with an inner diameter of 104 mm (another size: change `pipe_id`)
- wax, a wick and a 5 mm magnet, 2 mm thick

Every measurement is a setting, kept in a small `.toml` file per candle.
[`params_2026.toml`](params_2026.toml) is the one for the cat.

## Command line

The same generator runs without the window:

```powershell
python totem_candle.py candle.stl --config params_2026.toml --out out
```

## More

- [Using the app](docs/usage.md): every control, and the steps for a new year
- [How the mould is made](docs/how-it-works.md): fitting, cuts, pins, warnings, all parameters
- [Building and releasing](docs/development.md): from source, tests, installer, code overview

The 3D view uses [three.js](https://threejs.org) (MIT), the solid modelling
[Manifold](https://github.com/elalish/manifold) and [trimesh](https://trimesh.org).

## License

[MIT](LICENSE)
