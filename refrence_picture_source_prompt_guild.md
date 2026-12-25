# 3D 정밀 조형·피팅용 2K 다각도 레퍼런스 제작 가이드 (기하학 잠금 & 1열 스트립 병기판)

Blender 수동 스컬프팅 및 다각도 실루엣 자동 정합(`prepare → lock` / Multi-view Silhouette Fitting) 파이프라인에서 발생하는 **회전 부호 역전, 비대칭 거울 반전, 구도별 A-포즈 팔 각도 편차, 상·하단 스케일 어긋남, 신발 굽 높이 불일치**를 원천 방어하도록 업그레이드된 **2K 완성 외형도 및 구체관절 구조도** 제작 가이드입니다.

[레이아웃 모드 선택](#레이아웃-모드-선택-2단-그리드-vs-1열-가로-스트립) · [한글 프롬프트 (2단 / 1열 병기)](#한글-프롬프트) · [영문 프롬프트 (2-Tier / 1-Row 병기)](#영문-프롬프트) · [실측 오류 검수 체크리스트](#기하학-정합성-및-위상-검수-체크리스트) · [상세 사용법 및 피팅 공차 가이드 (KR/EN)](#상세-사용-가이드-및-3d-피팅-운용법--detailed-user-guide--3d-fitting-protocol)

---

## 레이아웃 모드 선택: 2단 그리드 vs 1열 가로 스트립

사용 중인 이미지 생성 도구(Google Flow / Nano Banana 3, Imagen, Midjourney 등)의 지원 종횡비와 피팅 파이프라인 특성에 맞춰 아래 두 가지 버전 중 하나를 선택해 복사하세요.

| 구분 | 버전 A · 표준 2단 그리드 (16:9 와이드) | 버전 B · 1열 가로 스트립 (21:9 / 32:9 울트라와이드) |
|---|---|---|
| **배치 구조** | 좌측 전신(4×2단 + 상면) / 우측 두상(4×2단 + 상면) | 상단 전신 **8뷰 단일 수평열**(+상면) / 하단 두상 **8뷰 단일 수평열**(+상면) |
| **핵심 장점** | 캐릭터 1체당 픽셀 해상도(세로 크기)가 가장 크게 확보됨 | **단일 수평 기준선 1세트**를 8뷰가 직접 관통하여 **`CHIN` 선 누락 및 상·하단 키(Z-scale) 편차 원천 차단**, $0^\circ \to 315^\circ$ 순차 턴테이블 배열로 **각도 부호 역전 최소화** |
| **권장 해상도** | `2560 × 1440` (16:9 2K) | `3440 × 1440` (21:9 UWQHD) 또는 `2560 × 1080` 이상 |

| 파일 | 포함할 내용 (시트당 총 18뷰: 전신 9뷰 + 확대 두상 9뷰) | 3D 조형 및 `prepare → lock` 공정 시 권한 |
|---|---|---|
| **시트 1 · 완성 외형** | 착장 전신 8방위 회전(`0°~315°` 또는 `0°/±45°/±90°/±135°/180°`) + `TOP` 1뷰 & 민머리 확대 두상 동일 9뷰 | • **직교 뷰(`0°, ±90°, 180°`):** 외곽 치수 Hard Lock (비대칭 색상·기울기는 **`FRONT 0°` 단독 정본**)<br>• **$45^\circ$ 사선 뷰:** 의상 곡면 흐름 및 볼~턱선 참조 (Soft Constraint) |
| **시트 2 · 구조 소체** | 신발 굽 높이 보정이 적용된 회색 구체관절 전신 9뷰 + 관절 두상 9뷰 | • **직교 뷰:** 골격 길이, 관절 구체 중심점($X, Y, Z$), 날개/귀 소켓 좌표 1순위 잠금<br>• **$45^\circ$ 뷰:** 팔 벌림 편차 제외, 몸통(흉곽·골반)·두상 대각선 단면 곡률 보정 |

---

## 한글 프롬프트

### [한글 버전 A] 표준 2단 그리드 버전 (16:9 2K 캔버스용 — 부호·위상·포즈 교정판)

```text
대상 설정 (TARGET)
- 장르 / 출연작 / 이름: [장르 / 출연작 / 이름]

1단계: 사전 웹 검색 및 공식 외형·좌우 위상(Chirality) 명세 검증 (필수 선행 과정)

이미지 생성 도구를 호출하기 전에 반드시 위 '대상 설정' 캐릭터에 대해 웹 검색을 먼저 실행하여
공식 설정화, 캐릭터 위키, 3D 모델 뷰어, 공식 전신 일러스트를 확인하세요. (단, 출연작이
'오리지널'로 명시된 자작 캐릭터인 경우에만 웹 검색을 생략하고 입력된 외형 설명을 따릅니다.)

불확실한 기억에 의존해 색상이나 복장을 임의로 지어내지 말고, 검색으로 확인한 사실만을
바탕으로 아래 4가지 '검증된 외형 명세'를 텍스트로 먼저 간결하게 출력하세요.

1. 두상·헤어 및 해부학적 좌/우 비대칭 귀속: 정확한 머리색, 묶음 머리(트윈테일 등) 결속 위치,
   눈동자 색, 헤일로·모자·리본·귀·뿔의 기울기 및 캐릭터 본인 기준 좌/우(Character's anatomical
   Left vs. Right) 위치를 화면 좌/우와 혼동하지 않도록 명확히 구분해 기술.
2. 공식 기본 의상 / 외부 장갑 및 비대칭 매핑 (360도): 메인·보조 컬러, 좌우 다리 스타킹/장갑
   색상 차이(정면 0°에서는 화면 좌측=캐릭터 우측, 후면 180°에서는 화면 우측=캐릭터 우측으로
   반드시 반전됨을 명시), 신발 밑창·굽의 정확한 두께, 등·후면 노출 및 구조.
3. 공식 신장 및 체형 비례: 공식 프로필 키, 고유 등신대(Head-to-body ratio), 흉곽·골반 단면
   볼륨 및 비인간 특수 골격 여부.
4. 특수 파츠 및 정확한 소켓 개수·좌표: 날개(등 견갑골 좌우 2개), 트윈테일/뿔/동물 귀(두개골
   좌우 대칭 2개 등), 꼬리(천골 1개), 부유형 헤일로(정수리 수직축 마커) 등 부착 기저부의 정확한
   개수와 위치(절대 후두부 중앙 단일 구멍으로 임의 병합 금지).

2단계: 기하학·위상 잠금 2K 순수 정투영 3D 모델링 도면 2장 생성 (16:9 2단 그리드)

1단계에서 확정된 명세를 누락 없이 반영하여, 정밀 3D 조형 및 자동 실루엣 피팅(Multi-view
Silhouette Fitting)용 2K(2560x1440, 16:9) 기술 레퍼런스 도면 2장을 개별 이미지로 생성하세요.

[5대 절대 기하학 및 카메라 좌표계 잠금 규칙 - 최우선 적용]
1. Blender 카메라 회전 부호 및 시선 방향 통일 (Camera Azimuth & Facing Lock):
   상단 열과 하단 열의 회전 부호 역전을 방지하기 위해 모든 각도 라벨과 캐릭터 코 끝(시선)이
   향하는 2D 화면 방향을 아래 규칙으로 100% 통일하세요.
   - FRONT (0°): 정면 응시
   - +45° (FRONT-LEFT), +90° (LEFT-FACING PROFILE), +135° (BACK-LEFT): 캐릭터의 코 끝이
     모두 **화면 왼쪽 가장자리(←)**를 향함 (캐릭터 본인의 우측 반신이 카메라를 향함).
   - -45° (FRONT-RIGHT), -90° (RIGHT-FACING PROFILE), -135° (BACK-RIGHT): 캐릭터의 코 끝이
     모두 **화면 오른쪽 가장자리(→)**를 향함 (캐릭터 본인의 좌측 반신이 카메라를 향함).
   - BACK (180°): 정후면 응시
   - TOP (0°): 정수리 수직 상면도이며, **코 끝(안면 정면)이 반드시 화면 아래쪽(6시 방향, ↓)**을 향함.
2. 비대칭 거울 복사 금지 (Anti-Mirroring Chirality Rule):
   좌우 스타킹 색상, 비대칭 소매/장식, 헤일로 기울기를 거울처럼 대칭 복사하지 마세요. 캐릭터의
   해부학적 우측 다리 색상은 FRONT(0°)와 ±45°에서 화면 왼쪽에, BACK(180°)과 ±135°에서는 반드시
   화면 오른쪽에 위치해야 하며, +90°(← 시선) 측면도에서는 캐릭터 우측 다리가, -90°(→ 시선)
   측면도에서는 캐릭터 좌측 다리가 정확히 보여야 합니다.
3. 360도 강체 A-포즈 잠금 (Rigid A-Pose Spatial Lock — 차렷 및 T-포즈 변형 금지):
   모든 뷰에서 양팔을 정확히 45도 하향으로 고정한 단일 강체(Rigid statue)를 회전시킨 것처럼
   그리세요.
   - 정면(0°)/후면(180°): 팔을 몸에 붙인 차렷 자세 금지(손목 중심이 골반 외곽에서 주먹 1.5개 간격 유지).
   - 측면(±90°): 팔을 수직으로 길게 늘어뜨려 손목이 허벅지까지 내려오는 오류 금지! 45도 벌린
     팔을 옆에서 정투영했으므로 팔이 몸통 중앙선과 겹치되 겉보기 길이가 단축되어 손목이 반드시
     정면도와 동일한 `WRIST` 수평선 높이에 멈춰야 합니다.
   - 상면(TOP 0°): 양팔을 수평 T-포즈로 넓게 펴는 오류 금지! 45도 하향 경사로 인해 어깨~손목의
     수평 투영 길이가 약 70%(cos 45°)로 짧게 줄어든 동일 A-포즈를 유지하세요.
4. 11개 고정 수평 기준선 상·하단 100% 동일 기입 (11 Mandatory Datum Lines):
   상단 열과 하단 열 모두 왼쪽 여백에 아래 11개 라벨과 수평 보조선을 **단 하나도 누락하지 말고
   (`CHIN` 누락 절대 금지)** 동일한 픽셀 간격으로 기입하세요:
   `CROWN`(정수리), `EYE`(동공 중심), `CHIN`(턱 끝), `SHOULDER`(어깨 관절 중심), `BUST`(가슴),
   `WAIST`(허리), `HIP`(고관절 중심), `WRIST`(손목 관절 중심), `KNEE`(무릎 관절 중심),
   `ANKLE`(발목 관절 중심), `SOLE / GROUND`(접지 기준선).
   상단 열과 하단 열의 `CROWN`~`SOLE` 총 픽셀 높이는 1:1로 완전히 같아야 하며, 모든 45도 사선
   뷰에서 상하 투시 기울기(Pitch = 0°, Roll = 0°)를 완전히 배제한 순수 정투영만 적용하세요.
5. 신발 굽 두께 보정 (Footwear Heel Offset Consistency):
   시트 1의 캐릭터가 굽이 있는 신발/부츠를 신은 경우, 시트 2의 맨발 구체관절 소체는 다리를 임의로
   늘리지 말고 **시트 1의 신발 밑창·굽 두께만큼 맨발 발바닥을 `SOLE / GROUND` 선에서 위로 띄워
   (Floating by heel height)** 두 시트의 `ANKLE`~`CROWN` 모든 관절 높이가 1mm 오차 없이 겹치게 하세요.

시트 1: 2K 검증된 완성형 캐릭터 다각도(전신 9뷰 + 민머리 두상 9뷰) 도면 (1장)

- 좌측 메인 패널 (착장 전신 9뷰 - 2단 그리드):
  * 맨 위 중앙: `TOP (0°)` (코 끝 6시 방향 고정, A-포즈 단축 투영 유지).
  * 1열(상단 직교 4뷰): `FRONT (0°)`, `LEFT-FACING (+90°, 코←)`, `BACK (180°)`, `RIGHT-FACING (-90°, 코→)`.
  * 2열(하단 사선 4뷰): `FRONT-LEFT (+45°, 코←)`, `FRONT-RIGHT (-45°, 코→)`, `BACK-LEFT (+135°, 코←)`, `BACK-RIGHT (-135°, 코→)`.
- 우측 보조 패널 (확대 민머리 두상 베이스 9뷰 - 2단 그리드):
  * 모발, 헤일로, 모자, 귀, 뿔을 모두 제거한 민머리(BALD) 확대 두상을 좌측 패널과 동일한 각도·시선
    배열(`TOP (BALD)` + 상단 직교 4뷰 + 하단 사선 4뷰)로 정렬.
  * 중요: 하단 ±45°/±135° 두상에서 위에서 내려다보는 부감(High-angle)을 절대 섞지 말고 **눈동자
    중심과 귀 구멍(이도) 중심이 동일한 수평선**에 놓이게 그리며, 제거된 파츠(양갈래 결속부 좌우
    2곳, 뿔/동물 귀 좌우 2곳 등)의 실제 개수와 위치를 소형 원형 마커로 정확히 표시하세요.

시트 2: 동일 비례·굽 보정 2K 구체관절 마네킹 소체 다각도(전신 9뷰 + 두상 9뷰) 도면 (1장)

- 레이아웃 및 포즈: '시트 1'과 100% 동일한 16:9 2단 그리드, 동일한 11개 수평 기준선 간격, 동일한
  시선 방향 부호(`+`는 코←, `-`는 코→), 동일한 강체 A-포즈(측면 ±90° 차렷 변형 금지, 상면 T-포즈
  금지), 그리고 신발 굽 높이만큼 띄운 맨발 높이 적용.
- 소켓 및 관절 표현: 의상·머리카락·날개·꼬리·뿔을 모두 제거한 무광 중성 회색 레진 산업용 구체관절
  소체(피부 질감 및 성적 묘사 배제). 목·어깨·팔꿈치·손목·흉추·고관절·무릎·발목에 정원(True circle)
  기계식 구형 볼 조인트를 배치하고, 등판 날개(좌우 2개 소켓) 및 두개골 부착물(실제 파츠 개수에
  맞춘 좌우 대칭 소켓, 후두부 임의 단일 구멍 생성 금지) 위치에 정밀 원형 소켓 포트를 표시하세요.
```

---

### [한글 버전 B] 1열 가로 스트립 버전 (21:9 울트라와이드 캔버스용 — 스케일·보조선 오차 원천 차단판)

> **특징:** 전신 8개 회전 뷰를 위아래로 나누지 않고 **단 하나의 연속 수평 기준선 세트 위에 $45^\circ$ 간격 턴테이블 순서대로 일렬 배치**하여, 2단 그리드에서 발생하던 하단 열 `CHIN` 보조선 누락, 상·하단 키 차이, `±90°`와 `±45°` 간의 회전 방향 착오를 구조적으로 제거합니다.

```text
대상 설정 (TARGET)
- 장르 / 출연작 / 이름: [장르 / 출연작 / 이름]

1단계: 사전 웹 검색 및 공식 외형·좌우 위상(Chirality) 명세 검증 (필수 선행 과정)

이미지 생성 도구를 호출하기 전에 반드시 위 '대상 설정' 캐릭터에 대해 웹 검색을 먼저 실행하여
공식 설정화, 캐릭터 위키, 3D 모델 뷰어, 공식 전신 일러스트를 확인하세요. ('오리지널' 자작
캐릭터인 경우에만 웹 검색을 생략하고 입력된 설명을 따릅니다.)
검색 사실만을 바탕으로 아래 4가지 '검증된 외형 명세'를 텍스트로 먼저 출력하세요.

1. 두상·헤어 및 해부학적 좌/우 비대칭 귀속: 머리색, 묶음 구조, 눈동자 색, 헤일로·장식·귀·뿔의
   기울기 및 캐릭터 본인 기준 좌/우(Anatomical Left/Right) 위치.
2. 공식 기본 의상 / 외부 장갑 및 360도 비대칭 매핑: 컬러 팔레트, 좌우 스타킹/소매 비대칭 색상,
   신발 밑창·굽 두께, 등·후면 구조.
3. 공식 신장 및 체형 비례: 프로필 키, 등신대, 흉곽·골반 볼륨 및 특수 골격 여부.
4. 특수 파츠 및 정확한 소켓 개수·좌표: 날개(등 좌우 2개), 귀/뿔/트윈테일 기저부(좌우 2개), 꼬리
   등의 정확한 결합 위치와 개수(후두부 중앙 단일 구멍 임의 병합 금지).

2단계: 단일 수평선 관통형 '1열 가로 스트립(Single-Row Turntable Strip)' 2K 울트라와이드 도면 2장 생성

1단계의 명세를 반영하여, **21:9 울트라와이드 고해상도(3440x1440급)** 캔버스에 전신 스트립(상단)과
확대 두상 스트립(하단)을 배치한 3D 모델링·실루엣 피팅 도면 2장을 개별 이미지로 생성하세요.

[1열 연속 턴테이블 기하학 잠금 규칙 - 최우선 적용]
1. 0°→315° 연속 45도 턴테이블 1열 배열 (Continuous 8-Step Turntable Sequence):
   위아래 줄 바꿈으로 인한 스케일 오차와 부호 역전을 막기 위해, 8개 수평 회전 뷰를 왼쪽에서
   오른쪽으로 **정확히 45도씩 한 방향으로 연속 회전하는 1열 가로 스트립**으로 나란히 세우세요:
   `[1] 0° (FRONT, 정면)` → `[2] +45° (FRONT-LEFT, 코←)` → `[3] +90° (PROFILE, 코←)` →
   `[4] +135° (BACK-LEFT, 코←)` → `[5] 180° (BACK, 정후면)` → `[6] -135° / 225° (BACK-RIGHT, 코→)`
   → `[7] -90° / 270° (PROFILE, 코→)` → `[8] -45° / 315° (FRONT-RIGHT, 코→)`, 그리고 우측 끝
   전용 칸에 `[9] TOP (0°, 코 끝 6시↓ 방향 고정)`을 배치합니다.
   (즉, 2·3·4번 뷰는 코가 모두 화면 왼쪽 `←`을 향하고, 6·7·8번 뷰는 코가 모두 화면 오른쪽 `→`을
   향하므로 방향 혼동이 발생하지 않고 비대칭 스타킹·장식이 3차원 회전 순서대로 자연스럽게 돌아갑니다.)
2. 단일 관통 수평 기준선 11개 고정 (Single Unbroken 11-Line Datum Rail):
   캔버스 왼쪽 끝에서 8번 뷰 오른쪽 끝까지 끊기지 않고 일직선으로 관통하는 **단 1세트의 11개
   수평 보조선**(`CROWN`, `EYE`, `CHIN`, `SHOULDER`, `BUST`, `WAIST`, `HIP`, `WRIST`, `KNEE`,
   `ANKLE`, `SOLE / GROUND`) 위에 8개 전신 뷰를 모두 세워, 모든 각도의 수직 치수(Z-height)와
   관절 높이를 물리적으로 100% 일치시키세요. 모든 뷰는 투시 없는 순수 정투영(Pitch 0°, Roll 0°)입니다.
3. 강체 A-포즈 고정 및 신발 굽 오프셋 동기화:
   8개 회전 뷰와 `TOP` 뷰 모두 양팔을 45도 하향으로 고정한 동일 강체 A-포즈를 유지하세요(정면 차렷
   금지, ±90° 측면에서 팔을 수직으로 내려 손목이 `WRIST` 선 아래로 처지는 오류 금지, `TOP` 뷰
   T-포즈 금지). 시트 2(맨발 소체)는 시트 1의 신발 굽 두께만큼 발바닥을 `SOLE / GROUND` 선에서
   위로 띄워 `ANKLE`~`CROWN` 높이를 시트 1과 1:1로 일치시키세요.

시트 1: 21:9 울트라와이드 완성형 캐릭터 1열 가로 스트립 도면 (전신 9뷰 + 민머리 두상 9뷰)

- 상단 메인 밴드 (착장 전신 1열 가로 스트립 8뷰 + 우측 상면도 1뷰):
  * 단일 11개 수평 보조선 레일 위에 `0° → +45°(←) → +90°(←) → +135°(←) → 180° → -135°(→) → -90°(→) → -45°(→)` 순서로 전신 8뷰를 등간격 일렬 배치하고, 우측 끝 구역에 `TOP (0°, 코↓)` 배치.
  * 좌우 비대칭 색상(스타킹 등)과 장식 기울기가 거울 반전 없이 실제 360도 턴테이블 회전 위상대로 정확히 이동해야 함.
- 하단 보조 밴드 (확대 민머리 두상 베이스 1열 가로 스트립 8뷰 + 우측 두상 상면도 1뷰):
  * 모발·헤일로·장식·귀·뿔을 모두 제거한 확대 민머리(BALD) 두상을 상단 전신과 완전히 동일한 `0° → +45°(←) → +90°(←) → +135°(←) → 180° → -135°(→) → -90°(→) → -45°(→)` 1열 순서 + 우측 끝 `TOP (BALD, 코↓)`로 배치.
  * 연속 수평 보조선(`CROWN`, `BROW`, `EYE / EAR CANAL`, `NOSE`, `CHIN`, `NECK BASE`)을 8개 두상에 일직선으로 관통시켜 ±45° 두상의 부감(High-angle) 왜곡을 차단하고, 귀·뿔·양갈래 결속 기저부는 실제 개수대로 소형 원형 마커로 표시.

시트 2: 21:9 울트라와이드 구체관절 마네킹 소체 1열 가로 스트립 도면 (전신 9뷰 + 두상 9뷰)

- 레이아웃: '시트 1'과 100% 동일한 21:9 상·하 2밴드 1열 가로 스트립 구조(`0° → +45° → +90° → +135° → 180° → -135° → -90° → -45°` + 우측 끝 `TOP`).
- 상단 메인 밴드 (구체관절 전신 소체 1열 8뷰 + `TOP` 1뷰): 의상·모발·날개·꼬리·뿔을 제거하고 신발 굽 높이만큼 발바닥을 지면선에서 띄운 동일 강체 A-포즈 무광 중성 회색 구체관절 소체. 단일 11개 수평 보조선 위에 모든 구형 관절 볼(목·어깨·팔꿈치·손목·고관절·무릎·발목)의 중심이 일직선으로 꿰어지듯 정렬되며, 등판 날개 등은 정확한 쌍(2개)의 원형 소켓 포트로 표시.
- 하단 보조 밴드 (구체관절 확대 두상·목 관절 1열 8뷰 + `TOP` 1뷰): 피부 묘사가 없는 회색 마네킹 두개골과 턱·목 구형 볼 조인트, 좌우 대칭 부착 소켓(후두부 중앙 단일 구멍 생성 금지)을 단일 수평 보조선 레일 위에 1열로 정렬.
```

---

## 영문 프롬프트

### [English Version A] Standard 2-Tier Grid (16:9 2K Canvas — Sign, Chirality & Pose Corrected)

```text
TARGET SUBJECT
- Genre / Source Work / Name: [Genre / Source Work / Name]

STEP 1: MANDATORY WEB SEARCH & CANONICAL CHIRALITY VERIFICATION (EXECUTE FIRST)

Before invoking the image generation tool, you MUST execute a web search on the 'TARGET
SUBJECT' above to verify official character setting sheets, wiki profiles, 3D model viewers,
and canonical full-body artwork. (Skip web search ONLY if Source Work is explicitly 'Original'.)

Compile and output a brief 'Verified Visual & Chirality Spec' in text covering these 4 items:

1. Head, Hair & Anatomical Left/Right Asymmetry: Exact hair color, twin-tail/bun root
   locations, eye color, and tilt/placement of halos, headwear, ears, or horns explicitly
   defined by the CHARACTER'S ANATOMICAL LEFT vs. RIGHT (do not confuse with viewer's left/right).
2. Default Costume / Armor & 360° Asymmetric Mapping: Color palette, asymmetric leg/stocking
   or sleeve colors (explicitly noting that Character's Right Leg appears on Viewer's Left at
   0° Front, and MUST flip to Viewer's Right at 180° Back), exact footwear sole/heel thickness,
   and back design.
3. Canonical Physique & Scale: Official height, head-to-body ratio, ribcage/pelvis cross-section
   volumes, and any non-human skeletal traits.
4. Special Appendages & Exact Socket Count/Coordinates: Exact count and bilateral root
   coordinates of wings (e.g., 2 bilateral scapular sockets), ears/horns/hair-ties (2 bilateral
   cranial markers—NEVER merge into a single center-occipital hole), tails, or halo axis.

STEP 2: GENERATE 2 GEOMETRICALLY LOCKED 2K ORTHOGRAPHIC SHEETS (16:9 2-TIER GRID)

Strictly locking in every detail from Step 1, generate 2 separate 2K widescreen (2560x1440,
16:9) technical 3D modeling & silhouette-fitting reference sheets.

[5 MANDATORY GEOMETRIC, AZIMUTH & POSE LOCKING RULES]
1. Unified Camera Azimuth Sign & Screen-Facing Direction (No Sign Inversion):
   To match Blender turntable camera conventions and prevent sign flips between rows, enforce
   this exact nose/gaze screen direction for every label:
   - `FRONT (0°)`: Facing straight forward.
   - `+45° (FRONT-LEFT)`, `+90° (LEFT-FACING PROFILE)`, `+135° (BACK-LEFT)`: Character's nose
     MUST point toward the **LEFT edge of the image (`←`)** (exposing character's right side).
   - `-45° (FRONT-RIGHT)`, `-90° (RIGHT-FACING PROFILE)`, `-135° (BACK-RIGHT)`: Character's nose
     MUST point toward the **RIGHT edge of the image (`→`)** (exposing character's left side).
   - `BACK (180°)`: Facing straight away.
   - `TOP (0°)`: Vertical overhead view with the **nose/face pointing strictly DOWNWARD toward
     the bottom of the frame (6 o'clock, `↓`)**.
2. Strict 3D Chirality Preservation (Zero Mirror-Flipping):
   NEVER mirror-copy asymmetric stocking colors, sleeve details, or halo tilts! Track true 3D
   rotation: an element on the Character's Right Leg sits on screen-left in `0°`, `+45°`, `-45°`,
   is the visible foreground leg in `+90° (nose ←)`, is occluded in `-90° (nose →)`, and MUST
   sit on screen-right in `180°`, `+135°`, `-135°`.
3. Rigid 360° A-Pose Lock (No Attention-Drop on ±90°, No T-Pose on TOP):
   Treat the figure as a frozen rigid statue with straight arms locked at 45° downward:
   - In `0° / 180°`: Keep wrists 1.5 fist-widths outside the hips on the `WRIST` line.
   - In `±90° Profiles`: NEVER drop the arm straight vertically down to the thigh! Because the
     arm is angled 45° outward, its orthographic side projection is foreshortened vertically so
     the wrist MUST terminate on the exact same `WRIST` horizontal datum line as the Front view.
   - In `TOP (0°)`: NEVER spread arms into a 90° horizontal T-pose! Foreshorten horizontal arm
     span to ~70% ($\cos 45^\circ$) matching the 45° downward A-pose.
4. Identical 11 Horizontal Datum Lines on BOTH Tiers (Never Omit `CHIN`):
   Draw and label ALL 11 horizontal datum lines identically on BOTH the upper tier and lower
   tier with identical pixel spacing from `CROWN` to `SOLE / GROUND`:
   `CROWN`, `EYE`, `CHIN` (mandatory on both rows), `SHOULDER`, `BUST`, `WAIST`, `HIP`,
   `WRIST`, `KNEE`, `ANKLE`, `SOLE / GROUND`. Enforce pure orthographic projection (`Camera
   Pitch = 0°`, `Roll = 0°`) with zero high-angle tilt on all 45° views.
5. Footwear Heel-Height Offset on Sheet 2:
   If the character wears heels/boots in Sheet 1, do NOT stretch the bare legs in Sheet 2 to
   touch the ground. Hover Sheet 2's bare soles above `SOLE / GROUND` by the exact heel/sole
   thickness of Sheet 1 so `ANKLE`, `KNEE`, `HIP`, and `CROWN` align 1:1 across both sheets.

SHEET 1 OF 2: 2K VERIFIED CHARACTER TURNAROUND (9-VIEW) & BALD HEAD BASE (9-VIEW)

- Left Main Panel (Clothed Full-Body 9-View — 2-Tier Grid):
  * Top Margin: `TOP (0°)` (nose pointing 6 o'clock `↓`, foreshortened A-pose).
  * Upper Row (Orthogonal 4-View): `FRONT (0°)`, `LEFT-FACING (+90°, nose ←)`, `BACK (180°)`, `RIGHT-FACING (-90°, nose →)`.
  * Lower Row (45° Turntable 4-View): `FRONT-LEFT (+45°, nose ←)`, `FRONT-RIGHT (-45°, nose →)`, `BACK-LEFT (+135°, nose ←)`, `BACK-RIGHT (-135°, nose →)` at identical pixel height and all 11 datum lines.
- Right Sub-Panel (Enlarged Hairless Bald Head Base 9-View — 2-Tier Grid):
  * Enlarged bald head base (all hair, halo, headwear, ears, horns removed) in the exact same
    9-view azimuth layout (`TOP (BALD, nose ↓)` + Upper Orthogonal 4-View + Lower 45° 4-View).
  * Enforce zero camera pitch on lower 45° heads (**pupil centers and ear canals must lie on
    the exact same horizontal datum line**), marking verified bilateral attachment roots with
    clean small circular markers.

SHEET 2 OF 2: 2K HEEL-CALIBRATED ARTICULATED GRAY PROPORTION MANNEQUIN (18-VIEW)

- Layout & Pose: Exact 16:9 2-tier mirror of Sheet 1, sharing identical 11 datum line heights,
  identical screen-facing azimuth signs (`+` nose `←`, `-` nose `→`), identical rigid A-pose
  (foreshortened side arms ending at `WRIST`, foreshortened `TOP` arms), and bare feet hovering
  above `SOLE / GROUND` by Sheet 1's heel thickness.
- Material & Sockets: Matte neutral gray resin industrial CAD ball-jointed dummy (featureless
  non-skin surface, zero sexualized detail) with true-circle spherical ball joints at neck,
  shoulders, elbows, wrists, torso, hips, knees, and ankles. Replace wings and head appendages
  with accurate **bilateral pairs** of circular mechanical mounting sockets (strictly NO random
  single center hole on the back of the skull).
```

---

### [English Version B] Single-Row Horizontal Strip (21:9 Ultrawide — Zero Scale Drift & Zero Sign Flip)

> **Why use Version B:** Placing all 8 rotation angles on **one unbroken horizontal datum rail** in sequential $45^\circ$ turntable order (`0° → 315°`) physically eliminates top-vs-bottom row height drift, prevents missing `CHIN` lines, and stops `±90°` vs. `±45°` sign confusion.

```text
TARGET SUBJECT
- Genre / Source Work / Name: [Genre / Source Work / Name]

STEP 1: MANDATORY WEB SEARCH & CANONICAL CHIRALITY VERIFICATION (EXECUTE FIRST)

Execute a web search on the 'TARGET SUBJECT' to verify official character sheets, 3D viewers,
and full-body art (skip ONLY if 'Original'). Output a brief 'Verified Visual & Chirality Spec':
1. Head, Hair & Anatomical Left/Right Asymmetry (hair roots, eye color, halo/horn/ear tilt).
2. Default Costume / Armor & 360° Asymmetric Mapping (colors, left vs. right leg/sleeve
   asymmetry across Front/Back, exact footwear sole/heel thickness).
3. Canonical Physique & Scale (official height, head-to-body ratio, cross-section volumes).
4. Special Appendages & Exact Bilateral Socket Coordinates (exact pair counts for wings,
   ears/horns/hair-ties—never merge bilateral roots into a single center skull hole).

STEP 2: GENERATE 2 ULTRAWIDE 'SINGLE-ROW TURNTABLE STRIP' 2K REFERENCE SHEETS (21:9)

Locking in Step 1, generate 2 separate **21:9 Ultrawide (3440x1440 class)** orthographic CAD
reference sheets organized into two clean horizontal bands (Upper Full-Body Strip + Lower
Enlarged Head Strip).

[SINGLE-ROW CONTINUOUS TURNTABLE LOCKING RULES]
1. Sequential 8-Step 45° Turntable Strip + Right-End TOP View:
   Arrange the 8 horizontal rotation views in a **SINGLE unbroken horizontal row** from left to
   right rotating smoothly in 45° increments:
   `[1] 0° (FRONT)` → `[2] +45° (FRONT-LEFT, nose ←)` → `[3] +90° (PROFILE, nose ←)` →
   `[4] +135° (BACK-LEFT, nose ←)` → `[5] 180° (BACK)` → `[6] -135° (BACK-RIGHT, nose →)` →
   `[7] -90° (PROFILE, nose →)` → `[8] -45° (FRONT-RIGHT, nose →)`, plus `[9] TOP (0°, nose
   pointing 6 o'clock ↓)` in a dedicated box at the far right end of the band.
   Notice views 2, 3, 4 ALL face screen-left (`←`) and views 6, 7, 8 ALL face screen-right (`→`),
   ensuring smooth 360° chirality rotation of asymmetric stockings/costumes without mirror flips.
2. One Unbroken 11-Line Horizontal Datum Rail:
   Run **ONE continuous set of 11 horizontal datum lines** (`CROWN`, `EYE`, `CHIN`, `SHOULDER`,
   `BUST`, `WAIST`, `HIP`, `WRIST`, `KNEE`, `ANKLE`, `SOLE / GROUND`) straight across all 8
   full-body figures so vertical Z-heights and joint centers are 100% locked with zero row-to-row
   drift. Enforce pure orthographic projection (`Pitch = 0°`, `Roll = 0°`).
3. Rigid 360° A-Pose & Heel-Height Offset:
   Keep arms locked at 45° downward across all 9 views (in `±90°` profiles, foreshortened arms
   MUST end on the `WRIST` line—never hang straight down to the hips; in `TOP`, foreshorten arm
   span to ~70%—never T-pose). In Sheet 2, hover bare feet above `SOLE / GROUND` by Sheet 1's
   exact footwear heel thickness so all joint datum heights match Sheet 1 1:1.

SHEET 1 OF 2: 21:9 ULTRAWIDE CHARACTER SINGLE-ROW TURNTABLE STRIP (9 BODY + 9 BALD HEAD)

- Upper Band (Clothed Full-Body Single-Row Strip — 8 Turntable Views + Far-Right `TOP 0°`):
  * All 8 full-body views standing on the single 11-line horizontal datum rail in `0° → +45°(←) → +90°(←) → +135°(←) → 180° → -135°(→) → -90°(→) → -45°(→)` sequence, with `TOP (0°, nose ↓)` on the right. True 3D asymmetric color tracking across all 8 steps.
- Lower Band (Enlarged Hairless Bald Head Single-Row Strip — 8 Turntable Views + Far-Right `TOP BALD`):
  * Enlarged bald head base (hair, halo, headwear, ears, horns removed) aligned along one
    continuous facial datum rail (`CROWN`, `BROW`, `EYE / EAR CANAL`, `NOSE`, `CHIN`, `NECK`) in
    the exact same 8-step horizontal sequence + far-right `TOP (BALD, nose ↓)`. Zero high-angle
    pitch tilt; small circular markers at verified bilateral attachment roots.

SHEET 2 OF 2: 21:9 ULTRAWIDE ARTICULATED GRAY MANNEQUIN SINGLE-ROW STRIP (9 BODY + 9 HEAD)

- Layout: Exact 21:9 two-band single-row horizontal strip mirror of Sheet 1 (`0° → +45° → +90° → +135° → 180° → -135° → -90° → -45°` + far-right `TOP`).
- Upper Band (Full-Body Gray Mannequin 8-View Strip + `TOP`): Unclothed, hairless matte neutral
  gray resin ball-jointed CAD dummy hovering by Sheet 1's heel thickness in the identical rigid
  A-pose, every spherical ball joint skewered cleanly by the single 11-line horizontal datum
  rail, with bilateral circular mounting sockets for wings/tails.
- Lower Band (Enlarged Mannequin Head & Neck Joint 8-View Strip + `TOP`): Featureless gray
  mannequin cranium, jaw/neck spherical ball joint, and accurate bilateral cranial mounting
  sockets (no single center occipital hole) aligned along one continuous horizontal datum rail.
```

---

## 기하학 정합성 및 위상 검수 체크리스트

**두 시트를 생성한 뒤 검토자가 사용하는 항목입니다.** 생성 프롬프트에 덧붙이거나 컷을 늘릴 필요는 없습니다. 두 레이아웃 모두 정면·측면에서 기준점을 찾고 사선·후면·상면으로 이어서 확인합니다.

### 1. 방향과 좌우를 먼저 확인합니다

머리와 몸통이 같은 방향을 향하고 좌우 반전이 없는 중립 자세에서 아래 [공정 카메라 기준](docs/03-cameras.md)을 사용합니다. 생성 지시의 좌우 설명이나 인쇄된 각도와 충돌하면 실제 그림의 방향과 비대칭 부품을 대조합니다.

| 카메라 방위 | 화면에서 보이는 특징 | 캐릭터 본인 기준 |
|---|---|---|
| 정면 0° | 얼굴이 정면을 향함 | 오른손이 화면 왼쪽 |
| +90° | 코가 화면 왼쪽(←)을 향함 | 왼쪽 면이 카메라에 가까움 |
| −90° | 코가 화면 오른쪽(→)을 향함 | 오른쪽 면이 카메라에 가까움 |
| 후면 180° | 뒤통수와 등이 보임 | 오른손이 화면 오른쪽 |

- [ ] **회전 순서와 부호**　전신과 확대 두상을 따로 봅니다. +45°와 −45°에서는 코가 각각 화면 왼쪽과 오른쪽을 향하는지, 먼 쪽 눈이 얼마나 가려지는지 확인합니다. ±135°에서 코가 가려지면 가까운 귀·어깨와 등 장식의 가림을 같은 부호의 측면과 대조합니다. 라벨만 틀렸다면 등록할 카메라 부호를 바로잡습니다.
- [ ] **비대칭과 부착점**　정면에서 한쪽에만 있는 소매·신발·장식을 골라 측면과 후면까지 추적합니다. 그림 전체의 방향 오류와 특정 부품만 바뀐 경우를 구분합니다. 부착 표시는 장식의 개수와 뿌리 위치가 일치할 때만 사용합니다. 좌우 한 쌍의 부착점이 후두부 중앙 한 곳으로 합쳐졌는지도 살핍니다.
- [ ] **상면 방향**　전신과 두상 각각에서 얼굴 쪽이 화면 아래(6시, Blender −Y)인지 확인합니다. 코가 가려지면 앞머리·발끝·등 장식으로 확인합니다. 방향이 불명확하면 추정 각도로 고정하지 않습니다.

### 2. 선과 실제 형상을 따로 읽습니다

- [ ] **기준선 위치**　두 레이아웃 모두 전신 11개 선과 확대 두상 6개 선의 누락·오표기를 살핍니다. `EYE`는 동공 중심, `CHIN`은 턱끝, `WRIST`는 손목 관절 중심과 대조합니다. `CHIN`이 입을 지나거나 `WRIST`가 손끝을 지나면 실제 턱끝·손목을 다시 짚습니다. 가려진 점은 미확인으로 남깁니다.
- [ ] **시트 간 배율과 굽**　같은 자세·방향에서 어깨–골반, 골반–무릎처럼 양쪽에서 확인되는 길이 두 개 이상을 비교합니다. 발목 높이, 발바닥과 지면 사이의 간격, 발의 기울기를 따로 확인합니다. 굽 때문에 생긴 차이를 다리 길이에 더하지 않습니다.
- [ ] **자세와 투영**　측면에서 팔이 수직으로 보여도 정면과 손목 높이가 맞는지 먼저 봅니다. 상면에서는 양팔의 좌우 폭과 앞뒤 위치를 봅니다. 가림이나 투영으로 설명되지 않는 자세 차이는 해당 부위를 치수 근거에서 제외하고 이유를 적습니다.
- [ ] **사선 얼굴과 몸통**　양쪽 45°에서 눈 간격·가림, 코와 입의 상대 위치, 볼에서 턱과 목으로 이어지는 선을 봅니다. 정면과 비교해 정수리 노출과 눈·귀의 상대 높이가 함께 달라지면 부감이 섞였는지 확인합니다. 뒤 사선에서는 뒤통수·어깨·옷깃과 골반 윤곽을 봅니다. 각도 라벨이나 눈 간격 하나만으로 회전각을 확정하지 않습니다. 착장 얼굴은 기존 전신 컷을 확대해 먼저 확인합니다.

---

## 상세 사용 가이드 및 3D 피팅 운용법 / Detailed User Guide & 3D Fitting Protocol

**D3D 1.6** · 나노바나나 등으로 그린 전개도는 정면·회색 시트까지 모두 참고 그림으로 시작한다. 프롬프트의 ‘도면’과 ‘정투영’은 요청하는 그림의 형식이다. 생성물의 정확도는 별도로 판독한다. 원작과 사용자 지시가 우선이며, 95% 닮은 인상은 조형 목표다. 별도의 실측 자료가 있으면 [원본별 쓰임](docs/FORM.md)을 구분한다.

Generated sheets, including front and gray body views, serve as illustrations. Camera labels and construction lines express the requested drawing format. Verify what each view actually shows before using it.

### [KR] 한글 사용법 및 `prepare → lock` 고정밀 피팅 가이드

**구도별로 쓸 수 있는 근거를 잠금 전에 정합니다.** 버전 A(16:9, 2560 × 1440급)는 두 줄 사이의 배율을, 버전 B(21:9, 3440 × 1440급 또는 2560 × 1080급)는 같은 줄에서 각 형상이 기준선과 실제로 만나는 위치를 확인합니다.

| 판독 결과 | 처리 방법 |
|---|---|
| 방향·배율·자세가 맞고 외곽을 분리할 수 있음 | 정면·양 측면·후면·상면을 우선 계측합니다. 정합성이 확인된 사선도 `plan.json`의 `views`에 `direction: "other"`와 해당 `camera.yaw`로 등록할 수 있습니다. |
| 사선의 각도가 불확실하거나 자세가 다르지만 형태를 읽을 수 있음 | 조형 참고용으로 둡니다. 정식 계측 구도에서는 빼고 `quality.sources`의 `use`와 `exclude`에 각도·부위·사유를 적습니다. 예를 들어 볼과 턱의 흐름만 참고하고 눈 간격은 제외합니다. |
| 특정 색·장식만 좌우가 뒤바뀜 | 확인한 정면을 우선하고 등 전용 장식은 후면을 따릅니다. 외곽이 유효하면 그대로 활용합니다. 충돌한 항목만 제외하고 원화 전체를 뒤집지 않습니다. |
| 가림·왜곡으로 필수 기준점을 확정할 수 없음 | 같은 부위가 보이는 다른 컷을 찾습니다. 근거가 없으면 미확인 범위를 기록합니다. 누락된 방향을 복제하지 않고, 필수 조건을 판독할 수 없으면 잠금을 보류합니다. |

1. **배율 기록**　[품질 계획](docs/QUALITY.md)의 `quality.alignment`에 대응 길이와 채택 근거를 적습니다. 전신과 확대 두상의 배율도 따로 대조합니다. 비교가 불가능한 쌍은 `segments`를 비우고 `unavailable`에 사유를 적어 부분 검증으로 남깁니다.
2. **전경 확인**　`prepare` 후 `alignment.json`, `*_outline.png`, `*_mask.png`를 원화와 대조합니다. 글자·기준선이 전경에 붙거나 흰 옷·손가락 사이·고리 안쪽이 잘못 분리되면 [수동 마스크](docs/FORMAT.md) 등을 사용해 수정하고 다시 `prepare`합니다.
3. **잠금과 판정**　방향·가림과 채택 근거를 기록하고 `lock`합니다. 1.6의 `illustration`은 같은 카메라에서 전경·기준점·국소 차이를 기록하고 그 이유와 인상을 직접 판독합니다. 실측 `measured`와 종전 계약에는 등록 구도의 Dice ≥ 0.95, 대표 정면의 IoU ≥ 0.95를 유지합니다. [실제 GLB](docs/APPEARANCE.md)에서 전신은 45° 간격으로 돌리고 얼굴은 양 60°도 봅니다.

---

### [EN] English User Guide & `prepare → lock` 3D Fitting Protocol

Use these checks **after generation** on the two existing sheets. In Version A (16:9, 2560 × 1440 class), compare scale across rows. In Version B (21:9, 3440 × 1440 or 2560 × 1080 class), check where each figure meets the shared guides.

1. **Check orientation.** For an unmirrored neutral pose with head and torso aligned, a +90° camera sees the character’s **left** side with the nose pointing screen-left. At −90° it sees the character’s **right** side with the nose pointing screen-right. The same nose directions apply at +45° and −45°. If only a label is wrong, correct the registered yaw. Track an asymmetric feature from front to back. Use the near ear, shoulder and back attachments for rear diagonals when the nose is hidden. Check that the front of each top view points down the page (Blender −Y).
2. **Check landmarks and scale.** Check the 11 body and six head guides against the drawn anatomy. Locate the pupil, chin tip and wrist joint directly if a line crosses the mouth or fingertips. Compare two or more corresponding lengths in the same pose and view. Check sole clearance, foot angle and ankle height separately. Record scale evidence in `quality.alignment`, including full-body versus enlarged-head views. For an unmeasurable pair, leave `segments` empty and explain the limitation in `unavailable`.
3. **Check pose and form.** An arm may appear vertical in profile. Compare wrist height and the overhead arm span. At ±45°, check eye occlusion, nose and mouth depth, cheek and jaw contours. Check for unintended pitch using crown visibility and the relative heights of eyes and ears. At ±135°, check the neck, collar and pelvis. Zoom in on the existing dressed views for hair and accessory coverage. A label or eye spacing alone cannot establish the exact yaw.
4. **Choose how to use each view.** Prioritize consistent front, side, back and top views. A reliable diagonal can enter `plan.json` under `views` with `direction: "other"` and the verified `camera.yaw`. Keep uncertain views out of scored comparisons and record useful and excluded features in `quality.sources` under `use` and `exclude`. Resolve isolated color reversals using a verified front view or the back view for rear-only details. Verify socket counts and locations against the actual attachments.
5. **Review before locking.** After `prepare`, inspect `alignment.json`, `*_outline.png` and `*_mask.png` against the originals. Check labels, guide lines, light clothing and openings. Correct mask errors and rerun `prepare`. Record remaining uncertainties and defer `lock` if essential evidence is missing.
6. **Apply the input classification.** For illustration views, inspect silhouette and local differences and record why you preserved or changed the form. Calibrated views and older contracts retain the Dice threshold of 0.95 and the primary front IoU threshold of 0.95. Keep the [45° GLB rotation review](docs/APPEARANCE.md) and include both 60° face views.
