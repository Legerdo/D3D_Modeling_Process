"""인계 GLB의 같은 삼각형과 시점에서 정점색·조명 법선·16비트 표면 깊이를 만든다."""
import base64
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image

from scripts.appearance import motion
from scripts.base import need,read,sha
from tools.geometry.projection import raster
from .face_sweep import settings


def encode(data):
    stream=io.BytesIO()
    Image.fromarray(data).save(stream,format="PNG")
    return base64.b64encode(stream.getvalue()).decode("ascii")


def sample(g,names,state):
    mats,values=state
    points=[];normals=[];colors=[];faces=[];count=0
    for name in sorted(names):
        parts=g.parts[name]
        for item in parts:
            attrs=item.primitive['attributes']
            need('COLOR_0' in attrs and item.normals is not None,"표면 지도의 정점색·법선 누락 "+name)
            keys=dict(zip(item.targets,values.get(str(item.node),item.weights),strict=True))
            p,n=g.sample(item,keys,matrices=g.transform_for(item.node,mats))
            points.append(p)
            normals.append(n)
            colors.append(g.array(attrs['COLOR_0'])[:,:3])
            faces.append(item.triangles.astype(np.int64)+count)
            count+=len(p)
    return tuple(np.vstack(a) for a in (points,normals,colors,faces))


def fields(surface,center,yaw,span,n):
    """화면 좌표의 원점은 좌상단, 화면을 향하는 방향이 양의 깊이다."""
    xyz,norm,rgb,faces=surface
    need(span>0 and n>=16 and np.isfinite(xyz).all(),"빈 표면 또는 잘못된 시야")
    c=np.cos(np.deg2rad(yaw));s=np.sin(np.deg2rad(yaw))
    axes=np.array([[c,0.,-s],[0.,1.,0.],[s,0.,c]])
    local=(xyz-center)@axes.T
    project=local*np.array((n/span,-n/span,-1000.))+np.array((n/2.,n/2.,0.))
    z,indices,uv=raster(project,faces,n,n,cull=1)
    keep=indices>=0
    need(keep.any(),"표면 지도에서 대상이 보이지 않습니다.")
    weights=uv[keep]
    weights=np.column_stack((1.-weights.sum(1),weights))
    tri=faces[indices[keep]]
    def mix(layer):
        return np.einsum("ni,nij->nj",weights,layer[tri])
    light=mix(norm)@axes.T
    light/=np.maximum(np.linalg.norm(light,axis=1)[:,None],1.e-9)
    # 표면색과 법선 차이를 보는 화면이다. 렌더러의 조명 결과와 구분한다.
    color=np.clip(mix(rgb),0.,1.)
    color=np.where(color<.0031308,color*12.92,1.055*color**(1/2.4)-.055)
    zero=np.zeros((n,n,4),np.uint8)
    def rgba(data):
        out=zero.copy()
        out[keep]=np.column_stack((np.rint(np.clip(data,0.,1.)*255),np.full(len(data),255))).astype(np.uint8)
        return out
    values=-z[keep].astype(float)
    scale=max(.01,np.ceil(np.max(abs(values))/32766.*100.)/100.)
    original=np.zeros((n,n),np.uint16)
    original[keep]=np.rint(values/scale).astype(np.int32)+32768
    error=float(np.max(np.abs((original[keep].astype(np.int32)-32768)*scale-values)))
    need(error<=scale*.501,"표면 깊이 범위 확인")
    return rgba(color),rgba(.5+.5*light),original,scale,error


def store(surface,center,yaw,span,size):
    color,normal,depth,res,error=fields(surface,center,yaw,span,size)
    png=encode(depth)
    with Image.open(io.BytesIO(base64.b64decode(png)))as check:
        need(np.array_equal(np.asarray(check),depth),"깊이 PNG 재열기 오류")
    return dict(colors=encode(color),normal=encode(normal),z16=png,size=size,pitch=res,
                values=base64.b64encode(depth.astype('<u2').tobytes()).decode('ascii'),
                pixels=int(np.count_nonzero(depth)),max_mm=error,view=list(map(float,center)),
                span_m=span,yaw=yaw)


def create(folder,g,report,target,size=640):
    need(g.sha==report["asset"] and report["conform"],"표면 지도와 인계 동작 불일치")
    plan=read(folder,"plan.json")
    cfg=read(folder,'appearance.json')
    role=plan["integration"]
    torso=role["body_skin"]
    labels=read(folder,'source/optics.json')
    eyes=report['body_check']['orbit']['worst']
    actions={clip['name']:i for i,clip in enumerate(g.doc['animations'])}
    hello=labels['clip']
    poses=settings(g,plan)[0]
    top=set(labels["faceparts"])-{role['ink']}
    need(role["face_skin"] in top,"얼굴 피부가 표면 지도에 없습니다.")
    both=top|{torso}
    plates=[]
    def add(name,note,parts,pose,center,yaw,span):
        chart=store(sample(g,parts,pose),center,yaw,span,size)
        chart.update(title=name,description=note)
        plates.append(chart)
    x,y,z=cfg['face']['center_m']
    mid=np.array([x,z,-y]);span=cfg['face']['span_m']
    add("안와와 볼","가장 가까운 사선에서 머리카락과 역면 외곽을 걷고 봅니다.",both,
        motion.state(g,poses['neutral']),mid,eyes['deg'],span)
    add("입과 목","입을 벌린 상태에서 턱 아래부터 목과 어깨가 만나는 곳까지 봅니다.",both,
        motion.state(g,poses["open"]),mid-[0,.255*span,0],-45,span*1.2)
    names={b['name']:i for i,b in enumerate(g.nodes) if b.get('name')}
    def snapshot(label,frame):
        return motion.state(g,dict(animation=actions[label],seconds=report["movements"][label]["frames"][frame-1]["seconds"]))
    h=report['movements'][hello]['performance']['hops'][0]['peak']
    up=snapshot(hello,h)
    anchor=up[0][names['neck_01']][:3,3]
    add("도약과 어깨",f"인사 {h}f의 어깨 위와 겨드랑이 안쪽입니다. 두 팔을 올린 실제 자세입니다.",both,
        up,anchor+[0.,span*.135,0.],-24,span*2.11)
    stretch=report['movements']['Yoga']['performance']['stretch']['side_l']['frame']
    side=snapshot("Yoga",stretch)
    trunk=(side[0][names['pelvis']][:3,3]+side[0][names['spine_03']][:3,3])*.5
    add("옆구리와 골반",f"요가 {stretch}f의 몸통과 골반을 봅니다. 착장 안의 몸을 유지했습니다.",{torso},
        side,trunk,34,span*2.12)
    payload=dict(asset=g.sha,title=labels['title'],sheets=plates)
    html=Path(__file__).with_suffix(".html").read_text("utf8")
    target.write_text(html.replace("%%FIELDS%%",json.dumps(payload,ensure_ascii=False,separators=(',',':')).replace("<","\\u003c")),encoding="utf8")
    return dict(asset=g.sha,sha=sha(target),cameras=[{k:v for k,v in r.items()if k not in ("colors","normal","z16","values")}for r in plates])
