"""
Parametric totem-candle mould generator.

Rebuilds the "Kerzen MASTER" Fusion design as a script:

  1. Candle positive  = candle mesh (trimmed to floor..candle_top)
                        + top stacking stub (cylinder on top, also the pour hole)
                        - bottom recess (where the plug sits)
  2. Shell            = cylinder that fits inside the PVC pipe  -  candle positive
  3. Wedges           = shell cut into N pizza slices (one STL each)
  4. Bottom plug      = Ø44 plug with the raised, mirrored year and magnet pockets
  5. Wick holder      = bar that clips over the pipe rim, keyhole for the wick

All units are millimetres, Z is up, the mould axis is the Z axis.

Usage:
  python totem_candle.py                         # uses params.toml next to this file
  python totem_candle.py --config params_2026.toml
  python totem_candle.py --set year=2026 slices=6 candle_file=Kerze2026.stl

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
    candle_file: str = "reference/candle_2025_fusion_yup.stl"
    candle_up_axis: str = "y"          # "y" for Fusion exports, "z" for most others
    candle_fit: str = "auto"           # "auto": centre + scale any model to fit the mould, "none": use as is
    fit_wall: float = 3.0              # auto: thinnest shell wall left around the candle
    fit_trim_top: float = 0.0          # auto: extra height that gets cut off flat at candle_top
    fit_center: str = "least_catch"    # auto: "least_catch" (search the axis position that catches least),
                                       #       "circle" (most even wall), "keep" (model's own XY)
    fit_search: float = 6.0            # auto/least_catch: how far (mm) to look around the centre
    candle_scale: float = 1.0          # only used with candle_fit = "none"
    candle_rotate_z: float = 0.0       # deg, spin the candle about the mould axis
    candle_offset: tuple = (0.0, 0.0, 0.0)  # mm, applied after rotation
    candle_drop_to_floor: bool = True  # move the candle so its lowest point sits on `floor`
    candle_center_xy: bool = False     # centre the candle's bounding box on the axis

    # --- pipe / shell
    pipe_id: float = 100.0             # inner Ø of the PVC pipe the wedges sit in
    pipe_wall: float = 2.0             # PVC wall (only used by the wick holder clip)
    pipe_gap: float = 0.0              # gap per side between wedges and pipe ID (wedge OD = pipe_id - 2*pipe_gap)
    height: float = 65.0               # shell height
    floor: float = 5.0                 # shell floor thickness = candle bottom z
    candle_top: float = 61.8           # candle mesh is trimmed flat here
    slices: int = 4                    # number of pizza wedges
    slice_phase: float = 0.0           # deg, rotation of the first cut ("auto" = least undercut)
    auto_phase: bool = False           # search slice_phase for the least undercut
    catch_warn: float = 60.0           # warn if one wedge catches more than this (mm², see catch_faces)
    min_wall: float = 2.0              # warn if the candle comes closer to the shell OD

    # --- top stub (cylinder added on the candle top; doubles as the pour opening)
    top_stub_d: float = 40.0
    top_stub_h: float = 6.0            # measured down from `height`

    # --- bottom plug (forms the recess in the candle bottom)
    plug_d: float = 44.0
    plug_h: float = 8.0                # from floor up (5 -> 13 in the master)
    plug_clearance: float = 0.0        # radial gap between plug and the shell
    text_font: str = "C:/Windows/Fonts/arialbd.ttf"  # Arial Bold (the 2025 plug looks like this)
    text_height: float = 7.0           # digit height in mm (master: ~7.06)
    text_raise: float = 1.0            # raised on the plug -> engraved in the candle
    text_radius: float = 16.6          # distance of text centre from the axis
    text_angle: float = 180.0          # deg, where around the plug the text sits
    text_up: str = "in"                # letters point "in" (to the axis, like 2025) or "out"
    text_mirror: bool = True           # True: reads right on the candle. 2025 master was NOT mirrored
    magnet_pocket_d: float = 12.0
    magnet_pocket_depth: float = 1.5
    magnet_d: float = 4.0
    magnet_clearance: float = 0.2      # radial, per hole
    magnet_depth: float = 2.0          # below the pocket floor
    magnet_spacing: float = 6.0        # centre to centre
    magnet_angle: float = 0.0          # deg, direction of the magnet pair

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

    # --- output
    out_dir: str = "out/{year}"
    circle_segments: int = 256
    export_preview: bool = True        # also write candle positive + assembly

    @property
    def shell_r(self) -> float:
        return self.pipe_id / 2 - self.pipe_gap

    @property
    def pipe_od(self) -> float:
        return self.pipe_id + 2 * self.pipe_wall


def load_params(config: Path | None, overrides: list[str]) -> Params:
    raw: dict = {}
    if config and config.exists():
        raw.update(tomllib.loads(config.read_text(encoding="utf-8")))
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


def load_candle(p: Params) -> tuple[Manifold, trimesh.Trimesh]:
    path = Path(p.candle_file)
    if not path.is_absolute():
        path = HERE / path
    tm = trimesh.load(path, force="mesh")
    tm.merge_vertices(digits_vertex=5)
    if p.candle_up_axis.lower() == "y":      # Fusion Y-up -> Z-up (x, y, z) = (X, -Z, Y)
        tm.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, (1, 0, 0)))
    if not tm.is_watertight:
        tm.fill_holes()
        tm.fix_normals()
    tm.apply_transform(trimesh.transformations.rotation_matrix(math.radians(p.candle_rotate_z), (0, 0, 1)))
    if p.candle_fit == "auto":
        auto_fit(p, tm)
    else:
        tm.apply_scale(p.candle_scale)
        if p.candle_center_xy:
            c = tm.bounds.mean(axis=0)
            tm.apply_translation((-c[0], -c[1], 0))
        if p.candle_drop_to_floor:
            tm.apply_translation((0, 0, p.floor - tm.bounds[0, 2]))
    tm.apply_translation(p.candle_offset)
    return to_manifold(tm), tm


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
    sec_top = outline(M.slice(p.candle_top - p.floor - 1.0))

    def stubs_fit(c) -> bool:
        """plug (with 1 mm rim) and top stub must sit fully on the candle's bottom/top face"""
        bot = CrossSection.circle(p.plug_d / 2 + 1, 96).translate(tuple(c))
        top = CrossSection.circle(p.top_stub_d / 2, 96).translate(tuple(c))
        return (bot - sec_bot).area() < 1.0 and (top - sec_top).area() < 1.0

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
    if not stubs_fit(centre):
        print("  WARNING: the bottom plug or the top stub sticks out past the candle's bottom/top face "
              "at this position. Check preview_candle in a viewer.")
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
# Parts
# --------------------------------------------------------------------------
def build_plug(p: Params) -> Manifold:
    seg = p.circle_segments
    z0, z1 = p.floor, p.floor + p.plug_h
    plug = cyl(p.plug_d / 2, z0, z1, seg)

    # raised year text
    cs = text_section(p.year, p.text_font, p.text_height)
    if p.text_mirror:
        cs = cs.mirror((1, 0))           # mirror X: reads correctly on the wax
    # text baseline is local +X; turn so letters point out/in along the radius
    rot = p.text_angle + (-90 if p.text_up == "out" else 90)
    cs = cs.rotate(rot)
    a = math.radians(p.text_angle)
    cs = cs.translate((p.text_radius * math.cos(a), p.text_radius * math.sin(a)))
    plug += Manifold.extrude(cs, p.text_raise).translate((0, 0, z1))

    # magnet pocket + holes
    plug -= cyl(p.magnet_pocket_d / 2, z1 - p.magnet_pocket_depth, z1 + 1, seg // 2)
    mz0 = z1 - p.magnet_pocket_depth - p.magnet_depth
    ma = math.radians(p.magnet_angle)
    for s in (-1, 1):
        cx, cy = s * p.magnet_spacing / 2 * math.cos(ma), s * p.magnet_spacing / 2 * math.sin(ma)
        plug -= cyl(p.magnet_d / 2 + p.magnet_clearance, mz0, z1, 64).translate((cx, cy, 0))
    return plug


def build_candle_positive(p: Params, candle: Manifold) -> Manifold:
    seg = p.circle_segments
    big = p.shell_r * 3
    slab = Manifold.cube((big, big, p.candle_top - p.floor), center=False).translate(
        (-big / 2, -big / 2, p.floor))
    pos = candle ^ slab
    pos += cyl(p.top_stub_d / 2, p.height - p.top_stub_h, p.height + 1, seg)
    return pos


def build_shell(p: Params, positive: Manifold, plug: Manifold) -> Manifold:
    seg = p.circle_segments
    shell = cyl(p.shell_r, 0, p.height, seg) - positive
    # keep the plug seat clean (plug envelope + clearance)
    shell -= cyl(p.plug_d / 2 + p.plug_clearance, p.floor, p.floor + p.plug_h + p.text_raise, seg)
    return shell


def wedge_cutter(p: Params, i: int, phase: float) -> Manifold:
    r = p.shell_r * 2
    a0 = math.radians(phase + 360 * i / p.slices)
    a1 = math.radians(phase + 360 * (i + 1) / p.slices)
    n = max(2, int(math.degrees(a1 - a0) / 5))
    pts = [(0.0, 0.0)] + [(r * math.cos(a0 + (a1 - a0) * k / n), r * math.sin(a0 + (a1 - a0) * k / n))
                          for k in range(n + 1)]
    return Manifold.extrude(CrossSection([pts]), p.height + 20).translate((0, 0, -10))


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
def catch_faces(p: Params, tm: trimesh.Trimesh, phase: float):
    """Per candle triangle: which wedge it touches and how much it catches that wedge.

    A wedge is pulled straight out along its centre line d. A surface whose normal n
    points against d (n·d < 0) would hook the wedge. Catch = area x -(n·d): a wall facing
    straight back counts fully, a gentle slope only a little.
    Surfaces in the plug recess and the top stub are skipped (no wedge touches them).
    """
    c, n = tm.triangles_center, tm.face_normals
    r, z = np.hypot(c[:, 0], c[:, 1]), c[:, 2]
    keep = (z > p.floor + 0.05) & (z < p.candle_top - 0.05)
    keep &= ~((r < p.plug_d / 2 + 0.5) & (z < p.floor + p.plug_h + p.text_raise + 0.5))
    keep &= ~((r < p.top_stub_d / 2 + 0.5) & (z > p.height - p.top_stub_h - 0.5))
    ang = (np.degrees(np.arctan2(c[:, 1], c[:, 0])) - phase) % 360
    idx = np.floor(ang / (360 / p.slices)).astype(int) % p.slices
    mid = np.radians(phase + 360 * (idx + 0.5) / p.slices)
    dot = n[:, 0] * np.cos(mid) + n[:, 1] * np.sin(mid)
    catch = np.where(keep & (dot < -0.02), tm.area_faces * -dot, 0.0)
    return idx, catch


def undercut_report(p: Params, candle_tm: trimesh.Trimesh, phase: float) -> list[float]:
    """Catch (mm²) per wedge, see catch_faces."""
    idx, catch = catch_faces(p, candle_tm, phase)
    return [float(catch[idx == i].sum()) for i in range(p.slices)]


def best_phase(p: Params, candle_tm: trimesh.Trimesh) -> float:
    step = 360 / p.slices
    candidates = np.arange(0, step, 1.0)
    scores = [sum(undercut_report(p, candle_tm, ph)) for ph in candidates]
    return float(candidates[int(np.argmin(scores))])


# --------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path, default=HERE / "params.toml")
    ap.add_argument("--set", nargs="*", default=[], metavar="KEY=VALUE")
    args = ap.parse_args()
    p = load_params(args.config, args.set)

    out = HERE / p.out_dir.format(year=p.year)
    out.mkdir(parents=True, exist_ok=True)

    candle, candle_tm = load_candle(p)
    lo, hi = candle_tm.bounds
    rmax = float(np.max(np.hypot(candle_tm.vertices[:, 0], candle_tm.vertices[:, 1])))
    print(f"Candle: x {lo[0]:.1f}..{hi[0]:.1f}  y {lo[1]:.1f}..{hi[1]:.1f}  z {lo[2]:.1f}..{hi[2]:.1f}"
          f"  max radius {rmax:.1f} mm")
    if rmax > p.shell_r - p.min_wall:
        print(f"  WARNING: candle reaches r={rmax:.1f}, wall to shell OD is under {p.min_wall} mm")
    if hi[2] < p.candle_top - 0.01:
        print(f"  NOTE: candle top ({hi[2]:.1f}) is below candle_top ({p.candle_top}); "
              "the top stub must still reach it or it will float")

    print(f"Wedge OD: {2 * p.shell_r:.2f} mm (pipe ID {p.pipe_id} - 2 x pipe_gap {p.pipe_gap})")
    phase = best_phase(p, candle_tm) if p.auto_phase else p.slice_phase
    uc = undercut_report(p, candle_tm, phase)
    print(f"Slices: {p.slices}, phase {phase:.0f} deg. Catch per wedge (mm2, warn above {p.catch_warn:.0f}): "
          + ", ".join(f"{u:.0f}" for u in uc))
    for i, u in enumerate(uc):
        if u > p.catch_warn:
            print(f"  WARNING: wedge {i + 1} catches {u:.0f} mm2 (limit {p.catch_warn:.0f}). "
                  "Try more slices, another candle_rotate_z, or check undercut_check.py")

    plug = build_plug(p)
    positive = build_candle_positive(p, candle)
    shell = build_shell(p, positive, plug)

    written = []
    for i in range(p.slices):
        w = shell ^ wedge_cutter(p, i, phase)
        f = out / f"wedge_{i + 1:02d}_of_{p.slices:02d}.stl"
        save_stl(w, f)
        written.append((f.name, w.volume() / 1000))
    save_stl(plug, out / f"bottom_plug_{p.year}.stl")
    written.append((f"bottom_plug_{p.year}.stl", plug.volume() / 1000))
    wick = build_wick_holder(p)
    save_stl(wick, out / "wick_holder.stl")
    written.append(("wick_holder.stl", wick.volume() / 1000))
    if p.export_preview:
        save_stl(positive - plug, out / f"preview_candle_{p.year}.stl")
        written.append((f"preview_candle_{p.year}.stl", (positive - plug).volume() / 1000))

    print(f"Wrote to {out}:")
    for name, vol in written:
        print(f"  {name:32s} {vol:8.2f} cm3")


if __name__ == "__main__":
    main()
