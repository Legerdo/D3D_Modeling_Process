"""유지보수용 CC0 변위 자료 준비. 숫자만 읽고 검토한 원자료 외에는 사용하지 않는다."""

import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.base import ROOT, read, need, sha, safe, write
from scripts.environment import use_library

use_library()
import numpy as np


def verified(raw, expected):
    need(hashlib.sha256(raw).hexdigest() == expected, "자료 해시 변경")
    return raw


def source(url, expected):
    need(
        url.startswith(
            (
                "https://raw.githubusercontent.com/makehumancommunity/mpfb2/",
                "https://files2.makehumancommunity.org/asset_packs/cartoon01/",
            )
        ),
        "출처 확인",
    )
    with urlopen(url, timeout=60) as r:
        return verified(r.read(12000000), expected)


def collect(folder):
    path = safe(ROOT, "docs/research/2026-12-23-human-shape/targets.csv", file=True)
    with path.open(encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))[1:]
    spec = read(ROOT, "bases/sources.json")["mpfb"]
    url = "https://raw.githubusercontent.com/" + spec["revision_path"]

    def raw(name):
        return source(url + name, spec["sha256"][name])

    groups = {}
    for line in raw("3dobjs/base.obj").decode("utf8").splitlines():
        if line.startswith("g "):
            region = groups.setdefault(line[2:], set())
        elif line.startswith("f "):
            region.update(int(q.split("/")[0]) - 1 for q in line.split()[1:])
    need(groups["body"] == set(range(13380)), "기본 연결 변경")
    rig = json.loads(raw("rigs/standard/rig.game_engine.json"))
    heads = [r for r in rows if r[0] == "cartoon01" and r[1].endswith("_head_only")]
    measure = [r for r in rows if r[0] == "mpfb2" and "/measure-" in r[1]]
    need(
        len(heads) == 2 and len(measure) == 40 and all(r[2] == "CC0" for r in heads + measure),
        "고정 후보 변경",
    )
    with zipfile.ZipFile(io.BytesIO(source(heads[0][-1], heads[0][-2]))) as archive:
        head_data = {
            r[1]: verified(archive.read("targets/cartoon/" + r[1] + ".target"), r[-3]) for r in heads
        }

    def pack(row):
        name = row[1]
        if row[0] == "cartoon01":
            payload = head_data[name]
            key = "toon" if "_toon_" in name else "anime"
        else:
            payload = verified(gzip.decompress(source(row[-1], row[-2])), row[-3])
            key = name.split("/measure-")[1]
        data = np.loadtxt(io.BytesIO(payload))
        delta = np.zeros((19158, 3))
        idx = data[:, 0].astype(int)
        need(
            len(set(idx)) == len(idx)
            and idx.min() >= 0
            and idx.max() < len(delta)
            and np.all(data[:, 0] == idx)
            and np.isfinite(data).all(),
            "원본 변위 번호 오류",
        )
        delta[idx] = data[:, [1, 3, 2]] * [0.1, -0.1, 0.1]

        def center(endpoint):
            points = (
                sorted(groups[endpoint["cube_name"]])
                if endpoint["strategy"] == "CUBE"
                else endpoint["vertex_indices"]
            )
            return delta[points].mean(axis=0)

        anchors = np.array([[center(b["head"]), center(b["tail"])] for b in rig.values()])
        return (
            key,
            delta[:13380].astype("<f4"),
            anchors.astype("<f4"),
            dict(name=name, license="CC0-1.0", sha256=row[-3], archive_sha256=row[-2], url=row[-1]),
        )

    arrays = {}
    info = {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        for key, delta, anchors, record in pool.map(pack, heads + measure):
            arrays[key] = delta
            arrays[key + "_rig"] = anchors
            info[key] = record
    bundle = folder / "targets.npz"
    folder.mkdir(parents=True, exist_ok=False)
    with bundle.open("xb") as f:
        np.savez_compressed(f, **arrays)
    write(
        folder / "catalog.json",
        dict(
            version=1,
            topology=read(ROOT, "bases/human_female/probe.json")["native"]["topology"],
            source=spec["revision_path"],
            rig=list(rig),
            sha256=sha(bundle),
            targets=info,
        ),
    )
    print(folder, len(info), sha(bundle))


if __name__ == "__main__":
    collect(safe(ROOT, sys.argv[1]))
