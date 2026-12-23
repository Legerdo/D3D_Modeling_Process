# 가동과 화면 재현

목·옷깃·소매 끝과 분할 정점, 개구 중간 표본에서 반복된 검토 문제를 일반화했다. [정규 동작 검수](../docs/09-motion.md)와 [외관 검수](../docs/APPEARANCE.md) 뒤에도 표본 사이에 남는 문제가 있을 때 쓴다. 모델의 실제 이름과 허용 범위를 읽어 입력을 바꾼다.

## 분할 정점과 실제 모서리

```powershell
python -B -m tools asset $job
python -B -m tools cage $job --part BodySurface
python -B -m tools transition human_female --style anime --strength 0.4
```

`cage`는 빈 백그라운드 Blender에서 인계 원본을 읽는다. 원본 면 코너와 GLB 삼각형을 대응시키고 가능한 경우 UV와 가중치도 대조한다. [기존 대응 모듈](../scripts/appearance/split_map.py)을 사용하며 위치만으로 다른 부품을 붙이지 않는다. `--include-map`으로 정점 번호와 실제 편집망의 변을 얻는다. 삼각화 대각선과 편집망의 모서리를 구분한다. `transition`은 공용 소체의 목 바깥 보호점, 양쪽 분할과 중간 표정에서의 비인접 자기 교차를 확인한다.

## 간섭을 재현할 때

```powershell
python -B -m tools contact $job --parts BodySurface Collar
python -B -m tools contact $job --parts BodySurface Collar --poses references/poses.json
```

[자세 예](poses.json)는 중립과 명시한 회전, 회전과 표정을 같이 읽는다. `turns`는 **glTF 월드 좌표**에서 현재 노드의 원점을 기준으로 지정한 순서대로 자손까지 회전한다. 각도 단위는 도, 표정은 0~1이다. `morphs`는 지정한 부품의 해당 키에만 적용한다. 같은 표정에 따라 움직여야 하는 다른 부속도 명시한다. 클립 표본은 `{"id":"mid","animation":0,"seconds":0.5}`처럼 주며 임의 회전과 혼합하지 않는다. 아래처럼 배열 대신 조합표를 쓰면 모든 조합을 대조할 수 있다.

```json
{
  "turns": [{"node":"head","axis":[1,0,0],"degrees":[0,4,8]}],
  "morphs": [{"part":"BodySurface","key":"JawOpen","weights":[0,0.5,1]}]
}
```

교차 수는 삼각형 쌍의 수다. 부호 거리는 교차 주변 꼭짓점에서 상대 표면의 최근접 법선에 투영한 값이다. 봉제·고정·의도한 겹침은 구분해야 한다. 구멍이 있는 면, 완전히 안에 들어간 닫힌 부품, 두 프레임 사이의 충돌을 이 결과만으로 판정할 수 없다. 통로는 [결합 검사](../docs/QUALITY.md)를 함께 사용한다.

## 같은 조건의 촬영

```powershell
python -B -m tools frames $job --plan references/frames.json
python -B -m tools page models/Example/Start.html
```

[화면 예](frames.json)는 정면과 양 사선, 기하 법선을 촬영한다. `focus`는 `whole` 또는 `face`, `center_m`은 Blender 월드 미터 3개 값, `span_m`은 촬영 폭이다. 촬영별 `channel`에는 `pbr`, `baseColor`, `normal`, `geometry` 등을 지정한다. `morphs` 또는 클립 번호와 초를 사용할 수 있다. 직접 회전은 수치 진단에서만 지원한다. 창 경계에 닿는 표본은 의도된 확대인지 확인한다.

`page`는 두 화면 폭에서 브라우저의 링크, 가로 넘침, 이미지와 외부 요청을 확인한다. 이미 제작된 3D 열람본에서 `--ready '#stage[data-ready="1"]' --key ArrowRight --capture`처럼 실제 선택자와 조작을 지정한다. 오류가 없다는 사실만으로 조형과 상호작용을 승인하지 않는다.
