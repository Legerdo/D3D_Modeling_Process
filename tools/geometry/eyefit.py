"""눈 주위 단일 기준망을 유지하는 안와 계산. 내부 단위는 mm, X는 화면 오른쪽, Y는 위, Z는 앞."""
import numpy as np

from .eyes import clear_faces, globe, _closest


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1.e-10)


def vector(x, y, z):
    return np.stack(np.broadcast_arrays(x, y, z), axis=-1)


def smooth(x, lo, hi):
    t = np.clip((x-lo)/(hi-lo), 0., 1.)
    return t*t*(3.-2.*t)


def mix(a,b,t):
    return a+(b-a)*t


def tint(code):
    a = np.array(list(bytes.fromhex(code)), float) / 255
    return np.where(a<.04045, a/12.92, ((a+.055)/1.055)**2.4)


def basis(cfg):
    low,high = cfg["span"]
    mid = (low+high)*.5
    a,b = cfg["line"][2:4]
    return mid, np.array([(high-low)*.5*1.49, (a+b)*1.015])


def center(cfg,sign):
    return np.array([sign*cfg["c"][0],0.,cfg["c"][1]])


def smooth_disk(p, tri, select, q):
    """겹쳐 보이는 원래 피부 고리도 같은 외곽과 이웃 관계로 안쪽에 분산한다."""
    from scipy.sparse import coo_matrix, diags
    from scipy.sparse.linalg import spsolve
    u = np.unique(np.sort(np.column_stack([tri.ravel(),np.roll(tri,1,axis=1).ravel()]),1),axis=0)
    i,j = np.vstack([u,u[:,::-1]]).T
    adjacency = coo_matrix((np.ones(len(i)),(i,j)),shape=(len(p),)*2).tocsr()
    lap = diags(adjacency @ np.ones(len(p)))-adjacency
    interior = np.flatnonzero(select)
    fixed = np.flatnonzero(~select)
    a = lap[interior,:]
    w = spsolve(a[:,interior], -a[:,fixed] @ q[fixed])
    if not np.all(np.isfinite(w)):
        raise ValueError("안와가 기존 피부의 외곽에서 분리됨")
    uv = q.copy()
    uv[interior] = w
    return uv



def fair_orbit(p,tri,cfg,source):
    """안와 바깥의 각진 전환부를 법선과 연결 관계로 펴고 삼각형마다 회전 여유를 둔다."""
    from scipy.sparse import coo_matrix, diags
    from .eyes import _closest
    r=cfg['r']
    mid,width=basis(cfg)
    u=(np.abs(source[:,0])-mid)/width[0]
    v=(source[:,1]-cfg['line'][0]-u*cfg['line'][1])/width[1]
    radial=np.hypot(u,v)
    local=source.copy()
    local[:,0]=np.abs(local[:,0])
    dist=np.linalg.norm(local-center(cfg,1),axis=1)
    sel=(source[:,2]>cfg['c'][1]-r*.66)&(np.abs(source[:,0])>2.)
    mix_in=smooth(radial,1.131,.856)*smooth(dist,r+22.,r+6.)
    mix_in=np.maximum(mix_in,smooth(dist,r+4.,r+1.)*smooth(radial,1.18,.98))
    mix_in=np.where(sel,mix_in,0.)
    edges=np.unique(np.sort(np.column_stack([tri.ravel(),np.roll(tri,1,axis=1).ravel()]),axis=1),axis=0)
    i,j=np.vstack([edges,edges[:,::-1]]).T
    adj=coo_matrix((np.ones(len(i)),(i,j)),shape=(len(p),)*2).tocsr()
    average=diags(1/np.maximum(1.,adj@np.ones(len(p))))@adj
    ids=np.flatnonzero(mix_in>0)
    area=tri[np.isin(tri,ids).any(1)]
    back=source-average@source
    hold=mix_in[:,None]
    safe=[]
    for s in (-1,1):
        c=center(cfg,s)
        ix=np.flatnonzero((s*p[:,0]>0)&(np.abs(p[:,1])<1.6*r)&(p[:,2]>c[2]-1.5*r))
        subset=area[(s*source[area,0]>0).any(1)]
        safe.append((c,ix,subset))
    for k in range(cfg.get('relax',16)):
        # 원래 접선에서 멀리 떨어진 안쪽은 재분산하고, 안와 밖은 기존 곡률을 이어 붙인다.
        q=average@p
        outer=np.clip((radial-.84)/.34,0,1)[:,None]
        q+=outer*back
        delta=q-p
        p=p+(.36 if k<10 else .25)*hold*delta
        # 맨 위와 아래의 곡률을 깎으며 생긴 삼각형별 유격 보정
        for c,ix,subset in safe:
            d=p[ix]-c
            norm=np.linalg.norm(d,axis=1)
            length=np.maximum(norm,r+1.16)
            p[ix]=c+d*(length/norm)[:,None]
            if k>=cfg.get('relax',16)-3:
                p=clear_faces(p,subset,ix,c,r,clearance_m=.75,max_expand_m=14.)
    return p


def recess_mesh(original, tri, cfg, *, ink=False):
    """후면으로 돌린 바닥에서 위쪽 피부까지 기존 정점으로 감싼다. 꼭짓점 검사를 면 검사로 보완한다."""
    r = cfg["r"]
    aim_x = cfg["x"]
    mid,width = basis(cfg)
    p = original.copy()
    tri = np.asarray(tri,dtype=int)
    for sign in (1,-1):
        c = center(cfg,sign)
        n = np.sqrt(1.-((aim_x-abs(c[0]))/r)**2)
        axis = np.array([sign*(aim_x-abs(c[0]))/r,0,n])
        across = np.array([n*sign,0,-axis[0]*sign])
        tilt = cfg["line"][1]
        u = (sign*p[:,0]-mid)/width[0]
        v = (p[:,1]-cfg["line"][0]-tilt*u)/width[1]
        uv = np.column_stack([u,v])
        raw = np.linalg.norm(uv,axis=1)
        front = (p[:,2]>c[2]-r*.72)&(sign*p[:,0]>0)
        zone = (raw<1.005)&front
        if zone.sum()<14:
            if ink:continue
            raise ValueError("안와 주위 피부 점 부족")
        if not ink:
            uv = smooth_disk(p,tri,zone,uv)
        d = np.linalg.norm(uv,axis=1)
        i = np.flatnonzero(front&(d<1.016))
        w = unit(uv[i])
        tangent = w[:,:1]*across + w[:,1:]*[0.,1.,0.]
        rim = np.arcsin(np.minimum(.965, np.linalg.norm(w*width,axis=1)*.835/r))
        angle = np.pi-(np.pi-rim)*np.minimum(d[i]/.845,1.)
        gap = 1.28+(1.9 if ink else 0.)+1.96*smooth(d[i],.83,.44)
        shell = (r+gap[:,None])*(np.cos(angle[:,None])*axis+np.sin(angle[:,None])*tangent)
        blend = smooth(d[i],.845,1.016)[:,None]
        rel = mix(shell, p[i]-c, blend)
        p[i] = c + unit(rel)*np.maximum(np.linalg.norm(rel,axis=1,keepdims=True),r+1.12)
        ids = np.flatnonzero((sign*p[:,0]>0)&(np.abs(p[:,1])<1.45*r)&(p[:,2]>c[2]-1.32*r))
        if not ink:
            # Blender의 사각형 분할은 새 곡면에서 대각선이 바뀔 수 있다.
            for _ in range(3):
                p = clear_faces(p,tri,ids,c,r,clearance_m=.67,max_expand_m=15.)
        if not np.isfinite(p).all():
            raise ValueError("안와 점의 좌표 유실")
    if not ink and cfg.get("relax",16):
        p=fair_orbit(p,tri,cfg,original)
    selected = np.flatnonzero(np.linalg.norm(p-original,axis=1)>1.e-7)
    if not ink:
        for s in (1,-1):
            c = center(cfg,s)
            delta = np.linalg.norm(_closest(p[tri]-c),axis=1)
            if np.min(delta)<r+.64:raise ValueError(("안구 여유 부족",s,delta.min(),p[tri[np.argmin(delta)]],original[tri[np.argmin(delta)]]))
            if np.any(p[selected,0]*original[selected,0]<=0):raise ValueError("양쪽 안와 중앙선 교차")
    return selected,p[selected]


def aperture(u,cfg,close=0.,lift=0.):
    """중립 가로 단면과 감김선의 대응을 그대로 쓰고 위·아래 추종량은 구분한다."""
    dy,slope,high,low,power,lower_power,curve=cfg['line']
    a=u*2.-1.
    rad=np.maximum(0.,1.-a*a)
    median=dy+slope*a
    upper=median+high*rad**power
    lower=median-low*rad**lower_power
    seam=median+curve*rad
    ratio=cfg['r']/33.
    shift=lift*ratio*rad**.82
    upper+=(1.82 if lift>0 else 2.05)*shift
    lower+=(.66 if lift>0 else .94)*shift
    return mix(upper,seam,close),mix(lower,seam,close)


def lens(cfg,x,h):
    return cfg['c'][1]+np.sqrt(np.maximum(.002,cfg['r']**2-(x-cfg['c'][0])**2-h*h))


def globe_arrays(cfg,sign):
    pos=center(cfg,sign)
    geo=globe([pos[0],-pos[2],0],cfg["r"],[cfg['x']*sign,0.],cfg['iris'],segments=120,rings=45)
    uv=geo['iris_uv']
    a=uv[:,0];y=uv[:,1];d=np.linalg.norm(uv,axis=1)
    pal=[tint(c) for c in cfg['palette']]
    ler=lambda a,b,z:mix(a,b,np.asarray(z)[:,None])
    field=ler(pal[0],pal[1],smooth(y,1.,.08))
    field=ler(field,pal[2],smooth(y,.44,-.58))
    field=ler(field,pal[3],smooth(y,-.36,-.91))
    field=ler(field,tint("fffcf8"),(.08+.13*np.cos(13.*np.arctan2(y,a))**8)*smooth(y,.28,-.7)*smooth(d,.99,.72))
    field=ler(field,pal[0]*.66,smooth(d,.84,.978))
    pupil=np.hypot(a/.324,(y-.047)/.402)
    field=ler(field,pal[0]*.38,smooth(pupil,1.23,.93))
    field=ler(field,pal[4],smooth(pupil,1.,.79))
    field=ler(field,tint('fff1e6'),smooth(pupil,.92,.45)*smooth(y,.17,-.42)*.36)
    for px,py,rx,ry,alpha in cfg.get("glints",[[-.466,.365,.216,.175,1.],[-.27,.144,.072,.061,.96],[.47,-.238,.101,.085,.89],[-.05,-.683,.177,.046,.6]]):
        field=ler(field,tint('ffffff'),alpha*smooth(np.hypot((a-px)/rx,(y-py)/ry),1.16,.76))
    rim=geo['points'][:,2]/cfg['iris'][1]
    white=ler(tint("fffdf9"),tint("bbaabc"),.44*smooth(rim,.42,.91))
    color=np.where((d<=1.0001)[:,None],field,white)
    return geo, np.clip(color,0.,1.)

def field(cfg, position, triangles, colors, normals):
    """원래 이마와 뺨의 색·면 방향·깊이를 양안 주위 단면에 표본화한다."""
    from scipy.spatial import cKDTree
    from .projection import Depth
    z = position.copy()
    keep = (np.abs(z[:,1])<73.) & (z[:,2]>6.)
    tri = triangles[keep[triangles].all(axis=1)]
    z[:,:2]=(z[:,:2]+[115.,64.])*6.
    z[:,2]*=-1
    depth=Depth(z,tri,1380,768,blur_px=1.9)
    view=position[keep]
    # 눈구멍 안쪽에 있는 원래의 어두운 접힘은 바깥 피부의 기준에서 뺀다.
    use = np.flatnonzero(keep)[np.abs(view[:,2]+depth((view[:,0]+115.)*6,(view[:,1]+64.)*6))<4.]
    tree = cKDTree(position[use,:2])
    def sample(x,h):
        x,h=np.broadcast_arrays(x,h)
        distance,index=tree.query(np.stack([x,h],axis=-1),k=6)
        w=(.54+distance)**-2
        w/=w.sum(axis=-1,keepdims=True)
        def at(v):return (v[use[index]]*w[...,None]).sum(axis=-2)
        return -depth((x+115.)*6,(h+64.)*6),at(colors),unit(at(normals))
    return sample


def rows(r,c,wrap,flip):
    # 첫 두 축은 바깥 방향과 눈의 둘레다.
    a=np.arange((r-1)*c).reshape(-1,c)
    b=np.roll(a,-1,1)
    faces=np.stack([a,b,b+c,a+c],axis=2)
    if not wrap:faces=faces[:,:-1]
    faces=faces.reshape(-1,4)
    return faces[:,::-1] if flip else faces


def distance_z(cfg,x,y,gap):
    r=cfg['r']+gap
    span = r*r-(x-cfg['c'][0])**2-y*y
    # 구의 접선을 지난 곳에서 깊이를 고정하면 관자놀이 쪽이 평평하게 들린다.
    return cfg['c'][1]+np.sqrt(np.maximum(.001,span))-2.*np.sqrt(np.maximum(0.,-span))


def margin(cfg,u,up):
    return cfg['r']/33.*(1.33+4.55*np.exp(-(u/.245)**2)+1.92*smooth(u,.66,1.)+.22*up)


def lids(cfg,s,guide,blink=0.,lift=0.,paint=True):
    # 위·아래 두 반원에 같은 열을 써 완전 감기에서 앞쪽 접촉선이 하나로 만난다.
    m=160
    i=np.arange(m)
    phi=2*np.pi*np.minimum(i,m-i)/m
    a=-np.cos(phi)
    up=(i<=m//2)
    b=np.sin(phi)*np.where(up,1.,-1.)
    u=.5+.5*a
    mid,size=basis(cfg)
    x0=mix(*cfg['span'],u)
    y0=np.where(up,*aperture(u,cfg,blink,lift))
    z0=lens(cfg,x0,y0)
    gap=margin(cfg,u,np.maximum(b,0.))
    gap=np.maximum(gap,distance_z(cfg,x0,y0,1.02)-z0)
    x1=mid+size[0]*(1.135-.043*smooth(a,.51,.96))*a
    y1=cfg['line'][0]+cfg['line'][1]*a+size[1]*1.15*b
    # 안와 안쪽 3행과 가장자리에서 이마·볼로 이어지는 겉면 24행
    t=np.linspace(0,1,24)[:,None]**1.31
    x=mix(x0,x1,t)
    h=mix(y0,y1,t)
    depth,col,norm=guide(s*x,h)
    inner=z0+gap
    z=mix(inner,depth,smooth(t,.01,.925))+.65*np.sin(t*np.pi)**2
    z+=.23-2.35*smooth(t,.885,1.)
    z=np.maximum(z,distance_z(cfg,x,h,.92))
    z[0]=inner
    p=vector(x,h,z)
    lip=vector(x0,y0,z0)
    ctr=center(cfg,1)
    normal=unit(lip-ctr)
    tangent=vector(a,b,0.)
    tangent=unit(tangent-normal*(tangent*normal).sum(1,keepdims=True))
    band=[ctr+(cfg['r']+.84)*(normal*np.cos(d)+tangent*np.sin(d))for d in (.061,.028,.006)]
    surf=np.vstack([band,p])
    surf[...,0]*=s
    top=surf.shape[0]
    quads=rows(top,m,True,s<0)
    shade=(.073+.076*(b>0)[None,:])*np.exp(-np.hypot(x-x0,h-y0)/1.8)
    col*=1.-shade[...,None]*np.array([.48,.89,.79])
    skin=np.vstack([col[:1]*np.array([.51,.245,.226]),col[:1]*[.66,.39,.42],col[:1]*[.81,.51,.56],col])
    n0=unit(vector(s*(x/cfg['x'])*.35,h*.01,1.))
    norm=unit(mix(n0,norm,smooth(t,.125,.89)[...,None]))
    norm=np.vstack([np.repeat(norm[:1],3,axis=0),norm])
    return surf.reshape(-1,3),quads,skin.reshape(-1,3),norm.reshape(-1,3)


def strokes(cfg,sign,guide,blink=0.,lift=0.,fine=False):
    """호를 따라 굵기가 감소하는 위아래 선. 눈을 감아도 속눈썹이 구면 안으로 잠기지 않는다."""
    e,thick,thin,wing=cfg["lashes"]
    xa,xb=cfg['span']
    cloud=[];faces=[];paints=[]
    def strip(u,h,ink,offset,top=True):
        u,h=np.broadcast_arrays(u,h)
        x=mix(xa,xb,u)
        along=np.clip(u,0.,1.)
        y=aperture(along,cfg,blink,lift)[0 if top else 1]
        base=distance_z(cfg,x,h,1.26)
        ref=lens(cfg,mix(xa,xb,along),y)
        z=ref+margin(cfg,along,(np.sin(np.pi*along)if top else 0.))
        dz=np.abs(h-y)
        skin=guide(sign*x,h)[0]
        height=mix(z,skin,smooth(dz,1.,max(7.,.42*cfg['r'])))
        height=np.maximum(height,base)+offset
        height=np.maximum(height,skin+offset*.54)
        if not fine:
            height=np.maximum(height,z+offset*.74-smooth(dz,.25,5.)*2.8)
        # 화장선은 볼에 고정하고, 열린 가장자리에서 양쪽 면에 보이는 작은 두께를 둔다.
        pt=vector(x*sign,h,height)
        ids=rows(*x.shape,False,False)
        xyz=pt.reshape(-1,3)
        a,b,c=xyz[ids[:,:3]].transpose(1,0,2)
        if np.mean(np.cross(b-a,c-a)[:,2])<0:ids=ids[:,::-1]
        faces.append(ids+sum(map(len,cloud)))
        cloud.append(xyz)
        paints.append(np.broadcast_to(tint(ink),xyz.shape))
    t=np.linspace(0.,1.,5)[:,None]
    u=np.linspace(.002,.997,101)[None,:]
    a,b=aperture(u,cfg,blink,lift)
    if fine:
        u=np.linspace(.098,.759,53)[None,:]
        high,low=aperture(u,cfg,blink,lift)
        h=high+(4.8+1.44*np.sin(u*2.6))*(1.-.28*blink)
        strip(u,h+t*(.07+.678*np.sin((u-.097)*np.pi/.663)**.72),'ad6c62',1.47)
    else:
        h=thick*(.12+.88*np.sin(np.pi*u)**.52)*(.78+.44*u)*(1.-.28*blink)
        strip(u,a+h*(t-.16),'311d32',1.42)
        strip(u,b+(.12-t)*(.057+thin*np.sin(np.pi*u)**.51)*(1.-blink*.6),'7e494e',1.12,False)
        # 한 선에서 바깥으로 되접힌 긴 끝과 서로 다른 길이의 두 번째 끝을 만든다.
        for start,end,peak,bend,size in [(.80,1.+wing/(xb-xa),.875,3.2,1.),(.733,.905,.8,5.74,.45)]:
            v=np.linspace(0.,1.,34)[None,:]
            u=mix(start,end,v)
            u0=np.clip(u,start,peak)
            h0=aperture(u0,cfg,blink,lift)[0]
            h=h0+bend*v**1.9*(1.-.37*blink)
            strip(u,h+(t-.07)*(.049+thick*size*(1.-v)**.85),'301c31',1.82)
        for i in range(3):
            v=np.linspace(0.,1.,9)[None,:]
            u=.727+.061*i+.036*v
            h=aperture(u,cfg,blink,lift)[1]
            strip(u,h-(v*(1.9+i*.08)*(1.-.55*blink)+(t-.55)*(.075+.81*(1-v))),'8b504f',1.58,False)
    x=np.vstack(cloud)
    normal=unit(vector(x[:,0]*.007,x[:,1]*.009,1.))
    return x,np.vstack(faces),np.vstack(paints),normal


def blender(p,cfg):
    return (p[:,[0,2,1]]*[1.,-1.,1.]+[0.,0.,cfg['z']])*.001
