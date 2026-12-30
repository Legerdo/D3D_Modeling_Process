"""검사 근거는 지우지 않고 같은 화소·구도·형식·채널의 판독 화면만 묶는다."""
from collections import Counter
from hashlib import sha256
from html import escape
from pathlib import Path
from urllib.parse import quote

from scripts.base import job, need, safe, read, sha, write


def slot(key):
    """다른 자세라도 앵글과 채널이 분명한 의상 사진만 묶는다. 모호한 구도는 독립 유지."""
    p=Path(key)
    if p.parent.name in {'native_coverage','glb_coverage'}:
        bits=p.stem.split('__')
        if len(bits)==3 and all(bits) and bits[2] in {"worn","cloth","clear","ids"}:
            return (p.parent.as_posix(),bits[1],bits[2])
    return (key,)


def group(stage,files):
    from PIL import Image
    by_frame={}; known=set();stream=set()
    pixels=unique=shown=0
    categories=Counter()
    for key,sig in sorted(files.items()):
        if Path(key).suffix.lower()!='.png':continue
        path=safe(stage,key,file=True)
        need(sha(path)==sig,"촬영 지문 불일치 "+key)
        with Image.open(path) as im:
            size=im.size
            data=im.convert("RGBA")
            marker=(*size,sha256(data.tobytes()).hexdigest())
        area=size[0]*size[1]
        stream.add(sig)
        pixels+=area
        if marker not in known:
            unique+=area
            known.add(marker)
        token=(slot(key),marker)
        if token not in by_frame:
            shown+=area
            by_frame[token]=dict(primary=key,sources=[],width=size[0],height=size[1],rgba=marker[-1])
        by_frame[token]["sources"].append(key)
        categories[Path(key).parent.as_posix()]+=1
    need(pixels>0,"판독할 촬영물이 없습니다.")
    count=sum(categories.values())
    return dict(source_count=count,bytes_distinct=len(stream),pixel_distinct=len(known),
                presentation_count=len(by_frame),source_area=pixels,distinct_area=unique,presentation_area=shown,
                categories=dict(categories),groups=list(by_frame.values()))


def board(data,source,title):
    groups=[]
    for item in data["groups"]:
        links=[]
        for path in item["sources"]:
            links.append(f'<a href="{source}/{quote(path)}">{escape(path)}</a>')
        refs='<br>'.join(links)
        if len(links)>1:
            refs=f'<details><summary>같은 화면 {len(links)}장 · 각 원본 열기</summary>{refs}</details>'
        groups.append(f'<figure><a href="{source}/{quote(item["primary"])}"><img src="{source}/{quote(item["primary"])}" '
                      f'loading="lazy" alt="{escape(item["primary"])}"></a><figcaption>{refs}</figcaption></figure>')
    return f"""<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)} · 촬영 근거</title><style>body{{margin:auto;width:94%;font:15px/1.6 system-ui;color:#162f3d;background:#f2f6f8}}
main{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(250px,100%),1fr));gap:10px}}figure{{background:white;margin:0;border-radius:8px;overflow:hidden}}
img{{background:#c3d0d7;width:100%;height:232px;object-fit:contain;display:block}}figcaption{{padding:10px;overflow-wrap:anywhere;font-size:13px}}
a{{color:#006256}}summary{{cursor:pointer}}</style><h1>{escape(title)} · 촬영 근거</h1>
<p>원본 {data['source_count']:,}장 중 같은 형식과 각도에서 채널과 RGBA 화소가 모두 같은 의상 사진만 묶었습니다. 판독할 화면은 {data['presentation_count']:,}개입니다.
원래 검사의 실행과 판정은 각각 유지됩니다. <a href="index.json">전체 대응표</a></p><main>{''.join(groups)}</main></html>"""


def open_review(arg,stage_id,*,save=False):
    from scripts import workflow
    root=job(arg)
    path=workflow.newest(root,stage_id)
    need(path is not None and path.parent.parent==root/'validation/stages',"촬영 단계가 없습니다.")
    record=read(path,"capture.json")
    need(record["id"]==stage_id and record['revision']==path.name,"촬영 차수 확인")
    if (path/"audit.draft.json").is_file():
        need((path/"audit.json").is_file(),"전체 자료는 최초 관찰을 고정한 뒤 열 수 있습니다.")
    data=group(path,record["files"])
    data.update(capture=sha(path/"capture.json"),job=root.name,stage=stage_id,revision=path.name)
    result={k:v for k,v in data.items() if k!="groups"}
    if save:
        directory=safe(root,"evidence/"+stage_id+"-"+path.name)
        directory.mkdir(parents=True,exist_ok=True)
        out=directory/"index.html"
        text=board(data,"../../"+path.relative_to(root).as_posix(),root.name+" · "+stage_id)
        if (directory/"index.json").exists():
            need(read(directory,"index.json")==data,"기존 촬영 대장이 다릅니다.")
        else:
            write(directory/"index.json",data)
        if out.exists():need(out.read_text("utf8")==text,"직접 편집한 촬영표를 확인하세요.")
        else:
            with out.open("x",encoding="utf8",newline="\n") as f:f.write(text)
        result["board"]=out.relative_to(root).as_posix()
    return result
