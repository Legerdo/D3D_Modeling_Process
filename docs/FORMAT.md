# 작업 폴더와 입력 형식

신규 리그 사람형의 `reference_manifest.json`과 `plan.json`에는 `handoff`가 함께 들어간다. 초기 범위와 단일 피부·분리 두상의 역할표는 [가동 전신 인계 기준](ACTIVE_DELIVERY.md)에서 확인한다. 과거에 잠근 작업에는 추가하지 않는다.

카메라별 `projection`과 `basis`, 서로 다른 방식이 섞이거나 같은 묶음에서 배율·높이가 크게 달라질 때 필요한 `projection_note`는 [카메라 등록](CAMERA.md)을 따른다.

신규 리깅 사람형에는 최초 등록의 `gaze=1`과 [계획의 안구 설정](EYES.md)이 함께 생긴다. 기존 작업에는 추가하지 않는다.

신규 1.7은 대장과 계획의 `form.version`이 정수 2다. 계획의 `form.refinement`에 [공통점·가동·입 부품 설정](SCULPT.md)을 두며 대장은 조형 버전과 원본 역할만 보관한다. 기존 작업 형식 3, 외관 1, 후보 2는 유지한다. 1.6 제작본에 1.7의 필드를 붙이거나 버전을 소급하지 않는다.

1.6은 작업 형식 3과 [외관 검사 형식 1](APPEARANCE.md)에 [후보 형식 2](CANDIDATES.md)와 [원본별 조형 설정](FORM.md)을 둔다. 최초 대장의 `candidates`와 계획의 `candidates.version`은 정수 2다. 대장과 계획의 `form.version`은 정수 1, `form.sources`는 원본 순서와 같은 문자열 배열이다. `source_analysis/registration.json`과 `appearance.json`은 `init`으로 생성하고 `prepare`와 `lock`에서 고정한다. 1.5의 후보 형식 1과 구형 2·3형식은 원래의 표식과 파일을 유지한다.

`init`이 만드는 작업 폴더 하나가 한 작업의 기준이다. 같은 대상의 원본과 이력은 [하나의 작업 보관함](10-delivery.md#모델별-출력)에 모은다. 기존 원본과 검토 기록은 유지한다. 아래는 최종 단계까지 진행한 작업 ID 내부다.

```text
projects/<대상명>/<대상명>_<날짜>_Blender/
  reference.*                 사용자가 준 원본 1
  reference_02.*              원본 2부터 있을 때만
  reference/README.md         외부 조사, 각 자료의 용도와 상충 조건
  reference/d3d-topology/     선택한 공용 소체와 참조 기록이 있을 때만 생성
  reference_manifest.json     원래 파일의 형식, 해상도와 SHA-256
  PRODUCTION.md  PARTS.md  VALIDATION.md
  plan.json                   부품·단계·촬영·기준점·quality
  candidates/<대상>/          적용할 부위의 대장, 비교 차수, 조형 안, 관찰·선발
  joints.json                 리그 작업의 검사 설정
  clothing.json               옷이나 가려진 외피의 검사 설정
  masks/                      수동 전경 마스크
  source_analysis/            원화 분리 화면과 빈 장면의 기준
  review_lock.json            원본과 카메라 등록 기록
  source/                     계획에 적은 단계별 .py 및 작업별 공용 모듈
  validation/stages/<단계>/r0001/
    candidate.blend           편집 가능한 조립 상태
    shots.json  measurements.json  measured.json
    capture.json  review.draft.json  review.json
    details/                   같은 구도의 부위별 원화와 렌더
    inspection.html  audit.draft.json  audit.json  audit.lock.json  (3형식 최종 조립)
    comparison.html  *.png
    exchange/                 최종 단계의 GLB와 재개방·재수입 대조
    checks/                   해당 작업의 관절 및 외피 판정
  <대상명>.blend  <대상명>.glb  preview.png
  comparison.html  comparison.png  README.md  delivery.json
  previews/orbit.mp4          영상도 요청한 경우
```

## plan.json

일반 JSON이며 주석과 같은 키의 중복을 사용하지 않는다. 작업 이름과 날짜 등 표기용 텍스트는 한국어로 작성해도 된다. 파일 경로에 쓰이는 단계·부품·그룹·동작·기준점 ID는 영문자로 시작하고 48자 이내에서 영문자, 숫자, 하이픈, 밑줄을 쓴다. 대소문자만 다른 이름이나 Windows 장치 이름은 피한다.

| 필드 | 누가 어떻게 채우는가 |
|---|---|
| version, name, kind, rig | 도구가 정한 스키마 3, 대상명, 유형과 리그 여부를 유지한다. |
| scope, scale_note, sources_note | 담당자가 사용처와 확인 범위, 단위·실제 치수, 시트마다 어디까지 채택했는지 적는다. |
| assumptions | 추정한 내용만 문자열 배열로 남긴다. |
| primary | 대표 시점 ID. 완성 정면이 있으면 해당 정면을 사용한다. |
| materials, uv_required | material 또는 vertex. vertex는 모든 부품에 활성 정점색이 있어야 한다. UV가 필요하면 uv_required를 true로 둔다. |
| limits | 기존 판정선은 임의 완화하지 않는다. 그림은 같은 측정선에 대한 차이를 보존하며 수치 통과를 강제하지 않는다. |
| form | 신규 등록의 원본 역할, 가시선·접촉·면 전환 관찰, 표정 키와 입술, 소체 전환·보호·단면·별도 구도. [예와 단위](FORM.md) |
| quality | [원화 정합성, 국소 검사, 경계와 장착물, 감사 방식](QUALITY.md)을 조형 전에 정한다. |
| probes | rest 이외에 실제로 움직일 동작 ID 배열. 리그가 있으면 적어도 한 가지를 만든다. |
| clearance | 서로 관통하면 안 되는 부품 ID 두 개씩을 묶은 배열. 예를 들어 [["cover","lever"]]로 등록한다. |
| wardrobe | 의복 또는 가려진 외피를 추가 검사한다. 사람형은 기본 true다. 의상이 없는 경우 false와 wardrobe_note에 사유를 적는다. 다른 대상도 필요한 경우 활성화한다. |
| views | 각 구도별 원본·마스크·촬영 정의다. [구도 양식](../templates/view.json)을 복사한다. |
| stages | 제작 순서와 부품, 검토할 구도·질문·영역을 기록한다. 마지막 ID는 assembly다. |

`rig`에는 [joints.json](CHECKS.md), `wardrobe`에는 [clothing.json](CHECKS.md)을 준비한다. 리그와 의상 검사를 모두 적용하면 최종 단계의 checks에 `joints`, `garment`를 모두 둔다. 사용하지 않은 검사는 확인된 결과에 포함하지 않는다.

## 구도를 적는 방법

```json
{
  "id": "front",
  "label": "정면",
  "level": "look",
  "image": 1,
  "direction": "front",
  "crop": [16, 32, 800, 1200],
  "mask": {"mode": "background", "rgb": [247,247,245], "tolerance": 8},
  "camera": {"yaw":0,"elevation":0,"target_m":[0,0,0.75],"span_m":1.8,"distance_m":null},
  "pose": "rest",
  "show": [], "hide": [], "restore": [],
  "note": "기준 자세의 정면. 바닥에 닿는 중심점을 고정했다.",
  "landmarks": [{"id":"seat","xy":[400,1100],"basis_px":1000,"stage":"form"}]
}
```

위 예시는 한 구도의 일부다. 3형식에서는 [품질 계획](QUALITY.md)의 세부 검사에서 이 구도 ID를 참조한다. 숫자는 예시다. `image`는 1부터 세는 원본 번호다. `crop`은 EXIF를 적용한 원본에서 [왼쪽, 위, 폭, 높이]다. 마스크는 해당 영역과 같은 크기로 만든다. 동일한 영역을 여러 방향에 중복 등록할 수 없다.

- `level`은 look(완성), head(두상), doll(본체), detail(추가 상세) 중 하나다. `direction`은 front, side, back, top, other 중 하나다. [촬영축과 크기](03-cameras.md)를 보고 결정한다. distance_m이 null이면 정투영이고 숫자이면 원근이다. 사진이 기울어진 경우 other로 남긴다.
- `mask.mode`는 alpha, background, manual을 지원한다. alpha는 알파 128 이상, background는 지정 색에서 각 채널의 허용차 이내인 테두리 연결 배경을 제거한다. manual은 `masks/<ID>.png`에 모드 1 또는 L, 0과 255만 있는 마스크를 준비한다.
- `show`가 비면 모든 누적 부품을 표시한다. 지정하면 해당 부품 또는 그룹만 표시한다. `hide`는 그중 제거할 부품 또는 그룹이다. `restore`는 해당 장면의 두 번째 촬영에서 복원할 목록이다. 이유는 note에 쓴다. 상면에서만 생략한 의상은 그 상면의 hide와 restore에 같은 그룹을 넣는다.
- `pose`는 코드가 실제로 구현한 자세 이름이다. `landmarks`의 xy는 잘라낸 장면의 좌상단 기준 픽셀이다. basis_px는 실제로 보이는 머리나 신체 등 기준 길이이며 stage는 위치를 검사할 최초 단계다. [제작 함수](BLENDER.md)로 같은 ID에 대응하는 정점이나 뼈를 고정한다. 기준점을 부품이 없는 허공에 별도로 두지 않는다.

## 단계

```json
{
  "id":"form", "title":"기본 구조",
  "parts":[{"id":"housing","group":"Frame","role":"내부 부품이 얹히는 지지대"}],
  "views":["front"],
  "regions":{"front":[240,700,320,440]},
  "checks":["shape","depth","base"]
}
```

ID는 이후 단계까지 한 번만 등록한다. 그룹 ID와 부품 ID의 이름을 구별한다. regions는 크롭한 사진 안의 부분 사각형이다. 현재 단계의 부품이 실제로 보이는 영역만 처음에 한정할 수 있다. 마지막 조립 검사는 전체 시점을 전체 화면으로 평가하므로 regions는 빈 객체다. 원본이 한 장뿐이라면 머리나 가려진 부분에 없는 각도를 꾸며내지 않고, 실제 관찰되는 영역으로 한정해 부분 검증을 인계한다.

## 신·구 형식

기존 2형식의 작업은 당시 계획을 그대로 사용한다. 과거 잠금과 인계 기록을 변환하거나 새 기준을 소급하지 않는다. 3형식은 `prepare`의 배율 대조와 [최종 감사](09-1-audit.md)를 포함한다. 이전 승인을 새 공정으로 다시 검증하려면 새 작업 번호로 등록한다.

이 문서는 새 경로 `pipeline.py`의 입력이다. `templates/views.legacy.json`과 `scripts/model_pipeline/check_views.py`, `check_dual.py`, `review_form.py`는 기존 자료를 재검증할 때만 사용한다. 파일 이름이 비슷해도 잠금 자료나 검토 양식은 서로 교체할 수 없다.
