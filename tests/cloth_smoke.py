"""솔버 설치 이후 별도 프로젝트에서 움직이는 천과 보조 본을 대조한다."""
import argparse
import json
import shutil
import subprocess
import sys

sys.dont_write_bytecode=True
from base_smoke import ROOT, command, environment, setup
from scripts.cloth.runtime import selected


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--device",choices=["webgpu","cpu"],default="cpu")
    device=parser.parse_args().device
    package=selected(device=="webgpu")
    dest=setup()
    engine=dest / "runtime/cloth-engine"
    shutil.copytree(package.parent,engine/package.parent.name)
    shutil.copyfile(package.parent.parent/"current.json", engine/"current.json")
    script=dest/"cloth_smoke_blender.py"
    shutil.copyfile(ROOT/"tests"/script.name,script)
    model=dest/"models/ClothFixture"
    (model/"source").mkdir(parents=True)
    def run(what):
        with (dest.parent/(what+".log")).open("xb") as stream:
            proc=subprocess.run([environment.blender(),"-b","--factory-startup","--disable-autoexec",
                "--python-exit-code","1","-P",str(script),"--",what,model.name],
                cwd=dest.parent,stdout=stream,stderr=subprocess.STDOUT)
        if proc.returncode:
            raise AssertionError((dest.parent/(what+".log")).read_text("utf8",errors="replace")[-1400:])
    run("prepare")
    print(command(dest,"cloth-bake",model.name,"--device",device)[-650:],flush=True)
    adopt=["cloth-use",model.name,"bake-0001","--save-as","Example"]
    settings=model/"cloth.json"
    original=settings.read_bytes()
    try:
        settings.write_text("{}",encoding="utf8")
        command(dest,*adopt,expected=2)
        assert not (model/"source/Example.drape.npz").exists()
    finally:
        settings.write_bytes(original)
    command(dest,*adopt)
    command(dest,*adopt,expected=2)
    command(dest,"cloth-bake",model.name,"--save-as","Example",expected=2)
    import numpy as np
    with np.load(dest/"projects/_checks/cloth/bake-0001/cloth.npz",allow_pickle=False) as before, \
            np.load(model/"source/Example.drape.npz",allow_pickle=False) as after:
        assert np.array_equal(before["positions"],after["positions"])
    run("apply")
    print(json.loads((model/"replayed.json").read_text("utf8")))


if __name__=="__main__":
    main()
