# expo.db 빌드 리포트 (2026-11-05 19:08:55)

| 테이블 | 행 수 |
|---|---|
| events | 32 |
| documents | 179 |
| chunks | 1948 |
| conditions | 28 |
| requirement_items | 38 |
| evidence | 61 |
| facts | 159 |
| conflicts | 18 |
| conflict_facts | 42 |
| forms | 36 |
| partners | 705 |
| halls | 5 |
| directory | 401 |
| eval_questions | 44 |

검색 대상 청크: 1154 / 1948
내용 종류: {'본문': 1605, '표': 280, '사람 전사': 63}
사람 전사 청크: 100
문서 출처별: {'coex_md': 8, 'manifest': 130, 'raw_json': 2, 'homepage_page': 34, 'homepage_post': 5}
행사별 문서: {'coex': 16, 'sourcing2026': 121, 'sourcing2025': 25, 'foodweek2026': 3, 'aiot2026': 1, 'alltt2026': 1, 'cafeshow2026': 1, 'coffeexpo2026': 1, 'franchise86': 1, 'frieze2026': 1, 'illust2026': 1, 'incos': 1, 'interbattery': 1, 'kes2026': 1, 'khf': 1, 'kimes2027': 1, 'sibf2026': 1, 'siif2026': 1}

## 점검

| # | 점검 | 결과 | 내용 |
|---|---|---|---|
| 1 | 머리말 필수 필드 | 통과 | 빈 값 문서 0개 [] |
| 2 | 청크 길이 ≤ 1000(+200 허용)·빈 청크 0 | 통과 | 초과 0개, 빈 청크 0개 |
| 3 | 청크 없는 문서 | 경고 | 16개 ['sourcing2026-manual-09', 'sourcing2026-manual-10', 'sourcing2026-manual-11', 'sourcing2026-manual-14', 'sourcing2026-manual-15', 'sourcing2026-manual-16'] |
| 4 | 코엑스 md → 청크 글자 보존율 ≥ 90% | 통과 | coex-eco-friendly-event-guide 102%; coex-exhibition-hall-users-guide 100%; coex-facility-operation-rules 106%; coex-hall-rental-rates-2026 103%; coex-media-gate-manual 100%; coex-service-partner-manual 100%; coex-water-supply-drainage-precautions 104%; seoul-mice-esg-guideline 105% |
| 5 | 참조 무결성(superseded_by·event_scope·conflict_facts) | 통과 | superseded [], scope [], conflict_facts 0 |
| 6 | 근거·사실값 인용이 원문에 있음 | 통과 | evidence 26/26, facts 115/115 |
| 7 | OCR 청크 검색 제외 | 통과 | 0개 |
| 8 | 조건식 키가 conditions에 있음 | 통과 | 없는 키 0개 [] |
| 9 | 검색 대상 중복 청크 | 경고 | 1개를 검색 제외 처리 [('sourcing2026-manual-50#005', 'sourcing2026-manual-50#004')] |
| 10 | 게시글 휴대폰 번호 패턴 | 통과 | 0개 청크(공개 게시글 연락처로 보임 — 확인) |

원본 파일 65개 sha256 기록(build_sources).