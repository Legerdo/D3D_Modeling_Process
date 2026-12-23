# 형상·투영 도구의 적용 기준

프로젝트의 기존 정수 격자 전경 계산, 가시 삼각형과 깊이 표본, 국소 곡면 보정 및 사선 전후 대조에서 추출한 방법이다. 도구 위치는 [projection.py](../tools/geometry/projection.py), [C++17 가속](../tools/geometry/raster.cpp), [fitting.py](../tools/geometry/fitting.py), [profile.py](../tools/geometry/profile.py)다. 특정 두상·카메라·손가락의 고유 값은 외부 입력으로 남겼다.

## 단면과 윤곽

1. 정면·측면의 비례가 유지돼도 45°에서 볼이 커 보이면 같은 GLB의 피부, 외곽선, 부속을 각각 대조한다. 입 높이와 구역을 먼저 확인한다. 눈을 포함한 면 전체의 조형·법선은 [후보 선발](../docs/CANDIDATES.md)을 따른다.
2. `--edge`는 등록 시점 ID와 **화면** 왼쪽 또는 오른쪽이다. 각 행의 픽셀 중심에서 실제 삼각형의 양 끝을 찾는다. 원화 첫 픽셀의 왼쪽과 마지막 픽셀의 오른쪽을 경계로 쓴다. 밖으로 나가면 양수, 안쪽이면 음수다. 머리 반대쪽이나 옷·목이 만드는 경계를 잘못 측정하지 않았는지 원본과 함께 읽는다.
3. 대조 시점의 행은 전체 크롭의 0번부터 시작한다. `--height-m`을 쓰면 수평 직교 화면에 한해 월드 높이를 행으로 바꾼다. 잘리거나 비어 있는 측정선은 거부한다. 비교 기준에 같은 방향·마스크·카메라가 없으면 차이를 집계하지 않는다.
4. `--candidate`는 현재 선발과 조립의 연결을 검사한 후 보관된 중립 배열을 비교한다. 원래 사각형은 고정 대각선 0–2로 나눠 읽는다. 다른 분할과 최종 변형·장착물의 영향을 별도로 고려한다. 부분 대조 결과는 승인 수치에 합산하지 않는다.

```powershell
python -B -m tools profile $job --part BodySurface --edge head_plus45:left --edge head_minus45:right --row 392 --radius 12 --candidate head --compare $previous
```

예시의 부품·구도·행은 해당 작업의 계획에서 바꾼다. 기준이 되는 두 시점에서 동일한 열을 쓴다는 뜻이 아니다.

## 가시 표면을 재사용하기

Blender 월드 m 좌표에서 +Z가 위, −Y가 앞이다. `Camera.from_view`에 작업 계획 안의 직교 구도를 준다. 화면의 오른쪽으로 x, 아래쪽으로 y가 증가하고 작은 깊이가 앞이다. 원근 시점, 포즈, 가림은 호출자가 별도로 맞춘다.

```python
from tools.geometry.projection import Camera, Depth, normals, score
from tools.geometry.fitting import interpolate

view = dict(crop=[0, 0, 128, 128],
            camera=dict(yaw=0, elevation=0, distance_m=None, span_m=2.0, target_m=[0, 0, 0]))
points = [[-.5, 0, -.5], [.5, 0, -.5], [.5, 0, .5], [-.5, 0, .5]]
faces = [[0, 1, 2, 3]]
camera = Camera.from_view(view)
z, ids, uv = camera.render(points, faces)
mask = ids >= 0
n = interpolate(normals(points, faces), faces, ids, uv)
assert mask.sum() == 4096 and z[64, 64] == 0
assert score(mask, mask)["iou"] == 1
```

- `raster`는 픽셀 중심을 쓰고 배경의 면 번호는 −1, 깊이는 무한대다. 계수는 두 번째와 세 번째 정점 기준이다. `cull=0`은 양면, +1은 양의 행렬식, −1은 음의 행렬식 면을 제외한다. `scanline_mask`는 이전 정수 격자 전경을 재현한다. 픽셀 중심 표본과 직접 섞지 않는다.
- `Depth(camera.project(points), faces, 128, 128)`는 가시점에서 빈 곳을 보간한다. `visible`을 함께 확인하고 보간값을 새로 관측한 피부로 해석하지 않는다. `curve`는 치수표의 값을 끝점 안으로 제한하고 단조 3차 보간한다. `step`과 `band`는 보호 구역 경계를 서서히 전환한다.
- `fair_depth(points, faces, camera, movable, strength=4, step_px=2, max_shift_mm=0.25)`는 원본과 별개의 배열을 반환한다. 0은 고정, 1은 조정 대상이다. 가시 표본에서 수평·수직·대각선의 두 번째 차이를 줄이면서 원래 화면 좌표를 유지한다. 가려진 부위나 입술, 안와, 의도한 모서리를 제외하고 좁은 구역부터 쓴다. 입력 메시가 깊이에서 급격히 나뉘는 경계도 제외한다.
- 가속판과 NumPy판은 같은 삼각형과 픽셀 중심을 사용한다. DLL이 없으면 기본 구현을 사용한다. 빌드나 무결성 검사가 실패하면 원인을 확인한다. 마무리 전에 모프·관절·부속 간섭을 다시 검사한다.
