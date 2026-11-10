# EXPO DESK (서버 연결판) — `frontend/desk/`

팀원 데모 **EXPO DESK Lite**(https://github.com/leomessiisgod/AISAP `lite/`, 커밋 c3c6ce8, 2026-11-08)를 그대로 가져와
EXPO FLOW AI 서버에 **최소 기능만** 연결한 판이다. 원본 파일은 `README_lite_original.md` 참고.

## 열기
```bash
python -m backend.devserver          # 또는 uvicorn backend.app:app
→ http://127.0.0.1:8000/desk/
```
서버가 없으면(파일을 더블클릭하거나 GitHub Pages) 원본 Lite 그대로 **준비된 데모 답변**으로 동작한다. 상단 배너가 "서버 연결됨 / 서버 없음"을 보여준다.

## 연결한 것 (팀 논의 결정안 3·5·7·8, 2026-11-10)
| 화면 | 서버 API | 바뀐 것 |
|---|---|---|
| AI 어시스턴트(큰 화면·우측 하단) | `POST /api/ask`(+`conditions`) | 실제 검색 답변. `status`에 따라 배너: **사무국 확인 필요**(문서끼리 값 다름 → 출처별 값 표) / **확정 보류**(근거 없음·범위 밖 → 질문함 전달). 근거 태그(보라 "팀 DB")를 누르면 `/api/chunk` 원문. 답변 아래 "맞아요/틀렸어요" → `/api/ask_log/{id}/feedback`. 입력창·대화 맥락에 **현재 조건** 칩(점검에서 답한 값)이 붙고, 답변에 "우리 조건으로 본 관련 항목"(판정·마감)과 적용 조건이 표시된다 |
| AI 사전 점검 | `GET /api/conditions`, `POST /api/judge`, `POST /api/checklist` | ② 조건 입력(부스 유형 선택·전기 kW·예/아니오/모름) → 규칙 판정(필수 / 조건부 필수 / **필수 여부 확인 필요** / 추가 질문 / 선택). ① 마감(후보가 여럿이면 날짜를 고르지 않음)·참고 견적·관련 서식 |
| 대시보드·세부 일정표 | `POST /api/checklist`, `GET/PUT /api/todo`, `GET/PUT /api/profile` | 할 일 = 점검 항목. 완료 체크와 참가 조건은 세션별로 서버에 저장돼 새로고침·다른 기기에서 복원(EMS 제출 상태 아님). 마감이 문서마다 다르면 "마감 확인 필요" 배지, 달력에 찍지 않음. KPI·"AI가 먼저 찾은 것"도 점검 결과 |
| Library | `GET /api/library`, `GET /api/documents?category=&q=` | "팀 DB 공식 자료" 탭: 분류 6종(공지·일정 / 신청 안내·서식 / 매뉴얼·규정·FAQ / 행사 정보 / 코엑스 시설·도면) + 제목·본문 검색, 원문 링크·검증 상태 |
| 행사 데이터 | `data/demo.js` | 가상 행사 → **소싱인마켓 2026**(공식 주요일정 기준 날짜). 회사·담당자·부스 번호는 가상(데모 표시) |

`app.js`에서 바뀐 곳은 모두 `/* [SERVER] */` 주석이 붙어 있다. 어댑터·응답 변환은 `api.js` 한 파일.

## 아직 데모 그대로인 것
- 대시보드의 시나리오 카드 4개 문구, 공지 3건, 주최사·운영사 대시보드의 AI 브리핑 — 데모 고정값.
- "준비 중" 메뉴(제출·신청 관리, 홀 맵, 통합 승인함, 콜드메일 등)는 원본대로 꺼져 있다. 결정안 7에 따라 서류 최종 승인/반려·부스 배정·콜드메일은 MVP 범위 밖.
- 서류 내용 검증(D)은 없다. ① 제출 전 점검은 마감·견적·서식까지.

## 원본과 맞추는 법
유승현이 AISAP `lite/`를 고치면 `app.css`·`data/knowledge.js`·`img/`는 그대로 덮어쓰고, `app.js`는 `[SERVER]` 블록을 다시 붙인다(`git diff c3c6ce8 -- lite/app.js` 참고).
