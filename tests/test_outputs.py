"""출력 경로와 사본 교체 계약. 실제 모델과 분리한 임시 트리에서 시험한다."""

import io
import json
import sys
import unittest
from argparse import Namespace
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import base, environment, outputs
from scripts.candidates import policy, registry
from scripts.base import read, write, sha, job, safe

environment.use_library()
from PIL import Image


class OutputTests(unittest.TestCase):
    def setUp(self):
        scratch = safe(base.ROOT, "runtime/transient/group-tests")
        scratch.mkdir(exist_ok=True, parents=True)
        tmp = TemporaryDirectory(dir=scratch)
        self.addCleanup(tmp.cleanup)
        self.models = Path(tmp.name) / "models"
        self.models.mkdir()
        for module in (base, outputs):
            swap = patch.object(module, "MODELS", self.models)
            swap.start()
            self.addCleanup(swap.stop)
        self.art = self.models.parent / "sample.png"
        Image.new("RGBA", (11, 15), "green").save(self.art)

    def new(self, name="예제_02", day="20261224"):
        args = Namespace(name=name, kind="prop", rig=False, date=day, images=[str(self.art)])
        stream = io.StringIO()
        with redirect_stdout(stream):
            policy.initialize(args)
        result = json.loads(stream.getvalue())
        folder = base.ROOT / result["job"]
        self.assertEqual(str(folder.name), result["id"])
        self.assertEqual(job(result["id"]), folder)
        self.assertEqual(folder.parent.parent, self.models.parent / "projects")
        self.assertEqual(self.models / name, base.ROOT / result["output"])
        self.assertEqual(folder, job(folder))
        return folder

    def finished(self, folder, data):
        name = folder.parent.name
        for k in (name + ".glb", name + ".blend", "README.md", "preview.png", "comparison.png"):
            write(folder / k, data + k)
        write(folder / "comparison.html", 'const data={"details":[],"views":{},"thumbs":[],"orbit":[]};')
        write(folder / "review_lock.json", dict(reference="source_analysis/ref"))
        write(folder / "validation/stages/assembly/r0001/capture.json", dict(files={}))
        files = {
            k: sha(folder / k)
            for k in [name + ".blend", name + ".glb", "comparison.html", "preview.png", "comparison.png"]
        }
        write(
            folder / "delivery.json",
            dict(
                exchange="validation/stages/assembly/r0001/exchange",
                created="2026-12-24T14:40",
                files=files,
                scope=dict(scope="limited", missing=["시점 <테스트>"]),
            ),
        )
        return folder

    def test_new_rigged_character_records_gaze_only_on_that_job(self):
        for kind, rig, active in (("character",True,True), ("character",False,False), ("prop",True,False)):
            args=Namespace(name="Trial", kind=kind, rig=rig, date="20261226", images=[str(self.art)])
            stream=io.StringIO()
            with redirect_stdout(stream):
                policy.initialize(args)
            folder=base.ROOT / json.loads(stream.getvalue())["job"]
            self.assertTrue(policy.enabled(folder))
            plan=read(folder,"plan.json")
            manifest=read(folder,"reference_manifest.json")
            self.assertEqual("gaze" in plan,active)
            self.assertEqual("gaze" in manifest,active)
            self.assertEqual("handoff" in plan,active)
            if active:
                self.assertEqual(plan["handoff"],manifest["handoff"])
                self.assertEqual(plan["handoff"]["mode"],"active")
                self.assertEqual(manifest["gaze"],1)
                self.assertEqual(plan["gaze"]["mode"],"rigid")
                self.assertIsNone(plan["gaze"]["eyes"]["L"]["iris_xz_m"])

    def test_preview_is_explicit_and_scope_cannot_disappear(self):
        args=Namespace(name="Optional",kind="character",rig=True,date="20261226",
                       images=[str(self.art)],handoff="preview",handoff_reason="")
        with self.assertRaises(ValueError):
            policy.initialize(args)
        self.assertFalse((base.projects()/args.name).exists())
        args.handoff_reason="저장 없이 리그 시범을 요청한 시험"
        with redirect_stdout(io.StringIO()) as stream:
            policy.initialize(args)
        d=base.ROOT/json.loads(stream.getvalue())["job"]
        p=read(d,"plan.json")
        self.assertEqual(p.pop("handoff")["mode"],"preview")
        write(d/"plan.json",p,replace=True)
        with self.assertRaisesRegex(ValueError,"인계 범위"):policy.enabled(d)

    def test_failed_active_gate_keeps_existing_home(self):
        previous=self.finished(self.new("Independent"),"first")
        outputs.collect(previous)
        home=self.models/"Independent"/"Start.html"
        before=sha(home)
        new=self.finished(self.new("Independent"),"next")
        new_plan=dict(read(new,"plan.json"),handoff=dict(version=1,mode="active",reason=""))
        write(new/"plan.json",new_plan,replace=True)
        with self.assertRaises(ValueError):
            outputs.collect(new)
        self.assertEqual(sha(home),before)
        self.assertEqual(job("Independent"),previous)

    def test_approved_gaze_preview_is_copied_and_sealed(self):
        f=self.finished(self.new("Linked"), "data")
        rel="validation/stages/assembly/r0001/appearance/gaze.html"
        write(f/rel,"시선 화면")
        rec=read(f,"delivery.json")
        rec["files"][rel]=sha(f/rel)
        write(f/"delivery.json",rec,replace=True)
        outputs.collect(f)
        dst=self.models/"Linked"
        self.assertIn("Preview/Gaze.html",(dst/"Start.html").read_text("utf8"))
        self.assertEqual(sha(dst/"Preview/Gaze.html"),sha(f/rel))
        outputs.verify_visible(f)
        write(dst/"Preview/Gaze.html","다른 내용",replace=True)
        with self.assertRaisesRegex(ValueError,"변경"):
            outputs.verify_visible(f)

    def test_same_day_and_next(self):
        f = self.new()
        self.assertEqual(f.name, "예제_02_20261224_Blender")
        self.assertEqual(self.new().name, f.name + "_02")
        self.assertEqual(self.new(day="20261225").name, "예제_02_20261225_Blender")
        self.assertEqual(list(self.models.iterdir()), [])
        self.assertEqual(list(f.parent.parent.iterdir()), [f.parent])
        self.assertFalse((f.parent / "current.json").exists())
        with self.assertRaisesRegex(ValueError, "작업 ID"):
            job("예제_02")

    def test_legacy_and_flat(self):
        key = "item_20261224_Blender"
        old = self.models / "legacy_work" / key
        old.mkdir(parents=True)
        flat = self.models / (key + "_02")
        flat.mkdir()
        self.assertEqual(job(key), old)
        self.assertEqual(job(flat.name), flat)
        self.assertEqual(self.new("item").name, key + "_03")
        (self.models / key).mkdir()
        with self.assertRaisesRegex(ValueError, "여러"):
            job(key)
        self.assertEqual(job(old), old)

    def test_no_leaks(self):
        self.art.write_bytes(b"not a picture")
        with self.assertRaises((OSError, ValueError)):
            self.new()
        self.assertFalse(list(self.models.iterdir()))

    def test_foreign_folder(self):
        (self.models / "other").mkdir()
        write(self.models / "other" / "note.txt", "사용자 파일")
        with self.assertRaisesRegex(ValueError, "사용자"):
            self.new("other")
        self.assertEqual([p.name for p in (self.models / "other").iterdir()], ["note.txt"])

    def test_safe_paths(self):
        f = self.new()
        for p in (
            f.parent,
            f / "source",
            f.parent.parent / "misc",
            self.models.parent,
            f.parent / "other_20261224_Blender",
            self.models / "예제_02" / ".." / "old",
        ):
            with self.subTest(path=p), self.assertRaises(ValueError):
                job(p)
        with self.assertRaisesRegex(ValueError, "예약"):
            self.new("legacy_work")

    def test_new_delivery_replaces_only_managed(self):
        f = self.finished(self.new("Mode L"), "one")
        output = self.models / f.parent.name
        outputs.collect(f)
        self.assertEqual(
            set(p.name for p in output.iterdir()), {"Mode L.blend", "Mode L.glb", "Start.html", "Preview"}
        )
        self.assertEqual(job("Mode L"), f)
        self.assertIn("Mode%20L.glb", (output / "Start.html").read_text("utf8"))
        self.assertNotIn("<테스트>", (output / "Start.html").read_text("utf8"))
        write(output / "my note.txt", "사용자 작업")
        other = self.new("Mode L")
        self.assertEqual(job("Mode L"), f)
        self.finished(other, "two")
        outputs.collect(other)
        self.assertEqual(job("Mode L"), other)
        self.assertEqual(sha(output / "Mode L.glb"), sha(other / "Mode L.glb"))
        self.assertNotEqual(sha(f / "Mode L.glb"), sha(other / "Mode L.glb"))
        self.assertTrue((output / "my note.txt").exists())
        outputs.verify_visible(other)

    def test_edit_never_overwritten(self):
        f = self.finished(self.new(), "A")
        outputs.collect(f)
        output = self.models / f.parent.name
        edited = output / "예제_02.blend"
        edited.write_bytes(b"custom")
        self.assertNotEqual(sha(f / edited.name), sha(edited))
        with self.assertRaisesRegex(ValueError, "사본"):
            outputs.verify_visible(f)
        other = self.finished(self.new(), "B")
        with self.assertRaisesRegex(ValueError, "편집한"):
            outputs.collect(other)
        self.assertEqual(edited.read_bytes(), b"custom")
        self.assertEqual(job("예제_02"), f)
        edited.rename(output / "custom.blend")
        outputs.collect(other)
        outputs.verify_visible(other)

    def test_no_preexisting_files_claimed(self):
        f = self.finished(self.new(), "S")
        write(self.models / f.parent.name / "Start.html", "다른 작업")
        with self.assertRaisesRegex(ValueError, "편집한"):
            outputs.collect(f)
        self.assertFalse((f.parent / "current.json").exists())
        self.assertFalse((self.models / f.parent.name / "예제_02.glb").exists())

    def test_rollback(self):
        one, two = self.finished(self.new(), "1"), self.finished(self.new(), "2")
        outputs.collect(one)
        real = outputs.os.replace

        def replace(a, b):
            if Path(a).parent.name.startswith(".output-") and Path(b).name == "Start.html":
                raise OSError("주입한 파일 잠금")
            return real(a, b)

        with patch.object(outputs.os, "replace", replace), self.assertRaisesRegex(OSError, "잠금"):
            outputs.collect(two)
        self.assertEqual(job("예제_02"), one)
        outputs.verify_visible(one)
        self.assertEqual([p.name for p in one.parent.iterdir() if p.name.startswith(".")], [])

    def test_presentation_scope_and_edits(self):
        f = self.finished(self.new("Scope"), "A")
        write(f / "study" / "local.py", "print(0)")
        write(f / "Review" / "notes.py", "print(1)")
        outputs.collect(f)
        dest = self.models / "Scope"
        self.assertEqual(
            set(p.name for p in (dest / "Preview").iterdir()),
            {"preview.png", "comparison.png", "comparison.html"},
        )
        self.assertFalse(list(dest.rglob("*.py")))
        self.assertNotIn("projects/", (dest / "Start.html").read_text("utf8"))
        edit = dest / "Preview" / "private.txt"
        write(edit, "user note")
        with self.assertRaisesRegex(ValueError, "편집한"):
            outputs.collect(f)
        self.assertEqual(edit.read_text("utf8").strip(), "user note")

    def test_reject_listed_executable_in_review(self):
        f = self.finished(self.new("ReviewOnly"), "B")
        source = f / "Review" / "extra.py"
        write(source, "print(1)")
        write(source.parent / "checksums.sha256", sha(source) + "  extra.py")
        with self.assertRaisesRegex(ValueError, "제출 목록"):
            outputs.collect(f)
        self.assertFalse((self.models / "ReviewOnly" / "Start.html").exists())
        self.assertFalse((f.parent / "current.json").exists())

    def test_prior_output_path_still_resolves(self):
        key = "Old_20260101_Blender"
        old = self.models / "Old" / "work" / key
        old.mkdir(parents=True)
        write(old.parent / "current.json", dict(job=key))
        self.assertEqual(job(key), old)
        self.assertEqual(job("Old"), old)
        self.assertEqual(job(old), old)

    def test_compatibility_pair_only(self):
        entry = read(base.ROOT, "scripts/compatibility/candidates_1_5.json")
        current = registry.tools()
        self.assertEqual(entry["handoff"], current)
        self.assertNotEqual(entry["portrait"], current)
        self.assertTrue(registry.compatible(entry["portrait"], current, "gaze"))
        self.assertFalse(registry.compatible(entry["portrait"], current, "handoff"))
        self.assertFalse(registry.compatible(entry["portrait"], "0" * 64, "gaze"))
        self.assertNotEqual(entry["after"], current)
        self.assertTrue(registry.compatible(entry["after"], current, "gaze"))
        self.assertFalse(registry.compatible(entry["after"], "0" * 64, "gaze"))
        self.assertFalse(registry.compatible(entry["form_1_7"], current, "gaze"))
        self.assertTrue(registry.compatible(entry["before"], current))
        self.assertTrue(registry.compatible(entry["previous"][0], current))
        self.assertFalse(registry.compatible(entry["before"], "0" * 64))
        self.assertFalse(registry.compatible("0" * 64, current))
        old = dict(version=1, tools=entry["before"], selections={"face": "A"})
        self.assertFalse(registry.matching_binding(old, dict(old, tools=current, selections={"face": "B"})))


if __name__ == "__main__":
    unittest.main()
