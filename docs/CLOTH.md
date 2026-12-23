# 선택형 의상 물리 · NeDO Cloth

[관절과 표면 검사](DEFORMATION.md) · [옷감 제작](06-layers.md) · [실제 시험 범위](../validation/deformation.md)

단독 제작은 기존처럼 가능하다. 소매, 망토 자락, 천 리본, 치마처럼 따로 움직일 재료에서만 물리를 시험한다. 몸의 동작과 형태를 먼저 결정한다. 원화의 의도적인 주름, 얼굴, 금속 장식과 호스를 일괄적으로 천으로 바꾸지 않는다.

## 1. 한 번 준비하고 장치부터 확인한다

```powershell
python -B pipeline.py doctor
python -B pipeline.py cloth-setup --webgpu
python -B pipeline.py cloth-test --device webgpu --video
```

CPU만 쓰려면 `cloth-setup`에서 `--webgpu`를 생략하고 시험에서 `--device cpu`를 쓴다. `--video`는 선택이며 FFmpeg가 필요하다. 장치 선택은 명시적이다. GPU 실패를 CPU 성공으로 기록하지 않는다. 장치별 계산 오차와 처리 시간은 다를 수 있다. 영상 편집·실시간 성능을 보증하는 시험은 아니다.

- [NeDO](https://github.com/zhojyu/nedo)의 [공식 실행 경로](https://github.com/zhojyu/nedo/blob/7fdfb8c074c44d8257089f992e37cb431ed58933/nedo/config.py#L100-L103)는 NVIDIA CUDA를 요구한다. 여기서는 [NeDO Cloth 0.4.0 이식판](https://github.com/sagwl96/nedo-cloth/releases/tag/v0.4.0)의 CPU 및 WebGPU 계산 라이브러리와 2026-12-05 가중치를 사용한다. 저자 원본의 모든 에너지 모델·옵션을 구현한 것은 아니다.
- 명시적으로 `cloth-setup`할 때만 [고정 목록](../scripts/cloth/solver.lock.json)의 배포 파일과 라이선스를 프로젝트 전용 `runtime/cloth-engine/`에 준비한다. WebGPU용 [추가 의존성](../scripts/cloth/webgpu.txt)도 별도 경로에 설치한다. 네트워크 없이 설치하려면 `--offline 폴더`로 동일한 하위 경로의 고정 파일, GPU를 쓰면 현재 플랫폼의 고정 wheel도 같은 폴더에 제공한다. 해시가 다르면 중단한다.
- 설치된 확장 기능, 전역 pip 및 Blender 설정을 바꾸지 않는다. 계산은 독립 Python 프로세스에서 한다. 이 방식은 운영체제 수준의 보안 샌드박스가 아니다. 외부 코드나 사용자 자료를 인터넷에 보내지 않는다. 모델에는 동작 재생용 메시·모프만 남기며 해석기나 예제 모델은 포함하지 않는다. [이식판 라이선스](https://github.com/sagwl96/nedo-cloth/blob/5512cf1e3322c80db33124a8f38995ddf99f1625/LICENSE)와 의존성별 배포 조건을 유지한다.

## 2. 실제 옷감의 작은 구역을 선정한다

한 겹의 얇은 대리면을 만든다. 처음에는 움직임이 분명한 한 자락이나 소매 구역을 권한다. 봉제선이 연결되어야 한다면 계산용 면에 그 연결을 반영한다. 시각용 두께·겹침·레이스·외곽선은 후속 전달 대상으로 남긴다. 허리나 어깨 고정부와 자유단을 구분한다. 충돌체는 단순하고 닫힌 모양으로 만든다. 모서리를 지나치게 날카롭게 두면 정점이 파고들지 않아도 천의 삼각형이 물체를 통과할 수 있다.

시험용 장면은 작업 폴더 안의 별도 BLEND로 저장한다. 시작 자세는 교차가 없고 처음 계산할 원단을 입고 있는 자세여야 한다. 가동 중 정점 수·순서·연결을 바꾸지 않는다. 단위는 m, Z축이 위, 월드 좌표다. `cloth.json`에 입력 장면과 동작을 등록한다.

```json
{
  "version": 1,
  "source": "simulation/proxy.blend",
  "cloth": "OuterPanel",
  "colliders": ["Torso", "Arm"],
  "pins": "Anchors",
  "action": "RaiseArm",
  "frames": [1, 25],
  "fps": 24,
  "options": {
    "substeps": 10,
    "iterations": 5,
    "material": {"density": 0.2, "tri_ke": 10, "tri_ka": 20, "edge_ke": 0.001, "friction": 0.6}
  }
}
```

- `pins`는 가중치 0.5 초과인 정점 그룹 또는 0부터 센 고정점 번호 배열이다. 양 끝 프레임을 포함한다. 고정점은 원래 원단의 애니메이션을 따라가며 나머지는 힘을 받아 움직인다.
- `action`을 지정하면 단일 뼈대의 해당 동작을 사용한다. 여러 뼈대나 별도 NLA 구성이라면 필요한 동작을 장면에 미리 활성화하고 이 항목을 생략한다.
- 해석기의 한 단계는 `1 / (fps × substeps)`초다. 시간 간격은 최대 0.01초로 제한하며 빠른 동작은 더 잘게 나눈다. 형상·재질 값은 작품의 실제 크기와 원단에 맞춘다. 기본 접촉 반경은 신체 4mm, 천 2mm다. 신체에 대한 반경은 `options.contact_mm`으로 0 초과 5mm 이하에서 지정한다.
- 또는 `{"version": 1, "input": "simulation/panel.npz"}`를 쓴다. [배열 검사](../scripts/cloth/data.py)를 통과해야 한다. `guide`와 `collider`는 각각 T×N×3, T×M×3 실수 좌표이고, `triangles`와 `body_triangles`는 고정 삼각형 정수 인덱스다. `pinned`는 N개의 불리언, `fps`는 정수 스칼라다. 별도 객체 역직렬화가 필요한 자료는 받지 않는다.

## 3. 계산 결과를 별도로 확인한다

```powershell
python -B pipeline.py cloth-bake $job --recipe cloth.json --device webgpu --video
```

`projects/_checks/cloth/bake-번호/`에 입력, 재질 설정, 계산 장치와 시간, 프레임별 길이 비율과 고정점 오차, 원단 캐시, 시험용 BLEND·GLB, 재수입 기록이 남는다. `preview.blend`와 `preview.glb`에는 대리면과 충돌체만 들어 있다. `verification.json`에서 재생 프레임 수, 위치 오차 0.05mm 미만, 프레임별 몸 교차·비인접 원단 교차가 없는지 확인한다. `result.json`에서 고정점 오차는 0.02mm 미만이어야 한다. 저장 프레임 사이의 연속 충돌, 연출의 자연스러움, 임의의 게임 엔진에서의 성능은 추가 확인 대상이다.

기존 스킨과 대조한 뒤, 원하는 차수를 그대로 복사할 때 아래처럼 실제 차수 번호를 넣는다. 같은 원단도 장치나 계산 순서에 따라 다르게 움직일 수 있다. 전후 비교는 계산 장치와 재질을 고정한다.

```powershell
python -B pipeline.py cloth-use $job bake-0001 --save-as Sleeve
```

설정·원본·결과·재생 근거를 다시 확인하고 인계 전 작업의 `source/Sleeve.drape.npz`에만 복사한다. 기존 이름과 기존 인계본은 덮어쓰지 않는다. `cloth-bake`에 바로 `--save-as Sleeve`를 주면 새 계산이 통과한 경우에만 복사한다. 캐시를 사용하기 전에 실제 외관도 확인한다. 새 캐시가 들어오면 제작 소스의 해시가 달라져 필요한 단계부터 다시 촬영해야 한다.

## 4. 표시용 메시로 옮긴다

해당 부품과 리그가 완성된 단계의 `build(ctx)` 안에서 사용한다. 메시·본·동작 이름은 실제 작업지에 맞춘다. 저장된 후보를 검사하는 동안 다시 호출하지 않는다.

```python
from scripts.cloth.transfer import apply_cache

rig = ctx.rig
# 현재 장면에는 프레임 1부터 시작하는 원래 동작이 활성화돼 있다.
info = apply_cache(ctx.objects["OuterSleeve"], __file__, "Sleeve",
                   max_gap_m=0.008, start=1, action=rig.animation_data.action)
print(info)
```

첫 프레임의 가까운 삼각형, 면 안에서의 위치와 바깥 방향 거리를 구한다. 원단의 계산 전후 차이만 옮기며 같은 본의 움직임을 중복해서 더하지 않는다. 첫 프레임에서 멀리 떨어진 부품, 반대편으로 매핑될 수 있는 얇은 두 겹, 가림용 구조는 따로 확인한다. 전체 부품이 대상이므로 분리된 장식에는 별도의 고정 방식을 쓴다.

- 허용 대상은 수식어가 없는 메시 또는 단일 선형 Armature 메시다. 부피 보존, 봉투 변형, 비선형 수식어를 켠 상태에서는 직접 역변환하지 않는다. 시험 시에는 별도 선형 사본에서 비교한다.
- 전달할 때 현재 동작의 시작 프레임과 초당 프레임 수를 일치시킨다. 표시용 메시 검사는 모든 저장 프레임에서 월드 좌표 오차를 다시 잰다. 동일한 키 이름, 특이한 변환, 맞지 않는 입력은 거부한다. 긴 동작은 구간과 보정 키 개수, 크기, 속도를 확인한다.
- 최종 조립 전 원래의 중립 자세와 시작 동작을 확인한다. 실제 인계할 동작을 `joints.json`의 `clips`에 넣고 `deformation.json`의 `layers`에 표시용 메시를 등록한다. 관절 검사, 옷 단독·가림 제거, 회전·간섭, BLEND 재개방과 GLB 재수입을 다시 한다. 시험 캐시 통과를 최종 승인으로 쓰지 않는다.

[검증 예시](../validation/deformation.md) · [전체 공정](README.md)
