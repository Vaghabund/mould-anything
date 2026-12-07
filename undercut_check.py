"""
Visual report for the automatic slice placement.

  python undercut_check.py test/test_candle.stl --config params.toml --set candle_up_axis="z"

Writes <out>/<year>/undercut_report.png (--out, default "out"):
  left   undercut area vs. cut angle (the script picks the lowest point)
  middle top view with the BEST cut angle: candle surface coloured red where it hooks
  right  the same for the WORST cut angle
"""
import argparse
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import totem_candle as tc


def hooked_faces(p, tm, phase):
    return tc.catch_faces(p, tm, phase)[1] > 0


def draw(ax, p, tm, phase, title):
    hk = hooked_faces(p, tm, phase)
    tris = tm.triangles[:, :, :2]
    from matplotlib.collections import PolyCollection
    ax.add_collection(PolyCollection(tris[~hk], facecolor="#c9c4b8", edgecolor="none"))
    ax.add_collection(PolyCollection(tris[hk], facecolor="#d62728", edgecolor="none"))
    # vertical faces have no area seen from above, so also draw their edges thick
    from matplotlib.collections import LineCollection
    segs = np.concatenate([tris[hk][:, [0, 1]], tris[hk][:, [1, 2]], tris[hk][:, [2, 0]]])
    ax.add_collection(LineCollection(segs, colors="#d62728", linewidths=3))
    r = p.shell_r
    ax.add_patch(plt.Circle((0, 0), r, fill=False, lw=1))
    for i in range(p.slices):
        a = math.radians(phase + 360 * i / p.slices)
        ax.plot([0, r * math.cos(a)], [0, r * math.sin(a)], "k-", lw=1.5)
        m = math.radians(phase + 360 * (i + 0.5) / p.slices)
        ax.annotate("", xy=(0.95 * r * math.cos(m), 0.95 * r * math.sin(m)),
                    xytext=(0.6 * r * math.cos(m), 0.6 * r * math.sin(m)),
                    arrowprops=dict(arrowstyle="->", color="#1f77b4", lw=1.5))
    total = sum(tc.undercut_report(p, tm, phase))
    ax.set_title(f"{title}: cut at {phase:.0f}°, catch {total:.0f} mm²")
    ax.set_xlim(-r - 3, r + 3); ax.set_ylim(-r - 3, r + 3); ax.set_aspect("equal"); ax.axis("off")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("candle", type=Path, help="STL/OBJ of the candle positive")
    ap.add_argument("--config", type=Path, default=tc.HERE / "params.toml")
    ap.add_argument("--out", type=Path, default=Path("out"))
    ap.add_argument("--set", nargs="*", default=[])
    args = ap.parse_args()
    p = tc.load_params(args.config, args.set)
    _, tm = tc.load_candle(p, args.candle)

    step = 360 / p.slices
    phases = np.arange(0, step, 1.0)
    scores = np.array([sum(tc.undercut_report(p, tm, ph)) for ph in phases])
    best, worst = phases[scores.argmin()], phases[scores.argmax()]

    fig, axs = plt.subplots(1, 3, figsize=(16, 5.4))
    axs[0].plot(phases, scores, "k-")
    axs[0].axvline(best, color="#2ca02c", ls="--", label=f"best {best:.0f}°")
    axs[0].axvline(worst, color="#d62728", ls="--", label=f"worst {worst:.0f}°")
    axs[0].set_xlabel("cut angle (°)"); axs[0].set_ylabel("catch, all wedges (mm²)")
    axs[0].set_title(f"{p.slices} slices: catch vs. cut angle"); axs[0].legend(); axs[0].grid(alpha=0.3)
    draw(axs[1], p, tm, best, "BEST")
    draw(axs[2], p, tm, worst, "WORST")
    fig.text(0.5, 0.01, "Top view. Red = candle surface that faces away from its wedge's pull direction "
             "(blue arrow), so the wedge would catch on it.", ha="center")
    out = tc.output_dir(p, args.out)
    out.mkdir(parents=True, exist_ok=True)
    plt.tight_layout(rect=(0, 0.04, 1, 1))
    plt.savefig(out / "undercut_report.png", dpi=110)
    print(f"best {best:.0f}° ({scores.min():.0f} mm²), worst {worst:.0f}° ({scores.max():.0f} mm²)")
    print("wrote", out / "undercut_report.png")


if __name__ == "__main__":
    main()
