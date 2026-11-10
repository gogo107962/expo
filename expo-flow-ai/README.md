# EXPO FLOW AI

**코엑스 전시 참가기업을 위한 업무지식 AI Assistant** — KTcs 프로젝트형 일경험 「생성형 AI 기반 기업 업무지식 검색·활용 Assistant 구축」 (2026.10.12 ~ 12.06)

전시 통합 플랫폼 구조(챗봇 · 업무현황 Dashboard · 업무지식 Library) 위에, 공식 문서만 근거로 답하는 AI Assistant를 중심 기능으로 둔다. 시범 행사는 **소싱인마켓 2026**(2026.11.25~27, 코엑스 C홀).

> 이 폴더(`expo-flow-ai/`)는 기존 프로토타입(저장소 루트의 `dist/`, `preview.cjs`)과 분리된 MVP·데이터 작업물이다. 기존 코드는 수정하지 않았다.

---

## 1. 서비스 구조 (팀 보드 기준)

| 메인 기능 | 내용 | 상태 |
|---|---|---|
| 1. 챗봇 (AI Assistant) | 공식 문서 근거 답변 + 출처(문서·쪽/문항) 표시, 근거 없으면 '확인 필요'로 보류하고 사무국 질문함에 전달, 문서 간 날짜 충돌 표시 | MVP 동작 |
| 2. 업무현황 Dashboard | 참가 조건별 체크리스트(필수·조건부·선택), 마감 D-day, 예상 비용. 신청 전 / 신청 승인 후 단계 구분과 캘린더는 다음 단계 | 체크리스트 동작, 단계·캘린더 설계 중 |
| 3. 업무지식 Library | 코엑스 자료(매뉴얼·신청서 양식·협력업체·전시홀 정보) + 주최사 자료(매뉴얼·신청서 양식·배치도·부스 정보·전시회 정보) | 데이터 수집 완료, 화면·API 구현 예정 |

역할: 비로그인(행사 안내 + AI) → 로그인(시연용 역할 선택) → **참가기업**(AI 질문·체크리스트·공지) / **전시 주최·사무국**(질문함 → 답변 승인 시 FAQ로 즉시 색인, 공지 작성 시 즉시 색인, 문서 등록·충돌 확인). 관람객 기능은 범위 밖.

![service flow](docs/service-flow.png)

**지키는 원칙**: 공식 문서에 없는 사실을 만들지 않는다 · 문서끼리 다르면 고르지 않고 '사무국 확인 필요' · 신청·제출·결제는 행사 공식 시스템(EMS)에 맡기고 제출·승인 상태를 안다고 말하지 않는다.

---

## 2. 실행

모든 명령은 `expo-flow-ai/` 폴더에서 실행한다.

```bash
git clone https://github.com/trewqyu/expo.git
cd expo && git checkout feature/ai-assistant-mvp
cd expo-flow-ai
python -m backend.devserver
```

| 방법 | 명령 | 비고 |
|---|---|---|
| 바로 실행 | `python -m backend.devserver` → http://127.0.0.1:8000 | 파이썬 3.10+ 표준 라이브러리만 사용 |
| FastAPI | `pip install -r requirements.txt` 후 `uvicorn backend.app:app --reload` | 같은 로직·API |
| 정적 데모 | `frontend/index.html`을 브라우저로 열기 | 서버 없이 미리 계산한 결과로 동작 |
| **EXPO DESK 연결판** | 서버 실행 후 http://127.0.0.1:8000/desk/ | 팀원 데모(EXPO DESK Lite)를 팀 DB·서버에 연결한 화면. `frontend/desk/README.md` |
| 평가 | `python -m backend.eval.run --event sourcing2026 --set dev --verbose` | 결과는 expo.db `eval_runs`에 기록 |
| 테스트 | `python tests/test_api.py` · `python tests/test_rules.py` · `python tests/test_search.py` | test_api는 개발 서버를 임시 포트에 띄워 전 API를 실제 HTTP로 검사 |

LLM 답변: `ANTHROPIC_API_KEY` 또는 `OPENAI_API_KEY`를 설정하면 근거만으로 답을 생성(`LLM_MODEL`로 모델 지정). 키가 없으면 근거 문장을 골라 보여주는 **추출형**으로 동작하며, 지금까지의 검증은 모두 추출형 기준이다.

### 2-1. API (v0.3)

로직·검증은 `backend/core/service.py`에 있고 `app.py`(FastAPI)와 `devserver.py`(표준 라이브러리)는 경로만 연결한다. 오류는 모두 `{"error": 메시지, "detail": 부가정보}` + 상태코드(400 입력 오류 · 404 없음 · 500 서버 오류). FastAPI로 띄우면 `/docs`에서 스키마를 볼 수 있다.

| 구분 | 메서드·경로 | 하는 일 |
|---|---|---|
| 공통 | `GET /api/health` | DB 빌드 시각·문서 수·LLM 사용 여부 |
| | `GET /api/events` · `GET /api/event_info?event_id=` | 행사 목록 / 행사 개요·마감(단일 또는 후보+출처)·충돌 수 |
| | `GET /api/stats` · `GET /api/eval` | 색인 통계 / 최근 평가 결과(행사·세트별) |
| 지식 | `GET /api/documents?event_id=` · `GET /api/chunk?chunk_id=` · `GET /api/page?doc_id=&page=` | 문서 목록 / 청크 원문(출처 확인용) / 쪽 본문 |
| | `GET /api/conflicts?event_id=` · `GET /api/forms?event_id=&item_id=` | 등록된 충돌(출처별 값) / 서식(기재 항목 초안 포함) |
| 참가기업 | `POST /api/ask` `{question, event_id, include_archive?}` | ③ 근거 질의응답. `status`: 근거 있음 · 사무국 확인 필요(충돌) · 확인 필요(보류→질문함) |
| | `GET /api/items?event_id=` · `GET /api/conditions?event_id=` | 제출 항목 전체(조건식·근거·마감) / 조건 정의(키·형식·선택지) |
| | `POST /api/judge` `{event_id, conditions?, plan_text?, today?}` | ② 조건별 필수 판정. 모르는 조건은 `questions`로 되묻고 짐작하지 않음. 필수/선택 표기가 문서마다 다르면 "필수 여부 확인 필요" |
| | `POST /api/checklist` `{event_id, profile, today?}` | ① 제출 전 점검 = 판정 + 마감(D-day 또는 충돌 후보) + 참고 견적 + 관련 서식. 제출 상태는 항상 "제출 여부 확인 필요" |
| 사무국 | `GET /api/questions?status=` · `GET /api/questions/{id}/draft` · `POST /api/questions/{id}/approve` | 질문함 / 관련 근거 초안 / 승인 → 승인 FAQ로 즉시 색인 |
| | `GET/POST /api/notices` · `POST /api/documents/upload` | 공지(즉시 색인) / PDF 업로드(텍스트 추출 가능한 것만, 20MB) |

조건 값 형식: `bool`은 true/false(또는 "예"/"아니오"), `number`는 0 이상 숫자("3kW" 허용), `enum`은 선택지 중 하나. 틀리면 400과 함께 어떤 키가 왜 틀렸는지 돌려준다.

---

## 3. 폴더 구조

```
backend/
  core/        text(정규화·토큰화·날짜) · index(청크·BM25·행사 필터) · qa(근거 판단·답변·보류)
               conflicts(날짜 충돌) · checklist(조건별 체크리스트·비용) · store(질문함·FAQ·공지, SQLite) · service
  pipeline/    업무지식 파이프라인(작성 중): loaders.py — 쪽 JSON / FAQ / 표 레코드 / PDF 로더
  app.py       FastAPI 서버          devserver.py  표준 라이브러리 서버
frontend/      index.html · app.js · style.css · demo-data.js(정적 데모용)
data/
  raw/         MVP에서 색인 중인 문서(코엑스 이용 안내서, 푸드위크 가이드)
  rules/       행사별 체크리스트·충돌 감지 규칙
  eval/        평가 질문(푸드위크 dev 30·holdout 14, 소싱인마켓 dev 20·holdout 10)
  sources/     ★ 수집한 공식 자료 (아래 4장)
docs/          서비스 흐름도(png/svg)
scripts/       evaluate.py · build_demo.py · import_faq.py
tools/         save_browser_extract.py (브라우저 추출 결과 저장 도우미)
```

---

## 4. 데이터 수집

### 4-1. 수집 원칙
- **공식 출처만** 사용(행사 공식 홈페이지·참가기업 매뉴얼·코엑스 BUSINESS). 블로그·뉴스·예매처 제외.
- 본문은 **원문 그대로** 저장(요약·의역 없음). 표는 한 줄에 한 행, 칸은 ` | `로 구분.
- 모든 파일에 `url`, `collected_at`(2026-11-02)을 기록.
- 수집 경로: 작업 환경에서 대부분의 공식 사이트가 차단되어, 데스크톱 앱 내장 브라우저로 페이지를 직접 열고 JavaScript로 본문을 추출했다. PDF·엑셀·hwp 첨부는 브라우저 안에서 pdf.js·SheetJS·CFB로 텍스트를 추출했고, 그림으로만 된 페이지는 보고 원문 그대로 받아 적었다. 각 쪽 텍스트의 sha256을 브라우저와 저장본에서 대조했다. 원본 파일은 저장소에 넣지 않고 URL·크기·sha256을 기록했다.
- 첨부 23종 중 22종 확보. 2025 브로슈어(micehub)는 서버가 접근 거부(403)해 미확보.
- 참가기업 매뉴얼 51페이지는 브라우저 원문과 저장본의 해시를 페이지별로 대조해 전부 일치함을 확인했다.

### 4-2. 보드 항목별 수집 결과

| 보드 항목 | 수집 결과 | 위치 |
|---|---|---|
| ① 코엑스 · 매뉴얼 | 전시장 이용 안내서 2026(54쪽), 온라인 작업신고 절차·업종별 제출서류 | `data/raw/coex_2026_hall_guide.json`, `data/sources/coex/pages/` |
| ① 코엑스 · 신청서 양식 | '신청서 및 신고서' 7종 목록 | `data/sources/records/coex_lease_forms.json` |
| ① 코엑스 · 협력업체 | 서비스 협력업체 **705건**(15개 분류) | `data/sources/records/coex_cooperative_firms.json` |
| ① 코엑스 · 전시홀 정보 | 홀별 면적·수용 부스, 주차·화물 동선, 도면 10종 목록 | `data/sources/coex/pages/`, `data/sources/records/coex_floor_plans.json` |
| ② 주최사 · 매뉴얼 | 소싱인마켓 참가기업 매뉴얼 **51페이지**(주요일정·신청양식·부대사용·준비사항·제반규정·운송통관·주차·Q&A 등), 부스 매뉴얼 5종, 2025 회차 매뉴얼(노션) 23페이지 | `data/sources/sourcing/oopy/`, `sourcing/attachments/`, `sourcing/notion_site/` |
| ② 주최사 · 신청서 양식 | 매뉴얼 '신청양식 안내' 8종, EMS 온라인신청 매뉴얼(판본 2개), 코엑스 작업신고서·자체시공 서약서(hwp) | `data/sources/sourcing/oopy/`, `data/sources/sourcing/attachments/` |
| ② 주최사 · 배치도 | 2026 배치도 미공개(11.02 재확인: 2026 탭 "준비 중입니다."). 2025 배치도는 결과보고서 34쪽(이미지) | `data/sources/sourcing/site/booth.json`, `site/recheck_2026-11-02.json` |
| ② 주최사 · 부스 정보 | 부스 4종 사양·조기/일반 단가, 코너 옵션, 픽셀마켓, 부대시설 단가 | `data/sources/sourcing/site/sub-03.json` |
| ② 주최사 · 전시회 정보(시계열) | 전시회 개요, **1991~2025 회차 아카이브**(35회) | `data/sources/sourcing/site/sub-01.json`, `sub-02.json` |
| 전시 참가기업 정보 | 2026 디렉토리 0건(11.02 재확인) → 2025 결과보고서 29~33쪽 참가기업 리스트(약 290행) | `data/sources/sourcing/attachments/result_report_2025.json` |
| 홍보·부가 자료 | 국/영문 브로슈어, 스폰서십 안내(이미지 17쪽 전사, 가격 없음), MD 상담회 가이드, 코엑스 지정등록업체 xlsx(707개사), 주차·굿플랜·굿윌·EMI 안내 | `data/sources/sourcing/attachments/` |
| FAQ | 소싱인마켓 FAQ 21문항 + 매뉴얼 Q&A 15문항, 코엑스 개최 30개 행사 공식 FAQ 233문항 | `data/sources/faq/`, `data/sources/faq_coex_exhibitions_2026.xlsx` |
| 공지 | 공지사항 목록·본문 | `data/sources/sourcing/site/notices.json` |

**참가기업 매뉴얼(사이트 메뉴 구조) 산출물**: [`data/processed/manual/`](data/processed/manual/) — 원문 `소싱인마켓-2026-참가기업-매뉴얼_원문.xlsx`, 정제본 `sourcing-in-market-2026.md` (섹션 1~10 → 페이지 → 본문·첨부·사진 전사). 원본 파일·사진 67개(약 100MB)는 저장소에 넣지 않고 `data/sources/sourcing/oopy_originals_manifest.json`에 크기·sha256 기록. 빌드: `python scripts/export_manual.py <출력> <원본 zip manifest>`

**공식 홈페이지(sourcinginmarket.co.kr, 메뉴 구조) 산출물**: [`data/processed/homepage/`](data/processed/homepage/) — 원문 `소싱인마켓-2026-공식홈페이지_원문.xlsx`(메뉴 페이지 34 · 게시판 글 597 · 첨부 원문 · 디렉토리 401 · 파일목록), 정제본 `sourcing-in-market-2026-homepage.md`(메뉴 → 페이지 → 탭 → 첨부 내용 → 사진 속 글자, 게시판 5개, 부록 디렉토리·체험이벤트·미수집). 원본 첨부·사진 399개(약 370MB)는 저장소에 넣지 않고 `data/sources/sourcing/homepage/_originals_manifest.json`에 sha256 기록. 사진 사람 전사: `homepage/_human_transcriptions.json`, 파일 텍스트 추출(HWP·PDF·XLSX·OCR): `homepage/_extract_text.json`. 빌드: `python tools/extract_files.py <원본 폴더> <추출 json> <tessdata>` → `python scripts/export_homepage.py <출력> <추출 json> data/sources/sourcing/homepage/_human_transcriptions.json`

**v0.4 (2026-11-10)**: 팀 논의 결정안(프로젝트 문서 `팀논의_결정안_20261110`) 구현 — ② 질문-답변 기록 `ask_log`(+피드백 API), ④ 데모 지식 71청크(코엑스 홀·CAD 도면) 적재(`data/sources/coex/aisap/`), ③⑤⑦⑧ EXPO DESK Lite를 `frontend/desk/`에 넣고 어시스턴트·사전 점검·대시보드·Library를 서버에 연결, 행사 데이터를 소싱인마켓 2026으로 통일.

**백엔드 v0.3 (2026-11-09)**: 입력 검증·오류 형식 통일(`core/errors.py`), 새 API `/api/health` `/api/items` `/api/conditions` `/api/eval`, 필수/선택 표기 충돌(`level_conflict_id`) 판정 반영, 서식 기재 항목 초안(`forms.fields`, `scripts/extract_form_fields.py`), 빌드 점검 11(홈페이지 1차·2차 수집본 수치 비교), 전 API 통합 테스트 `tests/test_api.py`. 자세한 API 표는 2-1절.

**백엔드 v0.2-db (2026-11-09)**: 서버가 `data/raw` 대신 `expo.db`를 읽는다(`core/db.py`). 새 모듈 `core/rules.py`(조건식 평가기·조건 추출), `core/checklist.py`(DB 기반 판정·점검). 새 API `POST /api/judge`, `GET /api/forms`, `GET /api/chunk`. 테스트 `python tests/test_rules.py`, 평가 `python -m backend.eval.run --event foodweek2026 --set dev [--baseline]` (수치는 5절). 사용자 데이터(질문함·공지·승인 FAQ)는 `expoflow.db`에 그대로.

**지식 DB(expo.db)**: 정제본·규칙·표를 SQLite 하나로 모은 결과물. 문서 179 · 청크 1,948(검색 대상 1,154) · 제출 항목 38 · 사실값 159 · 충돌 18. 빌드: `python -m backend.pipeline.build_db` (스키마 `backend/pipeline/schema.sql`, 리포트 `data/db/build_report.md`). 설명서: [`docs/DATABASE.md`](docs/DATABASE.md). DB 파일은 저장소에 넣지 않는다.

**팀즈 공유용 산출물**: [`data/processed/teams/원문/소싱인마켓-2026-참가기업-자료_원문.xlsx`](data/processed/teams/) · [`data/processed/teams/정제본/sourcing-in-market-2026.md`](data/processed/teams/) — 팀「업무지식 데이터 수집 및 RAG 데이터셋 구축 지침」 기준 원문(A)·정제(B)·보강(C) 분리. 빌드: `python -m backend.pipeline.build && python scripts/export_teams.py` (RAG 청크: `data/processed/chunks.jsonl`, 문서 목록: `master_manifest.json`, 품질 점검: `collection_report.md`)

**수집 과정 상세(방법·도구·검증·실패 사유)**: [`docs/DATA_COLLECTION.md`](docs/DATA_COLLECTION.md) · 상세 현황: [`data/sources/INVENTORY.md`](data/sources/INVENTORY.md) · 첨부파일 처리 결과: `data/sources/sourcing/attachments/_index.json`

### 4-3. 수집 중 찾은 공식 문서 간 차이 (충돌 감지 시연 후보)

| 항목 | 출처 A | 출처 B |
|---|---|---|
| 참가신청(일반) 마감 | 홈페이지 부스신청·FAQ: 10.23(금) | 참가기업 매뉴얼 주요일정: 10.30(금) |
| 잔금 납부 마감 | FAQ: 10월 23일(금) | 매뉴얼 주요일정: 10.30(금) |
| 현장 입장료(일반) | FAQ: 20,000원 | 관람안내·입장권: 개인 10,000원 / 단체 5,000원 |
| 사전등록 기간 | 매뉴얼 캘린더: 07.01~11.24 | 입장권 페이지: 8.3~11.24 |
| 상호간판 로고 | 홈페이지 FAQ: 주최자 일괄 제작, 로고는 부스 내부에 | 매뉴얼 Q&A: 공사업체에 문의, 추가 비용 |
| 철거 시간 | 매뉴얼 주요일정: 21:00~23:59 | 매뉴얼 일반 준비사항: 17:00~24:00 |
| 부스 높이 | 브로슈어: 조립 2.44m, 프리미엄 3.5m | 부스 매뉴얼: 조립 3.5m, 프리미엄 2.87m |
| 행사 규모 | 국문 브로슈어: 300개사 400부스 | 스폰서십 안내: 350개사 400부스 |
| 그래픽 시안 마감 | 조립부스 매뉴얼: 11.11 | 알파·프리미엄 매뉴얼: 11.9 |
| 주차 문의 번호 | 카카오T 안내 3쪽: 02-6005-7130 | 같은 PDF 6쪽·매뉴얼: 02-6002-7130 |

그 밖에 전기 사양(390V/380V), EMS 매뉴얼의 필수·선택 동시 표기, 조립부스 매뉴얼의 다른 행사명(AI Summit) 머리글, 지정등록업체 엑셀 시트 간 불일치 등 총 16건 → [`INVENTORY.md`](data/sources/INVENTORY.md)

또 하나의 발견: 코엑스 주최 행사들의 공식 홈페이지 자체가 **코엑스 EMS 플랫폼** 위에 있고, 일부(서울커피엑스포·올댓트래블)는 EMS 안에 FAQ 페이지가 이미 있다. 따라서 차별점은 "FAQ가 있다"가 아니라 **매뉴얼·FAQ·공지·코엑스 규정을 함께 검색하고, 출처를 붙이고, 문서끼리 다른 곳을 찾아 주는 것**이다.

---

## 5. 현재 MVP 검증 결과 (expo.db 색인, 추출형 답변, 2026-11-09)

`python -m backend.eval.run --event <event> --set dev|holdout --verbose`

| 행사 | 세트 | Recall@5 | 근거 없음 보류 | 충돌 안내 | 주의 |
|---|---|---|---|---|---|
| 소싱인마켓 2026 | dev 20문항 (정상 13·충돌 3·근거없음 2·교란 1·역할 1) | 17/17 | 3/3 | 3/3 | 토큰화·보류 기준 조정에 사용 → 과대평가 |
| 소싱인마켓 2026 | holdout 10문항 (정상 3·충돌 4·근거없음 1·교란 1·역할 1) | 8/8 | 2/2 | 4/4 | 이번 라운드의 실패 사례를 보고 고쳤으므로 '깨끗한' 검증이 아님 |
| 푸드위크 2026 | dev 30문항 | 26/26 | 4/4 | – | 개발 중 튜닝에 사용 |
| 푸드위크 2026 | holdout 14문항 | 11/11 | 3/3 | – | 규칙 수정에 참고 |

- 질문과 정답 근거(문서·쪽)는 Claude가 expo.db 본문을 보고 초안을 만든 것 → **김형준 검토 필요**. 검토 뒤 손대지 않은 새 holdout을 하나 더 만들어 최종 수치로 쓴다.
- 충돌 안내 = 출처별 값이 다른 질문(참가신청 마감·잔금·입장료·조립부스 높이·철거 시간·부대시설 신청서 필수 여부 등)에 등록된 충돌 17건 중 해당 건이 붙었는지. "자동 탐지"가 아니라 **사람이 등록한 충돌을 질문에 맞게 붙이는 것**이다.
- 교란 = 다른 행사(푸드위크) 단가를 소싱인마켓 선택 상태에서 물었을 때 소싱 단가로 답하지 않고 "다른 행사 자료에만 나옵니다"로 보류하는지.
- 시간 절감 비교(사람이 문서를 뒤지는 시간 vs 어시스턴트)는 아직 측정하지 않았다.

---|---|---|
| 개발용 30문항 | 근거 있는 질문 26/26, 근거 없는 질문 보류 4/4 | 개발 중 튜닝에 사용 → 과대평가 |
| 검증용 14문항 | 12/14 | 규칙 수정에 참고했으므로 새 질문으로 재검증 필요 |

소싱인마켓 데이터로 색인을 바꾼 뒤 평가 세트도 새로 만들어야 한다.

---

## 6. 한계와 다음 단계
- **다음 구현**: 수집 데이터를 `backend/pipeline`으로 정제·메타데이터(소유: 코엑스/주최사, 분류: 보드 9종)·색인 → Library API·화면, Dashboard 단계(신청 전/승인 후)·캘린더, 소싱인마켓 체크리스트 규칙.
- 검색은 BM25(어절+2글자)와 도메인 동의어 사전. 임베딩·하이브리드 검색으로 바꿀 자리.
- EMS 제출·승인 상태는 알 수 없음(연동 없음). 실시간 부스 현황도 불가.
- 이미지로만 있는 정보(일부 가격표·지도·3D 부스)는 전사본으로만 존재.
- 수집 자료의 AI 학습·재사용 권한은 별도 확인 필요.

---

## 7. 진행 기록
| 날짜 | 내용 |
|---|---|
| 10.30 | 코엑스 안내서·푸드위크 가이드로 근거 기반 Q&A·체크리스트·충돌 감지·질문함 MVP |
| 11.02 | 역할별 플랫폼 흐름(비로그인→참가기업/주최사)으로 재구성, 공지 즉시 색인, 디자인 개편(토스·애플 톤) |
| 11.02 | 코엑스 개최 30개 행사 공식 FAQ 233문항 수집(엑셀) |
| 11.02 | 시범 행사를 소싱인마켓 2026으로 확정, 보드 기준 데이터 전수 수집(매뉴얼 51p·홈페이지·코엑스 협력업체 705건) |
| 11.02 | 첨부파일 22종 텍스트 추출·이미지 전사, 2025 노션 매뉴얼 23p, 배치도·디렉토리 재확인, 문서 간 차이 16건 정리 |
