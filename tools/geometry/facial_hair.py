"""사람형 도해의 미세 명암 후보. 표본은 판독 보조이며 해부 위치나 수염의 확정값이 아니다."""
import numpy as np


def inspect_face(image, top, chin):
    from PIL import ImageFilter
    x, bottom = chin
    h = bottom - top
    if h < 150:
        return {"state": "unresolved", "reason": "얼굴 높이 또는 해상도 부족"}
    gray = image.convert("L")
    delta = np.asarray(gray, float) - np.asarray(gray.filter(ImageFilter.GaussianBlur(1.25)), float)
    samples = {}
    for name, dx, dz, w, v in [
        ("control", .135, .635, .054, .036), ("upper_lip", .064, .74, .062, .033),
        ("below_lip", 0, .856, .075, .025), ("jaw", .183, .836, .048, .06),
        ("chin", .036, .944, .068, .032), ("side", .233, .744, .033, .06)
    ]:
        boxes = []
        for side in ([-1, 1] if dx else [1]):
            cx, cy = x + side*dx*h, top + h*dz
            a,b,c,d = (round(t) for t in (cx-w*h/2, cy-v*h/2, cx+w*h/2, cy+v*h/2))
            if a<0 or b<0 or c>image.width or d>image.height:
                continue
            patch = delta[b:d,a:c]
            boxes.append(dict(box=[a,b,c,d], dark_fraction=round(float((patch < -5).mean()),4),
                              grain=round(float(np.median(np.abs(patch))),2)))
        if boxes:
            samples[name] = boxes
    if "control" not in samples:
        return dict(state="unresolved", reason="피부 비교 영역 부족")
    def grain(k):
        return float(np.mean([r["grain"] for r in samples[k]]))
    areas = [k for k in samples if k!="control" and grain(k)>=max(2.,grain("control")+1.5)
             and np.mean([r["dark_fraction"] for r in samples[k]])>=.06]
    return dict(state="stubble_candidate" if len(areas)>=2 else "visual_check",
                samples=samples, textured=areas)


def intake(plan, directory):
    from PIL import Image
    rows={}
    for view in plan["views"]:
        if view.get("level")!="head" or view["direction"]!="front":
            continue
        key=view["id"]
        chin=next((v["xy"] for v in view["landmarks"] if v["id"].lower() in {"chin","chin_tip","menton"}),None)
        with Image.open(directory/(key+".png")) as im, Image.open(directory/(key+"_mask.png")) as mask:
            if chin is None:
                rows[key]=dict(state="unresolved",reason="턱끝 기준점 미등록")
            else:
                rows[key]=inspect_face(im,mask.getbbox()[1],chin)
    return dict(views=rows, state="stubble_candidate" if any(r["state"]=="stubble_candidate" for r in rows.values())
                else "visual_check" if rows else "unresolved",
                note="원화의 인중·입 아래·턱·양볼·구레나룻을 사선과 대조한다. 그림자·점묘·압축 잡음, 별도 조형할 콧수염과 긴 수염도 직접 판독한다.")


def stipple(path, bounds, density, *, seed, samples_mm2, diameter_mm, strength, pixels_per_mm=6):
    """펼친 피부의 mm 좌표에 불규칙한 짧은 모점을 분포시킨다. 흰색은 원래 피부 유지."""
    from PIL import Image, ImageDraw
    x0, z0, x1, z1 = bounds
    w, h = round((x1-x0)*pixels_per_mm), round((z1-z0)*pixels_per_mm)
    if not (0<w<=4096 and 0<h<=4096 and 0<strength<=1 and 0<diameter_mm<=2 and 0<samples_mm2<=10):
        raise ValueError("수염 분포의 크기와 농도를 확인하세요.")
    rng = np.random.default_rng(seed)
    n = round((x1-x0)*(z1-z0)*samples_mm2)
    x,z = rng.uniform(x0,x1,n),rng.uniform(z0,z1,n)
    weight = np.asarray(density(x,z))
    if weight.shape!=x.shape or not np.isfinite(weight).all() or weight.min()<0 or weight.max()>1:
        raise ValueError("분포 함수는 좌표마다 0~1 값을 반환해야 합니다.")
    active = rng.random(n)<weight
    canvas=Image.new("L",(2*w,2*h),255)
    draw=ImageDraw.Draw(canvas)
    for a,b in zip(x[active],z[active]):
        u,v=(a-x0)*pixels_per_mm*2,(z1-b)*pixels_per_mm*2
        r=diameter_mm*pixels_per_mm*rng.uniform(.62,1.37)
        draw.ellipse((u-r,v-r,u+r,v+r*1.25),fill=round(255*(1-strength*rng.uniform(.4,1))))
    canvas.resize((w,h), Image.Resampling.LANCZOS).convert("RGB").save(path)
    return int(active.sum())


def bind_stubble(obj, file, coordinates, *, material_index=0):
    """휴식 메시의 정점별 UV를 별도 층에 고정한다. 기존 기본색과 패킹한 무광 점 분포를 곱한다."""
    import bpy
    mesh=obj.data
    uv=np.asarray(coordinates,float)
    if uv.shape!=(len(mesh.vertices),2) or not np.isfinite(uv).all():
        raise ValueError("피부와 수염 정점 수나 좌표 오류")
    tree=mesh.materials[material_index].node_tree
    shader=next(n for n in tree.nodes if n.type=='BSDF_PRINCIPLED')
    socket=shader.inputs['Base Color']
    color=socket.links[0].from_socket if socket.is_linked else None
    layer=mesh.uv_layers.new(name="FacialHair",do_init=False)
    ids=np.array([v.vertex_index for v in mesh.loops])
    layer.uv.foreach_set("vector",np.clip(uv[ids],0,1).astype("f").ravel())
    texture=tree.nodes.new('ShaderNodeTexImage')
    texture.image=bpy.data.images.load(str(file),check_existing=False)
    texture.image.pack()
    texture.extension='EXTEND'
    link=tree.nodes.new('ShaderNodeUVMap')
    link.uv_map=layer.name
    tree.links.new(link.outputs[0],texture.inputs['Vector'])
    mix=tree.nodes.new('ShaderNodeMixRGB')
    mix.blend_type='MULTIPLY'
    mix.inputs[0].default_value=1.
    if color:
        tree.links.new(color,mix.inputs[1])
    else:
        mix.inputs[1].default_value=socket.default_value
    tree.links.new(texture.outputs['Color'],mix.inputs[2])
    tree.links.new(mix.outputs[0],socket)
    mesh.update()
