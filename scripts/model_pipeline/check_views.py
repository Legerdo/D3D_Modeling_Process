"""캐릭터 폴더에 등록한 3묶음 × 4방향의 전경을 다시 계산한다. 원본·산출물은 읽기만 한다."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import numpy as np
from PIL import Image

GROUPS=('look','head','doll')
DIRECTIONS=('front','side','back','top')

def require(test,message):
    if not test:
        raise ValueError(message)

def inside(root,name):
    require(isinstance(name,str) and name and not Path(name).is_absolute(),'상대 파일명 필요')
    p=(root/name).resolve(strict=True)
    require(p.is_relative_to(root) and p.is_file(),f'모델 폴더 외부 파일 또는 잘못된 경로 {name}')
    return p

def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()

def geometry(mask,key):
    rows,cols=np.nonzero(mask)
    require(len(cols)>0 and len(cols)<mask.size,f'{key} 빈 전경 또는 배경 없음')
    return np.array([cols.min(),rows.min(),np.ptp(cols)+1,np.ptp(rows)+1],dtype=float)

def evaluate(root,config):
    require(config['version']==1,'설정 형식 미지원')
    require(config.get('model_name') and not config['model_name'].startswith('<'),'모델명 필요')
    require(config['canonical_policy'] in ('front_side_canonical','front_top_canonical','corrected_templates_required'),
            '자료의 우선순위 미확정')
    sources=config['source_files']
    require(len(sources)>=2,'전개도와 인형도 필요')
    for src in sources:
        p=inside(root,src['path'])
        require(sha(p)==src.get('sha256'),f"{p.name} 해시 불일치")
        with Image.open(p) as img:
            require(list(img.size)==src['size'],f"{p.name} 원본 가로세로 불일치")
    require(len({s['sha256'] for s in sources})==len(sources),'시트 중복')
    expected={g+'_'+d for g in GROUPS for d in DIRECTIONS}
    views=config['views']
    require(len(views)==len(expected) and set(row['id'] for row in views)==expected,'12개 시점 누락 또는 중복')
    settings=config['comparisons']
    for k in ('min_primary_front_iou','min_dice','max_center_fraction'):
        require(0<settings[k]<=1,f'범위 초과 {k}')
    out={}
    paths=set()
    for row in views:
        key=row['id']
        group,direction=key.split('_')
        require(row['group']==group and row['direction']==direction,f'{key} 방향 혼동')
        require(isinstance(row.get('pose'),str) and row['pose'],f'{key} 자세 누락')
        require(row['projection'] in ('orthographic','perspective'),f'{key} 투영 방식 미확정')
        yaw=row['yaw_deg']
        pitch=row['elevation_deg']
        require(all(isinstance(n,(int,float)) and math.isfinite(n) for n in (yaw,pitch)),f'{key} 카메라 미입력')
        if direction=='top':
            require(0<pitch<=90,f'{key} 위쪽 각도 오류')
        else:
            require(pitch==0 and yaw%360 in {'front':[0],'side':[90,270],'back':[180]}[direction],f'{key} 기준 축 오류')
        i=row['source']
        require(type(i) is int and 0<=i<len(sources),f'{key} 자료 번호 오류')
        X,Y=sources[i]['size']
        x,y,w,h=row['region_px']
        l,t,r,b=row['pixel_margin_ltrb']
        require(all(type(v) is int and v>=0 for v in (x,y,w,h,l,t,r,b)),f'{key} 정수 원본 좌표 필요')
        require(w>0 and h>0 and x+w<=X and y+h<=Y,f'{key} 시트 범위 벗어남')
        mp=inside(root,row['target_mask'])
        rp=inside(root,row['render'])
        require(mp!=rp and not paths.intersection({mp,rp}),f'{key} 동일 파일 재사용')
        paths.update((mp,rp))
        with Image.open(mp) as m, Image.open(rp) as a:
            require(m.size==a.size==(l+w+r,t+h+b),f'{key} 프레임 크기 불일치')
            require(m.mode in ('L','1') and a.mode=='RGBA',f'{key} 단색 마스크와 알파 렌더 필요')
            raw=np.array(m.convert('L'))
            require(not ((raw!=0)&(raw!=255)).any(),f'{key} 이진 마스크 필요')
            u=raw>127
            v=np.array(a.getchannel('A'))>127
            width=a.width
        tbox=geometry(u,key)
        mbox=geometry(v,key)
        diff=mbox-tbox
        center=diff[:2]+diff[2:]/2
        size=abs(diff[2:]/tbox[2:])
        inter=np.count_nonzero(u&v)
        union=np.count_nonzero(u|v)
        iou=inter/union
        dice=2*inter/(np.count_nonzero(u)+np.count_nonzero(v))
        targets=dice>=settings['min_dice']
        if key=='look_front':
            targets=targets and iou>=settings['min_primary_front_iou']
        frame=bool(max(abs(center))/width<=settings['max_center_fraction'] and
                   max(size)<=settings.get('bbox_size_'+direction,.03 if direction=='front' else .05))
        out[key]=dict(iou=iou,dice=dice,bbox_center_delta_px=center.tolist(),box_size_delta=size.tolist(),
                      frame_target=frame,silhouette_target=bool(targets),passed=bool(frame and targets))
    return {'model':config['model_name'],'passed':all(a['passed'] for a in out.values()),
            'scope':'Foreground masks and declared frames only. Inspect pose, details and occlusion separately.',
            'results':out}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--config',default='views.json')
    args=parser.parse_args()
    try:
        folder=args.root.resolve(strict=True)
        data=json.loads(inside(folder,args.config).read_text('utf-8-sig'))
        output=evaluate(folder,data)
        print(json.dumps(output,indent=2,ensure_ascii=False))
        return 0 if output['passed'] else 1
    except (ValueError,KeyError,TypeError,IndexError,OSError) as e:
        print(f'설정·입력 오류  {e}',file=sys.stderr)
        return 2

if __name__=='__main__':
    sys.exit(main())
