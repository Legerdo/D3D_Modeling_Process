"""관찰한 시트의 대략적인 배열에서 빈 곳을 찾아 자르기 후보만 제시한다."""

from html import escape
from pathlib import Path
import os
from urllib.parse import quote

import numpy as np

from scripts.base import ROOT, job, need, next_folder, safe, sha, write
from scripts.reference.inputs import originals, picture


def boundary(profile, seed, radius):
    size = len(profile)
    center = round(seed * size)
    span = max(1, round(radius * size))
    a, b = max(1, center - span), min(size - 1, center + span)
    need(a < b, "시트에 비해 구분선 간격이 좁습니다.")
    candidates = np.arange(a, b + 1)
    window = max(1, round(size * .0025))
    kernel = np.ones(2 * window + 1) / (2 * window + 1)
    smooth = np.convolve(profile, kernel, mode="same")
    cost = smooth[candidates] + .015 * np.abs(candidates - center)
    return int(candidates[cost.argmin()])


def partitions(rgb, columns, rows, cuts):
    """같은 간격은 탐색의 출발점으로만 사용한다. 좌우 끝과 상하 끝은 버리지 않는다."""
    need(len(columns) and all(type(n) is int and 1 <= n <= 32 for n in columns), "행별 열 수는 1~32입니다.")
    need(len(rows) == len(columns) - 1 and len(columns) <= 12, "행 구분선은 행 수보다 하나 적어야 합니다.")
    need(not cuts or all(n == len(cuts) + 1 for n in columns), "열 구분선은 각 행의 열 수보다 하나 적어야 합니다.")
    for positions in (rows, cuts):
        need(all(0 < v < 1 for v in positions) and sorted(set(positions)) == positions,
             "구분선은 0과 1을 제외한 오름차순 위치입니다.")
    height, width = rgb.shape[:2]
    need(width >= 16 * max(columns) and height >= 16 * len(columns), "구도 수에 비해 이미지가 작습니다.")
    step = 2 if width > 2500 else 1
    a = rgb[::step, ::step].astype("i2")
    low, high = a[:, :, :3].min(axis=2), a[:, :, :3].max(axis=2)
    ink = (low < 180) | (high - low > 33)
    if a.shape[2] == 4:
        ink &= a[:, :, 3] > 127
    h, w = ink.shape
    # 길게 이어진 가는 기준선과 바깥 테두리의 영향은 줄인다.
    rows_ink = ink[:, int(.06*w):int(.85*w)].sum(1)
    ys = [0] + [boundary(rows_ink, y, .039) for y in rows] + [h]
    boxes = []
    for r, n in enumerate(columns):
        top, bottom = ys[r:r+2]
        need(bottom - top >= 8, "행 경계가 겹칩니다. 처음 판독한 배치를 확인하세요.")
        profile = ink[top:bottom].sum(0)
        search = cuts or [k/n for k in range(1,n)]
        xs = [0] + [boundary(profile, x, min(.035, .36/n)) for x in search] + [w]
        for c, (x1,x2) in enumerate(zip(xs,xs[1:])):
            need(x2 - x1 >= 8, "열 경계가 겹칩니다. 열 수와 구분선을 확인하세요.")
            left, end = x1*step, min(width, x2*step)
            start, down = top*step, min(height, bottom*step)
            boxes.append(dict(row=r+1, column=c+1, crop=[left,start,end-left,down-start],
                              edge_ink=[int(profile[x1]), int(profile[x2-1])],
                              empty=not ink[top:bottom, x1:x2].any()))
    return boxes


def propose(arg, image, columns, rows=None, cuts=None):
    folder = job(arg)
    sources = originals(folder)["sources"]
    need(1 <= image <= len(sources), "등록한 원본 번호를 지정하세요.")
    entry = sources[image - 1]
    img = safe(folder, entry["path"], file=True)
    rows = rows if rows is not None else [i/len(columns) for i in range(1, len(columns))]
    boxes = partitions(np.asarray(picture(img)), columns, rows, cuts or [])
    need(sha(img) == entry["sha256"], "진단 중 원본이 변경되었습니다.")
    out = next_folder(safe(ROOT,"projects/_checks/sheets"),"run-")
    width, height = entry["size"]
    url = quote(os.path.relpath(img, out).replace(os.sep, "/"))
    page = [
        '<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
        '<title>시트 경계 제안</title><style>body{font:16px/1.6 system-ui;margin:1em auto;width:95%;background:#f5f5f2;color:#203442}',
        'div{position:relative}img{display:block;width:100%}a{position:absolute;outline:1px dashed #087561;color:#fff}',
        'a:hover,a:focus{background:#229e8022;outline:3px solid #d75426;z-index:1}b{background:#164947;font-size:12px}',
        'li:target{background:#f9d5ad}</style><h1>입력 경계 초안</h1><p>머리끝과 발끝, 얇은 장식, 이웃 침범과 방향을 실제 그림에서 살펴보세요. 원본·계획·마스크는 바꾸지 않았습니다.</p>',
        '<div><img alt="등록 원본" src="' + escape(url) + '">',
    ]
    for i, cell in enumerate(boxes):
        x, y, w, h = cell["crop"]
        page.append(f'<a href="#c{i}" style="left:{100*x/width}%;top:{100*y/height}%;width:{100*w/width}%;height:{100*h/height}%">'
                    f'<b>{cell["row"]}·{cell["column"]}</b></a>')
    page.append("</div><ol>")
    for i, q in enumerate(boxes):
        page.append(f'<li id="c{i}">{q["row"]}행 {q["column"]}열　{q["crop"]}　좌우 가장자리 표본 {q["edge_ink"]}'
                    + ("　전경을 찾지 못함" if q["empty"] else "") + "</li>")
    page.append('</ol><a style="position:static;color:#155" href="suggestions.json">제안 좌표</a></html>')
    write(out/"suggestions.json", dict(image=image, source=entry["sha256"], size=entry["size"],
          columns=columns, rows=rows, cuts=cuts, boxes=boxes, diagnostic_only=True))
    write(out/"index.html","\n".join(page))
    return dict(screen=(out/"index.html").relative_to(ROOT).as_posix(), boxes=len(boxes), diagnostic_only=True)
