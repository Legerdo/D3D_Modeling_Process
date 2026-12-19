"""이미지 해시를 고정한 검토 양식을 만들고 작성된 관찰 기록만 반영한다."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
from check_dual import check, evaluate_stage, inside, load, locked, require, sha, stage_dir

ORDER=('head','body','hair','clothes','assembly')

def packet(root,stage,extra):
    lock,token=locked(root)
    index=ORDER.index(stage)
    if index: require(check(root,ORDER[index-1])['passed'],'앞 단계에 보류 항목이 있습니다.')
    d=stage_dir(root,stage)
    evaluate_stage(root,stage,lock,token,False)
    spec=lock['stages'][stage]
    files=[k+suffix+'.png' for k in spec['views'] for suffix in ('_actual','_inner','_overlay','_delta')]
    for key,row in load(d/'shots.json').items():
        if stage=='assembly' and 'dressed' in row:files.append(key+'_dressed.png')
    for f in extra:
        require(inside(d,f).suffix=='.png','보조 자료는 촬영 폴더의 PNG만 받습니다.')
        files.append(f)
    return dict(stage=stage,shots_sha256=sha(d/'shots.json'),lock_sha256=token,
                evidence={f:sha(inside(d,f)) for f in files},reviewer='',decision='hold',
                checks={k:'' for k in spec['inspect']},open_defects=[])

def review(root,stage,mode,extra):
    d=stage_dir(root,stage)
    require(d.resolve().is_relative_to(root) and d.is_dir(),'촬영 폴더가 필요합니다.')
    tmp=d/'review.draft.json'
    path=d/'review.json'
    require(all(not p.is_symlink() and p.resolve().parent==d.resolve() for p in (tmp,path)),'검토 파일 경로 오류')
    if mode=='prepare':
        data=packet(root,stage,extra)
        with tmp.open('x',encoding='utf8') as fp:json.dump(data,fp,indent=2,ensure_ascii=False)
        print(tmp)
        return
    record=load(inside(d,tmp.name))
    base=packet(root,stage,record['evidence'].keys())
    for k in ('stage','lock_sha256','shots_sha256','evidence'):
        require(base[k]==record[k],'양식 생성 뒤 자료가 바뀌었습니다. '+k)
    require(isinstance(record['reviewer'],str) and record['reviewer'].strip(),'검토자를 입력하세요.')
    require(record['decision'] in ('pass','hold'),'판정은 pass 또는 hold입니다.')
    require(isinstance(record['open_defects'],list) and bool(record['open_defects'])==(record['decision']=='hold'),'결함과 판정을 확인하세요.')
    require(all(isinstance(s,str) and s.strip() for s in record['open_defects']),'빈 결함 항목')
    for k in base['checks']:
        note=record['checks'].get(k)
        require(isinstance(note,str) and len(note.strip())>=8,'관찰을 작성하세요. '+k)
    if record['decision']=='pass':
        lock,token=locked(root)
        measured=evaluate_stage(root,stage,lock,token,False)
        require(measured['silhouette'] and measured['locations'],'실루엣 또는 기준점 미달')
    record['reviewed_at']=datetime.now().astimezone().isoformat()
    if path.exists():
        archive=d/('review.'+sha(path)+'.json')
        if not archive.exists():
            with archive.open('xb') as fd:fd.write(path.read_bytes())
        require(sha(archive)==sha(path),'이전 판정 보존에 실패했습니다.')
    tmp.write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n','utf8')
    tmp.replace(path)
    result=check(root,stage)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0 if result['passed'] else 1

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('stage',choices=ORDER)
    cli.add_argument('mode',choices=('prepare','record'))
    cli.add_argument('extra',nargs='*',help='추가로 대조할 상대경로 PNG 목록')
    args=cli.parse_args()
    try:
        return review(args.root.resolve(strict=True),args.stage,args.mode,args.extra)
    except (ValueError,OSError,KeyError,IndexError,TypeError) as e:
        print('검토 양식 오류  '+str(e),file=sys.stderr)
        return 2
if __name__=='__main__':sys.exit(main())
