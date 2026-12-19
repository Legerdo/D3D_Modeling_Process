"""원본과 카메라를 고정한 단계별 외곽·기준점·시각 검토 증빙을 함께 검사한다."""
from pathlib import Path
import sys,json,hashlib,argparse,math
from PIL import Image
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from check_views import evaluate, inside, require, geometry, sha

def load(p):return json.loads(p.read_text('utf-8-sig'))

def page_range(m,view,spec):
    if 'range' not in spec:return m
    _,y,_,h=view['layout']
    a,b=[max(0,round((v-y)*len(m)/h)) for v in spec['range']]
    return m[a:b]

def silhouette(a,b,key,thresholds):
    ref=geometry(a,key)
    rendered=geometry(b,key)
    delta=rendered-ref
    center=float(max(abs(delta[:2]+.5*delta[2:]))/a.shape[1])
    span=float(max(abs(delta[2:]/ref[2:])))
    n=int((a&b).sum())
    dice=2*n/int(a.sum()+b.sum())
    iou=n/int((a|b).sum())
    limit=thresholds['bbox_size_front_max' if key.endswith('front') else 'bbox_size_other_max']
    ok=(center<=thresholds['bbox_center_max_fraction'] and span<=limit and dice>=thresholds['each_view_dice_min']
        and (key!='look_front' or iou>=thresholds['front_mask_iou_min']))
    return dict(iou=iou,dice=dice,center_fraction=center,size_fraction=span,passed=ok)

def stage_dir(root,name):return root/'validation'/('after' if name=='assembly' else 'stages/'+name)

def locked(root):
    path=inside(root,'review_lock.json')
    lock=load(path)
    require(lock['version']==1 and lock['at_registration']['meshes']==lock['at_registration']['armatures']==0,'조형 전 카메라 기준 필요')
    for name,digest in lock['inputs'].items():require(sha(inside(root,name))==digest,'기준 변경 '+name)
    require(set(lock['stages'])=={'head','body','hair','clothes','assembly'},'단계 누락')
    require(len(lock['views'])==12 and set(lock['stages']['assembly']['views'])==set(lock['views']),'장면 누락')
    for key,v in lock['views'].items():
        require(sha(inside(root,'source_analysis/'+key+'.png'))==v['art_sha256'],key+' 자료 그림 불일치')
        require(sha(inside(root,'source_analysis/'+key+'_mask.png'))==v['mask_sha256'],key+' 마스크 변경')
        require(v['camera']['lock'] and v['camera']['name']=='CAM_Compare_'+key,key+' 미고정 카메라')
    return lock,sha(path)

def evaluate_stage(root,stage,lock,token,require_review=True,folder=None):
    folder=folder or stage_dir(root,stage)
    spec=lock['stages'][stage]
    shots=load(folder/'shots.json')
    thresholds=lock['thresholds']
    images={};points={}
    require(set(shots)==set(spec['views']),stage+'의 필수 구도 불일치')
    for key in spec['views']:
        row=shots[key]; v=lock['views'][key]
        require(row['lock_sha256']==token and v['camera']==row['camera'],key+' 카메라 변경')
        im=folder/(key+'.png')
        require(sha(im)==row['image_sha256'],key+' 촬영 후 렌더 변경')
        require(len(set(row['visible']))>0,key+' 부품 미확인')
        with Image.open(root/'source_analysis'/(key+'_mask.png')) as m, Image.open(im) as b:
            require(list(b.size)==v['frame_px'] and m.size==b.size and b.mode=='RGBA',key+' 해상도 불일치')
            u=page_range(np.array(m)>127,v,spec)
            z=page_range(np.array(b.getchannel('A'))>127,v,spec)
            images[key]=silhouette(u,z,key,thresholds)
        group=key.split('_')[0]
        tol=thresholds['face_fraction' if group=='head' else 'body_fraction']*lock['normalization'][group]
        for label,target in lock['anchors'].get(key,{}).items():
            if 'range' in spec and not spec['range'][0]<=target[1]<=spec['range'][1]:continue
            actual=row['landmarks'].get(label)
            require(isinstance(actual,list) and len(actual)==2 and all(math.isfinite(i) for i in actual),key+'/'+label+' 기준점 누락')
            d=math.dist(target,actual)
            points[key+'/'+label]=dict(target=target,actual=actual,error=round(d,5),tolerance=tol,passed=d<=tol)
    visual=False
    if require_review:
        judgment=load(folder/'review.json')
        require(judgment['stage']==stage and judgment['shots_sha256']==sha(folder/'shots.json'),stage+' 검토 후 촬영 변경')
        require(judgment['reviewer'] and judgment['evidence'],stage+' 실물 검토 기록 누락')
        for name,digest in judgment['evidence'].items():
            p=inside(folder,name)
            require(p.suffix=='.png' and sha(p)==digest,name+' 검토 자료 변경')
        require(all(k+ext+'.png' in judgment['evidence'] for k in spec['views']
                    for ext in ('_actual','_inner','_overlay','_delta')),stage+' 비교 그림 누락')
        for label in spec['inspect']:
            note=judgment['checks'].get(label)
            require(isinstance(note,str) and len(note.strip())>=8,stage+'/'+label+' 외관 검토 없음')
        visual=judgment['decision']=='pass' and not judgment['open_defects']
    outer=all(p['passed'] for p in images.values())
    inner=all(p['passed'] for p in points.values())
    return dict(stage=stage,views=images,landmarks=points,silhouette=outer,locations=inner,visual=visual,
                passed=outer and inner and visual)

def visible_modules(root,lock,receipt):
    """등록한 표시 목록과 촬영된 메시 목록을 양방향으로 대조한다."""
    specs=load(inside(root,'views.json'))['views']
    parts=receipt['members']
    require(parts and all(isinstance(p,list) and p for p in parts.values()),'조립 표 누락')
    dest=stage_dir(root,'assembly')
    shots=load(inside(dest,'shots.json'))
    reviewed=load(inside(dest,'review.json'))['evidence']
    require({s['id'] for s in specs}==set(lock['views']),'뷰별 표시 조건 누락')
    for spec in specs:
        key=spec['id']
        row=shots[key]
        allowed=set(spec['show'])
        hidden=set(spec['hide'])
        wanted={item for item,m in parts.items() if allowed.intersection(m) and not hidden.intersection(m)}
        got=row['visible']
        require(set(got)==wanted and len(got)==len(wanted),key+' 표시된 부품 불일치')
        # 원본에서 뺀 모듈의 경우 같은 장면에 가리기만 해제해 한 장을 더 검사한다.
        if spec['group']=='look' and hidden:
            extra=row['dressed']
            require(extra['camera']==row['camera'] and extra['pose_sha256']==row['pose_sha256'],key+' 복원 카메라 또는 자세 불일치')
            require(set(extra['visible'])==set(parts) and set(got)<set(parts),key+' 복원 표시 부품 불일치')
            filename=key+'_dressed.png'
            p=inside(dest,filename)
            require(extra['image_sha256']==reviewed.get(filename)==sha(p) and sha(p)!=row['image_sha256'],key+' 착장 복원본 누락 또는 중복')
            with Image.open(p) as im:
                require(im.mode=='RGBA' and list(im.size)==lock['views'][key]['frame_px'],key+' 복원본 크기 오류')
    return True

def check(root,through='assembly'):
    lock,token=locked(root)
    rows={}
    for name in ('head','body','hair','clothes','assembly'):
        rows[name]=evaluate_stage(root,name,lock,token)
        if name==through:break
    if through=='assembly':
        mechanical=load(root/'validation/part_counts.json')
        require(mechanical['counts']==lock['structural_counts'],'부품 수 불일치')
        require(mechanical['lock_sha256']==token,'부품 등록 변경')
        visible_modules(root,lock,mechanical)
        images=evaluate(root,load(root/'views.json'))
        require(set(images['results'])==set(lock['views']),'최종 구도 누락')
        require(all(abs(r['dice']-rows['assembly']['views'][k]['dice'])<1e-9 for k,r in images['results'].items()),'외곽 재계산 불일치')
        if not images['passed']:rows['assembly']['passed']=False
    return dict(model=lock['model'],through=through,lock_sha256=token,passed=all(r['passed'] for r in rows.values()),
       scope='Silhouettes and 2D landmarks measured from registered views. Visual judgments are recorded separately by a reviewer.',stages=rows)
def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path);cli.add_argument('--through',default='assembly',choices=['head','body','hair','clothes','assembly'])
    args=cli.parse_args()
    try:
        report=check(args.root.resolve(strict=True),args.through)
        print(json.dumps(report,indent=2,ensure_ascii=False))
        return 0 if report['passed'] else 1
    except (ValueError,TypeError,KeyError,IndexError,OSError,ZeroDivisionError) as ex:
        print(f'입력·검토 오류  {ex}',file=sys.stderr)
        return 2
if __name__=='__main__':sys.exit(main())
