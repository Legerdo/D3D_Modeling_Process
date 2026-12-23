# 자료별 적용성 및 실측 근거

2026-12-23 KST · [종합 결론](README.md) · [변형 파일 전체 목록](targets.csv)

**판정 범위**는 공개 자료와 실제 변위 파일, 현재 연결 구조와 검수 경로의 대조다. 새 모델에 적용하지 않았다. 시험 후보는 사용 권리와 데이터 형식을 우선 확인한 자료다. 실제로 얼굴이 닮는지, 표정이 유지되는지, 옷이 정확히 맞는지는 별도 검증 대상이다.

## 1. 바로 비교할 후보

### 공통 망에서 애니메이션과 반실사를 시작하는 자료

[MakeHuman Cartoon 01 원목록과 미리보기](https://static.makehumancommunity.org/assets/assetpacks/cartoon01.html) · [공식 CC0 압축본](https://files2.makehumancommunity.org/asset_packs/cartoon01/cartoon01_cc0.zip)

변형 파일 안에는 정점 번호와 세 방향의 이동량이 있다. 아래 값은 0이 아닌 이동량을 가진 **본체 정점 수**이며 완성 캐릭터의 품질 점수가 아니다. 머리·목 바깥은 원본 게임 리그에서 머리와 목 양쪽의 가중치가 모두 0인 정점으로 분류했다.

| 변형 이름 | 본체 | 머리·목 바깥 | 판정 |
|---|---:|---:|---|
| [spamrakuen_anime_stylized_enhanced_head_only](https://static.makehumancommunity.org/assets/assetpacks/spamrakuen_anime_stylized_enhanced_head_only.png) | 4,410 | 0 | **시험 1순위**. 얼굴 전체의 출발형. 관절용 점이 움직이지 않아 눈·턱의 기준 위치를 따로 확인한다. |
| [spamrakuen_toon_eyes_and_slim_body_head_only](https://static.makehumancommunity.org/assets/assetpacks/spamrakuen_toon_eyes_and_slim_body_head_only.png) | 4,410 | 0 | **시험 1순위**. 큰 눈과 얼굴 윤곽 비교. 관절용 점 128개에 변위가 있다. 별도 안구와 속눈썹은 다시 맞춘다. |
| spamrakuen_sr_anime_female_lips_01 | 237 | 0 | 부분 시험. 제작자가 지정한 SR 계열 입술용이므로 입선과 표정 확인이 선행된다. |
| spamrakuen_sr_anime_female_head_var_01 | 4,186 | 34 | 조건부. 팔·손 등 영향이 있으며 바깥쪽 최대 약 1.11 mm다. 전용 원형과 마스크가 필요하다. |
| sonntag78_toonify_head | 5,112 | 632 | 머리 단독으로 보류. 어깨·위팔 등에도 변위가 있고 제작자도 어깨 관절 주의점을 적었다. |
| drednicolson_anime_stylized_enhanced | 13,380 | 8,886 | 반실사와 애니 사이의 전체 비율을 탐색할 때 참고한다. 제작자는 부분 강도 사용 사례를 설명한다. |
| alexander_cidbal_toon_eyes_and_slim_body | 13,380 | 8,886 | 눈과 전신 비례를 함께 변경한다. 원래 몸을 보존하는 용도로는 제외한다. |
| spamrakuen_sr_anime_female_01 / 02 | 각 13,380 | 각 8,886 | 전신형 2종. 기본 실루엣이 목표에 맞는 경우에만 별도 비교한다. |
| jaldmic_anime_head_and_body_v6_chiby | 13,380 | 8,886 | 과장된 등신을 요구할 때 분리 시험한다. 일반 어린이 체형의 기준으로 쓰지 않는다. |

두 1순위 파일은 모두 원문에 hm08이 명시돼 있다. 각 4,410점 중 머리 주가중 4,076점, 목 주가중 243점, 몸통·쇄골이 주가중인 경계 91점이다. 따라서 바깥 0이 목 아래를 절대 움직이지 않는다는 뜻은 아니다. 두 파일은 동시에 더하지 말고 같은 초기값에서 각각 비교한다. **반실사**는 한쪽을 약하게 적용한 상태와 실사 기본형에서 눈·광대·코·턱을 개별 보정한 상태를 함께 비교한다.

### 실사 기본형·표정·국소 변형

| 자료 | 확인한 내용 | 적용 판단 |
|---|---|---|
| [MPFB 고정 버전의 대상 목록](https://raw.githubusercontent.com/makehumancommunity/mpfb2/232321450cb8f1090efb30dd70465c6749dc94d6/src/mpfb/data/targets/target.json) | 머리·눈·광대·턱·코·입과 전신의 부위별 조절 | 현 소체와 가장 가까운 기본 선택. 얼굴 폭과 깊이를 따로 조정할 수 있다. |
| [Cheek 01](https://static.makehumancommunity.org/assets/assetpacks/cheek01.html) · [Nose 01](https://static.makehumancommunity.org/assets/assetpacks/nose01.html) · [Ears 01](https://static.makehumancommunity.org/assets/assetpacks/ears01.html) | 5개·15개·8개. 예를 들어 `elvs_sunken_cheeks_1`은 본체 74점, `habanero_nostril_alar_rounding`은 210점이다. | 실사·반실사 세부 후보. 변형 방향이 원화와 맞는 경우만 선택한다. 꺼진 볼을 더 파는 등 반대 교정에 주의한다. |
| [Arms 01](https://static.makehumancommunity.org/assets/assetpacks/arms01.html) · [Hands 01](https://static.makehumancommunity.org/assets/assetpacks/hands01.html) | 5개·4개. 아래팔, 위팔, 손목, 겨드랑이, 손가락과 손바닥의 국소 형태 | 전신 비율을 먼저 맞춘 뒤 필요할 때만 검토한다. `jujube_knobby_knuckles`에는 관절용 보조점 40개도 포함된다. |
| [Faceunits 01](https://static.makehumancommunity.org/assets/assetpacks/faceunits01.html) · [MPFB Export Copy](https://static.makehumancommunity.org/mpfb/docs/exporting/export_copy.html) | ARKit 계열 표현 52개. 좌우 눈 감기에는 각 718개, 턱 열기에는 2,249개 본체 정점에 변위가 있다. | 기존 눈 감기·미소·턱 열기와 중복되는 키부터 대조한다. `tongueOut`의 226점은 전부 혀 보조면이며 현재 본체에 대응하는 점은 0이다. 52개 전체가 그대로 작동한다고 볼 수 없다. |

전신이나 머리의 기본 모양을 결정하는 변형과 재생 중 움직이는 표정은 용도를 구분한다. 편집본에는 제작 근거를 남기고 GLB에는 작업 목적에 필요한 표정만 보내는 방향이 적절하다. 시선·눈꺼풀·입 안쪽 부품은 따로 붙인 메시에도 동작이 전달돼야 한다.

## 2. 전신을 잡는 실제 자료

### 현행과 후보의 차이

- [공용 소체 원자료 명세](../../../bases/sources.json)에는 MPFB 변형 원자료 24개가 고정돼 있다. 체형 기초 자료 12개와 표정 자료 12개다. [변환 코드](../../../scripts/bases/convert.py#L28)는 체형별로 해당 자료를 조합하고 표정 4개를 만든다. [소체 생성 코드](../../../scripts/bases/make.py#L15)는 중립 이너가 덮는 몸통의 국소 요철도 줄인다.
- 프로젝트가 사용하는 [MPFB 원본 버전의 전체 파일 목록](https://api.github.com/repos/makehumancommunity/mpfb2/git/trees/232321450cb8f1090efb30dd70465c6749dc94d6?recursive=1)에서 `src/mpfb/data/targets/` 아래 압축 변위 파일 1,258개를 확인했다. 한 기능이 좌우·증감·체형 조합으로 여러 파일을 쓸 수 있다. 이 수를 조절 항목 수로 해석하면 안 된다.
- 이 중 `measure-`로 시작하는 **20항목의 증가·감소 40개 전부**와 대표 변형 14개의 내용을 읽었다. 기존 24개와 이 54개는 경로가 겹치지 않는다. [MPFB의 체형 조정과 장착물 재적합](https://static.makehumancommunity.org/mpfb/docs/characters/modeling.html), [매크로 조합표](https://raw.githubusercontent.com/makehumancommunity/mpfb2/232321450cb8f1090efb30dd70465c6749dc94d6/src/mpfb/data/targets/macrodetails/macro.json)도 함께 확인했다.

### 치수 20쌍과 관절 영향

아래 분류는 해당 증가·감소 파일 모두에 해당한다. 판정 기준은 현재 53본 리그가 사용하는 관절 큐브의 중심 이동이다. 팔·다리의 길이가 바뀌면 더 멀리 있는 관절이 함께 이동하는 것이 정상일 수 있다.

| 영역 | 관절 중심 이동 확인 | 해당 중심 이동 없음 |
|---|---|---|
| 목 | 목 높이 | 목둘레 |
| 몸통 | 어깨 간격, 목뒤점~허리, 허리~엉덩이 | 가슴둘레, 앞가슴 간격, 밑가슴둘레, 허리둘레, 엉덩이둘레 |
| 팔·손 | 위팔 길이, 아래팔 길이 | 위팔둘레, 손목둘레 |
| 다리·발 | 허벅지 높이, 종아리 높이, 종아리둘레 | 허벅지둘레, 무릎둘레, 발목둘레 |
| 합계 | 9쌍, 18파일 | 11쌍, 22파일 |

종아리둘레처럼 이름만 보면 길이와 관계없어 보이는 자료도 중심이 움직였다. 반대로 관절점 이동이 없는 경우에도 피부의 두께·접힘과 옷의 간섭은 다시 살펴야 한다. `measure` 값은 센티미터 입력창과 같지 않다. 목표 치수는 대응점이나 단면에서 실제로 재고, 원하는 형상과의 차이를 확인해 조절 강도를 정한다.

### 적용할 때 특히 중요한 제약

1. **정점 번호가 일치하는 경계**는 원본 hm08과 편집용 본체다. GLB는 UV·재질 등의 경계에서 정점이 나뉠 수 있다. 원자료의 정점 번호로 GLB를 직접 수정하지 않는다. [Blender glTF 안내](https://docs.blender.org/manual/en/5.2/addons/scene_gltf2.html)와 [기존 정점 대응](../../../scripts/bases/sections.py#L23)을 참조한다.
2. **도우미를 제거하기 전의 정보**가 필요하다. [변환 코드](../../../scripts/bases/convert.py#L59)는 관절 중심을 원본에서 계산한 뒤 본체만 남긴다. 원래 19,158점에 대한 자료를 13,380점에서 잘라 쓰면 관절·눈·입 위치 변경을 놓친다. 체형 변형은 원본 대응을 보존한 작업 공간에서 계산하고, 이미 교정한 관절 중심과 가중치를 확인한다.
3. **같은 형태의 입력이 아니다.** [현재 refit](../../../scripts/bases/fit.py#L40)은 정점과 각 표정, 본의 머리·끝·방향점에도 같은 공간 변환을 호출한다. 정점 번호에만 대응하는 변위 배열을 여기에 그대로 더할 수 없다. 인덱스 기반 변형과 공간 위치 기반 변형을 구분한다.
4. **작은 혼입도 선별한다.** 고정 버전의 `chin/chin-width-decr`도 머리·목 가중치가 없는 점 1개에 약 0.30 mm의 이동량이 있었다. 단독 부위 변형은 이름을 믿기보다 의도한 범위와 경계에서 확인한다. 허용 수치는 모델 크기와 목적에 맞춘다.

## 3. 공정에 활용할 예제와 기술

### 형태와 변형

| 원출처 | 쓸 만한 부분 | 적용 범위·한계 |
|---|---|---|
| [Blender Shape Keys](https://docs.blender.org/manual/en/5.2/animation/shape_keys/introduction.html) · [MakeHuman 변형의 원리](https://static.makehumancommunity.org/mpfb/docs/assets/concept_targets.html) | 같은 순서의 정점에 기본형과 표정의 위치를 저장 | 일반형에 우선 사용한다. 눈이 커지면 예전 눈 감기 이동량만으로 닫히지 않을 수 있다. |
| [Blender Mesh Deform](https://docs.blender.org/manual/en/5.2/modeling/modifiers/deform/mesh_deform.html) · [Laplacian Deform](https://docs.blender.org/manual/en/5.2/modeling/modifiers/deform/laplacian_deform.html) | 성긴 외곽 망으로 큰 비례를 바꾸거나, 고정점을 둔 채 주변을 변형 | 넓은 두개골·흉곽·골반에 적합한 비교 방법이다. 겹쳐 있는 눈과 입의 접촉은 별도 제약이 필요하다. |
| [Blender Surface Deform](https://docs.blender.org/manual/en/5.2/modeling/modifiers/deform/surface_deform.html) · [프로젝트의 부착 함수](../../../scripts/bases/fit.py) | 표면에 가까운 층이나 부속을 원래 몸의 변화에 맞춰 옮기는 방식 | 가까운 표면이 여럿인 겨드랑이·입술에서는 잘못된 면으로 붙을 수 있다. 정지 상태 위치 전달과 본 가중치 전달을 구별한다. |
| [libigl의 이중조화 변위와 머리 예제](https://libigl.github.io/tutorial/) · [Open3D ARAP](https://www.open3d.org/docs/0.10.0/tutorial/Advanced/mesh_deformation.html) | 소수의 제어점 사이로 변위를 부드럽게 퍼뜨리거나 주변의 원래 모양을 보존 | 얼굴의 급한 접힘과 관절 주변의 비틀림을 줄이는 비교 후보. 삼각 계산에서 생긴 대각선은 원본 사각망의 연결로 저장하지 않는다. |
| [SciPy PCHIP](https://docs.scipy.org/doc/scipy/reference/generated/scipy.interpolate.PchipInterpolator.html) · [RBFInterpolator](https://docs.scipy.org/doc/scipy/reference/generated/scipy.interpolate.RBFInterpolator.html) | 높이별 단면 보간과 흩어진 3차원 제어점 보간 | PCHIP은 단면 사이에서 급격한 넘침을 줄이지만 얼굴 전체의 부드러움을 보증하지 않는다. RBF는 범위 밖 변위와 메모리 비용에 주의한다. 외부 패키지를 필수화하지 않는다. |
| [Disney Research의 단계별 메시 스타일 변형](https://studios.disneyresearch.com/2024/07/28/controllable-neural-style-transfer-for-dynamic-meshes/) · [LeGO 논문](https://arxiv.org/abs/2403.15227) · [스타일 캐릭터 표정 전이 논문](https://fuxivirtualhuman.github.io/pdf/IEEEVR2023_BSGen.pdf#page=2) | 큰 모양부터 다듬는 방식, 원하는 위상 유지, 캐릭터별 표정 대응 | 연구 근거로 참고한다. 학습 모델이나 자동 얼굴 검출을 기본 납품 판정에 쓰지 않는다. |

### 스타일별 조명과 GLB 전달

- **애니메이션.** [Arc System Works 아카데미 2편](https://www.youtube.com/watch?v=k899WGcGtIY)은 사선 얼굴의 성립과 흔한 실패를 다룬다. [공식 강의 소개](https://www.arcsystemworks.jp/academy/)에서 3편은 눈과 윤곽, 4~5편은 법선 제어와 주의점에 해당한다. [GDC 2015 발표 안내](https://www.gdcvault.com/play/1022031/Guilty-Gear-Xrd-s-Art)와 [Autodesk의 볼 주변 면 정리 예제](https://area.autodesk.jp/column/tutorial/character_arpeggio/01_modeling/)도 넓은 면을 다듬는 데 참고할 만하다. 강의는 공식 소개와 설명, 발표 자료를 검토한 범위다.
- **법선 제어.** [Normal Edit](https://docs.blender.org/manual/en/5.2/modeling/modifiers/normals/normal_edit.html)는 기준점에서 방사형으로 퍼지는 방향을 원래 법선과 섞을 수 있다. [Data Transfer](https://docs.blender.org/manual/en/5.2/modeling/modifiers/modify/data_transfer.html)는 완만한 보조면의 방향을 가까운 면의 대응점에서 보간하는 후보이다. 머리 전체를 한 구처럼 처리하면 콧등·입술·눈꺼풀의 필요한 경계도 사라질 수 있으므로 영역별로 조절한다.
- **조명을 받는 반실사·실사.** [glTF의 기본색과 정점색](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.pdf#page=59)과 [반사 조절 확장](https://github.com/KhronosGroup/glTF/blob/main/extensions/2.0/Khronos/KHR_materials_specular/README.md)을 기준으로 본다. 정점색에 그린 그림자와 실제 조명의 중복, 피부와 눈동자의 광택 차이를 점검한다. 재질 하나를 모든 부품이 공유할 때 얼굴만 바꾸려면 적용 범위를 먼저 분리해야 한다.
- **조명과 무관한 색 표현.** [KHR_materials_unlit](https://github.com/KhronosGroup/glTF/blob/main/extensions/2.0/Khronos/KHR_materials_unlit/README.md)은 기본색·정점색·알파를 이용하는 대안이다. 얼굴 전체에 무조건 적용하지 않는다. 무조명에서 잘 보여도 실제 곡면이 좋아진 것은 아니다.
- **특정 엔진에 한정할 기법.** [VRM의 MToon](https://github.com/vrm-c/vrm-specification/blob/master/specification/VRMC_materials_mtoon-1.0/README.md), [광원 방향별 얼굴 그림자 지도](https://erichu33.github.io/ASPDocs/en/articles/face-shadow-map-creation-and-baking-workflow.html), [카메라에 맞춰 얼굴을 보정하는 제작 사례](https://cgworld.jp/feature/202002-atsuc2019-03-2.html)는 지원 셰이더나 제어 코드가 필요하다. 범용 GLB의 기본 요건에서는 제외한다. 시점별 보정으로 중립 형상의 문제를 숨기지 않는다.
- **표정 법선 주의.** [Blender 5.2 내보내기](https://docs.blender.org/manual/en/5.2/addons/scene_gltf2.html)와 설치본 5.2.1의 glTF 내보내기 모듈을 함께 확인했다. `io_scene_gltf2/blender/exp/primitive_extract.py`의 `__get_normals`에서 표정 법선 경로는 키별 `normals_split_get()`을, 일반 경로는 `corner_normals`를 읽는다. [현재 내보내기](../../../scripts/blender/worker.py#L534)는 수정자 일괄 적용을 끄고 기본 법선과 표정 출력을 켠다. 사용자 지정 법선이 반드시 사라지거나 반드시 보존된다고 단정할 수 없다. [glTF 모프 규격](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.pdf#page=44)에 맞춰 기본·표정 법선과 실제 화면을 모두 대조해야 한다.

### 대체 소체와 전신 라이브러리

| 후보와 원출처 | 이점 | 결정 |
|---|---|---|
| [Blender Human Base Meshes v1.4.1](https://www.blender.org/download/demo-files/) · [공식 자료 보관소](https://download.blender.org/demo/asset-bundles/human-base-meshes/) · [구성 설명](https://developer.blender.org/docs/release_notes/3.6/asset_bundles/) | CC0 소체 모음. 스타일형·실사형의 면 배치와 곡면 비교, 사각망·UV·세부 조형 참고 | **독립 비교 원형 1순위**. 현재 MPFB의 정점 번호나 표정·리그가 호환된다고 가정하지 않는다. 다른 Blender 데모 파일은 각각 조건이 다르다. |
| [CharMorph](https://github.com/Upliner/CharMorph) · [Vitruvian 원본 설정](https://github.com/Upliner/CharMorph-Vitruvian/blob/main/config.yaml) | Vitruvian 설정은 CC0. 다른 위상에 대한 변형과 부속 적합 방식 참고 | 대체 후보. 캐릭터별 권리가 다르며 다른 위상은 별도 검증한다. |
| [Quaternius Universal Base Characters](https://quaternius.com/packs/universalbasecharacters) | CC0 계열 게임용 체형 예제. 일반형·영웅형 등 비교 가능 | 현 프로젝트에 동봉된 영웅형 2종은 표정 키가 없어 전신 비례·가동 참고에 적합하다. |
| [NAVER Anny](https://github.com/naver/anny) · [형상 조절](https://naver.github.io/anny/build/shape_parameterization.html) · [위상과 리그 선택](https://naver.github.io/anny/build/alternative_models.html) | MakeHuman 자료에서 출발해 공통 형태와 국소 조절, 자세를 분리한다. 코드 Apache-2.0, MPFB·Faceunits 자료 CC0 | **전신 설계 참고 1순위**. 기본 메시와 리그가 현 프로젝트와 다르고 PyTorch가 필요하다. 별도 비상업 조건이 있는 위상은 제외한다. |
| [NVIDIA SOMA-X](https://huggingface.co/nvidia/SOMA-X) · [모델별 설치 조건](https://nvlabs.github.io/SOMA-X/latest/installation.html) · [GarmentMeasurements](https://github.com/mbotsch/GarmentMeasurements) | 체형과 자세 분리, 기준 망으로의 대응, 의복 치수 계산 사례 | 중장기 참고. SOMA-X의 Apache-2.0과 외부 모델별 권리, 측정 구현의 GPL-3.0을 구분한다. 직접 도입은 보류한다. |
| [FLAME 2023 Open](https://flame.is.tue.mpg.de/) | 머리 형태·턱·목·안구·표정의 분리와 보정 방식 | 실사 참고. Open 판은 CC BY 4.0이며 이전 판에는 다른 조건이 있다. CC0 공용 목록으로 자동 편입하지 않는다. |
| [MB-Lab의 스타일별 틀](https://github.com/animate1978/MB-Lab/blob/master/data/characters_config.json) · [SMPL 계열 모델 약관 예](https://github.com/Meshcapade/SMPL_blender_addon/blob/main/models_license.md) | 애니메이션 전용 위상 또는 전신 형태와 자세의 분리 사례 | 열람 참고. 배포본·모델·파생 파일별 조건이 달라 현재 공용 소체로 선정하지 않았다. |

공용 후보의 권리 기준은 [프로젝트 기준 메시 규칙](../../BASES.md)과 [해당 버전 MPFB의 자산·코드 구분](https://raw.githubusercontent.com/makehumancommunity/mpfb2/232321450cb8f1090efb30dd70465c6749dc94d6/LICENSE.md)이다. MPFB 수치 자료와 실행 코드를 구별한다. 조사표에는 파일명·출처 표기·통계·해시·링크를 담았다. 원자료, 예제 형상, 외부 프로그램 코드는 포함하지 않았다.

## 4. 실제 GLB를 어디까지 확인했나

기존에 문제를 진단한 두 인계 사례에서 조립 차수의 `exchange/asset.glb`와 인계 GLB를 읽었다. 각 쌍의 SHA-256이 일치했다. 조립의 `angle_*.png` 24장, 교환 폴더의 `glb_front.png`·`glb_side.png`·`glb_back.png` 3장, 등록된 소체·착장 원화의 표시 목록과 자세 기록을 대조했다.

| 확인 항목 | 사례 A | 사례 B |
|---|---:|---:|
| GLB 해시 앞 12자리 | `e5392842f827` | `a8d75d582e13` |
| 기본 소체 / 착장 원화 대조에 보인 부품 수 | 16 / 146 | 12 / 54 |
| GLB 본체의 기본 법선과 모프 법선 | 기본 있음, 6개 중 6개 | 기본 있음, 9개 중 9개 |
| 정면 두상 Dice | 99.24% | 99.16% |
| 이전 진단의 볼 중간 돌출량 | 8.35 mm | 0.20 mm |

이전 진단은 양쪽 홍채 가로 위치의 80~120% 범위에서 각 51개 세로선을 조사했다. 입에서 눈까지 높이의 10%와 70%를 연결한 선에 대해 40% 지점의 전후 깊이 차를 구한 중앙값이다. 그 단면에 형상 차이가 있다는 뜻이다. 두 캐릭터는 다른 원화를 사용하므로 이 값 자체를 합격 기준이나 개선율로 쓰지 않는다.

기본 대조는 [Workbench의 정점색 또는 재질색](../../../scripts/blender/worker.py#L54)과 [별도 스튜디오 관찰](../../../scripts/blender/worker.py#L325)을 사용한다. [기존 최초 검토 화면](../../../scripts/validation/inspection.py#L62)은 회전, 교환, 관절과 의상 검사 사진을 모은다. 조립 장면의 45° 사진과 GLB의 관절·의복 국소 사진은 이미 존재한다. 이들은 각도가 고정된 동일 GLB의 소체·착장 두 상태 전체 대조와 목적이 다르다.

### 실제 검수에 쓸 비교 기준

| 경로 | 비교할 것 | 보증하지 않는 것 |
|---|---|---|
| [Khronos glTF Validator](https://github.com/KhronosGroup/glTF-Validator) | 파일 구조, 접근자, 데이터 범위, 지원 확장 오류 | 얼굴 인상, 옷의 가림, 조명 품질 |
| [Khronos glTF Sample Viewer](https://github.com/KhronosGroup/glTF-Sample-Viewer) | 로컬 구동 기준 렌더러에서 재질, 조명·톤 매핑, 애니메이션과 표정 값 확인 | 사용자가 만든 뷰어와 완전히 같은 표현 또는 자동 독립 감사 |
| [UnlitTest](https://github.com/KhronosGroup/glTF-Sample-Assets/blob/main/Models/UnlitTest/README.md) · [MorphStressTest](https://github.com/KhronosGroup/glTF-Sample-Assets/blob/main/Models/MorphStressTest/README.md) | 무조명 재질 처리, 위치·법선 모프를 다수 사용한 경우의 한계 확인 | 캐릭터가 정확히 조형됐다는 결론 |
| 실제 사용 뷰어 | 같은 파일 해시와 중립 포즈에서 투영, 조명, 정점색, 저장 법선, 뒷면 표시 정책을 맞춰 대조 | 뷰어 코드와 설정을 직접 확인하기 전의 결함 단정 |

기준 렌더러가 부품별 표시와 카메라를 고정할 수 있는지도 실제 적용 단계에서 확인한다. 개별 표시가 어려워도 GLB를 부품별로 다시 만들어 결과를 대신하지 않는다. 사용자 자료는 외부 데모 사이트에 올리지 않는다.

## 5. 조사표의 재확인 방법과 한계

1. [원자료 명세](../../../bases/sources.json)의 MPFB 커밋 `232321450cb8f1090efb30dd70465c6749dc94d6`을 기준으로 삼았다. 로컬 원본 OBJ, 게임 리그·가중치의 해시를 확인했다. [사각면 검사](../../../scripts/bases/sections.py#L14)로 계산한 본체 연결 해시는 `2ed8e59ff91b3382f114a8a2a380b66a9ced585d606f7b13e3f1e69b792bdc1b`다. [일반 남성](../../../bases/human_male/probe.json)·[일반 여성](../../../bases/human_female/probe.json)·[어린이](../../../bases/human_child/probe.json)의 기록과 일치했고 [등록 파일](../../../bases/registry.json)의 해당 소체 파일 해시도 일치했다.
2. [조사표](targets.csv)는 고정 버전 54개와 공개 팩 7종에 포함된 99개, 합계 153개다. 압축 자료를 메모리에서 풀어 숫자와 메타데이터만 읽었다. 각 행의 배포 주소에서 압축본 해시를 먼저 확인한다. MPFB는 개별 gzip, 공개 팩은 ZIP 단위다. 압축 해제한 해당 `.target`의 바이트 해시는 ‘변형 원문 SHA256’ 열이다. 같은 팩이면 압축본 해시가 반복된다.
3. 주석과 빈 행을 제외하고 각 행의 정점 번호와 3축 이동량이 유한한지, 번호가 정수이고 중복 없이 0~19,157에 들어오는지 확인했다. 전체 행 수와 이동량이 0이 아닌 정점 수는 다를 수 있다. 본체는 0~13,379다. ‘관절 위치용 점’은 원본 `joint-*` 그룹, ‘눈 및 구강 보조점’은 눈·속눈썹·치아·혀 도우미다. 그 밖의 도움점은 두 열에 포함되지 않는다.
4. 본체는 원본 리그의 가장 큰 가중치로 머리·목·기타를 분류했다. ‘머리와 목 가중치 없음’은 기타 중 두 가중치가 모두 0인 부분집합이다. 이 분류는 의도한 얼굴 영역을 선정하기 위한 선별 표본이다. 실제로 겹침이나 노출이 있는지는 화면과 동작으로 판정한다.
5. 원본 축을 변환하는 프로젝트 규칙에 따라 이동 벡터 길이에 100을 곱해 mm로 환산했다. P95는 변위가 있는 본체 정점의 95백분위다. 최대와 P95는 각 파일의 원자료에 대한 값이다. 매크로 조합 가중치, 키 강도, 최종 작품의 축척을 반영한 변형 결과가 아니다.
6. 53본의 시작·끝 106개 중 105개가 중복을 포함해 원본 큐브 69개를 참조한다. 각 큐브에서 정의되지 않은 이동량을 0으로 놓고 평균 이동 벡터 길이가 0.00001 mm를 넘는 큐브 수를 셌다. 나머지 한 끝점은 두 정점의 평균으로 정해져 이 열에서 제외했다. 이동한 관절용 정점 수, 큐브 수, 실제 본 수는 서로 다르다. 공개 팩에는 이 추가 열을 계산하지 않아 ‘미산출’로 표시했다.
7. [공식 자산 이용 안내](https://static.makehumancommunity.org/mpfb/faq/build_other_chargen.html)와 팩별 등록 정보를 대조했다. 전체 저장소의 자산이 모두 같은 조건이라는 뜻은 아니다. Blender 소체 모음·외부 연구 모델·엔진 셰이더는 제공자가 밝힌 내용과 공개 예제를 검토했으며 설치·실행·조립 시험은 하지 않았다.

**남은 확인 사항**은 실제 적용한 세 스타일의 품질, 남녀·어린이별 변형 적합성, 교정된 본과 눈·입 부속의 동작, 사용자 뷰어에서의 법선 처리, 새 16컷의 독립 외관 판정이다. 이 자료는 그 검증에 사용할 후보와 방법을 결정한 기록이다.

**자료 접근 범위**도 구분한다. Blender 데모 소개와 ISO 개요는 공개 검색 자료를 확인했으나 로컬 자동 요청에는 접근 제한이 있었다. Blender의 공식 다운로드 목록과 개발 문서, Size Korea의 측정항목 페이지는 별도로 열어 확인했다. ISO 유료 본문이나 외부 소체의 전체 배포물을 검증한 것은 아니다.
