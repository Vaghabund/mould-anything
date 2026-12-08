"""
Builds a simple test candle (default test/test_candle.stl, or the path given):

  python make_test_candle.py [out.stl]

A simple candle with known undercuts, to check the
automatic slice detection.

  - round body, Ø56, from z=5 up to 61.8
  - three square "ears" sticking straight out at 0°, 100° and 220°

An ear can only be pulled out along its own direction. So a wedge must either be
centred on an ear, or a cut must run through the ear. Anything in between hooks.
"""
import sys
from pathlib import Path

import math
from manifold3d import Manifold

HERE = Path(__file__).resolve().parent


def ear(angle_deg: float, z0: float, length=20.0, width=12.0, height=12.0) -> Manifold:
    box = Manifold.cube((length + 15, width, height)).translate((0, -width / 2, z0))
    return box.rotate((0, 0, angle_deg))


body = Manifold.cylinder(61.8 - 5, 28, 28, 128).translate((0, 0, 5))
for a, z in ((0, 15), (100, 30), (220, 44)):
    body += ear(a, z)

target = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "test" / "test_candle.stl"
target.parent.mkdir(parents=True, exist_ok=True)
mesh = body.to_mesh()
import numpy as np, trimesh
trimesh.Trimesh(np.asarray(mesh.vert_properties)[:, :3], np.asarray(mesh.tri_verts)).export(target)
print("wrote", target)
