# D3D 공용 도구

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
