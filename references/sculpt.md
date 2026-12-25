# 단면·입술·부위 전사와 비틀림의 선택 도구

[1.7 사용 순서](../docs/SCULPT.md) · [도구 대장](../tools/catalog.json) · [단위시험](../tests/test_sculpt.py) · [출처 및 적용 범위](../validation/sculpt.md)

프로젝트 루트에서 `python -B -m tools list sculpt`로 찾을 수 있다. 아래는 제작 코드에서 호출하는 NumPy 함수다. 예제는 공용 함수의 계약을 확인하는 비인물 수치 시편이다. 실제 인물의 비율·효과나 합격선을 제시하지 않는다. 외부 패키지를 새로 설치할 필요가 없다.

## 전개도에 없는 면을 잡는 참조 고리

[곡선 도구](../tools/geometry/curves.py)는 높이별 반폭과 중앙·옆·뒤 깊이를 부드럽게 잇는다. 첫 점은 정면 중심이고 +X 쪽으로 진행한다. 입력에서 앞쪽 깊이가 클수록 앞으로 나오며 출력은 Blender의 −Y 정면이다. `count`는 8 이상 4의 배수다. 범위 밖 외삽과 단면 역전을 거절한다.

```python
from scripts.environment import use_library
use_library()
from tools.geometry.curves import loft_guides

# [높이 m, 반폭 m, 앞 깊이 m, 최대폭의 깊이 m, 뒤 깊이 m, 앞면 전환 0~1 사이]
rows = [[0.0, 0.12, 0.08, 0.0, -0.07, 0.48],
        [0.2, 0.16, 0.10, 0.0, -0.08, 0.56],
        [0.4, 0.13, 0.09, 0.0, -0.09, 0.51]]
rings = loft_guides(rows, [0.0, 0.1, 0.2, 0.3, 0.4], count=48)
assert rings.shape == (5, 48, 3)
```

`build(ctx)`에서 정면과 옆면만 맞추려 하지 말고 사선에서 앞과 옆의 접선이 어디에서 돌아가는지 본다. 옆볼을 과하게 부풀리면 뒤통수·귀·목 경계를 다시 확인한다. 기존 기준망은 원래 연결과 가중치를 유지하고, 위 점은 위치와 방향의 참조로 쓴다. 새 얼굴의 기본 네 안은 같은 보간 함수를 사용해 기존 망에 깊이 변위만 준다. 전용 머리에서 `up`·`front`를 지정하면 그 부위의 좌표계를 사용한다.

## 자동 표식은 보조 제안으로만 사용

검출기 실행·외부 전송은 포함하지 않는다. 정지 사진에서 이미 계산해 원본 크롭으로 되돌린 제안이 있을 때만 `plan.form.refinement.proposals`에 쓴다. 실제 등록한 같은 사진의 대조점 두 개 이상을 `controls`에 넣는다. 좌우 순서와 간격은 첫 두 점을 비교한다. 다음은 대조점 두 개와 새로 제안한 점 한 개의 예다.

```json
{
  "id": "photo_check",
  "view": "front",
  "source": "사용한 검출기와 버전, 비교한 실사 표본 및 허용 오차의 근거",
  "controls": ["L", "R"],
  "predicted": {"L":[98,100], "R":[200,100], "Tip":[146,136]},
  "repeat": {"L":[98,101], "R":[201,100], "Tip":[147,136]},
  "sigma_px": {"L":0.7, "R":0.8, "Tip":1.1},
  "limit_px": 4
}
```

자료가 `measured`인 중립 구도이며 외관이 `realistic`일 때만 후보가 된다. 이 기능을 쓰려고 참고 이미지를 실측으로 바꾸지 않는다. 원래 대조점이나 재크롭 결과 누락, 좌우 전도, 화면 이탈, 허용량을 넘는 표준편차·배율 오차·재크롭 차이·대조점 편차가 하나라도 있으면 묶음을 제외한다. `source_analysis/prep-번호/form.json → proposals`의 사유와 제안 위치를 직접 본다. 잘못된 자료형은 계획 오류이며 추정 실패 때는 빈 배열로 둔다. 입력된 실제 핀의 오차는 기존 방식으로도 모두 기록한다.

## 부분 전사와 닫힘 보조

[변형 도구](../tools/geometry/adjustments.py)는 원본을 수정하지 않는다. 결과를 채택할 때만 실제 대상의 위치와 키에 적용하고 검토를 반복한다. 예제의 수치는 m이며 보고 오차는 mm다.

```python
from scripts.environment import use_library
use_library()
import numpy as np
from tools.geometry.adjustments import project_delta, close_strip, twist_samples

# 대상의 4개 점에 정의한 두 변형 축. 마지막 점은 접합 경계다.
basis = np.zeros((2, 4, 3))
basis[0, :3, 1] = [0.002, 0.003, 0.002]
basis[1, :3, 2] = [0.001, 0.004, 0.001]
reference = 0.5 * basis[0] + 0.2 * basis[1]
shift, residual = project_delta(basis, reference, [[0,0], [1,1], [2,2]],
                                [1,1,1,0], 0.01, weights=[1,0.8,1])
assert not shift[3].any()

lower = np.array([[-0.02,0,0], [0,0,0], [0.02,0,0]], dtype=float)
upper = lower + [0,0,0.0004]
top, bottom, used = close_strip(upper, lower, [0,0,1], [False,True,False],
                                limit_mm=0.6, lateral_mm=0.2, rest_tolerance_mm=0.05)
assert used == [1]

poses = twist_samples([0.8660254,0,0,0.5], [0,0,1], [0,0.25,0.5,0.75,1])
assert poses.shape == (5, 4)
```

- **부분 대응**. `basis`는 받는 망의 축별 변위 배열 (축, 점, 3), `reference`는 같은 좌표계와 단위로 바꾼 원본 변위 배열 (점, 3)이다. `pairs`는 [받는 점, 참조 점]의 일대일 대응이다. 원래 점 수가 같다는 이유로 번호를 같게 둘 수 없다. 임의의 외부 얼굴에 자동 등록하는 기능은 없다. 개인의 눈꼬리·입선·귀 뿌리와 같은 확인된 대응을 지정한다.
- **보호**. `taper`는 대상 점별 0~1이며 경계에서는 0이다. 감쇠한 기저의 관찰 영역별 길이를 정규화해 규제 최소제곱을 푼다. `weights`는 대응 중요도다. 양수인 유효 대응을 세 개 이상 확보한다. `residual`의 점별 잔차·가중 RMS와 재투영을 본다. 기저의 결합과 실제 가동 후 표면까지 별도로 검토한다.
- **입술**. 위·아래 띠에 같은 순서로 대응점 세 쌍 이상을 잡는다. `eligible`은 의도적으로 닫혀야 하는 위치에만 참을 둔다. 지정한 위쪽 축의 작은 양의 틈만 절반씩 나눠 닫는다. 음의 침범, 이미 닫힌 점, 큰 개구, 옆으로 어긋난 대응은 보정하지 않는다. 양옆의 이행부와 구강 충돌은 원래 메시에서 따로 확인한다.
- **비틀림**. 입출력 회전은 같은 프레임의 (w, x, y, z)다. 입력 축으로의 꼬임만 분리해 한 뼈의 위치 비율별 누적 회전을 돌려준다. 부모·자식 본에 누적값을 그대로 연달아 곱하지 않는다. 각 부모의 역변환을 고려해 적용하고 별도 가중치를 정한다. 180° 부근에서 축 회전이 정해지지 않으면 명시적으로 중단한다. 새 본을 자동 추가하거나 굽힌 팔꿈치의 체적을 보증하지 않는다.
