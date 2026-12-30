# 인체 기준 메시 · Human base meshes

[히토리 연구 두상](studies/hitori_head/README.md)은 1.7 전신 시범의 선택 참고 자료다. 아래 다섯 소체와 별도로 보관하며, 새 작업에서 자동으로 불러오지 않는다. 더 나은 방법으로 대체하거나 폐기할 수 있다.

일반 사람형에 적용하는 [머리 전용 2종과 신체 치수 20쌍](shape_profiles/README.md)은 공용 기본 메시와 별도로 보관한다. [선택과 적용 방법](../docs/APPEARANCE.md)을 참조한다.

[사용법](../docs/BASES.md) · [한국어](../README.md) · [English](../README.en.md) · [동작 시험](../validation/bases.md)

일반형 3종은 반대쪽 사지의 미세 가중치를 정리했다. [최신 분리 시험](../validation/deformation.md)과 각 모델 검사 파일의 `isolation`에서 편집본과 교환본을 비교할 수 있다.

![두 계열의 기준 메시 다섯 종](gallery.jpg)

**얼굴 편집과 표정이 중요하면 일반형**에서 시작한다. 남성·여성·어린이는 같은 13,380개 정점과 13,378개 사각면을 쓴다. **삼각형 예산이 작고 근육형 실루엣이 맞으면 슈퍼히어로형**을 먼저 검토한다. 그림은 비교용으로 각 칸에 맞춰 투영했다. 체형 사이의 실제 키 차이는 표의 수치를 따른다.

| ID · 체형 | 키 | 삼각형 | 뼈 | 표정 키 | 편집 · 교환 | 확대 도면 · 검사 |
|---|---:|---:|---:|---:|---|---|
| `human_male` 남성 | 1.730 m | 26,756 | 53 | 4 | [BLEND](human_male/base.blend) · [GLB](human_male/base.glb) | [JPG](human_male/wireframe.jpg) · [JSON](human_male/probe.json) |
| `human_female` 여성 | 1.589 m | 26,756 | 53 | 4 | [BLEND](human_female/base.blend) · [GLB](human_female/base.glb) | [JPG](human_female/wireframe.jpg) · [JSON](human_female/probe.json) |
| `human_child` 어린이 | 1.308 m | 26,756 | 53 | 4 | [BLEND](human_child/base.blend) · [GLB](human_child/base.glb) | [JPG](human_child/wireframe.jpg) · [JSON](human_child/probe.json) |
| `hero_male` 슈퍼히어로형 남성 | 1.820 m | 12,566 | 65 | 0 | [BLEND](hero_male/base.blend) · [GLB](hero_male/base.glb) | [JPG](hero_male/wireframe.jpg) · [JSON](hero_male/probe.json) |
| `hero_female` 슈퍼히어로형 여성 | 1.775 m | 12,812 | 65 | 0 | [BLEND](hero_female/base.blend) · [GLB](hero_female/base.glb) | [JPG](hero_female/wireframe.jpg) · [JSON](hero_female/probe.json) |

BLEND에서 `Base`를 선택해 편집한다. 뼈와 와이어는 뷰포트 오버레이를 켜서 본다. 각 소체는 편집 가능한 하나의 연결된 표면, UV, 중립색 운동복 재질, `RIG`와 정점당 최대 네 개의 가중치를 가진다. 착탈 의복·안구·치아·헤어와 실제 애니메이션 클립은 작품에 맞게 추가한다.

**English.** Use the quad bases for facial editing. The child base uses dedicated child targets and joint landmarks. The two lighter, triangulated hero builds retain a humanoid rig and have no facial keys. Select `Base` in Blender and enable overlays to inspect the mesh and `RIG`. The suit is a material on the base surface. Add separate garments, eyes, teeth, hair and clips as needed. Test again after fitting.

## 손가락과 표정 · Motion samples

[손가락 굽힘 비교](hands.jpg) · [표정 비교](expressions.jpg)

![다섯 소체의 같은 손가락을 중립·중간·끝 자세로 비교](hands.jpg)

![일반형 3종의 중립·왼쪽 눈꺼풀·입 벌림·미소 비교](expressions.jpg)

`Blink_L`, `Blink_R`, `JawOpen`, `Smile`을 각각 0에서 1까지 움직여 볼 수 있다. 눈꺼풀은 안구를 넣기 전의 시험용이다. 안구 반지름과 위치를 정한 뒤 닫힘과 관통을 다시 확인한다. 손 시험은 실제 물체를 쥘 때의 접촉을 보장하지 않는다.

## Sources

- **MakeHuman Community · MPFB** — [공식 자산 조건](https://github.com/makehumancommunity/mpfb2/blob/232321450cb8f1090efb30dd70465c6749dc94d6/LICENSE.md) · [고정한 데이터](https://github.com/makehumancommunity/mpfb2/tree/232321450cb8f1090efb30dd70465c6749dc94d6/src/mpfb/data) · [체형 타깃 설명](https://static.makehumancommunity.org/mpfb/docs/assets/concept_targets.html). hm08의 body, 게임 리그와 가중치, 체형과 표정용 수치만 사용했다. 원본의 GPL 프로그램 코드는 포함하지 않았다. 일반형은 세 그룹의 young 타깃을 성별로 평균했다. 어린이는 child 타깃 6개를 같은 비중으로 합쳐 체형과 관절 기준점을 만들었다. 신체 치수 표준이나 특정 나이의 평균치로 사용하지 않는다.
- **Quaternius · Universal Base Characters** — [공식 소개](https://quaternius.com/packs/universalbasecharacters.html) · [배포·라이선스](https://quaternius.itch.io/universal-base-characters) · [Standard 사본의 출처 기록](https://github.com/olccamy/CanvasPro/blob/e56c521f6e2d27908ec33b7175ea04215fe3a03c/assets/characters/quaternius/universal-base/SOURCE.md). 공개된 Superhero FullBody 남녀 glTF와 버퍼에서 본체·UV·가중치·휴식 축을 읽었다. 위치와 가중치가 같은 UV 경계 정점만 연결했다. 여기에 있는 BLEND는 작업용으로 다시 만든 파일이다. 유료 Source 파일, 원본 이미지, 눈썹과 안구는 배포하지 않는다.
- **사용 조건** — 두 계열 원자료는 [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/)으로 개인·상업 용도, 수정, 재배포가 가능하다. [원문](https://creativecommons.org/publicdomain/zero/1.0/legalcode.en)을 참고한다. 저장소 제작 코드의 [Apache-2.0](../LICENSE)과 원자료의 조건을 구분한다. 사용자가 따로 추가한 캐릭터·도면·상표·외부 자료의 권리는 별도 확인한다.
- **변환 기록** — [원자료 31개의 버전과 SHA-256](sources.json) · [체형 매핑](profiles.json) · [관절별 보정값](tuning.json) · [배포 파일 해시](registry.json). 두 계열 모두 몸통의 요철을 완화하고 표면 재질, 뼈의 회전 중심과 가중치를 조정했다. 일반형에는 표정 변형량과 발끝 보정이 포함된다.

Both source families are available under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). The Blender files are locally rebuilt derivatives. The repository code uses [Apache-2.0](../LICENSE). Check the rights for additional references separately.
