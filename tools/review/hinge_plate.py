"""같은 인물의 두 GLB에서 팔다리를 다시 변형하고 정면 투영 밖으로 나온 뼈를 표시한다."""
import os
from pathlib import Path

import numpy as np
from PIL import Image,ImageDraw,ImageFont

from scripts.base import need, read
from scripts.appearance.glb import GLB
from scripts.appearance.motion import state
from tools.geometry.projection import raster
from . import assets

def sample(g,action,frame):
    i=next(i for i,a in enumerate(g.doc['animations']) if a['name']==action)
    first=min(g.array(x['input'])[0,0] for x in g.doc['animations'][i]['samplers'])
    last=max(g.array(x['input'])[-1,0] for x in g.doc['animations'][i]['samplers'])
    need(1<=frame<=round((float(last)-float(first))*24)+1,"비교할 프레임이 없습니다.")
    m,wt=state(g,dict(animation=i,seconds=float(first)+(frame-1)/24))
    return m,wt


def visual(g,name,frame,width,height,kind,part,before,camera):
    m,wt=sample(g,name,frame)
    obj=g.parts[part]
    origin={x['name']:i for i,x in enumerate(g.nodes)if x.get('name')}
    joints=['thigh_l','calf_l','foot_l'] if kind=='leg'else ['upperarm_l','lowerarm_l','hand_l']
    ids=[origin[k]for k in joints]
    arm=np.stack([m[i][:3,3]for i in ids])
    points,tri=g.surface(part)
    rest_center=g.matrices[ids[1]][:3,3]
    # 사지 중심선에 연결된 삼각형만 분리해 다른 쪽 다리와 몸통의 가림을 걷는다.
    skin=[g.nodes[k]['name']for k in g.doc['skins'][0]['joints']]
    powers=[]
    for p in obj:
        a,b,_=p.skin
        use=[k for k,bone in enumerate(skin) if bone in joints or bone in ['Support_'+i for i in joints]]
        powers.extend((np.isin(a,use)*b).sum(1))
    tri=tri[np.min(np.array(powers)[tri],1)>.62]
    tri=tri[np.all((np.abs(points[:,1]-rest_center[1])<(.31 if kind=='leg'else .165))[tri],1)]
    coords=np.vstack([g.sample(p,dict(zip(p.targets,wt.get(str(p.node),[]))),matrices=g.transform_for(p.node,m),normals=False)[0]for p in obj])
    scale=(height/(.333 if kind=='leg'else .228))
    if camera:
        view=camera[0]
    elif kind=='leg':view=np.array((1.,0.,0.))
    else:
        view=np.cross(arm[0]-arm[1],arm[2]-arm[1])
        need(np.linalg.norm(view)>1.e-6,'팔꿈치 방향을 구할 수 없습니다.')
        view/=np.linalg.norm(view)
        if view[0]<0:view*=-1
    if not camera:
        camera.append(view)
    across=np.cross([0,1.,0],view)
    if np.linalg.norm(across)<.1:across=np.cross([0,0.,1.],view)
    across/=np.linalg.norm(across)
    vertical=-np.cross(view,across)
    m0=np.stack((across,vertical,-view))
    def pixel(pts):
        return (pts-arm[1])@m0.T*scale+[width*.519,height*.365,0]
    xy=pixel(coords)
    depth,ix,bc=raster(xy,tri,width,height)
    mask=ix>=0
    p0=coords[tri]
    n=np.cross(p0[:,1]-p0[:,0],p0[:,2]-p0[:,0]);n/=np.maximum(np.linalg.norm(n,axis=1,keepdims=True),1e-8)
    # 격자 명암은 원래 표면 삼각형으로 계산한다.
    color=np.array([104,139,176]) if before else np.array([46,149,139])
    normal=np.zeros_like(coords)
    for axis in range(3):np.add.at(normal,tri[:,axis],n)
    normal/=np.maximum(np.linalg.norm(normal,axis=1,keepdims=True),1e-8)
    diffuse=np.clip(.83+.48*(normal@(view*.55-vertical*.64-across*.53)),.63,1.31)
    z=diffuse[tri[ix[mask]]];w=bc[mask]
    light=z[:,0]*(1.-w.sum(1))+z[:,1]*w[:,0]+z[:,2]*w[:,1]
    array=np.empty((height,width,3),dtype=np.uint8);array[:]=[237,242,247]
    array[mask]=np.clip(light[:,None]*color,0,255)
    pic=Image.fromarray(array)
    pen=ImageDraw.Draw(pic)
    line=pixel(arm)[:,:2]
    for side in range(2):
        coords=np.linspace(line[side],line[side+1],101)
        for a,b in zip(coords,coords[1:]):
            x,y=np.round((a+b)*.5).astype(int)
            if 0<=x<width and 0<=y<height:
                pen.line([tuple(a),tuple(b)],fill='#27344b'if mask[y,x]else'#de4f28',width=3)
    for x,y in line:
        pen.ellipse((x-6,y-6,x+6,y+6),fill='#fcfffc',outline='#193553',width=3)
    return pic

def face(sz,strong=True):
    return ImageFont.truetype(str(Path(os.environ["WINDIR"])/"Fonts"/
                                  (("malgunbd" if strong else "malgun")+".ttf")),sz)


def plate(old,new,part,title,out):
    """같은 클립의 좌측 팔·다리와 동일한 중립 기준만 허용한다."""
    joints=["thigh_l","calf_l","foot_l","upperarm_l","lowerarm_l","hand_l"]
    def pivots(asset):
        keys={item.get("name"):i for i,item in enumerate(asset.nodes)}
        return np.stack([asset.matrices[keys[k]][:3,3]for k in joints])
    need(old.sha!=new.sha and np.max(abs(pivots(old)-pivots(new)))<.00025,
         "같은 중립 관절을 사용하는 서로 다른 실제 GLB가 필요합니다.")
    for asset in (old,new):
        names={c["name"]for c in asset.doc["animations"]}
        need(part in asset.parts and {"SitStand","Run","Shuffle"}<=names,"대응 소체와 동작이 없습니다.")
    cells=[('SitStand',55,'일어서기','leg'),('Run',14,'달리기','leg'),('Shuffle',19,'셔플','leg'),('Run',6,'팔꿈치','arm')]
    w,h=379,399
    sheet=Image.new('RGB',(1644,1098),'#fbfcfe');brush=ImageDraw.Draw(sheet)
    brush.text((42,24),title+"   /   관절 굽힘 전후",font=face(35),fill="#17283c")
    brush.text((1601,40),"D3D     ·     24 FPS",anchor='ra',font=face(19),fill='#52667a')
    brush.text((42,83),"같은 동작과 프레임에서 왼쪽 팔다리를 비교했습니다. 주황 선은 해당 시점의 피부 윤곽 밖으로 벗어난 뼈입니다.",font=face(20,False),fill='#486074')
    for i,(action,frame,name,limb)in enumerate(cells):
        x=42+i*394
        brush.text((x,141),name+"   ·   "+str(frame)+"f",font=face(22),fill='#26384b')
        camera=[]
        for y,g,label in [(184,old,'수정 전'),(602,new,'수정 후')]:
            im=visual(g,action,frame,w,h,limb,part,g is old,camera)
            sheet.paste(im,(x,y))
            brush.rounded_rectangle((x+11,y+12,x+100,y+48),radius=8,fill='#425772'if g is old else'#09695a')
            brush.text((x+55,y+29),label,font=face(17),anchor='mm',fill='#ffffff')
    brush.text((42,1031),"모든 칸은 실제 GLB의 변형 정점에서 촬영했습니다. 의상과 반대쪽 팔다리를 제외하고 관절 중심과 뼈를 표시했습니다.",font=face(19,False),fill='#47596c')
    sheet.save(out,lossless=True)
    return dict(before=old.sha,after=new.sha,frames=[(c[0],c[1]) for c in cells])


def capture(previous,folder,current,out):
    prior,plan,_,path=assets.delivery(previous)
    need(plan["name"]==read(folder,"plan.json")["name"] and prior!=folder,
         "같은 인물의 다른 작업 ID를 지정하세요.")
    hashes=lambda d:[s["sha256"]for s in read(d,"reference_manifest.json")["sources"]]
    need(hashes(prior)==hashes(folder),"원화가 다른 작업은 비교할 수 없습니다.")
    from scripts.fullbody import body
    part=body(folder)
    return plate(GLB(path),GLB(current),part,read(folder,"source/optics.json")["title"],out)
