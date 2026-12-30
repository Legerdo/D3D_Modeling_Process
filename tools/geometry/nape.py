"""뒷목 접선과 머리의 아래쪽을 전신 원형의 착장 피부와 대조한다. 길이는 mm."""
import numpy as np
from scripts.base import need, read, sha


def smooth(t):
    t = np.clip(t, 0., 1.)
    return t*t*(3.-2.*t)


def grid(seam, eye):
    """목 고리의 뒤쪽 높이와 그 인물의 가로 반지름에서 표본 간격을 정한다."""
    ring = np.asarray(seam, float)
    high = ring[ring[:, 1].argmax(), 2]
    span = eye-high
    width = np.ptp(ring[:, 0])*.5
    need(np.isfinite(ring).all() and 28.<span<210. and 12.<width<85., "뒷목 표본의 눈높이 또는 목 고리 확인")
    return np.arange(-4, 61)*span/40.+high, width*np.array([0., -.42, .42, -.72, .72])


def measure(obj, heights, offsets):
    """바깥 머리와 귀를 제외하고 후방에서 피부까지 수평선을 쏜다."""
    from mathutils.bvhtree import BVHTree
    from .transplant import vertices
    mesh = obj.data
    p = vertices(mesh.vertices).astype(float)*1000.
    tri = np.empty((len(mesh.loop_triangles), 3), 'i4')
    mesh.loop_triangles.foreach_get('vertices', tri.ravel())
    mask = (p[:, 1] > -5.) & (p[:, 2] >= min(heights)-48.) & (p[:, 2] <= max(heights)+48.)
    tri = tri[mask[tri].any(axis=1)]
    tree = BVHTree.FromPolygons(p.tolist(), tri.tolist(), all_triangles=True)
    def sample(x,z):
        pt = tree.ray_cast((float(x),270.,float(z)),(0.,-1.,0.),269.)[0]
        return float(pt[1]) if pt is not None else np.nan
    return np.array([[sample(x,h) for x in offsets]for h in heights])


def landmark(folder, source):
    """절단 전 소체에서 한 번만 읽어 재현할 수 있도록 작업지에 남긴다."""
    with np.load(folder/'source/junction.npz',allow_pickle=False) as data:
        from .transplant import vertices
        ring = vertices(source.data.vertices)[data['trunk_used'][data['body_seam']]]*1000.
    eye = read(folder,'source/junction.json')['translation_m'][2]*1000.
    heights,offsets = grid(ring,eye)
    ref = measure(source,heights,offsets)
    need(np.isfinite(ref).all(), "원형의 뒷목 단면 일부에 피부가 없습니다.")
    return dict(version=1,source=sha(folder/'reference/base-body.blend'),height_mm=heights.tolist(),
                traces_mm=offsets.tolist(),skin_mm=ref.round(5).tolist(),eye_mm=eye)


def column(body, head, spec):
    traces = [spec['height_mm'],spec['traces_mm']]
    low,high = [measure(mesh,*traces) for mesh in (body,head)]
    v = np.fmax(low,high)
    need(np.isfinite(v).all(), "새 뒷목 단면에 피부가 없습니다.")
    return v


def summarize(spec, collected):
    raw = np.array(spec["skin_mm"])
    z = np.array(spec["height_mm"])
    sample = np.asarray(collected)
    need(sample.shape==raw.shape and np.isfinite(sample).all(), "뒷목의 비교할 광선 누락")
    gap = raw-sample
    peak = np.unravel_index(gap.argmax(), gap.shape)
    # 모발을 따라 올라가는 높이는 인물마다 다르므로 뒷목과 후두를 나눈다.
    neck = gap[4:31]
    delta = np.diff(sample[:,0])
    reverse = max(0.,float(-np.min(delta[4:20])))
    mm = float(neck.max())
    return dict(peak_mm=round(float(gap[peak]),4),at_mm=round(z[peak[0]],3),
                x_mm=round(float(spec['traces_mm'][peak[1]]),3),
                nape_mm=round(mm,4),dip_mm=round(reverse,4),
                review=bool(mm>4.5 or float(gap.max())>10. or reverse>1.15))


def relief(spec, current, strength=1.):
    """같은 인물의 원형을 기준으로 후퇴한 깊이만 복원한다. 폭은 바꾸지 않는다."""
    raw = np.asarray(spec["skin_mm"],float)
    placed = np.asarray(current,float)
    z = np.asarray(spec['height_mm'])
    need(placed.shape==raw.shape==(65,5) and np.isfinite(raw).all() and np.isfinite(placed).all()
         and (np.diff(z)>0).all() and 0. <= strength <= 1.1, "뒷목의 기준칸 확인")
    gap = np.median(raw-placed,axis=1)
    gap = np.maximum(0., gap)*strength
    # 단면 계단을 낮춘다. 이미 맞는 아래 고리와 상부 소켓 장착 위치는 잠근다.
    t = (z-z[4])/(z[44]-z[4])
    window = np.exp(-.5*((t[:,None]-t[None,:])/.088)**2)
    shift = (window@gap)/window.sum(axis=1)
    shift *= smooth(t/.093)*smooth((1.44-t)/.38)
    shift = np.maximum(0., shift-.16)
    need(shift.max() < .3*(z[44]-z[4]), "뒤통수 손실이 커서 상단 고리와 카메라 등록부터 다시 확인하세요.")
    return shift


def displace(points,spec,shift,locked=()):
    """뒷목의 전후 축만 사용한다. 보정장의 깊이 방향이 뒤집히지 않게 한다."""
    p = np.asarray(points,float)*1000.
    x,y,z = p.T
    width = spec["traces_mm"][-1]/.72
    side = smooth((2.27-np.abs(x)/width)/1.38)
    rear = smooth(y/(width*.48))
    mask = side*rear
    amount = mask*np.interp(z,spec['height_mm'],shift,left=0.,right=0.)
    amount[np.asarray(locked,dtype=int)] = 0.
    return amount*.001

def reorient(mesh, old, xyz, spec, locked):
    """실제 면의 기울기를 따라 연결 띠만 완화한다. 얼굴의 작화 법선은 원래 값이다."""
    mesh.update()
    normals = np.empty((len(mesh.vertices),3),'f4')
    mesh.vertices.foreach_get('normal',normals.ravel())
    edges = np.empty((len(mesh.edges),2),'i4')
    mesh.edges.foreach_get('vertices',edges.ravel())
    i,j = np.vstack((edges,edges[:,::-1])).T
    degree = np.bincount(i,minlength=len(xyz))[:,None]
    for _ in range(3):
        a = np.zeros_like(normals)
        np.add.at(a,i,normals[j])
        normals = .5*normals+.5*a/np.maximum(1,degree)
    width = spec['traces_mm'][-1]/.72
    height = spec['height_mm']
    z = xyz[:,2]*1000.
    u = (z-height[4])/(height[44]-height[4])
    rear = smooth(xyz[:,1]*1000./(.5*width))
    edge = smooth((2.45-np.abs(xyz[:,0]*1000.)/width)/1.4)
    blend = rear*edge*smooth(u/.10)*smooth((1.55-u)/.42)
    blend[locked] = 0.
    indices = np.empty(len(mesh.loops),'i4')
    mesh.loops.foreach_get('vertex_index',indices)
    packed = old+blend[indices,None]*(normals[indices]-old)
    packed /= np.maximum(np.linalg.norm(packed,axis=1,keepdims=True),1.e-9)
    mesh.normals_split_custom_set(packed.tolist())
    layer = mesh.color_attributes.active_color
    need(layer.domain=='POINT',"연결 띠의 피부 정점색이 필요합니다.")
    color = np.empty((len(layer.data),4),'f4')
    layer.data.foreach_get('color_srgb',color.ravel())
    # 밝은 목 대역을 둥근 후두의 음영으로 연결하되 옷깃과 얼굴은 제외한다.
    lift = blend*np.exp(-((u-.525)/.47)**2)
    color[:,:3] *= 1.-lift[:,None]*np.array([.031,.061,.054])
    layer.data.foreach_set('color_srgb',color.ravel())


def fit(objects, folder, spec, strength=1.):
    """얼굴 선발 전 모든 키와 외곽선에 동일한 후면 변위를 준다."""
    from .transplant import vertices
    rule = read(folder,'plan.json')['integration']
    need(spec["source"]==read(folder,'source/junction.json')["inputs"]["base-body.blend"],
         "두상과 몸통 기준판이 다릅니다.")
    body = objects[rule["body_skin"]]
    head = objects[rule["face_skin"]]
    source = column(body,head,spec)
    shift = relief(spec,source,strength)
    with np.load(folder/'source/junction.npz',allow_pickle=False) as data:
        seam = data['joins'][0]
    report = dict(before=summarize(spec,source),max_change_mm=round(float(shift.max()),4))
    for obj in (head,objects["Outline"]):
        mesh = obj.data
        old = np.empty((len(mesh.loops),3),'f4')
        mesh.corner_normals.foreach_get('vector',old.ravel())
        base = vertices(mesh.vertices).copy()
        delta = displace(base,spec,shift,seam if obj==head else ())
        need(not np.any(delta[base[:,1]<=0]), "조형 범위를 벗어난 앞면 이동")
        for rows in [mesh.vertices]+[k.data for k in mesh.shape_keys.key_blocks]:
            xyz = vertices(rows)
            xyz[:,1] += delta
            rows.foreach_set('co',np.ascontiguousarray(xyz,'f4').ravel())
        mesh.update()
        if obj==head:
            reorient(mesh,old,vertices(mesh.vertices),spec,seam)
            mesh.update()
        here = vertices(mesh.vertices)
        need(np.array_equal(base[:,[0,2]],here[:,[0,2]]) and
             (obj!=head or np.array_equal(base[seam],here[seam])), "폭, 높이 또는 고리의 위치가 바뀌었습니다.")
    result = column(body,head,spec)
    report.update(after=summarize(spec,result),original=source.round(5).tolist(),fitted=result.round(5).tolist())
    return report
