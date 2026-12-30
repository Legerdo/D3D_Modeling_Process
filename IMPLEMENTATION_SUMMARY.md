# 구성과 유지보수

## 가동 안구 · 1.7 기반

신규 리깅 캐릭터는 등록과 계획에 `gaze`를 함께 기록한다. [공용 기하](tools/geometry/eyes.py)와 [Blender 보조](scripts/gaze/blender.py)를 사용한다. `scripts/gaze/`의 등록 확인과 자세 계산을 두상·조립·인계에 연결했다. 조립 검사에서 [원근 표본](scripts/gaze/states.py)과 [회전·폐안·간격](scripts/gaze/probe.py)을 분리했으며, [시선 화면](scripts/gaze/viewer.py)은 검수한 GLB를 포함한다. [작업 안내](docs/EYES.md) · [검증 기록](validation/gaze.md)

[공용 표정 도구](docs/GAZE_CROSS.md)는 `tools/geometry/brows.py`, `expressions.py`와 [상대 표정 예제](references/face_poses.json)를 사용한다. 실제 GLB의 좌우 눈썹 키를 확인해 켜고 `tools/review/gaze_cross.py`에서 착장·미소·개구와 전환 표본을 평가한다. 조립 근거는 기본 시선과 추가 표본, 외부 렌더러에서 복원한 착장 사진을 구분한다. 인계본 없는 재현은 `python -B tests/gaze_smoke.py --face`로 확인한다.

## 2026-12-30 · 가동 전신 인계 기준

- `scripts/handoff.py`에서 신규 범위와 광학 역할, 동작 일정을 확인한다. `scripts/active_proof.py`는 편집본의 실제 연결 슬롯과 GLB 스킨이 사용하는 변화 채널을 읽는다. `scripts/review_package.py`가 회전·표정·동작 화면·영상·손 자료를 인계본과 대조한다.
- `tools/review/delivery_trial.py`는 기존 사본에 쓰지 않는 독립 시험 경로다. 전신판과 시범판은 손·파지의 변형과 렌더러를 공유한다. 피부와 떨어진 두상, 한 피부와 합쳐진 신발, 가동 또는 고정 눈썹의 측정 범위를 구분한다.
- `scripts/stage_inputs.py`와 후보 대장은 조립 전용 수치 자료를 분리한다. `scripts/orbit.py`는 영상 촬영 때 승인 편집본·교환본·재개방과 144장 기록을 연결한다. 시선과 교차 검사는 고정 면과 완전히 동일한 피부 자료만 공유한다.
- 실행 순서와 시험 결과는 [인계 절차](docs/ACTIVE_DELIVERY.md)와 [검증 기록](validation/active_delivery.md)에서 확인한다. 독립 적용 결과의 최종 판정은 사용자가 한다.

## 1.7 · 한 형상과 부분 조형

신규 `init`은 조형 형식 2로 등록한다. [설정과 작업 순서](docs/SCULPT.md) 및 [항목별 적용표와 검증 기록](validation/sculpt.md)을 기준으로 한다.

- `scripts/form/anchors.py`가 기존 카메라를 재사용한다. 준비한 표식은 잠금 후 제작자의 `ctx.form_reference`로 전달한다.
- `tools/geometry/curves.py`, `scripts/form/shape.py`와 `scripts/candidates/geometry.py`가 높이별 변위를 계산한다. `contours.py`와 `finish.py`가 선발과 마감을 비교한다.
- `scripts/form/refinement.py`, `movement.py`, `isolation.py`와 `scripts/appearance/`가 실제 움직임·분리 사진과 가동 단면을 검증한다. 조형용 함수는 `tools/geometry/adjustments.py`에 모았다.
- 종전 도구 대응은 `scripts/form/provenance.py`와 `scripts/compatibility/`에 있다. 작업별 파일은 예외 없이 확인한다. 회귀 시편·비공개 비교 이미지는 배포하지 않는다.

## 1.6 · 원본별 사용과 조형 비교

[작업 계약](docs/FORM.md) · [기술 검증과 미확인 범위](validation/form.md) · [도입 근거](docs/research/2026-12-24-character-form/adoption/DECISIONS.md)

- `candidates/policy.py`에서 신규 대장·계획에 후보 형식 2와 원본별 모드를 쓴다. `scripts/form/contract.py`와 `intake.py`가 원본 역할·가시선·사선 범위와 기술 판정의 경계를 담당한다. 기존 마스크·국소·관절·표면 검사를 재사용한다.
- `scripts/form/shape.py`와 `attachments.py`가 목표 영역의 조합과 기준면 대응을 정의한다. `lips.py`는 각 점의 공통 입선 매핑과 실제 상하 입술 간격을 다룬다. `comparison.py`는 익명 관찰과 판독 쌍의 기술 자격을 분리하고 `finish.py`가 같은 원래 정점을 마감 후와 실제 인계본에서 다시 읽는다.
- `states.py`는 GLB 노드·표정·소체·보호·인접 단면을 맡고, 외관 작업자는 기존 점 대응과 편집본·GLB 재수입의 기능 검사를 함께 사용한다. 신규 실측의 원본 역할과 상태는 `plan.json`에서 가져온다. 판독 화면은 해당 작업의 `inspection.html`과 `comparison.html`이다.
- `scripts/compatibility/`는 검토한 이전·현재 도구 서명 양쪽의 정확한 대응을 유지한다. `scripts/form/provenance.py`는 옛 작업에서 제작 소스와 도구 파일 집합이 그대로인 경우에만 대응을 인정한다. 새 버전은 저장 시점과 현재 버전의 일치를 요구한다. 과거 자료의 해시를 다시 쓰지 않는다.
- 시트 판독과 완료 작업의 읽기 전용 후보 대조는 `tools/geometry/sheets.py`, `tools/review/variants.py`에 있다. 의존성 추가와 외부 자료의 재배포는 없다.

## 공정 자산 관리

- [공용 도구](tools/README.md)는 `python -B -m tools`에서 찾고 실행한다. [참조 대장](references/README.md)에는 재사용할 원자료와 사용 조건, 기존 도구의 출처 및 호출 방법을 기록한다.
- `tools/geometry`는 투영·보간과 원화 대비 단면, `tools/review`는 읽기 전용 GLB·Blender·화면 진단을 구현한다. `tools/toolchain.py`는 재설치와 빌드, `tools/preservation.py`는 등록과 누락을 담당한다.
- 작업 자료는 `projects/`, 재설치용 파일은 `runtime/`에 둔다. 예전 도구가 참조하는 외관과 변형 진단 경로만 `scripts/base.py`에서 제한적으로 해석한다. `scripts/presentation.py`는 검토를 거친 그림과 열람용 파일만 `models/`에 복사한다.
- [복구 절차와 검증 범위](validation/tools.md), [정상·실패 시험](tests/test_tools.py), [저장과 복구 시험](tests/test_outputs.py)을 함께 확인한다.

## 1.5 · 출력 보관함

[출력 계약](docs/10-delivery.md) · [검증 기록](validation/outputs.md)

- `scripts/base.py`가 날짜별 ID와 활성 모델명, 명시한 하위 경로와 이전 단층·보관 위치를 구분한다. `scripts/outputs.py`가 임시 등록, 번호 부여, 인계 사본과 `templates/model-home.html`의 배치·복구를 담당한다.
- `pipeline.py`의 `init`, `publish`, `collect`, `verify`에서 사용한다. 기존 자료가 있을 때만 검토 홈·3D 열람·이동용 묶음으로 연결한다. ZIP 공용 뷰어 생성은 문서로 정한 후속 범위다.
- `scripts/compatibility/candidates_1_5.json`에 최초 후보판과 보관함 분리 전후의 전체 후보 도구 지문을 고정한다. 현재 지문이 일치할 때만 등록된 이전 지문을 허용한다. 선발 내용, 입력, 촬영, 검토, 인계 기록은 기존 검사를 그대로 거친다. 근거 없는 추가 지문이나 범용 통과 규칙을 넣지 않는다.

## 1.5 · 대상별 조형 후보

공개 명령은 [pipeline.py](pipeline.py)에 연결한다. [사용 계약과 예제](docs/CANDIDATES.md) · [검증과 한계](validation/candidates.md)

| 경로 | 책임 |
|---|---|
| `scripts/candidates/cli.py`, `policy.py`, `commands.py` | 표준 라이브러리만 필요한 명령 등록, 신규 대장과 계획의 후보 표식, 비교 요청과 선발 전이 |
| `geometry.py`, `surface.py` | 부위 축·조형 영역·고정 경계, 변위·가중치와 표정, 기하 진단 및 대상 중복 확인 |
| `preview.py`, `board.py` | 잠긴 그림과 독립 관찰각, 단색 평가면과 무조명·표정, 최초 관찰 및 진단 비교 화면 |
| `registry.py`, `gates.py` | 차수별 파일 검증, 선발 이력과 증거 해시, 시작 단계 및 변경 뒤 재검토 판정 |
| `scripts/environment.py`, `scripts/candidates/worker.py` | 새 백그라운드 작업자 선택, 공통 초안과 변위 적용, 마무리, 기존 촬영·감사·인계에 연결 |
| `tests/test_candidates.py`, `tests/candidate_smoke.py`, `tests/candidate_integrity.py` | 수치·전이 단위 시험, 격리 제작과 화면 대조, 실제 GLB 좌표 및 근거 변경 시험 |

기존 초기화 함수의 JSON 출력에서 신규 폴더를 읽고 잠금 전 생성 직후에만 계약을 추가한다. 과거 차수의 해시 대상 파일은 바꾸지 않는다. 작업 전용 점·변위·후보 화면과 검토 기록은 공용 소스에 포함하지 않는다. 별도 서비스나 신규 설치 의존성은 없다.

[공정 목록](docs/README.md)과 [작업별 형식](docs/FORMAT.md)을 먼저 읽는다. 모델을 만들 때에는 대상별 소스를 해당 작업의 source 아래에 둔다. 공통 코드와 시험값에 새 모델의 이름, 부위 길이, 색이나 본 이름을 넣지 않는다.

| 위치 | 역할 |
|---|---|
| AGENTS.md, standards/ | 프로젝트를 열었을 때의 행동, 원문 D3D 규칙과 설계·코딩·검수 기본 표준 |
| scripts/appearance/, bases/shape_profiles/ | 신규 외관 검사, 공통 망의 머리·치수 변위, 두상 단계 비례표, 실제 GLB 외부 촬영과 재생 대조 |
| docs/APPEARANCE.md, validation/appearance.md, templates/APPEARANCE_TRIAL.md | [작업 방법](docs/APPEARANCE.md), [시편과 호환 시험](validation/appearance.md), [기존·신규 실사용 확인표](templates/APPEARANCE_TRIAL.md) |
| spec.md, designs.md, docs/ | 판단 기준, 단계별 제작과 실패 원인, 원화·리그·의상 계약 |
| bases/, scripts/bases/ | [기준 소체 5종](bases/README.md), 공개 원자료의 변환, 사본 선정·고정, 위상 유지와 변형 검증 |
| templates/ | 문서, 시점과 단계 코드 양식, 인터넷 없이 열리는 비교 화면 |
| pipeline.py, scripts/base.py, scripts/environment.py | 명령, 경로 경계, 해시와 새 경로의 도구 확인 |
| scripts/plan.py, scripts/reference/inputs.py | 작업 생성, 마스크·크롭, 단계별 부품과 원본 등록 |
| scripts/blender/assembly.py, worker.py | 조형 함수, 빈 장면, 카메라, 가동과 교차, 재개방 및 실제 GLB 변환 |
| scripts/workflow.py | 다음 단계, 승인 근거, 새 촬영, 인계와 재검증 |
| scripts/validation/ | 구도·지점 측정, 조립 기능 검사 연결, 대화형 비교 그림 |
| scripts/model_pipeline/ | 기존 검수 형식 유지, 공통 관절·가림 검사, 선택적 내장 동작 보정 |
| tests/, validation/ | 독립 도형 시험과 결함 재현 코드, 실제 실행 기록 |

## 재개와 판정 근거

`review_lock.json`은 원본, 계획, 측정용 그림, 마스크, 카메라, 필요한 가동과 의상 등록 설정을 고정한다. 각 단계의 `capture.json`에는 잠금과 유효한 소스, 앞 단계의 검토, 해당 촬영 파일들의 해시를 넣는다. 최종 조립 차수는 실제 내보낸 GLB와 기능 확인 자료까지 포함한다. 검토는 그 캡처와 묶고 인계는 검토한 파일과 연결한다.

`status` 재실행 시 입력과 제작 코드, 실측과 검토 연결을 확인한다. `verify`는 납품 파일도 다시 확인한다. 원화 자료와 기하 비교를 바꾸는 수정은 먼저 계약과 기준을 갱신하고, 기존 모델은 별도 버전으로 관리한다. 이 검사는 파일을 잘못 바꾸거나 낡은 근거를 재사용하는 것을 찾는다. 모든 파일과 해시를 동시에 다시 작성한 행위나 누가 직접 이미지를 보았는지까지 증명하는 전자서명은 아니다.

## 공통 검사 모듈

`rig_review.py`는 일반 Python에서 동작하고 `joint_probe.py`와 `clothing_probe.py`를 형식별 독립 Blender 프로세스로 호출한다. `joint_math.py`는 자세에 따라 같은 정점 고리의 모양과 크기를 계산한다. `bake_volume.py`는 특정 동작을 보강할 때 별도 내보내기 사본에서 선택적으로 사용한다. 사용처의 동작과 실제 모프 재생이 같아야 효과가 있다.

`check_views.py`, `check_dual.py`, `review_form.py`는 보존한 호환 코드다. 새 검사에서도 동일한 외곽 정의를 사용한다. 과거 양식의 완성 모델과 대상별 생성기는 필요할 때 사용자가 별도로 제공해야 재현할 수 있다. 이 폴더는 빈 상태에서 새 모델을 만드는 데 필요한 일반 공정과 검사기만 제공한다.

## 1.1 · 일반 품질 계획과 최초 외관 감사

- `scripts/quality.py`가 3형식 원화 역할, 대응 선분 배율, 세부 영역과 측정선, 연속·분절 표면과 결합쌍을 검증한다. `scripts/plan.py`는 등록한 결합쌍을 조립 동작 검사에도 반영한다. 불일치한 도면의 채택 기준은 작업별 판단이다.
- `scripts/validation/details.py`는 전체 비교와 별도로 원화·모델의 부분 확대와 각 선 끝, 폭·높이, 기준점 거리 차이를 계산한다. `metrics.py`가 측정값을 재계산하고 `gallery.py`와 `templates/comparison.html`이 원본과 확대 컷 및 표본을 연결한다.
- `scripts/blender/fit_probe.py`는 별도 Blender에서 평가한 중립·회전 메시의 월드 좌표와 선택한 중립 통로를 검사한다. `scripts/validation/fit.py`가 양 형식의 원본 해시, 표본·쌍의 누락, 교차와 막힘을 판정한다.
- `scripts/validation/inspection.py`와 `pipeline.py audit`는 최종 외관 검토를 점수 공개보다 먼저 기록한다. `scripts/workflow.py`가 감사와 일반 검토의 연결, 조형·검사 코드, 결과물과 자료의 무결성을 확인한다. 단독 재검토는 독립 검토가 이뤄지지 않은 부분 검증이다.
- 새 공정은 3형식을 사용하고 이전 2형식은 당시 계약에 따라 재확인한다. 기존 조형 측정 도구의 해시를 바꾸지 않았다. 기존 승인 기록을 이전하지 않는다.
- [입력 예시](docs/QUALITY.md) · [감사 절차](docs/09-1-audit.md) · [실행 기록 및 한계](validation/quality-v3.md)

## 1.2 · 기준 메시

- 선정과 배포 근거는 [목록](bases/README.md)과 [운영 절차](docs/BASES.md)에 있다. 일반형 3종은 MPFB의 사각면과 표정 키, 슈퍼히어로형 2종은 Quaternius의 경량 삼각면을 사용한다. 공용 제작 코드는 소체별 배율이나 좌표를 사용자 작업에 기본값으로 주입하지 않는다.
- `bases`, `base`, `reference`, `check-bases`가 각각 조회, 선정 사본, 참조 근거, 배포본 재시험을 처리한다. 파일을 선택한 작업만 해당 입력과 변형 도구의 해시를 추가한다. `attach`, `refit`은 본체·표정·관절을 맞추고 `bind_layer`는 가까운 별도 외피에 가중치를 전달한다.
- [검증 기록](validation/bases.md)에 변형 전후 실측, 발견한 결함, 보정과 한계, 재현 명령을 남겼다. 코드와 데이터는 이 저장소 아래에서만 읽으며 유지보수자의 명시적인 원자료 취득 명령만 네트워크를 사용한다.

## 1.3 · 국소 변형, 이전본 대조와 원단 전달

- `scripts/bases/laterality.py`는 소체 생성 중 독립 사지의 작은 교차 영향을 정리한다. `make.py`가 호출하고 `probe.py`가 편집본·GLB에서 단독 회전으로 검증한다. 공용 소체 3종의 가중치, 5종 검사와 목록 해시를 갱신했다. 잠긴 사본에는 적용하지 않는다.
- `scripts/reference/inputs.py`와 `scripts/plan.py`가 새 리그의 변형 설정을 준비한다. `scripts/deform/`이 각 형식의 실제 모서리·인접 면·좌우 영향과 등록된 동작을 검사한다. `scripts/workflow.py`는 설정, 구현과 결과 파일을 기존 조립 차수에 묶고 검토 답변을 요구한다. 최초 관찰 뒤에 수치와 검토 화면을 안내한다.
- `pipeline.py strain`은 과거 인계본을 수정하지 않고 재측정한다. 비교 명령은 구도와 마스크가 다르면 원화 점수 대조를 생략하고 공통된 가동 표본만 따로 표시한다.
- `scripts/cloth/`의 선택 설치만 고정한 해석기와 가중치를 받아들인다. Blender가 장면을 추출하고 별도 Python이 계산한다. 교환과 재생을 확인한 차수만 새 캐시로 채택할 수 있다. 표시용 메시는 계산 전후 차이를 선형 스키닝의 역변환으로 옮긴다. 해석기 패키지·원단 시험·개인 작업은 저장소에 넣지 않는다.
- [판단 근거](DESIGN_DECISIONS.md) · [사용법](docs/DEFORMATION.md) · [선택형 원단](docs/CLOTH.md) · [검증과 재현](validation/deformation.md)
- 단위 시험 40개, 소체 5종, 분리 환경의 가중치 간섭 검출과 채택 거부, CPU·WebGPU 원단, 스킨·모프 재생 검증을 마쳤다. 신규 캐릭터에 대한 실제 개선 폭은 같은 원화와 동작을 사용해 다음 제작에서 측정한다.
