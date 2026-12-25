# 자료 대장 · 캐릭터 조형과 판독

2026-12-24 KST · [종합 판단](README.md) · [부위별 적용](PRACTICE.md) · [판정 절차](REVIEW.md) · [공개 저장소 분석](SUA.md)

## 근거를 읽는 법

- 한국어·일본어·영어로 공개된 강의, 작가 제작기, 스튜디오 발표, 기술 문서와 논문을 대조했다. 아래 80개 주 항목은 링크를 찾은 순서 대신 작업 중 참고할 순서로 정리했다. 같은 강사의 영상과 강의문을 별도의 독립 증거로 합산하지 않는다.
- 유튜브 16개 주 항목 중 첫 일곱 개는 제작사 슬라이드 또는 같은 주제의 저자 공개 강의문을 함께 확인했다. 나머지 아홉 개는 제작자가 공개한 설명과 장 구간을 확인한 탐색 안내다. 영상 전체를 재생해 모든 브러시 동작이나 발언을 확인한 것은 아니다. 시각 자료가 필요한 경우 해당 시연 위치를 바로 연다.
- 제작사 발표와 실제 조형 사례를 우선한다. 드로잉·점토 자료는 입체를 읽는 보조 근거로 한정한다. 블로그 한 건의 수치, 교육 상품의 소개 문구, 게임 한 편의 화면 보정을 전체 스타일의 표준으로 승격하지 않는다.
- 접근이 제한된 Blender Studio 강의 본문과 비공개 자료는 배제했다. Blender 공식 매뉴얼은 검색 색인의 공개 본문과 설치본을 구분해 표시했다. 직접 재확인한 항목은 [카메라 재현 실험](REVIEW.md)과 [외부 사례 검토](SUA.md)에 따로 남겼다.
- 제목은 찾아보기 쉽게 한국어로 짧게 표시했다. 강좌·제작물·도판과 코드는 각 권리자에게 속한다. 외부 이미지·작품·원문 강의·소스는 이 문서 묶음에 복제하지 않았다. 규격 문서는 구현 계약의 의미를 확인할 때만 썼다.

## 영상과 자료를 함께 볼 수 있는 강의

| 순번 | 공개 자료 | 확인할 곳 | 실무에 가져올 점과 범위 |
|---:|---|---|---|
| 01 | [아크시스템웍스 · 모토무라 준야, 애니 캐릭터 2편](https://www.youtube.com/watch?v=k899WGcGtIY) | [공식 강좌](https://www.arcsystemworks.jp/academy/)와 [강의 자료](https://docswell.com/s/ASW_Academy/5D2VY6-GG-Modeling) 29~39장 | 사선에서 볼의 바깥선과 입꼬리의 앞뒤 위치를 분리한다. 입꼬리를 한 점에 몰지 않고 폭을 둔다. 세로 웃음과 후방 깊이를 별개로 시험할 근거다. |
| 02 | [아크시스템웍스 · 애니 캐릭터 3편](https://www.youtube.com/watch?v=IbhA_TST70s) | [강의 자료](https://docswell.com/s/ASW_Academy/5D2VY6-GG-Modeling) 40~57장 | 눈 전체 기울기와 눈 바깥쪽의 감김을 구분한다. 정면 외곽을 만드는 능선과 사선 턱선을 분리하고 위·아래에서도 본다. |
| 03 | [아크시스템웍스 · 스키닝을 위한 모델링](https://www.youtube.com/watch?v=Q2nosIqSzbE) | [강의 자료](https://docswell.com/s/ASW_Academy/56JDMV-GG-Skinning) 25~33장, 39장 이후 | 접히는 면과 늘어나는 면의 분할을 다르게 잡고 임시 피벗으로 굽힌다. 단순 평균 가중치와 면 수 증가의 한계를 보인다. 특정 작품의 의도적 면 겹침은 이식하지 않는다. |
| 04 | [Stan Prokopenko · 입술 구조](https://www.youtube.com/watch?v=Xq3aHSuKRyg) | [공개 강의문](https://www.proko.com/course-lesson/how-to-draw-lips-anatomy-and-structure) 중 입을 받치는 곡면과 주요 면 | 입선은 둥근 받침 위에 놓인다. 시점에 따라 입꼬리와 중앙의 상하 관계도 달라 보인다. 드로잉 원리를 조형 점검에만 쓴다. |
| 05 | [Stan Prokopenko · 손의 구조](https://www.youtube.com/watch?v=rJjMiXlq9ns) | [공개 강의문](https://www.proko.com/course-lesson/how-to-draw-hand-bones-anatomy-for-artists/) 중 손바닥과 손가락 | 손바닥의 오목함, 손가락 마디와 물갈퀴 높이 차이, 손끝의 수렴을 손바닥·손등·주먹에서 본다. 실제 비례를 애니 캐릭터의 고정 치수로 삼지 않는다. |
| 06 | [Stan Prokopenko · 발의 입체 구조](https://www.youtube.com/watch?v=EDBwIrAo0do) | [공개 강의문](https://www.proko.com/course-lesson/how-to-draw-feet-with-structure-foot-bone-anatomy/) 중 단순화와 발가락 | 발의 큰 덩어리와 아치, 각 발가락의 차이 및 하중에 따른 자세를 설명한다. 엄지가 반드시 가장 길어야 한다는 판정은 피한다. |
| 07 | [Stan Prokopenko · 몸통의 움직임](https://www.youtube.com/watch?v=0660Fuih7qo) | [공개 강의문](https://www.proko.com/course-lesson/how-to-simplify-the-motion-of-the-torso-the-bean/) 중 기울기·기댐·비틀림 | 흉곽과 골반의 방향과 상대 위치를 따로 읽는다. 기울인 자세에서 양쪽 허리 길이와 중심선 변화를 본다. |

## 유튜브에서 필요한 장면을 찾는 순서

| 순번 | 공개 자료 | 확인할 곳 | 실무에 가져올 점과 범위 |
|---:|---|---|---|
| 08 | [치차 ChiChaArt · Blender 서브컬처 바디](https://www.youtube.com/watch?v=8kg_CpOkoDE&t=35s) | 00:35 몸체 · 23:37 발 · 32:32 손 | 같은 스타일에서 부위별 제작 순서를 비교할 한국어 시연이다. 공개 장 제목으로 위치를 확인했다. |
| 09 | [2AM · Blender 애니 얼굴](https://www.youtube.com/watch?v=uptuXWNWpk0&t=500s) | 00:32 덩어리 · 04:13 면 연결 · 08:20 입 · 10:39 뒤통수 · 14:00 법선 | 눈과 입을 붙일 면을 정한 시점과 명암 작업의 순서를 확인할 수 있다. 장 제목으로 세부 수치나 타사 셰이더의 효과까지 추정하지 않는다. |
| 10 | [Na Merge · 입술·턱·혀·볼 2편](https://www.youtube.com/watch?v=1-I21c7oGh0) | 제작자 설명, 입술 조작 본과 볼 스키닝 | 입술의 조작계와 볼 스키닝을 구분하는 한국어 자료다. 링크에 특정 시간 정보가 없어 장 위치를 추정하지 않았다. |
| 11 | [maisth · Blender 손](https://www.youtube.com/watch?v=QRw7O5JW0HQ&t=457s) | 00:56 손의 덩어리 · 07:37 엄지 · 11:01 마감 | 엄지 배치를 따로 검토하는 단계의 위치를 확인했다. |
| 12 | [TomCAT · Blender 몸체 2편](https://www.youtube.com/watch?v=teV6HmFyGoI&t=2549s) | 42:29 팔꿈치와 무릎의 분할 | 관절이 꺾이는 모양을 본체 모델링 중 확인하는 장이다. |
| 13 | [TomCAT · Blender 손발 3편](https://www.youtube.com/watch?v=ySH7wCj44tc&t=3965s) | 22:57 손등과 루프 · 1:06:05 발의 덩어리 · 1:19:42 발가락 배치와 배율 | 발의 큰 형태를 잡는 단계와 발가락 재배치를 나누어 볼 수 있다. |
| 14 | [hart · ZBrush 손발](https://www.youtube.com/watch?v=aXwjUiBQqFY&t=317s) | 00:47 손 · 03:00 손가락 · 05:17 발가락 · 10:50 몸과 결합 · 26:25 발 조형 | 손가락과 발가락을 서로 다른 단순 도형으로 시작한다. 연결과 마감의 순서를 참고하며 재메시 명령은 채택하지 않는다. |
| 15 | [Blender for 3d printing · 인체 초안](https://www.youtube.com/watch?v=Jt2DfZfmhAg&t=295s) | 03:17 머리 · 04:55 골반 · 06:18 몸통 · 08:29 어깨 | 골반·몸통·어깨를 나누는 순서만 참고한다. 정적 출력 사례라 움직임 보증에 쓸 수 없다. |
| 16 | [CG Cookie · Doris Fiebig, 발 조형 1편](https://www.youtube.com/watch?v=4CqEMcbKUpk) | [2편](https://www.youtube.com/watch?v=PI6fd97_fHU)과 연결되는 네 편의 강좌 안내 | 발목과 발가락, 지지 형태, 재토폴로지까지 이어지는 Blender 시연이다. 구버전 조작과 현재 UI를 구분한다. |

## 얼굴·표정·참조 카메라

| 순번 | 공개 자료 | 확인할 곳 | 실무에 가져올 점과 범위 |
|---:|---|---|---|
| 17 | [아크시스템웍스 · 캐릭터 모델링 발표 원문](https://docswell.com/s/ASW_Academy/5D2VY6-GG-Modeling) | 12~19, 29~39, 45~57장과 법선 부분 | 초안에 임시 뼈를 넣고 대표 자세부터 원화에 맞춘다. 사선 볼 능선과 입꼬리, 턱선을 각기 다룬다. 발표의 영상과 슬라이드는 하나의 근거다. |
| 18 | [Autodesk Softimage 2014 · 입 주변 모델링](https://download.autodesk.com/global/docs/softimage2014/en_us/userguide/files/face_modeling_ModelingtheMouthArea.htm) | 입술·입꼬리와 단면선 | 닫힌 상태의 미세한 꺾임이 개구 시 커질 수 있다. 입꼬리의 두께, 면 흐름, 기준선 위치를 점검한다. 오래된 특정 얼굴 리그의 절대 배치 조건은 제외한다. |
| 19 | [모리 · Blender 얼굴 다듬기](https://mmorley.hatenablog.com/entry/blendercharacter04) | 1~3, 9~11단계 | 턱 윤곽과 볼을 앞·옆에서 확인하고 입꼬리의 작은 단면을 관리한다. 개인 미형 취향은 원화보다 우선하지 않는다. |
| 20 | [FUJIKAWA · Blender 구강 내부](https://note.com/j_fujikawa/n/ne4b8f7819e61?hl=en) | 입술 안쪽 연결과 가림 처리 | 입술의 경계를 출발점으로 구강 주머니를 잇고 가린 부분을 분리해 본다. 치열·혀가 보일 범위에 따라 단순화한다. |
| 21 | [CGbox · Blender 입의 제작](https://cgbox.jp/2022/03/05/blender_mouth/) | 입 주변 조작 본과 위치 추종 | 중앙 위·아래와 좌우 입꼬리, 그 사이를 따라가는 움직임을 구분한다. 예시의 보간 비율은 대상에 맞게 다시 잡는다. |
| 22 | [CGWORLD · IVR 모델링 발표](https://cgworld.jp/feature/201812-cgwcc01-ivr.html) | 얼굴과 체형, 손가락 시연 | 얼굴과 최소 흉상을 병행해 균형을 맞추고 표현 빈도에 맞춰 면을 배분한다. 손가락은 굽혀 보며 조정한다. |
| 23 | [CGWORLD · 아이돌 공연 표정 제작](https://cgworld.jp/feature/201906-utapri-sgk03-2.html) | 공정 2~7, 시선과 입·눈꺼풀 및 샷별 보정 | 시선과 입 모양, 눈꺼풀, 표현선을 차례로 확인한다. 컷 리그가 자유 시점에서도 성립한다고 간주하지 않는다. |
| 24 | [CGWORLD · 여러 애니메이션 제작사의 모델링 비교](https://cgworld.jp/feature/202002-atsuc2019-03-2.html) | 오렌지의 화면 합성, 산지겐의 검토 기록 | 3D 위치에 2D 입을 합성하는 사례와 검토 이력 재사용 사례가 있다. 전자는 영상용, 후자는 공정 재사용 대상으로 분리한다. |
| 25 | [大怪獣ささやん · 애니 입 실험](https://note.com/yan3dcg/n/n369f8d10c41e) | Blender 드로잉 순서와 독립된 얼굴 부속 | 얼굴 바탕과 눈·입을 따로 편집할 자유가 생긴다. 표시 순서에 의존하므로 표준 GLB의 외관 보증에 쓰지 않는다. |
| 26 | [Jonathan Phillips · 실사 초상 제작](https://80.lv/articles/the-process-of-recreating-jean-michel-basquiat-in-zbrush-ue5) | 레퍼런스와 닮음 검토 | 여러 각도를 모으고 시점·원근 차이를 판별하며 같은 기준에 되돌아가 확인한다. |
| 27 | [Marius Pörsel · 실사 인물 조형](https://80.lv/articles/creating-a-3d-portrait-of-chris-hemsworth-in-zbrush-maya) | 참조 선정 및 눈·입과 두상 | 연령·표정·카메라가 다른 사진을 조합할 때 생기는 혼선을 경계한다. 큰 비례부터 잡고 특성을 더한다. |
| 28 | [Flavia Rodriguez Heinlein · 초상 카메라와 조명](https://80.lv/articles/christian-bale-s-portrait-imagined-in-3d-with-zbrush) | 정면·측면·사선 자료 선택 | 같은 날의 대표 세 방향과 같은 각도의 다른 빛을 구분한다. 조명 차이를 표면 깊이로 오인하지 않는 대조에 쓴다. |
| 29 | [Thunder Cloud Studio · 얼굴 면 흐름](https://thundercloudstudio.artstation.com/blog/AgRyn/modeling-guide-to-face-topology) | 표정 요구에 따른 루프 배분과 작업 순서 | 표정 범위에 따라 눈과 입 주변의 구조를 정한다. 특정 망의 엣지 수가 모양을 보증하지 않는다. |
| 30 | [Speech Graphics · 얼굴 리깅 지침](https://docs.speech-graphics.com/en/sgx/4.2/rigging) | 입술·턱·혀의 분리 제어와 이차 움직임 | 분리해 조작할 곳과 함께 따라가야 하는 곳을 표정별로 정한다. 특정 솔루션용 본 수와 영향 수는 적용하지 않는다. |

## 손과 발의 덩어리, 연결, 동작

| 순번 | 공개 자료 | 확인할 곳 | 실무에 가져올 점과 범위 |
|---:|---|---|---|
| 31 | [CGWORLD · 카미카제동화 손 조형 공개 강좌](https://cgworld.jp/article/idolish7.html) | 가토 모델러의 손 제작 시연과 단계별 도해 | 각 캐릭터의 손 비례를 달리한다. 손등과 손바닥 덩어리, 기준 손가락, 다른 손가락과 엄지의 배치를 먼저 맞춘 뒤 연결부를 세분한다. |
| 32 | [AnimSchool · Charles Ellison의 ZBrush 손](https://blog.animschool.edu/2023/02/13/sculpting-the-hand-in-zbrush/) | 손바닥에서 다섯 손가락까지 | 손바닥이 손가락을 만나는 쐐기와 마디의 꺾임을 관찰한다. 글의 손가락 길이 설명에는 같은 손가락 이름이 반복돼 길이 비교 근거에서 제외했다. |
| 33 | [Andrew Joseph Keith · 손 제스처 조각](https://www.proko.com/course-lesson/simplifying-hand-sculptures) | 가운데 세 손가락을 묶는 점토 초안 | 빠른 손짓에서 검지·중지·약지를 먼저 한 덩어리로 읽고 엄지와 소지를 분리한다. 원래 메시를 실제로 합칠 필요가 없다. |
| 34 | [Titouan Olive · 3D 손 조각](https://www.creativebloq.com/3d-world/how-sculpt-detailed-3d-hand-21410804) | 03 엄지 수정 및 손목·마디 단계 | 엄지를 마스크로 따로 돌리고 손톱 면을 일찍 잡아 방향을 확인한다. 표면 주름은 이후에 더한다. |
| 35 | [しぐにゃも · Blender 발 모델링](https://signyamo.blog/3d_foot/) | 발가락 분기, 足の裏を作る 단락 | 엄지 쪽 발볼·새끼 쪽 발볼·뒤꿈치를 잡고 아치를 조절한 뒤 평면과 대조한다. 예시 망의 분할 수는 고정하지 않는다. |
| 36 | [LITA · Blender 발 작업 기록](https://note.com/litaruismart/n/n9fa3ef449486) | 발꿈치, 엄지와 나머지, 발등, 아치 | 옆면에서 바닥과 뜬 부분을 보고 큰 발가락과 작은 쪽 두께를 분리했다. 개인 작업 사례다. |
| 37 | [Frame Sixty · Re:Form 발 조형](https://reformsculpt.com/blog/how-to-sculpt-feet) | 1~4단계와 좌우에서 본 발 | 발볼과 낮은 발끝 덩어리를 먼저 만들고 나중에 나눈다. 제품사 글이라 유일한 근거로 쓰지 않고 조형 순서만 대조했다. |
| 38 | [Ryan Darling · ZBrush 발 연구](https://www.darling3d.com/zbp-chapter-4) | 4장 공개 개요와 [작품 설명](https://www.darling3d.com/male-head-bust-classical-style-copy) | 형태가 드러나는 기준점과 하중 이동을 구분한다. 유료 본문이나 예제 파일은 검토 근거로 세지 않았다. |
| 39 | [Reallusion Magazine · Blender에서 소품을 잡는 손](https://magazine.reallusion.com/2024/05/24/posing-john-costantine-as-a-3d-multiversus-character-for-blender/) | 소품의 각도와 주 사용 시점 | 물건과 손을 함께 조정한다. 대표 카메라에서 먼저 읽고 회전시켜 다른 시점도 살핀다. 특정 게임의 구도를 전체 검수의 대체물로 삼지 않는다. |

## 몸통과 가동에 대한 제작자 설명

| 순번 | 공개 자료 | 확인할 곳 | 실무에 가져올 점과 범위 |
|---:|---|---|---|
| 40 | [Andrew Joseph Keith · 흉곽 조각](https://www.proko.com/course-lesson/how-to-sculpt-the-rib-cage) | 공개 강의 개요 | 흉곽을 달걀형으로 시작해 방향과 큰 부피를 잡는다. 흉곽 아래가 항상 타원이어야 한다는 의미는 없다. |
| 41 | [Proko · 인체의 단순한 덩어리](https://www.proko.com/course-lesson/mannequinization-structure-of-the-human-body) | 골반과 흉곽의 모형화 | 골반은 둥근 상자, 흉곽은 아래가 넓은 덩어리로 읽는다. 단면 위치와 면의 방향을 설명하는 틀로 쓴다. |
| 42 | [80 Level · 2D 콘셉트에서 게임 캐릭터까지](https://80.lv/articles/game-character-production-from-a-2d-concept) | Silhouette 단락 | 기존 신체를 바탕으로 큰 물체와 의복의 외곽을 먼저 확보한다. 실제 의복 제작 방식과 그림의 차이는 작업 중 재조정한다. |
| 43 | [Kristina Bazuichenko · 스타일 캐릭터 제작](https://80.lv/articles/stylized-character-design-study) | 기본망에 원화 중첩 | 선택한 실루엣에 맞춰 기본 몸체의 비례를 바꾼 사례다. 특정 프로그램이나 그 몸체의 재사용 권리를 전제하지 않는다. |
| 44 | [아크시스템웍스 · 관절과 스키닝 발표 원문](https://docswell.com/s/ASW_Academy/56JDMV-GG-Skinning) | 관절 안팎 분할, 31~33장 임시 회전축 | 축을 바꿔 굽혀 보며 망과 회전축부터 맞춘다. 강의에서 제시한 여러 대안 중 실제 관절에 맞는 것만 고른다. |
| 45 | [Rigging Dojo · Tim Coleman 인터뷰](https://www.riggingdojo.com/2012/01/31/rigging-dojo-interview-rigging-the-amazing-spider-man-with-character-td-tim-coleman/) | 자세에서 조각하는 방법과 가동범위 영상 | 같은 동작을 여러 방향에서 반복 촬영하고 문제가 드러난 프레임을 기록한다. 포즈 보정은 기본형과 분리한다. |
| 46 | [Rigging Dojo · Stephanie Wagner 인터뷰](https://www.riggingdojo.com/2017/05/08/get-know-stephanie-wagner-rigging-td-mpc/) | 기본 자세와 모델러 피드백 | 조금 구부린 팔다리와 손가락을 선호한 이유를 읽었다. 작업상 A·T 자세와 실제 사용 자세의 역할을 구분한다. |
| 47 | [Rigging Dojo · Sergi Caballer 인터뷰](https://www.riggingdojo.com/2016/02/13/interview-with-character-td-sergi-caballer/) | 몸체와 얼굴 리그 | 두상을 따라 움직이는 제어면을 둬 애니메이터가 부피와 관통을 매번 해결할 부담을 낮춘다. 결과를 GLB에서 표현할 방법은 별도로 정한다. |
| 48 | [Animation Mentor · Anthony Wong의 포즈 강의](https://www.animationmentor.com/blog/tutorial-building-appealing-character-poses-for-animation/?et_blog=) | 단일 장면으로 읽는 자세와 손 | 동작을 멈춘 순간의 선, 표정, 손과 몸이 만드는 빈 공간을 확인한다. 모델 결함과 연기 의도의 차이를 구분한다. |

## 구현과 성공 판정의 근거

| 순번 | 공개 자료 | 확인할 곳 | 실무에 가져올 점과 범위 |
|---:|---|---|---|
| 49 | [Paul Rademacher · View-Dependent Geometry, SIGGRAPH 1999](https://www.cs.princeton.edu/courses/archive/fall00/cs597b/papers/rademacher99.pdf#page=1) | 그림의 구도별 불일치와 시점별 변형 | 여러 그림의 보정이 고정된 3차원 형상 하나와 맞지 않을 수 있다. 자유 회전 인계본에 카메라 종속 변형을 강제할 근거는 없다. |
| 50 | [R. K. Mantiuk 등 · 화질 비교 연구](https://www.cst.cam.ac.uk/~rkm38/pdfs/mantiuk12cfms.pdf#page=3) | 실험 방법과 관찰자·반복 구분 | 동일 조건 쌍대 비교 설계를 참조한다. 아래 D3D 제안은 동률과 보류도 기록하며 이 논문의 강제 선택 실험을 재현한 사용자 연구가 아니다. |
| 51 | [Sorkine·Alexa · 국소 강성 보존 표면 편집](https://igl.ethz.ch/projects/ARAP/) | 고정점과 조작점, [논문](https://igl.ethz.ch/projects/ARAP/arap_web.pdf) | 이동하지 않을 영역을 고정하고 국소적인 형태 손실을 줄이는 접근이다. 늘어남이 필요한 관절이나 표정에는 고정 강성이 지나칠 수 있다. |
| 52 | [Sorkine 등 · 라플라시안 표면 편집](https://www.cs.jhu.edu/~misha/Fall07/Papers/Sorkine04.pdf#page=2) | 주변과의 상대적 위치, 경계 연결 | 넓은 영역을 옮겨도 주변 형상 정보를 남기는 방향을 참고한다. 단순 이웃 평균과 같은 연산으로 부르지 않는다. |
| 53 | [Pixar · Sculpt Processing for Character Rigging](https://graphics.pixar.com/library/SculptXfer/paper.pdf#page=1) | 자세별 조형 이전, 얽힌 표면의 복원과 완화 | 기본 자세와 특정 자세에서의 잔여 보정을 분리한다. 논문을 읽었고 제작사 도구를 가져오지 않았다. |
| 54 | [Pixar · Acting with Contact](https://graphics.pixar.com/library/CartoonCollision/paper.pdf#page=1) | 접촉을 연기의 일부로 다루는 사례 | 손과 소품이 맞닿아야 하는 경우에 떠 있는 오류도 검사한다. 충돌체 전체에 예외를 주지 않는다. |
| 55 | [Walt Disney Animation Studios · A Hybrid Approach to Facial Rigging](https://media.disneyanimation.com/uploads/production/publication_asset/52/asset/hybridFacialTalk.pdf#page=1) | 도식 2·4·5, 변형과 자세별 보정 | 얼굴 동작 단위의 결합과 최종 모양 보정을 구분한다. D3D의 기본형·단독 키·혼합 키 판독에 참고한다. |
| 56 | [Khronos · glTF 모프 가중치](https://github.com/KhronosGroup/glTF-Tutorials/blob/main/gltfTutorial/gltfTutorial_018_MorphTargets.md) | 기준 속성과 가중 변위 합산 | 표정 이름만 비교하지 않고 기준 상태와 중간 가중치에서 위치와 법선 변위를 읽는다. |
| 57 | [VRM Consortium · 표정 사양](https://github.com/vrm-c/vrm-specification/blob/master/specification/VRMC_vrm-1.0/expressions.md) | 기본 표정, 사용자 표정, 모프 바인딩 | VRM의 표정 이름과 실제 메시별 모프의 차이를 확인한다. 일반 GLB에 VRM 동작이 붙는다고 보지 않는다. |
| 58 | [VRM Consortium · 스프링 본](https://github.com/vrm-c/vrm-specification/blob/master/specification/VRMC_springBone-1.0/README.md) | 체인 및 충돌체 | 선언된 보조 움직임을 지원하는 재생기에서 확인할 부분과 저장한 클립을 구분한다. |
| 59 | [Blender 5.2 · 셰이프 키 패널](https://docs.blender.org/manual/ko/5.2/animation/shape_keys/shape_keys_panel.html) | 공식 문서 발췌와 로컬 속성 점검 | 상대 키의 기준과 정점 그룹을 확인한다. 마스크를 설정한 모프가 내보내기 후에도 동일한지 검사한다. |
| 60 | [Blender · 비례 편집](https://docs.blender.org/manual/en/latest/editors/3dview/controls/proportional_editing.html?highlight=proportional) | 공식 문서 공개 발췌 | 영향 반경과 연결 기반 선택을 구분한다. 턱과 목처럼 실제로 이어진 부위는 연결 조건 하나로 분리되지 않는다. |
| 61 | [Blender 5.2 · 뷰포트 음영](https://docs.blender.org/manual/en/5.2/editors/3dview/display/shading.html) | 공식 문서 공개 발췌 | 큰 덩어리, 재질과 조명 영향을 구분해 본다. 작업 화면의 표시를 인계 GLB의 결과로 보지 않는다. |
| 62 | [Blender 5.2 · glTF 입출력](https://docs.blender.org/manual/en/5.2/addons/scene_gltf2.html) | 공식 문서 공개 발췌, 애니메이션 항목 | 셰이프 키와 본 변환의 출력, 드라이버를 사용할 때의 제약을 확인한다. 인계본의 실제 배열과 재생을 우선한다. |
| 63 | [Blender 5.2 · 카메라와 투영](https://docs.blender.org/manual/id/5.2/render/cameras.html) | 공식 문서 공개 발췌와 설치본 대조 | 정투영 배율과 원근 촬영의 거리·시야각을 분리한다. 호스트 5.2.1 LTS의 카메라와 프로젝트의 투영식을 별도로 대조했다. |

## 형태를 지지하는 기준점과 단면

| 순번 | 공개 자료 | 확인할 곳 | 실무에 가져올 점과 범위 |
|---:|---|---|---|
| 64 | [Anatomy for Sculptors · 두상 초안](https://anatomy4sculptors.com/blog/forming-the-head-simple-to-complex/) | 두 수준의 블록아웃과 기준선 | 머리 전체, 광대와 코의 면, 입과 턱을 순서대로 잡고 나중에 안쪽의 작은 면을 넣는다. |
| 65 | [Anatomy for Sculptors · 두개 구조](https://anatomy4sculptors.com/blog/skull-anatomy-for-artists/) | 머리 양옆과 광대, 위턱 | 머리의 가장 넓은 위치와 중안면의 가장 넓은 위치를 분리한다. 실제 해부를 스타일의 미용 기준으로 사용하지 않는다. |
| 66 | [KeenTools · FaceBuilder 제작사 안내](https://medium.com/keentools/facebuilder-tutorial-bf2ef4465970) | Pinning a model | 사진에서 명확한 눈·입 양끝과 코 등으로 먼저 위치를 잡는 사례다. Nuke용 안내이며 얼굴을 맞추는 개념만 참고한다. |
| 67 | [Faceit · 기준점 배치](https://faceit-doc.readthedocs.io/en/latest/landmarks/) | Prepare Projection, Final Landmark Placement, [리깅 설명](https://faceit-doc.readthedocs.io/en/latest/rigging/) | 정면 투영 후 시점을 돌려 턱, 입술, 눈꺼풀 안쪽 위치를 보정한다. 특정 애드온을 필수로 삼지 않는다. |
| 68 | [Qu 등 · 시점에 따른 얼굴 외곽 대응](https://publica-rest.fraunhofer.de/server/api/core/bitstreams/336440b1-0c3e-4669-83f0-4a2ab0cdbf24/content#page=1) | Adaptive Contour Fitting, 초록·방법 | 후보 윤곽점을 지정하고 자세에 따라 대응을 바꾸는 연구다. 사진 얼굴의 자동 검출 성능을 만화 얼굴에 가정하지 않는다. |
| 69 | [Patrik Huber · eos 사례](https://github.com/patrikhuber/eos/blob/master/examples/fit-model.cpp) | fit-model.cpp의 고정점 매핑과 외곽, 가림 경계 대응 | 같은 점의 좌표 대응과 보이는 윤곽의 후보 선택을 나눌 수 있다. 코드·학습 모델을 내려받아 적용하지 않았다. |
| 70 | [Bessmeltsev 등 · 만화 그림의 입체 바탕](https://www.cs.ubc.ca/labs/imager/tr/2015/Canvases/) | Modeling Character Canvases from Cartoon Drawings, 과정 도해 | 골격과 부위별 외곽에 큰 덩어리를 맞추는 방식이다. 겹침에 의한 모순을 부위별로 나눈다. |
| 71 | [ArtiSketch · 여러 구도의 관절형 스케치](https://zoharl3.github.io/publ/ArtiSketch.pdf#page=1) | Figure 1과 초록 | 서로 다른 자세부터 골격으로 대응시킨다. 포즈 차이를 하나의 정적 외피로 잡아당기지 않는다. |
| 72 | [MIT · 영상 기반 시각 외피](https://publications.csail.mit.edu/lcs/pubs/pdf/MIT-LCS-TR-780.pdf#page=4) | 형태 복원과 실루엣 교집합의 한계 | 외곽으로 허용 부피를 좁혀도 안쪽 함몰과 가려진 형태가 남는다. |
| 73 | [Carnegie Mellon · 지지함수 설명](https://www.andrew.cmu.edu/user/gc0v/webpub/cut.pdf#page=18) | 부록 A, 지지함수의 정의와 성질 | 양수 조합의 최댓값 관계에서 수평 정투영의 중간 방향 외곽 범위를 유도했다. 실제 부등식과 실험은 이 조사에 속한다. |
| 74 | [Gardner 등 · 불확실한 방향 표본에서 형태 복원](https://faculty.gardner.wwu.edu/GKMExtendedversion.pdf#page=1) | Convergence of Algorithms for Reconstructing Convex Bodies and Directional Measures, 서론 | 유한 방향에서 관측한 지지값에 오차가 있을 때의 복원 연구다. 데이터가 적은 이번 사례의 정확도를 보증하지 않는다. |
| 75 | [MakeHuman Community · MPFB 기본망](https://static.makehumancommunity.org/mpfb/docs/assets/concept_basemesh_and_helpers.html) | 기본망과 보조 구조 | 피부를 구성하는 부분과 관절용 보조 형상 등의 역할을 구별한다. 작업별로 원래 정점 대응부터 검사한다. |
| 76 | [MakeHuman Community · 변위 형식](https://github.com/makehumancommunity/mpfb2/blob/master/docs/fileformats/target.md) | Vertex Data 및 [고정판 자산 조건](https://github.com/makehumancommunity/mpfb2/blob/232321450cb8f1090efb30dd70465c6749dc94d6/LICENSE.md) | 연결이 같은 원본의 정점 번호와 이동값을 대조한다. [48개 자료의 해시와 범위](MPFB-fields.csv)를 별도 보존했다. MPFB 코드와 자산에 적용되는 조건은 구분한다. |
| 77 | [FLAME · 표정과 자세를 분리한 3D 두상 모델](https://flame.is.tue.mpg.de/) | 공식 개요와 매개변수 시각화 소개 | 형상·자세·표정을 분리하는 접근을 참고했다. 실제 사람의 통계 모형을 애니메이션의 이상적인 얼굴로 삼지 않으며 모델을 내려받거나 사용하지 않았다. |
| 78 | [Pablander · 기본 덩어리](https://www.pablander.academy/newsletter/the-importance-of-blocking-your-ideas-first) | 낮은 해상도의 형태와 전환부 | 장식과 작은 세부가 없을 때 큰 형태를 여러 각도에서 읽고 부위 사이 전환을 다음 단계에서 다룬다. |
| 79 | [McNeel · Rhino Zebra](https://docs.mcneel.com/rhino/8/help/en-us/commands/zebra.htm) | 줄무늬의 꺾임과 회전 | 연결 부위에서 반사선이 끊어지거나 갑자기 꺾이는 성질을 참고한다. 매끄러운 설계 표면과 얼굴 삼각망의 차이를 구분한다. |
| 80 | [Autodesk Alias · 표면 판독](https://help.autodesk.com/cloudhelp/2025/ENU/Alias-Reference/files/Visualization-menu/GUID-9827166C-1FEC-4C74-A41D-DA808D5EA511.html) | Curvature Evaluation과 Iso Angle | 형상과 조명 방향의 변화를 진단하는 사례다. 작업용 검사 사본에서만 보조로 활용할 수 있다. |

## 해석이 갈린 항목

- **표정용 입술**. 아크시스템웍스와 Autodesk는 움직일 입꼬리의 구조를 다룬다. 모리의 작업기는 정면에서 보이는 입 끝의 섬세한 모양을 다룬다. 화면에 보일 선을 가늘게 정리하더라도 그 선을 지지하는 면과 입 안쪽 경계에는 변형할 공간이 필요하다.
- **기준 자세**. 관절을 쉽게 선택하는 자세, 원화를 대표하는 자세, 실제 동작의 극점은 역할이 다르다. 어느 한 자세로 모두 검수하지 않는다.
- **한 장면과 독립 모델**. 2D 합성과 시점별 리그는 특정 화면의 완성도를 높인다. 범용 GLB에서는 카메라 의존 기능을 끈 기본 상태가 먼저 성립하는지 본다.
- **작업자 판독과 자동 계측**. 쌍대 비교 연구는 관찰을 설계하는 참고자료다. 같은 작업자나 같은 AI의 재판독을 독립 평가자 여러 명으로 집계하지 않는다.
