# 일반 동작 검사에 사용한 자료

2026-12-26 KST · [시험 계약](../docs/MOVEMENT.md)

- [AAPM&R의 보행 주기](https://now.aapmr.org/biomechanics-normal-gait/)에서 같은 발의 접지부터 다음 접지까지를 한 주기로 보고 한쪽 발의 지지와 스윙 구간을 구분했다. 한쪽의 지지는 약 60%를 출발점으로 쓴다.
- [Novacheck의 달리기 분석](https://www.sciencedirect.com/science/article/pii/S0966636297000386)에서 걷기의 양발 지지와 달리기의 공중 단계를 구분했다. 인물마다 같은 관절 각도나 절대 거리를 요구하지 않는다.
- [Schenkman 등의 앉은 자세에서 일어서기](https://pubmed.ncbi.nlm.nih.gov/2217543/)의 몸통 기울기, 지지 이동, 펴기와 안정화 순서를 참고했다. 실제 의자나 사람의 하중을 측정한 결과로 해석하지 않는다.
- [셔플 스텝 정리](https://lyz-code.github.io/blue-book/dancing/shuffle_basics/)에서 러닝맨의 발 교대와 T스텝의 축 전환을 확인했다. 수록된 영상·음원·타인의 모션 데이터를 복제하지 않고 무음 시험 동작으로 직접 구성한다.
- [Khronos glTF 2.0](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html#animations)의 노드 이동·회전과 표정 가중치의 보간을 사용한다. 통합 관찰 화면은 실제 교환 파일을 복원한다.

실제 인물의 의학적 가동 한계와 외부 모션 캡처 수치를 공용값으로 두지 않는다. 캐릭터별 다리 길이, 신발 굽, 팔 길이와 형상에 맞춰 검증한다.
