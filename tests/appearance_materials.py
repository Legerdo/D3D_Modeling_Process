"""수치로 만든 재질 시편. 정점색만 바꾼 경우와 UV·노멀맵·알파 진단을 확인한다."""

from pathlib import Path
import io
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.base import ROOT, next_folder, safe, write
from test_appearance import Example, example_plan, contract, glb, views, np
from PIL import Image


def create(folder, green, tangents, packed=False):
    ex = Example()
    d = ex.doc
    if packed:
        ex.blob[:72] = ex.xyz.tobytes() + ex.normal.tobytes()
        d["bufferViews"][0] = dict(buffer=0, byteOffset=0, byteLength=36)
        d["accessors"][1].update(bufferView=len(d["bufferViews"]), byteOffset=0)
        d["bufferViews"].append(dict(buffer=0, byteOffset=36, byteLength=36))
    d["images"] = []
    d["textures"] = []

    def image(colors):
        f = io.BytesIO()
        im = Image.new("RGBA", (2, 2))
        im.putdata(colors)
        im.save(f, "PNG")
        idx = len(d["images"])
        d["images"].append(dict(bufferView=ex.view(f.getvalue()), mimeType="image/png"))
        d["textures"].append(dict(source=idx))
        return dict(index=idx)

    white = (226, 220, 226, 255)
    paint = image([white, white, (232, 219, 218, 164), white])
    normal = image([(145, 109, 250, 255), (180, 128, 244, 255), (128, 128, 255, 255), (131, 121, 254, 255)])
    mr = image([(0, 121, 150, 255), (0, 71, 198, 255), (0, 188, 48, 255), (0, 180, 27, 255)])
    d["materials"] = [
        dict(
            name="Mat",
            alphaMode="BLEND",
            doubleSided=True,
            normalTexture=normal,
            pbrMetallicRoughness=dict(metallicRoughnessTexture=mr, baseColorTexture=paint),
        )
    ]
    d["nodes"][1].update(translation=[0.53, 0.12, -0.3], rotation=[0.0, 0.2588190451, 0.0, 0.9659258263])
    uv = ex.access("VEC2", ex.view(np.array([[0.0, 0.0], [1.0, 0.0], [0.0, 1.0]], "<f4")))
    color = ex.access("VEC4", ex.view(bytes([255, green, 120, 255] * 3)), 5121, normalized=True)
    for i, mesh in enumerate(d["meshes"]):
        pr = mesh["primitives"][0]
        pr.pop("targets")
        mesh.pop("extras")
        mesh.pop("weights")
        attr = pr["attributes"]
        attr.update(TEXCOORD_0=uv)
        if i:
            attr["COLOR_0"] = color
        if tangents:
            attr["TANGENT"] = ex.access("VEC4", ex.view(np.array([[1.0, 0.0, 0.0, 1.0]] * 3, "<f4")))
    return glb.GLB(ex.save(folder))


def inspect(home, name, value, tangents=True, packed=False):
    path = home / name
    path.mkdir()
    asset = create(path, value, tangents, packed)
    cfg = contract.defaults()
    cfg.update(size=320, materials=[dict(id="Blend", part="Right", alpha="BLEND", double_sided=True)])
    meta = asset.report(cfg)
    assert meta["passed"] and set(meta["features"]) == {
        "alpha",
        "metallic",
        "roughness",
        "tangent",
        "texture",
    }
    assert bool(meta["warnings"]) != tangents
    write(path / "asset.json", meta)
    v = views.capture(path, example_plan(), cfg, meta, asset)
    assert v["decoded"] == meta["decoded"]
    assert len(meta["decoded"]) == (0 if packed else 2)
    assert len({tuple(q["corner_rgb"]) for q in v["shots"]}) == 1
    assert all(not q["empty"] for q in v["shots"])
    print(name, len(v["shots"]), v["environment"][:12], v["warnings"], flush=True)
    return path, {q["id"]: q["sha256"] for q in v["shots"]}


if __name__ == "__main__":
    out = next_folder(safe(ROOT, "projects/_checks/appearance"), "materials-")
    print(out, flush=True)
    a, ref = inspect(out, "amber", 174)
    _, packed = inspect(out, "packed", 174, packed=True)
    assert packed == ref, "같은 데이터의 별도 배열과 교차 배열 렌더가 다릅니다."
    b, changed = inspect(out, "red", 10)
    for key in ("geometry_0", "normal_0", "tangent_45", "roughness_0", "metallic_45", "alpha_0"):
        assert ref[key] == changed[key], key
    for key in ("baseColor_0", "worn_045", "mipmap_far"):
        assert ref[key] != changed[key], key
    inspect(out, "tangent_generation", 174, False)
    print("정점색 변경과 형상·거칠기·알파·탄젠트 조건 분리 확인")
