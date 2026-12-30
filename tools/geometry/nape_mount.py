"""뒷목과 맞닿은 짧은 모발 끝에 목과 두상 사이의 회전 분담을 이식한다."""
import numpy as np

from scripts.base import need
from .nape import smooth
from .transplant import vertices


def transfer(old, adjacent, amount):
    """하나의 뿌리에서 정규화한 피부와 모발의 선형 가중치를 합친다."""
    v = old*(1.-amount)+adjacent*amount
    need(v.min()>-1.e-5 and np.isfinite(v).all() and 0<=amount<=1.,"음의 모발 회전 기여량")
    v = np.maximum(v,0.)
    v[np.argsort(v)[:-4]] = 0.
    v[v<1.e-6] = 0.
    need(v.sum()>1.e-6,"연결할 본이 없습니다.")
    return v/v.sum()


def follow(objects, label, info, amount=1.):
    from mathutils import Vector
    from mathutils.geometry import barycentric_transform
    from mathutils.bvhtree import BVHTree
    hair,skin = objects[label],objects['Porcelain']
    need(not hair.data.shape_keys and len(hair.vertex_groups)==1 and hair.vertex_groups[0].name=='head',
         "정점별 본이나 모프가 있는 가닥은 별도 가동 검사가 필요합니다.")
    p,v = (vertices(obj.data.vertices).astype(float)*1000. for obj in (skin,hair))
    h = info["height_mm"]
    w = info["traces_mm"][-1]/.72
    z = (v[:,2]-h[4])/(h[44]-h[4])
    # 눈앞과 귀 위, 측면 리본과 자유 가닥은 제외한다.
    mask = smooth((1.88-np.abs(v[:,0])/w)/.74)*smooth((.72-z)/.335)*smooth((v[:,1]/w-.12)/.52)
    surf = BVHTree.FromPolygons(p.tolist(), [tri.vertices[:] for tri in skin.data.loop_triangles], all_triangles=True)
    labels = [g.name for g in skin.vertex_groups]
    basis = [Vector(r)for r in np.eye(3)]
    root = np.zeros(len(labels))
    root[labels.index("head")] = 1.
    weights = np.zeros((len(p),len(labels)))
    for pt in skin.data.vertices:
        for row in pt.groups:
            weights[pt.index, row.group]=row.weight
    edges = np.empty((len(hair.data.edges),2),'i4')
    hair.data.edges.foreach_get("vertices",edges.ravel())
    touched = np.flatnonzero(mask>0)
    spread = np.tile(root,(len(v),1))
    for i in touched:
        # 연결 띠에서 머리 쪽으로만 끌리지 않도록, 잔머리 끝의 바로 아래 피부를 읽는다.
        point,_,tri,d = surf.find_nearest(v[i]-[0.,0.,w*.076])
        influence = amount*mask[i]*smooth((w*.69-d)/(w*.48))
        if influence<1.e-6:
            continue
        selected = list(skin.data.loop_triangles[tri].vertices)
        q = np.asarray(barycentric_transform(point,*[Vector(a)for a in p[selected]],*basis))
        spread[i]=transfer(root,q@weights[selected],influence)
    a,b = np.vstack((edges,edges[:,::-1])).T
    count = np.bincount(a,minlength=len(v))[:,None]
    for _ in range(2):
        mix = np.zeros_like(spread)
        np.add.at(mix,a,spread[b])
        blend = .27*mask[:,None]
        spread = (1.-blend)*spread+blend*mix/np.maximum(count,1.)
    groups=[hair.vertex_groups.get(n) or hair.vertex_groups.new(name=n)for n in labels]
    changed = 0
    for i in touched:
        new=transfer(root,spread[i],1.)
        if abs(root-new).max()<1.e-5:
            continue
        changed+=1
        for j in np.flatnonzero(new+root):
            groups[j].add([int(i)],float(new[j]),'REPLACE')
    need(np.array_equal(vertices(hair.data.vertices),np.asarray(v*.001,'f4')), "모발 외곽의 위치 변경")
    need(changed>0,"목 가까이에 고정할 모발이 없습니다.")
    hair["NapeFit"]=changed
    hair.data.update()
    return changed
