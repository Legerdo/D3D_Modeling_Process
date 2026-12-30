# 관절과 의상 검사 설정

## 보행 리그의 클립 등록

[전신 시험](MOVEMENT.md)을 쓰는 모델은 `prepare` 전에 `joints.json`의 `clips`에 기존 인사, 일반 동작 5개, [요가](YOGA.md)를 모두 넣는다. 실제 이름과 마지막 프레임을 포함한 개수를 사용한다. 작업마다 양쪽 발바닥을 구성하는 부품을 `appearance.json`의 `grounding.parts`에, 확인할 실제 하의를 `clothing.json`의 `garment`에 넣는다. 좌판은 편집본에 추가하는 물체가 아니다. 미리 정한 검사각 밖의 큰 굽힘과 사용을 권장하는 일상 관절 범위는 구분한다.


새 작업에서 의상 `allowed_contacts`로 지정한 모든 쌍은 [외관 설정의 contacts](APPEARANCE.md)로 다시 검사한다. 고정축에 제한한 영역과 자세만 허용한다. 기존 `seams`는 편집본에서 지정한 실제 변과 GLB에서 대응시킨 변을 모두 센다. 부품 사이 거리는 `appearance.json`의 `seams`로 따로 추적한다.

작업 폴더에서 필요한 설정을 촬영 전에 작성한다. 각도는 도, 공간 좌표는 Blender 월드 미터, 픽셀은 왼쪽 위가 원점이다. 모든 예는 일부 항목을 설명하기 위한 값이다. 대상의 실측·가동·자료를 먼저 확인한다.

## 새 리그의 추가 확인

자동 생성된 [deformation.json](DEFORMATION.md)에 독립 관절, 의도한 연동과 추가 외피를 정한다. 아래 관절표의 실제 본명과 단면을 사용한다. 등록한 클립의 `samples`를 명시한다. [cloth.json](CLOTH.md)은 선택한 천의 별도 계산용이며 가림 검사에 쓰는 `clothing.json`도 유지한다.

## joints.json

```json
{
  "version": 1, "fps": 24,
  "limits": {"area_min": 0.8, "width_min": 0.8, "volume_min": 0.85, "volume_max": 1.2},
  "aliases": {"pivot": "turningJoint"},
  "exceptions": {},
  "joints": {
    "base": {
      "mode": "rigid", "reason": "조립체 전체가 수직축을 따라 회전한다.",
      "axes": [{"id": "yaw", "vector": [0,0,1], "limit": [-30,30], "sample": [-30,0,15,30]}],
      "witness": ["basePlate"]
    },
    "pivot": {
      "mode": "skin",
      "axes": [{"id":"bend","vector":[1,0,0],"limit":[0,90],"sample":[0,30,60,90],"images":[0,60,90],"monitor":true}],
      "witness": ["tube"], "bands": ["sleeve"],
      "view": {"center":"pivot","offset":[0,0,0],"angle":[70,6],"span":0.28,"parts":["tube"]}
    }
  },
  "bands": {"sleeve":{"sections":[{"mesh":"tube","count":16,"rows":[6,7,8,9,10]}]}},
  "monitor": {"actual":{"type":"twist","bone":"pivot","reference":"base","axis":[1,0,0],"limit":[0,90]}},
  "clips": []
}
```

- 키는 BLEND의 뼈 이름이다. `aliases`는 교환본 뼈의 이름이 바뀔 때만 사용한다. `mesh_aliases`는 이름이 바뀐 메시 대응이다. 이름은 수입하는 Blender의 실제 이름 또는 `d3d_part`와 맞아야 한다. 변형 뼈가 소리 없이 누락되면 통과시키지 않는다. FK 시험 대상이 아닌 편집 전용 IK·폴·표정 제어는 `exceptions`에 뼈 이름과 이유를 적고 별도 검사 기록을 남긴다.
- `mode`는 연성 변형 `skin`, 강체 `rigid`, 부착·조작 보조 `helper`다. 연성은 단면, 나머지는 `reason`이 필요하다. 실제로 움직여야 하는 표면을 `witness`로 지정한다. 소켓 등 비어 있는 점의 방향만 보는 경우에만 표면을 생략한다.
- 축 `vector`는 휴식 시점의 월드 방향이다. 로컬 축으로 변환해 회전한다. `limit`은 0을 포함하는 허용 구간, `sample`은 0과 중간값·경계를 포함한 서로 다른 시험값이다. 한 축의 반 바퀴를 넘는 연속 회전이나 직선 운동은 별도 시험을 작성한다. `images`는 그중 촬영할 **각도**다. 각 항목의 `id`는 영문·숫자·밑줄·하이픈 조합의 고유한 파일명으로 정한다. `view`는 뼈 시작점, 필요하면 중심 보정, [방위, 고도], 촬영 폭, 표시할 부품을 지정한다.
- `sections`는 한 개 이상의 메시 블록이다. 한 블록은 `start + row × stride + i`번 점에서 `i=0…count−1`인 고리들의 배열이다. 기본 start는 0, stride는 count다. 일반 메시에서는 `indices`에 각 고리의 정점 번호 배열을 적는다. 각 고리의 점 개수와 감는 방향, 첫 점의 위치가 일치해야 한다. 면 순서와 평가 단계가 달라지면 점의 실제 위치를 다시 확인한다. 교환 시 정점 복제나 순서 변경은 휴식 월드 좌표로 대응하고 기본 허용 오차 `match_m`은 0.0001m다. 같은 좌표에 다른 층이 겹치는 모델은 구간을 나누고 대응을 확인한다.
- `monitor`는 실제 동작과 개별 각도 시험에서 점검할 분절이다. `bend`는 뼈 시작점 세 개를 잇는 두 벡터 사이각, `deviation`은 두 시작점의 벡터와 기준축 사이각, `inclination`은 지정한 축에 수직인 평면에 대한 부호 있는 기울기, `offset_mm`는 축 방향 거리다. 이 네 항목은 뼈 이름 순서로 `nodes`를 쓴다. `twist`는 `bone`의 회전 중 지정축 성분이다. 필요한 경우 `reference` 뼈를 사용해 몸통의 회전을 뺀다. 한계가 지정되면 실제값도 판정한다.
- `clips`는 전달할 동작 목록이다. 항목은 `id`, `name` 또는 형식별 `native`·`glb` 동작 이름, `samples` 표본 수, `cycle`(처음과 끝에서 중립으로 돌아오는지), `bands`, `images`(0부터 센 **표본 순번**)와 `views`(위와 같은 촬영 설정 배열)를 사용한다. 초당 프레임과 시간 범위를 맞추고 재생 중간과 최대 변화 구간을 포함한다. 동작 이름과 슬롯 연결도 직접 확인한다. `clips`가 비어 있으면 녹화된 동작을 검사했다고 보고하지 않는다.

## clothing.json

```json
{
  "garment":["outer","lining"], "occluders":["attachment","ribbon"], "forbidden":["inside","body"],
  "pairs":[["attachment","outer"],["attachment","lining"]],
  "seams":[{"id":"hem","mesh":"lining","count":48,"rows":[0,1,2,3,4,5,6]}],
  "rings":[{"id":"waist","center_m":[0,0,0.85],"radius_m":0.4,"parts":["lining"],"rays":360}],
  "poses":[{"id":"rest"},{"id":"left","rotations":[{"bone":"hinge","axis":[0,0,1],"degrees":22}]}],
  "views":[{"id":"back","target_m":[0,0,0.8],"span_m":0.6,"yaw":180,"elevation":0,"size":[512,512],
            "region":[[228,226],[284,226],[284,291],[228,291]]}]
}
```

- `garment`는 해당 구역을 실제로 덮어야 하는 옷감 목록이다. 가림판·리본처럼 검사에서 제거할 목록은 `occluders`, 해당 구역에 나오면 안 되는 속옷·피부는 `forbidden`에 둔다. 세 목록은 서로 겹칠 수 없다. 정적 모델은 `static: true`를 사용한다. 정적인 부분은 휴식 자세를, 가동하는 부분은 기준 자세와 영향을 받는 방향을 등록한다. 별칭은 관절 파일과 같은 형태다.
- `pairs`의 부품쌍은 평가 후의 표면으로 검증한다. 기본은 전체 면이다. 별도의 외곽용 셸이 있다면 `materials`에 부품별 대상 재질 인덱스 배열을 기록할 수 있다. 내보내기에서 재질이 통합되면 GLB 쪽은 결합된 면으로 판정될 수 있다. `allowed_contacts`는 `a`, `b`, `why`를 가진 의도된 결합부 목록이다. 부품쌍 전체가 제외되므로 가능한 한 실제 결합부를 별도 부품으로 분리한다.
- `seams`는 BLEND 원본의 지정 행마다 이웃 정점 사이의 변과 마지막에서 처음으로 돌아가는 변을 확인한다. 앞쪽이 열리는 겉단은 `wrap: false`로 지정해 뒤 중심을 가로지르는 연결을 확인한다. `offset`, `stride`의 의미는 단면의 start와 stride에 대응한다. 여러 조각을 별도로 꿰매는 경우는 실제 공유 경계의 위치와 가중치를 추가 검사한다.
- `rings`는 지정 높이에서 여러 방향으로 광선을 보내 원단이 만나는지 검사한다. 중심은 단면 안쪽, 반경은 이 단면을 덮을 수 있게 지정한다. `up` 기본값은 [0,0,1], `front`는 [0,−1,0]이다. 예외인 `open`은 각 구간의 `from`·`to`(−180°~180°), `source`, `reason`을 입력한다. 허리·중간단·밑단이나 귀 주변의 높이를 나누고 가장자리의 연결과 함께 검사한다.
- 촬영 구도는 정투영이며 `region`은 옷감이 있어야 하는 픽셀 다각형이다. 원화와 다른 면을 근거로 먼저 정한다. 계획 단계에서 허용된 절개 안쪽은 `except`에 `region`, `source`, `reason`을 지정한다. 투명·반투명 소재는 구분색과 실제 재질을 함께 본다. `color`는 MATERIAL 또는 VERTEX를 주로 사용한다.
- 각 `pose`는 매번 초기 상태에서 시작한다. `rotations`는 휴식 월드 축에 지정한 순서대로 적용한다. `morphs`에는 `mesh`, `key`, `value`, 필요한 경우 `targets` 배열(native 또는 glb)을 지정한다. 수동으로 모프를 설정해야 통과한 자세는 자동으로 보정된 것으로 기록하지 않는다.

## 표면·장착물 연결

3형식은 [품질 계획](QUALITY.md)의 `surfaces` 및 `fits`와 같은 부품 ID와 뼈 이름을 사용한다. 동작이 있는 연속 표면은 `mode: skin`의 해당 메시 단면을 검사한다. 회전각만 검증하지 않도록 중립과 극점의 확대 사진을 지정한다. 가림을 제거할 때 같은 구역의 앞에 오는 손·공구·장비·케이블도 실제 구도에서 빠짐없이 확인한다.
