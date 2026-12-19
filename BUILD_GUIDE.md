# 준비와 실행

## 복사 범위

`D3D_Modeling_Process` 안의 문서, `standards/`, `docs/`, `scripts/`, `bases/`, `templates/`, `tests/`, `validation/`, `pipeline.py`, `requirements.txt`, `.gitignore`와 비어 있는 `models/`를 함께 옮긴다. `models/`가 없어도 새 작업을 만들 때 생성한다. 사용 후 공정만 다시 복사할 때는 `.work/`, `__pycache__/`, 기존 `models/` 아래의 작업 폴더를 뺀다. 작업을 이어가는 경우에는 해당 모델 폴더를 모든 하위 파일과 함께 복사한다.

## 도구 확인

- 일반 Python 3.11 이상을 사용한다. 시험 환경은 Windows, Python 3.14와 Blender 5.2.1이다. 일반 Python에서 bpy를 설치할 필요가 없다. Blender는 자체 Python과 NumPy를 사용한다.
- 이미지 작업은 [고정 버전 목록](requirements.txt)을 따른다. 현재 Python에서 사용할 수 없으면 아래 setup으로 프로젝트 안에 설치한다. 네트워크가 없는 곳은 대상 Python과 운영체제에 맞는 두 패키지의 wheel을 준비한다.
- 실제 조립과 촬영에는 Blender가 필요하다. `D3D_BLENDER`, PATH, 운영체제별 기본 위치 순으로 실행 파일을 찾는다. 다른 버전은 먼저 도구와 작은 시험을 검증한다. 회전 MP4를 원하면 PATH에서 FFmpeg도 사용할 수 있어야 한다.
- 외부 형상 조사는 Codex의 검색과 보기 기능을 이용한다. 비공개 입력을 다른 서비스에 올리지 않는다. 네트워크나 자료 권한이 부족하면 확보한 근거와 미확인을 분리한다.

```powershell
python pipeline.py doctor
python pipeline.py setup
python pipeline.py doctor
```

환경에서 이미 정상적으로 불러오는 경우 setup을 생략할 수 있다. 오프라인 설치는 `python pipeline.py setup --wheels "wheel 폴더"`다. Blender 실행 파일을 자동으로 찾지 못하면 현재 세션에만 `$env:D3D_BLENDER = "Blender 실행 파일의 전체 경로"`를 지정한다. 다른 위치에서 명령을 호출할 때는 pipeline.py의 경로를 명시한다. 원본 이미지는 호출 위치를 기준으로 해석하고, 결과는 도구를 복사한 프로젝트에만 만든다.

## 실제 작업

아래의 이름·날짜·파일은 자리표시자다. 작업명은 문자·숫자·공백·밑줄·하이픈·마침표를 사용할 수 있다. 작업 ID는 init이 출력한 값으로 설정한다. PNG, JPEG, WebP, BMP, TIFF의 단일 정지 이미지를 받는다. 동일한 파일을 여러 원본으로 중복 등록하지 않는다.

```powershell
python pipeline.py init "대상명" "원화.jpg" "구조도.jpg" --kind character
$job = "대상명_YYYYMMDD_Blender"
```

유형은 character, animal, prop, custom이다. 앞 두 유형은 기본적으로 리그를 만든다. `--rig` 또는 `--no-rig`로 초기 계획을 정한다. 첫 제작일을 정할 근거가 있으면 `--date YYYYMMDD`를 준다. 중복 작업에는 `_02`처럼 새 번호가 붙는다.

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

```powershell
python pipeline.py publish $job
python pipeline.py verify $job
```

한 작업 차수에서 독립 검토자가 없을 때는 시작 전 `quality.audit_mode`에 `recheck`, `audit_note`에 사유를 넣는다. 단독 재검토는 인계물과 상태에 부분 검증으로 표시한다.

같은 납품 파일을 덮어쓰지 않는다. 종료값 0은 해당 명령의 조건 충족, 1은 미완료·보류, 2는 입력이나 처리 오류다. build가 0이어도 직접 검토와 review를 해야 한다. verify는 인계 파일이 필요하다. 세부 재현과 결함 시험은 [검증 기록](validation/README.md)에 있다.
