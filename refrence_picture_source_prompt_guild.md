\## 설명



이 프롬프트는 AI의 3D 블랜더로 인물을 만들때 사용하는 레퍼런스를 생성하는 프롬프트이다. Google Flow를 사용하면 매우 우수한 품질을 얻을수 있다. 사용법은 \[ ]안에 장르 / 출연작 / 이름을 적으면 됨. (고도화판: 사전 웹 검색으로 공식 외형 명세를 검증한 뒤 직교 투영 도면 2장을 생성. 수인·판타지·로봇 등 특수 종족은 파츠 소켓 분리 규칙 적용)



\## 영문 프롬프트



```

=== TARGET SUBJECT ===

\- Genre / Source Work / Name: \[Kemonomimi Horse-Girl Idol / Umamusume: Pretty Derby / Smart Falcon]



=== STEP 1: MANDATORY WEB SEARCH \& CANONICAL VISUAL VERIFICATION (EXECUTE FIRST) ===

Before invoking the image generation tool, you MUST execute a web search on the 'TARGET SUBJECT' above to verify official character setting sheets, wiki profiles, and canonical full-body artwork. (Exception: skip web search ONLY if Source Work is explicitly labeled 'Original', and rely on the provided description instead.)

Do NOT rely on unverified memory or guess missing details. Based on the search results, briefly compile and output a 'Verified Visual Spec' in text covering these 4 items first:

1\. Head, Hair \& Asymmetric Details: Exact hair color, bangs/back-hair structure, eye color, headwear/ribbons, and exact placement (including left/right asymmetry) of animal ears, horns, or mechanical head parts.

2\. Default Costume / Exterior Armor (Front \& Back): Primary/secondary color palette, garment layers or armor plating, footwear, and back-view design structure.

3\. Canonical Physique \& Scale: Official height (if documented), head-to-body ratio, silhouette volume, and any non-human skeletal traits.

4\. Special Appendages \& Root Locations: Presence, shape, and exact anatomical attachment roots of wings, tails, horns, animal ears, or dorsal packs.



=== STEP 2: GENERATE 2 ORTHOGRAPHIC 3D MODELING REFERENCE SHEETS ===

Strictly locking in every visual detail from the 'Verified Visual Spec' compiled in Step 1, generate 2 separate high-resolution technical 3D modeling reference sheets for Blender/CAD.

\- Global CAD Specifications: True orthographic projection (zero perspective distortion, flat telephoto focal length), clean solid off-white background, symmetrical A-pose (arms straight at 45 degrees downward, legs straight shoulder-width apart), and matching horizontal proportion alignment guidelines across key landmarks (crown, shoulders, chest, pelvis, knees, soles) at an identical scale across both sheets.



=== SPECIAL ANATOMY (FANTASY / BEASTMAN) \& MECHA ADAPTATION RULES ===

If the verified 'TARGET SUBJECT' features non-human anatomy or mechanical armor, apply these structural CAD rules:

1\. Core Skeletal \& Frame Proportions: Preserve verified non-human limb and skull geometry (such as beastman digitigrade legs, muzzle bone structure, fantasy proportions, or robotic joint axes) consistently across both sheets.

2\. Non-Occluding Appendage Sockets (Horns, Wings, Animal Ears, Tails): In Sheet 1 Full-Body views, depict all verified horns, wings, animal ears, and tails cleanly in symmetrical, non-occluding positions. In Sheet 1 Hairless Head views and Sheet 2 Gray Mannequin views, detach hair, headwear, horns, animal ears, wings, and tails so the cranium, scapula, spine, and pelvis contours remain completely unobstructed, marking their verified root attachment locations with clean mechanical circular ball-socket mounting ports.

3\. Robotic / Mecha Subjects: If the target is a robot, android, or mech, render Sheet 1 with complete verified exterior armor plating and a bare cranial head casing (antennae/crests detached), and render Sheet 2 as the unarmored matte neutral-gray inner articulated endo-frame proxy sharing exact joint centers.



=== SHEET 1 OF 2: VERIFIED CHARACTER TURNAROUND \& BALD HEAD BASE MESH ===

\- Subject Fidelity: Strictly render the verified canonical appearance (costume or outer armor, colors, hairstyle, head-to-body ratio, silhouette volume, and species traits) confirmed in Step 1 for the 'TARGET SUBJECT'.

\- Left Main Panel (Full-Body 4-View): Symmetrical A-pose orthographic Front view, Right Side profile view, and Back view aligned horizontally, plus a true vertical Top-Down (overhead) view placed cleanly in the upper margin.

\- Right Sub-Panel (Hairless Head Base 4-View): Enlarged bald head base mesh (all hair, headwear, accessories, animal ears, horns, and external crests removed to expose clean cranium curvature, jawline, facial planes, and neck cylinder, with circular attachment socket markers at verified ear/horn roots) shown in aligned orthographic Front, Right Side, Back, and Top-Down views.

\- Rendering Style: Crisp, clean, high-detail production model sheet with accurate structural and costume construction lines.



=== SHEET 2 OF 2: ARTICULATED GRAY PROPORTION MANNEQUIN (BASE BODY) ===

\- Subject Fidelity: A technical articulated ball-jointed artist's proportion mannequin (or inner mechanical frame proxy) matching the exact verified height, head-to-body ratio, limb lengths, torso/pelvis volumes, and skeletal structure of the 'TARGET SUBJECT' shown in Sheet 1.

\- Layout (Full-Body 4-View): Unclothed, unarmored, hairless base dummy in the exact same symmetrical A-pose and horizontal guideline scale as Sheet 1, with detachable wings, tails, and horns replaced by clean mechanical mounting sockets, showing orthographic Front view, Right Side view, Back view, and vertical Top-Down view.

\- Material \& Lighting: Studio product photography of a physical 3D-printed matte neutral gray resin industrial CAD mannequin. Featureless smooth non-skin polymer surface with zero skin texture and zero sexualized anatomical details, showcasing clearly defined mechanical spherical ball-and-socket joints at the neck, shoulders, elbows, wrists, chest-waist segmentation, hips, knees, ankles, and appendage socket ports, lit with soft studio ambient occlusion to read 3D surface curvature clearly.

```



\## 한글 프롬프트



```

=== 대상 설정 (TARGET) ===

\- 장르 / 출연작 / 이름: \[서브컬처 경주마 수인 / 우마무스메 프리티 더비 / 스마트 팔콘]



=== 1단계: 사전 웹 검색 및 공식 외형 명세 검증 (필수 선행 과정) ===

이미지 생성 도구를 호출하기 전에 반드시 위 '대상 설정' 캐릭터에 대해 웹 검색을 먼저 실행하여 공식 설정화, 캐릭터 위키, 공식 전신 스탠딩 일러스트를 확인하세요. (단, 출연작이 '오리지널'로 명시된 자작 캐릭터인 경우에만 웹 검색을 생략하고 입력된 외형 설명을 따릅니다.)

불확실한 기억에 의존해 색상이나 복장을 임의로 지어내지 말고, 검색으로 확인한 사실만을 바탕으로 아래 4가지 '검증된 외형 명세'를 텍스트로 먼저 간결하게 출력하세요.

1\. 두상·헤어 및 비대칭 장식: 정확한 머리색, 앞머리·뒷머리·묶음 구조, 눈동자 색, 모자·리본 등 머리 장식과 동물 귀·뿔·헤드 파츠의 정확한 위치(좌우 비대칭 위치 포함).

2\. 공식 기본 의상 / 외부 장갑 (전면·후면): 메인·보조 컬러 팔레트, 상·하의 레이어드 또는 외부 장갑 구조, 신발 형태, 등·후면 의상 구조.

3\. 공식 신장 및 체형 비례: 공식 프로필 키(확인 가능한 경우), 고유 등신대(Head-to-body ratio), 체형 실루엣 볼륨 및 비인간 특수 골격 여부.

4\. 특수 파츠 및 결합 기저부: 동물 귀, 꼬리, 날개, 뿔, 메카닉 백팩 등의 유무와 신체 부착 기저부 위치.



=== 2단계: 검증된 명세 기반 직교 투영 3D 모델링 도면 2장 생성 ===

1단계에서 확정된 '검증된 외형 명세'의 세부 시각 묘사를 누락 없이 그대로 반영하여, 블렌더(Blender) 및 3D CAD 폴리곤 모델링용 직교 투영(Orthographic projection) 기술 레퍼런스 도면 2장을 각각 분리된 개별 이미지로 생성해 주세요.

\- 공통 도면 규격: 카메라 원근 왜곡이 없는 평행 투영 뷰, 밝은 단색 오프화이트 배경, 좌우 대칭 표준 A-포즈(양팔 45도 하향 직선, 다리 어깨너비 직립), 정수리·어깨·가슴·골반·무릎·발바닥 높이를 가로로 맞춰 주는 은은한 수평 비례 정렬 보조선(Horizontal alignment guidelines)을 두 시트에 동일한 스케일로 적용.



=== 특수 종족(판타지·수인) 및 로봇·메카닉 구조 처리 규칙 ===

1단계에서 확인된 '대상 설정' 캐릭터에 비인간 신체 구조나 메카닉 장갑이 포함된 경우 아래 조형 규칙을 적용합니다.

1\. 고유 골격 유지: 수인의 역관절 다리·동물형 주둥이 골격, 판타지 종족의 특수 체형 비례, 로봇의 관절 축 비율 등 확인된 기본 골격은 두 시트 모두 동일하게 유지합니다.

2\. 외장 파츠 소켓 분리(뿔·날개·동물 귀·꼬리 등): 시야를 가리는 부착형 파츠는 '시트 1의 전신 4뷰'에서는 검색으로 확인된 공식 디자인대로 온전히 표현하되, '시트 1의 두상 베이스 4뷰'와 '시트 2의 마네킹 소체 4뷰'에서는 파츠 본체를 분리·제거하고 정확한 결합 위치(두개골, 견갑골/등, 천골/꼬리뼈 등)에 소형 원형 결합 소켓 포트(Circular attachment socket port)만 표시하여 측면·후면 체형 윤곽이 가려지지 않게 합니다.

3\. 로봇·안드로이드·메카닉 치환: 대상이 로봇이나 메카닉일 경우, '시트 1'은 검증된 외부 장갑(Outer armor shell)이 장착된 완성형 외관과 안테나·장식을 제거한 기본 헤드 케이싱 도면으로 구성하고, '시트 2'는 외부 장갑판을 탈거한 동일 비례의 무광 회색 내부 관절 프레임(Inner articulated frame proxy) 도면으로 표현합니다.



=== 시트 1: 검증된 완성형 캐릭터 및 두상 베이스 메쉬 도면 (1장) ===

\- 대상 반영: 1단계 웹 검색으로 확정된 '대상 설정' 캐릭터의 공식 기본 외형(의상 또는 외부 장갑, 색상 배색, 헤어스타일, 고유 등신대 및 체형 비례, 종족 고유 파츠)을 정확히 반영.

\- 좌측 메인 구역 (전신 4뷰): 전신 A-포즈의 정면도(Front), 우측면도(Right Side), 후면도(Back)를 수평 정렬선 위에 나란히 배치하고, 상단 여백에 정수리 위에서 수직으로 내려다본 전신 상면도(Top-down overhead view)를 배치.

\- 우측 보조 구역 (두상 베이스 메쉬 4뷰): 머리카락, 모자·투구, 머리 장식, 동물 귀, 뿔, 헤드 안테나 등 외부 부착물을 제거하여 두개골 곡면·턱선·목 원통(또는 기본 헤드 유닛) 형상이 명확히 드러난 민머리 두상 베이스의 정면·우측면·후면·상면도 4뷰를 정렬 배치하고, 제거된 귀·뿔 등의 검증된 기저부는 원형 소켓 마커로 표시.

\- 스타일: 선명한 외곽선, 왜곡 없는 정밀한 의상·파츠 구조 디테일, 고해상도 공식 설정화 스타일의 기술 턴어라운드 시트.



=== 시트 2: 동일 비례 3D 조형용 구체관절 마네킹 소체 도면 (1장) ===

\- 대상 반영: 1단계에서 검증된 '대상 설정' 캐릭터 및 '시트 1'의 전신과 신장, 등신대(Head-to-body ratio), 사지 길이, 흉곽·골반 볼륨, 특수 골격 비율이 일치하는 3D 조형용 구체관절 비례 마네킹(또는 메카닉 내부 관절 소체).

\- 구성 (전신 4뷰): '시트 1'과 동일한 대칭 A-포즈 및 수평 정렬선 스케일을 유지한 채, 의상·외장 장갑·머리카락·대형 날개·꼬리·뿔 등을 제거하고 결합 위치만 기계식 소켓 포트로 남긴 소체의 정면도, 우측면도, 후면도, 수직 상면도 4뷰를 1장에 배치.

\- 재질 및 표현: 피부 질감이나 성적·해부학적 세부 묘사가 없는 비성적 산업 디자인용 무광 중성 회색 레진/폴리머 표면(Featureless smooth matte neutral gray resin CAD dummy, non-skin). 목, 어깨, 팔꿈치, 손목, 흉추·요추 분절, 고관절, 무릎, 발목(역관절 포함)과 특수 파츠 결합부에 기계식 구형 관절 볼 및 소켓(Mechanical spherical ball-and-socket joints) 구조가 또렷하게 드러나며, 스튜디오 제품 촬영 조명과 부드러운 입체 음영(Ambient occlusion)이 적용된 실물 조형 더미 스타일.

```



\## 사용설명



\### 유형별 \[ ] 입력 예시 및 서큐버스·마족 검열 회피 팁



캐릭터의 원작 의상 노출도나 외형에 따라 필터 반응이 달라질 수 있으므로, 특히 데몬·서큐버스 계열을 입력할 때는 장르 칸에 '서큐버스(Succubus)'라는 단어를 직접 적기보다 시각적 조형 특징인 '뿔과 날개가 있는 다크 판타지 마족(Horned and winged dark fantasy demonkin)' 형태로 풀어서 적는 편이 안전 필터 오탐을 피하는 데 훨씬 유리합니다.



| 대상 유형 | 한글 \[ ] 입력 예시 | 영문 \[ ] 입력 예시 | 도면 반영 포인트 |

| --- | --- | --- | --- |

| 수인 (케모노미미 / 퍼리) | \[서브컬처 경주마 수인 / 우마무스메 프리티 더비 / 스마트 팔콘] | \[Kemonomimi Horse-Girl / Umamusume: Pretty Derby / Smart Falcon] | 두상·마네킹 시트에서 동물 귀·꼬리 제거 후 두개골·미추에 결합 소켓 표시 |

| 판타지 (데몬 / 서큐버스) | \[뿔과 박쥐 날개가 있는 다크 판타지 마족 / 다크스토커즈 / 모리건 앤슬랜드] | \[Winged Dark Fantasy Demonkin / Darkstalkers / Morrigan Aensland] | '서큐버스' 키워드 배제로 검열 위험 완화, 날개·뿔 기저부를 등판·두상 소켓으로 분리해 후면 체형 확보 |

| 로봇 / 안드로이드 | \[SF 전투용 안드로이드 메카닉 / 건담 시리즈 / RX-78-2 건담] | \[Sci-Fi Mecha Mobile Suit / Mobile Suit Gundam / RX-78-2 Gundam] | 시트 1은 외부 장갑 완성형 + 블레이드 안테나 제거 헤드, 시트 2는 무광 회색 내부 관절 프레임 |

| 오리지널 자작 캐릭터 | \[사이버펑크 고양이 수인 해커(역관절 의족 착용) / 오리지널 캐릭터 / 네온 캣] | \[Cyberpunk Feline Beastman with Digitigrade Cyber-Legs / Original / Neon Cat] | 원작이 없는 경우 오리지널(Original)로 표기하고 핵심 조형 특징을 장르 칸에 병기 |



\## 예시 (버니스 화이트)



캐릭터 시트 (정면·측면·후면·상면 + 머리카락 제거 헤드)



burnice\_white.jpg



회색 구체관절인형 (정면·후면·측면·상면)



burnice\_white\_doll.jpg

