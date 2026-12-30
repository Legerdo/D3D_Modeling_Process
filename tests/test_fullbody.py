"""분리 두상·회전·도약·신발 해제의 양성/음성 회귀. 모델 폴더와 네트워크 불필요."""
import sys
from pathlib import Path
import unittest
from types import SimpleNamespace
from tempfile import TemporaryDirectory

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts import environment
from scripts.base import Problem,ROOT,sha
environment.use_library()
from scripts import fullbody
from scripts.appearance import motion
import numpy as np
from PIL import Image
from tools.geometry import neck,reach,upper_support,footwear,pose_controls,dynamic_pose,yoga,strides
from tools.review import active_pose,film,face_sweep,lid_check,evidence,orbital,join_checks,surface_field,wardrobe


def loop(n,z,r=1.):
    t=np.arange(n)*2*np.pi/n
    return np.column_stack((r*np.cos(t),r*np.sin(t),t*0.+z))


class Neck(unittest.TestCase):
    def test_join_and_order(self):
        a,b=loop(31,.08),loop(9,0.,.7)
        v,f,r,i=neck.bridge(a,np.arange(len(a)),b,7)
        self.assertEqual(r.shape,(7,9))
        np.testing.assert_allclose(v[:len(b)],b)
        self.assertEqual(len(f),6*9+9+31)
        self.assertEqual(set(i),set(range(31)))
        from collections import Counter
        edges=Counter(tuple(sorted(e))for e in neck.edge_pairs(f))
        self.assertEqual(sum(n==1 for n in edges.values()),40)
        self.assertTrue(all(n in (1,2)for n in edges.values()))
        with self.assertRaises(ValueError):neck.bridge(a,np.arange(31),b[::-1],7)
        with self.assertRaises(ValueError):neck.bridge(a,np.arange(31),loop(9,.10),7)

    def test_restore_and_weights(self):
        skin=np.array([[1.,0.,0.,0.,0.],[.1,.4,.3,.2,0.]])
        out=neck.strip_weights(skin,4,9)
        np.testing.assert_allclose(out[:2],skin)
        np.testing.assert_allclose(out.sum(1),1.)
        self.assertLessEqual((out>0).sum(1).max(),4)
        xyz=np.array([[.1,.2,z] for z in [.04,.18,.21,.3,1.2]])
        target=xyz+.05
        body,toes=neck.protect_split(xyz,target,.18,.25,[4])
        np.testing.assert_allclose(body[:2],xyz[:2])
        np.testing.assert_allclose(toes[3:],xyz[3:])
        np.testing.assert_allclose(body[4],xyz[4])
        np.testing.assert_allclose((body+toes-xyz)[:4],target[:4])

    def test_split_duplicate_is_also_tracked(self):
        fake=SimpleNamespace(parts={k:[SimpleNamespace(xyz=loop(n,0))]for k,n in [('A',4),('B',3)]})
        a,b=np.arange(3),np.array([0,1,2,1])
        cfg=dict(seams=[dict(id='join',closed=True,max_mm=.05,
                           a=dict(part='A',vertices=a),b=dict(part='B',vertices=a))])
        label=dict(integration=dict(body_skin='A',face_skin='B',link='join'))
        with self.assertRaises(Problem):
            join_checks.LinkMotion(label,cfg,fake,{'A':[0,0,2,2],'B':a})
        trace=join_checks.LinkMotion(label,cfg,fake,{'A':b,'B':a})
        trace.start()
        data=loop(3,0)
        v={'A':data,'B':data}
        w={'A':data[b],'B':data}
        trace.sample(1,v,w)
        self.assertTrue(trace.summary(1)['passed'])
        w['A'][1,2]=.001
        trace.sample(2,v,w)
        self.assertFalse(trace.summary(2)['passed'])
        self.assertEqual(trace.summary(2)['peak']['A']['frame'],2)
        with self.assertRaises(Problem):trace.summary(3)


class Face(unittest.TestCase):
    def test_merged_lid_grid_and_omission(self):
        g=dict(part='Face',start=11,width=184,rows=20,inner=4,border=14)
        ids=np.arange(11+184*20+3);n=np.tile([0.,1.,0.],(len(ids),1))
        v=np.zeros_like(n); v[:11]=4.
        result=face_sweep.lid_region(ids,v,n,n,g)
        self.assertEqual(result['contact_mm'],0.)
        with self.assertRaises(Problem):
            face_sweep.lid_region(ids[12:],v[12:],n[12:],n[12:],g)
        other={**g,"start":len(ids)}
        plan=dict(integration=dict(eyelids=dict(L=g,R=other)))
        mask=lid_check.protected_rows(plan,"Face",len(ids)*2)
        self.assertTrue(mask[10] and mask[11+184*3] and mask[other["start"]+184])
        self.assertFalse(mask[11+184*5] or mask[other["start"]+184*19])
        with self.assertRaises(Problem):lid_check.protected_rows(plan,"Face",len(ids))

    def test_silhouette_outside_but_no_surface_test(self):
        theta=np.linspace(-90.,90.,361)
        z=np.array([-1.,0.,1.])
        bound=orbital.limit([[3,0,6],[-3,0,6]],[2,2],z,theta)
        self.assertAlmostEqual(bound[180,1],5.)
        self.assertAlmostEqual(bound[0,1],8.)
        face=bound+1.
        self.assertEqual(orbital.peak(bound-face,theta,z,0.)['over_angles'],0)
        face[318,1]-=1.25
        worst=orbital.peak(bound-face,theta,z,0.)
        self.assertEqual((worst['deg'],worst['mm'],worst["over_angles"]),(69.,.25,1))
        with self.assertRaises(Problem):orbital.limit([[0,0,0]],[1],z,theta)


class Arms(unittest.TestCase):
    def test_compression_uses_safe_weights(self):
        generator=np.random.default_rng(1234)
        v=(generator.normal(size=(17,4))@generator.normal(size=(4,105))).reshape(17,35,3)*.01
        v[0]=0.
        restored=np.zeros_like(v)
        for gains,key in reach.decompose(v,.00010):
            self.assertTrue(np.all((gains>=0)&(gains<=1.)))
            restored+=gains[:,None,None]*key
        self.assertLess(np.linalg.norm(v-restored,axis=2).max(),.00010)
        with self.assertRaisesRegex(ValueError,'허용 오차'):list(reach.decompose(v,.01))

    def test_cap_preserves_radius_and_stays_on_same_side(self):
        pivot=np.array([.15,0.,1.2]);axis=np.array([.05,0.,-.2])
        x=np.array([[.15,0.,1.25],[-.15,0.,1.25],[.15,0.,.02]])
        region,amount,cap=reach.region(x,pivot,axis,1)
        np.testing.assert_allclose(region,[1.,0.,0.])
        p=np.eye(4)[:3]
        rotation=np.array([[0.,0.,-1.,0.],[0.,1.,0.,0.],[1.,0.,0.,0.]])
        turned=reach.bend(cap,pivot,amount,p,rotation)
        np.testing.assert_allclose(np.linalg.norm(cap-pivot,axis=1),np.linalg.norm(turned-pivot,axis=1))
        self.assertGreater(reach.weight(rotation[:,:3],axis,1),reach.weight(p[:,:3],axis,1))

    def test_chest_stays_attached(self):
        names=['clavicle_l','clavicle_r','upperarm_l','upperarm_r','spine_01','spine_02','spine_03']
        src=np.zeros((3,len(names)));src[:,2]=1.
        pts=np.array([[.1,-.2,1.1],[.25,-.2,1.1],[.1,-.2,.9]])
        cfg=dict(width_m=[.11,.17],depth_m=[.055,.12],height_m=[.96,1.,1.2,1.3],spine_m=[1.,1.2])
        dt=upper_support.front_panel(pts,src,names,cfg)
        np.testing.assert_allclose(dt[0,-3:],[.25,.50,.25])
        np.testing.assert_array_equal(dt[1:],src[1:])
        np.testing.assert_allclose(dt.sum(1),1.)


class Exercise(unittest.TestCase):
    limits=dict(stance_mm=1.6,cushion_deg=32.,lift_mm=70.,min_air_frames=5,hops=3,balance_sample_span=2,
                extended_deg=10.,knee_deg=45.,lean_deg=25.)

    def test_flight_and_false_wave(self):
        rows=[]
        for i in range(dynamic_pose.LAST+1):
            step=dynamic_pose.greeting(i,{})
            foot=[f.above*1000 for f in step.feet]
            rows.append(dict(frame=i+1,landmarks=dict(fingers_mm=[45.,43.]),
                             floor_mm=foot,bend=[40.,40.]))
        result=active_pose.verify(rows,self.limits,greeting=True)
        self.assertTrue(result["passed"])
        self.assertEqual([r["peak"]for r in result["hops"]],[22,43,64])
        rows[42]["landmarks"]["fingers_mm"][1]=-1.
        self.assertFalse(active_pose.verify(rows,self.limits,greeting=True)['passed'])
        with self.assertRaises(Problem):active_pose.verify(rows[:42]+rows[43:],self.limits,greeting=True)

    def test_no_sliding_on_same_leg(self):
        rows=[dict(frame=i+1,bend=[55.,1.5]if i<445 else [1.5,55.],floor_mm=[.1,-.1],
                   landmarks=dict(fingers_mm=[177.,180.],lean_deg=30. if i<445 else -30.,
                                  ankles_mm=[[100.,60.,0.],[-100.,60.,0.]]))for i in range(yoga.TOTAL+1)]
        self.assertTrue(active_pose.verify(rows,self.limits,greeting=False)["passed"])
        rows[425]["landmarks"]["ankles_mm"][1][0]+=4.
        self.assertFalse(active_pose.verify(rows,self.limits,greeting=False)["passed"])
        rows[425]=dict(rows[424],frame=426)
        rows[464]["bend"]=[55.,1.5]
        self.assertFalse(active_pose.verify(rows,self.limits,greeting=False)["passed"])

    def test_shoe_rocker_and_untouched_upper_body(self):
        p=np.array([[.03,0.,.026],[-.08,0.,.027],[.5,.2,1.55]])
        supports=pose_controls.sole_supports(p,[.10,.25],[-.020,.004])
        self.assertEqual(len(supports),4)
        for name,array in supports.items():
            self.assertTrue(np.all(array[-1]==0) and np.all(array[:,0:2]==0))
            self.assertEqual(np.flatnonzero(array[:,2]).tolist(),[0 if name.endswith('L')else 1])
        for x in (-.00135,.010):
            a=np.array([[0.,x,.09],[0.,.06,0.]])
            gain,mm=footwear.solve(a,a-[0,.021,0],a+[0,.004,0],0.,0.)
            self.assertEqual(sum(t>0 for t in gain),1)
            self.assertLess(abs(mm),.01)
            gain,mm=footwear.solve(a,a-[0,.021,0],a+[0,.004,0],100.,0.)
            self.assertEqual(gain,(0.,0.))
        with self.assertRaises(Problem):footwear.solve(a,a-[0,.001,0],a+[0,.004,0],0.,0.)

    def test_hello_and_yoga_film(self):
        make=lambda n:dict(frames=[dict(hip_mm=[0,i,0])for i in range(n)])
        r={k:make(n+1) for k,n in strides.LENGTHS.items()}
        r["Wave"]=make(97)|{"performance":{"hops":[1,2,3],"passed":True}}
        chapters,frames=film.timing({"movements":r})
        self.assertEqual(len(frames),24*40)
        self.assertEqual([x["frame"]for x in frames if x['live']],list(range(97)))
        self.assertTrue({424,464,588,634,682,734,784,832}<={x["frame"]for x in frames if x["clip"]=="Yoga"})
        film.check_sequence(chapters,len(frames))
        with self.assertRaisesRegex(ValueError,'동작 영상'):film.check_sequence(chapters[1:],len(frames))
        with self.assertRaises(Problem):film.check_sequence(chapters,len(frames)-1)


class Registration(unittest.TestCase):
    def test_combined_movie_preserves_each_chapter_and_excludes_long_yoga(self):
        from tools.review import film,ensemble
        chapters=[]
        frame=0
        for key,_,count,*_ in film.ACTIVE:
            chapters.append(dict(name=key,count=count,start=frame))
            frame+=count
        item=dict(fps=24,count=frame,duration=40.,audio=False,chapters=chapters)
        result=ensemble.schedule([item]*7)
        self.assertEqual([t["start"] for t in result],[0,144,228,313,349,392,489])
        self.assertEqual([t["source_start"] for t in result],[97,241,404,325,361,489,0])
        self.assertEqual([t["name"]for t in result],["Orbit","Walk","SitStand","Run","Jump","Shuffle","Hello"])
        self.assertEqual(sum(t["count"]for t in result),586)
        self.assertEqual(ensemble.dimensions(7),(3840,1440))
        for count in range(2,8):
            width,height=ensemble.dimensions(count)
            self.assertGreaterEqual(width,538*count+74)
            self.assertEqual(width%2,0)
        changed=[dict(chapters[0],start=1),*chapters[1:]]
        for other in (dict(item,audio=True),dict(item,fps=30),dict(item,chapters=changed)):
            with self.assertRaises(Problem):
                ensemble.schedule([item,other])
        with self.assertRaises(Problem):ensemble.sources(["A","a"])
        with self.assertRaises(Problem):ensemble.sources(["../A","B"])

    def test_roles_and_identical_lid_parent(self):
        appearance={"cheek":{"part":"Face"}}
        self.assertEqual(fullbody.roles({},appearance),dict(body_skin='Face',face_skin='Face'))
        for head,body in (("Body","Face"),("Face","Face")):
            with self.assertRaises(Problem):
                fullbody.roles(dict(integration=dict(version=1,face_skin=head,body_skin=body)),appearance)
        for side in "LR":
            self.assertEqual(fullbody.eye_part(dict(lids=dict(L="Face",R="Face")),side),"Face")
            self.assertEqual(fullbody.eye_part(dict(rim="Lids"),side),"Lids"+side)

    def test_no_cropped_motion_peak(self):
        low=[-.28,0.,-.09];hi=[.28,1.92,.12]
        static=([0.,.8,0.],1.86)
        updated=motion.common_frame(static,low,hi)
        center,size=updated
        self.assertLess(2*(hi[1]-center[1]),size)
        self.assertLess(2*center[1],size)
        self.assertEqual(motion.common_frame(static,low,[.28,1.6,.12]),list(static))
        self.assertEqual(static[0][1],.8)
        with self.assertRaises(Problem):motion.common_frame(static,hi,low)

    def test_surface_depth_units_and_large_index(self):
        f=np.array([[0,1,2],[0,2,3]],dtype=np.uint16)
        x=np.array([[-.1,-.1,.06789],[.1,-.1,.06789],[.1,.1,.06789],[-.1,.1,.06789]])
        n=np.tile([0,0,1.],(4,1))
        color=np.full_like(x,.5)
        rgb,normal,z,res,err=surface_field.fields((x,n,color,f),[0,0,0],0,.42,64)
        self.assertEqual((z.dtype,z[0,0]),(np.uint16,0))
        self.assertAlmostEqual((int(z[32,32])-32768)*res,67.89,places=3)
        self.assertLess(err,.006)
        self.assertEqual(normal[32,32].tolist(),[128,128,255,255])
        self.assertGreater(rgb[32,32,0],128)
        self.assertEqual(rgb[0,0,3],0)
        class Source:
            def __init__(self):
                self.parts={str(j):[SimpleNamespace(node=j,primitive=dict(attributes={'COLOR_0':0}),
                    triangles=f,weights=[],targets={},normals=n)]for j in range(2)}
            def transform_for(self,*args):return None
            def sample(self,p,*args,**opts):
                n=68000 if not p.node else 4
                return np.zeros((n,3)),np.zeros((n,3))
            def array(self,index):return color
        result=surface_field.sample(Source(),["0","1"],({},{}))
        self.assertEqual(int(result[-1].max()),68003)

    def test_no_empty_or_masked_footwear(self):
        with self.assertRaises(Problem):footwear.confirm([],.95)
        row=dict(floor_mm=[0.,0.],shoes_off=dict(original_mm=[0.,9.9],after_mm=[0.,9.9]))
        self.assertFalse(footwear.confirm([row],.95)['passed'])
        row['shoes_off']['after_mm']=[0.,.03]
        self.assertTrue(footwear.confirm([row],.95)['passed'])
        with self.assertRaises(Problem):
            wardrobe.layout(SimpleNamespace(parts={}),dict(integration=dict(footwear=dict(
                hide=["Shoe"],affected=["Foot"])),form=dict(body=dict(weights={}))))


class Evidence(unittest.TestCase):
    def test_only_same_format_angle_channel_and_pixels(self):
        transient=ROOT/"runtime/transient"
        transient.mkdir(parents=True,exist_ok=True)
        with TemporaryDirectory(dir=transient)as d:
            folder=Path(d)
            files={}
            for key in ["native_coverage/one__front__worn.png","native_coverage/two__front__worn.png",
                        "glb_coverage/one__front__worn.png","native_coverage/three__back__worn.png",
                        "native_coverage/one__front__ids.png","native_coverage/four__front__worn.png"]:
                path=folder/key
                path.parent.mkdir(exist_ok=True)
                img=Image.new("RGBA",(4,3),(39,54,64,255))
                if "four" in key:img.putpixel((1,2),(39,54,64,254))
                img.save(path)
                files[key]=sha(path)
            result=evidence.group(folder,files)
            self.assertEqual((result["source_count"],result["pixel_distinct"],result["presentation_count"]),(6,2,5))
            self.assertEqual(sum(len(g['sources'])for g in result["groups"]),6)
            files[key]="0"*64
            with self.assertRaises(Problem):evidence.group(folder,files)


class ReachSites(unittest.TestCase):
    def test_role_order_and_in_range_mismatch(self):
        from tools.review.integration import transfer_reaches,check_reaches
        data=dict(points=[3,4],surface=[9,10,11],id="Wrist")
        reverse=dict(points=[1],surface=[0,2,5],id="Heel")
        config=dict(contacts=[dict(parts=["Skin","Cuff"],reach=[data],id="Upper"),
                              dict(parts=["Shoe","Skin"],reach=[reverse],id="Lower")])
        role=dict(body_skin="Skin")
        mapping=np.array([0,-1,1,2,3,4])
        transfer_reaches(dict(integration=role),config,mapping)
        self.assertEqual((data["points"],data["surface"]),([2,3],[9,10,11]))
        self.assertEqual((reverse["points"],reverse["surface"]),([1],[0,1,4]))
        self.assertEqual(check_reaches(role,config,mapping,5),dict(rows=2,vertices=5,matched=True))
        with self.assertRaises(Problem):
            transfer_reaches(dict(integration=role),config,mapping)
        data["points"]=[3,4]
        with self.assertRaises(Problem):
            check_reaches(role,config,mapping,5)
        with self.assertRaises(Problem):
            check_reaches(dict(body_skin="Skin"),config,mapping,4)

    def test_cut_site_does_not_partly_remap(self):
        from tools.review.integration import transfer_reaches
        plan=dict(integration=dict(body_skin="Skin"))
        a=dict(points=[2],surface=[1],id="Keep")
        b=dict(points=[1],surface=[2],id="Lost")
        cfg=dict(contacts=[dict(id="Pair",parts=["Skin","Other"],reach=[a,b])])
        with self.assertRaises(Problem):
            transfer_reaches(plan,cfg,[0,-1,1])
        self.assertEqual(a["points"],[2])
        self.assertNotIn("source_reaches",plan["integration"])


class SockPassages(unittest.TestCase):
    def test_open_toes_keep_side_when_feet_cross(self):
        keys=["ShoeOff","SoleLower_L","SoleRaise_L","SoleLower_R","SoleRaise_R"]
        p=np.array([[.09,.05,-.11],[.08,.06,-.01],[.08,.09,.03],
                    [-.09,.07,-.11],[-.08,.08,-.01],[-.08,.11,.03],[.09,1.,0.]])
        piece=SimpleNamespace(targets=keys,node=7)
        g=SimpleNamespace(parts={"Skin":[piece]},surface=lambda _: (p,None),
                          transform_for=lambda *args:None)
        from unittest.mock import patch
        spec=dict(sole_surfaces=["Skin"],affected=["Skin","Knit"],hide=["Boot"],
                  socks=["Knit"],transition_m=[.14,.21])
        selects=footwear.supports(g,spec)
        calls=[]
        def placed(asset,name,view,extra,**options):
            calls.append(extra.copy())
            q=p.copy()
            q[:,0]*=-1.
            q[:6,1]-=.06*extra["ShoeOff"]
            q[:3,1]+=.02*extra.get("SoleRaise_L",0.)
            q[3:6,1]-=.02*extra.get("SoleLower_R",0.)
            return q
        with patch.object(footwear,"evaluate",side_effect=placed):
            measurement=footwear.adjust(g,spec,({},{}),[0.,0.],0.,selection=selects)
        self.assertEqual(measurement["original_mm"],[-10.,10.])
        self.assertEqual(measurement["after_mm"],[0.,0.])
        self.assertEqual(len(calls),3)
        self.assertAlmostEqual(measurement["weights"]["SoleRaise_L"],.5)
        self.assertAlmostEqual(measurement["weights"]["SoleLower_R"],.5)
        for bad in ([],["Knit"],["Skin","Skin"]):
            with self.assertRaises(Problem):
                footwear.supports(g,dict(spec,sole_surfaces=bad))

    def test_closed_socks_retain_original_contact(self):
        g=SimpleNamespace(parts={side:[SimpleNamespace(targets=["SoleLower_"+side,"SoleRaise_"+side])]
                                 for side in "LR"})
        selected=footwear.supports(g,dict(socks=["R","L"]))
        self.assertEqual(selected["L"],[("L",slice(None))])
        self.assertEqual(selected["R"],[("R",slice(None))])

    def test_high_shaft_preserves_feet_and_the_opposite_leg(self):
        from tools.geometry.heel_support import transfer
        points=np.array([[.06,0.,.09],[.07,0.,.26],[-.08,.05,.255],[-.07,0.,.42]])
        names=["foot_l","calf_l","foot_r","calf_r"]
        w=np.eye(4)[[0,0,2,2]]
        v=transfer(points,w,names,[.16,.25,.32,.37],.8)
        np.testing.assert_allclose(v,[[1,0,0,0],[.2,.8,0,0],[0,0,.2,.8],[0,0,1,0]])
        np.testing.assert_allclose(v.sum(1),w.sum(1))
        with self.assertRaises(Problem):transfer(points,w,names,[.16,.25,.19,.36],.8)

    def test_high_heel_plane_matches_body_restore_not_the_unshod_measurement(self):
        from tools.geometry.heel_support import plane,PROPERTY
        plan=dict(integration=dict(body_skin="Base",footwear=dict(sole_surfaces=["Base"],transition_m=[.16,.27])),
                  form=dict(body=dict(weights={"Base":{"RestoreFeet":1.}})))
        def restore(part,values,normals):
            self.assertEqual(values,{"RestoreFeet":1.})
            return np.array([[0.,.068,0.],[0.,.1,0.]]),None
        g=SimpleNamespace(nodes=[{}],parts={"Base":["one"]},sample=restore)
        self.assertEqual(plane(g,plan,0.),0.)
        g.nodes=[dict(extras={PROPERTY:.068})]
        self.assertEqual(plane(g,plan,0.),.068)
        g.nodes=[dict(extras={PROPERTY:.076})]
        with self.assertRaises(Problem):plane(g,plan,0.)

    def test_supported_foot_can_still_cut_a_stocking(self):
        from tools.review.wardrobe import intersections,OpenSole
        class Tree:
            def __init__(self,name,conflict=None):
                self.name=name
                self.conflict=conflict
            def overlap(self,other):
                return [(0,1)] if other.name==self.conflict else []
        names=("Skin","Ink","Knit_L","Knit_R")
        native={n:Tree(n)for n in names}
        exchange={n:Tree(n)for n in names}
        native["Knit_R"].conflict="Skin"
        exchange["Knit_R"].conflict="Ink"
        pairs=intersections(names[2:],native,exchange)
        self.assertEqual(len(pairs),8)
        self.assertEqual({k for k,n in pairs.items()if n},{"native/Knit_R/Skin","glb/Knit_R/Ink"})
        test=SimpleNamespace(results={},tolerance=.65)
        row={"floor_mm":[0.,0.],"shoes_off":{"original_mm":[.1,.1],"after_mm":[0.,0.]}}
        detail={"contacts":{"off/"+key:dict(peak=n)for key,n in pairs.items()},"tests":{}}
        OpenSole.finish(test,"Balance",[row],detail)
        self.assertFalse(detail["tests"]["open_footwear"])
        for item in detail["contacts"].values():
            item["peak"]=0
        OpenSole.finish(test,"Balance",[row],detail)
        self.assertTrue(detail["tests"]["open_footwear"])
        self.assertEqual(test.results["Balance"]["pair_count"],8)
        with self.assertRaises(Problem):
            intersections(names[2:],native,{"Skin":exchange["Skin"]})

    def test_first_open_then_closed_and_between_stations(self):
        from tools.review.integration import sock_passages
        shoe=dict(socks=["Knit"],floor_profile=[[-.1,.04],[0,.06],[.1,.04]])
        route=dict(id="Heel",shell=["Knit"],path_m=[[.075,0,.18],[.075,0,.033]])
        other=dict(id="Arm",shell=["Sleeve"],path_m=[[0,0,1],[0,0,0]])
        note=dict(id="Covered",shell=["Knit"],path_note="발끝까지 밀폐된 한 겹")
        plan=dict(integration=dict(footwear=shoe),quality=dict(fits=[route,other,note]))
        risk,=sock_passages(plan)
        self.assertTrue(risk["review"])
        self.assertEqual(risk["margin_mm"],-27.)
        route["path_m"]=[[.075,0,.18],[.075,0,.09],[.075,-.088,.07]]
        self.assertFalse(sock_passages(plan)[0]["review"])
        for dirs in ((-.12,.12),(.12,-.12)):
            route["path_m"]=[[.075,y,.052] for y in dirs]
            result,=sock_passages(plan)
            self.assertEqual(result["margin_mm"],-8.)
            self.assertTrue(result["review"])
        shoe["socks"]=[]
        self.assertEqual(sock_passages(plan),[])


class PrepareDelivery(unittest.TestCase):
    def test_only_the_checked_job_is_published(self):
        from unittest.mock import patch
        from tools.review import integration
        path=Path("projects/Actor/Actor_job")
        with patch.object(integration,"job",return_value=path), \
             patch.object(integration,"read",return_value={"integration":{"motion":"active"}}), \
             patch("scripts.outputs.grouped",return_value=True), \
             patch("scripts.outputs.collect") as collect, \
             patch("scripts.candidates.policy.enabled",return_value=True) as enabled, \
             patch("scripts.candidates.gates.dispatch",return_value=0) as dispatch:
            integration.prepare_delivery(path.name,video=True)
            target,options=dispatch.call_args.args
            self.assertEqual((target,options.action,options.video),(path,"publish",True))
            with self.assertRaises(Problem):
                integration.prepare_delivery("Actor")
            enabled.return_value=False
            with self.assertRaises(Problem):
                integration.prepare_delivery(path.name)
            self.assertEqual(dispatch.call_count,1)
            enabled.return_value=True
            dispatch.return_value=1
            with self.assertRaises(Problem):
                integration.prepare_delivery(path.name)
            collect.assert_not_called()


if __name__=="__main__":
    unittest.main()
