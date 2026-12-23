# 설치와 복구 출처

공용 원본은 Git, 실행 환경은 프로젝트의 `runtime/`이다. 설치 폴더를 복제해 쓰지 않는다. 프로젝트 루트에서 아래를 실행한다.

```powershell
python -B -m tools check --require-git
python -B -m tools restore
python -B pipeline.py doctor
python -B -m tools doctor
python -B -m tools sources
```

기본 요구는 [실행 안내](../BUILD_GUIDE.md)를 따른다. 확인 환경은 Windows x64, CPython 3.14.3, Blender 5.2.1 LTS, Node.js 24.22.1, npm과 Chromium 계열 브라우저다. 이 도구들은 운영체제에 설치하거나 안내한 환경 변수로 제공한다. 영상 출력은 FFmpeg를 추가로 사용한다. 별도 Blender 세션과 로컬 브라우저를 사용하므로 MCP 연결은 필수가 아니다.

## 고정 입력과 재설치

| 종류 | 고정한 출처와 입력 | 복원 및 확인 |
|---|---|---|
| Python 기본 | [NumPy 2.4.6](https://pypi.org/project/numpy/2.4.6/), [Pillow 13.0.0](https://pypi.org/project/pillow/13.0.0/), [요구 목록](../requirements.txt) | `python -B pipeline.py setup` |
| 보간 | [SciPy 1.18.1](https://pypi.org/project/scipy/1.18.1/), [선택 의존성](../tools/geometry/requirements.txt) | `python -B -m tools setup --fit`. 이 버전의 패키지 메타데이터는 Python 3.12 이상을 요구한다. |
| 투영 가속 | [프로젝트 C++ 소스](../tools/geometry/raster.cpp), C++17 g++ 또는 clang++ | `python -B -m tools setup --native`. 가속판 설치가 없으면 NumPy를 사용한다. |
| GLB | [패키지 목록](../scripts/appearance/package.json), [고정 트리와 무결성 값](../scripts/appearance/package-lock.json), [조명 생성과 LUT 해시](../scripts/appearance/runtime.py) | `python -B pipeline.py render-setup`, `doctor`의 `appearance.ready` |
| 원단 | [고정 원본](https://github.com/sagwl96/nedo-cloth/tree/5512cf1e3322c80db33124a8f38995ddf99f1625), [솔버 파일 목록](../scripts/cloth/solver.lock.json), [선택 GPU 의존성](../scripts/cloth/webgpu.txt) | `python -B pipeline.py cloth-setup`, `cloth-test --device cpu`. GPU 설치는 `--webgpu`, 동작 확인은 `cloth-test --device webgpu`로 분리한다. |
| 기준 소체 | [유래와 사용 조건](../bases/README.md), [원자료 버전·해시](../bases/sources.json), [변위 대장](../bases/shape_profiles/catalog.json) | 동봉본으로 작업할 수 있다. `python -B -m tools sources --fetch`는 원자료 31개를 받아 검사한다. 보관본에는 `--cache 폴더`를 쓴다. |

- `restore`는 기본 설치와 외부 렌더러, CPU 원단 솔버를 준비한다. 호환 Python이면 SciPy, 컴파일러가 있으면 네이티브 가속을 추가한다. `restore --webgpu`는 GPU 패키지도 설치한다. 장치에서의 가동 여부는 실제 시험으로 확인한다.
- [Python wheel 대장](python-wheels.json)은 확인한 CPython 3.14 Windows x64 파일명, 바이트 수와 SHA-256이다. 다른 ABI는 고정 버전과 해당 ABI의 바이너리 제공 여부를 별도로 확인한다. 설치본을 바꿀 때만 `setup --fit --native --rebuild`로 새 차수에 준비한다. 바뀐 원본과 손상된 바이너리는 확인 전까지 사용하지 않는다.
- 예전 검토 자료의 제작 도구 조사에서 Three.js 0.180.0, esbuild 0.25.12, gltf-validator 2.0.0-dev.3.10을 확인했다. [Three.js](https://www.npmjs.com/package/three/v/0.180.0)와 [esbuild](https://www.npmjs.com/package/esbuild/v/0.25.12)는 이전 작품별 브라우저 번들의 제작 이력이다. 이번 도구의 페이지 검사는 기존 고정 Playwright를 사용한다. 공용 뷰어 자동 생성은 [후속 범위](../docs/10-delivery.md#다음-배포-방침)다.
- 패키지와 외부 도구의 권리·라이선스 파일을 해당 배포판에서 유지한다. 저장소의 코드 라이선스를 외부 자료에 확대하지 않는다. 외부 자료가 내려가면 고정 URL만으로 복구할 수 없으므로 인터넷을 쓸 수 없는 환경은 별도의 설치 묶음을 보관한다.

## 오프라인 복구용 준비 폴더

설치 패키지를 보관할 권한과 필요가 있는 환경에서만 별도로 준비한다. 아래 하위 폴더가 있는 위치를 `python -B -m tools restore --offline 준비폴더`에 전달한다.

- `wheels/`에는 해당 Python과 플랫폼의 기본 wheel과 보간 wheel을 둔다. 온라인 준비 뒤 `runtime/toolchain/wheels/`를 사용할 수 있다.
- `renderer/`에는 `runtime/appearance-engine/npm-cache/`와 해당 엔진의 `lut.png`를 둔다. 엔진의 차수는 `current.json`에서 확인한다.
- `cloth/`에는 `runtime/cloth-engine/current.json`이 가리키는 설치본의 `lib/` 내부 파일을 상대 경로 그대로 둔다. WebGPU에는 해당 플랫폼의 고정 wheel도 필요하다.
- 공용 소체 재구축용 원자료는 선택 사항이다. `runtime/toolchain/sources/`를 복사한 뒤 `sources --cache`로 검증한다. 별도 프로젝트의 원화·개별 제작 기록이나 모델을 설치 묶음에 넣지 않는다.
