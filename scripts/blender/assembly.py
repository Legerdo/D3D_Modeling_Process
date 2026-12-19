"""작업 단위 모델 코드용 Blender 함수. 좌표는 미터, Z 위, -Y 정면이다."""
from math import cos, sin, tau, isfinite, radians
import bpy
from mathutils import Euler, Vector
from scripts.base import need, token
from scripts.plan import parts


def linear(color):
    if isinstance(color,str):
        h=color.lstrip("#")
        need(len(h)==6,"색은 #RRGGBB 또는 선형 RGB입니다.")
        rgb=[v/255 for v in bytes.fromhex(h)]
        color=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in rgb]
    need(len(color)==3 and all(isfinite(v) and 0<=v<=1 for v in color),"유효하지 않은 색")
    return (*color,1.0)


def material(label, color):
    mat=bpy.data.materials.new(label)
    mat.diffuse_color=linear(color)
    mat.use_backface_culling=True
    if mat.node_tree is None:
        mat.use_nodes=True
    tree=mat.node_tree
    tree.nodes.clear()
    shader=tree.nodes.new("ShaderNodeBackground")
    output=tree.nodes.new("ShaderNodeOutputMaterial")
    shader.inputs[0].default_value=mat.diffuse_color
    tree.links.new(shader.outputs[0],output.inputs["Surface"])
    return mat


def collection(label):
    c=bpy.data.collections.get(label)
    if not c:
        c=bpy.data.collections.new(label)
        bpy.context.scene.collection.children.link(c)
    return c


def object_in(label,data,dormant=False,group="Rig"):
    ob=bpy.data.objects.new(label,data)
    collection(group).objects.link(ob)
    if dormant:
        ob.hide_set(True)
        ob.hide_render=True
    return ob


class Assembly:
    def __init__(self,plan,stage_id,existing=False):
        self.plan=plan
        self.stage=next(s for s in plan["stages"] if s["id"]==stage_id)
        self.parts=parts(plan,stage_id)
        self.objects={}
        self.rig=None
        self.pins={}
        if existing:
            for o in bpy.context.scene.objects:
                if o.type=="MESH":
                    self.objects[o["d3d_part"]]=o
                elif o.type=="ARMATURE":
                    self.rig=o

    def add(self,key,obj):
        """기존 bpy 메시를 독립 편집 부품으로 등록한다."""
        need(key in self.parts and key not in self.objects, "등록되지 않았거나 중복된 부품 "+key)
        need(obj.type=='MESH' and obj.name in bpy.context.scene.objects,"메시가 장면에 있어야 합니다.")
        need("d3d_part" not in obj,"같은 메시 객체를 여러 부품으로 중복 등록할 수 없습니다.")
        group=self.parts[key]["group"]
        destination=collection("PARTS_"+group)
        if obj.name not in destination.objects:
            destination.objects.link(obj)
        for c in list(obj.users_collection):
            if c!=destination:
                c.objects.unlink(obj)
        obj.name=key
        need(obj.name==key,"이미 사용한 이름 "+key)
        obj["d3d_part"]=key
        obj["d3d_group"]=group
        obj["role"]=self.parts[key]["role"]
        self.objects[key]=obj
        return obj

    def mesh(self,key,vertices,faces,color,smooth=True):
        data=bpy.data.meshes.new(key)
        data.from_pydata([tuple(v) for v in vertices],[],[tuple(f) for f in faces])
        data.update()
        need(not data.validate(verbose=False),"수정이 필요한 메시 "+key)
        data.materials.append(material("M_"+key,color))
        data.polygons.foreach_set("use_smooth",[smooth]*len(data.polygons))
        return self.add(key,object_in(key,data,group="PARTS_"+self.parts[key]["group"]))

    def patch(self,key,rows,color,wrap=True,cap=False,smooth=True):
        """고리당 점 수가 같은 단면. 위로 진행할 때 +Z에서 본 순서는 반시계다."""
        rows=[list(row) for row in rows]
        need(len(rows)>=2 and len(rows[0])>=2 and all(len(r)==len(rows[0]) for r in rows),"단면 길이 오류")
        m,n=len(rows),len(rows[0])
        vs=[p for row in rows for p in row]
        fs=[]
        for j in range(m-1):
            for i in range(n if wrap else n-1):
                l=j*n+i
                r=j*n+(i+1)%n
                fs.append((l,r,r+n,l+n))
        if cap:
            need(wrap and n>=3,"열린 단면은 자동 마개를 사용할 수 없습니다.")
            for end in (0,m-1):
                mid=len(vs)
                vs.append(sum((Vector(p) for p in rows[end]),Vector((0,0,0)))/n)
                for i in range(n):
                    l=end*n+i
                    r=end*n+(i+1)%n
                    fs.append((l,r,mid) if end else (r,l,mid))
        return self.mesh(key,vs,fs,color,smooth)

    def loft(self,key,sections,color,n=48,warp=None,cap=True):
        """(높이, 중심 X, 중심 Y, 반폭, 반깊이) 단면을 쌓는다. 각 0은 정면이다."""
        rows=[]
        need(n>=4 and len(sections)>=2,"단면이 부족합니다.")
        for i,(z,cx,cy,w,d) in enumerate(sections):
            need(w>0 and d>0 and (i==0 or z>sections[i-1][0]),key+" 단면 순서나 반지름 오류")
            pts=[]
            for j in range(n):
                a=tau*j/n
                q=Vector((cx+w*sin(a),cy-d*cos(a),z))
                pts.append(warp(q,a,i) if warp else q)
            rows.append(pts)
        return self.patch(key,rows,color,cap=cap)

    def sweep(self,key,path,color,n=16,axis=(1,0,0),cap=True):
        """(x,y,z,반폭,반깊이) 경로를 이동하는 회전 최소화 단면."""
        ps=[Vector(v[:3]) for v in path]
        need(len(ps)>=2 and n>=4,"경로 점이 부족합니다.")
        u=Vector(axis)
        rows=[]
        for i,c in enumerate(ps):
            tangent=ps[min(i+1,len(ps)-1)]-ps[max(0,i-1)]
            need(tangent.length>1.e-9,"중복 경로 점")
            tangent.normalize()
            v=tangent.cross(u)
            if v.length<1.e-6:
                v=tangent.orthogonal()
            v.normalize()
            u=v.cross(tangent).normalized()
            r1,r2=path[i][3:5]
            need(min(r1,r2)>0,"음수 또는 0인 경로 반지름")
            rows.append([c+u*(r1*cos(j*tau/n))+v*(r2*sin(j*tau/n)) for j in range(n)])
        return self.patch(key,rows,color,cap=cap)

    def box(self,key,center,size,color):
        need(len(size)==3 and min(size)>0,key+" 치수 오류")
        rows=[[(center[0]+x*size[0]/2,center[1]+y*size[1]/2,center[2]+z*size[2]/2)
               for x,y in ((-1,-1),(1,-1),(1,1),(-1,1))] for z in (-1,1)]
        verts=rows[0]+rows[1]
        faces=[(0,3,2,1),(4,5,6,7)]+[(i,(i+1)%4,4+(i+1)%4,4+i) for i in range(4)]
        return self.mesh(key,verts,faces,color,smooth=False)

    def pin(self,name,part,vertex=None):
        """지정 정점의 평가 좌표 또는 객체 원점을 기준점으로 쓴다."""
        token(name)
        need(name not in self.pins and part in self.objects,"기준점 이름 또는 부품 오류 "+name)
        need(vertex is None or type(vertex) is int and 0<=vertex<len(self.objects[part].data.vertices),
             "기준점 정점 번호 오류 "+name)
        self.pins[name]={"part":part,"vertex":vertex}

    def bone_pin(self,name,bone,end="head"):
        token(name)
        need(name not in self.pins and self.rig and bone in self.rig.data.bones and end in ("head","tail"),
             "뼈 기준점 오류 "+name)
        self.pins[name]={"bone":bone,"end":end}

    def skeleton(self,rows):
        """(이름, 시작, 끝, 부모 이름 또는 None) 순서. 부모를 먼저 지정한다."""
        need(self.rig is None and rows,"기존 뼈대를 재사용하거나 한 번만 생성하세요.")
        data=bpy.data.armatures.new("Skeleton")
        rig=object_in("RIG",data)
        self.rig=rig
        bpy.context.view_layer.objects.active=rig
        rig.select_set(True)
        bpy.ops.object.mode_set(mode="EDIT")
        try:
            for name,start,end,parent in rows:
                need(name and name not in data.edit_bones and (Vector(end)-Vector(start)).length>1.e-6,
                     "중복되거나 길이가 없는 뼈 "+name)
                b=data.edit_bones.new(name)
                b.head=start
                b.tail=end
                if parent:
                    b.parent=data.edit_bones[parent]
                    b.use_connect=(b.parent.tail-b.head).length<1.e-6
        finally:
            bpy.ops.object.mode_set(mode="OBJECT")
        rig.show_in_front=True
        data.display_type='STICK'
        for bone in rig.pose.bones:
            bone.rotation_mode="XYZ"
        return rig

    def bind(self,key,influence):
        """뼈 하나 또는 (객체의 로컬 좌표, 정점 번호)에서 뼈별 가중치를 반환하는 함수."""
        ob=self.objects[key]
        rig=self.rig
        need(rig and not any(m.type=='ARMATURE' for m in ob.modifiers),"본 연결을 확인하세요. "+key)
        bins={}
        for v in ob.data.vertices:
            weights=influence(v.co.copy(),v.index) if callable(influence) else {influence:1.0}
            need(isinstance(weights,dict) and 0<len(weights)<=4 and abs(sum(weights.values())-1.)<1.e-6,
                 f"가중치 오류 {key}/{v.index}")
            for bone,w in weights.items():
                need(bone in rig.data.bones and isfinite(w) and w>0,"뼈 이름 또는 가중치 오류")
                bins.setdefault((bone,float(w)),[]).append(v.index)
        for (name,w),ids in bins.items():
            vg=ob.vertex_groups.get(name) or ob.vertex_groups.new(name=name)
            vg.add(ids,w,'REPLACE')
        world=ob.matrix_world.copy()
        ob.parent=rig
        ob.matrix_world=world
        mod=ob.modifiers.new("Skin","ARMATURE")
        mod.object=rig
        mod.use_bone_envelopes=False
        mod.use_deform_preserve_volume=True

    def rotate(self,bone,xyz_degrees):
        self.rig.pose.bones[bone].rotation_mode='XYZ'
        self.rig.pose.bones[bone].rotation_euler=Euler(tuple(radians(a) for a in xyz_degrees),"XYZ")
