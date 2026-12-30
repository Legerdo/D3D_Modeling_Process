"""기존 검토 폴더를 옮기지 않는 수집에서 충돌·대장 복구를 점검한다."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts import environment
environment.use_library()
from scripts.base import ROOT,sha
from tools.review.refresh import _transfer


class UpdateTests(unittest.TestCase):
    def setUp(self):
        (ROOT / "runtime/transient").mkdir(parents=True, exist_ok=True)
        tmp=TemporaryDirectory(dir=ROOT/"runtime/transient")
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.src=self.root/"new"
        self.dst=self.root/"visible"
        self.src.mkdir()
        self.dst.mkdir()
        self.items=[]
        self.stash=self.root/"keep"
        for i,name in enumerate(("face","summary","current")):
            incoming=self.src/name
            current=self.dst/name
            prior=None
            if i!=1:
                current.write_text("original")
                prior=sha(current)
            incoming.write_text("replacement")
            self.items.append((incoming,current,prior,sha(incoming)))

    def test_rollback_after_visible_check(self):
        def fail():
            self.assertTrue(all(dst.read_text()=="replacement"for _,dst,_,_ in self.items))
            raise ValueError("mismatch")
        with self.assertRaisesRegex(ValueError,"mismatch"):
            _transfer(self.items,self.stash,fail)
        self.assertEqual((self.dst/"face").read_text(),"original")
        self.assertEqual((self.dst/"current").read_text(),"original")
        self.assertFalse((self.dst/"summary").exists())

    def test_preserve_edits_and_existing_paths(self):
        (self.dst/"summary").write_text("user")
        with self.assertRaises(ValueError):
            _transfer(self.items,self.stash,self.fail)
        self.assertEqual((self.dst/"face").read_text(),"original")
        self.assertEqual((self.dst/"summary").read_text(),"user")

    def test_modified_file_blocks_whole_transaction(self):
        (self.dst/"current").write_text("unrelated")
        with self.assertRaises(ValueError):
            _transfer(self.items,self.stash,self.fail)
        self.assertEqual((self.dst/"face").read_text(),"original")
        self.assertEqual((self.dst/"current").read_text(),"unrelated")

    def test_open_folder_does_not_prevent_file_refresh(self):
        import os
        replace=os.replace
        def file_only(src,dst):
            if Path(src).is_dir():
                raise PermissionError("folder open")
            return replace(src,dst)
        with patch("tools.review.refresh.os.replace",side_effect=file_only):
            _transfer(self.items,self.stash,lambda:None)
        self.assertTrue(all(dst.read_text()=="replacement"for _,dst,_,_ in self.items))

    def test_busy_current_restores_completed_files(self):
        import os
        replace=os.replace
        def locked(src,dst):
            if Path(dst).name=="current":
                raise PermissionError("busy")
            return replace(src,dst)
        with patch("tools.review.refresh.os.replace",side_effect=locked):
            with self.assertRaises(PermissionError):
                _transfer(self.items,self.stash,self.fail)
        self.assertEqual((self.dst/"face").read_text(),"original")
        self.assertFalse((self.dst/"summary").exists())

    def test_only_verified_prior_review_copies_can_be_retired(self):
        from tools.review.refresh import _retire
        prev=self.root/"take1"
        src=prev/"Review"
        dst=self.dst/"Preview"/"Review"
        for folder in src,dst:
            folder.mkdir(parents=True)
            (folder/"sample.webp").write_bytes(b"verified")
            (folder/"checksums.sha256").write_text("index",encoding="utf8")
        (prev/"delivery.json").write_text("{}",encoding="utf8")
        old=dict(job="take1",delivery=sha(prev/"delivery.json"),
                 preview={"Review/"+name:sha(src/name)for name in ("sample.webp","checksums.sha256")})
        fresh=dict(job="take2",preview={"Review/checksums.sha256":"next"})
        with self.assertRaises(ValueError):
            _retire(self.dst,self.root,old,fresh,False)
        with self.assertRaises(ValueError):
            _retire(self.dst,self.root,old,dict(fresh,job="take1"),True)
        retire=_retire(self.dst,self.root,old,fresh,True)
        self.assertEqual(retire,[(None,dst/"sample.webp",sha(src/"sample.webp"),None)])
        with self.assertRaisesRegex(ValueError,"check"):
            _transfer(retire+self.items,self.stash,lambda:(_ for _ in ()).throw(ValueError("check")))
        self.assertEqual((dst/"sample.webp").read_bytes(),b"verified")
        (src/"sample.webp").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            _retire(self.dst,self.root,old,fresh,True)

    def test_omitted_file_must_have_an_untouched_copy(self):
        from tools.review.refresh import _retire
        prev=self.root/"take1"
        (prev/"Review").mkdir(parents=True)
        (prev/"delivery.json").write_text("{}")
        ch=prev/"Review/checksums.sha256"
        ch.write_bytes(b"index")
        old=dict(job="take1",delivery=sha(prev/"delivery.json"),
                 preview={"Review/checksums.sha256":sha(ch),"user.txt":"custom"})
        fresh=dict(job="take2",preview={"Review/checksums.sha256":"new"})
        with self.assertRaisesRegex(ValueError,"검토 자료"):
            _retire(self.dst,self.root,old,fresh,True)

    def test_retiring_a_verified_copy_commits_pointer_last(self):
        target=self.dst/"old"
        target.write_bytes(b"verified")
        deletion=(None,target,sha(target),None)
        _transfer(self.items[:-1]+[deletion,self.items[-1]],self.stash,lambda:None)
        self.assertFalse(target.exists())
        self.assertEqual((self.dst/"current").read_text(),"replacement")


if __name__=="__main__":
    unittest.main()
