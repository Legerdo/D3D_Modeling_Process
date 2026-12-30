"""전용 두상 편집 원형에만 적용하는 단면별 성형과 양안 도색. 어댑터의 단위는 mm."""
from pathlib import Path
import numpy as np

from scripts.base import read, sha, need


def ramp(v, a, b):
    t = np.clip((v-a)/(b-a), 0., 1.)
    return t*t*(3.-2.*t)


def bell(v, c, span):
    return np.exp(-((v-c)/span)**2)


def field(points, cfg, globe=0):
    """턱·옆머리·콧등·입선과 눈의 구면을 나눈다. 표정에도 같은 함수를 적용한다."""
    template = cfg['control']
    unit, low, width, high, depth, cx, cd, nose, cheek, corner, chin, span = template
    need(all(np.isfinite(template)) and min(unit,low,width,high,depth,chin,span)>0,
         "두상 배율·단면 값이 잘못됐습니다.")
    r, ex, ed = cfg["basis"]
    need(0 < r < ex and cx>r*unit and globe in (-1,0,1), "양안 사이 여유와 배율을 확인하세요.")
    x,d,z=(np.asarray(points,dtype=float)*[1000.,-1000.,1000.]).T
    s=np.sign(x) if not globe else globe
    ball = np.column_stack(((x-s*ex)*unit+s*cx,(d-ed)*unit+cd,z*unit))
    if globe:
        return ball*[.001,-.001,.001]
    u=np.abs(x)
    shape=ramp(d,22.,86.)
    chinmask=ramp(z,-52.,-105.)*shape
    # 목 연결선의 타원과 원형 격자의 대응을 유지한다.
    port=np.hypot(x/44.,(d-3.)/49.)
    protected=ramp(port,1.04,1.32)
    eyeline=cd-ed*unit
    rear=cfg['occiput']
    shift=cfg['mouth_depth']
    x1=x*width
    x1+=x*((chin-1.)*chinmask*width+(span-1.)*bell(z,-68.,13.)*ramp(u,45.,22.)*shape)
    z1=z*np.where(z<0.,low,high)
    z1+=corner*bell(u,16.5,8.8)*shape*bell(z,-68.,11.)
    d1=d*depth+rear
    front=d*unit+eyeline+nose*bell(x,0.,10.)*bell(z,-30.,9.8)
    front+=cheek*bell(u,44.,22.)*bell(z,-42.,21.)
    front+=shift*ramp(z,-34.,-78.)
    front+=cfg['forehead']*ramp(z,25.,91.)
    d1+=(front-d1)*shape
    # 눈 주변은 높이와 각도에 관계없이 원형의 상대 여유를 먼저 지킨다.
    dist=np.sqrt((u-ex)**2+(d-ed)**2+z*z)
    near=(1.-ramp(dist,r+3.1,r+16.))*ramp(d,ed-10.,ed+10.)*ramp(u,2.,17.)
    near=np.maximum(near,ramp(u,1.,17.)*ramp(u,83.,67.)*ramp(d,62.,89.)*ramp(abs(z),39.,23.))
    q=np.column_stack((x1,d1,z1))
    q+=(ball-q)*near[:,None]
    fixed=np.column_stack((x*width,d*depth+rear,z*np.where(z<0.,low,high)))
    q=fixed+(q-fixed)*protected[:,None]
    need(np.isfinite(q).all(),"두상 위치가 유한하지 않습니다.")
    return q*[.001,-.001,.001]


def smile_delta(neutral, closed, additive, cfg):
    """웃음 보조 키는 닫은 눈의 이동량이다. 형상 변화 후에도 위아래 안단을 같은 위치로 보낸다."""
    joy=closed.astype(float)+(additive.astype(float)-neutral.astype(float))
    return field(joy,cfg)-field(closed,cfg)


def tint(v):
    return np.frombuffer(bytes.fromhex(v),np.uint8).astype(float)/255.


def blend(a,b,t):
    return a+(b-a)*np.clip(np.asarray(t),0.,1.)[...,None]


def paint_eye(vertices, side, settings):
    """단일 구면의 앞쪽 홍채를 칠한다. 흰자와 동공은 하나의 본을 공유한다."""
    x,y,z=(vertices*[1000.,-1000.,1000.]).T
    iris=settings['iris']
    ix=(x-side*iris[0])/iris[1]
    iy=z/iris[2]
    radius=np.hypot(ix,iy)
    angle=np.arctan2(iy,ix)
    top,mid,base,light,glow,pupil=map(tint,settings["colors"])
    col=blend(light,base,ramp(iy,-.82,-.22))
    col=blend(col,mid,ramp(iy,-.14,.36))
    col=blend(col,top,ramp(iy,.13,.84))
    b=(np.maximum(0.,np.cos(angle*31.+np.sin(angle*6.)+radius*1.7))**5)
    col=blend(col,light,.19*b*bell(radius,.69,.205)*ramp(iy,.37,-.34))
    col=blend(col,glow,.58*bell(iy,-.708,.21)*bell(ix,.08,.59))
    col=blend(col,glow,.42*bell(radius,.758,.029)*ramp(iy,0.,-.74))
    rr=np.hypot(ix/.411,(iy-.058)/.49)
    col=blend(col,top,bell(rr,1.,.13))
    col=blend(col,pupil,ramp(rr,1.,.88))
    col=blend(col,top,ramp(radius,.82,.984))
    sclera=blend(tint('fffdfc'),tint('cfc1cc'),.50*ramp(iy,-.37,1.23))
    col=blend(col,sclera,np.maximum(ramp(radius,.991,1.007),ramp(y,settings['control'][6]+.5,settings['control'][6]-.5)))
    for u,v,w,h,power in ((-.452,.492,.239,.178,1.),(.425,.047,.103,.092,.93),(.289,-.574,.134,.075,.83),(-.435,-.611,.072,.051,.72)):
        col=blend(col,tint('ffffff'),power*ramp(np.hypot((ix-u)/w,(iy-v)/h),1.1,.74)*ramp(y,settings['control'][6],settings['control'][6]+6.))
    return col


def palette(name,v,c,cfg,globe):
    if globe:
        return paint_eye(v,globe,cfg)
    if name.startswith('Brow_'):
        return blend(c,tint(cfg['brow']),.89)
    if name.startswith(('Line_','Lash_')):
        return blend(c,tint(cfg['lash']),.75)
    if name=='Outline':
        return blend(c,tint(cfg['line']),.51)
    if name!='Porcelain':
        return c
    sc=cfg['control'][0]
    x,d,z=(v*[1000.,-1000.,1000.]/sc).T
    spot=bell(abs(x),51.,18.5)*bell(z,-30.,11.5)*ramp(d,54.,89.)
    change=tint(cfg['base'])-tint('ffecdf')
    c=c+change
    c=blend(c,tint(cfg['blush']),cfg['rouge']*spot)
    if cfg.get('hatch',0.):
        for p in (47.,54.,61.):
            c=blend(c,tint('ec706e'),cfg['hatch']*bell(abs(x)+z*.31,p-10.,1.31)*bell(z,-32.,4.26)*spot)
    return c


def sculpt(folder,source):
    """원형에서 등록된 부위만 꺼낸다. 다른 인물의 리그와 이전 표정 액션은 가져오지 않는다."""
    import bpy
    from .transplant import import_parts,vertices
    from scripts.blender.assembly import Assembly
    folder=Path(folder)
    cfg=read(folder,'reference/portrait.json')
    need(bpy.app.background and sha(source)==cfg['source_sha256'],"별도 배경 장면과 등록한 원형이 필요합니다.")
    out=folder/'reference/base-face.blend'
    need(not out.exists() and not out.is_symlink(),"파생 머리는 새 경로에 저장하세요.")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    parts=import_parts(source,cfg["parts"])
    plan=read(folder,"plan.json")
    eyes=plan['gaze']['eyes']
    cx,cd=cfg["control"][5:7]
    ctx=Assembly(plan,'head',False)
    ctx.skeleton([('head',(0,0,-.108*cfg["control"][1]),(0,0,.085),None)]+[
        (eyes[side]['bone'],(s*cx*.001,-cd*.001,0.),(s*cx*.001,-cd*.001-.017,0.),'head')
        for side,s in [('L',1),('R',-1)]])
    ctx.rig.name=plan["name"]+'_Head'
    for n,obj in parts.items():
        side=cfg['globes'].get(n,0)
        name=cfg['parts'][n]
        mesh=obj.data
        base=vertices(mesh.vertices)
        targets=list(mesh.shape_keys.key_blocks) if mesh.shape_keys else []
        original=[vertices(block.data)for block in targets]
        if targets: base=original[0]
        vals=field(base,cfg,side)
        need(np.max(np.abs(vals))<.44,"두상 크기 확인")
        mesh.vertices.foreach_set('co',np.ascontiguousarray(vals,'f4').ravel())
        by_name={k.name:p for k,p in zip(targets,original,strict=True)}
        for block,points in zip(targets,original,strict=True):
            if block.name.startswith('JoyFold_'):
                shut=by_name["Blink_"+block.name[-1]]
                xyz=vals+smile_delta(base,shut,points,cfg)
            else:
                xyz=field(points,cfg,side)
            block.data.foreach_set('co',np.ascontiguousarray(xyz,'f4').ravel())
            block.value=0.
        mesh.update()
        colors=mesh.color_attributes.active_color
        need(colors and colors.domain=='POINT' and len(colors.data)==len(vals),n+" 원래 정점색 필요")
        col=np.empty((len(vals),4),'f4')
        colors.data.foreach_get('color_srgb',col.ravel())
        col[:,:3]=np.clip(palette(n,vals,col[:,:3],cfg,side),0.,1.)
        colors.data.foreach_set('color_srgb',col.ravel())
        mesh.name=name
        obj.name=name
        obj.vertex_groups.clear()
        bpy.context.scene.collection.objects.link(obj)
        ctx.add(name,obj)
        ctx.bind(name,eyes['L'if side>0 else 'R']['bone'] if side else 'head')
        obj.parent=None
        obj.matrix_parent_inverse.identity()
        mesh.update()
        if n=='Porcelain':
            # 입술과 눈의 기하를 보호하고 그림자에는 두개골 쪽 방향을 완만하게 더한다.
            x,y,z=(base*1000.).T
            N=np.empty_like(base)
            mesh.vertices.foreach_get('normal',N.ravel())
            a=np.column_stack((x*.0078,-np.ones_like(x),(z-15.)*.0063))
            a/=np.maximum(1.e-10,np.linalg.norm(a,axis=1,keepdims=True))
            w=(.872*ramp(-y,43.,82.)*ramp(z,-106.,-68.)*ramp(z,121.,64.))[:,None]
            N=N+(a-N)*w
            N/=np.maximum(np.linalg.norm(N,axis=1,keepdims=True),1.e-10)
            mesh.normals_split_custom_set_from_vertices(N.tolist())
        if side:
            radii=np.linalg.norm(vals-[side*cx*.001,-cd*.001,0],axis=1)
            need(np.ptp(radii)<1.e-6,n+" 안구 원형 훼손")
    bpy.context.view_layer.update()
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=str(out),compress=True,copy=True)
    return sha(out)
