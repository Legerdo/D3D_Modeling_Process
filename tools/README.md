# D3D 공용 도구

[가동 전신](../docs/ACTIVE_DELIVERY.md)은 `python -B -m tools list activeDelivery`에서 저장 동작과 시험 절차를 확인한다. `delivery-trial 작업ID`는 모델 폴더를 바꾸지 않고 일곱 클립과 손, 표정과 영상을 다시 점검한다. `delivery-check 작업ID --trial r0001`은 보관한 결과를 읽기 전용으로 재검증한다. `reviewReuse`에서 조립 데이터, 후보 재사용, 회전 영상의 근거를 찾는다.

공용 전신의 [손가락 검사](../docs/HAND_PREVIEW.md)는 `python -B -m tools list 손가락`으로 찾는다. 표준 동작판 안의 손가락 탭에서 읽는다.

[파지 시험](../docs/GRASP.md)은 `python -B -m tools list 파지`로 찾는다. 구와 원통을 감싸는 방법, 얇은 판과 가는 물체 집기, 검지 고리의 진입과 이탈을 실제 피부에서 시험한다.

[전신 동작 열람](../docs/10-delivery.md)과 [원화의 수염 판독](../references/facial_hair.md)은 출력과 원화 준비에 자동 연결된다. 관련 도구는 `python -B -m tools list 전신동작`과 `python -B -m tools list 수염`으로 확인한다.

## 전신 파생 작업

[시범 작업의 순서](../docs/FULL_BODY_PILOT.md)와 [자료별 적용 범위](../references/full_body.md)를 먼저 대조한다. `body-check 작업ID`는 조형 전 역할과 대응을 확인하고 `--final`은 인계 후 실제 안구·목·모프 크기를 확인한다. `evidence 작업ID --save`는 조립의 첫 판독을 고정한 뒤 같은 화소의 반복 증거를 연결한다. `movement 작업ID --origin-portrait`는 원본이 일치하는 독립 파생 두 전신을 나란히 촬영한다. 새 연출의 `film`은 40초다.

[투영 대조](../docs/CAMERA.md) · `python -B -m tools camera-check 작업ID --details`는 원본 시점의 값과 실제 촬영 결과를 확인한다.

## 동작 결함 수선과 최종 판독

착지·인사·기립 전환처럼 동작 중에만 잠깐 겹치는 곳은 [프레임 사이의 교차](../docs/MOTION_REPAIR.md#프레임-사이의-교차)를 참조한다. `movement-between`은 편집본과 GLB의 지정 구간을 두 부품씩 나눠 재생한다.

[증상별로 원인을 찾고 바로 확인할 자세](../docs/MOTION_REPAIR.md)를 기록한다. `movement-check`는 앞 단계를 승인한 뒤 임시 배경 장면에서 단독 회전과 실제 클립을 함께 재생한다. `movement`는 최종 GLB의 부위별 변형 시점과 교차를 편집본과 대조하고 `Review`에 [요가 테스트](../docs/YOGA.md), 8방향 회전표와 사용자 판독 자료를 만든다. 동일 원화·관절·동작의 직전 인계가 있을 때만 `--before 이전작업ID`를 덧붙여 무릎·팔꿈치를 비교한다. 일반 작업의 `film`은 회전과 여섯 동작에 표정을 적용한 25초 영상을 검토 홈에 추가한다. `lineup`은 확인한 각 모델에 연결되는 `projects/_checks/comparisons/Motion.html` 한 개를 쓴다. `video-workspace`은 완성 MP4와 동일한 제작 임시본을 읽기 전용으로 조사한다. 정리 요청과 검증이 있을 때에만 `--apply`로 실행한다.


## 검토 폴더가 열려 사본을 교체하지 못할 때

일반 갱신은 `python -B pipeline.py collect 작업ID`로 한다. Windows가 모델의 Preview 폴더 이름 변경을 거부하고 승인 보관본은 완성된 경우에만 `python -B -m tools refresh-files 작업ID`로 교체할 파일 수와 용량을 확인한다. 같은 명령 뒤에 `--apply`를 붙이면 검증된 변경 파일만 같은 경로에서 갱신한다. 현재 파일을 직접 편집했거나 이전 파일을 제거해야 하면 중단한다. 준비 중 기존 자료를 바꾸지 않으며, 교체 도중 실패하면 대장과 파일을 역순으로 되돌린다. 복구 자체에 실패하면 보존한 위치를 오류에 표시한다. 열려 있는 브라우저에서는 다시 불러와야 새 내용이 보인다. 완료 후 모델명으로 `pipeline.py verify`를 다시 실행한다.

## 전신 가동과 의상 비교

바닥이 막힌 신발은 `python -B -m tools sole-check 작업ID --pose Yoga 824 --pose Jump 20`으로 아래 방향의 발 피부 가림도 확인한다. 이름이나 시점이 다른 인사는 해당 표에 맞춰 추가한다. [측정 조건과 예외](../references/sole_coverage.md)를 참조한다.

가동 눈과 착장을 동시에 검토하는 전신 리그에는 [제작·등록·검사 순서](../docs/MOVEMENT.md)를 사용한다. `python -B -m tools movement 작업ID`는 같은 인계본의 관절, 밑창과 의상을 대조하고 작업의 검토 홈을 준비한다. `pipeline.py collect` 후 해당 모델의 `Start.html`에서 조작한다.


같은 문제를 다시 풀기 전에 이곳에서 도구와 [참조](../references/README.md)를 찾는다. 일반 제작 명령은 [pipeline.py](../pipeline.py)와 [scripts](../scripts/)에 있다. 여기서는 모델을 넘어 재사용할 수 있는 계산·복구·추가 진단을 제공한다. 실행 위치는 프로젝트 루트다.

## 처음 시작할 때

```powershell
python -B -m tools list
python -B -m tools list 가중치
python -B -m tools check --require-git
python -B -m tools restore
python -B pipeline.py doctor
python -B -m tools doctor
```

목록과 보존 검사는 표준 Python만 필요하다. `restore`는 Python 의존성, 사용 가능한 경우 SciPy와 C++ 가속, 로컬 외관 렌더러 및 CPU 원단 솔버를 준비한다. 원단 WebGPU 패키지도 필요하면 `--webgpu`를 지정한다. Blender·Node.js·Chromium은 외부 프로그램이다. [최초 설치와 오프라인 준비](../references/dependencies.md)를 확인한다.

## 문제에서 시작하기

| 증상·목적 | 도구 | 결과 |
|---|---|---|
| 눈썹이 들뜨거나 미소·발화에서 입술과 눈매가 어긋남 | [얼굴 제어와 조합](../docs/GAZE_CROSS.md) · `list faceControls` · `gaze-batch 대장.json` | 이마 표면을 따르는 눈썹, 개별 감기와 입 모프, 중앙·끝·전환 자세와 장식 간섭 |
| 안구 돌출·가림·감기·상하 추종 | [가동 안구](../docs/EYES.md) · `gaze 파일.glb --settings plan.json` 또는 `gaze 작업ID` | 회전 중심, 실제 가림과 교차, 시선 한계 표본과 3D 화면 |
| 옆볼·입술 받침·턱이 사선에서 서로 어긋남 | [`list sculpt`로 찾는 곡면 도구](../docs/SCULPT.md) | 공통 위치 추정, 높이별 네 안, 입술선의 사선 여유·마감 방향과 GLB 대조 |
| 골격 기준이 형상 보정과 함께 움직이는지 확인 | [관절 원점 비교](../tests/sculpt_pivots.py) | `python -B tests/sculpt_pivots.py`로 동봉된 5종의 BLEND·GLB 관절을 대조한다. 개별 작업은 `form.refinement.pivots`에 등록한다. |
| 일부 변위·닫힘·비틀림을 재사용하고 싶음 | [단면 고리와 보조 함수](../references/sculpt.md) | 참조 고리·부분 대응 잔차·선택적 입술 틈·축 회전 분산 |
| 어떤 파일인지, 무엇을 조작할 수 있는지 모름 | `asset 작업ID` 또는 `asset 파일.glb` | 파일 해시, 부품, 표정, 삼각형과 클립 목록 |
| 규칙적인 시트에서 인물이 잘리거나 서로 섞임 | `sheet 작업ID --image 1 --columns 9 9 --rows .68` | 등록 전 원본 위 경계와 자르기 초안. 실제 배치에 맞춰 행·열 초기 위치를 지정한다. |
| 전체 후보는 달라도 특정 부위만 비슷함 | `variants 작업ID --part head --focus lower_face` | 인계본의 판독 영역에서 모든 쌍의 이동량과 중복을 대조한다. 승인 상태는 그대로 둔다. |
| 맨발로 바꿀 때 원래 얼굴이 움직이는지 확인 | `variants 작업ID --part head --focus lower_face --morph 실제키=1` | 대상 메시에서 원래 정점과 GLB 분할점을 연결한다. 지정한 키별·조합별로 눈높이·이마와 입 주변을 구분한다. |
| 정면은 맞고 사선에서만 입 옆이나 장식이 튀어나옴 | [profile](../references/geometry.md) | 같은 원화·카메라의 구간별 부호와 절대오차, 후보별 대조 |
| 의상·보석·안구가 붙을 표면을 따라야 함 | [geometry 모듈](../references/geometry.md) | 깊이와 대응 면, 단면 치수·색·법선 보간 |
| 와이어에 대각선이 너무 많이 보임 | `cage 작업ID --part 부품` | 편집본 원래 변과 GLB 분할 정점 대응. `--include-map`으로 실제 번호도 출력 |
| 고개를 숙이거나 입을 벌릴 때만 옷깃이 파고듦 | [contact](../references/contact.md) | 중립·회전·모프·클립의 부품 간 삼각형 교차와 최근접 거리 |
| 기본 두상 변위가 목 밖으로 샘 | `transition human_female --style anime` | 보호점 이동, 표정 25·50·75·100%와 두 삼각 분할의 교차 |
| 동작 중간 프레임·추가 사선이 궁금함 | `frames 작업ID --plan references/frames.json` | 공식 렌더러와 같은 방식으로 GLB를 복원해 PNG와 JSON 기록 |
| 이동한 검토 페이지 확인 | `page models/Example/Start.html` | 두 화면 폭의 링크·이미지·가로 잘림·외부 요청·실행 오류 |
| 기본 자산 누락 또는 원자료 변경 의심 | `sources` | 동봉 소체·변위 자료 검사. 원자료는 `--fetch` 또는 `--cache 폴더`로 추가 검사 |

표의 명령 앞에 `python -B -m tools`를 붙인다. 도움말은 각 명령 뒤에 `--help`를 쓴다. 실제 인계 승인에는 종전의 `audit`, `review`, `verify`를 사용한다. 보조 도구의 진단을 작품 승인으로 해석하지 않는다.

[1.7 설정과 사용 예](../docs/SCULPT.md) · [시편 검증](../validation/sculpt.md) · [1.6 기본 계약](../docs/FORM.md)

## 새 공통 기능을 만들 때

1. [도구 대장](catalog.json)의 용도·동일 기능·적용 한계와 [이관 사례](../references/intake.md)를 찾는다. 기존 기능이 있으면 보완하고 같은 실패를 잡는 시험을 추가한다.
2. 순수 기하와 보간은 `tools/geometry/`, 별도 판독은 `tools/review/`, 기본 제작 단계는 `scripts/`에 둔다. 적절한 분류가 없으면 정식 하위 폴더와 사용 예를 만든다. 모델 ID, 본 이름, 축, 부품과 수치 등은 요청 인수와 작업 설정으로 받는다. 작업별 호출부는 `projects/<대상명>/<작업ID>/`에 둔다.
3. [공통 참조 작성법](../references/README.md)을 따라 외부 출처와 버전을 고정한다. 대장에 `id`, `purpose`, `input`, `output`, `origin`, `use`, `check`, `paths`를 등록한다. 식별자는 영문으로 시작하고 48자 이내다. 보존된 도구의 소유 파일·예제를 명시한다. 이관할 때 원자료와 구현 권리를 따로 확인한다.
4. `python -B -m tools scan --models`를 실행한다. 임시 공간의 미분류 코드, 결과 폴더의 실행 도구, 제작 소스의 예전 임시 경로가 남으면 원인을 해결한다. 이전 연구용 파일의 의존은 별도로 표시한다. 검토를 피하려고 옛 지문을 추가하지 않는다.
5. 작업 종료 전 정상·실패 시험을 수행한다. 권한이 있을 때 공정·참조·시험만 Git에 선별해 추가하고 `python -B -m tools check --require-git`로 확인한다. 캐시 없는 사본에서 [재현 시험](../validation/tools.md)을 반복한다.

## 경계

- 진단은 원본을 읽기만 한다. 추가 사진은 `projects/_checks/frames/`, `page --capture`는 `projects/_checks/pages/`에 새 번호를 만든다. 모듈을 다른 프로젝트에서 쓸 때는 D3D 루트를 Python 모듈 경로에 올린 뒤 `from tools.geometry.projection import Camera`처럼 가져온다. 외부 입력 경로나 사용자 폴더를 소스에 하드코딩하지 않는다.
- `page`는 직접 신뢰하는 프로젝트 안의 HTML만 사용한다. 격리된 오프라인 브라우저에서 검사한다. 외부 페이지를 안전하게 분석하는 장치는 아니다. 웹 페이지 생성기나 ZIP 패키저도 포함하지 않는다.
- `check`, `scan`, `doctor`, `page`는 확인을 통과하면 종료값 0, 보고된 문제가 있으면 1, 설정·입력 오류면 2다. `contact`, `transition`, `profile` 등의 진단 명령은 계산을 마치면 0을 반환한다. 교차·차이와 미확인은 보고서로 판독한다.

### 안면 사선과 인사 확대

- [볼과 턱](../docs/FACE_VOLUME.md)은 `face-sections`의 사선 단면과 표시 모드, `face-turn`의 착장·소체 동시 회전으로 검토한다. 정면이 맞는 경우 이전 인계와 `movement 작업ID --face-before 이전작업ID --keep-width`로 정점 이동도 대조한다. 안와 밑의 별도 윤곽선이 잘려 처음으로 안쪽 복귀를 적용했다면 `--keep-width` 자리에서 `--check-socket`으로 실제 깊이·얼굴과 눈매를 대조한다.
- [인사의 눈](../docs/09-motion.md)은 `greeting-eyes`로 검사한다. 피부에 의한 가림, 눈 표면 자체의 가림과 감기 시점을 분리한다. `lineup --bands --faces`는 같은 표정의 전 모델 비교와 관절 비교를 하나의 화면에 넣는다.

- `face-sweep 작업ID --summary`는 실제 표정마다 양 사선에서 안와 아래·볼·윗입술 옆·턱의 굴곡이 가장 큰 곳을 찾는다. 정밀 회전, 중립선 겹침과 표정 순회는 같은 교환본의 검토실에서 확인한다.
