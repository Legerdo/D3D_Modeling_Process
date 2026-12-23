"""점수 없는 검수가 끝난 뒤 볼 수 있는 로컬 보고서와 공통 조건 대조."""
import json
from collections import defaultdict
from ..base import ROOT, digest, read, safe, write
from .contract import MODES


def display(trial):
    suffix = (" · %g°" % trial["sample"] if trial["kind"] == "axis" else
              " · %d/%d" % (trial["sample"] + 1, trial["count"]))
    return trial["name"] + suffix


def summarize_detail(raw):
    items = []
    for label, pic in raw["pictures"].items():
        sample = raw["samples"][pic["index"]]
        selected = sample["values"][label][pic["mesh"]]
        items.append(dict(label=label, picture=pic, stat=selected, trial=display(sample["trial"])))
    opposite = {}
    for sample in raw["samples"]:
        task = sample["trial"]
        for fixed, bands in sample["opposite"].items():
            for name, values in bands.items():
                for v in values:
                    key = task["bone"], fixed, name, v["mesh"]
                    if key not in opposite or opposite[key]["mm"] < v["mm"]:
                        opposite[key] = {**v, "trial": display(task), "fixed": fixed, "band": name}
    return dict(areas=sorted(items, key=lambda a: -a["stat"]["severity"]),
                opposite=sorted(opposite.values(), key=lambda a: -a["mm"]))


def generate(folder, summary):
    data = {m: summarize_detail(read(folder, m + ".json")) for m in MODES}
    save_html(folder, {"info": summary, "modes": data})


def save_html(folder, data):
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    template = safe(ROOT, "scripts/deform/report.html", file=True).read_text("utf8")
    write(folder / "index.html", template.replace("__DATA__", payload.replace("<", "\\u003c")))


def index(report):
    idx = {}
    for entry in report["samples"]:
        trial = entry["trial"]
        for label, parts in entry["values"].items():
            for mesh, value in parts.items():
                # 팔꿈치처럼 축이 달라지거나 클립의 표본 수가 바뀌면 다른 시험이다.
                key = (label, mesh, digest({k: v for k, v in trial.items() if k not in ("regions", "fixed")}))
                idx[key] = (display(trial), value)
    return idx


def contrast(old, new):
    groups = defaultdict(list)
    for key in sorted(old.keys() & new.keys()):
        label, mesh, _ = key
        name, a = old[key]
        _, b = new[key]
        if (a["edges"], a["triangles"]) != (b["edges"], b["triangles"]):
            continue
        groups[label, mesh].append((name, a, b))
    collected = []
    for (label, mesh), rows in groups.items():
        # 같은 자세의 쌍만 남긴 뒤 각각 최악값과 발생 위치를 표시한다.
        result = dict(label=label, mesh=mesh, samples=len(rows))
        for i, key in enumerate(("before", "after"), 1):
            peak = max(rows, key=lambda r: r[i]["length"][2])
            result[key] = dict(p99=peak[i]["length"][2], trial=peak[0],
                               minimum=min(r[i]["length"][0] for r in rows),
                               maximum=max(r[i]["length"][3] for r in rows),
                               mm=max(r[i]["max_change_mm"] for r in rows))
        collected.append(result)
    matched = sum(r["samples"] for r in collected)
    return {"matched": matched, "before": len(old), "after": len(new),
            "rows": sorted(collected, key=lambda r: -max(r["before"]["p99"], r["after"]["p99"]))}


def compare(root):
    old, new = (root / s for s in ("baseline", "current"))
    a, b = (read(folder, "summary.json") for folder in (old, new))
    differences = [k for k in sorted(a["context"]) if a["context"][k] != b["context"][k]]
    result = dict(baseline=a["job"], current=b["job"], changed=differences,
                  same_profile=a["profile"] == b["profile"], modes={})
    result["views"] = []
    if not {"views", "masks", "references"}.intersection(differences):
        for key in sorted(a.get("views", {}).keys() & b.get("views", {}).keys()):
            result["views"].append({"view":key, "before":a["views"][key], "after":b["views"][key]})
    for mode in MODES:
        result["modes"][mode] = contrast(*(index(read(folder, mode+".json")) for folder in (old, new)))
        result["modes"][mode]["side"] = [a[mode]["side_mm"], b[mode]["side_mm"]]
    result["full"] = not differences and result["same_profile"] and all(
        r["matched"] and r["matched"] == r["before"] == r["after"] for r in result["modes"].values())
    write(root / "comparison.json", result)
    save_html(root, {"comparison": result})
