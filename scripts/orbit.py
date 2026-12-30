"""회전 영상은 승인 BLEND를 다시 연다. 승인 GLB 재수입 근거와 촬영본을 연결한다."""
from .base import need, read, safe, sha


def receipt(assembly, video, movie):
    exchange = safe(assembly, "exchange")
    record = read(assembly, "capture.json")["files"]
    paths = ("candidate.blend", "exchange/asset.glb", "exchange/reopen.json",
             "exchange/shots.json", "exchange/roundtrip.json", "exchange/exchange.json")
    for key in paths:
        need(sha(safe(assembly, key, file=True)) == record.get(key), "영상의 승인 근거 불일치 "+key)
    need(read(exchange, "reopen.json") == read(video, "reopen.json"),
         "회전 영상의 재개방 장면·기본 자세·촬영 범위가 승인본과 다릅니다.")
    frames = safe(video, "frames")
    names = [f"{i:04d}.png" for i in range(144)]
    need({p.name for p in frames.iterdir()} == set(names), "회전 영상은 정확히 144프레임입니다.")
    return dict(version=1, mode="orbit-only", inputs={k:record[k] for k in paths},
                frames=[sha(safe(frames, k, file=True)) for k in names],
                movie=sha(movie), fps=24, size=[960,960])
