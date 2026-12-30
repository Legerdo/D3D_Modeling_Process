"""시선 설정을 받은 차수만 추가 제작·검수·뷰어 파일을 잠근다."""

from ..base import ROOT


def files():
    sources = [p for p in (ROOT/"scripts/gaze").iterdir() if p.suffix in {".py", ".js", ".html", ".css"}]
    sources.extend(ROOT/p for p in (
        "tools/geometry/eyes.py", "tools/geometry/brows.py", "tools/geometry/expressions.py",
        "references/face_poses.json", "scripts/presentation.py", "scripts/outputs.py",
    ))
    return sorted(sources)
