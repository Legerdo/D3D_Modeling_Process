"""편집 원본 두 개로부터 전신 리그 하나와 목 경계가 고정된 파생 피부를 만든다."""
from pathlib import Path

import bpy
from mathutils import Vector
import numpy as np

from scripts.base import read,sha,safe,need
from . import neck, ocular_uv


def vertices(rows):
    a=np.empty((len(rows),3),"f4")
    rows.foreach_get("co",a.ravel())
    return a


def _field(data, prop, dim=3):
    value=np.empty((len(data),dim),"f4")
    data.foreach_get(prop,value.ravel())
    return value


def _sources(path, cfg):
    for key,expected in cfg["inputs"].items():
        source=safe(path,"reference/"+key,file=True)
        need(sha(source)==expected,"파생 입력 지문 변경 "+key)
        yield source


def derive(folder):
    """후보 등록 전 배경 Blender에서 한 번만 호출한다."""
    cfg=read(folder,"source/junction.json")
    data={}
    for path in _sources(folder,cfg):
        bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False,use_scripts=False)
        for part in cfg['parts'].values():
            if part in bpy.context.scene.objects:
                obj=bpy.context.scene.objects[part]
                mesh=obj.data
                xyz=vertices(mesh.shape_keys.key_blocks[0].data if mesh.shape_keys else mesh.vertices)
                need(np.allclose(obj.matrix_world,np.eye(4),atol=1.e-7),part+"에 오브젝트 변환을 먼저 적용하세요.")
                data[part]=(xyz.astype(float),[list(p.vertices)for p in mesh.polygons])
    parts=cfg['parts']
    args=[v for role in ('trunk','crown','ink') for v in data[parts[role]]]
    result=neck.build(*args,cfg)
    result["source_hash"]=np.array(sha(folder/'source/junction.json'))
    with (folder/'source/junction.npz').open("xb")as stream:
        np.savez_compressed(stream,**result)
    return result


def import_parts(path,names,armature=None):
    """등록된 공급 파일에서 작업용 메시를 로컬 사본으로 꺼낸다."""
    names=list(names)
    if armature:names.append(armature)
    before={o.as_pointer() for o in bpy.data.objects}
    prior={a.as_pointer() for a in bpy.data.actions}
    with bpy.data.libraries.load(str(path),link=False)as (src,out):
        need(set(names)<=set(src.objects),"공급 파일에 선언한 부품이 없습니다. "+str(set(names)-set(src.objects)))
        out.objects=names.copy()
    items=dict(zip(names,out.objects,strict=True))
    for name,ob in items.items():
        ob.animation_data_clear()
        if ob.type=='MESH':
            need(np.allclose(ob.matrix_world,np.eye(4),atol=1e-6),name+'에 로컬 변환 잔류')
            sg=ob.data.shape_keys
            if sg:
                sg.animation_data_clear()
                for target in sg.key_blocks:
                    target.value=0.
            # 기저면을 보존하고 과거 작업의 관찰용 마스크·이름과 부모 관계만 분리한다.
            ob.parent=None
            ob.matrix_parent_inverse.identity()
            for mod in list(ob.modifiers):
                need(mod.type in ('MASK','ARMATURE'),"미적용 장면 모디파이어 "+name)
                ob.modifiers.remove(mod)
            for attr in ['d3d_part','d3d_group','role']:
                if attr in ob: del ob[attr]
        elif ob.type!='ARMATURE':
            raise ValueError("연결할 수 없는 부품 "+name)
    # 메시에 딸려온 간접 리그의 액션도 glTF의 전체 액션 목록에 잡힌다.
    # 방금 읽은 의존 객체만 다룬다. 기존 장면, 다른 편집본과 링크 원본은 보존한다.
    keep=set(items.values())
    for dep in list(bpy.data.objects):
        if dep not in keep and dep.as_pointer() not in before and dep.type=='ARMATURE' and not dep.users:
            bpy.data.objects.remove(dep)
    for clip in list(bpy.data.actions):
        if clip.as_pointer() not in prior and not clip.users:
            bpy.data.actions.remove(clip)
    return items


def use_skeleton(ctx,rig,pivots):
    from scripts.blender.assembly import collection
    need(ctx.rig is None and rig.type=='ARMATURE',"리그 중복")
    ctx.rig=rig
    collection('Rig').objects.link(rig)
    rig.name=ctx.plan['name']
    rig.show_in_front=False
    rig.data.pose_position='POSE'
    bpy.context.view_layer.objects.active=rig
    rig.select_set(True)
    for b in rig.pose.bones:b.matrix_basis.identity()
    bpy.ops.object.mode_set(mode='EDIT')
    try:
        for name,point in pivots.items():
            bn=rig.data.edit_bones[name]
            delta=Vector(point)-bn.head
            bn.head+=delta
            bn.tail+=delta
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')
    rig.select_set(False)
    rig.update_tag();bpy.context.view_layer.update()


def link(ctx,key,obj,*,bone=None):
    need(obj.name==key or bpy.data.objects.get(key) is None,"이름이 겹치는 메시 "+key)
    bpy.context.scene.collection.objects.link(obj)
    ctx.add(key,obj)
    if bone is not None:
        obj.vertex_groups.clear()
        ctx.bind(key,bone)
    else:
        obj.parent=ctx.rig
        mod=obj.modifiers.new('Skin','ARMATURE')
        mod.object=ctx.rig
        mod.use_bone_envelopes=False
    # GLB의 선형 스키닝과 편집 화면을 일치시킨다. 큰 회전의 부피는 보정 키로 복구한다.
    for mod in obj.modifiers:
        if mod.type=="ARMATURE":mod.use_deform_preserve_volume=False
    # 본 변환은 하나의 아마추어 모디파이어를 통해서만 평가한다.
    obj.parent=None
    obj.matrix_parent_inverse.identity()
    return obj


def _copy_weights(src,ob,used):
    for group in src.vertex_groups:
        ob.vertex_groups.new(name=group.name)
    bins={}
    for i,raw in enumerate(used):
        for slot in src.data.vertices[int(raw)].groups:
            if slot.weight>0:
                bins.setdefault((slot.group,slot.weight),[]).append(i)
    for (gid,w),indices in bins.items():
        ob.vertex_groups[gid].add(indices,w,'REPLACE')


def _keys(obj, arrays):
    for key,v in arrays.items():
        row=obj.shape_key_add(name=key,from_mix=False)
        row.data.foreach_set('co',np.ascontiguousarray(v,dtype='f4').ravel())
        row.value=0.


def split_off(obj, divided, heights, fixed=()):
    """구두 전용 키와 몸 전용 키는 합치면 원래 복원 자세다."""
    keys=obj.data.shape_keys.key_blocks
    ref=vertices(keys[0].data)
    old=vertices(keys[divided].data)
    a,b=neck.protect_split(ref,old,*heights,fixed)
    need(np.max(abs((a-ref)+(b-ref)-(old-ref)))<1e-6,"분리 영역 밖으로 복원 변위가 넘어갑니다.")
    keys[divided].data.foreach_set("co",a.astype('f4').ravel())
    _keys(obj,{'RestoreFeet':b})
    obj.data.update()
    obj.update_tag()


def _replace(src, xyz, label, data):
    name=src.name
    ids=data[label+'_used']
    counts=data[label+'_counts']
    corners=data[label+'_corners']
    polys=np.split(corners,counts.cumsum()[:-1])
    # GLB를 Blender에 다시 가져오면 동작용 노드와 스킨 메시가 나뉜다.
    # 두 경우 모두 원 부품을 찾게 메시 데이터에도 같은 ID를 둔다.
    if src.data.name==name:src.data.name='InputMesh_'+name
    need(name not in bpy.data.meshes,"교환용 메시 이름 중복 "+name)
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata(xyz.tolist(),[],[p.tolist()for p in polys])
    mesh.update()
    need(not mesh.validate(verbose=False),"새 면의 중복·면적·연결 오류 "+name)
    mesh.polygons.foreach_set("use_smooth",np.ones(len(mesh.polygons),bool))
    mesh.materials.append(src.data.materials[0])
    src.name='Input_'+name
    obj=bpy.data.objects.new(name,mesh)
    for prop in src.keys():
        if prop not in ('base_id','base_sha256','d3d_shape','d3d_fitted'):
            obj[prop]=src[prop]
    obj["원형 정점 수"]=len(src.data.vertices)
    obj["유지한 원래 정점 수"]=len(ids)
    return obj


def _pigment(mesh,name,data,domain):
    layer=mesh.color_attributes.new(name,'BYTE_COLOR',domain)
    layer.data.foreach_set("color_srgb",np.ascontiguousarray(data,'f4').ravel())
    mesh.color_attributes.active_color=layer
    mesh.color_attributes.render_color_index=mesh.color_attributes.find(name)


def set_uv(mesh,data):
    need(np.isfinite(data).all() and data.shape==(len(mesh.loops),2),"UV 코너 개수 또는 좌표 오류")
    layer=mesh.uv_layers.new(name='UVMap')
    layer.data.foreach_set("uv",np.ascontiguousarray(data,'f4').ravel())


def _fade(x):
    a=np.clip(x,0.,1.)
    return a*a*(3.-2.*a)


def _throat_color(config, coords, colors):
    if 'tone' not in config:return colors
    spec=config['tone']
    lo,hi=spec['range_z_m']
    distance=np.linalg.norm(coords[:,:2],axis=1)
    power=_fade((coords[:,2]-lo)/(hi-lo))*_fade((spec['extent_m']-distance)/spec['edge_m'])
    tint=np.array([*spec['rgb'],1.])
    return colors+(tint-colors)*(power*spec['amount'])[:,None]


def trunk(ctx,source,data,config):
    name=config['parts']['trunk'];original=source.data
    ids=data['trunk_used']; part=data['trunk_face_ids']
    v=vertices(original.vertices)[ids]
    obj=_replace(source,v,'trunk',data)
    _copy_weights(source,obj,ids)
    for group in list(obj.vertex_groups):
        if group.name not in ctx.rig.data.bones:obj.vertex_groups.remove(group)
    mesh=obj.data
    lay=original.color_attributes.active_color
    refs=np.concatenate([np.array(original.polygons[int(fid)].loop_indices)for fid in part])
    c=_field(lay.data,'color_srgb',4)[refs if lay.domain=='CORNER' else ids]
    if 'tone' in config:
        q=v[np.asarray(data['trunk_corners'])] if lay.domain=='CORNER' else v
        c=_throat_color(config,q,c)
        for mat in mesh.materials:
            shader=next(n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
            shader.inputs['Roughness'].default_value=config['tone']['roughness']
            shader.inputs['Specular IOR Level'].default_value=config['tone']['specular']
    _pigment(mesh,lay.name,c,lay.domain)
    set_uv(mesh,_field(original.uv_layers.active.data,'uv',2)[refs])
    normals=_field(original.corner_normals,'vector')[refs]
    mesh.normals_split_custom_set(normals.tolist())
    mesh.update()
    _keys(obj,{block.name:vertices(block.data)[ids] for block in original.shape_keys.key_blocks
               if block.name in ('Basis','Bare')})
    split_off(obj,"Bare",config['bare_z_m'],data['body_seam'])
    return link(ctx,name,obj)


def _boundary_data(obj,indices):
    mesh=obj.data
    labels=[g.name for g in obj.vertex_groups]
    weights=np.zeros((len(indices),len(labels)))
    for i,idx in enumerate(indices):
        for w in mesh.vertices[int(idx)].groups:weights[i,w.group]=w.weight
    seq=np.zeros(len(mesh.loops),'i4')
    mesh.loops.foreach_get('vertex_index',seq)
    src=mesh.color_attributes.active_color
    col=_field(src.data,'color_srgb',4)
    normals=_field(mesh.corner_normals,'vector')
    pigments=np.array([col[seq==idx].mean(0)if src.domain=='CORNER' else col[idx]for idx in indices])
    n=np.array([normals[seq==idx].mean(0)for idx in indices])
    return weights,labels,pigments,n


def _head_skin(ctx,obj,src,torso,data,original_count):
    mesh=obj.data
    ring=data['body_seam']
    rows=data['joins']
    count=len(rows)
    weights,labels,c,n=_boundary_data(torso,ring)
    head=ctx.plan['gaze']['head']
    profile=neck.strip_weights(weights,labels.index(head),count)
    for label in labels:
        if label in ctx.rig.data.bones and (label==head or profile[:,labels.index(label)].max()>0):
            vg=obj.vertex_groups.new(name=label)
            if label==head:vg.add(list(range(original_count)),1.,'REPLACE')
            for idx,w in enumerate(profile[:,labels.index(label)]):
                if w>0:vg.add([idx+original_count],float(w),'REPLACE')
    layer=src.data.color_attributes.active_color
    need(layer.domain=='POINT','머리 색은 정점 표본을 지정하세요.')
    tone=_field(layer.data,'color_srgb',4)[data["crown_used"]]
    top=tone[data["border"]].mean(0)
    t=np.linspace(0.,1.,count+1)[:-1,None,None]
    t=_fade(t)
    band=(1-t)*c[None,:,:]+t*top
    _pigment(mesh,layer.name,np.vstack([tone,band.reshape(-1,4)]),'POINT')
    # 중립 기존 코너의 조명 방향을 보존한다. 절단부는 새 접선 방향으로 잇는다.
    mesh.update()
    normals=_field(mesh.vertices,"normal")
    old=src.data
    idx=np.empty(len(old.loops),'i4')
    old.loops.foreach_get('vertex_index',idx)
    N=np.zeros((len(old.vertices),3))
    np.add.at(N,idx,_field(old.corner_normals,"vector"))
    N/=np.maximum(np.linalg.norm(N,axis=1,keepdims=True),1.e-9)
    keep=(np.linalg.norm(data['crown_move'],axis=1)<1e-9)
    normals[:original_count][keep]=N[data['crown_used'][keep]]
    # 각 줄의 삼각 분할에 따라 생기는 잔선을 둘레 방향과 길이 방향으로 완화한다.
    strip=normals[rows].copy()
    strip[0]=n
    for _ in range(3):
        a=strip.copy()
        a[1:-1]=.25*(strip[2:]+2*strip[1:-1]+strip[:-2])
        strip[1:]=.50*a[1:]+.25*(np.roll(a[1:],1,1)+np.roll(a[1:],-1,1))
    normals[rows]=strip
    normals[rows[0]]=n
    normals/=np.maximum(np.linalg.norm(normals,axis=1,keepdims=True),1.e-9)
    mesh.normals_split_custom_set_from_vertices(normals.tolist())
    mesh.update()


def graft(ctx,src,name,body,cfg,data):
    label="crown" if name==cfg['parts']['crown'] else 'ink'
    ids=data[label+'_used']; delta=data[label+'_move']+data['offset']
    join=data['extension'] if label=='crown' else np.empty((0,3))
    keys={b.name:np.vstack([vertices(b.data)[ids]+delta,join]) for b in src.data.shape_keys.key_blocks}
    obj=_replace(src,next(iter(keys.values())),label,data)
    if label=='ink' and 'tuck' in cfg:
        origin=np.asarray(cfg['tuck']['center'])
        local=next(iter(keys.values()))-data['offset']
        scale=_fade((local[:,1]-cfg['tuck']['y'])/.035)*_fade((cfg['tuck']['z']-local[:,2])/.031)
        diff=(origin-local)*scale[:,None]*cfg['tuck']['strength']
        for key in keys:keys[key][:len(diff)]+=diff
        obj.data.vertices.foreach_set('co',np.ascontiguousarray(next(iter(keys.values())),dtype='f4').ravel())
        obj.data.update()
    _keys(obj,keys)
    if label=='crown':
        _head_skin(ctx,obj,src,body,data,len(ids))
        return link(ctx,name,obj)
    lay=src.data.color_attributes.active_color
    _pigment(obj.data,lay.name,_field(lay.data,'color_srgb',4)[ids],'POINT')
    return link(ctx,name,obj,bone=ctx.plan['gaze']['head'])


def shift(obj,offset):
    for points in [obj.data.vertices,*([b.data for b in obj.data.shape_keys.key_blocks]if obj.data.shape_keys else [])]:
        q=vertices(points)+offset
        points.foreach_set('co',np.ascontiguousarray(q,'f4').ravel())
    obj.data.update();obj.update_tag()


def unwrap(objects,spheres):
    """구면은 두 원판, 나머지 곡면은 각도에 따른 섬으로 펼친다."""
    for ob in list(bpy.context.selected_objects):ob.select_set(False)
    for obj in objects:
        mesh=obj.data
        if mesh.uv_layers.active:continue
        if obj.name in spheres:
            faces=np.asarray([list(p.vertices)for p in mesh.polygons],int)
            set_uv(mesh,ocular_uv.globe(vertices(mesh.vertices),faces,spheres[obj.name]).reshape(-1,2))
            continue
        bpy.context.view_layer.objects.active=obj
        obj.select_set(True)
        bpy.ops.object.mode_set(mode="EDIT")
        try:
            bpy.ops.mesh.select_all(action="SELECT")
            bpy.ops.uv.smart_project(angle_limit=np.deg2rad(69.),island_margin=.0025,correct_aspect=True,scale_to_bounds=True)
        finally:
            bpy.ops.object.mode_set(mode='OBJECT')
        obj.select_set(False)
        need(mesh.uv_layers.active is not None,"UV 생성 실패 "+obj.name)
        uv=_field(mesh.uv_layers.active.data,'uv',2)
        need(np.isfinite(uv).all() and np.ptp(uv,axis=0).min()>1.e-5,'빈 UV '+obj.name)


def load_head(ctx,folder):
    cfg=read(folder,'source/junction.json')
    paths={p.name:p for p in _sources(folder,cfg)}
    setup=ctx.plan['integration']
    cfg.update(setup.get("finish",{}))
    all_body=[row['id'] for stage in ctx.plan['stages'] for row in stage['parts'] if row['id'] not in cfg['top_set']]
    # 한 블렌더 실행에서만 재사용하는 로컬 원형들이다. 아직 차례가 오지 않은 부품은 장면에 넣지 않는다.
    origin=import_parts(paths[setup['body_input']],all_body,setup['rig_source'])
    source=import_parts(paths[setup['face_input']],cfg['top_set'])
    use_skeleton(ctx,origin.pop(setup['rig_source']),cfg['eye_pivots'])
    ctx.waiting_parts=origin
    with np.load(folder/'source/junction.npz',allow_pickle=False)as data:
        need(str(data['source_hash'])==sha(folder/'source/junction.json'),"목 파생 좌표 변경")
        obj=trunk(ctx,origin.pop(cfg['parts']['trunk']),data,cfg)
        footwear(obj,setup['footwear'])
        for nm in cfg['top_set']:
            v=source[nm]
            if nm in (cfg['parts']['crown'],cfg['parts']['ink']):
                graft(ctx,v,nm,obj,cfg,data)
            else:
                shift(v,data['offset'])
                pivot={e['part']:e['bone'] for e in ctx.plan['gaze']['eyes'].values()}
                link(ctx,nm,v,bone=pivot.get(nm,ctx.plan['gaze']['head']))
        unwrap([ctx.objects[n]for n in cfg['top_set']],cfg['iris_uv'])
        for key,orig in cfg['landmarks'].items():
            idx=int(data['crown_mapping'][orig])
            need(idx>=0,"기준점 삭제 "+key)
            ctx.pin(key,cfg['parts']['crown'],idx)
    return cfg

def footwear(obj, settings):
    """양말을 유지하고 등록된 신발만 벗을 때의 밑창 높이를 국소적으로 뺀다."""
    mesh=obj.data
    if mesh.shape_keys is None:obj.shape_key_add(name='Basis',from_mix=False)
    a=vertices(mesh.shape_keys.key_blocks[0].data)
    lower,upper=settings['transition_m']
    need(0<lower<upper and len(settings['floor_profile'])>=2,"신발 해제용 접지 구간을 확인하세요.")
    tab=np.asarray(settings['floor_profile'],float)
    need(np.isfinite(tab).all() and (np.diff(tab[:,0])>0).all(),"신발 보정 표본 순서 오류")
    z=np.interp(a[:,1],tab[:,0],tab[:,1])
    b=a.copy()
    b[:,2]-=z*_fade((upper-a[:,2])/(upper-lower))
    need(np.array_equal(a[a[:,2]>=upper],b[a[:,2]>=upper]),"발의 이동이 상체에 넘어갔습니다.")
    _keys(obj,{'ShoeOff':b})
    mesh.update()


def mount(ctx,folder,label):
    """원래 팔·다리와 옷의 가중치와 재질을 물려주고 기존 지지점을 등록한다."""
    stage=next(s for s in ctx.plan['stages'] if s['id']==label)
    recipe=read(folder,'source/junction.json')
    meta=ctx.plan['integration']['footwear']
    pins=read(folder,'source/pins.json')
    for part in stage['parts']:
        name=part['id']
        ob=ctx.waiting_parts.pop(name)
        link(ctx,name,ob)
        if name in ctx.plan['form']['body']['supports'] and ob.data.shape_keys:
            split_off(ob,'Bare',recipe['bare_z_m'])
        if name in meta['affected']:footwear(ob,meta)
        for key,definition in pins.items():
            if definition.get('part')==name:ctx.pin(key,name,definition['vertex'])
    if label=='body':
        for key,definition in pins.items():
            if 'bone' in definition:ctx.bone_pin(key,definition['bone'])
