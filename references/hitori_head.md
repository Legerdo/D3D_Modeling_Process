# 히토리 두상 연구를 1.7 전신 작업에서 어떻게 참고했나

2026-12-28 독립 두상 실험 · 2026-12-30 자료 정리 · 제작자 자체 비교와 사용자 시각 확인

**선택해서 쓰는 한 인물의 사례다.** 1.7 계열의 전신 시범과 여섯 파생 작업에서 이 얼굴을 출발점으로 썼다. 이후의 AI나 제작자가 같은 두상을 복제하거나 이 순서로 작업할 의무는 없다. 원화, 표정, 성능 예산에 맞춰 일부만 빌려도 되고 처음부터 새로 조형해도 된다. 더 나은 방법이 생기면 이 사례와 수치를 교체하거나 폐기할 수 있다. 이 문서의 선택이나 검증값은 다른 작업의 합격 기준이 아니다.

[두상 파일과 사용법](../bases/studies/hitori_head/README.md) · [BLEND](../bases/studies/hitori_head/base-face.blend) · [GLB](../bases/studies/hitori_head/Hitori_Head.glb) · [재현 코드](../tools/geometry/head_study/) · [파생했던 방식](portrait_transfer.md)

| 정면 | 45° | 69° | 90° |
|---|---|---|---|
| ![두상 정면](../bases/studies/hitori_head/research/surface/p000.png) | ![사선에서 보이는 먼 눈과 볼](../bases/studies/hitori_head/research/surface/p045.png) | ![안구와 얼굴 윤곽이 가장 가까웠던 각도](../bases/studies/hitori_head/research/surface/p069.png) | ![코에서 입술과 턱까지의 옆모습](../bases/studies/hitori_head/research/surface/p090.png) |

## 당시 해결하려던 문제

정면과 측면을 맞춰도 사선에서 먼 눈이 얼굴 밖으로 나오고, 아래 볼이 부풀고, 크게 벌린 입술 가운데가 꺾였다. 8방향 민머리 그림과 착장 정면, 인형 상면을 함께 봤다. 45°에서 먼 눈의 실제 노출 폭이 그림보다 좁아지는 차이는 받아들였다. 이 부분을 맞추기 위해 볼을 늘리거나 안구를 앞으로 밀면 다른 각도에서 인상이 무너졌다.

사선이 이상할 때 비교할 수 있는 단서는 세 가지였다. 같은 높이에서 눈과 얼굴의 **투영 윤곽**을 비교하고, 눈과 안검 사이의 **실제 간격**을 잰 다음, 보조 외곽선과 **조명용 법선**이 만드는 착시를 따로 살폈다. 삼각형이 서로 교차하지 않아도 옆에서 안구 외곽은 드러날 수 있었다.

## 전체 두상과 아래 볼은 따로 골랐다

| V01 · Pearl | V02 · Reed | V03 · Cameo | V04 · Petal |
|---|---|---|---|
| ![첫 번째 초안](../bases/studies/hitori_head/research/V01.png) | ![두 번째 초안](../bases/studies/hitori_head/research/V02.png) | ![세 번째 초안](../bases/studies/hitori_head/research/V03.png) | ![네 번째 초안](../bases/studies/hitori_head/research/V04.png) |
| 둥근 턱과 편한 입가. 옆면의 굴곡이 적었다. | 좁은 턱과 강한 코가 원화보다 성숙해 보였다. | 정면의 입꼬리와 턱 경사, 사선의 코와 입 분리가 잘 맞았다. | 짧고 둥근 턱 때문에 원화보다 어려 보였다. |

- **두상 전체**는 [원래의 첫 관찰](../bases/studies/hitori_head/research/first-look.md), [초안 이름](../bases/studies/hitori_head/research/designs.json), [단면 표본](../bases/studies/hitori_head/research/sections.json)을 남겼다. V03을 고른 뒤 안와와 윤곽을 다듬어 [Shell](../bases/studies/hitori_head/research/selection.json)로 이어졌다. [27개 높이의 폭·깊이](../tools/geometry/head_study/meridian.py), [피부와 안검·입 둘레 연결](../tools/geometry/head_study/lattice.py), [눈·입·채색](../tools/geometry/head_study/expression_art.py)을 나눠 살펴볼 수 있다.
- **아래 볼**은 입술·구강과 눈의 위치를 지키고 앞면의 국소 부피를 줄였다. [후보별 관찰과 보류 사유](../bases/studies/hitori_head/research/cheek.json)에서 2차의 표시명 V05가 `cand_06`이다. 최대 이동은 0.839 mm였다. 이후 입술 보정을 먼저 적용한 3차 재현에서 같은 변형은 V04인 `cand_03`으로 등록됐다. 각 차수의 번호는 그 비교 안에서만 의미가 있다.
- **보정 순서**를 바꾼 이유는 입술을 나중에 손대자 기존에 잠근 표정 좌표가 달라졌기 때문이다. [재현 코드](../tools/geometry/head_study/head.py)는 구강 내벽과 윗입술을 먼저 구성하고 해당 볼 변형을 적용한다. [당시의 좌표 대조](../bases/studies/hitori_head/research/profile_replay.json)에서는 모든 중립 정점이 같았고 피부의 미소와 당김 두 키에서만 각각 최대 0.000091 mm, 0.000046 mm 차이가 났다.

## 눈과 입에서 선택을 바꾼 근거

![보정 전후 안구 윤곽과 개구 시 입선 비교](../bases/studies/hitori_head/research/Comparison.png)

| 비교 | 실험에서 확인한 차이 | 이 시편에 채택한 조치 |
|---|---|---|
| [중립 안구 윤곽](../bases/studies/hitori_head/research/Orbital.json) | V03은 좌우 73°에서 약 5.13 mm 밖으로 나왔다. 보정 뒤 같은 각도에서는 4.13 mm 안쪽이었다. 가장 가까운 양쪽 69°에서도 약 1.26 mm 안쪽이었다. | 안구 중심과 반경, 안검 안단과 속눈썹, 안와와 어긋난 외곽선 보조면을 함께 조정했다. |
| [가동 중 윤곽](../bases/studies/hitori_head/research/Orbital_sequence.json)과 [시선·감기·표정](../bases/studies/hitori_head/research/gaze.json) | 기본 98자세와 교차 86자세를 대조했다. 기본 자세에서 실제 최소 여유는 약 0.228 mm였다. 시선 −13°·상방 8°에 12.5% 감은 지점이었다. | 극단과 중간 감기를 모두 관찰했다. 투영 여유와 실제 거리를 따로 기록했다. |
| [개구와 미소](../bases/studies/hitori_head/research/upper-comparison.json) | 완전 개구 시 윗입술 중앙은 입꼬리까지 75% 지점보다 0.260 mm 낮았다가 0.116 mm 높아졌다. 미소와 개구를 함께 준 높이 차는 5.24 → 3.97 mm였다. | 중앙을 0.39 mm 받치고 입술·피부·구강 벽을 같이 옮겼다. 닫힌 미소는 위아래 접촉선을 함께 움직였다. [외곽선 단차](../bases/studies/hitori_head/research/lip-ink.json)도 별도로 확인했다. |
| 가상 턱축 | 4.8° 회전과 1.65 mm 전진을 시험하자 턱끝 후퇴가 1.75 → 6.17 mm로 늘고 윗입술의 꺾임은 남았다. | 이 시편은 머리와 양안 세 본을 유지하고 입과 턱은 모프로 구동했다. 다른 얼굴의 턱 구동은 별도로 판단할 수 있다. |

[27표정 회전 요약](../bases/studies/hitori_head/research/Volume_summary.json)과 [상세값](../bases/studies/hitori_head/research/Volume.json)은 81개 높이와 좌우 90°까지 0.5° 간격의 361개 각도로 다시 볼 위치를 찾은 기록이다. 표시된 수치는 당시 모델 크기와 측정 방법에 따라 달라진다. [당김·전진과 개구](../bases/studies/hitori_head/research/frame372_45.png), [활짝 웃는 완전 측면](../bases/studies/hitori_head/research/frame265_-90.png)에서는 구강 내벽도 확인했다. 큰 개구를 완전히 옆에서 보면 윗입술 아래의 얇고 어두운 띠가 일부 남는다.

## 깊이와 법선 읽기

| 45° 깊이 미리보기 | 카메라 공간의 표면 법선 |
|---|---|
| ![가까운 면이 밝은 깊이 미리보기](../bases/studies/hitori_head/research/surface/depth_p045.png) | ![삼각형 표면에서 계산한 법선](../bases/studies/hitori_head/research/surface/normal_p045.png) |

원화에서 깊이를 추정하는 대신 두상 GLB의 실제 삼각형으로 측정했다. [36방향 측정과 카메라 정보](../bases/studies/hitori_head/research/surface/maps.json)와 [변환 오차](../bases/studies/hitori_head/research/maps-roundtrip.json)를 남겼다. 원본 PNG는 [정면](../bases/studies/hitori_head/research/surface/p000.png), [45°](../bases/studies/hitori_head/research/surface/p045.png), [−69°](../bases/studies/hitori_head/research/surface/m069.png), [+69°](../bases/studies/hitori_head/research/surface/p069.png), [73°](../bases/studies/hitori_head/research/surface/p073.png), [90°](../bases/studies/hitori_head/research/surface/p090.png) 여섯 방향을 보존했다.

[16비트 깊이 예시](../bases/studies/hitori_head/research/surface/depth16_p045.png)에서 0은 배경이다. 나머지는 `값 / 100 − 200` mm이며 카메라 쪽이 양수다. 0.01 mm는 파일의 저장 단위다. RGB 법선은 카메라의 오른쪽·위·관찰자 방향으로, 삼각형의 면적을 반영해 계산했다. 피부 재질용 접선 공간 노멀 맵과 용도가 다르다.

## 현재 전신 공정과의 관계

기준 시점은 1.7의 `07635261`이다. 첫 전신 이식은 연구 당시의 두상에서 얼굴 부품을 취하고 목·리그·착장을 다시 맞췄다. 여섯 후속 작업은 같은 원형의 얼굴 15개 부품을 인물별로 변형했다. 별도 반실사 작업에서는 다른 출발점을 썼다. 이 차이를 그대로 허용한다.

[재현 설정](../bases/studies/hitori_head/recipe.json)의 `original_blend_sha256`은 첫 이식과 여섯 파생 작업에서 참조한 연구 당시 파일의 지문이다. `source_sha256`은 원화와 비교용 부품을 뺀 공개 편집본의 지문이다. 당시 기록 중 `c9b91a75…`는 모발과 장식까지 포함한 비교본이고, `af0eb29b…`는 여기 실린 두상 GLB다. [재생 대조 기록](../bases/studies/hitori_head/research/clip-replay.json)에서 각각 `full`과 `bare`에 해당한다. [기존 리그 검사](../bases/studies/hitori_head/research/rig-replay.json)는 원래 비교본의 기록이다. 기존 작업에서 승인한 입력과 재현한 파일은 구별해 두었다.

공개본을 정리할 때 얼굴과 짧은 목의 16개 메시와 리그를 원본과 대조했다. 중립 위치, 면 순서, 키 좌표, 가중치, 정점색, 코너 법선과 동작 곡선이 일치했다. 공개 편집본으로 기존 파생 작업 한 건을 별도로 재현했을 때도 얼굴 15개 부품과 리그가 일치했다. 원화·개인 작업지·전신 모델은 이 자료에 포함하지 않는다.

[시편 대조 명령](../bases/studies/hitori_head/README.md#시편의-재현-확인)은 당시 재현 오차를 구별하기 위해 이 피부의 `Smile`과 `Pull`에만 최대 0.0001 mm 차이를 허용한다. 409개 시점의 본 변환 행렬과 모프 가중치는 각각 성분 차이 0.00001 이내를 대조한다. 이 수치는 이 파일 쌍의 재현 확인에만 쓴다.
