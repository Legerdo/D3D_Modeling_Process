"""실제 렌더러가 읽는 가중치 길이와 선택한 옷감 정밀도를 구분한다."""
import unittest
from types import SimpleNamespace
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.environment import use_library
from scripts.base import Problem
use_library()
from tools.review import morph_width
from tools.geometry.precise_reach import split


class Programs(unittest.TestCase):
    def setUp(self):
        self.parts={"Left":[SimpleNamespace(node=3,targets=list(range(13)))],
                    "Right":[SimpleNamespace(node=4,targets=list(range(12)))],
                    "Other":[SimpleNamespace(node=5,targets=[])]}

    def test_program_must_match_even_when_transfer_and_model_agree(self):
        data=morph_width.compare(self.parts,[(3,13,13),(4,12,13),(4,12,12)])
        self.assertFalse(data["passed"])
        self.assertEqual(data["errors"],[dict(part="Right",asset=12,sent=12,program=13)])
        self.assertEqual(data["missing"],[])

    def test_missing_and_wrong_node(self):
        rows=morph_width.compare(self.parts,[(4,12,12)])
        self.assertFalse(rows["passed"])
        self.assertEqual(rows["missing"],["Left"])
        with self.assertRaises(Problem):morph_width.compare(self.parts,[(7,12,12)])

    def test_asymmetric_actual_success(self):
        data=morph_width.compare(self.parts,[(3,13,13),(4,12,12),(3,13,13)])
        self.assertTrue(data["passed"])
        self.assertEqual(data["seen"],2)
        self.assertFalse(morph_width.compare(self.parts,[(3,13,13),(4,13,13)])["passed"])

    def test_source_is_observed(self):
        derived=morph_width.measured_driver()
        self.assertEqual(derived.count("gl.uniform1fv="),1)
        self.assertIn("upload(handle,data,...params)",derived)
        self.assertIn("widths:watch.widths.splice(0)",derived)

    def test_distinct_layers(self):
        support=dict(layers=["body","left","right"],tolerance_mm=.11)
        special=split(support,["left","right"],.095)
        self.assertEqual(special["layers"],["left","right"])
        self.assertEqual(special["tolerance_mm"],.095)
        self.assertEqual(support,dict(layers=["body"],tolerance_mm=.11))

    def test_refuse_relaxed_budget_or_duplicate(self):
        support=dict(layers=["body","left","right"],tolerance_mm=.11)
        for names,t in [([], .05),(["left","left"],.07),(["hat"],.01),(["left"],.12),
                        (["body","left","right"],.065),(["right"],float("nan"))]:
            with self.assertRaises(Problem):split(support,names,t)
        self.assertEqual(len(support["layers"]),3)


if __name__=="__main__":unittest.main()
