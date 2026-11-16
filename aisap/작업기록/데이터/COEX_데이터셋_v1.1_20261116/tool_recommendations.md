# COEX 데이터셋 작업용 스킬·플러그인 추천 (2026-11-02)

이번 수집에 실제로 쓴 도구와, 다음 단계(도면 분석·첨부 파싱·RAG 평가)에 맞는 도구만 골랐습니다.

| 순위 | 도구 | 종류 | 용도 | 상태 |
| --- | --- | --- | --- | --- |
| 1 | Claude in Chrome | 브라우저 확장 | 클라우드에서 막힌 coex.co.kr 원문 수집. 이번 10개 페이지 수집에 사용 | 연결됨·사용 중 |
| 2 | rag-evaluation (rag-retrieval-check, rag-answer-check) | 플러그인 | 52개 청크로 질문을 던져 검색이 맞는 청크를 찾는지, 답변이 근거에 맞는지 점검 | 사용 가능 |
| 3 | kordoc | 문서 파서 | 코엑스 안내자료·신청서(HWP/PDF) 텍스트·표 추출. 다음 수집 대상(신청서 및 신고서, 안내자료)에 필요 | 승인됨, 사용자 설치 중 |
| 4 | Playwright MCP | 브라우저 자동화 | 수집 자동화·재수집(최신성 점검) 반복 작업 | 승인됨, 사용자 설치 중 |
| 5 | promptfoo | 평가 도구 | 챗봇 답변 회귀 테스트(Answer·Evidence·Scope·Next Action 형식, 근거 없는 확정 금지) | 승인됨, 사용자 설치 중 |
| 6 | anthropic-skills:pdf | 스킬 | 도면 PDF(Hall_A-cad-2024년.pdf 등) 페이지 텍스트·치수 추출 | 사용 가능 |
| 7 | data:validate-data | 스킬 | manifest·json 정형 데이터 품질 점검 보조 | 사용 가능 |
| 8 | anthropic-skills:xlsx | 스킬 | 홀 규격 비교표를 엑셀로 외부 전달할 때 | 사용 가능 |

추천하지 않은 것: brightdata-plugin 계열(외부 유료 스크래핑, 지금은 Chrome으로 충분), 브랜드·마케팅 플러그인(목적과 무관).

다음 작업 제안 순서: ① rag-retrieval-check로 대표 질문 10개 검색 점검 → ② 도면·지도 이미지 Vision 분석 → ③ kordoc 설치 후 신청서·안내자료 수집.
