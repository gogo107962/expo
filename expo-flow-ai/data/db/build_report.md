# expo.db 빌드 리포트

빌드 시각은 `expo.db`의 `build_info` 표(또는 `/api/health`)에서 확인.

| 테이블 | 행 수 |
|---|---|
| events | 32 |
| documents | 226 |
| chunks | 2350 |
| conditions | 28 |
| requirement_items | 38 |
| evidence | 69 |
| facts | 421 |
| conflicts | 33 |
| conflict_facts | 109 |
| forms | 36 |
| partners | 707 |
| halls | 5 |
| directory | 401 |
| eval_questions | 74 |

검색 대상 청크: 1279 / 2350
내용 종류: {'본문': 1948, 'OCR': 29, '표': 289, '사람 전사': 63, '도면 판독': 19, '수집자 메모': 2}
사람 전사 청크: 155
문서 출처별: {'coex_md': 13, 'manifest': 130, 'raw_json': 2, 'aisap_demo': 19, 'team_v13': 23, 'homepage_page': 34, 'homepage_post': 5}
행사별 문서: {'coex': 40, 'sourcing2026': 144, 'sourcing2025': 25, 'foodweek2026': 3, 'aiot2026': 1, 'alltt2026': 1, 'cafeshow2026': 1, 'coffeexpo2026': 1, 'franchise86': 1, 'frieze2026': 1, 'illust2026': 1, 'incos': 1, 'interbattery': 1, 'kes2026': 1, 'khf': 1, 'kimes2027': 1, 'sibf2026': 1, 'siif2026': 1}
사실값 출처별: {'rules': 156, 'team_v13': 185, 'structured': 34, 'rental_table': 46} (팀 정형 속성 190개 중 연락처·담당자 15개 제외)

## 점검

| # | 점검 | 결과 | 내용 |
|---|---|---|---|
| 1 | 머리말 필수 필드 | 통과 | 빈 값 문서 0개 [] |
| 2 | 청크 길이 ≤ 1000(+200 허용)·빈 청크 0 | 통과 | 초과 0개, 빈 청크 0개 |
| 3 | 청크 없는 문서 | 경고 | 16개 ['sourcing2026-manual-09', 'sourcing2026-manual-10', 'sourcing2026-manual-11', 'sourcing2026-manual-14', 'sourcing2026-manual-15', 'sourcing2026-manual-16'] |
| 4 | 코엑스 md → 청크 글자 보존율 ≥ 90% | 통과 | coex-construction-safety-training 101%; coex-eco-friendly-event-guide 102%; coex-emergency-manual 100%; coex-exbox-logistics-manual 100%; coex-exhibition-hall-users-guide 100%; coex-facility-operation-rules 106%; coex-floor-diagrams-2d 103%; coex-hall-rental-rates-2026 103%; coex-media-gate-manual 100%; coex-service-partner-manual 100%; coex-venue-guide-2025 100%; coex-water-supply-drainage-precautions 104%; seoul-mice-esg-guideline 105% |
| 5 | 참조 무결성(superseded_by·event_scope·conflict_facts) | 통과 | superseded [], scope [], conflict_facts 0 |
| 6 | 근거·사실값 인용이 원문에 있음 | 통과 | evidence 66/66, facts 378/378 |
| 7 | OCR 청크 검색 제외 | 통과 | 0개 |
| 8 | 조건식 키가 conditions에 있음 | 통과 | 없는 키 0개 [] |
| 9 | 검색 대상 중복 청크 | 경고 | 1개를 검색 제외 처리 [('sourcing2026-manual-50#005', 'sourcing2026-manual-50#004')] |
| 13 | 기본 검색 범위(search_scope.json) | 통과 | 0개 문서 0청크를 검색 제외 |
| 14 | Library 요약의 숫자가 문서 본문에 있음 | 통과 | 요약 123개 |
| 10 | 개인정보: 담당자(성명+직책) 줄의 이름·휴대폰·개인 이메일 가림 | 통과 | 가린 줄 31(이름 31 · 휴대폰 3 · 이메일 28), 게시글 휴대폰 0개 청크. 사람 이름 없이 회사 전화 칸에 실린 휴대폰 번호 67개 청크는 그대로 둠(공식 협력업체 명부·매뉴얼 협력업체 표 — 팀 결정 필요) |
| 11 | 홈페이지 1차·2차 수집본 숫자·날짜 일치 | 경고 | 2/11쪽에서 한쪽에만 있는 수치 발견 → build_report '홈페이지 수집본 비교' 참고 |
| 12 | 깨진 표 교정이 원문에 그대로 적용됨(숫자 보존) | 통과 | 11개 문서 적용 sourcing2026-att-goodplan-furniture-rental 1쪽 쪽 단위 · 겹쳐 찍힌 숫자 8개 제거; sourcing2026-att-goodplan-furniture-rental 2쪽 쪽 단위; sourcing2026-att-goodplan-furniture-rental 3쪽 쪽 단위; sourcing2026-att-goodplan-furniture-rental 4쪽 쪽 단위; sourcing2026-att-goodplan-furniture-rental 5쪽 쪽 단위 · 그림 글자 전사 포함; sourcing2026-att-booth-manual-pixel-2026 1쪽~3쪽 쪽 단위; sourcing2026-web-sub-03 4곳 · 본문 청크 2→2; sourcing2026-web-sub-07 1곳 · 본문 청크 1→2; sourcing2026-web-sub-15 1곳 · 본문 청크 1→1; sourcing2026-web-sub-16 1곳 · 본문 청크 1→1; sourcing2026-manual-32 1곳 · 본문 청크 1→1; sourcing2026-manual-20 1곳 · 본문 청크 2→2; coex-web-parking-information 1곳 · 본문 청크 1→2; coex-web-online-work-report 1곳 · 본문 청크 1→2; sourcing2026-web-sub-01 1곳 · 본문 청크 2→3 |
| 15 | 흩어진 줄 정리가 청크에 그대로 적용됨(숫자 보존) | 통과 | 130곳 · 21개 문서 |

## 홈페이지 수집본 비교 (1차 2026-10 vs 2차 2026-11-03)

한쪽에만 있는 수치는 공지 변경·표기 차이·수집 범위 차이 중 하나다. 값이 바뀐 것이면 규칙 파일(known_conflicts) 또는 정제본 갱신 대상.

| 페이지 | 1차 문서 | 2차 문서 | 유사도 | 1차에만 있는 수치 | 2차에만 있는 수치 |
|---|---|---|---|---|---|
| booth | sourcing2026-web-booth | hp2026-booth | 한쪽 본문 없음 | - | - |
| sub-01 | sourcing2026-web-sub-01 | hp2026-sub-01 | 0.954 | - | 300개사 |
| sub-02 | sourcing2026-web-sub-02 | hp2026-sub-02 | 0.951 | - | 147개사, 166개사, 168개사, 188부스, 192부스, 202개사, 250부스, 258부스, 283개사, 309개사, 334부스, 371개사 |
| sub-03 | sourcing2026-web-sub-03 | hp2026-sub-03 | 0.9 | - | - |
| sub-07 | sourcing2026-web-sub-07 | hp2026-sub-07 | 0.724 | - | - |
| sub-09 | sourcing2026-web-sub-09 | hp2026-sub-09 | 0.961 | - | - |
| sub-10 | sourcing2026-web-sub-10 | hp2026-sub-10 | 0.882 | - | - |
| sub-11 | sourcing2026-web-sub-11 | hp2026-sub-11 | 0.642 | - | - |
| sub-12 | faq-sourcing2026 | hp2026-sub-12 | 0.733 | - | - |
| sub-15 | sourcing2026-web-sub-15 | hp2026-sub-15 | 0.878 | - | - |
| sub-16 | sourcing2026-web-sub-16 | hp2026-sub-16 | 0.805 | - | - |

원본 파일 107개 sha256 기록(build_sources).