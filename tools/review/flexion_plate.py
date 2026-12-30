"""같은 교환본과 같은 자세에서 보정만 꺼서 얻은 무릎 절단면을 나란히 표시한다."""
import numpy as np
from PIL import Image, ImageDraw
from scripts.base import need
from scripts.appearance.glb import GLB
from .hinge_plate import face, sample


def section(points,faces):
    """앞의 두 성분을 단면 좌표로 쓰며 원래 정점이 평면 위에 있으면 양의 쪽에 둔다."""
    tri=points[faces]
    cut=tri[:,:,2]<0.
    tri=tri[cut.any(1)&~cut.all(1)]
    other=np.roll(tri,1,axis=1)
    use=(tri[:,:,2]<0.)!=(other[:,:,2]<0.)
    a,b=tri[use],other[use]
    t=a[:,2]/(a[:,2]-b[:,2])
    return (a[:,:2]+t[:,None]*(b[:,:2]-a[:,:2])).reshape(-1,2,2)


def intersections(lines):
    """한 단면에서 두 선분의 내부가 만날 때만 표식으로 남긴다."""
    def area(u,v):
        return u[...,0]*v[...,1]-u[...,1]*v[...,0]
    begin,end=lines.transpose(1,0,2)
    u=end-begin
    i,j=np.triu_indices(len(lines),1)
    s=area(u[i],u[j])
    valid=np.abs(s)>1.e-13
    s,i,j=s[valid],i[valid],j[valid]
    diff=begin[j]-begin[i]
    p=area(diff,u[j])/s
    q=area(diff,u[i])/s
    hit=(p>1.e-6)&(q>1.e-6)&(p<1.-1.e-6)&(q<1.-1.e-6)
    return begin[i[hit]]+u[i[hit]]*p[hit,None]


def _unit(v):
    size=np.linalg.norm(v)
    need(size>1.e-6,"굽힘을 볼 수 있는 다리 평면이 필요합니다.")
    return v/size


def compare(asset,part,action,frame):
    m,values=sample(asset,action,frame)
    origin={x.get("name"):i for i,x in enumerate(asset.nodes)}
    ids=[origin[k+"_r"] for k in ("thigh","calf","foot")]
    hip,joint,foot=(m[i][:3,3] for i in ids)
    rest,faces=asset.surface(part)
    knee=asset.matrices[ids[1]][:3,3]
    size=min(np.linalg.norm(hip-joint),np.linalg.norm(foot-joint))
    center=rest[faces].mean(1)
    region=(center[:,0]*knee[0]>0.)&(np.linalg.norm(center-knee,axis=1)<.82*size)
    up,down=_unit(hip-joint),_unit(foot-joint)
    rear,vertical=_unit(up+down),_unit(down-up)
    basis=np.column_stack((rear,vertical,np.cross(rear,vertical)))
    axes=(np.stack((up,down))@basis)[:,:2]
    def pose(enabled):
        sets=[]
        changed=False
        for p in asset.parts[part]:
            channels=dict(zip(p.targets,values.get(str(p.node),[]),strict=True))
            for k in channels:
                if k.startswith("KneeFold_r_") and channels[k]>1.e-6:
                    changed=True
                    if not enabled:
                        channels[k]=0.
            local=asset.transform_for(p.node,m)
            sets.append(asset.sample(p,channels,matrices=local,normals=False)[0])
        need(changed,action+"에 무릎 보정이 재생되지 않습니다.")
        cut=section((np.vstack(sets)-joint)@basis,faces[region])
        need(len(cut)>4,"실제 단면이 비어 있습니다.")
        return cut,intersections(cut)
    return size,axes,pose(False),pose(True)


def plate(path,part,title,out):
    asset=GLB(path)
    sheet=Image.new("RGB",(1800,1090),"#f7f9fc")
    draw=ImageDraw.Draw(sheet)
    draw.text((50,28),title+"    /    무릎 뒤쪽의 접힘",font=face(38),fill="#172b43")
    draw.text((1748,46),"D3D    ·    GLB    /    24 FPS",font=face(20),anchor="ra",fill="#516580")
    draw.text((52,93),"오른쪽 무릎의 실제 단면입니다. 뼈의 각도와 시점을 고정하고 굽힘 보정만 껐다 켰습니다.",font=face(22,False),fill="#425978")
    samples=[("Run",5,"달리기"),("SitStand",57,"일어서기"),("Shuffle",7,"셔플"),("Yoga",785,"한 발 균형")]
    report=[]
    colors=["#45698f","#087e75"]
    for column,(action,frame,name) in enumerate(samples):
        x=50+column*430
        draw.text((x,153),name+f"    {frame} f",font=face(24),fill="#1c344e")
        length,axes,raw,fixed=compare(asset,part,action,frame)
        report.append(dict(action=action,frame=frame,before=len(raw[1]),after=len(fixed[1])))
        for row,(lines,cross) in enumerate([raw,fixed]):
            y=203+row*392
            # 두 패널의 축척, 카메라, 단면의 위치를 공유한다.
            scale=418/(.72*length)
            hinge=np.array([128.,192.])
            img=Image.new("RGB",(418*3,378*3),"#eaf0f6" if not row else "#e5f3f0")
            ink=ImageDraw.Draw(img)
            def pixel(pos):
                return tuple((3*(hinge+np.asarray(pos)*scale)).round().astype(int))
            def disk(point,r,tint):
                a,b=point
                ink.ellipse((a-r,b-r,a+r,b+r),fill=tint)
            for arm in axes:
                ink.line([pixel([0.,0.]),pixel(arm*length)],fill="#a9b7c4",width=13)
            disk(pixel([0.,0.]),22,"#8999ad")
            for start,end in lines:
                ink.line([pixel(start),pixel(end)],fill=colors[row],width=11)
                disk(pixel(end),5,colors[row])
            for p in cross:
                disk(pixel(p),29,"#ffffff")
                disk(pixel(p),19,"#dc463a")
            # 20 mm 눈금을 두 줄 모두 같은 배율로 표시한다.
            ink.line([(60,1065),(60+int(scale*.06),1065)],fill="#667c92",width=5)
            sheet.paste(img.resize((418,378),Image.Resampling.LANCZOS),(x,y))
            draw.text((x+18,y+14),("보정 끔","보정 켬")[row],font=face(19),fill=colors[row])
            draw.text((x+18,y+325),"20 mm",font=face(14),fill="#536981")
    draw.ellipse((55,1010,71,1026),fill="#dc463a")
    draw.text((87,1002),"단면 안에서 두 선이 서로 통과한 곳",font=face(20),fill="#43536b")
    draw.text((534,1002),"회색 선은 뼈 방향이며, 오른쪽이 무릎 뒤입니다. 모든 프레임의 입체 교차 결과는 검토 기록에 있습니다.",font=face(20,False),fill="#43536b")
    sheet.save(out,lossless=True)
    return dict(asset=asset.sha,side="r",frames=report)
