# 외부 사례 분석 · youngbin201/sua

2026-12-24 KST · [종합 판단](README.md) · [부위별 연습](PRACTICE.md) · [성공 판정](REVIEW.md) · [공개 자료 대장](SOURCES.md)

## 비교의 전제

[공개 저장소](https://github.com/youngbin201/sua)의 [95fab5c](https://github.com/youngbin201/sua/tree/95fab5c65cfe212a763b9845754242c54c2100cf)를 기준으로 조사했다. 이 사례는 한 캐릭터의 얼굴·옷·자세·전용 셰이더를 함께 조율한다. D3D는 대상과 원화가 바뀌어도 같은 제작·검수 방법으로 닮은 한 모델을 인계해야 한다. 한쪽의 완성도나 제작에 쓴 AI의 우열을 평가하지 않았다. 제작 도구에 대한 설명은 [작성자 기록](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/README.md#L126-L132)이며, 모델 버전별 성능을 비교할 대조군은 없다.

**가장 유용한 원리는 바뀌면 안 되는 점을 먼저 정하는 것이다.** 얼굴 앞면은 보존하고 두개와 목 연결부를 맞춘다. 하나의 입술 접촉선에서 겉선과 입 안을 함께 유도한다. 장갑·신발·옷과 접촉하는 부분은 실제 장착 후에 다시 확인한다. 모양을 바꿀 때 표현층과 검수 지점이 따로 떠다니지 않도록 한다.

### 근거와 사용 범위

- Git 트리에서 파일 153개를 확인했다. 프로젝트가 직접 작성한 소스·검수·화면과 설명·조건 등 텍스트 62개를 고정 커밋의 파일 식별값과 대조했다. 배포 라이브러리 내부 전체나 모든 제작 중간물을 감사한 범위는 아니다.
- [공개 얼굴 비교](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/preview/face.png)와 [표정 표본](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/preview/expr.png)을 직접 봤다. 기본 입은 가운데가 비교적 얕게 이어지고 양끝에서 짧게 들린다. 짧은 미소와 크게 벌리는 웃음에서 눈꺼풀과 눈썹의 조합이 다르다. 사진의 두 번째 칸을 실제 45°로 간주하지 않았다.
- VRM 세 개와 웹용 JSON을 메모리에서 읽어 Git의 파일 식별값을 확인했다. D3D의 [기존 배열 해석기](../../../scripts/appearance/glb.py)로 일반·희소 배열을 복원했다. 공개 NPZ는 객체 역직렬화를 끈 채 숫자·문자열 배열만 확인했다. 공급된 실행 코드, 피클 캐시, 뷰어, Blender 파일을 실행하지 않았다. 원점부터 재빌드한 성공이나 외부 게임 엔진 호환성을 주장하지 않는다.
- [권리 구분](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/LICENSE.md#L1)에 따르면 제작 및 검사 코드와 자체 뷰어에는 [PolyForm Noncommercial 1.0.0](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/LICENSE-CODE.md)이 적용된다. 캐릭터와 관련 데이터에는 [VRM Public License 1.0](https://vrm.dev/licenses/1.0/)과 저장소의 비영리·표기 등 조건이 붙는다. 일부 의존성의 별도 라이선스는 해당 저작물에만 적용된다. 코드와 모델, 고유 치수표·색·자세·가중치·이미지를 공용 자료로 옮기지 않았다. 아래는 관찰한 기능, 독립적으로 풀 문제, 필요한 검증 조건이다. 원본 일부를 향후 배포하려면 먼저 해당 범위의 조건과 사용 목적을 다시 검토한다.

## 파일과 결과물의 일치 여부

| 자료 | 삼각형 | 스킨 관절 | 메시 | 확인한 특성 |
|---|---:|---:|---:|---|
| [교복](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/export/character.vrm) | 134,411 | 190 | 7 | 표정 22, 흔들림 체인 28, 충돌체 58 |
| [확인용 착장](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/export/character_inner.vrm) | 121,251 | 190 | 7 | 표정 22, 흔들림 체인 10, 충돌체 58 |
| [다른 머리](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/export/character_ponytail.vrm) | 125,756 | 190 | 7 | 표정 22, 흔들림 체인 32, 충돌체 43 |
| [웹 묶음](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/viewer/model.json) | 200,441 | 224 | 12 | 두 착장과 머리를 함께 보관한 총량. 한 화면의 그리기 비용과 구분한다. |

- 세 VRM 모두 휴머노이드 본 항목 54개, 노드 제약 48개를 확인했다. 얼굴과 눈 각각 표정 22개에 위치와 법선 목표가 있다. 13개는 기본 표정, 9개는 사용자 정의다. 22×2 부품×2 속성에 해당하는 희소 접근자 88개가 있었다. 이 수치는 완성된 표정의 품질 등급이 아니다.
- VRM 세 개와 웹용 모델에 표준 glTF 애니메이션 클립은 0개였다. [별도 자세 대장](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/viewer/poses.json)에서 정지 24개와 반복 동작 6개를 확인했다. 그중 18개 항목에 착장별 보정이 있었다. 웹에서 보이는 동작이 VRM만 불러온 앱에서도 재생된다고 간주하면 안 된다.
- 교복과 확인용 착장의 Face 10,699점, Eye 2,356점을 각각 원래 순서로 비교했다. 인덱스와 기본 법선, 순서대로 복원한 위치·법선 모프 배열이 일치했다. 상하 약 12.75 mm의 공통 평행이동을 제외하면 두 부위 모두 최대 잔차가 0.001 mm 미만이다. 웹 자료의 신발 높이 보정량과도 맞는다. 반면 Body 전체에 같은 이동을 제거해도 최대 약 2.80 mm가 남았다. **머리와 몸에 같은 불변 조건을 적용하지 말아야 하는 사례**다. 이 검사는 정지 기본 배열을 대상으로 했다.
- [두상 피팅 자료](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/assets/head_fit.npz)에서 8,383개 위치 중 보존 표시 6,030개의 변위가 계산 오차 수준이었다. 목 쪽 경계는 84점이다. 이 숫자를 복제할 필요는 없다. 보호 영역 변위가 작다는 사실을 직접 확인할 수 있는 구조가 중요하다.
- [웹 부품 대응 자료](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/check/pieces.npz)에서 68개 범위와 112,049개 대응 항목을 확인했다. 웹 모델의 12개 메시에서 범위 밖으로 나간 구간이나 이름이 배정되지 않은 점은 없었다. 원래 편집망과 저장 후 분할 정점을 잇는 정보를 별도 보존하는 것이 유용하다.
- [알려진 한계](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/README.md#L113-L124)는 머리와 소매의 간섭, 일부 자세의 눌림·무늬 늘어남, 주사율 차이와 미검증 엔진을 언급한다. 해당 저자의 진술이다. 웹에서 노멀맵을 쓰지 않는다는 같은 설명과 달리 이 커밋의 웹 모델에는 몸·옷·머리의 normalTexture 참조가 있고, [재질 설정](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/viewer/app.js#L23-L35)과 [셰이더 분기](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/viewer/shaders.js#L70-L73)에도 사용 경로가 있다. 실제 브라우저 픽셀까지 판정하지 않았다.

## 무엇을 시험할 것인가

‘우선’은 기존 결함과 직접 관련된 조사 후보, ‘조건부’는 명시된 증상이 있을 때만 비교할 방법, ‘보류’는 현 인계 범위에서 비용이나 종속성이 큰 방법이다. 모두 적용 전이다.

아래 31개 기능을 **우선 15개, 조건부 12개, 보류 4개**로 분류했다. 유사한 기능을 새로 만들기 전에 [현행 공용 도구](../../../tools/README.md)와 [이미 해결한 사례](../../../references/intake.md)를 대조한다.

### 얼굴과 표정

| 검토 순위 | 내용과 위치 | D3D에서 검토할 방법 | 반례 또는 확인 조건 |
|---|---|---|---|
| 우선 | **얼굴을 앞뒤 단면으로 나눔** · [face.py · plan·surf](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/face.py#L6-L44) | 높이별로 중심선, 가장 넓은 부위의 위치와 접선, 뒤쪽 깊이를 따로 정한다. D3D에서는 원화에 맞춘 기존 망 단면의 제어값으로만 쓴다. | 정면 폭을 지킨 후보가 사선의 입 옆 여백과 뒤통수·턱 폭도 유지하는지 확인한다. |
| 우선 | **구조와 국소 강조의 분리** · [face.py · features](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/face.py#L126-L145) · [head.py · 두상 경계](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/mannequin/head.py#L38-L58) | 코·안와·볼·입 받침을 독립적으로 조정한다. 눈이 이미 맞으면 하관 후보에 눈 변경을 섞지 않는다. | 볼을 편 안에서 코끝이 납작해지거나 입이 묻히면 실패다. |
| 우선 | **입술이 닿는 경로를 공용 기준으로 사용** · [face.py · mouth_lines](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/face.py#L61-L77) · [face.py · 입 주위 고리](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/face.py#L174-L185) | 중앙·양 끝과 중간의 닫힘선을 둔다. 폭, 끝의 높이, 뒤로 감기는 양, 얼마나 벌릴지를 분리한다. | 중립·미소·약한 개구·최대 개구에서 양끝이 뒤집히지 않고 닫은 뒤 같은 점으로 돌아와야 한다. |
| 우선 | **그리는 입선과 입 안의 기준을 공유** · [model.py · loops·mouth_inside](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/model.py#L76-L110) · [eyes.py · mouth_line](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/eyes.py#L94-L97) | 최종 입술의 위아래 경계를 읽어 선과 구강의 위치를 잡는다. 선만 독립 조절해도 접합 기준은 유지한다. | 입술 위치만 고친 뒤 구강이 뜨거나 치열이 밖으로 나오지 않는지 가시성 대조를 한다. |
| 우선 | **두상 전면과 목 하단 보호** · [headfit.py · fit](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/headfit.py#L13-L48) · [model.py · finished](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/model.py#L68-L74) | 바뀌지 않을 전면과 몸 경계를 고정하고 그 사이만 부드럽게 잇는다. 착장 피팅은 반대로 머리를 보호하고 필요한 몸 영역만 허용한다. | 머리 좌표계로 정렬한 턱·입·눈의 최대 이동점과 경계 변형을 본다. 좌표 전체의 높이 차이를 얼굴 변화로 오인하지 않는다. |
| 우선 | **표정별 부속·법선 동기화** · [expr.py · 표정 정의](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/expr.py#L1-L18) · [export_gltf.py · face_targets](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/export_gltf.py#L36-L48) · [export_gltf.py · 출력](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/export_gltf.py#L145-L155) | 표정이 영향을 주는 부품을 선언하고 같은 상태를 내보낸다. 법선 고정과 변위 사용을 비교한다. | 각 부품 바인딩, 중간 법선, 실제 선의 꺼짐·광택·입술 터짐을 같이 검사한다. 모든 키에 법선 변위를 강제하지 않는다. |
| 조건부 | **피부 방향과 잉크선 두께 조절** · [face.py · soft_normals](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/face.py#L268-L278) · [model.py · outline_width](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/model.py#L60-L65) | 큰 얼굴 면을 따르는 음영과 코끝·턱 경계의 강조, 입 안·눈꺼풀 내부의 선 두께를 구분한다. | 좌표를 고정한 뒤 재질만 비교한다. 전용 외곽선 속성이 무시되어도 피부와 입은 이어져야 한다. |
| 조건부 | **눈·귀 기준 재배치** · [eyes.py · Skin·lid3d·iris](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/eyes.py#L8-L56) · [ear.py · onto·above](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/ear.py#L20-L35) | 눈꺼풀 고리와 곡면에 맞춘 안구 부속, 귀와 두피 사이의 표면 거리를 본다. | 반감김, 시선 전환, 귀 뿌리와 머리 장착 경계의 들뜸으로 확인한다. |
| 보류 | **전용 얼굴 생성망으로 교체** · [face.py · topology](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/face.py#L79-L125) · [head.py · 밀도와 완화](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/mannequin/head.py#L123-L166) | 고정 번호·연결·모프에 맞춘 전용 망은 D3D 기존 후보와 호환되지 않는다. 형태를 정하는 순서만 참고한다. | 현재 위상에서 동일한 결함이 반복되고 필요한 접촉선 자체가 부족할 때 별도 실험으로 분리한다. |

### 손, 발, 몸통, 장착 관계

| 검토 순위 | 내용과 위치 | D3D에서 검토할 방법 | 반례 또는 확인 조건 |
|---|---|---|---|
| 우선 | **손바닥 좌표계와 손가락별 굽힘** · [skel.py · 손의 축](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/skel.py#L13-L18) · [body.py · palm_side](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/body.py#L62-L64) · [skn.py · 기본 손 설계](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/base/skn.py#L15-L30) | 손목, 손바닥 법선, 엄지 쪽과 중지 쪽을 기준으로 손 형태를 비교한다. 손가락마다 마디와 방향을 다르게 유지한다. | 편 손·느슨한 손·쥔 손에서 손톱 회전, 엄지 맞댐과 손가락 교차를 본다. |
| 우선 | **맨발의 앞발을 별도 조형 대상으로 봄** · [foot.py · rows·toe·shape](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/foot.py#L14-L84) · [foot.py · finer·nails](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/foot.py#L88-L122) | 뒤쪽 연결을 고정하고 발가락별 시작 위치·발끝·등 높이와 갈라짐을 따로 다룬다. D3D는 기존 발 정점에서 먼저 검토한다. | 발등의 덮개 같은 꺾임, 세로 늘어남, 바닥 접촉과 발톱 방향을 확인한다. 외부 예제처럼 앞쪽 면을 잘라내는 작업은 기본에서 제외한다. |
| 우선 | **맨발·양말·신발의 조건 분리** · [lower.py · 양말](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/lower.py#L211-L247) · [lower.py · 신발](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/lower.py#L248-L321) · [model.py · 착장 그룹](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/model.py#L13-L19) | 신발 내부 형상, 맨발, 보이는 양말을 구분한다. 신발을 가리는 것만으로 맨발용 형상이 자동으로 생기지 않는다. | 모드 전환 때 부품과 모프가 함께 맞는지, 반대편에 전이되는지 확인한다. |
| 우선 | **신발 높이 차이와 접지** · [export_gltf.py · barefoot](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/export_gltf.py#L114-L117) · [app.js · applyPose·low](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/viewer/app.js#L90-L115) · [floor.py · 발 검사](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/check/floor.py#L1-L15) | 발별 지지 상태를 기록하고 밑창 높이 보정과 관절로 생긴 변위를 따로 저장한다. | 한 발 서기·발끝 떼기·앉기에서 지지발만 검사한다. 보정 전 원본도 확인해 바닥 관통을 숨기지 않는다. |
| 우선 | **원래 닿아야 하는 손의 접촉 보존** · [hands.py · table](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/check/hands.py#L1-L21) · [armfit.py · resting·hold](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/check/armfit.py#L98-L143) | 몸을 짚던 손이 착장 뒤 옷에서 떠 버리는 현상도 본다. 손바닥과 손끝의 접촉 상대·구간을 먼저 지정한다. | 접촉 의도, 지나친 파묻힘, 떠 있음, 놓는 시점을 판독한다. 우연히 가까운 부위를 의도한 접촉으로 고정하지 않는다. |
| 조건부 | **체형에서 옷의 경계면 추정** · [body.py · sdf·on_skin](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/body.py#L98-L133) · [cloth.py · form·land·vest_cage](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/cloth.py#L64-L122) · [inner.py · section·settle](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/inner.py#L11-L44) | 가까운 피부를 찾을 때 부위와 표면 방향을 제한한다. 의복의 여유량을 단면과 경계별로 둔다. | 겨드랑이에서 반대편 피부로 튀는 점, 붙어야 할 목깃과 떨어져야 할 겉옷을 구분한다. |
| 조건부 | **옷깃·소매·진동둘레의 복수 자세 피팅** · [armhole.py · edge·sleeve](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/armhole.py#L18-L50) · [cloth.py · sewn·armhole](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/cloth.py#L422-L452) | 봉제선과 소매의 목표 흐름을 여러 자세에서 같이 비교한다. 단면 밀림과 가중치 문제를 구분한다. | 실제로 맞출 때 쓰지 않은 팔 올림과 비틀림에서도 겨드랑이 너비와 옷 끝이 유지돼야 한다. |
| 조건부 | **가중치 제한 전후의 움직임 유지** · [limit.py · matrices·four](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/limit.py#L10-L31) · [rig.py · few](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/rig.py#L98-L111) | 영향을 줄일 때 원래 자세별 변위와의 차이를 비교한다. 네 개는 예제의 인계 조건이다. | 상위 가중치만 남긴 결과보다 미사용 복합 자세의 최대 편차와 이음새가 모두 나아질 때 검토한다. |
| 조건부 | **착장별 자세 보정 보관** · [armfit.py · solve](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/check/armfit.py#L161-L225) · [armfit.py · arms_of·main](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/check/armfit.py#L250-L299) | 원래 연기에서 얼마나 바뀌었는지 남기고 작은 조정으로 접촉을 복구한다. 반복 동작은 시간축의 튐도 확인한다. | 원화 자세·승인 포즈 자체는 고정한다. 전용 뷰어에만 있는 보정을 범용 GLB의 성공으로 세지 않는다. |
| 보류 | **보이지 않는 몸 부분 절단** · [body.py · parts_of·split_ring](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/body.py#L51-L95) · [export_gltf.py · 소매 부근 분리](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/export_gltf.py#L128-L138) | 착장이 고정된 경우에만 별도 배포 최적화로 검토한다. 마스터는 연속된 몸체와 원래 좌표 대응을 유지한다. | 교체·가림 제거·포즈에서 빈 공간과 단면 노출을 확인하지 못하면 제외한다. |

### 검사, 머리카락, 재질, 배포

| 검토 순위 | 내용과 위치 | D3D에서 검토할 방법 | 반례 또는 확인 조건 |
|---|---|---|---|
| 우선 | **실제 재생기의 자세 다시 읽기** · [vrm.py · Model·plan·dump](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/check/vrm.py#L25-L70) · [shot.py · 촬영](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/check/shot.py#L6-L30) · [sheet.py · 모음판](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/check/sheet.py#L7-L15) | 재생기의 본 행렬과 표시 상태를 회수해 수치·사진에 같은 ID를 준다. D3D는 이미 모프·본 대조가 있으므로 사용자 뷰어 검증이 필요할 때 확장한다. | 동일한 시간·옷·머리·시선·준비 프레임에서 재실행한다. 재생기 내부 값에 접근하지 못하면 시각 판독으로 표시한다. |
| 우선 | **겹침과 외부 노출 분리** · [poke_vrm.py · lining·covers](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/check/poke_vrm.py#L13-L65) · [poke_vrm.py · run·places](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/check/poke_vrm.py#L84-L114) | 기본 자세에서 덮이는 표본, 안감·외피와 열린 가장자리를 나누고 다른 방향에서 밖으로 드러나는지 확인한다. | 물리 교차와 화면 노출을 따로 남긴다. 일부 광선에서 안 보였다는 이유로 기존 교차 실패를 지우지 않는다. |
| 우선 | **개구부 안쪽과 안감** · [holes.py · look](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/check/holes.py#L6-L29) · [export_gltf.py · plugs](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/export_gltf.py#L100-L113) | 소매나 깃의 안쪽으로 들여다볼 때 첫 표면이 허용된 안감·팔인지 확인한다. 필요한 위치에서만 두께와 안쪽 처리를 검토한다. | 색이 비슷해도 소속 면을 확인한다. 소매 전체나 의도적인 통로까지 막으면 실패다. |
| 우선 | **국소 최악 사례와 전체 근거 병기** · [final.py · run·best](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/check/final.py#L4-L13) · [poke_vrm.py · 위치별 묶음](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/check/poke_vrm.py#L104-L130) | 좌우·부품·위치별로 가장 나쁜 프레임을 앞에 노출한다. 전체 로그와 기존 사진은 유지한다. | 빈 결과와 하위 명령 실패를 성공과 구분한다. 외부 요약기의 텍스트 추출을 자동 승인기로 가져오지 않는다. |
| 조건부 | **무늬 손실의 원인 구분** · [stretch.py · 큰 특이값과 면적](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/check/stretch.py#L10-L41) | 평면 무늬에서 기본 모델까지 생긴 늘어남과 기본 모델에서 동작 중 더 늘어난 양을 분리한다. | 체크·문자·띠의 최대 방향 늘어남과 영향 면적을 함께 확인한다. UV 이음과 퇴화 삼각형은 별도 처리한다. |
| 조건부 | **헤어 안쪽 층 노출** · [hair_layers.py · Hair.look](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/check/hair_layers.py#L10-L32) | 머리 안쪽의 어두운 면이 바깥 가닥보다 먼저 보이는 넓이와 깊이를 각도별로 찾는다. | 의도적으로 갈라진 앞머리와 외피를 뚫은 속면을 구분한다. 미리 분류한 부품을 사용한다. |
| 조건부 | **옷 위 머리카락의 충돌 기준 갱신** · [collider.py · build·dressed·fresh](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/collider.py#L37-L56) · [hair_a.py · drape](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/hair_a.py#L43-L82) · [cloth_sim.py · 원단 계산](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/lib/cloth_sim.py#L37-L99) | 머리카락을 몸과 완성 상의 위에 맞추고 옷 형상 변경 시 해당 충돌 기준을 갱신한다. 기존 원단 공정과 역할을 대조한다. | 임시 충돌체와 완성 충돌체를 구분한다. 오래된 옷으로 계산한 모발은 보류한다. |
| 조건부 | **가닥을 만들기 전 큰 머리 덩어리와 고정점** · [hair_a.py · cut_sheet·strand](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/hair_a.py#L116-L166) · [hair_p.py · comb·lock](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/hair_p.py#L33-L78) · [style.py · 스타일 분리](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/style.py#L1-L15) | 늘어지는 머리는 큰 흐름에서 가닥을 나누고 묶는 머리는 고정점까지 방향장을 잡는다. 교체 부속에 공통 장착 기준을 둔다. | 고개 전후·좌우, 어깨와 팔 올림에서 외형, 머리 교체 때의 눈·귀·깃 보존을 본다. |
| 조건부 | **UV·필터·옷감 표현 분리** · [uvcut.py · 절개와 펼침](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/uvcut.py#L11-L44) · [atlas.py · 배치·번짐·AO](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/atlas.py#L40-L112) · [paint.py · 옷감과 선](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/paint.py#L26-L104) | 재단선과 표면 길이에 따른 패턴 방향·주기·이음, 섬 밖 색 채움, 움직이는 부품 사이 고정 그림자를 따로 본다. | 근거리·납품 배율·축소 화면에서 무늬 점멸·이음 번짐·움직인 뒤 남은 그림자를 확인한다. |
| 조건부 | **교체할 때 흔들림 초기 상태 관리** · [springs.py · 시뮬레이션 표본](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/springs.py#L21-L77) · [app.js · 교체와 안정화](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/viewer/app.js#L117-L162) | 같은 포즈라도 헤어와 착장에 따라 시작 상태가 달라질 수 있다. 준비 시간·고정 시간 간격·반복 주기를 기록한다. | 바로 전환한 순간과 안정 후를 모두 본다. 프레임률 또는 이전 자세에 따라 달라지면 재현 한계를 기록한다. |
| 보류 | **전용 뷰어에 의존하는 연출** · [app.js · 재질과 표시](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/viewer/app.js#L23-L79) · [shaders.js · 빛과 선](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/viewer/shaders.js#L65-L111) · [split_web.py · 웹 배포](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/split_web.py#L1-L24) | 앞머리·눈의 표시 순서와 재질별 선, 웹 묶음은 별도 렌더링 방식이다. 향후 뷰어 사양을 정할 때 비교할 수 있다. | 일반 GLB와 전용 화면을 분리한다. 데스크톱에서 승인한 품질을 모바일이나 별도 엔진에 자동 승계하지 않는다. |
| 보류 | **일괄 VRM·FBX·편집본 경로 도입** · [pose.py · 휴식 자세·모델 자세](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/pose.py#L31-L76) · [make_blend.py · 교환본 재구성](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/make_blend.py#L7-L81) · [export_gltf.py · VRM 확장](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/export_gltf.py#L74-L86) | 형식별 자세·축·제약·모프와 의존 기능 목록은 참고한다. 현재의 편집본과 GLB 비교를 유지한다. | 원본 단위와 교환 단위, 보조 본과 흔들림 기능의 전달 여부를 각각 확인할 수 있을 때만 범위를 넓힌다. |

## 비교 결과를 어떻게 해석할 것인가

### 사선에서 입이 뒤에 놓이는 효과

두상 피부와 입선은 역할이 다르다. 예제의 겉선은 [입술 위 경계에 맞춘 별도 부속](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/eyes.py#L94-L97)이고 그 주변에는 [위·아래 입술과 뒤쪽의 여러 고리](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/face.py#L174-L225)가 있다. 중앙부를 옅게 그린다는 사실 하나로 답이 나오지 않는다. 현재 D3D의 세 사례에도 비슷한 중앙 생략이 있다.

공개 웹 묶음의 중립 기본 배열에서 입선의 가로 절반 폭을 w로 삼았다. 양 끝의 높이는 중앙보다 약 0.111w 높고 앞뒤로는 약 0.424w 뒤에 있다. 입 중앙보다 0.33w 위에서, 얼굴 중심에서 좌우 w와 2w만큼 떨어진 피부 표면의 평균 깊이 차는 0.556w였다. 20~45% 높이로 옮겨도 경향을 대조했다. 입꼬리는 안쪽으로 감기되, 그 바깥 볼 전체가 같은 속도로 꺾이지 않는 예다. 이 비율을 다른 그림에 복사할 이유는 없다.

**서로 반대처럼 보이는 두 조언을 함께 시험할 수 있다.** 아크시스템웍스의 [강의 36~39장](https://docswell.com/s/ASW_Academy/5D2VY6-GG-Modeling)은 입꼬리의 공간적 깊이와 단면을 다룬다. D3D의 [기본 볼 축](../../CANDIDATES.md)은 입 옆 피부를 함께 바꿀 수 있다. 입꼬리만 뒤로 넣으면 먼 쪽 끝이 실루엣에서 안으로 들어갈 수 있다. 바깥 볼까지 똑같이 후퇴시키면 그 실루엣도 안으로 이동해 효과가 사라질 수 있다. 반대로 여백만 키우려고 볼을 전반적으로 부풀리면 턱 앞과 귀 밑의 곡률을 망칠 수 있다. 각 부위를 분리해 인과를 확인한다.

### 발 모양과 접지

확인용 착장의 BodyInner를 직접 자른 결과와 웹의 대응되는 양발을 확인했다. 발끝에서 앞뒤 길이의 5%, 14%, 23% 들어간 단면 높이는 각각 약 14.8, 18.9, 26.8 mm다. 웹 몸체는 신발 높이만큼 떠 있는 원래 배열을 가지며, 확인용 VRM에서는 같은 발의 최저점이 지면으로 내려온다. 발가락을 짧게 깎는 조치와 지면 높이를 내리는 조치를 구분한다. 발 길이·발볼이 다른 캐릭터에 이 값을 규격으로 쓰지 않는다.

끝부분을 새 망으로 만든다는 해결법에는 교체 비용이 따른다. D3D의 [기준 소체](../../BASES.md)와 표정·리그를 이미 유지한 작업은 국소 후보로 해결되는지 먼저 본다. 교환본에서 안정적인 고정 경계·UV·가중치가 따로 확인된 경우에만 망 교체를 비교한다.

### 법선과 움직임의 경계 사례

[표정 목표 계산](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/export_gltf.py#L36-L48)의 결과를 확인하기 위해 기본 VRM의 위치와 법선 접근자를 해석했다. 양 끝 목표만 정상이어도 중간값에서는 기본 법선과 반대 방향 변위가 만나 길이가 작아질 수 있다. 단일 키를 절반 적용하고 정규화하기 전, happy의 Eye 묶음 중 법선 길이 0.1 미만인 점 22개를 찾았다. [부품 대응](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/check/pieces.npz)을 적용한 웹 배열에서 흰자와 눈 주변 쐐기 부품에 해당했다. Face 묶음의 같은 키에서는 0개였다.

이는 **확대 확인할 지점**이다. 가려진 면일 수 있으며 입력 시점, 최종 재질과 실제 재생에 따라 화면에 보이지 않을 수 있다. 0.1은 이번 표본을 좁힐 때 쓴 값이다. 화면 결함 판정, 일반 품질 기준, 특정 뷰어의 오류로 해석하지 않는다.

## 구현 전에 남길 경계

1. D3D의 [사각망 대응](../../../scripts/appearance/split_map.py), [독립 촬영](../../../tools/review/frames.py), [표정 상태 복원](../../../scripts/appearance/motion.py), [기존 원단 작업](../../CLOTH.md)을 우선 사용한다. 이미 있는 기능을 새 구현으로 세지 않는다.
2. 외부 코드나 수치표를 복사해 수정을 시작하지 않는다. 필요한 입력·관찰량·반례를 이 문서에서 추리고, 원래의 D3D 단위·자산·문서·검사에서 독립된 최소 시편을 정의한다. 제3자 라이브러리가 필요하면 원 배포처와 조건을 별도로 확인한다.
3. 공개 예제의 중간 산출물에 기대는 경로가 있다. [의상 충돌 기준](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/collider.py#L37-L54)에서 임시 형태로 대체되는 경우와 [웹 분리 작업](https://github.com/youngbin201/sua/blob/95fab5c65cfe212a763b9845754242c54c2100cf/src/split_web.py#L1-L24)의 파일 교체 동작도 확인했다. 기존 작업을 이 경로로 변환하지 않는다.
4. 후보를 제대로 만들었는지와 납품 가능한 모델인지를 분리한다. 다른 체형과 다른 원화에도 같은 절차가 작동하고, 새 자세에서도 문제가 줄며, 승인된 기존 기능이 유지될 때만 공용화를 검토한다.
