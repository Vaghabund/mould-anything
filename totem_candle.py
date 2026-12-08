"""
Parametric totem-candle mould generator.

Rebuilds the "Kerzen MASTER" Fusion design as a script:

  1. Candle positive  = candle mesh (trimmed to floor..candle_top)
                        + top stacking stub (cylinder on top, also the pour hole)
                        - bottom recess (where the plug sits)
  2. Shell            = cylinder that fits inside the PVC pipe  -  candle positive,
                        from the top of the baseplate band up, with a step for the rim
  3. Wedges           = shell cut into N pizza slices (one STL each), each with a
                        socket for its locating pin
  4. Baseplate        = floor + Ø42 plug (raised, mirrored year, wick pocket, magnet hole)
                        + lowest band of the shell + outer rim + one pin per wedge,
                        one print. All wedges stand on it and are held by rim and pins.
  5. Wick holder      = bar that clips over the pipe rim, keyhole for the wick

All units are millimetres, Z is up, the mould axis is the Z axis.

Usage:
  python totem_candle.py candle.stl                      # params.toml next to this file, writes out/<year>/
  python totem_candle.py candle.stl --config params_2026.toml --out D:/moulds
  python totem_candle.py candle.stl --set year=2026 slices=6

The candle file is always given separately; it is not part of the config.
Every key in params.toml can be overridden with --set key=value.
"""
from __future__ import annotations

import argparse
import math
import sys
import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path

import numpy as np
import trimesh
from fontTools.pens.basePen import BasePen
from fontTools.ttLib import TTFont
from manifold3d import CrossSection, FillRule, Manifold, Mesh

HERE = Path(__file__).resolve().parent


# --------------------------------------------------------------------------
# Parameters (defaults = values read from the Kerzen MASTER Fusion file)
# --------------------------------------------------------------------------
@dataclass
class Params:
    # --- yearly inputs
    year: str = "2025"
    candle_up_axis: str = "y"          # "y" for Fusion exports, "z" for most others
    candle_fit: str = "auto"           # "auto": centre + scale any model to fit the mould, "none": use as is
    fit_wall: float = 3.0              # auto: thinnest shell wall left around the candle
    fit_trim_top: float = 0.0          # auto: extra height that gets cut off flat at candle_top
    fit_center: str = "least_catch"    # auto: "least_catch" (search the axis position that catches least),
                                       #       "circle" (most even wall), "keep" (model's own XY)
    fit_search: float = 6.0            # auto/least_catch: how far (mm) to look around the centre
    candle_scale: float = 1.0          # only used with candle_fit = "none"
    candle_rotate_x: float = 0.0       # deg, tilt the model about X, then Y, then spin about Z (the mould axis),
    candle_rotate_y: float = 0.0       # all about the model's origin and before the auto fit. The UI's
    candle_rotate_z: float = 0.0       # rotate gizmo writes these three.
    candle_offset: tuple = (0.0, 0.0, 0.0)  # mm, nudge after the fit (the UI's Move gizmo sets x and y)
    move_wall: float = 4.0             # a nudge stops when the candle comes this close to the shell OD
    candle_drop_to_floor: bool = True  # move the candle so its lowest point sits on `floor`
    candle_center_xy: bool = False     # centre the candle's bounding box on the axis

    # --- pipe / shell
    pipe_id: float = 104.0             # inner Ø of the PVC pipe the wedges sit in
    pipe_wall: float = 3.0             # PVC wall (only used by the wick holder clip)
    pipe_gap: float = 0.0              # gap per side between wedges and pipe ID (wedge OD = pipe_id - 2*pipe_gap)
    seam_gap: float = 0.0              # gap between neighbouring wedges (0 = sand the corner bulges off instead)
    height: float = 68.0               # shell height
    floor: float = 5.0                 # shell floor thickness = candle bottom z
    candle_top: float = 61.8           # candle mesh is trimmed flat here
    slices: int = 4                    # number of pizza wedges
    slice_phase: float = 0.0           # deg, rotation of the first cut ("auto" = least undercut)
    auto_phase: bool = False           # search slice_phase for the least undercut
    cut_angles: list = field(default_factory=list)  # deg, free cut positions, e.g. [10, 95, 200, 290].
                                       # Overrides slices/slice_phase (wedge i runs from cut i to cut i+1)
    auto_cuts: bool = False            # search unequal cuts for the smallest worst-wedge catch
    min_wedge: float = 30.0            # deg, narrowest wedge auto_cuts / the UI allow
    max_wedge: float = 175.0           # deg, widest wedge (over 180 a wedge cannot be pulled out)
    catch_warn: float = 60.0           # warn if one wedge catches more than this (mm², see catch_faces)
    min_wall: float = 2.0              # warn if the candle comes closer to the shell OD

    # --- top stub (cylinder added on the candle top; doubles as the pour opening)
    top_stub_d: float = 40.0
    top_stub_h: float = 8.0            # measured down from `height`; the stub is always added and
                                       # reaches further down by itself until it is fully inside the candle

    # --- bottom plug (forms the recess in the candle bottom)
    plug_d: float = 42.0               # recess for the Ø40 top stub of the next candle, 1 mm play per side (master: 44)
    plug_h: float = 8.0                # from floor up (5 -> 13 in the master)
    base_wall: float = 4.0             # wax wall around the recess: a cylinder of plug_d + 2 x base_wall is
                                       # always added to the candle bottom (0 = off, the model needs its own base)
    join_embed: float = 1.0            # base cylinder and top stub reach this far into the model, so they always join
    plug_clearance: float = 0.0        # radial gap between plug and the shell
    text_font: str = "C:/Windows/Fonts/arialbd.ttf"  # Arial Bold (the 2025 plug looks like this)
    text_height: float = 7.0           # digit height in mm (master: ~7.06)
    text_raise: float = 1.0            # raised on the plug -> engraved in the candle
    text_radius: float = 0.0           # radius of the text middle line; 0 = middle of the ring
                                       # between magnet pocket and plug edge
    text_angle: float = 90.0           # deg, where around the plug the text sits (90 = top in the top view)
    text_up: str = "out"               # letter tops point "out" (reads upright along the top arc) or "in" (2025)
    text_mirror: bool = True           # True: reads right on the candle. 2025 master was NOT mirrored
    magnet_pocket_d: float = 13.0      # pocket that holds the foot of the wick
    magnet_pocket_depth: float = 1.5
    magnet_count: int = 1              # 1 = one hole, off centre; 2 = a pair
    magnet_d: float = 5.0
    magnet_clearance: float = 0.1      # radial, per hole (5 mm magnet -> 5.2 hole, snug)
    magnet_depth: float = 2.0          # below the pocket floor
    magnet_spacing: float = 6.0        # centre to centre of the pair; one hole sits at half of it
    magnet_angle: float = 0.0          # deg, direction from the centre to the hole (or of the pair)

    # --- baseplate: floor + plug + the lowest band of the shell, printed as one part (2025 master).
    #     The wedges stand on the band, inside the outer rim, each held by one pin.
    base_band_h: float = 4.0           # lowest part of the shell that belongs to the baseplate (5 -> 9)
    rim_w: float = 2.0                 # outer rim on the baseplate the wedges sit inside
    rim_h: float = 3.5                 # rim height above the band (9 -> 12.5)
    pin_d: float = 6.0                 # locating pin, one per wedge, on the band
    pin_h: float = 4.0
    pin_taper: float = 0.6             # pin top is this much smaller in diameter (eases fitting)
    pin_margin: float = 1.5            # min. wall around the pin / socket (to the candle and the cuts)
    fit_clearance: float = 0.15        # radial gap wedge <-> rim and pin <-> socket

    # --- wick holder
    wick_bar_length: float = 130.0
    wick_bar_width: float = 20.0
    wick_bar_waist: float = 12.0
    wick_bar_waist_len: float = 40.0
    wick_bar_t: float = 2.0
    wick_clip_h: float = 10.0          # how far the clips reach down the pipe
    wick_clip_t: float = 2.8           # clip wall thickness (master: 52.2 -> 55)
    wick_clip_clearance: float = 0.2   # radial, on the pipe OD
    wick_hole_d: float = 1.5
    wick_entry_d: float = 4.0
    wick_entry_offset: float = 5.0

    # --- output (files go to <output folder>/<year>/, the folder is chosen separately)
    circle_segments: int = 256
    export_preview: bool = True        # also write candle positive + assembly

    @property
    def shell_r(self) -> float:
        return self.pipe_id / 2 - self.pipe_gap

    @property
    def pipe_od(self) -> float:
        return self.pipe_id + 2 * self.pipe_wall


# keys older configs may still contain; the candle and the output folder are picked separately now
LEGACY_KEYS = {"candle_file", "out_dir"}


def load_params(config: Path | None, overrides: list[str]) -> Params:
    raw: dict = {}
    if config and config.exists():
        raw.update(tomllib.loads(config.read_text(encoding="utf-8")))
    for k in LEGACY_KEYS & set(raw):
        print(f"  NOTE: {k} in {config.name} is ignored (the candle and output folder are picked separately)")
        del raw[k]
    for item in overrides:
        k, _, v = item.partition("=")
        try:
            raw[k.strip()] = tomllib.loads(f"x = {v}")["x"]
        except tomllib.TOMLDecodeError:
            raw[k.strip()] = v
    known = {f.name for f in fields(Params)}
    unknown = set(raw) - known
    if unknown:
        sys.exit(f"Unknown parameter(s): {', '.join(sorted(unknown))}")
    if "candle_offset" in raw:
        raw["candle_offset"] = tuple(raw["candle_offset"])
    if "cut_angles" in raw:
        raw["cut_angles"] = [float(a) for a in raw["cut_angles"]]
        if raw["cut_angles"]:
            raw["slices"] = len(raw["cut_angles"])
    if "year" in raw:
        raw["year"] = str(raw["year"])
    return Params(**raw)


# --------------------------------------------------------------------------
# Geometry helpers
# --------------------------------------------------------------------------
def cyl(r: float, z0: float, z1: float, seg: int) -> Manifold:
    return Manifold.cylinder(z1 - z0, r, r, seg).translate((0, 0, z0))


def to_manifold(tm: trimesh.Trimesh) -> Manifold:
    mesh = Mesh(vert_properties=np.asarray(tm.vertices, np.float32),
                tri_verts=np.asarray(tm.faces, np.uint32))
    mesh.merge()
    m = Manifold(mesh)
    if m.status().name != "NoError":
        raise RuntimeError(f"Candle mesh is not a closed solid ({m.status().name}). "
                           "Repair it (e.g. Fusion: Mesh > Repair, or Blender 3D-Print toolbox).")
    return m


def to_trimesh(m: Manifold) -> trimesh.Trimesh:
    mesh = m.to_mesh()
    return trimesh.Trimesh(np.asarray(mesh.vert_properties)[:, :3],
                           np.asarray(mesh.tri_verts), process=False)


def save_stl(m: Manifold, path: Path) -> None:
    if m.is_empty():
        raise RuntimeError(f"{path.name} came out empty")
    to_trimesh(m).export(path)


def load_candle(p: Params, path: str | Path) -> tuple[Manifold, trimesh.Trimesh]:
    """Load the candle mesh from `path` and fit it into the mould as the params say."""
    tm = trimesh.load(Path(path), force="mesh")
    tm.merge_vertices(digits_vertex=5)
    if p.candle_up_axis.lower() == "y":      # Fusion Y-up -> Z-up (x, y, z) = (X, -Z, Y)
        tm.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, (1, 0, 0)))
    if not tm.is_watertight:
        tm.fill_holes()
        tm.fix_normals()
    tm.apply_transform(trimesh.transformations.euler_matrix(        # fixed axes: X, then Y, then Z
        *(math.radians(a) for a in (p.candle_rotate_x, p.candle_rotate_y, p.candle_rotate_z)), "sxyz"))
    if p.candle_fit == "auto":
        auto_fit(p, tm)
    else:
        tm.apply_scale(p.candle_scale)
        if p.candle_center_xy:
            c = tm.bounds.mean(axis=0)
            tm.apply_translation((-c[0], -c[1], 0))
        if p.candle_drop_to_floor:
            tm.apply_translation((0, 0, p.floor - tm.bounds[0, 2]))
    tm.apply_translation(limit_offset(p, tm))
    m = to_manifold(tm)
    tm.metadata["stub_bottom"] = stub_bottom(p, m)
    tm.metadata["base_top"] = base_top(p, m)
    return m, tm


def limit_offset(p: Params, tm: trimesh.Trimesh) -> np.ndarray:
    """candle_offset, with x/y shortened so the candle keeps move_wall to the shell OD
    (or, if the fit already left it closer, gets no closer than that)."""
    off = np.array(p.candle_offset, float)
    if not np.any(off[:2]):
        return off
    from scipy.spatial import ConvexHull
    xy = tm.vertices[:, :2]
    xy = xy[ConvexHull(xy).vertices]
    rad = lambda k: float(np.max(np.hypot(*(xy + k * off[:2]).T)))
    lim = max(p.shell_r - p.move_wall, rad(0.0))
    if rad(1.0) <= lim + 1e-6:
        return off
    lo, hi = 0.0, 1.0
    for _ in range(40):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if rad(mid) <= lim else (lo, mid)
    print(f"  NOTE: candle_offset {off[0]:.1f}, {off[1]:.1f} would bring the candle closer than move_wall "
          f"{p.move_wall:g} mm to the pipe; using {off[0] * lo:.1f}, {off[1] * lo:.1f}")
    off[:2] *= lo
    return off


def base_d(p: Params) -> float:
    return p.plug_d + 2 * p.base_wall


def base_top(p: Params, candle: Manifold) -> float:
    """Top of the base cylinder around the plug recess (floor if base_wall is 0).

    It stops at the first height where its top face no longer shows: a circle 0.5 mm wider
    than the cylinder lies completely inside the candle, plus join_embed so it is buried all
    round. If the model never covers it fully (narrower than the base, turned or moved off
    the axis), it stops where the least of its top face shows, anywhere up to candle_top."""
    if p.base_wall <= 0:
        return p.floor
    r = base_d(p) / 2
    wide, exact = CrossSection.circle(r + 0.5, 128), CrossSection.circle(r, 128)
    z = min(p.floor + p.plug_h + p.text_raise + p.base_wall, p.candle_top)
    best = (np.inf, z)
    while z < p.candle_top - 0.2:
        sec = CrossSection([np.asarray(q) for q in candle.slice(z).to_polygons()], FillRule.Positive)
        if (wide - sec).area() < 1e-3:
            zb = z + p.join_embed
            return zb if zb < p.candle_top - 0.5 else p.candle_top
        miss = (exact - sec).area()
        if miss < best[0]:
            best = (miss, z)
        z += 0.25
    print(f"  NOTE: the {base_d(p):.0f} mm base cylinder never fits fully inside the candle at the axis "
          f"(model narrower, turned or moved off the axis). It stops at z {best[1]:.1f}, where the least of "
          f"its top face shows ({best[0]:.0f} mm2). A smaller base_wall or moving the model towards the axis "
          "hides it completely.")
    return best[1]


def stub_bottom(p: Params, candle: Manifold) -> float:
    """Lowest z the top stub has to reach so it sits fully inside the candle.

    Normally that is height - top_stub_h. When the candle's top is not flat (a head, ears),
    the stub grows downwards until a circle 0.5 mm wider lies completely inside the candle,
    and join_embed further, so it is always one solid with the candle and never floats."""
    nominal = p.height - p.top_stub_h
    circle = CrossSection.circle(p.top_stub_d / 2 + 0.5, 96)
    z = min(nominal, p.candle_top - 0.2)
    while z > p.floor + 1:
        sec = CrossSection([np.asarray(q) for q in candle.slice(z).to_polygons()], FillRule.Positive)
        if (circle - sec).area() < 1e-3:
            return min(nominal, max(z - p.join_embed, p.floor + 1))
        z -= 0.25
    print(f"  WARNING: the candle is never {p.top_stub_d:.0f} mm wide at the axis; the top stub reaches "
          "down to the floor. Use a smaller top_stub_d.")
    return p.floor


def _enclosing_circle(xy: np.ndarray) -> tuple[np.ndarray, float]:
    from scipy.optimize import minimize
    from scipy.spatial import ConvexHull
    h = xy[ConvexHull(xy).vertices]
    f = lambda c: float(np.max(np.hypot(*(h - c).T)))
    r = minimize(f, h.mean(0), method="Nelder-Mead", options=dict(xatol=1e-3, fatol=1e-4))
    return r.x, r.fun


def auto_fit(p: Params, tm: trimesh.Trimesh) -> None:
    """Scale any model so it is exactly as tall as the candle, keep it inside the shell
    with at least fit_wall, and put the mould axis where the wedges catch least."""
    lo, hi = tm.bounds
    size0 = hi - lo
    s = (p.candle_top - p.floor + p.fit_trim_top) / size0[2]
    tm.apply_translation(-lo)
    tm.apply_scale(s)
    limit = p.shell_r - p.fit_wall
    c0, r0 = _enclosing_circle(tm.vertices[:, :2])
    squash = 1.0
    if r0 > limit:
        squash = limit / r0
        m = np.eye(4); m[0, 0] = m[1, 1] = squash
        m[0, 3], m[1, 3] = c0 * (1 - squash)
        tm.apply_transform(m)
    centre = c0
    M = to_manifold(tm)
    def outline(sec: CrossSection) -> CrossSection:     # outer contours only, recesses filled
        polys = [np.asarray(q) for q in sec.to_polygons()]
        area = lambda q: 0.5 * np.sum(q[:, 0] * np.roll(q[:, 1], -1) - np.roll(q[:, 0], -1) * q[:, 1])
        return CrossSection([q for q in polys if area(q) > 0], FillRule.Positive)
    sec_bot = outline(M.slice(1.0))
    # with the base cylinder: model outlines in the lower half, where the base may join
    zr = p.plug_h + p.text_raise + p.base_wall
    secs_low = [outline(M.slice(z)) for z in np.arange(zr, max(zr, (p.candle_top - p.floor) / 2) + 1e-9, 1.0)]

    def stubs_fit(c) -> bool:
        """Without base_wall: the plug (with 1 mm rim) sits fully on the candle's bottom face.
        With it: the base cylinder can join the model fully in the lower half of the candle.
        The top stub needs no check: it grows down into the candle by itself."""
        if p.base_wall > 0:
            circ = CrossSection.circle(base_d(p) / 2 + 0.5, 96).translate(tuple(c))
            return any((circ - sec).area() < 1e-3 for sec in secs_low)
        bot = CrossSection.circle(p.plug_d / 2 + 1, 96).translate(tuple(c))
        return (bot - sec_bot).area() < 1.0

    if p.fit_center == "keep":
        centre = (-lo[:2]) * s           # the model's own origin
    elif p.fit_center == "least_catch":
        xy = tm.vertices[:, :2]
        def score(c, step):
            if np.max(np.hypot(*(xy - c).T)) > limit + 1e-6 or not stubs_fit(c):
                return np.inf
            t = tm.copy(); t.apply_translation((-c[0], -c[1], p.floor))
            return min(sum(undercut_report(p, t, ph)) for ph in np.arange(0, 360 / p.slices, step))
        best, best_s = c0, score(c0, 3.0)
        for grid, span in ((2.0, p.fit_search), (0.5, 2.0)):
            base = best
            for dx in np.arange(-span, span + 1e-9, grid):
                for dy in np.arange(-span, span + 1e-9, grid):
                    c = base + (dx, dy)
                    sc = score(c, 3.0)
                    if sc < best_s:
                        best, best_s = c, sc
        centre = best
    if not stubs_fit(centre) and p.base_wall <= 0:      # with base_wall the base cylinder fills in
        print("  WARNING: the bottom plug sticks out past the candle's bottom face at this position. "
              "Give the model a flat base of at least "
              f"{p.plug_d + 2:.0f} mm, or try fit_center = \"keep\" if the base is on the model's origin.")
    tm.apply_translation((-centre[0], -centre[1], p.floor))
    size = tm.bounds[1] - tm.bounds[0]
    print(f"Auto fit: model {size0[0]:.1f} x {size0[1]:.1f} x {size0[2]:.1f} -> scaled x{s:.4f} -> "
          f"{size[0]:.1f} x {size[1]:.1f} x {size[2]:.1f} mm, axis at {p.fit_center} "
          f"({centre[0] - c0[0]:+.1f}, {centre[1] - c0[1]:+.1f} mm from the middle)")
    if squash < 1:
        print(f"  WARNING: at full height the model was too wide, squeezed sideways to {squash * 100:.0f}% "
              "to keep the wall. Use a slimmer model or a bigger pipe if that looks wrong.")


# --------------------------------------------------------------------------
# Text from a TrueType font
# --------------------------------------------------------------------------
class _FlattenPen(BasePen):
    def __init__(self, glyphset, steps=8):
        super().__init__(glyphset)
        self.contours, self.cur, self.steps = [], [], steps

    def _moveTo(self, p):
        self.cur = [p]

    def _lineTo(self, p):
        self.cur.append(p)

    def _qCurveToOne(self, p1, p2):
        p0 = self.cur[-1]
        for i in range(1, self.steps + 1):
            t = i / self.steps
            self.cur.append(((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
                             (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]))

    def _curveToOne(self, p1, p2, p3):
        p0 = self.cur[-1]
        for i in range(1, self.steps + 1):
            t, u = i / self.steps, 1 - i / self.steps
            self.cur.append((u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
                             u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]))

    def _closePath(self):
        if len(self.cur) > 2:
            self.contours.append(self.cur)
        self.cur = []

    _endPath = _closePath


def text_section(text: str, font_path: str, digit_height: float) -> CrossSection:
    """Outline of `text`, centred on the origin, baseline along +X, digit height = digit_height."""
    font = TTFont(font_path)
    gs, cmap = font.getGlyphSet(), font.getBestCmap()
    contours, x = [], 0.0
    for ch in text:
        g = cmap[ord(ch)]
        pen = _FlattenPen(gs)
        gs[g].draw(pen)
        contours += [[(px + x, py) for px, py in c] for c in pen.contours]
        x += gs[g].width
    cs = CrossSection([np.array(c, float) for c in contours], FillRule.EvenOdd)
    # scale by the height of the digit "0" so text_height means what you see
    pen = _FlattenPen(gs)
    gs[cmap[ord("0")]].draw(pen)
    ys = [pt[1] for c in pen.contours for pt in c]
    s = digit_height / (max(ys) - min(ys))
    cs = cs.scale((s, s))
    (x0, y0), (x1, y1) = cs.bounds()[:2], cs.bounds()[2:]
    return cs.translate((-(x0 + x1) / 2, -(y0 + y1) / 2))


# --------------------------------------------------------------------------
def text_ring_radius(p: Params) -> float:
    """text_radius, or with 0 the middle of the ring between magnet pocket and plug edge."""
    return p.text_radius or (p.magnet_pocket_d / 2 + p.plug_d / 2) / 2


def bend_text(cs: CrossSection, radius: float, angle: float, up: str) -> CrossSection:
    """Wrap text (centred, baseline along +X) round the axis: its middle line on `radius`,
    centred on `angle` (deg), letter tops pointing "in" to the axis or "out"."""
    sign = 1.0 if up == "in" else -1.0       # "in": reads counter-clockwise, tops inwards
    a0 = math.radians(angle)
    polys = []
    for poly in cs.to_polygons():
        pts = []
        for p0, p1 in zip(poly, np.roll(poly, -1, axis=0)):      # subdivide so straight strokes bend too
            n = max(1, int(math.ceil(np.linalg.norm(p1 - p0) / 0.25)))
            pts.extend(p0 + (p1 - p0) * t for t in np.arange(n) / n)
        pts = np.array(pts)
        r = radius - sign * pts[:, 1]
        phi = a0 + sign * pts[:, 0] / radius
        polys.append(np.column_stack((r * np.cos(phi), r * np.sin(phi))))
    return CrossSection(polys, FillRule.EvenOdd)


# --------------------------------------------------------------------------
# Parts
# --------------------------------------------------------------------------
def build_plug(p: Params) -> Manifold:
    seg = p.circle_segments
    z0, z1 = p.floor, p.floor + p.plug_h
    plug = cyl(p.plug_d / 2, z0, z1, seg)

    # raised year text, bent along the ring between magnet pocket and plug edge
    cs = text_section(p.year, p.text_font, p.text_height)
    if p.text_mirror:
        cs = cs.mirror((1, 0))           # mirror X: reads correctly on the wax
    plug += Manifold.extrude(bend_text(cs, text_ring_radius(p), p.text_angle, p.text_up), p.text_raise).translate((0, 0, z1))
    r_txt = text_ring_radius(p)
    if r_txt - p.text_height / 2 < p.magnet_pocket_d / 2 + 0.5 or r_txt + p.text_height / 2 > p.plug_d / 2 - 0.5:
        print(f"  WARNING: the year (radius {r_txt:.1f}, {p.text_height:.0f} mm high) runs into the magnet pocket "
              f"or the plug edge. Use text_radius = 0 (centred) or a smaller text_height.")

    # magnet pocket + holes
    plug -=cyl(p.magnet_pocket_d / 2, z1 - p.magnet_pocket_depth, z1 + 1, seg // 2)
    mz0 = z1 - p.magnet_pocket_depth - p.magnet_depth
    ma = math.radians(p.magnet_angle)
    for s in (1, -1)[:max(1, min(2, p.magnet_count))]:
        cx, cy = s * p.magnet_spacing / 2 * math.cos(ma), s * p.magnet_spacing / 2 * math.sin(ma)
        plug -= cyl(p.magnet_d / 2 + p.magnet_clearance, mz0, z1, 64).translate((cx, cy, 0))
    return plug


def build_candle_positive(p: Params, candle: Manifold, stub_z: float | None = None,
                          base_z: float | None = None) -> Manifold:
    """Candle trimmed to floor..candle_top, plus the top stub (always added, from stub_z up)
    and the base cylinder around the plug recess (floor up to base_z)."""
    seg = p.circle_segments
    big = p.shell_r * 3
    slab = Manifold.cube((big, big, p.candle_top - p.floor), center=False).translate(
        (-big / 2, -big / 2, p.floor))
    pos = candle ^ slab
    if stub_z is None:
        stub_z = stub_bottom(p, candle)
    pos += cyl(p.top_stub_d / 2, stub_z, p.height + 1, seg)
    if base_z is None:
        base_z = base_top(p, candle)
    if base_z > p.floor:
        pos += cyl(base_d(p) / 2, p.floor, base_z, seg)
    return pos


def band_top(p: Params) -> float:
    """z where the baseplate ends and the wedges start."""
    return p.floor + p.base_band_h


def build_shell(p: Params, positive: Manifold) -> Manifold:
    """The part of the mould that gets cut into wedges: from the band top up, minus the candle,
    with the step that sits inside the baseplate rim."""
    seg = p.circle_segments
    zb = band_top(p)
    shell = cyl(p.shell_r, zb, p.height, seg) - positive
    # keep the plug seat clean (plug envelope + clearance)
    shell -= cyl(p.plug_d / 2 + p.plug_clearance, p.floor, p.floor + p.plug_h + p.text_raise, seg)
    if p.rim_w > 0 and p.rim_h > 0:
        step_r = p.shell_r - p.rim_w - p.fit_clearance
        shell -= cyl(p.shell_r + 1, zb - 1, zb + p.rim_h + p.fit_clearance, seg) - cyl(step_r, zb - 2, p.height, seg)
    return shell


def build_baseplate(p: Params, positive: Manifold, plug: Manifold, pins: list) -> Manifold:
    """Floor + plug (year, magnets) + lowest band of the shell + outer rim + one pin per wedge."""
    seg = p.circle_segments
    zb = band_top(p)
    base = cyl(p.shell_r, 0, p.floor, seg)
    if p.base_band_h > 0:
        base += cyl(p.shell_r, p.floor - 0.01, zb, seg) - positive
    if p.rim_w > 0 and p.rim_h > 0:
        base += (cyl(p.shell_r, zb - 0.01, zb + p.rim_h, seg)
                 - cyl(p.shell_r - p.rim_w, zb - 1, zb + p.rim_h + 1, seg)) - positive
    base += plug
    for x, y in pins:
        base += Manifold.cylinder(p.pin_h + 0.01, p.pin_d / 2, (p.pin_d - p.pin_taper) / 2, 48).translate((x, y, zb - 0.01))
    return base


def pin_sockets(p: Params, pins: list) -> Manifold:
    zb = band_top(p)
    holes = Manifold()
    for x, y in pins:
        holes += cyl(p.pin_d / 2 + p.fit_clearance, zb - 1, zb + p.pin_h + 0.5, 48).translate((x, y, 0))
    return holes


def place_pins(p: Params, positive: Manifold, cuts: list[float]) -> list:
    """One pin per wedge: as far out and as close to the wedge's middle as it fits, with
    pin_margin of wall to the candle, the cut lines and the rim step. Returns (x, y) or None each."""
    from matplotlib.path import Path as MPath
    zb = band_top(p)
    polys = []
    for z in np.linspace(zb + 0.05, zb + p.pin_h + 0.5 + p.pin_margin, 5):
        polys += [np.asarray(q) for q in positive.slice(z).to_polygons() if len(q) > 2]
    paths = [MPath(q) for q in polys]
    segs = np.concatenate([np.stack([q, np.roll(q, -1, 0)], 1) for q in polys]) if polys else np.zeros((0, 2, 2))
    need = p.pin_d / 2 + p.fit_clearance + p.pin_margin
    r_out = p.shell_r - p.rim_w - p.fit_clearance - need
    r_in = p.plug_d / 2 + need
    n = len(cuts)
    out = []
    for i in range(n):
        start = cuts[i]
        span = (cuts[(i + 1) % n] - start) % 360 or 360
        mid = start + span / 2
        cand = []
        for r in np.arange(r_out, r_in, -0.5):
            for da in sorted(np.arange(-span / 2, span / 2 + 1e-9, 1.0), key=abs):
                a = mid + da
                to_cut = min(a - start, start + span - a)
                if to_cut >= 90 or r * math.sin(math.radians(to_cut)) >= need:
                    cand.append((r, a))
        if not cand:
            out.append(None)
            continue
        c = np.array([(r * math.cos(math.radians(a)), r * math.sin(math.radians(a))) for r, a in cand])
        ok = np.ones(len(c), bool)
        for path in paths:
            ok &= ~path.contains_points(c)
        if len(segs):
            for k in np.flatnonzero(ok):     # distance to the candle outline, first fit wins
                a, b = segs[:, 0], segs[:, 1]
                ab = b - a
                t = np.clip(np.einsum("ij,ij->i", c[k] - a, ab) / np.maximum(np.einsum("ij,ij->i", ab, ab), 1e-12), 0, 1)
                if np.min(np.hypot(*(a + ab * t[:, None] - c[k]).T)) >= need:
                    out.append(tuple(c[k]))
                    break
            else:
                out.append(None)
        else:
            out.append(tuple(c[np.flatnonzero(ok)[0]]) if ok.any() else None)
    return out


def base_catch(p: Params, tm: trimesh.Trimesh) -> float:
    """mm² of candle surface in the band that faces up, so the baseplate band would hook on it
    when it is pulled off downwards."""
    c, n = tm.triangles_center, tm.face_normals
    r, z = np.hypot(c[:, 0], c[:, 1]), c[:, 2]
    sel = (z > p.floor + 0.05) & (z < band_top(p) - 0.05) & (r > p.plug_d / 2 + 0.5) & (n[:, 2] > 0.02)
    sel &= ~((r < base_d(p) / 2 - 0.1) & (z < tm.metadata.get("base_top", p.floor) + 0.05))
    return float(np.sum(tm.area_faces[sel] * n[sel, 2]))


def wedge_cutter(p: Params, start: float, end: float) -> Manifold:
    """Pizza wedge from angle `start` to `end` (deg, counter-clockwise)."""
    r = p.shell_r * 2
    a0 = math.radians(start)
    a1 = math.radians(start + (end - start) % 360)
    n = max(2, int(math.degrees(a1 - a0) / 5))
    pts = [(0.0, 0.0)] + [(r * math.cos(a0 + (a1 - a0) * k / n), r * math.sin(a0 + (a1 - a0) * k / n))
                          for k in range(n + 1)]
    cutter = Manifold.extrude(CrossSection([pts]), p.height + 20).translate((0, 0, -10))
    half = (a1 - a0) / 2
    if p.seam_gap > 0 and half < math.pi / 2:
        # shift the wedge along its centre line so both cut faces move in by seam_gap / 2
        d = p.seam_gap / 2 / math.sin(half)
        cutter = cutter.translate((d * math.cos(a0 + half), d * math.sin(a0 + half), 0))
    return cutter


def build_wick_holder(p: Params) -> Manifold:
    """Built lying on its back (bar on the print bed, clips pointing up)."""
    L, W, w, wl = p.wick_bar_length, p.wick_bar_width, p.wick_bar_waist, p.wick_bar_waist_len
    r_in = p.pipe_od / 2 + p.wick_clip_clearance
    r_out = r_in + p.wick_clip_t

    # bar outline with a smooth waist in the middle
    top = []
    for k in range(41):
        x = -wl / 2 + wl * k / 40
        t = 0.5 * (1 - math.cos(2 * math.pi * (x / wl + 0.5)))   # 0 at ends, 1 at centre
        top.append((x, W / 2 - (W - w) / 2 * t))
    outline = [(-L / 2, -W / 2), (-wl / 2, -W / 2)] + [(x, -y) for x, y in top[1:-1]] + \
              [(wl / 2, -W / 2), (L / 2, -W / 2), (L / 2, W / 2), (wl / 2, W / 2)] + \
              [(x, y) for x, y in reversed(top[1:-1])] + [(-wl / 2, W / 2), (-L / 2, W / 2)]
    bar = CrossSection([outline]) ^ CrossSection.circle(r_out, p.circle_segments)

    # keyhole: wick hole in the centre, bigger entry hole beside it, slot between
    key = (CrossSection.circle(p.wick_hole_d / 2, 48)
           + CrossSection.circle(p.wick_entry_d / 2, 48).translate((p.wick_entry_offset, 0))
           + CrossSection.square((p.wick_entry_offset, p.wick_hole_d)).translate((0, -p.wick_hole_d / 2)))
    bar -= key
    holder = Manifold.extrude(bar, p.wick_bar_t)

    ring = (CrossSection.circle(r_out, p.circle_segments) - CrossSection.circle(r_in, p.circle_segments)) \
        ^ CrossSection.square((L, W), center=True)
    holder += Manifold.extrude(ring, p.wick_bar_t + p.wick_clip_h)
    return holder


# --------------------------------------------------------------------------
# Checks
# --------------------------------------------------------------------------
def catch_mask(p: Params, tm: trimesh.Trimesh) -> np.ndarray:
    """Candle triangles a wedge touches (not in the plug recess, not under the top stub)."""
    c = tm.triangles_center
    r, z = np.hypot(c[:, 0], c[:, 1]), c[:, 2]
    keep = (z > band_top(p) + 0.05) & (z < p.candle_top - 0.05)     # below band_top the baseplate holds it
    keep &= ~((r < p.plug_d / 2 + 0.5) & (z < p.floor + p.plug_h + p.text_raise + 0.5))
    stub_z = tm.metadata.get("stub_bottom", p.height - p.top_stub_h)
    keep &= ~((r < p.top_stub_d / 2 + 0.5) & (z > stub_z - 0.5))
    bz = tm.metadata.get("base_top", p.floor)
    keep &= ~((r < base_d(p) / 2 - 0.1) & (z < bz + 0.05))           # hidden inside the base cylinder
    return keep


def equal_cuts(n: int, phase: float) -> list[float]:
    return [(phase + 360 * i / n) % 360 for i in range(n)]


def as_cuts(p: Params, cuts) -> np.ndarray:
    """A phase (number, equal slices) or a list of cut angles -> sorted cut angles."""
    if np.isscalar(cuts):
        cuts = equal_cuts(p.slices, float(cuts))
    return np.sort(np.asarray(cuts, float) % 360)


def catch_faces(p: Params, tm: trimesh.Trimesh, cuts):
    """Per candle triangle: which wedge it touches and how much it catches that wedge.

    `cuts` is either a phase (equal slices) or a list of cut angles; wedge i runs from
    cut i to cut i+1 (sorted). A wedge is pulled straight out along its centre line d.
    A surface whose normal n points against d (n·d < 0) would hook the wedge.
    Catch = area x -(n·d): a wall facing straight back counts fully, a gentle slope only a little.
    Surfaces in the plug recess and the top stub are skipped (no wedge touches them).
    """
    cuts = as_cuts(p, cuts)
    k = len(cuts)
    c, n = tm.triangles_center, tm.face_normals
    keep = catch_mask(p, tm)
    ang = np.degrees(np.arctan2(c[:, 1], c[:, 0])) % 360
    idx = (np.searchsorted(cuts, ang, side="right") - 1) % k
    start = cuts[idx]
    span = (cuts[(idx + 1) % k] - start) % 360
    span[span == 0] = 360
    mid = np.radians(start + span / 2)
    dot = n[:, 0] * np.cos(mid) + n[:, 1] * np.sin(mid)
    catch = np.where(keep & (dot < -0.02), tm.area_faces * -dot, 0.0)
    return idx, catch


def undercut_report(p: Params, candle_tm: trimesh.Trimesh, cuts) -> list[float]:
    """Catch (mm²) per wedge, see catch_faces."""
    idx, catch = catch_faces(p, candle_tm, cuts)
    return [float(catch[idx == i].sum()) for i in range(len(as_cuts(p, cuts)))]


def cut_score(per_wedge) -> float:
    """What auto_cuts minimises: the worst wedge, plus a little of the total."""
    w = np.asarray(per_wedge)
    return float(w.max() + 0.1 * w.sum())


def optimize_cuts(p: Params, tm: trimesh.Trimesh, n: int | None = None) -> list[float]:
    """Unequal cuts (whole degrees) with the smallest worst-wedge catch.

    Catch is tabulated per 1° sector and per pull direction (0.5° steps), so any wedge's
    catch is two lookups. Coordinate descent on each cut, from every equal-cut start."""
    n = n or p.slices
    c, nrm = tm.triangles_center, tm.face_normals
    keep = catch_mask(p, tm)
    sector = (np.floor(np.degrees(np.arctan2(c[:, 1], c[:, 0])) % 360).astype(int) % 360)[keep]
    nx, ny, area = nrm[keep, 0], nrm[keep, 1], tm.area_faces[keep]
    table = np.zeros((720, 361))
    for k in range(720):
        m = math.radians(k / 2)
        dot = nx * math.cos(m) + ny * math.sin(m)
        table[k, 1:] = np.cumsum(np.bincount(sector, np.where(dot < -0.02, area * -dot, 0.0), 360))

    def wedge(a, s):
        """catch of wedges starting at a (deg) spanning s (deg); arrays allowed"""
        a, s = np.asarray(a) % 360, np.asarray(s)
        k = (2 * a + s) % 720
        e = a + s
        return np.where(e <= 360, table[k, np.minimum(e, 360)] - table[k, a],
                        table[k, 360] - table[k, a] + table[k, np.maximum(e - 360, 0)])

    lo, hi = int(math.ceil(p.min_wedge)), int(p.max_wedge)
    if n * lo > 360 or n * hi < 360:
        raise ValueError(f"{n} wedges cannot all be between {lo} and {hi} deg")
    best, best_s = None, np.inf
    for start in range(0, int(360 / n), 3):
        cuts = np.round(np.array(equal_cuts(n, start))).astype(int) % 360
        cuts.sort()
        while True:
            improved = False
            for i in range(n):
                prev, nxt = cuts[i - 1], cuts[(i + 1) % n]
                gap = (nxt - prev) % 360 or 360
                x = np.arange(lo, gap - lo + 1)               # offset of cut i after prev
                x = x[(x <= hi) & (gap - x <= hi)]
                if not len(x):
                    continue
                spans = (np.roll(cuts, -1) - cuts) % 360
                spans[spans == 0] = 360
                w = wedge(cuts, spans)
                others = np.delete(w, [(i - 1) % n, i])
                w1, w2 = wedge(prev, x), wedge(prev + x, gap - x)
                mx = np.maximum(np.maximum(w1, w2), others.max() if len(others) else 0)
                sc = mx + 0.1 * (others.sum() + w1 + w2)
                j = int(np.argmin(sc))
                new = (prev + x[j]) % 360
                if sc[j] < cut_score(w) - 1e-9 and new != cuts[i]:
                    cuts[i] = new
                    improved = True
            if not improved:
                break
        cuts = np.sort(cuts)
        spans = (np.roll(cuts, -1) - cuts) % 360
        s = cut_score(wedge(cuts, spans))
        if s < best_s:
            best, best_s = cuts.copy(), s
    return [float(a) for a in best]


def best_phase(p: Params, candle_tm: trimesh.Trimesh) -> float:
    step = 360 / p.slices
    candidates = np.arange(0, step, 1.0)
    scores = [sum(undercut_report(p, candle_tm, ph)) for ph in candidates]
    return float(candidates[int(np.argmin(scores))])


# --------------------------------------------------------------------------
def output_dir(p: Params, out_root: str | Path) -> Path:
    """Where build() writes: a <year> folder inside the chosen output folder."""
    return Path(out_root) / p.year


def choose_cuts(p: Params, candle_tm: trimesh.Trimesh) -> tuple[list[float], str]:
    """The cut angles to use and how they were chosen."""
    if p.auto_cuts:
        return optimize_cuts(p, candle_tm), "auto_cuts"
    if p.cut_angles:
        return [float(a) % 360 for a in sorted(p.cut_angles)], "cut_angles"
    phase = best_phase(p, candle_tm) if p.auto_phase else p.slice_phase
    return list(as_cuts(p, phase)), f"equal, phase {phase:.0f}"


def analyse(p: Params, candle_tm: trimesh.Trimesh) -> list[float]:
    """Print the candle checks and the catch per wedge, return the cut angles used."""
    lo, hi = candle_tm.bounds
    rmax = float(np.max(np.hypot(candle_tm.vertices[:, 0], candle_tm.vertices[:, 1])))
    print(f"Candle: x {lo[0]:.1f}..{hi[0]:.1f}  y {lo[1]:.1f}..{hi[1]:.1f}  z {lo[2]:.1f}..{hi[2]:.1f}"
          f"  max radius {rmax:.1f} mm")
    if rmax > p.shell_r - p.min_wall:
        print(f"  WARNING: candle reaches r={rmax:.1f}, wall to shell OD is under {p.min_wall} mm")
    sz = candle_tm.metadata.get("stub_bottom", p.height - p.top_stub_h)
    nominal = p.height - p.top_stub_h
    print(f"Top stub: diameter {p.top_stub_d:.0f} from z {sz:.1f} to {p.height:.1f}"
          + (f" (reaches {nominal - sz:.1f} mm further down to sit fully inside the candle)" if sz < nominal - 0.01 else ""))
    if p.base_wall > 0:
        bz = candle_tm.metadata.get("base_top", p.floor)
        bmin = p.floor + p.plug_h + p.text_raise + p.base_wall
        print(f"Base: diameter {base_d(p):.0f} (wall {p.base_wall:g} around the {p.plug_d:g} mm recess) from z {p.floor:.1f} "
              f"to {bz:.1f}" + (f" (reaches {bz - bmin:.1f} mm higher to join the candle)" if bz > bmin + 0.01 else ""))

    print(f"Wedge OD: {2 * p.shell_r:.2f} mm (pipe ID {p.pipe_id} - 2 x pipe_gap {p.pipe_gap})")
    cuts, how = choose_cuts(p, candle_tm)
    uc = undercut_report(p, candle_tm, cuts)
    spans = [(cuts[(i + 1) % len(cuts)] - a) % 360 or 360 for i, a in enumerate(cuts)]
    print(f"Cuts ({how}): " + ", ".join(f"{a:.0f}" for a in cuts) + " deg; wedges "
          + ", ".join(f"{s:.0f}" for s in spans) + " deg wide")
    if p.seam_gap > 0:
        print(f"Seam gap: {p.seam_gap:.2f} mm between wedges (closed ring about "
              f"{p.seam_gap * len(cuts) / math.pi:.2f} mm smaller in diameter)")
    print(f"Catch per wedge (mm2, warn above {p.catch_warn:.0f}): " + ", ".join(f"{u:.0f}" for u in uc)
          + f"  (worst {max(uc):.0f}, total {sum(uc):.0f})")
    for i, u in enumerate(uc):
        if u > p.catch_warn:
            print(f"  WARNING: wedge {i + 1} catches {u:.0f} mm2 (limit {p.catch_warn:.0f}). "
                  "Try auto_cuts = true, more slices, another candle_rotate_z, or move the cuts in the UI")
    for i, s in enumerate(spans):
        if s >= 180:
            print(f"  WARNING: wedge {i + 1} is {s:.0f} deg wide; over 180 it cannot be pulled out")
    return cuts


def build(p: Params, out_root: str | Path, candle_path: str | Path | None = None,
          candle: Manifold | None = None, candle_tm: trimesh.Trimesh | None = None) -> tuple[Path, list[str]]:
    """Write all STLs into <out_root>/<year>/. Give either candle_path or an already fitted
    candle + candle_tm (from load_candle). Returns the output folder and the file names written."""
    out = output_dir(p, out_root)
    out.mkdir(parents=True, exist_ok=True)
    if candle is None:
        candle, candle_tm = load_candle(p, candle_path)
    cuts = analyse(p, candle_tm)

    plug = build_plug(p)
    positive = build_candle_positive(p, candle, candle_tm.metadata.get("stub_bottom"),
                                     candle_tm.metadata.get("base_top"))
    shell = build_shell(p, positive)

    # baseplate checks: band must come off downwards, rim step must leave the wedge a wall
    zb = band_top(p)
    bc = base_catch(p, candle_tm)
    print(f"Baseplate: floor 0..{p.floor:.1f}, band {p.floor:.1f}..{zb:.1f}, rim {p.rim_w:.1f} x {p.rim_h:.1f} mm; "
          f"band catch {bc:.0f} mm2")
    if bc > p.catch_warn:
        print(f"  WARNING: the candle widens upwards inside the band ({bc:.0f} mm2 faces up), the baseplate "
              "would hook when pulled off. Use a smaller base_band_h.")
    c, z = candle_tm.vertices, candle_tm.vertices[:, 2]
    near = (z > zb - 0.1) & (z < zb + p.rim_h + 0.5)
    if near.any():
        wall = (p.shell_r - p.rim_w - p.fit_clearance) - float(np.max(np.hypot(c[near, 0], c[near, 1])))
        if wall < 1.0:
            print(f"  WARNING: at the rim step the wedge wall is only {wall:.1f} mm (candle too close to the rim). "
                  "Use a bigger fit_wall or a smaller rim_w.")

    pins = place_pins(p, positive, cuts)
    missing = [i + 1 for i, q in enumerate(pins) if q is None]
    pins_ok = [q for q in pins if q is not None]
    print("Pins: " + ", ".join(f"wedge {i + 1} at r {math.hypot(*q):.1f}, {math.degrees(math.atan2(q[1], q[0])) % 360:.0f} deg"
                               for i, q in enumerate(pins) if q is not None))
    if missing:
        print(f"  WARNING: no room for a pin in wedge(s) {missing} (candle too close everywhere). "
              "Try a smaller pin_d / pin_margin, or other cuts.")
    shell -= pin_sockets(p, pins_ok)
    base = build_baseplate(p, positive, plug, pins_ok)

    written = []
    n = len(cuts)
    for i in range(n):
        w = shell ^ wedge_cutter(p, cuts[i], cuts[(i + 1) % n])
        f = out / f"wedge_{i + 1:02d}_of_{n:02d}.stl"
        save_stl(w, f)
        written.append((f.name, w.volume() / 1000))
    save_stl(base, out / f"baseplate_{p.year}.stl")
    written.append((f"baseplate_{p.year}.stl", base.volume() / 1000))
    wick = build_wick_holder(p)
    save_stl(wick, out / "wick_holder.stl")
    written.append(("wick_holder.stl", wick.volume() / 1000))
    if p.export_preview:
        save_stl(positive - plug, out / f"preview_candle_{p.year}.stl")
        written.append((f"preview_candle_{p.year}.stl", (positive - plug).volume() / 1000))

    print(f"Wrote to {out}:")
    for name, vol in written:
        print(f"  {name:32s} {vol:8.2f} cm3")
    return out, [name for name, _ in written]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("candle", type=Path, help="STL/OBJ of the candle positive")
    ap.add_argument("--config", type=Path, default=HERE / "params.toml")
    ap.add_argument("--out", type=Path, default=Path("out"), help="output folder (files go to <out>/<year>/)")
    ap.add_argument("--set", nargs="*", default=[], metavar="KEY=VALUE")
    args = ap.parse_args()
    build(load_params(args.config, args.set), args.out, args.candle)


if __name__ == "__main__":
    main()
