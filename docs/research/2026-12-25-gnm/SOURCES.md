# Google GNM 검토 출처와 사용 내역

2026-12-25 KST · [28개 판단](README.md) · [시험 조건과 수치](EVIDENCE.md)

## 이번에 사용한 범위

**Google LLC / GNM Team** · [Google GNM](https://github.com/google/GNM/tree/69a73d4e70c0daacdb2af9e71cc8e52260868781) · Git 커밋 `69a73d4e70c0daacdb2af9e71cc8e52260868781` · [Apache License 2.0 및 구성물 고지](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/LICENSE) · [Ploumpis 외, GNM Head 기술 보고서](https://arxiv.org/abs/2607.23687)

| 구분 | 사용 | 공정·인계본에 반영된 범위 |
|---|---|---|
| Google의 설명과 소스 | 같은 사람의 여러 구도를 맞추는 법, 가중치와 규제, 접촉과 충돌, 변형 성분과 비틀림 처리를 읽었다. | 분석 문서와 설계 제안에만 사용했다. 외부 코드나 조형 수식을 복사해 실행 경로에 넣지 않았다. |
| GNM Shape v4.0 | 세 NPZ에서 차원, 영역·위상, 관절, 가중치, 계수와 변위 통계를 확인했다. | 요약 수치를 기록했다. 원본 가중치·정점·리그·기저 배열은 포함하지 않았다. |
| GLR-Small v4.0 | 정지 그림을 로컬 추론해 좌우 눈 표식의 간격과 불확실성을 비교했다. | 검출 결과를 모델 조형·잠금·승인에 쓰지 않았다. 가중치와 실행 패키지는 배포하지 않는다. |
| Google 정지 예제 | 직접 제공한 관심 영역에서 경량 검출기가 정상적으로 위치를 찾을 수 있는지 확인했다. | 원본 이미지와 사본을 포함하지 않았다. |
| 기존 D3D 작업 | 이미 완성된 형상과 원화에서 관찰을 비교했다. | 해당 인계본의 제작에 GNM을 소급 적용하지 않았다. 이 조사에서 새로 이식한 메시·표정·리그는 없다. |

## 파일별 근거

다음 링크는 모두 고정된 소스 버전이다. S1~S9는 [판단표](README.md)의 근거 기호다. 계수의 크기, 가중치, 표본 수, 동작 범위는 D3D에서 직접 정해야 한다.

| 기호 | 출처 | 확인한 내용 |
|---|---|---|
| S1 | [Head 해설](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/gnm/shape/README_HEAD.md#L111-L159) · [결합 방식](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/gnm/shape/gnm_common.py#L681-L721) · [관절 보정](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/gnm/shape/gnm_common.py#L754-L782) | 얼굴형·표정·관절을 나누고 기준 형상에 변위를 합성하는 구조와 적용 범위 |
| S2 | [Body 항목별 정의](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/gnm/shape/README_BODY.md#L121-L173) · [호환 범위와 한계](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/gnm/shape/README_BODY.md#L209-L245) | 골격·살집·얼굴·손의 역할, 표현식 공유, 개별 발가락 및 자세 보정 한계 |
| S3 | [여러 장의 공유 단위](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/gnm/prediction/fitter/scenarios/scenario.py#L26-L59) · [같은 인물 설정](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/gnm/prediction/fitter/scenarios/presets.py#L56-L76) | 하나의 형상과 그림별 표정·회전·위치, 순서 없는 그림에서 시간 항을 빼는 선택. D3D에서는 카메라 잠금을 유지한다. |
| S4 | [검출기 입력과 출력](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/gnm/prediction/models/cards/glr_head_v4_0.md#L15-L50) · [화면 밖·가중치](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/gnm/prediction/fitter/processors/landmark_weights.py#L33-L127) · [재투영](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/gnm/prediction/fitter/losses/landmark.py#L33-L124) · [오차 계산](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/gnm/prediction/fitter/losses/kernels.py) | 개별 점의 분산과 가중치·마스크. 전체 관찰 묶음을 먼저 확인하는 것은 이번 실험에서 제안한 보완이다. |
| S5 | [형상·표정·자세 제약](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/gnm/prediction/fitter/losses/priors.py#L131-L374) · [기저 투영](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/gnm/shape/fitting_utils/project_on_pca.py#L40-L119) · [정규화 최소제곱](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/gnm/shape/fitting_utils/regularized_least_squares.py#L23-L82) | 대응 관계가 있는 점들의 변형 크기를 조절하는 방법. 다른 위상의 캐릭터에 바로 대응시키는 도구는 아니다. |
| S6 | [OpenXR 형상](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/gnm/shape/README_HEAD.md#L111-L144) · [부분 기저 변환](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/gnm/shape/conversion/openxr/openxr_to_pca/expression_basis_conversion.py) · [변환 모델 범위](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/gnm/shape/conversion/models/cards/v4/openxr_expression_mapper.md) | 형태를 조절하는 이름과 동작별 영향 부위. 이번 수치는 OpenXR Head의 직접 변위다. 별도의 변환 신경망은 실행하지 않았다. |
| S7 | [얼굴 제약 조립](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/gnm/prediction/fitter/losses/face_losses.py#L95-L169) · [입술 틈](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/gnm/prediction/fitter/losses/sticky_lips.py#L218-L264) · [안구와 눈꺼풀](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/gnm/prediction/fitter/losses/eyeball_collision.py#L373) · [구강 충돌](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/gnm/prediction/fitter/losses/convex_hull.py) | 작은 틈과 과도한 눌림의 구분, 눈꺼풀 접촉, 치아·혀와 입 주변의 관통 검사. 입 표정의 편안함은 별도 판단이다. |
| S8 | [비틀림과 보조 관절](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/gnm/shape/gnm_deformation_rig.py#L632-L756) · [스키닝](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/gnm/shape/gnm_common.py#L551-L636) | 회전 분리, 보조 관절 변환과 실제 가중치 적용 |
| S9 | [정지 예제의 출처와 권리](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/gnm/prediction/fitter/sample_data/README.md) · [공식 배포 경로 처리](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/gnm/shape/oss_data_loaders/oss_data_loaders.py) · [패키지 정보](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/pyproject.toml) | Google GNM Team의 합성 정지 자료와 배포 의존성. 재현 시험에 전체 패키지·영상·카메라는 필요하지 않았다. |

## 다시 확인할 때의 식별값

[GNM v4](https://huggingface.co/google/gnm-v4/tree/8d61589a34a9d2edbaf29a36bf280421f3aab632/v4_0)와 [GLR v4](https://huggingface.co/google/glr-v4/tree/e7139c988ea7c1c6f0fc481fc0a5d7198f0f217a/v4_0/tflite/glr_head_small)의 [공식 형상 카드](https://huggingface.co/google/gnm-v4)와 [검출기 카드](https://huggingface.co/google/glr-v4)는 Apache 2.0으로 표시된다. 아래 파일은 공개 배포의 SHA-256과 대조했다. 다른 릴리스로 바꾸면 같은 결과를 전제하지 않는다.

| 자료 | 바이트 | SHA-256 |
|---|---:|---|
| [gnm_body.npz](https://huggingface.co/google/gnm-v4/blob/8d61589a34a9d2edbaf29a36bf280421f3aab632/v4_0/gnm_body.npz) | 78,725,750 | `262c7a3ff1a3b28926b3b251324a58c465eace7a8d1950c9da28f41db3556353` |
| [gnm_head.npz](https://huggingface.co/google/gnm-v4/blob/8d61589a34a9d2edbaf29a36bf280421f3aab632/v4_0/gnm_head.npz) | 53,838,789 | `89bfb586614cf9baf7afbbe552877d6e96ea9d1877117fb8d01ebca0b0a2fc44` |
| [gnm_openxr_head.npz](https://huggingface.co/google/gnm-v4/blob/8d61589a34a9d2edbaf29a36bf280421f3aab632/v4_0/gnm_openxr_head.npz) | 33,613,623 | `92b12b276fa9612c529ff58ff68847691ba31ec3551f498f8f7e32a5dc544229` |
| [GLR-Small](https://huggingface.co/google/glr-v4/blob/e7139c988ea7c1c6f0fc481fc0a5d7198f0f217a/v4_0/tflite/glr_head_small/model.tflite) | 33,359,088 | `3bc19356b095dd4973e9781c771eb0838787f7dc5c3e1544b56c7670d01cb174` |

- GLR-Small의 [메타데이터](https://huggingface.co/google/glr-v4/blob/e7139c988ea7c1c6f0fc481fc0a5d7198f0f217a/v4_0/tflite/glr_head_small/metadata.json)는 Git 파일 식별값 `2621c1c5ce60144a27a3d795a36561e2c729f731`로 확인했다. 정지 예제는 위 Git 커밋의 [single_image](https://github.com/google/GNM/tree/69a73d4e70c0daacdb2af9e71cc8e52260868781/gnm/prediction/fitter/sample_data/single_image)에서 골랐다.
- 시험 실행기는 [Google AI Edge LiteRT 2.5.0](https://pypi.org/project/ai-edge-litert/2.5.0/)의 `ai_edge_litert-2.5.0-cp314-cp314-win_amd64.whl`이고 SHA-256은 `5f10bf78e3f8e66bc5302e8d904e2328910c4736b07cc1e09caca884b6e31aba`이다. 시험용 격리 공간에서만 사용했다. 프로젝트의 필수 파이썬 패키지로 등록하지 않았다.
- 재현하려면 위 버전과 검증값을 확인하고 [시험 조건](EVIDENCE.md)을 따른다. 공개 입력만으로는 Google 대조 사례와 형상 통계를 재현할 수 있다. 개인 원화는 다른 작업의 필수 입력으로 사용하지 않는다.

## 향후 편입 시 남길 고지

[Apache 2.0 제4절](https://www.apache.org/licenses/LICENSE-2.0)에 따라 해당 작업물이나 수정본을 배포할 때는 라이선스 전문을 제공하고, 수정 파일에는 변경 사실을 명확히 표시한다. 관련 저작권·특허·상표·출처 고지를 보존하며 원 배포본의 NOTICE가 있는 경우 해당 고지도 반영한다. 이 커밋의 트리에서는 별도 NOTICE 파일이 확인되지 않았다.

Google 저장소 [LICENSE 하단](https://github.com/google/GNM/blob/69a73d4e70c0daacdb2af9e71cc8e52260868781/LICENSE#L204-L230)에는 **혀 가동 메시 일부에 대한 MIT 고지**가 별도로 들어 있다. 적용되는 부분을 포함해 배포하면 Salvador Medina의 2022년 저작권과 허가문도 누락하지 않는다. 외부 의존성·색·의상·원화 등의 권리를 이 라이선스로 일괄 판단하지 않는다.

다음은 실제 편입 범위가 확정된 뒤 채우는 기록 형식이다. 방법만 검토했을 때 해당 모델이 Google 자산으로 만들어졌다고 표시하지 않는다.

| 작업별 항목 | 남길 내용 |
|---|---|
| 원 저작물 | Google LLC / GNM Team, 원문 링크, 적용 파일과 버전·해시, 원 저작권과 적용 라이선스 |
| 사용 유형 | 설계 개념 참조, 원본 그대로 사용, 코드 수정, 가중치 추론, 메시·키 전사 중 실제 수행한 것 |
| 산출물 영향 | 실행 시에만 사용했는지, GLB에 형상·리그·텍스처 일부가 들어갔는지, 어떤 부위에 사용했는지 |
| 변경·복구 | 변경한 파일과 내용, 필요한 라이선스와 구성물 고지의 경로, 재설치·검증 절차 |
