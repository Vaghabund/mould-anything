"""Builds the example candle through the geometry and through the app's local API.

  python -m unittest discover tests
"""
import contextlib
import io
import json
import sys
import tempfile
import tomllib
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import trimesh

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import totem_candle as tc                       # noqa: E402
from mould_anything import server               # noqa: E402

CANDLE = ROOT / "examples" / "three_ears.stl"
SETTINGS = {"candle_up_axis": "z", "year": "2031", "slices": 3}


def quiet(fn, *args, **kw):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*args, **kw)


class Geometry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = tc.load_params(ROOT / "params.toml", ["candle_up_axis=z", "year=2031", "slices=3"])
        cls.candle, cls.tm = quiet(tc.load_candle, cls.p, CANDLE)

    def test_every_part_is_a_closed_solid(self):
        with tempfile.TemporaryDirectory() as tmp:
            out, files = quiet(tc.build, self.p, tmp, candle=self.candle, candle_tm=self.tm)
            self.assertEqual(sorted(files), sorted(
                [f"wedge_0{i}_of_03.stl" for i in (1, 2, 3)]
                + ["baseplate_2031.stl", "wick_holder.stl", "preview_candle_2031.stl"]))
            for name in files:
                mesh = trimesh.load(out / name, force="mesh")
                self.assertTrue(mesh.is_watertight, name)
                self.assertGreater(mesh.volume, 0, name)
                if name.startswith(("wedge", "baseplate")):          # must slide into the pipe
                    r = (mesh.vertices[:, :2] ** 2).sum(axis=1).max() ** 0.5
                    self.assertLessEqual(r, self.p.pipe_id / 2 + 1e-3, name)

    def test_optimized_cuts_are_no_worse_than_equal_cuts(self):
        worst = lambda cuts: max(tc.undercut_report(self.p, self.tm, cuts))
        equal = worst(tc.best_phase(self.p, self.tm))
        self.assertLessEqual(worst(tc.optimize_cuts(self.p, self.tm)), equal + 1e-6)


class App(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv, cls.url = server.start(0)

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def get(self, path):
        with urllib.request.urlopen(self.url + path) as r:
            return r.read()

    def api(self, name, **body):
        req = urllib.request.Request(self.url + "api/" + name, json.dumps(body).encode())
        with urllib.request.urlopen(req) as r:
            return json.load(r)

    def test_page_works_offline(self):
        page = self.get("").decode()
        self.assertNotIn("cdn.", page)
        for script in ("build/three.module.js", "examples/jsm/controls/OrbitControls.js",
                       "examples/jsm/controls/TransformControls.js", "examples/jsm/loaders/STLLoader.js"):
            self.assertGreater(len(self.get("vendor/three/" + script)), 1000, script)

    def test_open_optimize_build_save(self):
        with tempfile.TemporaryDirectory() as tmp:
            req = {"model": str(CANDLE), "config": None, "out": tmp, "set": SETTINGS}
            loaded = self.api("load", **req)
            self.assertNotIn("error", loaded)
            self.assertGreater(loaded["faces"], 0)
            cuts = self.api("optimize", **req, n=3)["cuts"]
            req["set"] = {**SETTINGS, "cut_angles": cuts}
            built = self.api("build", **req)
            for name in built["files"]:
                self.assertGreater(len(self.get(f"out/{built['rel']}/{name}")), 84, name)
            saved = Path(self.api("save", **req, target=str(Path(tmp) / "mine"))["saved"])
            config = tomllib.loads(saved.read_text(encoding="utf-8"))
            self.assertEqual((config["year"], config["cut_angles"]), ("2031", cuts))

    def test_build_without_output_folder_is_refused(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(urllib.error.HTTPError) as e:
            self.api("build", model=str(CANDLE), config=None, set=SETTINGS)
        self.assertIn("output folder", json.load(e.exception)["error"])
        e.exception.close()


if __name__ == "__main__":
    unittest.main()
