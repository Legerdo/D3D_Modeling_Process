# D3D Modeling Process

**한국어** · [English](README.en.md)

**D3D Modeling Process는 Codex에 레퍼런스 이미지 두 장을 주면 AI가 Blender로 3D 모델을 만들어 주는 프로그램이다.** Codex는 부품별로 모델을 만들고 조립한 뒤, 원화와 같은 각도에서 렌더링해 형태를 비교한다. 의상에 가려진 부분과 관절의 움직임도 확인하고 결과를 기록한다.

## 도구를 먼저 찾고 복구하기

저장소에는 제작 공정과 공용 소체, [재사용 도구](tools/README.md), [참조 자료와 출처](references/README.md), 시험이 들어 있다. 새 작업 전에 `python -B -m tools list 검색어`로 같은 문제를 해결한 도구를 찾는다. 첫 클론은 필요한 [외부 프로그램](references/dependencies.md)을 설치한 뒤 프로젝트 루트에서 준비한다.

```powershell
python -B -m tools check --require-git
python -B -m tools restore
python -B pipeline.py doctor
```

## 1.5 · 모델별 결과와 입체 후보

완성본은 **`models/<대상명>/Start.html`**에서 연다. 같은 폴더에 최신 `.blend`와 `.glb`가 한 벌씩 있다. 작품별 원화와 작업 번호별 기록은 별도 보관함 `projects/<대상명>/`에 모인다.

새 사람형은 얼굴 초안을 네 가지 형태로 돌려 보고 하나를 골라 다듬는다. 사용자가 손가락이나 장식 등 다른 부위의 찌그러짐을 지적하거나 형태가 계속 무너지면 그 부위에도 같은 절차를 적용한다. 외곽이 맞아도 돌렸을 때 인상이 달라지는지, 손가락 뿌리와 장식의 고정점이 유지되는지 본다. 네 안을 모두 보류하거나 이전 안으로 바꿀 수도 있다. 별도 AI 서비스나 추가 원화는 필요 없다.

[조형 예제](docs/CANDIDATES.md) · [저장과 인계](docs/10-delivery.md) · [검증 범위](validation/candidates.md) · [실행 안내](BUILD_GUIDE.md)

## 준비할 항목

공정 1.4의 [실제 GLB 검수](docs/APPEARANCE.md)는 소체와 착장을 45° 간격으로 돌리고 얼굴·목, 표정과 재질을 확대해 본다. 새 조립과 인계본 진단은 Node.js·npm과 WebGL 2를 지원하는 Chrome 또는 Edge 계열 브라우저를 사용한다. Codex가 첫 준비 때 `python -B pipeline.py render-setup`과 `doctor`로 로컬 환경을 확인한다. [설치 방법](BUILD_GUIDE.md) · [검증한 범위](validation/appearance.md)

1. **이미지를 생성할 수 있는 AI** — 레퍼런스를 새로 그릴 때는 [Google Flow](https://labs.google/fx/tools/flow)에서 [나노바나나 3](https://blog.google/innovation-and-ai/models-and-research/google-labs/google-flow-nano-banana-3/)를 사용하는 것을 추천한다. 준비된 사진이나 도면이 있다면 그대로 사용할 수 있다.
2. **[Blender 5.x](https://www.blender.org/download/)** — 최신 5.x 버전을 사용해도 된다. 이 프로젝트에서 검증한 버전은 **5.2.1 LTS**다. 다른 버전에서는 아래 환경 확인 명령을 먼저 실행한다.
3. **[Codex](https://developers.openai.com/codex/)** — 정밀 조형과 렌더링 검수를 반복하면 **ChatGPT Plus의 사용 한도가 부족할 수 있다**. 실제 소모량은 모델과 작업 규모에 따라 달라진다. [Codex 사용 한도 안내](https://help.openai.com/en/articles/11369540-using-codex-with-your-chatgpt-plan)를 참고한다.
4. **Codex용 [MCP for Blender](https://pypi.org/project/blender-mcp/1.9.1/)** — 현재 Codex 설정과 같은 `blender-mcp==1.9.1` 패키지를 Codex에 `blender`라는 이름으로 등록하는 것을 추천한다. 실행 중인 Blender와 직접 연결할 때 사용한다. 기본 제작 공정은 별도의 백그라운드 Blender에서 실행되므로 MCP 연결 없이도 동작한다.

### Blender MCP 설정

새 환경에서는 [uv](https://docs.astral.sh/uv/getting-started/installation/)와 [Codex CLI](https://developers.openai.com/codex/cli/)를 준비한 뒤 아래 명령을 실행한다. 서버와 Blender 애드온에 같은 패키지 버전을 사용한다. 이미 설정했다면 먼저 `codex mcp get blender`로 등록 내용을 확인한다.

```sh
codex mcp add blender -- uvx --from blender-mcp==1.9.1 blender-mcp
uvx --from blender-mcp==1.9.1 blender-mcp install-addon
```

Blender의 **편집 → 환경 설정 → 애드온**에서 **MCP for Blender**를 활성화한다. 3D 뷰포트에서 `N`을 눌러 사이드바의 **MCP for Blender** 탭을 연다. 연결되지 않았다면 **Connect to MCP server**를 누른다. [Codex MCP 설정 안내](https://developers.openai.com/codex/mcp/)도 참고할 수 있다.

## 사용하는 방법

1. **레퍼런스 이미지 두 장을 만든다.** [프롬프트 가이드](refrence_picture_source_prompt_guild.md)에서 한글 또는 영문 프롬프트를 복사하고 대괄호 안에 장르, 작품명, 캐릭터 이름을 입력한다. 이미지 생성 AI로 아래 예시처럼 두 장을 따로 만든다.

   **그림 1 · 컬러 전개도** — 옷과 장식을 갖춘 전신과 머리카락을 제거한 두상을 정면·측면·후면·상면에서 보여 준다.

   [![안경과 교복을 착용한 캐릭터의 전신 4면과 확대 두상 4면](docs/examples/Anime_character.jpg)](docs/examples/Anime_character.jpg)

   **그림 2 · 회색 관절 인형도** — 같은 자세와 비율로 옷에 가려진 몸체와 관절 위치를 보여 준다. 두 그림에서 키와 어깨·골반·무릎의 높이가 맞는지 확인한다.

   [![같은 캐릭터의 신체 비율과 관절 위치를 보여 주는 회색 인형 4면도](docs/examples/Anime_character_doll.jpg)](docs/examples/Anime_character_doll.jpg)

2. **빈 폴더를 만들고 저장소를 복제한다.** 그 폴더에서 터미널을 열고 다음 명령을 실행한다. 마지막 점(`.`)은 현재 폴더에 바로 복제한다는 뜻이다.

   ```sh
   git clone https://github.com/Yupkidangju/D3D_Modeling_Process.git .
   ```

3. **Codex에서 방금 복제한 폴더를 프로젝트로 연다.** `AGENTS.md`와 `pipeline.py`가 바로 보이는 폴더를 선택한다.

4. **프로젝트에서 새 세션을 열고** 1단계에서 만든 컬러 전개도와 회색 관절 인형도를 함께 첨부한다.

5. **만들고 싶은 대상을 말한다.** `XXX`를 캐릭터 이름으로 바꾸면 된다.

   > XXX를 모델로 만들어주세요.

6. **완성된 모델을 확인한다.** `models/<대상명>/Start.html`에서 미리보기와 원화 비교 화면을 연다. 3D 뷰어나 ZIP이 별도로 제작된 경우 같은 화면에서 연결된다. 부족한 부분은 같은 세션에서 자유롭게 수정 요청한다.

7. **수정 요청도 짧게 하면 된다.** 문제가 보이는 부위와 느낌만 알려 줘도 된다.

   > 얼굴이 어색하고 두상이 이상하다. 재점검해 주세요.

8. **추천 설정** — 모델 제작과 반복 검수에는 **Astra 6.3**과 **Persistent** 모드를 함께 사용하는 것을 추천한다.

원본 프로젝트나 이전 대화, 별도 스킬, 완성 모델은 필요 없다. 한 장으로도 시작할 수 있으며, 확인하지 못한 방향은 결과에 따로 기록한다. 여러 자료의 용도가 다르다면 아래처럼 덧붙이면 된다.

> 두상과 의상은 컬러 전개도, 몸체는 회색 인형도를 참고해 주세요. 의상과 장식은 따로 편집할 수 있고, 관절이 움직여야 합니다. 조립 후 각 면을 원화와 대조해 주세요.

### 프로젝트 환경 확인

별도로 **Python 3.11 이상**을 준비한다. 2단계에서 복제한 폴더에서 다음 명령으로 Python, 이미지 처리 패키지와 Blender를 확인한다.

```sh
python pipeline.py doctor
```

이미지 처리 패키지가 빠져 있다면 `python pipeline.py setup`을 실행한 뒤 다시 확인한다. [설치와 실행](BUILD_GUIDE.md)에 자세한 절차가 있다.

[Codex 시작 지침](AGENTS.md)에서 작업을 시작한다. [요구 사항](spec.md) · [전체 공정](docs/README.md) · [설치와 실행](BUILD_GUIDE.md) · [복사 검증 결과](validation/README.md)

## 인체 기준 메시

캐릭터를 만들 때 Codex가 원화의 비율과 필요한 동작을 보고 아래 소체 중 하나를 고른다. **일반 남성·여성·어린이**는 같은 사각면 구조에 눈꺼풀과 입을 움직이는 표정 키 4개가 있다. **슈퍼히어로형 남녀**는 삼각형 수가 적고 표정 키가 없다. 체형을 지정하려면 “어린이용 소체를 기준으로 얼굴과 팔다리 비율을 원화에 맞춰 주세요”처럼 요청하면 된다.

[![일반 남성·여성·어린이, 슈퍼히어로형 남성·여성의 와이어프레임](bases/gallery.jpg)](bases/README.md)

[소체별 BLEND·GLB와 관절 확대도](bases/README.md) · [선정과 변형 방법](docs/BASES.md) · [동작 시험과 한계](validation/bases.md)

소체는 무료로 사용·수정·재배포할 수 있는 [CC0 원자료](bases/README.md#sources)로 만들었다. 저장소에 동봉해 별도 애드온이나 다운로드 없이 사용할 수 있다. 원화에 맞춰 조형한 뒤에는 표정·관절·의상 동작을 다시 검사한다. 동물이나 기계처럼 구조가 다르면 대상에 맞는 자료를 조사해 작업에 기록한다.

## 모델을 만드는 과정

| 단계 | 결과 |
|---|---|
| 조사와 분해 | [자료의 역할과 배율 대조](docs/QUALITY.md), 부위별 근거·우선순위와 결합 방식 |
| 빈 장면 등록 | 원본 픽셀에서 분리한 시점, 기준점, 자세·표시와 카메라 잠금 |
| 조형 후보 | 기본 얼굴 또는 형태가 어려운 부위의 네 가지 안, 중간각 관찰과 선발 근거 |
| 제작 | 대상마다 직접 만든 부품과 조립 코드, 단계별 편집본 |
| 이중 검수 | 실루엣·기준점과 개별 폭·높이·거리, 단독 및 장착 상태 확대, 중첩·사선과 회전 |
| 가동과 의복 | 전체 뼈의 각도·구간 부피, 숨겨진 옷감, 부착물과 노출, 저장본과 GLB 검사 |
| 최종 외관 감사 | [점수 없이 관찰](docs/09-1-audit.md)한 뒤 수치와 대조. 단독 재검토는 부분 검증으로 표시 |
| 인계 | 편집용 BLEND, 교환용 GLB, 대표 이미지와 비교 화면, 검증 기록과 재현 방법 |

사람형은 두상, 본체, 모발·귀, 복식, 조립의 순서로 진행한다. 동물과 사물은 형태와 기능에 맞춰 단계를 정한다. 의상은 가려진 곳도 이어 만들고, 확인할 수 있는 트임만 예외로 기록한다. [옷감 복원](docs/06-layers.md)과 [회전·부피 검사](docs/09-motion.md)를 참조한다.

승인할 때는 대표 정면의 전경 IoU와 각 시점의 Dice가 각각 95% 이상이어야 한다. 눈·턱과 관절 등의 위치, 잘못된 색, 가림, 손상된 볼륨과 빈 공간은 따로 본다. **95%는 그 방향에서 잰 외곽의 기준이다.** 서로 다른 자료가 완전히 일치하지 않는 경우와 미확인 범위는 모델의 작업지에 남긴다.

### 무엇을 따로 확인하나요?

- 같은 그림 안의 확대도도 전체도와 배율을 대조한다. 구조용 구체·격자·축 표시는 완성 외형에 필요한 경우에만 남긴다.
- 얼굴은 눈 간격과 볼·턱의 여러 폭, 사물은 렌즈나 조작부, 장비는 축과 결합부처럼 대상을 구별하는 부분을 따로 측정한다. 조립 후에는 가려진 면과 겉에서 보이는 인상을 다시 확인한다.
- 피부나 호스가 굽을 때 생기는 홈과 틈, 띠나 슬리브의 막힌 끝과 움직일 때의 교차를 검사한다. 전체 점수가 높아도 한 부위가 기준을 벗어나면 보류한다.

## 리깅 비교와 의상 물리

새 리그는 손발·관절의 모서리 늘어남, 눌림, 주변 면적, 한쪽만 움직일 때 반대편이 따라오는 현상을 BLEND와 GLB에서 따로 검사한다. 최초 외관 검토 후 조립 차수의 `checks/deformation/index.html`에서 위치를 돌려 보며 확인할 수 있다. 원래 단면·부피 검사는 계속 적용한다.

- [국소 변형과 전후 비교](docs/DEFORMATION.md) · `python pipeline.py strain 새작업폴더명 --compare 이전작업폴더명`으로 인계본을 바꾸지 않고 비교한다.
- [선택형 NeDO Cloth](docs/CLOTH.md) · 천의 움직임이 필요할 때만 로컬 CPU 또는 WebGPU로 대리면을 계산한다. 기존 모델 생성과 관절 검사에는 설치할 필요가 없다.
- [교정 전후 시험과 확인 범위](validation/deformation.md)

## 사용 환경과 결과 위치

[설치 안내](BUILD_GUIDE.md)에서 검사 도구가 필요한 이미지 패키지와 선택 영상 도구를 확인할 수 있다. 별도의 실행 프로그램이나 내장 3D 생성 모델은 없다. 문서가 제작의 기준이고 `pipeline.py`와 보조 모듈은 작업지 작성, 측정, 조립 실행과 확인을 담당한다. Codex가 자료마다 실제 조형과 판단을 수행한다.

| 위치 | 사용 방법 |
|---|---|
| `models/<대상명>/Start.html` | 대표 화면과 검토 자료를 여는 첫 페이지 |
| `models/<대상명>/<대상명>.blend`, `.glb` | 최신 인계본의 편집용·교환용 사본 |
| `models/<대상명>/Preview/` | 완성된 비교표, 대표 화면, 선택한 영상과 기존 열람 자료 |
| `projects/<대상명>/<작업ID>/` | 원화와 조형 소스, 후보, 검사 근거, 승인 원본과 이전 작업 |

수정 작업은 같은 대상명으로 시작한다. 새 인계가 완료되기 전까지 기존 완성본은 유지된다. 맨 위 파일을 직접 편집했다면 따로 보관해야 다음 결과로 교체할 수 있다. 개인 작업은 Git에 넣지 않는다. 결과만 전달할 때는 해당 모델 폴더 전체, 작업을 이어갈 때는 같은 이름의 `projects` 보관함도 함께 백업한다. 공정만 옮길 때는 [복사 범위](BUILD_GUIDE.md)를 따른다.

**다음 배포 방침**은 [검토 홈과 오프라인 3D 뷰어를 ZIP에 함께 제공](docs/10-delivery.md#다음-배포-방침)하는 것이다. 이번 버전의 자동화 범위는 모델별 정리와 기존 자료 연결까지다.
