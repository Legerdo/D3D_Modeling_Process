"""Blender 전용. 단순 곡면의 국소 법선과 고정부 옆에서 일어나는 순간 교차를 분리한다."""

from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import bpy
import numpy as np
from scripts.base import ROOT, need, safe, write
from scripts.appearance import shape, probe


def mesh(name, points, faces):
    data = bpy.data.meshes.new(name)
    data.from_pydata(points, [], faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj["d3d_part"] = name
    return obj


def make_pair(name, locations):
    p, f = [], []
    for x, y, z in locations:
        start = len(p)
        for k in (-1, 1):
            for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                p.append((x + i * 0.5, y + j * 0.5, z + k * 0.5))
        f.extend(
            [
                [start + i for i in face]
                for face in (
                    (0, 3, 2, 1),
                    (4, 5, 6, 7),
                    (0, 1, 5, 4),
                    (1, 2, 6, 5),
                    (2, 3, 7, 6),
                    (3, 0, 4, 7),
                )
            ]
        )
    return mesh(name, p, f)


def contact_fixture(folder):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    a = make_pair("Fixed", [(-3, 0, 0), (0, 0, 0)])
    b = make_pair("Moving", [(-2.65, 0.2, 0.1), (0.19, -2.3, 0.23)])
    b.shape_key_add(name="Basis")
    slide = b.shape_key_add(name="Slide")
    for p in list(slide.data)[8:]:
        p.co.y += 4.6
    objects = {a.name: a, b.name: b}
    sites = {k: np.arange(16) for k in objects}
    rule = dict(parts=list(objects), allow={k: list(range(8)) for k in objects})
    rows = []
    for i, f in enumerate((0.0, 0.25, 0.5, 0.75, 1.0, 0.0)):
        probe.apply(None, objects, [], [dict(part="Moving", key="Slide", value=1.0)], f, "native", {})
        row = probe.contacts(objects, bpy.context.evaluated_depsgraph_get(), sites, rule, "slide/" + str(i))
        assert row["allowed"] > 0 and row["passed"] == (f != 0.5), (f, row)
        rows.append(dict(mix=f, **row))
    write(folder / "contacts.json", rows)
    print("CONTACT", rows[2], flush=True)


def patch(folder, variant):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    folder.mkdir()
    n = 9
    x, z = np.meshgrid(np.linspace(-0.1, 0.1, n), np.linspace(-0.1, 0.1, n))
    y = 0.75 * x * x + 0.36 * z * z + 0.004 * np.exp(-(((z - 0.025) / 0.008) ** 2))
    pos = np.column_stack((x.ravel(), y.ravel(), z.ravel() + 1.0))
    f = [(j, j + 1, j + 1 + n, j + n) for j in range(n * (n - 1)) if (j + 1) % n]
    if variant == "position":
        pos = shape.local_shape(
            pos, [dict(center_m=[0.01, 0.0, 1.0], radius_m=[0.085, 0.04, 0.085], offset_mm=[0.0, -3.0, 0.0])]
        )
    ob = mesh("Patch", pos, f)
    for poly in ob.data.polygons:
        poly.use_smooth = True
    material = bpy.data.materials.new("Guide")
    material.diffuse_color = (0.46, 0.31, 0.18, 1.0)
    material.roughness = 0.54
    ob.data.materials.append(material)
    ob.shape_key_add(name="Basis")
    for name in ("Smile", "JawOpen"):
        key = ob.shape_key_add(name=name)
        for point in key.data:
            a, b, c = point.co
            radius = np.exp(-(((a - 0.03) / 0.041) ** 2) - ((c - 0.98) / 0.032) ** 2)
            if name == "Smile":
                point.co.y -= 0.009 * radius
            else:
                point.co.z -= 0.018 * radius
    bpy.context.view_layer.update()
    if variant == "normal":
        shape.blend_normals(
            ob, [dict(center_m=[0.0, 0.0, 1.0], radius_m=[0.09, 0.045, 0.09], mix=0.94, iterations=5)]
        )
        assert ob.data.has_custom_normals
    bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=str(folder / "candidate.blend"))
    result = bpy.ops.export_scene.gltf(
        filepath=str(folder / "asset.glb"),
        export_format="GLB",
        export_extras=True,
        export_normals=True,
        export_morph=True,
        export_morph_normal=True,
        export_apply=False,
        export_animations=False,
        export_yup=True,
    )
    assert "FINISHED" in result


if __name__ == "__main__":
    need(bpy.app.background and not bpy.data.filepath, "비어 있는 시험 장면에서만 실행")
    out = safe(ROOT, sys.argv[sys.argv.index("--") + 1])
    contact_fixture(out)
    for variant in ("control", "position", "normal"):
        patch(out / variant, variant)
