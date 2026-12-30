"""같은 인물의 안와, 한 장의 흰자·홍채, 눈꺼풀의 단계 표본을 미터 단위로 만든다."""
from pathlib import Path
import json

import numpy as np

from . import eyefit as o
from .projection import Depth


def inputs(previous, cfg):
    """이전 선정작에서 제작한 중립 피부와 정점색, 분할 전 정점 대응만 보존한다."""
    from scripts.appearance.glb import GLB
    from scripts.base import read,sha
    delivery=read(previous,'delivery.json')
    asset=previous/(cfg['base']+'.glb')
    assert sha(asset)==delivery['files'][asset.name]
    g=GLB(asset)
    source=(previous/delivery['exchange']).parent/'appearance/mapping.npz'
    info={}
    for tag in ('body','ink'):
        name=cfg[tag]
        point,tri=g.surface(name)
        with np.load(source)as z:idx=z[name+'__vertex']
        ids,first=np.unique(idx,return_index=True)
        assert np.array_equal(ids,np.arange(len(first)))
        x=point[first]*1.e3
        x[:,1]-=cfg['z']
        info[tag+'_faces']=idx[tri].astype('i4')
        info[tag+'_points']=x.astype('f4')
        if tag=='body':
            col=np.concatenate([g.array(t.primitive['attributes']['COLOR_0'])[:,:3]for t in g.parts[name]])
            normal=np.concatenate([g.sample(t)[1]for t in g.parts[name]])
            info['normal']=normal[first].astype('f4')
            info['colors']=col[first].astype('f4')
    return info


def derive(data,cfg,log=print):
    result={}
    for tag in ('body','ink'):
        x=data[tag+'_points'].astype(float)
        tri=data[tag+'_faces']
        ids,points=o.recess_mesh(x,tri,cfg,ink=tag=='ink')
        result[tag+'_ids']=ids.astype('i4')
        result[tag+'_offset']=((points-x[ids])[:,[0,2,1]]*[1.,-1.,1.]/1.e3).astype('f4')
        result[tag+'_expected']=len(x)
        log(tag,len(ids),'위상 유지',len(x))
        if tag=='body':
            guide=o.field(cfg,x,tri,data['colors'],data['normal'])
            moved=x.copy()
            moved[ids]=points
            active=moved[tri]
            area=np.linalg.norm(np.cross(active[:,1]-active[:,0],active[:,2]-active[:,0]),axis=1)
            assert area.min()>0
            hit=tri[((moved[:,2]>0.)&(np.abs(moved[:,1])<65))[tri].all(1)]
            verts=moved.copy()
            verts[:,:2]=(verts[:,:2]+[121.,65.])*5.
            verts[:,2]*=-1
            # 가동하는 안와 바깥쪽에서 속눈썹을 받쳐 주는 실제 표면
            base=Depth(verts,hit,1210,650,blur_px=.65)
    for s,k in ((1,'L'),(-1,'R')):
        globe,colors=o.globe_arrays(cfg,s)
        result['pigment_'+k]=colors.astype('f4')
        def patch(part,mode,state,tag):
            pts,quads,col,norm=state
            d=pts-o.center(cfg,s)
            gap=np.linalg.norm(d,axis=1)-cfg['r']
            if gap.min()<.01:
                raise ValueError((part,mode,gap.min(),pts[gap.argmin()]))
            xyz=o.blender(pts,cfg)
            root=part+k
            if mode=='base':
                result[root+'_faces']=quads.astype('i4')
                result[root+'_normal']=(norm[:,[0,2,1]]*[1.,-1.,1.]).astype('f4')
                result[root+'_color']=np.clip(col,0,1).astype('f4')
            result[root+'_'+mode]=xyz.astype('f4')
        for mode,blink,follow in [('base',0.,0.),('quarter',.25,0.),('half',.5,0.),
                                   ('last',.75,0.),('closed',1.,0.),('up',0.,1.),('down',0.,-1.)]:
            band=o.lids(cfg,s,guide,blink,follow)
            v,t=band[:2]
            # 눈꼬리와 볼이 만나는 외측을 새 안와 경계 뒤에 맞추고 바로 안쪽 두 행으로 완화한다.
            end=v[-160:]
            fit=-base((end[:,0]+121.)*5,(end[:,1]+65.)*5)
            shift=np.clip(end[:,2]-fit+1.65,0.,12.)
            v[-480:,2]-=(np.array([.08,.38,1.])[:,None]*shift).ravel()
            patch('rim',mode,band,k)
            r=np.vstack([t[:,[0,1,2]],t[:,[0,2,3]]])
            pts=v.copy()
            pts[:,:2]=(pts[:,:2]+[121.,65.])*8.
            pts[:,2]*=-1
            surface=Depth(pts,r,1936,1040,blur_px=.38)
            def frontage(x,y):
                h=-surface((x+121.)*8,(y+65.)*8)
                floor=-base((x+121.)*5,(y+65.)*5)
                return np.maximum(h,floor),None,None
            patch('lash',mode,o.strokes(cfg,s,frontage,blink,follow),k)
            if cfg.get('fold'):
                patch('fold',mode,o.strokes(cfg,s,frontage,blink,follow,True),k)
        lo=100.
        for mode,second in [('base','quarter'),('quarter','half'),('half','last'),('last','closed'),('base','up'),('base','down')]:
            for tag in (['rim','lash','fold']if cfg.get('fold')else ['rim','lash']):
                part=tag+k+'_'
                a=result[part+mode].astype(float)
                b=result[part+second].astype(float)
                c=[s*cfg['c'][0],-cfg['c'][1],cfg['z']]
                d=np.linalg.norm((a+b)*500.-c,axis=1)-cfg['r']
                lo=min(lo,d.min())
        log(k,'보간 중간점 최소 여유 mm',round(float(lo),3))
        if lo<.04:raise ValueError("중간 감기에서 안구 여유 부족")
    return result


def assemble(job,previous=None):
    job=Path(job)
    cfg=json.loads((job/'source/optics.json').read_text(encoding='utf8'))
    source=job/'reference/eye_fields.npz'
    if not source.exists():
        if previous is None:raise FileNotFoundError("기초 피부 시료 없음")
        source.parent.mkdir(exist_ok=True)
        np.savez_compressed(source,**inputs(Path(previous),cfg))
    with np.load(source)as z:
        out=derive(dict(z),cfg)
    np.savez_compressed(job/'source/eyelids.npz',**out)
