"""전신 시험의 접지, 복귀, 본 분담과 옷 주름을 저장소 안에서 회귀 검사한다."""
import sys
from pathlib import Path
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts import environment
environment.use_library()
import numpy as np
from tools.geometry import articulation, posture_cloth, strides
from tools.review import movement


class Strides(unittest.TestCase):
    def samples(self, name):
        return [strides.gesture(name,k)for k in range(strides.LENGTHS[name]+1)]

    def test_names_timing_and_return(self):
        self.assertEqual(list(strides.LENGTHS),list(movement.WATCH))
        self.assertEqual(sum(strides.LENGTHS[name]+1 for name in strides.PRIMARY),273)
        self.assertEqual(strides.LENGTHS["Yoga"]+1,945)
        for label in strides.LENGTHS:
            rows=self.samples(label)
            self.assertEqual(rows[0],rows[-1])
            with self.assertRaises(ValueError):
                strides.gesture(label,len(rows))
            for row in rows:
                self.assertTrue(all(q.above>=0 for q in row.feet))

    def test_walk_has_support_and_run_has_flight(self):
        for label in ("Walk","Run"):
            samples=self.samples(label)
            contacts=[sum(q.above==0 for q in row.feet)for row in samples]
            self.assertIn(1,contacts)
            self.assertEqual(label=="Run",0 in contacts)
            self.assertEqual(label=="Walk",2 in contacts)
            front=np.array([v.feet[0].forward-v.feet[1].forward for v in samples])
            self.assertGreater(front.max(),.47)
            self.assertLess(front.min(),-.47)
            phase=samples[int(front.argmax())]
            self.assertLess(phase.arms[0].forward,phase.arms[1].forward)

    def test_sit_and_takeoff(self):
        rows=self.samples("SitStand")
        self.assertTrue(all(v.feet==(strides.Foot(),)*2 for v in rows))
        self.assertLess(rows[41].rise,-.44)
        self.assertLess(rows[41].advance,-.4)
        self.assertGreater(rows[55].lean,rows[41].lean+8)
        jump=self.samples("Jump")
        self.assertLess(jump[9].rise,0)
        self.assertGreater(jump[19].rise,.26)
        self.assertLess(jump[28].rise,0)
        self.assertTrue(all(foot.above>0 for v in jump[15:24]for foot in v.feet))
        self.assertTrue(all(foot.above==0 for v in jump[24:]for foot in v.feet))

    def test_shuffle_phases(self):
        q=self.samples("Shuffle")
        self.assertGreater(q[6].feet[1].above,.17)
        self.assertGreater(q[18].feet[0].above,.17)
        self.assertEqual(q[6].feet[0].above,0)
        self.assertLess(q[54].feet[0].yaw*q[66].feet[0].yaw,0)
        self.assertGreater(q[54].side,0.)
        self.assertLess(q[78].side,0.)

    def test_cloth_moves_front_only(self):
        x=np.array([[0.,-.21,.25],[0.,-.23,-.16],[0.,.17,-.11]])
        data=dict(posture_cloth.panels(x,np.zeros(3),1.,{}))
        self.assertEqual(set(data),{"SeatDrape","Advance_L","Advance_R","LeanDrape","Balance_L","Balance_R"})
        self.assertGreater(data["SeatDrape"][1,2],.21)
        for delta in data.values():
            np.testing.assert_allclose(delta[[0,2]],0.,atol=1.e-9)

    def test_support_preserves_weight_and_other_areas(self):
        pairs=list(articulation.transitions())
        names=["pelvis","upperarm_l","upperarm_r","head"]+[src for src,_,_ in pairs]+[dst for _,dst,_ in pairs]
        w=np.zeros((4,len(names)))
        for i,(near,far,d) in enumerate((("pelvis","thigh_l",.7),("thigh_l","calf_l",.2),
                                         ("upperarm_r","lowerarm_r",.81),("head","head",1.))):
            w[i,names.index(near)]+=1.-d
            w[i,names.index(far)]+=d
        pts=np.array([[.12,0,0],[.12,0,-.44],[-.27,0,.25],[0.,0,.9]])
        bones={k:np.zeros(3) for k in names}
        for suffix,s in (("l",1),("r",-1)):
            for part,place in [("thigh",(.12,0.,0.)),("calf",(.12,0.,-.44)),("foot",(.12,0.,-.85)),
                               ("upperarm",(.15,0.,.51)),("lowerarm",(.27,0.,.25)),("hand",(.39,0.,-.01))]:
                bones[part+"_"+suffix]=np.array(place)*[s,1.,1.]
        ids,changed=articulation.reassign(w,names,pts,bones,1.)
        np.testing.assert_array_equal(ids,[0,1,2])
        self.assertTrue((changed>=0).all())
        self.assertTrue(((changed>0).sum(1)<=4).all())
        np.testing.assert_allclose(changed.sum(1),1.)
        self.assertGreater(changed[1,names.index("Support_calf_l")],.97)
        self.assertEqual(changed[1,names.index("Support_calf_r")],0)

    def test_registration_binds_actual_sections_and_keeps_welcome(self):
        bones = ("pelvis","thigh_l","thigh_r","calf_l","calf_r","foot_l","foot_r",
                 "upperarm_l","upperarm_r","lowerarm_l","lowerarm_r",
                 "neck_01","head","clavicle_l","clavicle_r","spine_01","spine_02","spine_03","hand_l","hand_r")
        table = dict(joints={k:dict(bands=[k+"_Ring"])for k in bones},
                     bands={k+"_Ring":{} for k in bones}, clips=[dict(id="Hello",name="Hello")])
        result=strides.register(table)
        self.assertEqual(result["clips"][0]["name"],"Hello")
        self.assertEqual(len(result["clips"]),7)
        for clip in result["clips"][1:]:
            self.assertEqual(set(clip["bands"]),{k+"_Ring"for k in (bones if clip["name"]=="Yoga" else bones[:11])})
            self.assertEqual(clip["samples"],strides.LENGTHS[clip["name"]]+1)
        with self.assertRaisesRegex(ValueError,"중복"):
            strides.register(table)
        table["joints"].pop("thigh_r")
        with self.assertRaisesRegex(ValueError,"thigh_r"):
            strides.register(table)

    def test_signed_clip_integrity(self):
        from tools.review.movement_check import inspect_registration
        rows=[dict(name=k,id=k,samples=v+1,bands=["Band"],
                   cycle=k not in ("Walk","Run"))for k,v in strides.LENGTHS.items()]
        doc={"fps":24,"clips":rows}
        self.assertEqual(sum(inspect_registration(doc).values()),1218)
        for fail in ("missing","timing","wrong_cycle","duplicate"):
            corrupt={**doc,"clips":[row.copy()for row in rows]}
            if fail=="missing":
                corrupt["clips"].pop()
            if fail=="timing":
                corrupt["clips"][3]["samples"]-=1
            if fail=="wrong_cycle":
                corrupt["clips"][0]["cycle"]=True
            if fail=="duplicate":
                corrupt["clips"].append(rows[-1])
            with self.assertRaises(ValueError):
                inspect_registration(corrupt)

    def test_manual_inspection_links_use_measured_frame_numbers(self):
        from tools.review.confirmation import views_for, _anchor
        length=strides.LENGTHS["Jump"]
        rows=[dict(frame=i+1,bend=[10.,10.],floor_mm=[0.,0.])for i in range(length+1)]
        rows[18]["floor_mm"]=[201.,200.]
        rows[20]["floor_mm"]=[0.,500.]
        rows[34]["bend"]=[50.,77.]
        marks=views_for("Jump",rows,length)
        self.assertEqual([m[1]for m in marks],[19,35])
        self.assertIn("Showroom.html#Jump/19/45/both/bones",_anchor("Jump",19,"정점",45,True))
        with self.assertRaises(ValueError):
            views_for("Jump",rows[1:]+[rows[-1]],length)

    def test_measurements_come_from_real_clip_bands(self):
        from tools.review.confirmation import _peaks
        def outcome(sample,lo,hi):
            return dict(trial=dict(kind="clip",name="Walk",sample=sample),
                        values={"band/lowerarm_l":{"surface":dict(
                            length=[lo,1.,1.2,hi],max_change_mm=4.,compression=0,stretch=2,
                            area_alerts=1,collapsed=False)}})
        result=_peaks(dict(samples=[outcome(12,.9,1.8),outcome(3,.55,1.3)]))
        self.assertEqual(result["Walk"]["low"]["frame"],4)
        self.assertEqual(result["Walk"]["high"]["frame"],13)
        self.assertEqual(result["Walk"]["high"]["longest"],1.8)

    def test_gaze_budget_accounts_for_head_roll_and_each_pupil(self):
        from tools.geometry.yoga import focus_demand, focus_range
        x=.166041
        axes=[(s*x,-np.sqrt(1-x*x),0.) for s in (1,-1)]
        limits=dict(left=14.,right=14.,up=8.,down=8.)
        raw=[abs(h) for h,_ in focus_demand(axes,4.282,6.8)]
        self.assertGreater(max(raw),14.)
        extent=focus_range(axes,limits,4.282,6.8)
        self.assertGreater(extent[0],4.)
        rows=list(focus_demand(axes,*extent))
        self.assertEqual(len(rows),194)
        self.assertTrue(all(abs(x)<14 and abs(y)<8 for x,y in rows))
        centered=[(0.,-1.,0.)]*2
        self.assertEqual(focus_range(centered,limits,7.8,6.8),(7.8,6.8))
        with self.assertRaises(ValueError):
            focus_range(axes,dict(limits,right=6.),4.,6.)

    def test_yoga_sections_and_neck_axes(self):
        from tools.geometry.yoga import PROGRAM, marks, posture, focus_path, TOTAL
        cues=list(marks())
        self.assertEqual((len(PROGRAM),len(cues),TOTAL),(21,21,944))
        self.assertEqual([x["id"]for x in cues[:6]],["bow","extend","tilt_l","tilt_r","look_l","look_r"])
        for a in cues:
            step,f=posture(a["frame"]-1)
            self.assertEqual(a["id"],step.key)
            self.assertAlmostEqual(f,.5)
        self.assertEqual(cues[0]["start"],1)
        self.assertEqual(cues[-1]["end"],945)
        for left,right in zip(cues,cues[1:]):
            self.assertEqual(left["end"],right["start"])
        values=[focus_path(i/96.,6.,6.) for i in range(97)]
        self.assertEqual(len([v for v in values if v[2]==1.]),77)
        self.assertGreater(max(v[0] for v in values),5.)
        self.assertLess(min(v[0]for v in values),-5.)
        self.assertTrue(all(v[2]==1. for v in values if v[0]or v[1]))

    def test_station_between_existing_rings_cannot_escape(self):
        from tools.review.limb_guard import segments,compress,summarize
        self.assertEqual(sum(n for k,n in segments().values()),229)
        # 기존 두 고리를 중립으로 둔 채 한참 아래 4번째 지점에서만 중심선이 빠지는 예
        baseline={"calf_l":[(25.,80.)for _ in range(21)]}
        changed={"calf_l":baseline["calf_l"].copy()}
        changed["calf_l"][4]=(-23.8,None)
        changed["calf_l"][6]=(9.,32.)
        plain=summarize(baseline,baseline)
        failure=summarize(baseline,changed)
        self.assertFalse(failure["calf_l"]["inside"])
        self.assertTrue(plain["calf_l"]["inside"])
        self.assertAlmostEqual(failure["calf_l"]["chord"][0],.4)
        bad=compress([dict(frame=1,profile=plain),dict(frame=55,profile=failure)])["calf_l"]
        self.assertEqual((bad["near"]["station"],bad["thin"]["station"],bad["escape"]),(4,6,[55]))

    def test_spatial_hinge_reaches_calf_and_elbow(self):
        from tools.geometry.joint_envelope import section
        joints=np.array([(0.,0.,1.),(0.,0.,0.),(0.,0.,-1.)])
        coordinates=np.array([[0.,0.,y] for y in (.35,0.,-.25)])
        for kind in ("calf","lowerarm"):
            w,f=section(coordinates,*joints,kind)
            np.testing.assert_allclose(w,np.eye(3))
            np.testing.assert_allclose(f,[1.,1.,1.])
            r=np.array([[0.,.05,y]for y in np.linspace(.4,-.4,1000)])
            new,_=section(r,*joints,kind)
            self.assertTrue((new>=0).all())
            np.testing.assert_allclose(new.sum(1),1.)
            self.assertLess(abs(np.diff(new,axis=0)).max(),.02)

    def test_palm_rotation_reaches_each_finger(self):
        from tools.review.yoga_check import hand_residual
        rest=np.stack([np.eye(4) for _ in range(4)])
        rest[1:,0,3]=(.05,.075,.093)
        q=np.eye(4)
        q[:3,:3]=[[0.,-1.,0.],[1.,0.,0.],[0.,0.,1.]]
        q[:3,3]=[-.1,.03,.5]
        moved=q@rest
        digits=[1,2,3]
        np.testing.assert_allclose(hand_residual(rest,moved,0,digits),(0.,0.),atol=1.e-5)
        # 손바닥과 첫 마디의 법선은 그대로 두고 마지막 마디에만 보상 회전을 넣는다.
        moved[3,:3,:3]=np.eye(3)
        offset,angle=hand_residual(rest,moved,0,digits)
        self.assertAlmostEqual(offset,0.)
        self.assertAlmostEqual(angle,90.)
        moved[2,2,3]-=.031
        self.assertAlmostEqual(hand_residual(rest,moved,0,digits)[0],31.)

    def test_brows_must_move_relative_to_skull(self):
        from tools.review.yoga_check import brow_travel
        samples=[]
        for x,y in [(-.1,.06),(0.,0.),(.1,.08),(-.04,.1)]:
            samples.append(dict(aim=[x,y,1.],eyes={s:dict(brow_mm=[8.*y+1.,4.*y+sign*x])
                            for s,sign in (("L",1.),("R",-1.))}))
        result=brow_travel(samples)
        self.assertAlmostEqual(result["R"]["inner_mm"],.8)
        self.assertAlmostEqual(result["L"]["tail_mm"],.2)
        self.assertAlmostEqual(result["R"]["tail_mm"],.2)
        for item in samples:
            item["eyes"]["R"]["brow_mm"][0]=1.
            item["eyes"]["R"]["brow_mm"][1]=item["eyes"]["L"]["brow_mm"][1]
        bad=brow_travel(samples)
        self.assertLess(bad["R"]["tail_mm"],0.)
        self.assertAlmostEqual(bad["R"]["inner_mm"],0.)

    def test_film_excludes_yoga_and_uses_distinct_greeting_lengths(self):
        from tools.review import film, lineup
        for length in (49,61):
            def track(n):
                return dict(frames=[dict(hip_mm=[0,i,0]) for i in range(n)])
            table={k:track(n+1) for k,n in strides.LENGTHS.items()}
            table["MyHello"]=track(length)
            report=dict(movements=table)
            chapters,frames=film.timing(report)
            self.assertEqual([c["name"]for c in chapters],
                             ["Orbit","Walk","SitStand","Run","Jump","Shuffle","Hello"])
            self.assertEqual([c["start"]for c in chapters],[0,144,228,313,385,428,525])
            self.assertEqual(len(frames),600)
            self.assertTrue(all(f["rest"] for f in frames[:144]))
            self.assertFalse(any(f["rest"] or f["clip"]=="Yoga"for f in frames[144:]))
            self.assertEqual([f["frame"]for f in frames[144:228]],list(range(28))*3)
            self.assertEqual([f["frame"]for f in frames[313:385]],list(range(18))*4)
            self.assertEqual(frames[-1]["frame"],length-1)
            self.assertEqual(frames[143]["yaw"],360.)
            cues=lineup.keyframes(report)
            self.assertEqual(len(cues["Yoga"]),21)
            self.assertEqual(sum(map(len,cues.values())),45)
            self.assertEqual(cues["Hello"][0]["clip"],"MyHello")

    def test_face_timeline_crosses_eyes_brows_and_mouth(self):
        from tools.review.film import TOTAL,face_values
        from tools.geometry import expressions
        limits=dict(up=8,down=8,left=14,right=14)
        pack=expressions.prepare(dict(gaze=dict(limits_deg=limits)),dict(L={},R={}),
                                 {k:True for k in expressions.MOUTH})
        q=np.asarray([face_values(pack,i)for i in range(TOTAL)])
        self.assertTrue(np.all(np.isfinite(q)))
        self.assertTrue((abs(q[:,:2])<=[14,8]).all())
        self.assertTrue((abs(q[:,4:8])<=1.).all())
        self.assertTrue(((q[:,8:]>=0.)&(q[:,8:]<=1.)).all())
        self.assertTrue(np.any((q[:,2]==0.)&(q[:,3]==1.)))
        self.assertTrue(np.any((q[:,2]==1.)&(q[:,3]==1.)))
        self.assertGreater(np.ptp(q[:,4]),1.)
        self.assertGreater(np.ptp(q[:,8+pack["order"].index("open")]),.9)
        self.assertGreater(np.ptp(q[:,8+pack["order"].index("smile")]),.9)

    def test_two_leg_cloth_does_not_drop_support_on_export(self):
        labels=["pelvis","thigh_l","thigh_r","SkirtSwing","Support_thigh_l","Support_thigh_r"]
        # 골반·기울기와 좌우 허벅지에 연결된 한 주름의 여섯 가지 영향.
        base=np.array([[.03,.37,.36,.24,0.,0.],[1.,0.,0.,0.,0.,0.]])
        mixed=base.copy()
        mixed[0]=[.03,.19,.18,.24,.18,.18]
        with self.assertRaisesRegex(ValueError,"가중치"):
            articulation._compact(base,mixed,labels)
        indices,new=articulation.garment_weights(base,labels,.18)
        np.testing.assert_array_equal(indices,[0])
        self.assertAlmostEqual(new.sum(),1.)
        self.assertEqual(np.count_nonzero(new),4)
        np.testing.assert_allclose(new[0,:4],[.03+.73*.82,.37*.18,.36*.18,.24])
        self.assertFalse(np.any(new[:,4:]))
        with self.assertRaises(ValueError):
            articulation.garment_weights(base,labels,1.2)

    def test_sleeve_keeps_seam_and_lifts_the_midsection(self):
        names=["spine_03","upperarm_l","lowerarm_l","hand_l","upperarm_r"]
        origin={"upperarm_l":np.array([.1,0.,1.1]),"lowerarm_l":np.array([.2,0.,.9])}
        p=np.array([[.1,0.,1.1],[.15,0.,1.],[.17,0.,.92],[.19,0.,.9]])
        w=np.array([[1.,0.,0.,0.,0.],[.6,.4,0.,0.,0.],[.25,.2,.55,0.,0.],[0.,0.,.9,.1,0.]])
        after=articulation.sleeve_follow(w,names,p,origin,"l",3.9)
        np.testing.assert_allclose(after.sum(1),1.)
        np.testing.assert_allclose(after[[0,3]],w[[0,3]])
        np.testing.assert_allclose(after[:,2:],w[:,2:])
        self.assertGreater(after[1,1],.8)
        with self.assertRaises(ValueError):
            articulation.sleeve_follow(w,names,p,origin,"l",-1.)

    def test_pleats_follow_side_and_return(self):
        points=np.array([[.21,-.08,-.1],[-.21,-.08,-.1],[0.,-.2,.5]])
        origin=np.zeros(3)
        extra=dict(posture_cloth.relief(points,origin,1.,{"relief":{"coat":1.}},outer=False))
        self.assertGreater(extra["Flare_L"][0,0],0.)
        self.assertLess(extra["Flare_R"][1,0],0.)
        np.testing.assert_allclose(extra["Flare_L"][1],0.)
        np.testing.assert_allclose(extra["Flare_R"][0],0.)
        for delta in extra.values():
            np.testing.assert_allclose(delta[2],0.)
        q=np.array([[0.,-.2,-.18],[.16,-.2,-.18],[0.,.2,-.18]])
        a=dict(posture_cloth.panels(q,origin,1.,{}))["SeatDrape"]
        b=dict(posture_cloth.panels(q,origin,1.,{"lap_fold":.055}))["SeatDrape"]
        self.assertGreater(a[0,2]-b[0,2],.05)
        self.assertLess(a[1,2]-b[1,2],.001)
        self.assertGreater(b[2,2],a[2,2])

    def test_hip_refine_preserves_support_and_weight(self):
        names=["pelvis","thigh_l","thigh_r","Support_thigh_l","Support_thigh_r"]
        w=np.array([[.14,.85,0.,.01,0.],[.14,0.,.85,0.,.01],[.04,.46,.5,0.,0.],[.4,0.,0.,.6,0.]])
        edit=articulation.hip_refine(w,names,.28)
        np.testing.assert_allclose(edit.sum(1),1.)
        self.assertGreater(edit[0,1],w[0,1])
        self.assertAlmostEqual(edit[0,1],edit[1,2])
        self.assertFalse((edit<0).any())
        np.testing.assert_allclose(edit[:,3:],w[:,3:])
        np.testing.assert_allclose(edit[3],w[3])
        with self.assertRaises(ValueError):
            articulation.hip_refine(w,names,1.2)

    def test_assembly_cannot_assign_hip_after_candidate(self):
        from types import SimpleNamespace
        # 새 조립 호출에만 분담률을 적으면 선발 당시와 다른 가중치를 갖게 된다.
        with self.assertRaisesRegex(ValueError,"후보 생성 전"):
            articulation.distribute(SimpleNamespace(rig={}),{"hip_transfer":.28})

    def test_manual_fit_and_motion_can_share_leg_weights(self):
        from tools.geometry.drape_transfer import correction,compress_offsets
        v=np.array([[-.1,-.125,-.105],[.1,-.125,-.105],[0.,-.14,-.14],[0.,0.,.1]])
        weights=np.array([[0.,.68],[.68,0.],[.336,.336],[0.,0.]])
        pivots=np.array([[.07,0.,0.],[-.07,0.,0.]])
        samples=[]
        for degrees in np.sin(np.linspace(0,np.pi,37))**2*85.:
            def turn(d):
                s,c=np.sin(np.radians(d)),np.cos(np.radians(d))
                return np.array([[1.,0.,0.],[0.,c,s],[0.,-s,c]])
            angles=np.array([turn(degrees),turn(degrees*.94)])
            def effect(x):
                return sum(w[:,None]*((x-p)@(m.T-np.eye(3)))for p,m,w in zip(pivots,angles,weights.T))
            d=correction(v,pivots,angles,weights,.025)
            np.testing.assert_allclose(v+d+effect(v+d),v+.025*effect(v),atol=1.e-8)
            np.testing.assert_allclose(d[-1],0.)
            samples.append(d)
        reconstructed=np.zeros_like(samples)
        for gain,shape in compress_offsets(samples,.001):
            self.assertTrue(np.all((gain>=0.)&(gain<=1.)))
            np.testing.assert_allclose(gain[[0,-1]],0.)
            reconstructed+=gain[:,None,None]*shape
        self.assertLess(np.max(np.linalg.norm(samples-reconstructed,axis=2)),.00101)
        with self.assertRaises(ValueError):
            correction(v,pivots,angles,weights,-.1)
        # 반 바퀴 회전에서 중립과 정확히 절반씩 섞이면 단면이 접힌다.
        with self.assertRaisesRegex(ValueError,"단면"):
            correction(v,pivots,[turn(180.),turn(180.)],np.full((4,2),.25),0.)

    def test_posterior_fold_preserves_each_side_of_contact_plane(self):
        from tools.geometry import flexion
        angle=np.radians(105.)
        points=np.array([[0.,.052,-.045],[0.,.045,.045],[0.,-.045,.01],[0.,.046,.25]])
        self.assertLess(np.cos(angle/2)*points[1,2]-np.sin(angle/2)*points[1,1],0.)
        goal,gain=flexion.folded(points,angle,1.)
        self.assertTrue(goal[0,2]<0<goal[1,2])
        np.testing.assert_allclose(gain,[1.,1.,0.,0.])
        scaled,weight=flexion.folded(.72*points,angle,.72)
        np.testing.assert_allclose(scaled,.72*goal)
        np.testing.assert_allclose(weight,gain)
        # 뒤쪽 두 면의 간격을 보존하고, 정중앙과 원래 꺾이지 않은 바깥쪽은 고정한다.
        q=flexion.channel([0.,42.,56.,86.,94.,109.])
        values=np.array(list(q.values()))
        np.testing.assert_allclose(values.sum(0),[0.,0.,14/19,1.,1.,1.])
        self.assertTrue(((values>0).sum(0)<=2).all())
        with self.assertRaises(ValueError):
            flexion.channel([float("nan")])
        for side in ("l","r"):
            p=np.array([[0.,0.,.35],[0.,0.,0.],[0.,.03,-.35]])
            delta=flexion.offsets(points,np.array([[0.,1.,0.],[1.,0.,0.],[0.,0.,1.],[1.,0.,0.]]),
                                  p,side,109,.48)
            self.assertGreater(np.linalg.norm(delta[0]),.01)
            np.testing.assert_allclose(delta[2:],0.)

    def test_lunge_heel_keeps_step_and_symmetry(self):
        from tools.geometry.yoga import body,marks
        for side,back in (("warrior_l",1),("warrior_r",0)):
            f=next(k["frame"]-1 for k in marks()if k["id"]==side)
            before=body(f)
            revised=body(f,rear_heel=26.)
            self.assertEqual(revised.feet[back].pitch,26.)
            self.assertEqual(revised.feet[back].forward,before.feet[back].forward)
            self.assertEqual(revised.feet[1-back],before.feet[1-back])
            self.assertEqual(revised.rise,before.rise)
            with self.assertRaises(ValueError):
                body(f,rear_heel=-1.)

    def test_sagittal_cut_distinguishes_crossings_and_shared_edges(self):
        from tools.review.flexion_plate import section, intersections
        triangles=np.array([[0,1,2],[1,2,3]])
        coords=np.array([[-2.,1.,-1.],[-2.,1.,1.],[2.,1.,-1.],[2.,1.,1.]])
        lines=section(coords,triangles)
        self.assertEqual(len(lines),2)
        self.assertFalse(len(intersections(lines)))
        other=np.array([[[-1.,0.],[-1.,2.]]])
        np.testing.assert_allclose(intersections(np.concatenate((lines,other))),[[-1.,1.]])

    def test_front_hip_and_inward_motion_are_separate(self):
        from tools.geometry import flexion
        turn=flexion._turn(np.array([-1.,0.,0.]),np.radians(80.))
        turn_in=flexion._turn(np.array([0.,1.,0.]),np.radians(15.))
        rotations=np.stack((np.eye(3),turn,turn_in))
        left=flexion.hip_waves(rotations,"l")
        np.testing.assert_allclose(left["Fold"],[0.,1.,0.])
        np.testing.assert_allclose(left["Kick"],[0.,0.,0.])
        self.assertEqual(flexion.hip_waves(turn.T[None],"r")["Kick"][0],1.)
        np.testing.assert_allclose(left["Cross"],[0.,0.,1.])
        np.testing.assert_allclose(flexion.hip_waves(rotations,"r")["Cross"],0.)
        p=np.array([[.034,-.068,-.060],[.047,-.084,.055],[.044,.062,-.08],[.001,-.041,-.189]])
        root=np.zeros(3)
        hip=np.array([.073,0.,-.01])
        knee=hip-[0.,0.,.356]
        w=np.array([[.31,.14],[.17,.17],[.62,.01],[.95,0.]])
        d=flexion.hip_deltas(p,root,hip,knee,w,"l",{})
        self.assertGreater(d["Fold"][0,1],.01)
        np.testing.assert_array_equal(d["Fold"][1:],np.zeros((3,3)))
        s=flexion.hip_deltas(p*1.2,root,hip*1.2,knee*1.2,w,"l",{})
        for key in d:
            np.testing.assert_allclose(s[key],d[key]*1.2,atol=1.e-7)

    def test_equipment_moves_around_a_single_mount(self):
        rule=dict(lift=6.,splay=42.,ceiling=22.)
        self.assertEqual(strides.side_angle(-.08,0.,rule),0.)
        self.assertEqual(strides.side_angle(.025,.2,rule),0.)
        self.assertGreater(strides.side_angle(.22,.4,rule),strides.side_angle(.06,.4,rule))
        self.assertEqual(strides.side_angle(.68,.5,rule),22.)
        with self.assertRaises(ValueError):
            strides.side_angle(.3,.2,dict(rule,ceiling=0.))

    def test_equipment_group_keeps_the_same_triangles_after_export(self):
        group=dict(equipment={"plate":3,"ring":0},clear=["cloth","glove"])
        listed,pairs=posture_cloth.clearance_parts([group])
        self.assertEqual(listed,dict(plate=3,ring=0,cloth=0,glove=0))
        self.assertEqual(len(pairs),4)
        original=np.array([[0,1,2],[3,4,5]])
        exported=np.array([[4,0,3],[1,2,5]])
        indices=np.array([1,3,4,2,0,5])
        np.testing.assert_array_equal(posture_cloth.exposed(original,3),
                                      indices[posture_cloth.exposed(exported,3,indices)])
        for limit in (2,4,6,8):
            with self.assertRaises(ValueError):
                posture_cloth.exposed(exported,limit,indices)
        with self.assertRaises(ValueError):
            posture_cloth.clearance_parts([dict(equipment=group["equipment"],clear=["ring"])])
        rule=dict(lift=5.,splay=50.,rear=6.,ceiling=23.)
        self.assertEqual(strides.side_angle(0.,-.45,rule),6.)
        self.assertEqual(strides.side_angle(.4,-.5,rule),23.)

    def test_balancing_transitions_are_not_skipped_for_equipment(self):
        from tools.geometry.yoga import marks
        control=posture_cloth.balance_frames([0,2,2])
        self.assertEqual(control,sorted(set(control)))
        self.assertEqual(control[:2],[0,2])
        for turn in marks():
            if turn['id'].startswith('balance_'):
                self.assertTrue(set(range(turn["start"]-1,turn["end"]))<=set(control))
        with self.assertRaises(ValueError):
            strides.side_angle(.08,.5,dict(lift=9.,splay=60.,ceiling=30.,lift_start=.7,lift_end=.5))

    def test_underarm_keeps_outer_geometry_and_mirrors(self):
        from tools.geometry.joint_envelope import underarm
        p=np.array([[.1,.01,1.04],[.1,.01,1.04],[.1,.02,.55],[0.,.02,1.05]])
        w=np.array([.9,.2,1.,0.])
        a=np.array([.105,.01,1.09])
        b=np.array([.179,.01,.92])
        v=underarm(p,a,b,w)
        self.assertTrue(v[0,0]>0>v[1,0])
        np.testing.assert_allclose(v[2:],0.)
        mirror=np.array([-1.,1.,1.])
        np.testing.assert_allclose(underarm(p*mirror,a*mirror,b*mirror,w),v*mirror)
        with self.assertRaises(ValueError):
            underarm(p,a,b,w[:-1])

    def test_iris_uv_keeps_each_pole_and_splits_at_one_ring(self):
        from tools.geometry import eyes,ocular_uv
        g=eyes.globe([.04,-.05,1.3],.031,[.042,1.3],[.013,.015],segments=24,rings=13)
        v=ocular_uv.globe(g["points"],g["triangles"],24)
        self.assertTrue(np.all((0.<v)&(v<1.)))
        x,y=(v[:,1:]-v[:,:1]).transpose(1,0,2)
        self.assertGreater(np.min(x[:,0]*y[:,1]-x[:,1]*y[:,0]),0.)
        tri=g["triangles"]
        for i,spot in enumerate((.25,.75)):
            self.assertTrue(np.allclose(v[tri==(len(g["points"])-2+i)],[spot,.5]))
        faces=np.array([[0,1,4,3],[1,2,5,4],[2,0,3,5],[9,10,7,6],[10,11,8,7]])
        uv=ocular_uv.ribbons(faces)
        self.assertLess(uv[:3,:,1].max(),uv[3:,:,1].min())
        self.assertTrue((np.ptp(uv[:,:,0],axis=1)<.56).all())

    def test_back_hair_order_and_anchors(self):
        p=np.array([-.2,-.11,-.09,.02,.08])
        q=posture_cloth.rear_room(p,.0,.82,.01)
        self.assertTrue((np.diff(q)>.17*np.diff(p)).all())
        self.assertGreater(float(q[0]-p[0]),.15)
        self.assertLess(float(q[-1]-p[-1]),.001)
        np.testing.assert_array_equal(posture_cloth.rear_room(p,.6,0.,.1),p)
        for gain in (-.1,1.,np.nan):
            with self.assertRaises(ValueError):
                posture_cloth.rear_room(p,.6,gain,.2)

    def test_long_hair_mixes_without_losing_roots_or_tips(self):
        source=np.eye(5,dtype='f4')[:3]
        q=posture_cloth.share_back(source,[0.,.82,.73],[0.,.5,1.],3,4)
        np.testing.assert_array_equal(q[0],source[0])
        np.testing.assert_allclose(q[1],[0.,.18,0.,.41,.41])
        np.testing.assert_allclose(q[2],[0.,0.,.27,0.,.73])
        np.testing.assert_allclose(q.sum(1),1.)
        np.testing.assert_array_equal(source,np.eye(5)[:3])
        for args in ((.5,.5,3,3),(.5,1.1,3,4),(-.2,.5,3,4)):
            with self.assertRaises(ValueError):
                posture_cloth.share_back(source,*args)

    def test_hair_only_responds_to_backward_arm_relative_to_trunk(self):
        upper=np.array([.14,0.,1.3])
        fore=np.array([.14,0.,1.1])
        a=np.pi/4.
        turn=np.array([[1.,0.,0.],[0.,np.cos(a),-np.sin(a)],[0.,np.sin(a),np.cos(a)]])
        self.assertAlmostEqual(posture_cloth.elbow_sweep(upper,fore,turn.T@turn),0.)
        self.assertAlmostEqual(posture_cloth.elbow_sweep(upper,fore,turn),np.sin(a))
        self.assertLess(posture_cloth.elbow_sweep(upper,fore,turn.T),0.)
        points=[[.14,.15,1.2],[-.14,.15,1.2],[.14,.15,1.52],[.14,-.12,1.2],[.14,.15,.8]]
        d=posture_cloth.swept_offsets(points,upper,fore,.3)
        np.testing.assert_allclose(d[0],[0.,.06,0.])
        np.testing.assert_array_equal(d[1:],np.zeros((4,3)))
        with self.assertRaises(ValueError):
            posture_cloth.elbow_sweep(upper,upper,turn)

    def test_ankle_keeps_neighbouring_weights_and_scale(self):
        from tools.geometry import joint_envelope
        limb=np.array([0.,0.,.35])
        pivot=np.zeros(3)
        p=np.array([[0.,0.,.24],[0.,0.,.04],[0.,0.,0.],[0.,.01,-.03],[0.,-.25,-.086]])
        w=np.array([[1.,0.],[.9,.1],[.6,.4],[.1,.72],[0.,.03]])
        config=dict(share=.7,center=.15,width=.35,slope=-.1)
        q=joint_envelope.ankle(p,w,limb,pivot,**config)
        self.assertGreater(q[2,1],w[2,1])
        np.testing.assert_allclose(q.sum(1),w.sum(1),atol=1.e-7)
        np.testing.assert_array_equal(q[[0,-1]],w[[0,-1]])
        np.testing.assert_allclose(q,joint_envelope.ankle(2.*p,w,2.*limb,pivot,**config))
        self.assertTrue((q>=0.).all())
        with self.assertRaises(ValueError):
            joint_envelope.ankle(p,w,limb,pivot,**dict(config,width=0.))

    def test_ankle_cannot_be_reassigned_after_selection(self):
        from types import SimpleNamespace
        fake=SimpleNamespace(rig={"InitialHinges":'{"Skin":{"calf":{"bias":0.01}}}'})
        with self.assertRaisesRegex(ValueError,"후보 선발"):
            articulation.distribute(fake,{"hinge_fit":{"Skin":{"calf":{"bias":.02}}}})

    def test_active_morph_changes_the_same_registered_band(self):
        from tools.review.limb_guard import MotionBands
        p=np.array([[a,b,h]for h in (.0,.05) for a,b in [(0.,0.),(.1,0.),(.1,.1),(.0,.1)]])
        ids=[5,7,2,3,4,6,0,1,7]
        profile={"clips":[{"name":"Rise","bands":["Knee"]}],"bands":{
            "Knee":{"sections":[{"mesh":"Skin","count":4,"rows":[0,1]}]}}}
        check=MotionBands(profile,"Skin",p,p[ids],ids)
        check.start("Rise")
        check.sample(1,p,p[ids])
        h=p.copy()
        h[4:,2]*=.61
        check.sample(2,h,h[ids])
        result=check.result()
        self.assertFalse(result["passed"])
        self.assertEqual(result["bands"]["Knee"]["native"]["min"],[.61,2])
        self.assertEqual(result["bands"]["Knee"]["glb"]["width"][0],1.)
        self.assertIn("loss",result["failures"]["Knee/glb"]["flags"])
        self.assertEqual(result["max_mm"],0.)
        check.start("Rise")
        check.sample(1,p,p[ids])
        self.assertTrue(check.result()["passed"])
        check.start("Rise")
        check.sample(3,p,p[ids]+.001)
        self.assertIn("Knee/mapping",check.result()["failures"])
        with self.assertRaises(ValueError):
            MotionBands(profile,"Skin",p,p[ids[:-2]],ids[:-2])

    def test_comparison_panel_keeps_side_frame_and_character_clip(self):
        from tools.review.lineup import compact
        profile={"joints":{"calf_l":{"bands":["Left"]},"calf_r":{"bands":["Right"]}}}
        def band(value,frame):
            row={name:[value,frame]for name in ("width","area","min","max")}
            return dict(native=row,glb=row)
        data=dict(passed=True,failures={},frames=23,max_mm=.05,
                  bands={"Left":band(.95,11),"Right":band(1.06,21)})
        out=compact(profile,{"LocalWave":data})
        self.assertEqual(out["Hello"]["clip"],"LocalWave")
        values=out["Hello"]["zones"]["무릎"]["glb"]
        self.assertEqual(values[0],[.95,11,"왼쪽"])
        self.assertEqual(values[-1],[1.06,21,"오른쪽"])
        with self.assertRaises(ValueError):
            compact(profile,{"Run":dict(data,frames=10)})

    def test_inward_support_moves_outer_skin_without_crossing_sides(self):
        from tools.geometry import flexion
        hips=np.array([.074,0.,-.014])
        knee=hips-[0.,0.,.356]
        p=np.array([[.115,0.,-.088],[-.115,0.,-.088],[.096,0.,-.325],[.096,0.,.055],[.01,0.,-.081]])
        w=np.zeros((len(p),2))
        delta=flexion.hip_deltas(p,np.zeros(3),hips,knee,w,"l",dict(open=.021,room=.016))
        self.assertAlmostEqual(delta["Cross"][0,0],.016)
        self.assertGreater(delta["Cross"][-1,0],.018)
        np.testing.assert_array_equal(delta["Cross"][1:4],np.zeros((3,3)))
        np.testing.assert_array_equal(delta["Cross"][:,1:],np.zeros((5,2)))

    def test_switch_key_slots_and_clear_even_if_probe_fails(self):
        from scripts.validation.functional import ClipSlots
        from types import SimpleNamespace as Box
        jump=Box(name="Jump")
        yoga=Box(name="Yoga")
        slot1=Box(target_id_type="KEY",name="one")
        slot2=Box(target_id_type="KEY",name="two")
        tracks=[Box(strips=[Box(action=a,action_slot=s)],mute=False)
                for a,s in ((jump,slot1),(yoga,slot2))]
        animation=Box(action=jump,action_slot=slot1,nla_tracks=tracks)
        item=Box(value=.73)
        keys=Box(name="Skin",key_blocks=[None,item],animation_data=animation)
        class Parent:
            def reset(self):
                pass
            def clip(self,entry):
                if entry.get("stop"):
                    animation.action=jump
                    item.value=1.
                    raise ValueError("trial")
                for k,a,slot in self.animated_keys:
                    if a.name==entry["name"]:
                        k.animation_data.action=a
                        k.animation_data.action_slot=slot
                return dict(prior=item.value,slot=animation.action_slot.name)
        class Inspect(ClipSlots,Parent):
            mode="glb"
            profile={"clips":[{"name":"Jump"},{"name":"Yoga"}]}
            animated_keys=[(keys,jump,slot1)]
            rig=Box(animation_data=None)
            obs={"Body":Box(data=Box(shape_keys=keys))}
        probe=Inspect()
        probe.reset()
        self.assertEqual(len(probe.animated_keys),2)
        self.assertTrue(all(x.mute for x in tracks))
        self.assertEqual(probe.clip({"name":"Jump"})["slot"],"one")
        with self.assertRaisesRegex(ValueError,"trial"):
            probe.clip({"name":"Jump","stop":True})
        self.assertIsNone(animation.action)
        self.assertEqual(probe.clip({"name":"Yoga"}),dict(prior=0.,slot="two",shape_slots=["Skin"]))
        self.assertIsNone(animation.action)
        tracks.append(Box(strips=[Box(action=yoga,action_slot=slot1)],mute=False))
        with self.assertRaisesRegex(ValueError,"둘 이상"):
            Inspect().reset()

    def test_outer_binding_and_twinned_hem_tests(self):
        w=np.array([[1.,0.],[.2,.8],[0.,1.]],dtype="f4")
        t=np.ones_like(w)*.5
        changed=posture_cloth.layer_weights(w,t,[0.,.25,1.])
        np.testing.assert_allclose(changed,[[1.,0.],[.275,.725],[.5,.5]])
        with self.assertRaises(ValueError):
            posture_cloth.layer_weights(w,t,[0.,1.1,1.])
        entry=dict(outside=["Tee","Stitch"],inside=["Kilt","Fold"],fixed=["Waist"])
        spec={"skirts":["Kilt"],"hem_layers":[entry]}
        out=posture_cloth.pair_hems(spec)
        self.assertEqual(out["skirts"],["Kilt","Fold","Tee","Stitch"])
        self.assertEqual(spec["skirts"],["Kilt"])
        names,pairs=posture_cloth.clearance_parts(out["clearance_pairs"])
        self.assertIn(("Stitch","Waist"),pairs)
        self.assertIn(("Tee","Fold"),pairs)
        self.assertEqual(len(pairs),6)
        for bad in (dict(spec,outer=["Tee"]),dict(spec,hem_layers=[entry,entry])):
            with self.assertRaises(ValueError):
                posture_cloth.pair_hems(bad)

    def test_jaw_recovery_preserves_row_order(self):
        from tools.geometry.ocular_rig import jaw_levels
        h=np.linspace(0.,35.,501)
        end=np.clip((33.-h)/10.,0.,1.)
        old=h+8.*end**2*(3.-2.*end)
        self.assertLess(np.min(np.diff(old)),0.)
        fresh=jaw_levels(h,8.,5.,12.,23.,33.)
        self.assertGreater(np.min(np.diff(fresh)/np.diff(h)),.249)
        self.assertAlmostEqual(fresh[0],h[0])
        self.assertAlmostEqual(fresh[-1],h[-1])
        self.assertAlmostEqual(fresh[200]-h[200],8.)
        with self.assertRaises(ValueError):
            jaw_levels(h,15.,5.,12.,23.,33.)

    def test_sleeve_clearance_matches_both_panels_and_sides(self):
        from tools.geometry.joint_envelope import sleeve_clearance
        points=np.array([[3.,1.,7.],[-3.,1.,7.],[3.,-4.,7.]])
        margin=sleeve_clearance(points,[3.,1.,7.],[1.,1.,2.],.1)
        np.testing.assert_allclose(margin[:2],[.1,.1])
        self.assertLess(margin[2],1.e-8)
        np.testing.assert_allclose(sleeve_clearance(points*2,[6.,2.,14.],[2.,2.,4.],.2),2.*margin)
        with self.assertRaises(ValueError):
            sleeve_clearance(points,[3.,1.,7.],[1.,0.,2.],.1)

    def test_oblique_volume_is_local_and_symmetric(self):
        from tools.geometry.face_volume import relief
        p=np.array([[0.,140.,111.],[72.,119.,84.],[-72.,119.,84.],[46.,160.,80.],
                    [48.,94.,77.],[35.,40.,72.],[67.,121.,-60.],[92.,202.,74.]])
        cheek=dict(mouth_z_m=.1,eye_z_m=.16,iris_dx_m=.049,mid_x_m=0.)
        eye=dict(c=[45.,52.],r=38.,z=160.)
        np.testing.assert_array_equal(relief(p,cheek,eye),0.)
        target=relief(p,cheek,eye,cheek_forward=.1,jaw_width=.08)
        np.testing.assert_array_equal(target[[0,3,5,6,7]],np.zeros((5,3)))
        self.assertGreater(target[1,2],2.)
        self.assertGreater(target[4,0],0.)
        np.testing.assert_allclose(target[1],target[2]*[-1.,1.,1.])
        with self.assertRaises(ValueError):
            relief(p,cheek,eye,arch_width=float("nan"))

    def test_depth_only_protects_frontal_width_and_lower_jaw(self):
        from tools.geometry.face_volume import relief
        cheek=dict(mouth_z_m=.1,eye_z_m=.16,iris_dx_m=.049,mid_x_m=0.)
        eye=dict(c=[45.,52.],r=38.,z=160.)
        grid=np.mgrid[-100:101:5,70:200:5,20:120:5].reshape(3,-1).T.astype(float)
        delta=relief(grid,cheek,eye,depth_only=True,cheek_forward=.068,oral_side=.065)
        x,y,z=grid.T
        np.testing.assert_array_equal(delta[:,:2],0.)
        np.testing.assert_array_equal(delta[(y<=100)|(y>=160)|(np.abs(x)<20)],0.)
        np.testing.assert_array_equal(delta[np.arctan2(abs(x),z)>=1.14],0.)
        self.assertGreater(delta[:,2].max(),1.)
        np.testing.assert_allclose(delta.reshape(41,-1),delta.reshape(41,-1)[::-1])
        for extra in ("jaw_width","cheek_width","arch_width","chin_side"):
            with self.assertRaisesRegex(ValueError,"턱끝"):
                relief(grid,cheek,eye,depth_only=True,**{extra:.02})
        with self.assertRaises(ValueError):
            relief(grid,cheek,eye,depth_only="false")

    def test_profile_recheck_card_keeps_half_degree_angle(self):
        from tools.review.confirmation import _notes
        html=_notes([dict(problem="코 밑",treatment="윤곽",check="사선",label="face",angle=-52.5,frame=0)])
        self.assertIn('Showroom.html#face/-52.5/neutral/worn',html)

    def test_partial_iris_cover_at_open_eye(self):
        from tools.review.iris_track import front_gap
        sclera=np.array([[[.3,-1.,.4],[1.4,-1.,.4],[.3,1.,.4]]])
        samples=np.array([[0.,0.,0.],[.6,0.,0.],[-.6,0.,0.]])
        np.testing.assert_allclose(front_gap(sclera,samples),[0.,.4,0.])
        np.testing.assert_allclose(front_gap(sclera[:,::-1],samples),[0.,.4,0.])
        np.testing.assert_array_equal(front_gap(sclera-[0.,0.,1.],samples),0.)
        np.testing.assert_array_equal(front_gap(sclera+[6.,0.,0.],samples),0.)

    def test_blink_and_wink_do_not_swap_anatomical_sides(self):
        from tools.review.iris_track import events
        rows=lambda xs:dict(samples=[dict(blink=x)for x in xs])
        t=dict(eyes=dict(L=rows([0.,1.,1.,0.,1.,1.,.55,0.]),R=rows([0.,1.,1.,0.,.05,.04,.07,0.])))
        self.assertEqual(events(t),[("깜빡임 2",1),("왼눈 윙크 5",4),("다시 뜸 8",7)])
        t["eyes"]["L"],t["eyes"]["R"]=t["eyes"]["R"],t["eyes"]["L"]
        self.assertEqual(events(t)[1],("오른눈 윙크 5",4))

    def test_ink_lip_step_is_independent_of_skin(self):
        from tools.review.face_section import rim_profile
        from unittest.mock import patch
        def projected(_g,names,_state,rows,angles):
            lines=np.tile(rows*1.5,(len(angles),1))
            if "rim" in names:
                lines[(angles>=55)&(angles<=60),80:]+=2.5
            return lines
        with patch("tools.review.face_section.outline",side_effect=projected):
            a,b=rim_profile(None,["skin"],"rim",{},dict(eye_z_m=1.5,mouth_z_m=1.42))
        self.assertEqual(a["step_mm"],0.)
        self.assertEqual(b["angle"],55.)
        self.assertEqual(b["step_mm"],2.5)
        self.assertAlmostEqual(b["gap_mm"],.2)

    def test_local_cheek_height_is_not_a_face_width_control(self):
        from tools.geometry.face_volume import relief
        cheek=dict(mouth_z_m=.1,eye_z_m=.17,iris_dx_m=.049)
        eye=dict(c=[45.,37.],r=32.,z=170.)
        z=np.linspace(100.,170.,101)
        p=np.column_stack((np.full_like(z,65.),z,np.full_like(z,82.)))
        for v in [.25,.42,.52]:
            out=relief(p,cheek,eye,depth_only=True,cheek_forward=.06,cheek_level=v,cheek_spread=.18)
            self.assertEqual(np.argmax(out[:,2]),round(v*100))
            np.testing.assert_array_equal(out[:,:2],0.)
        with self.assertRaisesRegex(ValueError,"높이"):
            relief(p,cheek,eye,cheek_spread=0.)

    def test_fixed_lip_columns_are_outside_the_cheek_field(self):
        from tools.geometry.face_volume import relief
        x=np.arange(-90.,91.)
        p=np.column_stack((x,np.full_like(x,119.),np.full_like(x,76.)))
        args=({"mouth_z_m":.1,"eye_z_m":.16,"iris_dx_m":.05},{"r":25.,"c":[44.,50.],"z":160.})
        v=relief(p,*args,depth_only=True,cheek_inner=.78,cheek_forward=.06,oral_side=.015)
        np.testing.assert_array_equal(v[abs(x)<=39],0.)
        self.assertGreater(v[abs(x)>52,2].max(),1.)
        with self.assertRaisesRegex(ValueError,"안쪽"):
            relief(p,*args,cheek_inner=.78)

    def test_original_point_matching_and_locked_width(self):
        from tools.review.face_section import fixed_vertices,fixed_distances
        a=np.array([[-31.,90.,103.],[-32.,111.,104.],[41.,113.,102.],[29.,160.,91.]])
        ids=np.array([1,0,2,3,1])
        np.testing.assert_array_equal(fixed_vertices(a[ids],ids),a)
        cfg=dict(mouth_z_m=.1,eye_z_m=.16,iris_dx_m=.045)
        b=a.copy()
        b[1:3,2]+=1.
        v=fixed_distances(a,a,b,cfg)
        self.assertEqual((v['lower_mm'],v['lateral_mm'],v['protected_mm'],v['changed']),(0.,0.,0.,2))
        b[1,0]+=.5
        b[0,2]-=.3
        v=fixed_distances(a,a,b,cfg)
        self.assertEqual(v['lateral_mm'],.5)
        self.assertAlmostEqual(v['lower_mm'],.3)
        self.assertAlmostEqual(v['protected_mm'],.3)
        grid=a[ids]
        grid[-1,2]+=.2
        with self.assertRaisesRegex(Exception,"UV"):
            fixed_vertices(grid,ids)

    def test_upper_lip_outline_returns_beneath_skin(self):
        from tools.geometry.face_volume import rim_return
        u=np.linspace(-1.,1.,13)
        rows=np.arange(5.)[:,None]
        opts=dict(full=1.,release=3.,center=.25,extra=2.,radius=.3)
        d=rim_return(u,rows,**opts)
        self.assertEqual(d.shape,(5,13))
        np.testing.assert_allclose(d,d[:,::-1])
        self.assertAlmostEqual(d[1,6],.25)
        self.assertGreater(d[1,0],d[1,6])
        np.testing.assert_array_equal(d[3:],0.)
        np.testing.assert_allclose(d[2],d[1]*.5)
        for bad in (dict(release=1.),dict(radius=0.),dict(center=-.01)):
            with self.assertRaises(ValueError):
                rim_return(u,rows,**(opts|bad))

    def test_profile_handles_both_sides_and_pitched_planes(self):
        from tools.review.face_section import trace,dip
        y=np.linspace(-.36,.64,51)
        # 가운데를 안으로 넣은 수직 띠. 표본 사이를 잇는 삼각형도 측정에 포함한다.
        depth=11.-1.25*np.exp(-((y-.14)/.09)**2)
        points=np.array([[x,t,d]for t,d in zip(y,depth)for x in (-3.,5.)])
        tri=np.array([[i,i+1,i+3]for i in range(0,len(points)-2,2)]+
                     [[i+2,i,i+3]for i in range(0,len(points)-2,2)])
        levels=np.linspace(.60,-.32,51)
        out=trace(points,tri,levels,[-45.,0.,45.,90.])
        np.testing.assert_allclose(out[1],3.)
        np.testing.assert_allclose(out[0]-out[2],2.**.5)
        self.assertGreater(dip(out[-1],levels)["mm"],1.22)
        self.assertEqual(dip(out[1],levels)["mm"],0.)
        with self.assertRaises(ValueError):
            trace(points,tri,[30.],[0.])

    def test_oblique_fold_flags_reversal_but_not_straight_profile(self):
        from tools.review.face_section import LEVELS,routing
        line=90.+LEVELS*10.
        def packet(profile):
            part=dict(line=profile.tolist(),angle=45.,dip={})
            return dict(levels=LEVELS.tolist(),poses={"neutral":[part]},reference=[line.tolist()])
        self.assertEqual(routing(packet(line))["turns"],[])
        lower=line.copy()
        lower[20]-=3.
        row=routing(packet(lower))["turns"][0]
        self.assertAlmostEqual(row["turn_height"],.24)
        self.assertAlmostEqual(row["drawing_minus_model_mm"],3.)

    def test_sleeve_loop_matches_its_seam_and_not_the_opposite_end(self):
        from tools.geometry.stitch import join_rows
        p=np.zeros((5,4,3))
        w=np.zeros((5,4,2))
        w[:,:,0]=1.
        t=np.ones((4,3))
        b=np.tile([.3,.7],(4,1))
        join_rows(p,w,t,b,3)
        np.testing.assert_array_equal(p[0],t)
        np.testing.assert_allclose(w[0],b)
        np.testing.assert_allclose(w.sum(2),1.)
        self.assertGreater(p[1,0,0],p[2,0,0])
        self.assertFalse(p[3:].any())
        with self.assertRaises(ValueError):
            join_rows(p,w,t,b,5)

    def test_same_seam_detects_opening_and_follows_reordered_vertices(self):
        from tools.geometry.stitch import Seams
        data=[dict(anchor="Body",piece="Sleeve",pairs=[[1,2],[2,1]])]
        counts=dict(Body=3,Sleeve=3)
        original=Seams(data,counts)
        mapping=dict(Body=[1,0,2],Sleeve=[2,1,0,1])
        exchanged=Seams(data,counts,mapping)
        p=np.eye(3)
        for t in range(3):
            v=dict(Body=p,Sleeve=p[[0,2,1]])
            if t==1:
                v["Sleeve"][1,0]+=.001
            original.inspect(v,t+1)
            exchanged.inspect({k:xyz[mapping[k]]for k,xyz in v.items()},t+1)
        self.assertEqual(original.outcome(),exchanged.outcome())
        self.assertFalse(original.outcome()["passed"])
        self.assertEqual(original.outcome()["seams"]["Body/Sleeve"]["frame"],2)
        with self.assertRaises(ValueError):
            Seams(data,counts,dict(Body=[0,2],Sleeve=[0,1,2]))

    def test_face_orbit_keeps_half_steps_and_loops_without_pause(self):
        from tools.review.face_turn import angle
        yaw=np.array([angle(i)for i in range(360)])
        np.testing.assert_array_equal(yaw[30:103],np.arange(27.,63.5,.5))
        np.testing.assert_array_equal(yaw[-102:-29],-yaw[30:103][::-1])
        np.testing.assert_array_equal(yaw[[0,126,180,234]],(0.,90.,180.,-90.))
        steps=np.diff(np.mod(np.r_[yaw,360.],360.))
        steps=np.where(steps<0.,steps+360.,steps)
        self.assertTrue(np.all((steps>=.49999)&(steps<=1.85)))
        self.assertAlmostEqual(steps[0],steps[-1])
        with self.assertRaises(ValueError):
            angle(360)

    def test_three_quarter_cards_map_exactly_to_half_degree_inspection(self):
        from tools.review.face_section import ANGLES,FINE
        indices=((np.asarray(ANGLES)+90.)*2).astype(int)
        np.testing.assert_array_equal(FINE[indices],ANGLES)
        self.assertEqual(len(FINE),361)
        for degrees in [34.,39.,45.,52.5,60.]:
            self.assertIn(degrees,ANGLES)
            self.assertIn(-degrees,ANGLES)
        np.testing.assert_array_equal(np.diff(FINE),.5)

    def test_oblique_hotspots_are_asymmetric_and_local(self):
        from tools.review.face_sweep import ANGLES,LEVELS,marks
        rows=np.ones((len(ANGLES),len(LEVELS)))*135.
        rows[ANGLES==41.5,:]-=3.*np.exp(-np.square((LEVELS-.32)/.075))
        rows[ANGLES==-56,:]-=2.*np.exp(-np.square((LEVELS-.08)/.06))
        result=marks(rows)
        self.assertEqual(result["cheek"][1]["yaw"],41.5)
        self.assertEqual(result["lip"][0]["yaw"],-56.)
        self.assertEqual(result["socket"][1]["yaw"],45.)
        self.assertAlmostEqual(result["cheek"][1]["level"],.32)
        self.assertGreater(result["lip"][0]["inward_mm"],1.95)
        rows[20,3]=float("nan")
        with self.assertRaisesRegex(Exception,"표본"):
            marks(rows)

    def test_display_precision_and_anatomical_wink(self):
        import base64
        from tools.review.face_sweep import ANGLES,LEVELS,encode,opposite
        r=np.linspace(67.3121,154.2171,len(ANGLES)*len(LEVELS)).reshape(len(ANGLES),-1)
        wire=base64.b64decode(encode(r),validate=True)
        a=np.frombuffer(wire,dtype="<i2").reshape(r.shape)*.01
        self.assertLessEqual(abs(r-a).max(),.0050001)
        with self.assertRaisesRegex(Exception,"범위"):
            encode(r*10)
        wink=dict(look=[.1,.23],blink=[0.,1.],brows=[[.8,.2],[-.2,.4]],mouth={"smile":.78})
        other=opposite(wink)
        self.assertEqual(other["blink"],[1.,0.])
        self.assertEqual(other["look"],[-.1,.23])
        self.assertEqual(other["mouth"],wink["mouth"])
        self.assertEqual(other["brows"][0],wink["brows"][1])
        self.assertEqual(opposite(other),wink)

    def test_finger_profile_keeps_other_digits_and_rejects_invalid(self):
        from tools.geometry.joint_envelope import finger_scale
        self.assertEqual(finger_scale({"thumb":.49,"pinky":.8}),
                         {"thumb":.49,"index":1.,"middle":1.,"ring":1.,"pinky":.8})
        for v in ({"hand":1.},{"pinky":0.},{"thumb":float("nan")}):
            with self.assertRaises(ValueError):
                finger_scale(v)

    def test_hip_window_and_center_preserve_both_sides(self):
        from tools.geometry import flexion
        q=np.stack([flexion._turn(np.array([-1.,0.,0.]),np.radians(v))for v in (0,18,79)])
        default=flexion.hip_waves(q,"l")
        opt=dict(start_angle=9.,full_angle=67.,rear_pad=.009,side_pad=.005,crest_raise=.01)
        values=flexion.hip_waves(q,"l",opt)
        self.assertEqual(default["Fold"][1],0.)
        self.assertGreater(values["Fold"][1],0.)
        self.assertAlmostEqual(values["Fold"][-1],1.)
        p=np.array([[0.,.08,.0],[.12,.01,0.],[-.12,.01,0.]])
        v=[]
        for side,sign in (("l",1),("r",-1)):
            hip=np.array([sign*.07,0.,0.])
            args=(p,np.zeros(3),hip,hip-[0,0,.356],np.zeros((3,2)),side)
            v.append(flexion.hip_deltas(*args,opt)["Fold"]-flexion.hip_deltas(*args,{})["Fold"])
        total=v[0]+v[1]
        self.assertAlmostEqual(total[0,1],.009)
        self.assertAlmostEqual(total[1,0],-total[2,0])
        with self.assertRaises(ValueError):
            flexion.hip_waves(q,"r",dict(start_angle=67.,full_angle=68.))

    def test_plait_rest_mirror_and_reach(self):
        import numpy as np
        from tools.geometry.posture_cloth import plait_angles
        v=np.zeros(3)
        self.assertEqual(plait_angles(v,v,v,1,{}),(0.,0.))
        a=plait_angles([-.22,-.1,0.],v,v,1,{})
        b=plait_angles([.22,-.1,0.],v,v,-1,{})
        self.assertEqual(a[0],b[0])
        self.assertAlmostEqual(a[1],-b[1])
        arm=plait_angles(v,[.1,.4,-.1],[0.,.5,-.1],1,{})
        self.assertGreater(arm[0],a[0])
        self.assertLess(arm[1],0.)
        with self.assertRaises(ValueError):
            plait_angles(v,[np.nan,0.,0.],v,1,{})

    def test_hose_clearance_mirror_and_neutral_bands(self):
        import numpy as np
        from tools.geometry.flexion import leg_surface_range,leg_space
        a=np.array([[.08,-.01,.8],[.08,0.,.45],[.08,.02,.10]])
        p=np.array([[.08,-.09,.73],[.08,-.07,.51],[.11,.02,.17],[.08,.02,.11],[.08,-.07,.62]])
        np.testing.assert_allclose(leg_surface_range(p,a),[1.,1.,0.,0.,0.])
        m=np.array([-1.,1.,1.])
        for side,pair in (("l",np.ones(3)),("r",m)):
            space=leg_space(p*pair,a*pair,side,dict(side=side,upper=.01,ankle=.012))
            self.assertAlmostEqual(space["Fold"][0,1],-.01*np.linalg.norm(a[0]-a[1]))
            self.assertAlmostEqual(space["Ankle"][2,0]*pair[0],.012*np.linalg.norm(a[1]-a[2]))
            np.testing.assert_allclose(space["Ankle"][[0,1,3,4]],0.)
            np.testing.assert_allclose(space["Fold"][1:],0.)
        with self.assertRaises(ValueError):
            leg_space(p,a,'l',dict(side='r',upper=.033))
        with self.assertRaises(ValueError):
            leg_space(p,a,'l',dict(side='l',ankle=.055))

    def test_inner_sleeve_preserves_wrist_and_outer_side(self):
        import numpy as np
        from tools.geometry.joint_envelope import inner_sleeve
        names=["spine_03","clavicle_l","upperarm_l","lowerarm_l"]
        origin={names[2]:np.array([.11,0.,1.20]),names[3]:np.array([.16,0.,1.01])}
        p=np.array([[.098,0.,1.14],[.16,0.,1.14],[.17,0.,1.01],[.2,0.,.91]])
        w=np.array([[0.,0.,1.,0.]]*2+[[0.,0.,.45,.55],[0.,0.,0.,1.]])
        a=inner_sleeve(p,w,names,origin,"l",.245)
        np.testing.assert_allclose(a.sum(1),1.)
        np.testing.assert_array_equal(a[1:],w[1:])
        self.assertTrue(0.<a[0,1]<a[0,0]<a[0,2])
        with self.assertRaises(ValueError):
            inner_sleeve(p,w,names,origin,"l",1.)

    def test_lid_rim_keeps_touch_and_surround_while_closing(self):
        import numpy as np
        from tools.geometry.ocular_rig import lid_falloff
        base=np.tile([.04,0.,0.], (27*160,1))
        end=np.tile([0.,.04,0.], base.shape[:1]+(1,))
        actual=lid_falloff(base,end,np.zeros(3),.039,(.09,.68))
        np.testing.assert_array_equal(actual[:6*160],end[:6*160])
        np.testing.assert_array_equal(actual[19*160:],base[19*160:])
        self.assertGreaterEqual(float(np.linalg.norm(actual,axis=1).min()),.039839)
        self.assertGreater(actual[12*160,0],0.)
        self.assertGreater(actual[12*160,1],0.)
        with self.assertRaises(ValueError):
            lid_falloff(base,end,np.zeros(3),.039,(.9,.2))
        with self.assertRaises(ValueError):
            lid_falloff(base[:80],end[:80],np.zeros(3),.039,(.09,.68))

    def test_hip_does_not_enlarge_wrists_at_belt_height(self):
        from tools.geometry.flexion import hip_area
        groups=["pelvis","hand_l","lowerarm_r","spine_01","Support_lowerarm_l",
                "thigh_l","Support_thigh_r","middle_01_l","calf_r","upperarm_l"]
        self.assertEqual(hip_area(groups),{0,3,5,6,8})

    def test_knee_back_and_outer_ankle_move_separately(self):
        import numpy as np
        from tools.geometry.flexion import close_hinges
        pivot=np.array([[.05,0.,.8],[.05,0.,.45],[.05,0.,.1]])
        names=["calf_l","Support_calf_l","foot_l"]
        p=np.array([[.05,.045,.424],[.05,-.04,.424],[.08,.01,.17],[.022,.01,.17]])
        w=np.array([[.3,.7,0.]]*2+[[.6,0.,.4]]*2)
        a=close_hinges(p,w,names,pivot,dict(side="l",knee_share=.1,foot_share=.1))
        np.testing.assert_allclose(a.sum(1),1.)
        np.testing.assert_array_equal(a[[1,3]],w[[1,3]])
        self.assertGreater(a[0,0],.3)
        self.assertLess(a[2,2],.4)
        with self.assertRaises(ValueError):
            close_hinges(p,w,names,pivot,dict(side="l",knee_share=-.1))

    def test_band_probe_is_independent_of_face_comparison(self):
        from unittest.mock import patch
        with patch.object(movement.assets,"delivery",side_effect=LookupError("target")):
            with self.assertRaisesRegex(LookupError,"target"):
                movement.check_bands("abc")
            with self.assertRaisesRegex(ValueError,"--face-before"):
                movement.deliver_model("abc",keep_width=True)

    def test_lid_region_tracks_outer_normal_and_split_indices(self):
        from tools.review.face_sweep import lid_region
        indices=np.r_[np.arange(4320),4319]
        base=np.tile([0.,0.,1.],(len(indices),1))
        moved=base.copy()
        moved[-1]=[0.,1.,0.]
        delta=np.zeros_like(base)
        delta[4]=[0.,12.,0.]
        delta[4000]=[.04,0.,0.]
        result=lid_region(indices,delta,base,moved)
        self.assertEqual(result["contact_mm"],12.)
        self.assertEqual(result["outer_mm"],.04)
        self.assertEqual(result["outer_normal_max"],90.)
        delta[-1,1]=.02
        with self.assertRaises(ValueError):
            lid_region(indices,delta,base,moved)

    def test_accessory_blends_keep_rigid_turn_and_constant_slots(self):
        from tools.geometry.garment_binding import segments,fit_offsets,bases,residual
        p=np.array([[.018,.012,0.],[-.018,.012,0.],[-.018,-.012,0.],[.018,-.012,0.]])
        a=np.tile(np.eye(4)[:3],(3,2,1,1))
        a[1,1,:3,:3]=[[0.,-1.,0.],[1.,0.,0.],[0.,0.,1.]]
        a[1,1,:,3]=[.04,.02,0.]
        initial=np.tile([.83,.17],(4,1))
        follow=np.array([[.2,.8],[.33,.67],[.3,.7],[.19,.81]])
        local,affine=fit_offsets(p,initial,follow,a)
        self.assertEqual([s.stop for s in segments(8,[4,8])],[4,8])
        with self.assertRaises(ValueError):
            list(segments(8,[4,7]))
        with self.assertRaises(ValueError):
            fit_offsets(p,follow,follow,a)
        curves=list(bases([(local,affine)],.0001))
        self.assertGreater(len(curves),0)
        self.assertTrue(all(w.min()>=0. and w.max()<=1. for w,d in curves))
        for t,row in enumerate(a):
            shift=sum(w[t]*d for w,d in curves)
            blend=np.einsum("i,ijk->jk",initial[0],row)
            moved=(p+shift)@blend[:,:3].T+blend[:,3]
            self.assertLess(residual(p,moved),.1)
            if t==1:
                self.assertGreater(residual(p,p@blend[:,:3].T),1.)
                self.assertGreater(np.linalg.norm(moved-p),.01)
            else:
                np.testing.assert_allclose(moved,p,atol=.000001)

    def test_harness_checks_shell_and_complete_piece_on_separate_pairs(self):
        part={"equipment":{"hair":0},"clear":["strap"]}
        front={"equipment":{"strap":0,"slide":0},"clear":["shirt"],"outer":{"strap":10}}
        names,pairs=posture_cloth.clearance_parts([part,front])
        self.assertEqual(names["strap"],0)
        self.assertEqual(pairs,[("hair","strap"),("strap","shirt"),("slide","shirt")])
        for err in [{"missing":8},{"strap":-3},{"strap":False}]:
            with self.assertRaises(ValueError):
                posture_cloth.clearance_parts([part,dict(front,outer=err)])

    def test_keep_only_named_manual_cloth_controls(self):
        old=["Gather_R","Gather_L"]
        self.assertEqual(posture_cloth.separate_keys(old,old,["SeatDrape"]),sorted(old))
        with self.assertRaises(ValueError):
            posture_cloth.separate_keys(old,[],["SeatDrape"])
        with self.assertRaises(ValueError):
            posture_cloth.separate_keys(old,old,["Gather_L"])

    def test_pose_feedback_separates_hair_from_shoulder(self):
        self.assertEqual(posture_cloth.gravity_level(-.1,.01,.07),0.)
        self.assertAlmostEqual(posture_cloth.gravity_level(.04,.01,.07),.5)
        self.assertEqual(posture_cloth.gravity_level(.1,.01,.07),1.)
        with self.assertRaises(ValueError):
            posture_cloth.gravity_level(.0,.04,.01)


    def test_cuff_only_deflects_the_near_side_and_preserves_the_tip_order(self):
        from tools.geometry.sash import cuff_tip
        spec=dict(start_m=[.16,0.,-.018],end_m=[.21,.025,.012],press_m=.006)
        x=np.linspace(-.22,.22,2001)
        p=np.column_stack((x,np.full(len(x),.04),np.full(len(x),.016)))
        a=cuff_tip(p,1,spec)
        b=cuff_tip(p,-1,spec)
        self.assertTrue((a[x<=.16]==0.).all())
        self.assertTrue((a[:,1:]==0.).all())
        np.testing.assert_allclose(a,-b[::-1],atol=1.e-13)
        self.assertTrue((np.diff((p+a+b)[:,0])>0.).all())
        self.assertAlmostEqual(a[-1,0],-.006)
        self.assertTrue((cuff_tip(p*[1.,-1.,1.],1,spec)==0.).all())
        with self.assertRaises(ValueError):
            cuff_tip(p,1,dict(spec,press_m=.05))

    def test_cuff_returns_to_rest_and_ignores_the_distant_arm(self):
        from tools.geometry.sash import cuff_pressure,drivers
        spec=dict(probe_m=[.228,.032,.027],distance_m=[.105,.061],travel_m=.007)
        a=[.25,.013,.063]
        near=[.248,.024,.065]
        points=np.asarray([a,near,[.25,.14,.063],a])
        v=cuff_pressure(points,a,1,spec)
        np.testing.assert_allclose(v,[0,1,0,0])
        np.testing.assert_allclose(cuff_pressure(points,a,-1,spec),0.)
        np.testing.assert_allclose(cuff_pressure(points*[-1.,1.,1.],[-a[0],*a[1:]],-1,spec),v)
        with self.assertRaises(ValueError):
            cuff_pressure(points,a,1,dict(spec,distance_m=[.04,.06]))
        # 옆으로 기울이기 시작할 때 겨드랑이는 큰 벌림에 도달하기 전에 움직여야 한다.
        from types import SimpleNamespace
        def pose(amount):
            arms=[SimpleNamespace(forward=0.,spread=a)for a in (0.,amount)]
            return SimpleNamespace(arms=arms,lean=0.,counter=0.,roll=0.)
        values=drivers([pose(a)for a in (0.,11.,15.,25.,0.)],{},dict(side=-1))
        np.testing.assert_allclose(values["Underarm_L"],0.)
        start,rise,mid,high,end=values["Underarm_R"]
        self.assertTrue(start==end==0.<rise<mid<high<=1.)

    def test_sash_pins_reproduce_only_declared_points(self):
        from tools.geometry.sash import fit_ribbon
        u=np.eye(3)[:2]
        loop=np.vstack((u,-u))*.001
        arc=np.vstack([loop+[0.,0.,i*.002] for i in range(4)])
        ring=np.vstack((arc,loop,[[0.,0.,0.]],loop+[0.,0.,.006],[[0.,0.,.006]]))
        points=np.vstack((ring,ring+[.04,0.,0.],[[-.11,0.,.09],[.1,.1,.15]]))
        belt=np.array([[0.,-.006,0.],[.04,-.006,0.]])
        spec=dict(rows=4,steps=4,span=3,side=-1,pivot_m=[0.,0.,0.],
                  pins=[[0,0],[26,1]],tip=[.078,.101,.114,.099,.006])
        earlier=points.copy()
        revised=fit_ribbon(points,belt,spec)
        np.testing.assert_array_equal(points,earlier)
        np.testing.assert_allclose(revised[[20,46]],belt)
        np.testing.assert_allclose(revised[[25,51,-1]],points[[25,51,-1]])
        np.testing.assert_allclose(revised[-2],[-.11,0.,.096])
        for wrong in (dict(spec,pins=[[0,0],[0,1]]),dict(spec,pins=[[0,2],[26,1]]),
                      dict(spec,span=0),dict(spec,steps=3),dict(spec,side=2)):
            with self.assertRaises(ValueError):
                fit_ribbon(points,belt,wrong)
        with self.assertRaisesRegex(ValueError,"--check-socket"):
            movement.deliver_model("abc",face_before="first",ribbon="Ribbon")

    def test_metal_and_soft_wings_have_different_motion(self):
        from tools.geometry.sash import shift
        p=np.array([[-.1,-.12,.09],[-.05,-.11,.123],[-.012,-.1,.16]])
        drive=[-10.,4.,10.,.15,.15]
        rigid=shift(p,drive,False)
        np.testing.assert_allclose(rigid,np.broadcast_to([-.01,-.004,.01],p.shape))
        cloth=shift(p,drive,True)
        self.assertGreater(cloth[0,2],rigid[0,2])
        self.assertLess(cloth[2,2],rigid[2,2])
        np.testing.assert_array_equal(cloth[:,1],rigid[:,1])

    def test_packed_skin_requires_exact_single_bone_weights(self):
        from tools.geometry.packed_skin import rigid_bytes
        q=np.eye(4,dtype="<f4")
        p=rigid_bytes(q.tobytes(),len(q))
        self.assertEqual(len(p),q.size)
        np.testing.assert_array_equal(np.frombuffer(p,dtype="u1").reshape(-1,4)/255.,q)
        for row in ([.5,.5,0.,0.],[.999999,.000001,0.,0.],[0.,0.,0.,0.],[1.,0.,1.,0.],
                    [np.nan,0.,0.,0.]):
            bad=q.copy()
            bad[1]=row
            self.assertIsNone(rigid_bytes(bad.tobytes(),len(bad)))
        self.assertIsNone(rigid_bytes(q.tobytes(),3))

    def test_skin_pack_does_not_modify_shared_buffer_or_mixed_parts(self):
        from types import SimpleNamespace as NS
        from tools.geometry.packed_skin import pack_rigid
        class Binary:
            def __init__(self,data,kind):
                self.data=data
                self.bufferViewTarget=kind
        a=NS(component_type=5126,type="VEC4",normalized=None,byte_offset=None,sparse=None,min=None,max=None,
             buffer_view=Binary(np.eye(4,dtype='<f4').tobytes(),34962),count=4)
        same=NS(attributes={"WEIGHTS_0":a})
        other=NS(attributes={"WEIGHTS_0":a,"WEIGHTS_1":a})
        normal=object()
        mixed=NS(attributes={"NORMAL":normal,"WEIGHTS_0":NS(**{**vars(a),"count":1,
            "buffer_view":Binary(np.array([.25,.75,0.,0.],dtype="<f4").tobytes(),34962)})})
        mesh=NS(primitives=[same,other,mixed,NS(attributes={})])
        self.assertEqual(pack_rigid(mesh),4)
        self.assertEqual(pack_rigid(mesh),0)
        b=same.attributes["WEIGHTS_0"]
        self.assertIsNot(b,a)
        self.assertEqual((b.component_type,b.normalized,b.buffer_view.bufferViewTarget),(5121,True,34962))
        self.assertIs(other.attributes["WEIGHTS_0"],a)
        self.assertEqual(a.component_type,5126)
        self.assertIs(mixed.attributes["NORMAL"],normal)
        self.assertEqual(mixed.attributes["WEIGHTS_0"].component_type,5126)

    def test_coat_checks_include_every_pair_and_require_actual_names(self):
        from tools.geometry import overcoat,posture_cloth
        spec=dict(outer=["Coat","Zipper"],skirts=["Plaid","Edge"],relief={"coat":1.},
                  coat_room=dict(contacts=["Glove"]))
        actual=overcoat.prepare(spec)
        self.assertNotIn("clearance_pairs",spec)
        groups=actual["clearance_pairs"]
        self.assertTrue(groups[0]["native"])
        self.assertEqual(len(posture_cloth.clearance_parts(groups)[1]),6)
        for invalid in (dict(spec,outer=["Coat","Plaid"]),dict(spec,skirts=[]),
                        dict(spec,coat_room=dict(contacts=["Zipper"])),dict(spec,relief={})):
            with self.assertRaises(ValueError):
                overcoat.prepare(invalid)
        with self.assertRaises(ValueError):
            posture_cloth.clearance_parts([dict(groups[0],native="true")])

    def test_coat_hem_front_side_and_rear_stay_on_the_same_garment(self):
        from tools.geometry import overcoat
        opts=dict(start=.03,end=.34,side=.04,front=.07,rear=.046,lift=.096)
        pts=np.array([[0.,-.2,.01],[0.,.2,.01],[.2,0.,.01],[-.2,0.,.01],[0.,.1,.40]])
        changes=dict(overcoat.panels(pts,[0,0,0],1.,opts))
        self.assertEqual(set(changes),{"HemFront","HemBack","HemSide"})
        total=sum(changes.values())
        np.testing.assert_allclose(total[:2],[[0.,-.07,.096],[0.,.046,0.]])
        np.testing.assert_allclose(total[2:4,0],[.04,-.04])
        np.testing.assert_array_equal(total[4],0.)
        self.assertFalse(np.any(changes["HemFront"][1]))
        self.assertFalse(np.any(changes["HemBack"][0]))
        for wrong in (dict(opts,side=-.04),dict(opts,start=.34),dict(opts,unlisted=1),{}):
            with self.assertRaises(ValueError):
                overcoat.panels(pts,[0,0,0],1.,wrong)

    def test_outer_keys_follow_motion_and_return_to_zero(self):
        from types import SimpleNamespace
        from tools.geometry import overcoat
        poses=[SimpleNamespace(lean=lean,roll=roll,counter=twist)for lean,roll,twist in
               [(0,0,0),(27,0,0),(0,0,0),(0,5,0),(0,0,-18),(0,0,0)]]
        waves={part+"_"+side:np.zeros(len(poses))for side in "LR"for part in ("Rear","Flare","Overcoat")}
        waves["Rear_L"][2]=1.
        waves["SeatBack"]=np.array([0.,1.,0.,0.,0.,0.])
        values=overcoat.drivers(poses,waves)
        for v in values.values():
            self.assertTrue(np.all((v>=0.)&(v<=1.)))
            np.testing.assert_array_equal(v[[0,-1]],0.)
        self.assertEqual(values["HemFront"][1],1.)
        self.assertGreater(values["HemBack"][2],.9)
        self.assertGreater(values["HemSide"][3],.4)
        self.assertGreater(values["HemSide"][4],.4)

    def test_socket_comparison_needs_source_and_checks_three_axes(self):
        from tools.review.face_sweep import check_ink
        from scripts.base import Problem
        with self.assertRaisesRegex(ValueError,"--face-before"):
            movement.deliver_model("abc",check_socket=True)
        old=np.array([[1.,2.,3.],[5.,6.,7.],[7.,8.,9.]])
        depth=np.array([.7,0.,.3])
        new=old.copy()
        new[:,2]-=depth
        self.assertLess(check_ink(old,new,depth)["depth_error_mm"],.00001)
        for axis in range(3):
            wrong=new.copy()
            wrong[1,axis]+=.004
            with self.assertRaises(Problem):
                check_ink(old,wrong,depth)

    def test_socket_ink_fades_at_lips_nose_and_outer_face(self):
        from tools.geometry.face_volume import socket_depth
        c=dict(eye_z_m=1.36,mouth_z_m=1.30,iris_dx_m=.04,mid_x_m=.003)
        pts=np.array([[43,1331,77],[-37,1331,77],[3,1331,77],[43,1300,77],
                      [43,1360,77],[76,1331,77],[43,1331,0],[43,1326,77]],float)
        before=pts.copy()
        delta=socket_depth(pts,c,2.7)
        np.testing.assert_allclose(delta[:2],2.7)
        np.testing.assert_allclose(delta[2:-1],0.)
        self.assertTrue(0.<delta[-1]<2.7)
        np.testing.assert_array_equal(pts,before)
        self.assertEqual(socket_depth(pts,c,2.7,[.45,.52])[-1],0.)
        for interval in ([.4,.3],[.12,.45],[.2,.75],[.3],None):
            with self.assertRaises(ValueError):
                socket_depth(pts,c,2.7,interval)
        for bad in (0.,-1.,60.,np.nan):
            with self.assertRaises(ValueError):
                socket_depth(pts,c,bad)
        with self.assertRaises(ValueError):
            socket_depth(pts,dict(c,eye_z_m=1.299),2.)

    def test_inner_panel_follows_cut_points_without_dragging_other_layers(self):
        from tools.geometry.lining import cut_coordinates,interpolate
        surface=np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]])
        tri=np.array([[0,1,2]])
        cut=np.vstack([surface,[.25,.25,0.]])
        faces=np.zeros(len(cut),int)
        ids,weights=cut_coordinates(surface,tri,cut,faces,4)
        np.testing.assert_allclose(weights[-1],[.5,.25,.25])
        pose=surface.copy()
        pose[0,2]=1.
        np.testing.assert_allclose(interpolate(pose,ids,weights)[-1],[.25,.25,.5])
        for bad in ([.25,.25,.001],[.65,.65,0.]):
            with self.assertRaises(ValueError):
                cut_coordinates(surface,tri,np.vstack([surface,bad]),faces,4)
        with self.assertRaises(ValueError):
            cut_coordinates(surface,tri,cut,faces,5)
        with self.assertRaises(ValueError):
            cut_coordinates(surface,tri,cut[:2],faces[:2],2)

    def test_lining_pressure_is_local_and_neutral_is_unchanged(self):
        from tools.geometry.lining import fold_pressure
        tri=np.array([[0,1,2],[3,4,5]])
        points=np.array([[0,0,0],[1,0,0],[0,1,0],[2,0,0],[3,0,0],[2,1,0]],float)
        travel=np.zeros_like(points)
        travel[:,2]=1.
        np.testing.assert_allclose(fold_pressure(points,travel,tri,.32),1.)
        travel[1,2]=-1.
        result=fold_pressure(points,travel,tri,.32).ravel()
        np.testing.assert_allclose(result,[.68,.68,.68,1.,1.,1.])
        with self.assertRaises(ValueError):
            fold_pressure(points,travel,tri,.55)

    def test_coincident_seam_and_real_crossing_are_different(self):
        from tools.geometry.posture_cloth import separate_contacts,exposed
        f=np.arange(12).reshape(-1,3)
        mapping=np.array([0,1,2,1,3,4,5,6,7,8,9,10])
        pairs=[(0,0),(0,1),(1,0),(1,2),(2,1)]
        self.assertEqual(separate_contacts(pairs,f,mapping),[[1,2]])
        self.assertEqual(separate_contacts(pairs,f),[[0,1],[1,2]])
        self.assertEqual(separate_contacts([],f,mapping),[])
        np.testing.assert_array_equal(exposed(f,5,mapping,after=True),f[2:])
        with self.assertRaises(ValueError):
            exposed(f,4,mapping,after=True)

    def test_layers_need_both_sides_and_self_checks(self):
        from tools.geometry.posture_cloth import clearance_parts
        from tools.geometry.lining import require_layers
        settings={"Shell":{"underlayer":{"part":"Inner","first":20}}}
        a=dict(equipment={"Shell":0},clear=["Skin"],self=["Shell"])
        b=dict(equipment={"Inner":0},clear=["Skin","Shell"],after={"Inner":20})
        _,pairs=clearance_parts([a,b])
        self.assertEqual(len(pairs),4)
        require_layers(settings,"Skin",[a,b])
        for bad in ([dict(a,self=[]),b],[a,dict(b,clear=["Skin"])],[a,dict(b,after={"Inner":18})]):
            with self.assertRaises(ValueError):
                require_layers(settings,"Skin",bad)
        for bad in (dict(a,self=["Missing"]),dict(b,outer={"Inner":20}),dict(b,after={"Inner":0})):
            with self.assertRaises(ValueError):
                clearance_parts([bad])

    def test_lining_closest_face_has_same_winding_and_unique_vertices(self):
        from tools.geometry.lining import match
        skin=np.array([[0.,0.,0.],[.1,0.,0.],[0.,.1,0.]])
        panel=skin+[0.,0.,.002]
        triangles=np.array([[0,1,2]])
        ids=match(panel,triangles,skin,np.array([[1,2,0]]),.0025)
        np.testing.assert_array_equal(ids,[0,1,2])
        for wrong,poly in [(panel,triangles[:,::-1]),(panel*2.,triangles),
                           (panel[[0,0,1]],triangles),(skin,triangles)]:
            with self.assertRaises(ValueError):
                match(wrong,poly,skin,triangles,.0025)

    def test_lining_fold_moves_outside_both_faces(self):
        from tools.geometry.lining import outward
        xyz=np.array([[0.,0.,0.],[.1,0.,0.],[0.,.1,0.],[0.,0.,.1]])
        directions=np.tile([0.,-.2,1.],(4,1))
        f=np.array([[0,1,2],[0,3,1]])
        result=outward(xyz,directions,f)
        self.assertGreater(result[[0,1],1].min(),.085)
        self.assertGreater(result[[0,1],2].min(),.085)
        np.testing.assert_allclose(np.linalg.norm(result,axis=1),1.)
        with self.assertRaises(ValueError):
            outward(xyz,np.zeros_like(xyz),f)

    def test_lining_compression_reconstructs_vertices_and_keeps_neutral(self):
        from tools.geometry.lining import reduce_basis
        rng=np.random.default_rng(6)
        offsets=rng.normal(0,.002,(35,12,3))
        offsets[[0,25]]=0.
        out=np.zeros_like(offsets)
        for wave,shape in reduce_basis(offsets,.00008):
            self.assertTrue(np.all((wave>=0.)&(wave<=1.)))
            out+=wave[:,None,None]*shape
        self.assertLess(float(np.max(np.linalg.norm(offsets-out,axis=2))),.00008)
        np.testing.assert_array_equal(out[[0,25]],0.)
        with self.assertRaises(ValueError):
            list(reduce_basis(offsets,.005))

    def test_legacy_greeting_uses_all_registered_sections(self):
        from tools.review.limb_guard import MotionBands
        p=np.array([[a,b,h]for h in (.0,.05)for a,b in [(0.,0.),(.1,0.),(.1,.1),(.0,.1)]])
        profile=dict(clips=[dict(name="Hello")],bands={
            k:dict(sections=[dict(mesh="Skin",count=4,rows=[0,1])])for k in ("knee","ankle")})
        m=MotionBands(profile,"Skin",p,p,np.arange(len(p)))
        m.start("Hello")
        m.sample(1,p,p)
        self.assertEqual(set(m.result()["bands"]),{"knee","ankle"})

    def test_draft_uses_the_real_band_when_width_stays_constant(self):
        from tools.review.limb_guard import MotionBands,DraftBands
        from unittest.mock import patch
        from scripts.model_pipeline import joint_math
        p=np.array([[x,y,h]for h in (.0,.05)for x,y in [(0.,0.),(.1,0.),(.1,.1),(.0,.1)]])
        first=dict(mesh="Skin",count=4,rows=[0,1])
        other=dict(mesh="Skin",indices=[list(range(4)),list(range(4,8))])
        profile=dict(clips=[dict(name="Wave"),dict(name="Reach",bands=["upperarm"])],
                     bands=dict(clavicle=dict(sections=[first],limits=dict(volume_max=1.25)),
                                upperarm=dict(sections=[other])))
        extended=p.copy()
        extended[4:,2]*=1.214
        draft=DraftBands(profile,"Skin",p)
        final=MotionBands(profile,"Skin",p,p,np.arange(len(p)))
        with patch.object(joint_math,"band_stats",wraps=joint_math.band_stats)as measure:
            failed=dict(draft.failures("Wave",extended))
            self.assertEqual(measure.call_count,1)
            self.assertEqual(list(failed),["upperarm"])
            self.assertEqual(failed["upperarm"]["flags"],["gain"])
            self.assertAlmostEqual(failed["upperarm"]["width_min"],1.)
            final.start("Wave")
            final.sample(22,extended,extended)
            self.assertEqual(measure.call_count,3)
            self.assertEqual(set(final.result()["failures"]),{"upperarm/native","upperarm/glb"})
        final.start("Reach")
        final.sample(2,p,p)
        self.assertEqual(set(final.result()["bands"]),{"upperarm"})
        self.assertTrue(final.result()["passed"])
        self.assertFalse(list(draft.failures("Wave",p)))

    def test_draft_checks_the_selected_mesh_and_its_offset(self):
        from tools.review.limb_guard import DraftBands
        p=np.array([[x,y,h]for h in (.0,.05)for x,y in [(0.,0.),(.1,0.),(.1,.1),(.0,.1)]])
        profile=dict(clips=[dict(name="Nod")],bands={
            k:dict(sections=[dict(mesh=k,count=4,rows=[0,1])]) for k in ("Skin","Face")})
        initial=np.vstack((p,p))
        draft=DraftBands(profile,"Skin",initial,ranges={"Skin":(0,8),"Face":(8,8)})
        current=initial.copy()
        current[12:,2]*=.66
        self.assertEqual(list(dict(draft.failures("Nod",current))),["Face"])
        with self.assertRaises(ValueError):
            DraftBands(profile,"Skin",initial,ranges={"Skin":(0,8),"Face":(8,7)})

    def test_present_action_can_still_drop_correction(self):
        from types import SimpleNamespace as NS
        from tools.review.key_tracks import ShapeRoutes
        a=NS(name="Knee",value=.78,path_from_id=lambda field:"knee")
        b=NS(name="Belt",value=.35,path_from_id=lambda field:"belt")
        slot=NS()
        bag=NS(fcurves=[NS(data_path="knee"),NS(data_path="belt")])
        clip=NS(name="Sit",layers=[NS(strips=[NS(channelbag=lambda s:bag if s is slot else None)])])
        keys=NS(key_blocks=[None,a,b],animation_data=NS(action=clip,action_slot=slot))
        raw={"Base":NS(data=NS(shape_keys=keys))}
        mesh=NS(node=6,targets={"Belt":None,"Knee":None},weights=[0.,0.])
        asset=NS(parts={"Base":[mesh]})
        trial=ShapeRoutes(raw,asset,"Sit")
        trial.sample(12,{"6":[.35,.78001]})
        self.assertTrue(trial.result()["passed"])
        trial.sample(13,{"6":[.35,0.]})
        self.assertFalse(trial.result()["passed"])
        self.assertEqual(trial.result()["worst"]["key"],"Knee")
        self.assertEqual(trial.result()["worst"]["frame"],13)
        mesh.targets.pop("Belt")
        with self.assertRaises(ValueError):
            ShapeRoutes(raw,asset,"Sit")

    def test_waist_and_shoulder_follow_independent_regions(self):
        from tools.geometry.garment_binding import waist,arm_edge,strap_weight,shoulder_slide
        p=np.array([[.09,0.,.91],[.08,.02,1.05],[.095,.04,1.23],[.13,.08,1.39]])
        weights=np.tile([.15,.85],(4,1))
        w=waist(p,weights,0,1.,1.1)
        np.testing.assert_allclose(w.sum(1),1.)
        np.testing.assert_allclose(w[:,0],[1.,.575,.15,.15])
        area=dict(side_m=[.03,.07],depth_m=[.055,.075],height_m=[1.1,1.22,1.28,1.34],share=.6)
        np.testing.assert_allclose(arm_edge(p,area),[0.,0.,.6,0.])
        spec=dict(side="l",inside_m=.1,outside_m=.12,fixed=1)
        np.testing.assert_allclose(strap_weight(p,spec),[0.,1.,1.,0.])
        with self.assertRaises(ValueError):
            waist(p,weights,0,.99,.99)
        cfg=dict(swing=[.5,.75],twist=[.13,.45],offset_m=[-.01,0.,0.])
        turn=np.eye(3)
        np.testing.assert_equal(shoulder_slide(turn,cfg),np.zeros(3))
        turn[0,2]=.91
        np.testing.assert_equal(shoulder_slide(turn,cfg),np.zeros(3))
        turn[2,1]=.72
        np.testing.assert_allclose(shoulder_slide(turn,cfg),cfg["offset_m"])

    def test_foot_axis_escapes_report_a_replay_frame(self):
        from tools.review.limb_guard import first_flags
        m=dict(near=dict(frame=55),thin=dict(frame=65,ratio=.1),escape=[])
        profile={"foot_l":m,"foot_r":dict(m,thin=None,escape=[7,8,9]),
                 "shin":dict(m,thin=dict(frame=1,ratio=.98))}
        problems=first_flags(profile)
        self.assertEqual(set(problems),{"foot_l","foot_r"})
        self.assertIsNone(problems["foot_l"]["first_escape"])
        self.assertEqual(problems["foot_l"]["thin"]["frame"],65)
        self.assertEqual(problems["foot_r"]["first_escape"],7)

    def test_only_current_illustrated_comparisons_are_shown(self):
        import json
        from unittest.mock import patch
        from tempfile import TemporaryDirectory
        from tools.review import lineup
        from scripts.base import ROOT,sha
        (ROOT / "runtime/transient").mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=ROOT/"runtime/transient")as folder:
            base=Path(folder)
            card=base/"before after.webp"
            card.write_bytes(b"sample")
            roster=base/"projects"/"Character"
            roster.mkdir(parents=True)
            ref=roster/"current.json"
            ref.write_text(json.dumps({"files":{"Character.glb":"current"}}))
            data=base/"Studies.json"
            item=dict(file=card.name,label="수정 전후",when={"Character":"current"},sha256=sha(card))
            def write(**updates):
                data.write_text(json.dumps(dict(version=1,items=[dict(item,**updates)])))
            with patch.object(lineup,"ROOT",base):
                write(when={"Character":"retired"})
                self.assertEqual(lineup.studies(base,[roster]),[])
                write()
                row,=lineup.studies(base,[roster])
                self.assertTrue(row["url"].startswith("before%20after.webp?v="))
                self.assertFalse(row["movie"])
                write(file="../before after.webp")
                with self.assertRaises(ValueError):
                    lineup.studies(base,[roster])
                write()
                card.write_bytes(b"revised")
                with self.assertRaises(ValueError):
                    lineup.studies(base,[roster])

    def test_between_uses_both_ends_once_and_never_checks_an_empty_range(self):
        from tools.review.inbetweens import schedule
        durations={"SitStand":85, "Hi":61}
        names={"Cuff","Bow","Top"}
        def plan(rows,steps=4):
            return schedule([r.split()for r in rows],steps,durations,names)
        tasks=plan(["Hi 1 3 Cuff Bow","Hi 3 5 Bow Cuff","Hi 2 3 Top Bow","SitStand 84 85 Top Bow"])
        self.assertEqual(list(tasks["Hi"]),list(range(4,21)))
        self.assertEqual(tasks["Hi"][12],{("Bow","Cuff"),("Bow","Top")})
        self.assertEqual(list(tasks["SitStand"]),list(range(336,341)))
        self.assertEqual(len(plan(["Hi 1 3 Cuff Bow"],8)["Hi"]),17)
        for row in ("Hi 0 2 Cuff Bow","Hi 1 2 Cuff Cuff","Hi 2 2 Bow Top","Hi 60 62 Top Bow",
                    "Hi 1 2 Top Toe","Other 1 3 Cuff Bow","Hi 1 2.5 Top Bow","Hi 7 4 Top Bow"):
            with self.subTest(row=row),self.assertRaises(ValueError):
                plan([row])
        for steps in (0,1,3,4.5):
            with self.subTest(steps=steps),self.assertRaises(ValueError):
                plan(["Hi 1 2 Bow Cuff"],steps)

    def test_lid_change_is_reconstructed_from_the_prior_key(self):
        from tools.geometry.ocular_rig import lid_falloff
        from tools.review.lid_check import envelope
        home=np.tile([0.,0.,.041],(4320,1))
        before=home+[0.,.004,0.]
        center=np.zeros(3)
        edges=[.09,.68]
        after=lid_falloff(home,before,center,.039,edges)
        def check(points):
            return envelope(home,before,points,center,.039,edges)
        self.assertEqual(check(after),0.)
        for index in (100,1000,2454,4250):
            bad=after.copy()
            bad[index,1]+=.000002
            with self.subTest(vertex=index),self.assertRaises(ValueError):
                check(bad)
        with self.assertRaises(ValueError):
            check(home)

    def test_lid_check_does_not_allow_a_wider_cheek_or_reindexed_face(self):
        from types import SimpleNamespace
        from tools.review.lid_check import rest_shape,options
        def mesh(width=1.,corner=1):
            point=np.array([[0.,0.,0.],[width,0.,0.],[0.,1.,0.]])
            faces=np.array([[0,corner,3-corner]])
            return SimpleNamespace(parts={"face":None},surface=lambda name:(point,faces))
        self.assertEqual(rest_shape(mesh(),mesh()),0.)
        for changed in (mesh(1.000002),mesh(corner=2),mesh(float("nan"))):
            with self.assertRaises(ValueError):
                rest_shape(mesh(),changed)
        self.assertEqual(options("middle",None,False,False,False),"middle")
        self.assertEqual(options("middle","first",True,False,False),"first")
        for args in [(None,"first",True,False,False),("middle","middle",True,False,False),
                     ("middle",None,False,True,False),("middle","first",False,False,True)]:
            with self.subTest(args=args),self.assertRaises(ValueError):
                options(*args)

    def test_shoulder_ease_only_reaches_the_same_seam_and_mirrors_correctly(self):
        from tools.geometry.shoulder_ease import panel,control
        rules=dict(x_mm=[25,60,121,179],y_mm=[15,75],z_mm=[190,255,400,450],
                   offset_mm=[11.,6.,2.],ramp_z_mm=[330.,385.])
        left=np.array([[.1,.078,.393],[.09,.077,.267],[.0,.03,.28],[.1,.09,.46]])
        d=panel(left,1,rules)
        np.testing.assert_allclose(d[0],[.011,.006,.002])
        self.assertEqual(d[1,2],0.)
        self.assertTrue(np.all(d[2:]==0.))
        np.testing.assert_allclose(d*[-1.,1.,1.],panel(left*[-1.,1.,1.],-1,rules))
        self.assertTrue(np.all(panel(left,-1,rules)==0.))
        for x in ([0.,0.],[10.,55.,44.,120.],[-1.,40.]):
            with self.subTest(region=x),self.assertRaises(ValueError):
                panel(left,1,dict(rules,x_mm=x))
        neutral=np.eye(3)
        turn=np.array([[1.,0.,0.],[0.,0.,1.],[0.,-1.,0.]])
        arms=np.stack((neutral,turn))
        np.testing.assert_allclose(control(arms,arms,[0,0,-.2],1,"reach"),[0.,1.])
        np.testing.assert_allclose(control(arms,arms,[0,0,-.2],1,"lift"),[0.,0.])
        with self.assertRaises(ValueError):
            control(arms,arms,[0,0,0],1,"reach")

    def test_collar_is_attached_without_overwriting_other_rows(self):
        from tools.geometry.shoulder_ease import collar_weights,prepare
        original=np.tile([0.,.35,.65],(24,1))
        actual=collar_weights(original,0,2,3,[0,12])
        np.testing.assert_allclose(original.sum(1),1.)
        np.testing.assert_allclose(actual[[0,1,12,13]],np.tile([1.,0.,0.],(4,1)))
        np.testing.assert_allclose(actual.sum(1),1.)
        np.testing.assert_array_equal(actual[6:12],original[6:12])
        np.testing.assert_array_equal(actual[18:],original[18:])
        self.assertTrue(0.<actual[4,0]<actual[2,0]<1.)
        for bad in ([0,3],[18],[-1]):
            with self.assertRaises(ValueError):
                collar_weights(original,0,2,3,bad)
        scene=dict(skin="Skin",shoulder_fit=dict(layers=["Tee","Sleeve"],clear=["Skin","Outline"],rules=[dict(activation=[.1,.28])]))
        groups=prepare(scene)["clearance_pairs"]
        self.assertTrue(groups[0]["native"])
        self.assertEqual(len(posture_cloth.clearance_parts(groups)[1]),4)
        with self.assertRaises(ValueError):
            prepare(dict(scene,skin="Sleeve"))
        scene["shoulder_fit"]["also_check"]=["Collar"]
        group=prepare(scene)["clearance_pairs"]
        self.assertEqual(len(posture_cloth.clearance_parts(group)[1]),6)
        self.assertTrue(group[0]["native"])
        scene["shoulder_fit"]["underlayers"]=[dict(inside="Collar",outside=["Tee"],front=247)]
        outer=prepare(scene)["clearance_pairs"][-1]
        self.assertTrue(outer["native"])
        self.assertEqual(outer["outer"],{"Collar":247})
        with self.assertRaises(ValueError):
            scene["shoulder_fit"]["underlayers"][0]["inside"]="Skin"
            prepare(scene)
        scene["shoulder_fit"]["underlayers"]=[]
        scene["shoulder_fit"]["rules"][0]["activation"]=[-.3,.4]
        with self.assertRaises(ValueError):
            prepare(scene)

    def test_viewer_assets(self):
        code=movement._shared()
        self.assertIn("sampler2D skeleton",code)
        self.assertIn("bool clay",code)
        self.assertIn("function read(",code)
        self.assertNotIn("function controls(",code)


if __name__=="__main__":
    unittest.main()
