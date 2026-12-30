# 준비와 실행

가동 사람형은 [공통 인계 절차](docs/ACTIVE_DELIVERY.md)에 따라 저장 기능을 먼저 정한다. 기본 `--kind character`는 일반 소체와 분리 두상 모두 7종의 저장 동작을 요구한다. 시범이나 연구만 의뢰받은 경우에는 처음부터 해당 인계 범위와 사유를 등록한다.

[카메라와 조형](docs/CAMERA.md) · `python -B -m tools camera-check 작업ID --details`로 등록 구도의 투영 방식, 배율, 높이, 작업 탭과 실제 외관 촬영 결과를 확인한다.

현재 **1.7**은 [공통 두상과 곡면 선발](docs/SCULPT.md)을 적용한다. 기존 전개도와 설치 의존성을 유지한다. `python -B pipeline.py --version`과 `python -B -m tools list sculpt`로 버전과 도구를 확인한다. [1.7 기술 시편과 검증](validation/sculpt.md)에 재현 순서와 한계를 기록한다.

[가동 안구](docs/EYES.md)를 쓰는 신규 사람형은 `plan.gaze`와 관절·표정 표를 함께 작성한다. 추가 설치 없이 `python -B -m tools list gaze`, `python -B tests/gaze_smoke.py`로 도구와 무자산 시험을 확인한다. 조립 GLB 진단은 [검증 기록](validation/gaze.md)을 참조한다.

1.6은 기존 의존성을 사용한다. [원본 구분과 작업 예](docs/FORM.md)에서 `--input-kind`, `form.body`와 입술·접촉·보호 구역을 먼저 확인한다. 생성 그림은 `illustration`, 검증된 도면은 `measured`다. 두 장의 역할이 다르면 `init`에서 파일 뒤에 `--input-kind illustration --input-kind measured`를 순서대로 지정한다. 사람형은 생략 시 전부 참고로 시작한다.

## 전신 인물의 최종 검토

[가동 등록과 시험](docs/MOVEMENT.md)에 따라 선발 전에 소체의 지지 본과 관절·동작 표를 정한다. 착장 승인 뒤 `python -B -m tools movement-check 작업ID`로 실제 파일을 미리 점검한다. 정식 조립과 외관 검토는 별도다.

인계와 검증을 마치면 `python -B -m tools movement 작업ID`, `python -B -m tools film 작업ID`, `python -B pipeline.py collect 작업ID`, `python -B pipeline.py verify 모델명` 순으로 진행한다. 영상에는 로컬 FFmpeg와 ffprobe가 필요하다. `python -B -m tools lineup`으로 검증된 모델을 같은 자세에서 비교할 수 있다. [최종 산출물과 정리](docs/10-delivery.md)

## 복사 범위

로컬에 고정한 원본 패키지가 있으면 `python -B tests/clean_recovery.py --offline`으로 독립 복구를 시험한다. 현재 Git 인덱스의 파일과 대장에 등록한 신규 공용 파일을 임시 시험 사본에서만 체크아웃한다. 온라인 복구 시험은 `--offline`을 생략한다. [1.6 시험 순서](validation/form.md)에 합성 시편과 작업별 검증을 분리했다.

공정 사용법과 시험 결과는 [외관 검수 안내](docs/APPEARANCE.md), [구현 로드맵](audit_roadmap.md), [기술 검증 기록](validation/appearance.md)에서 확인한다. `output/`의 PDF와 HTML은 별도로 보관하는 로컬 열람 자료다. 공정 설치와 검증에는 필요하지 않다.

공정은 원격 저장소 전체를 클론한다. 직접 복사할 때도 `tools/`, `references/`, `scripts/`, `standards/`, `docs/`, `bases/`, `templates/`, `tests/`, `validation/`, 루트 파일과 Git 줄바꿈 설정을 유지한다. 설치본과 개인 자료는 포함하지 않는다. 모델 자체를 보관할 때에는 `models/<대상명>/`의 결과와 `projects/<대상명>/`의 제작 자료를 함께 백업한다.

### 첫 클론에서 일괄 복구

```powershell
python -B -m tools check --require-git
python -B -m tools restore
python -B -m tools doctor
python -B pipeline.py doctor
```

공용 소스와 [참조 대장](references/README.md)을 먼저 검사한다. 외부 프로그램과 오프라인 준비, 선택형 가속은 [복구 안내](references/dependencies.md)를 따른다. 아래는 기능별로 설치할 때의 명령이다.

## 도구 확인

새 작업의 최종 조립과 인계본 진단에는 [실제 GLB 검수](docs/APPEARANCE.md)가 포함된다. 일반 환경의 `ready`와 별도로 `appearance.ready`를 확인한다. 로컬 Node.js와 npm, WebGL 2가 되는 Chrome·Edge 등 Chromium 계열 브라우저를 사용한다. 확인한 조합은 Windows, Node.js 24.22.1, Chrome 159.0.8154.113, ANGLE D3D11이다. 고정한 모듈·렌더러 자료는 [프로젝트용 목록](scripts/appearance/package-lock.json)에 있다. 특정 브라우저 버전을 전역으로 강제하지 않는다.

- 일반 Python 3.11 이상을 사용한다. 시험 환경은 Windows, Python 3.14와 Blender 5.2.1이다. 일반 Python에서 bpy를 설치할 필요가 없다. Blender는 자체 Python과 NumPy를 사용한다.
- 이미지 작업은 [고정 버전 목록](requirements.txt)을 따른다. 현재 Python에서 사용할 수 없으면 아래 setup으로 프로젝트 안에 설치한다. 네트워크가 없는 곳은 대상 Python과 운영체제에 맞는 두 패키지의 wheel을 준비한다.
- 실제 조립과 촬영에는 Blender가 필요하다. `D3D_BLENDER`, PATH, 운영체제별 기본 위치 순으로 실행 파일을 찾는다. 다른 버전은 먼저 도구와 작은 시험을 검증한다. 회전 MP4를 원하면 PATH에서 FFmpeg도 사용할 수 있어야 한다.
- 외부 형상 조사는 Codex의 검색과 보기 기능을 이용한다. 비공개 입력을 다른 서비스에 올리지 않는다. 네트워크나 자료 권한이 부족하면 확보한 근거와 미확인을 분리한다.

```powershell
python pipeline.py doctor
python pipeline.py setup
python -B pipeline.py render-setup
python pipeline.py doctor
```

환경에서 이미 정상적으로 불러오는 경우 setup을 생략할 수 있다. 오프라인 설치는 `python pipeline.py setup --wheels "wheel 폴더"`다. Blender 실행 파일을 자동으로 찾지 못하면 현재 세션에만 `$env:D3D_BLENDER = "Blender 실행 파일의 전체 경로"`를 지정한다. 다른 위치에서 명령을 호출할 때는 pipeline.py의 경로를 명시한다. 원본 이미지는 호출 위치를 기준으로 해석하고, 결과는 도구를 복사한 프로젝트에만 만든다.

### 외부 렌더러 준비와 재현

- 담당 Codex가 `appearance.ready`가 거짓이면 사유를 확인한다. 설치 시 프로젝트 안의 `runtime/appearance-engine/`에 잠금 목록과 일치하는 모듈을 npm ci로 설치한다. 설치 스크립트와 전역 설치는 사용하지 않는다. 조명용 표는 고정 해시를 대조하고 스튜디오 HDR은 코드로 생성한다. 이후 모델 검사에는 네트워크가 필요 없다.
- 오프라인으로 옮길 때는 설치된 쪽의 `runtime/appearance-engine/npm-cache/`와 `current.json`이 가리키는 설치 폴더의 `lut.png`를 한 준비 폴더에 담는다. `python -B pipeline.py render-setup --offline "준비 폴더"`로 그 안의 캐시를 복사해 설치한다. 다른 운영체제·Node.js·잠금 목록의 조합은 다시 점검한다.
- 자동 탐색이 되지 않으면 현재 세션의 `D3D_BROWSER`에 실행 파일 경로를 지정한다. `D3D_RENDER_BACKEND` 값은 `default`가 기본이며 `d3d11`, `vulkan`, `swiftshader`를 명시할 수 있다. 실제 장치와 일치해야 한다. 새 환경에서 작성한 자료와 과거 환경의 촬영 결과를 섞지 않는다. 손상된 로컬 설치는 `render-setup`으로 새 번호에 다시 준비한다.
- `verify`는 저장된 결과가 고정된 이후 바뀌었는지 확인한다. 브라우저를 다시 띄우지 않는다. 최초 관찰과 실사용 뷰어 대조는 [감사 절차](docs/09-1-audit.md)를 따른다.

## 실제 작업

기존 인계본은 `python -B pipeline.py inspect-glb 기존ID`, 같은 카메라로 전후를 보려면 `python -B pipeline.py inspect-glb 새ID --compare 기존ID`를 사용한다. 의상 없는 작업은 회전을 한 번만 촬영한다. 관절 변형 전후는 `python -B pipeline.py strain 새ID --compare 기존ID`로 대조한다. [전후 비교 기준](docs/DEFORMATION.md)을 참조한다.

선택한 원단만 물리 계산할 때는 [NeDO Cloth 안내](docs/CLOTH.md)를 따른다. CPU는 `python -B pipeline.py cloth-setup`, GPU 후보까지 설치하려면 `python -B pipeline.py cloth-setup --webgpu`를 실행한다. `python -B pipeline.py cloth-test --device webgpu`로 실제 장치에서 확인한다. 장치를 생략하면 CPU를 사용한다. 기본 `doctor`는 선택 솔버의 동작을 보증하지 않는다.

아래의 이름과 파일은 자리표시자다. 작업명은 문자·숫자·공백·밑줄·하이픈·마침표를 사용할 수 있다. `legacy_work`는 기존 자료 보관용이다. PNG, JPEG, WebP, BMP, TIFF의 단일 정지 이미지를 받는다. 동일한 파일을 여러 원본으로 중복 등록하지 않는다.

```powershell
$newJob = python -B pipeline.py init "대상명" "원화.jpg" "구조도.jpg" --kind character | ConvertFrom-Json
$job = $newJob.id
$newJob.job
$newJob.output
```

유형은 character, animal, prop, custom이다. 앞 두 유형은 기본적으로 리그를 만든다. `--rig` 또는 `--no-rig`로 초기 계획을 정한다. 첫 제작일을 정할 근거가 있으면 `--date YYYYMMDD`를 준다. 중복 작업에는 `_02`처럼 새 번호가 붙는다. 수정할 때에도 대상명은 유지한다. `$newJob.job`이 실제 작업 폴더이고 `$newJob.output`은 대상별 결과 폴더다. 작업 폴더는 `projects/<대상명>/<작업ID>/`에 생긴다. 모델별 보관함은 영구 원본이다. 캐시처럼 지우지 않는다.

일반 사람형인 경우 `init`에 `--style anime`, `--style semi_real`, `--style realistic` 중 하나를 줄 수 있다. 기본값은 `neutral`이다. `python -B pipeline.py shapes`의 체형 목록을 확인한다. `appearance.json`에서 표시 부품·접지·위험 구간과 복합 자세, 의도한 틈을 지정하고 [체형 적용 경로](docs/APPEARANCE.md)를 사용한다.

[소체 목록과 와이어프레임](bases/README.md)을 먼저 확인한다. 사람형에 맞는 후보가 있으면 아래처럼 사본을 하나 선택한다. 작업을 시작한 Codex가 원화에 따라 ID와 선정 이유를 정한다. 다른 유형과 후보가 없는 경우의 조사·기록, 선택한 메시의 실제 조형 방법은 [소체 사용법](docs/BASES.md)을 따른다.

```powershell
python pipeline.py bases --kind character
python pipeline.py base $job human_male --reason "일반 체형의 팔꿈치·손가락과 표정 변형을 함께 사용"
```

**촬영 전**에 [제작 순서](docs/README.md)를 읽고 담당 Codex가 원본과 자료, 조립 관계, 구도와 판정 기준을 작성한다. [입력 형식](docs/FORMAT.md), [품질 계획](docs/QUALITY.md)과 [관절·의상 설정](docs/CHECKS.md)을 따른다. 승인 뒤 복구가 필요하므로 원본 사본은 그대로 둔다.

```powershell
python pipeline.py prepare $job
python pipeline.py lock $job --observed "원화와 마스크의 경계, 방향과 표시 조건을 확인한 구체적 기록"
```

두 명령 사이에 가장 최근의 분리 이미지와 `alignment.json`을 직접 대조한다. 선택 영역이 잘렸거나 기준 길이가 맞지 않으면 등록부터 고친다. 생성된 단계별 파일 안에서 [부품 조형](docs/BLENDER.md)을 직접 구현한다. 도구가 아직 작성하지 않은 단계를 자동으로 만들거나 통과시키지는 않는다.

### 1.7 얼굴 기본 선발과 지적 부위 교정

`python -B pipeline.py --version`으로 버전을 확인한다. 신규 사람형에서 `build(ctx)`에 두상 초안을 작성한 후 아래 절차를 한 번 실행한다. 원형을 포함한 네 안의 화면을 직접 보고 관찰표를 작성한다. 실제 선발 또는 전체 보류 명령, 손가락·장식 범위와 추가 생성·교체 방법은 [입체 후보 안내](docs/CANDIDATES.md)를 따른다. 다른 부위가 잘 안 되거나 사용자가 형태를 지적하면 그 부위만 등록한다.

```powershell
python -B pipeline.py candidate generate $job --part head
python -B pipeline.py candidate compare $job --part head
# inspection.html에서 익명 관찰 뒤 observation.draft.json의 notes와 eligible을 작성
python -B pipeline.py candidate observe $job --part head
python -B pipeline.py candidate status $job
```

`comparison.html`을 읽고 `qualification.draft.json`에 유효한 네 안과 여섯 쌍의 관찰을 쓴다. 채택할 안은 `candidate select`로 지정한다. 연동할 부속이 있으면 생성 시 `--object`와 `--settings`로 실제 부품과 접촉선·지지면을 등록한다. `finish(ctx)`에서 세부 조형과 장착부를 맞춘 뒤 같은 각도에서 선택 결과를 확인한다.

### 단계 제작과 판정

```powershell
python pipeline.py status $job
python pipeline.py build $job
```

일반 단계는 자동 수치와 비교 사진이 생성된다. 3형식 최종 조립에서는 [최초 외관 감사](docs/09-1-audit.md)가 먼저다. 점수 없는 `inspection.html`을 열어 보고 `audit.draft.json`에 관찰을 작성한 뒤 다음 명령을 실행한다.

```powershell
python pipeline.py audit $job
```

이 명령은 조립의 `comparison.html`을 생성한다. 2형식 기존 작업은 이 단계를 생략한다. 같은 차수의 `comparison.html` 또는 원본 PNG들을 열고 사선·복원·동작까지 확인한다. 실제 관찰에 근거해 `review.draft.json`을 작성한다.

```powershell
python pipeline.py review $job
python pipeline.py status $job
```

다음 단계는 코드 작성 → build → 확인 → review 순서를 반복한다. 결함은 hold로 남기고 해당 부품을 고친 후 `python pipeline.py build $job --stage 단계ID`로 새 차수를 만든다. 마지막 조립 단계에는 편집본 재개방, GLB 재수입과 필요한 동작·옷감 시험이 포함된다. 사용자가 검토용 영상을 요청했다면 아래 publish에 `--video`를 붙인다.

가동 전신의 경우 아래 순서로 진행한다. 원래 사본을 유지한 채 적용 결과만 볼 때는 첫 명령 뒤에 `python -B -m tools delivery-trial $job`을 실행하고 독립 검토 화면을 확인한다.

```powershell
python -B -m tools body-publish $job --video
python -B -m tools movement $job
python -B -m tools film $job
python -B pipeline.py collect $job
python -B pipeline.py verify $job
```

다른 대상의 일반 인계는 다음과 같다.

```powershell
python pipeline.py publish $job
python pipeline.py verify $job
```

한 작업 차수에서 독립 검토자가 없을 때는 시작 전 `quality.audit_mode`에 `recheck`, `audit_note`에 사유를 넣는다. 단독 재검토는 인계물과 상태에 부분 검증으로 표시한다.

승인된 작업 원본을 덮어쓰지 않는다. [모델별 결과 폴더](docs/10-delivery.md#모델별-출력)에 `Start.html`, 최신 BLEND와 GLB 사본, 열람 전용 `Preview/`를 만든다. 이미 인계한 작업에 검토 화면을 추가했다면 아래처럼 갱신한다. 맨 위의 파일을 직접 편집한 경우 수정 파일을 따로 보관한 뒤 실행한다. 인계본의 자동 교체가 중단되어도 원래 작업 ID를 다시 제작할 필요가 없다.

```powershell
python -B pipeline.py collect $job
python -B pipeline.py verify $job
```

종료값 0은 해당 명령의 조건 충족, 1은 미완료·보류, 2는 입력이나 처리 오류다. build가 0이어도 직접 검토와 review를 해야 한다. verify는 인계 파일이 필요하다. 세부 재현과 결함 시험은 [검증 기록](validation/README.md)에 있다.
