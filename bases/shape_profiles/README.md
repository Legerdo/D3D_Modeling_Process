# 일반 사람형의 머리·치수 변위

[조형·검수 방법](../../docs/APPEARANCE.md) · [입력 자료 조사표](../../docs/research/2026-12-23-human-shape/targets.csv) · [변위별 출처와 원문 해시](catalog.json)

이 폴더는 일반 사람형 hm08의 동일 연결에서 사용하는 숫자 자료다. 기존 공용 소체 5종은 보존한다. 사용자 모델이나 제작 스크립트, 실행 파일을 포함하지 않는다.

| 출처 | 자료 | 변환 |
|---|---|---|
| [MakeHuman Community Cartoon 01](https://static.makehumancommunity.org/assets/assetpacks/cartoon01.html) | Spamrakuen의 머리 전용 anime와 toon 변위 2종, CC0-1.0 | 본체 13,380점의 변위와 기준 리그 양끝의 변위를 분리 |
| [MPFB2 고정 리비전](https://github.com/makehumancommunity/mpfb2/tree/232321450cb8f1090efb30dd70465c6749dc94d6/src/mpfb/data) | 팔·다리·목·가슴·허리·골반 등의 측정용 변위 20쌍, CC0-1.0 | 감소와 증가 자료를 각각 보관하고 작업에서 부호로 선택 |

`targets.npz` SHA-256은 `7f79b20c364a0cf2f4a38a1ce15b6536883bfa065a8faacd884b8ae15eebed50`이다. 원자료의 정점 번호를 유지하며 좌표는 `(X, −Z, Y) × 0.1`로 바꾼다. 면의 순서와 위상 해시는 카탈로그에서 확인한다. 각 `_rig` 배열은 자료 안의 관절 보조 큐브 또는 명시된 정점들의 평균 변위다. 표면점의 변위를 그대로 본 좌표로 쓰지 않는다.

`python -B pipeline.py shapes`로 표시 이름과 초기값을 확인한다. 애니형의 0.40, 반실사형의 0.16은 작업 시작을 위한 선택이다. 같은 망과 얼굴 변위라도 표정, 연령, 몸집에 따라 입술과 눈 주변이 달라진다. 목·쇄골 주변의 영향, 귀 뒤, 어깨와 표정 중간값을 다시 본다. [검증한 조건](../../validation/appearance.md)에 공용 자료와 작업별 판단의 경계를 남겼다.

### 자료를 재현할 때

제작용 설치에는 네트워크 재수집이 필요 없다. 자료 유지보수 시 비어 있는 새 위치에만 다음을 실행한다. 기존 파일을 덮어쓰지 않는다.

```powershell
python -B scripts/appearance/collect_shapes.py projects/_checks/shape-rebuild
```

프로그램은 조사표와 `bases/sources.json`에서 검토한 경로와 해시를 사용한다. 압축본과 원문을 따로 검증한다. NPZ는 `allow_pickle=False`로 연다. 묶음 파일의 압축 방식이 바뀌면 이름·자료형·크기와 각 배열의 실제 값도 대조한다. 원자료가 바뀌거나 위상이 다르면 자료 갱신과 시험을 먼저 수행한다.
