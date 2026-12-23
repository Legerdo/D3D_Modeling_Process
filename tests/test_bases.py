"""실제 동봉 파일의 목록과 잠금, 분할 정점 대응 및 오용 경계를 검증한다."""
import io
from contextlib import redirect_stdout
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.base import ROOT, hashes, read, write, sha
from scripts.environment import use_library
use_library()
import numpy as np
from scripts.bases import library
from scripts.bases.sections import topology, correspondence
from scripts.plan import defaults


class Catalog(unittest.TestCase):
    def test_profiles(self):
        entries = {v["id"]: v for v in library.catalog()}
        self.assertTrue({"human_male", "human_female", "human_child", "hero_female", "hero_male"} <= entries.keys())
        regular = [v for v in entries.values() if v["family"] == "mpfb"]
        self.assertEqual(1, len({v["topology"] for v in regular}))
        self.assertEqual(3, len({v["sha256"] for v in regular}))
        self.assertTrue(all("Blink_R" in v["keys"] and "JawOpen" in v["keys"] for v in regular))
        self.assertTrue(all(v["license"] == "CC0-1.0" for v in entries.values()))

    def test_kind_and_expression_filter(self):
        for kind, profile, expected in [("animal", None, []), ("prop", None, []),
                                        ("character", "child", ["human_child"]),
                                        ("character", "female", ["human_female"])]:
            with redirect_stdout(io.StringIO()) as text:
                library.listing(SimpleNamespace(kind=kind, profile=profile, face=True))
            self.assertEqual(expected, [v["id"] for v in json.loads(text.getvalue())["models"]])

    def test_exchange_seam_and_missing_vertex(self):
        source = np.array([[0., 0, 0], [1., 1, 0], [-1., 0, 1]])
        indices = [2, 0, 0, 1]
        np.testing.assert_equal(correspondence(source, source[indices]), indices)
        with self.assertRaises(ValueError):
            correspondence(source, source[indices[:-1]])

    def test_winding_and_reordering(self):
        shell = np.array([[0, 1, 2], [0, 2, 3], [0, 3, 1], [3, 2, 1]])
        self.assertNotEqual(topology(shell), topology(shell[::-1]))
        shell[0] = shell[0, ::-1]
        with self.assertRaises(ValueError):
            topology(shell)


class Selection(unittest.TestCase):
    def setUp(self):
        (ROOT / "runtime/transient").mkdir(parents=True,exist_ok=True)
        work = TemporaryDirectory(dir=ROOT / "runtime/transient")
        self.addCleanup(work.cleanup)
        self.folder = Path(work.name)
        manifest = dict(version=3, kind="character", rig=False, sources=[], name="Study")
        write(self.folder / "reference_manifest.json", manifest)
        self.plan = defaults(manifest)
        self.plan["stages"][0]["parts"] = [{"id": "Core"}]
        self.args = SimpleNamespace(base_id="human_child", part="Core", reason="연령별 비율 확인")
        self.note = SimpleNamespace(ref_id="shape", url="https://example.org/technical",
                                    observed="측면 회전축", use="관절 위치", exclude="재질", license="열람 전용")

    def choose(self):
        with redirect_stdout(io.StringIO()):
            library.choose(self.folder, self.args)

    def test_frozen_snapshot(self):
        self.choose()
        files = library.assets(self.folder, self.plan)
        state = hashes(self.folder, files)
        library.frozen(self.folder, self.plan, state)
        with self.assertRaises(ValueError):
            self.choose()
        (self.folder / library.SURFACE).write_bytes(b"changed")
        with self.assertRaises(ValueError):
            library.frozen(self.folder, self.plan, state)

    def test_unsafe_unlisted_and_locked(self):
        for invalid in ("../base", "missing", "COM1"):
            self.args.base_id = invalid
            with self.assertRaises(ValueError):
                self.choose()
        self.args.base_id = "human_male"
        write(self.folder / "review_lock.json", {})
        with self.assertRaises(ValueError):
            self.choose()
        with self.assertRaises(ValueError):
            library.record(self.folder, self.note)

    def test_extra_reference_after_prepare(self):
        with redirect_stdout(io.StringIO()):
            library.record(self.folder, self.note)
        with self.assertRaises(ValueError):
            library.frozen(self.folder, self.plan, {})
        self.assertEqual(1, len(library.assets(self.folder, self.plan)))
        self.note.url = "file:///private"
        self.note.ref_id = "other"
        with self.assertRaises(ValueError):
            library.record(self.folder, self.note)

    def test_rewritten_hash_is_not_a_new_source(self):
        self.choose()
        selected = read(self.folder, library.SELECTED)
        local = self.folder / library.SURFACE
        local.write_bytes(b"unverified")
        selected["model"]["sha256"] = sha(local)
        write(self.folder / library.SELECTED, selected, replace=True)
        with self.assertRaisesRegex(ValueError, "소체 목록"):
            library.assets(self.folder, self.plan, require_catalog=True)

    def test_wrong_type_or_stage(self):
        self.choose()
        self.plan["stages"][0]["parts"] = []
        with self.assertRaises(ValueError):
            library.assets(self.folder, self.plan)
        self.plan["stages"][0]["parts"] = [{"id": "Core"}]
        self.plan["kind"] = "prop"
        with self.assertRaises(ValueError):
            library.assets(self.folder, self.plan)


if __name__ == "__main__":
    unittest.main()
