# EXPO FLOW AI

**코엑스 전시 참가기업을 위한 공식 규정 기반 AI 업무지원·사전점검 Assistant** — KTcs 프로젝트형 일경험 「생성형 AI 기반 기업 업무지식 검색·활용 Assistant 구축」 (2026.10.12 ~ 12.06), 팀 AISAP(김형준·임서현·김하영·유승현)

행사 공식 시스템(EMS)을 대체하지 않고 **보완**한다. 참가신청·제출·결제는 EMS에 맡기고, 우리는 공식 매뉴얼·FAQ·공지·코엑스 규정을 함께 검색해 **출처를 붙여 답하고, 조건별로 필요한 서류를 판정하고, 문서끼리 다른 값은 고르지 않고 사무국 확인으로 넘긴다.** 시범 행사는 **소싱인마켓 2026**(2026.11.25~27, 코엑스 C홀), 두 번째 행사는 푸드위크 2026.

> 이 폴더(`expo-flow-ai/`)는 기존 프로토타입(저장소 루트의 `dist/`, `preview.cjs`)과 분리된 MVP·데이터 작업물이다. 기존 코드는 수정하지 않았다. 작업 브랜치 `feature/ai-assistant-mvp`.

---

## 1. 무엇을 하는 서비스인가 (현재 상태, 2026-11-10)

| 핵심 기능 | 내용 | 상태 |
|---|---|---|
| ① 제출 전 점검 | 참가기업 조건으로 필요한 제출 항목·마감·참고 견적·관련 서식을 한 번에. 마감이 문서마다 다르면 D-day를 계산하지 않고 후보와 출처를 보여줌. 제출 상태는 항상 "제출 여부 확인 필요"(EMS 연동 없음) | 동작 (`POST /api/checklist`) |
| ② 조건별 필수 판정 | 부스 유형·전기·급배수·반입품 등 조건 → 규칙(조건식)으로 필수 / 조건부 필수 / 선택 판정. 모르는 조건은 짐작하지 않고 **추가 질문**, 필수/선택 표기가 문서마다 다르면 **필수 여부 확인 필요** | 동작 (`POST /api/judge`, 소싱인마켓 18항목 · 푸드위크 20항목) |
| ③ 근거 질의응답 | 공식 문서 검색(BM25 + 임베딩 순위 결합, `EMBEDDINGS=on`일 때) → 근거 문장과 출처(문서·쪽·청크). 근거 없음·다른 행사·다른 전시장·추천 질문은 **보류**하고 사무국 질문함에 전달. 등록된 충돌이 질문에 해당하면 **출처별 값 표 + 사무국 확인 필요** | 동작 (`POST /api/ask`, 추출형; LLM 키는 미결정) |
| 사무국 흐름 | 질문함 → 답변 승인 → 승인 FAQ로 즉시 색인 → 다음 답변 근거. 공지 작성 즉시 색인, PDF 업로드 | 동작 |
| 화면 | 첫 화면 `/desk/` = 전체 데모 v3(`frontend/desk/`, 11-16~) · 팀원 데모 **EXPO DESK Lite**를 서버에 연결한 판(`frontend/lite/`, 주소 `/lite/`) + 초기 프로토타입(`frontend/`) | 어시스턴트(조건 반영)·사전 점검·대시보드(To-Do 서버 저장)·Library(분류·검색) 연결 완료 |

**지키는 원칙**: 공식 문서에 없는 사실을 만들지 않는다 · 문서끼리 다르면 고르지 않고 '사무국 확인 필요' · 사람(조건)마다 다르면 되묻는다 · 신청·제출·결제·승인은 EMS 몫이고 그 상태를 안다고 말하지 않는다 · "자동 충돌 탐지"가 아니라 **사람이 등록한 출처별 값 비교와 확답 보류**라고 말한다.

![service flow](docs/service-flow.png)

---

## 2. 실행

모든 명령은 `expo-flow-ai/` 폴더에서 실행한다. 파이썬 3.10+.

```bash
git clone https://github.com/trewqyu/expo.git
cd expo && git checkout feature/ai-assistant-mvp
cd expo-flow-ai
python -m backend.pipeline.build_db      # 지식 DB(expo.db) 생성 — 처음 한 번, 자료·규칙을 바꾼 뒤마다
python -m backend.devserver              # http://127.0.0.1:8000  (표준 라이브러리만 사용)
```

| 방법 | 명령 | 비고 |
|---|---|---|
| 개발 서버 | `python -m backend.devserver` | 설치 없이 바로. `PORT`로 포트 변경 |
| FastAPI | `pip install -r requirements.txt` → `uvicorn backend.app:app --reload` | 같은 로직·API, `/docs`에 스키마 |
| **EXPO DESK 연결판** | 서버 실행 후 http://127.0.0.1:8000/desk/ | 팀원 데모(EXPO DESK Lite)를 팀 DB·서버에 연결한 화면 → [`frontend/desk/README.md`](frontend/desk/README.md) |
| **관리자 모드** | http://127.0.0.1:8000/admin/ | 사무국·팀 내부용: 로우데이터(PDF·md·txt) 올려 즉시 색인, 공지 작성, 질문함 승인, 질문-답변 기록·평가 결과·문서 목록. 로그인 없음 — 외부에 열지 말 것 |
| 초기 프로토타입 | http://127.0.0.1:8000/legacy/ 또는 `frontend/legacy/index.html` | 서버 없이 열면 미리 계산한 결과. `http://127.0.0.1:8000/` 은 이제 `/desk/`로 이동 |
| 평가 | `python -m backend.eval.run --event sourcing2026 --set dev --verbose` | Recall@5·보류·충돌 안내. 결과는 expo.db `eval_runs` |
| 테스트 | `python tests/test_api.py` · `python tests/test_rules.py` · `python tests/test_search.py` | test_api는 개발 서버를 임시 포트에 띄워 전 API를 실제 HTTP로 검사(8묶음) |
| 서식 기재 항목 추출 | `python scripts/extract_form_fields.py <코엑스 원본 폴더>` | DOCX/XLSX 라벨 초안 → `_form_fields.json` |

LLM 답변(선택): `ANTHROPIC_API_KEY`를 설정하면 검색된 근거로 Claude가 답을 정리한다(`LLM_MODEL`, 기본 `claude-sonnet-5-5`). 답은 다시 검사해 출처 번호가 없거나 근거에 없는 숫자가 있으면 버리고 추출형 답으로 돌아간다. 키가 없으면 추출형 답변만 쓴다. 2026-11-12부터 배포본에서 켜져 있다(키가 거절되거나 한도를 넘으면 자동으로 추출형으로 답한다). 켜는 법·안 켜질 때·한도는 [`docs/DEPLOY.md`](docs/DEPLOY.md)의 'LLM 답변 켜기'.

### 2-1. API (v0.4)

로직·검증은 `backend/core/service.py`에 있고 `app.py`(FastAPI)와 `devserver.py`(표준 라이브러리)는 경로만 연결한다. 오류는 모두 `{"error": 메시지, "detail": 부가정보}` + 상태코드(400 입력 오류 · 404 없음 · 500 서버 오류).

| 구분 | 메서드·경로 | 하는 일 |
|---|---|---|
| 공통 | `GET /api/health` | DB 빌드 시각·문서·청크 수, LLM 사용 여부 |
| | `GET /api/events` · `GET /api/event_info?event_id=` | 행사 목록 / 행사 개요·마감(단일 또는 후보+출처)·충돌 수 |
| | `GET /api/stats` · `GET /api/eval` | 색인 통계 / 최근 평가 결과(행사·세트별) |
| 지식 | `GET /api/documents?event_id=` · `GET /api/chunk?chunk_id=` · `GET /api/page?doc_id=&page=` | 문서 목록 / 청크 원문(출처 확인용) / 쪽 본문 |
| | `GET /api/conflicts?event_id=` · `GET /api/forms?event_id=&item_id=` | 등록된 충돌(출처별 값) / 서식(기재 항목 초안 포함) |
| 참가기업 | `POST /api/ask` `{question, event_id, include_archive?, session?, conditions?}` | ③ 근거 질의응답. `status`: 근거 있음 · 사무국 확인 필요(충돌) · 확인 필요(보류→질문함). `conditions`를 주면 부스 유형을 검색에 반영하고 질문이 가리키는 항목의 판정(`related_items`)과 적용 조건을 함께 돌려줌. `log_id`·`elapsed_ms` 포함 |
| | `GET/PUT /api/profile` `{session, event_id, conditions}` · `GET/PUT /api/todo` `{session, event_id, item_id, done}` | 세션별 참가 조건 저장·복원 / 할 일 완료 표시 저장(EMS 상태 아님) |
| | `GET /api/library?event_id=` · `GET /api/documents?event_id=&category=&q=` · `GET /api/documents/{doc_id}` | Library 분류 건수 / 분류(공지·일정 · 신청 안내·서식 · 매뉴얼·규정·FAQ · 행사 정보 · 코엑스 시설·도면)·키워드 검색(제목·본문) / 문서 상세(머리말 + 절 목차·쪽·검색 여부) |
| | `POST /api/ask_log/{id}/feedback` `{feedback: ok|wrong|partial}` | 답변 평가 기록(정확도 집계용) |
| | `GET /api/items?event_id=` · `GET /api/conditions?event_id=` | 제출 항목 전체(조건식·근거·마감) / 조건 정의(키·형식·선택지) |
| | `POST /api/judge` `{event_id, conditions?, plan_text?, today?}` | ② 조건별 필수 판정. 모르는 조건은 `questions`로 되묻고 짐작하지 않음 |
| | `POST /api/checklist` `{event_id, profile, today?}` | ① 제출 전 점검 = 판정 + 마감 + 참고 견적 + 관련 서식 |
| 사무국 | `GET /api/questions?status=` · `GET /api/questions/{id}/draft` · `POST /api/questions/{id}/approve` | 질문함 / 관련 근거 초안 / 승인 → 승인 FAQ로 즉시 색인 |
| | `GET/POST /api/notices` · `POST /api/documents/upload` · `GET /api/documents/uploads` · `DELETE /api/documents/uploads/{doc_id}` · `GET /api/ask_log?event_id=` | 공지(즉시 색인) / 로우데이터 업로드(PDF 쪽 단위·md/txt 제목 단위, 20MB, expo.db 아님·미검수 표시) / 업로드 목록 / 색인에서 빼기(파일은 `_removed/`로 이동) / 질문-답변 기록·통계 |

조건 값 형식: `bool`은 true/false(또는 "예"/"아니오"), `number`는 0 이상 숫자("3kW" 허용), `enum`은 선택지 중 하나. 틀리면 400과 함께 어떤 키가 왜 틀렸는지 돌려준다.

---

## 3. 폴더 구조

```
backend/
  core/        service(로직·검증) · db(expo.db 읽기) · rules(조건식 파서·조건 추출·값 검증) · checklist(판정·점검·견적)
               index(BM25 + 임베딩 순위 결합·행사 필터·어절 문서빈도) · embed/unigram(임베딩 모델·토크나이저) · text(토큰화·불용어·동의어) · qa(근거 판단·답변·보류)
               conflicts(업로드 문서 자동 후보) · store(질문함·FAQ·공지·ask_log, expoflow.db) · errors
  pipeline/    build_db.py(정제본·규칙·표 → expo.db, 점검 12종) · schema.sql(18개 표)
  eval/run.py  평가 실행(Recall@5·보류·충돌 안내, 유형별 집계)
  app.py       FastAPI 서버          devserver.py  표준 라이브러리 서버(같은 경로표)
frontend/
  desk/        EXPO DESK Lite 서버 연결판 (api.js 어댑터, app.js의 [SERVER] 블록)
  legacy/      초기 프로토타입(v0.x) — 첫 화면(/)은 desk/ 로 이동
data/
  db/          expo.db(저장소 제외) · build_report.md · 숫자 검수목록 xlsx
  rules/       행사별 제출 항목·조건·사실값·충돌 (sourcing2026 · foodweek2026 · coex_common)
  eval/        평가 질문(푸드위크 dev 30·holdout 14, 소싱인마켓 dev 20·holdout 10) · 검토 시트
  sources/     ★ 수집한 공식 자료 (4장) — coex/library(정제본 md·서식 라벨), coex/aisap(데모 지식), sourcing/…
  processed/   원문 xlsx · 정제본 md (매뉴얼·홈페이지·팀즈 공유용)
docs/          DATABASE.md(지식 DB 설명서) · DATA_COLLECTION.md · service-flow.png
scripts/       extract_form_fields.py · export_manual.py · export_homepage.py · export_teams.py …
tests/         test_api.py · test_rules.py · test_search.py
```

**지식 DB(expo.db)**: 정제본·규칙·표를 SQLite 하나로 모은 결과물. "파일이 원본, DB는 결과물" — 빌드할 때마다 새로 만든다. 문서 226 · 청크 2,350(검색 대상 899 — 대용량 7종은 기본 검색 제외) · 제출 항목 38 · 사실값 419(규칙 154 · 팀 정형 속성 185 · 표 80, 그중 연락처 23) · 충돌 32(소싱 28 · 푸드위크 2 · 코엑스 2) · 서식 30(중복 6건 묶음, 기재 항목 초안 24) · 평가 질문 74. 빌드 점검 13종(머리말·청크 길이·인용 원문 대조·조건식 키·중복·담당자 개인정보 가림·홈페이지 1차/2차 수치 비교·깨진 표 교정의 숫자 보존 등). 설명서: [`docs/DATABASE.md`](docs/DATABASE.md).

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

## 5. 현재 MVP 검증 결과 (expo.db 색인, 추출형 답변, 2026-11-10)

`python -m backend.eval.run --event <event> --set dev|holdout --verbose`

| 행사 | 세트 | Recall@5 | 근거 없음 보류 | 충돌 안내 | 주의 |
|---|---|---|---|---|---|
| 소싱인마켓 2026 | dev 20문항 (정상 13·충돌 3·근거없음 2·교란 1·역할 1) | 17/17 | 3/3 | 3/3 | 토큰화·보류 기준 조정에 사용 → 과대평가 |
| 소싱인마켓 2026 | holdout 10문항 (정상 3·충돌 4·근거없음 1·교란 1·역할 1) | 8/8 | 2/2 | 4/4 | 실패 사례를 보고 고쳤으므로 '깨끗한' 검증이 아님 |
| 푸드위크 2026 | dev 30문항 | 26/26 | 4/4 | – | 개발 중 튜닝에 사용 |
| 푸드위크 2026 | holdout 14문항 | 11/11 | 3/3 | – | 규칙 수정에 참고 |

- 질문과 정답 근거(문서·쪽)는 Claude가 expo.db 본문을 보고 초안을 만든 것 → **김형준 검토 필요**(`data/eval/소싱인마켓_평가질문_검토시트_20261109.xlsx`). 검토 뒤 손대지 않은 새 holdout을 만들어 **그것을 최종 수치**로 쓴다.
- 충돌 안내 = 출처별 값이 다른 질문(참가신청 마감·잔금·입장료·조립부스 높이·철거 시간·부대시설 신청서 필수 여부 등)에 등록된 충돌(11/10 당시 21건, 11/12 현재 소싱인마켓 28건·전체 32건) 중 해당 건이 붙었는지. "자동 탐지"가 아니라 **사람이 등록한 충돌을 질문에 맞게 붙이는 것**.
- 교란 = 다른 행사(푸드위크)·다른 전시장(킨텍스) 질문을 소싱인마켓 선택 상태에서 했을 때 소싱 값으로 답하지 않고 보류하는지.
- 정확도(사람 평가)와 시간 절감 비교는 **아직 측정 전**. 원자료는 `ask_log`(질문·답·status·근거·소요 ms·세션·피드백)에 쌓이도록 해 두었다.

---

## 6. 한계와 다음 단계

**한계**
- EMS 제출·승인 상태는 알 수 없다(연동 없음). 모든 항목이 "제출 여부 확인 필요".
- 검색은 BM25 + 동의어·불용어 사전에 **임베딩(multilingual-e5-small)을 순위 결합**한 하이브리드(11/11, `EMBEDDINGS=on`). 보류 판정은 키워드 근거로만 한다 — 측정값·한계는 [`docs/EMBEDDING.md`](docs/EMBEDDING.md).
- 이미지로만 있는 정보(가격표·지도·도면)는 사람 전사본 또는 AI 판독문으로만 존재 — 숫자 검수목록 167건·소싱 전사 212건은 Claude가 원본과 대조해 틀린 값을 찾지 못함(사람 재확인 필요). 대조의 세기는 같지 않다 — 코엑스 167건: 같은 쪽 OCR에 있음 73 · 앞뒤 쪽 37 · 같은 절(±4쪽) 25(약한 대조) · OCR에 없어 Claude가 그림을 보고 대조했다고 기록한 것 22 · 숫자 조각 9 · 쪽 미상 1. 11/12에 그림 대조 22건 전부와 ±4쪽 대조 25건 중 24건을 원본 PDF 쪽을 다시 그리거나 그 쪽의 텍스트로 확인했고 모두 일치했다(나머지 1건은 정제본이 덧붙인 안내 문구의 숫자라 대조 대상이 아님). 확인한 쪽은 xlsx의 "원본 쪽 재확인" 열에 적었다. 같은 쪽·앞뒤 쪽 OCR 일치 110건은 다시 보지 않았다, ExBox 매뉴얼 26쪽·2D 도면 4장 전사와 서식 라벨 24건, 푸드위크 인용 20건은 사람 확인 전.
- 실제 참가기업 불편 검증은 공개 자료 테스트에 머물러 있다. 시간 비교 실험이 유일한 정량 사용자 근거.
- 수집 자료의 AI 학습·재사용 권한은 별도 확인 필요. 개인정보(담당자 연락처)는 넣지 않는다.

**다음 단계** — 전체 목록·담당·완료 기준은 [`docs/NEXT_STEPS.md`](docs/NEXT_STEPS.md) (2026-11-10 기준, 12/06 마감까지 주차별). 요약(팀 논의 결정안 `팀논의_결정안_20261110`):
| 시기 | 할 일 | 담당 |
|---|---|---|
| 11/11 | 결정안 5(다를 때 답변 방식)·7(결재 흐름·EMS 역할)·8(소싱인마켓 시나리오) 회의 확정 | 전원 |
| ~11/14 | 팀 규칙 파일 6건 대조, EMS 매뉴얼 부대시설 화면(5~8쪽) 전사, 평가 질문 검토 | 김하영·임서현·김형준 |
| ~11/18 | 팀 PC에서 `uvicorn backend.app:app` + `/desk/` 확인, 데모 시나리오 카드·공지를 서버 값으로, AISAP lite 변경분 재적용 | 유승현·Claude |
| 11/19~21 | 시간 비교 실험(문서 직접 검색 vs 어시스턴트, 5~8명) · 11/20 데모 리허설 | 김형준 |
| 7주차 | 버퍼 · 서류 사전검증(D) 1종 · 보고서·발표 | 전원 |

---

## 7. 진행 기록
| 날짜 | 내용 |
|---|---|
| 10.30 | 코엑스 안내서·푸드위크 가이드로 근거 기반 Q&A·체크리스트·충돌 감지·질문함 MVP |
| 11.02 | 역할별 플랫폼 흐름(비로그인→참가기업/주최사)으로 재구성, 공지 즉시 색인, 디자인 개편 |
| 11.02 | 시범 행사를 소싱인마켓 2026으로 확정, 보드 기준 데이터 전수 수집(매뉴얼 51p·홈페이지·코엑스 협력업체 705건), 코엑스 30개 행사 FAQ 233문항 |
| 11.02~03 | 첨부 22종 텍스트 추출·이미지 전사, 공식 홈페이지 2차 전수 수집(메뉴 34·게시글 597·첨부·디렉토리), 문서 간 차이 16건 정리 |
| 11.05 | 코엑스 공통 자료 8종 정제본(팀 5 + 보강 3), 공통 머리말 v1, DB 구축 계획서·백엔드 계획서 |
| 11.09 | **expo.db** 빌드 파이프라인(18개 표·점검 10종) · 백엔드 v0.2-db(규칙 엔진·판정 API·평가 스크립트) · 숫자 검수목록 167건 |
| 11.09 | 소싱인마켓 평가 질문 30개 · 검색(불용어·어미·동의어)·보류(어절 문서빈도·다른 행사)·충돌 부착 개선 · 백엔드 v0.3(검증·오류 통일·필수 여부 충돌·서식 라벨·점검 11·API 테스트) |
| 11.10 | **기능용 데이터 전처리** ① 제출 항목 18개 마감 확정: 공지 제목(~10/23)·EMS 화면 신청 가능 기간(~10/31)·부스 유형별 그래픽 마감(조립 11/11, 알파·프리미엄 11/9)·상대 기한(계약금 '인보이스 발행일로부터 7일' 등)을 근거와 함께 등록, 근거 없는 항목은 '공식 문서에 기한 없음'으로 확정(충돌 27→32) ② 깨진 표 9곳 교정(`data/sources/sourcing/corrections/table_fixes.json`, 점검 12: 숫자 보존) ③ 비상 시 운영 매뉴얼 24쪽을 그림에서 다시 전사(자동 추출본은 제목뿐이었음) ④ 대표 연락처 23건 사실값(이용 안내서 13쪽·비상연락망 24쪽·사무국), Library 연락처 탭을 팀 DB로 ⑤ 담당자(성명+직책) 줄의 이름·휴대폰·개인 이메일 가림(23줄) ⑥ 서식 중복 6건 묶음, 간지·목차 쪽 검색 제외. 답 구성은 줄·소제목·표 단위로 읽어 목록·짧은 표를 통째로 답함 |
| 11.10 | **LLM 연결(Claude API, 기본 꺼짐)** `backend/core/llm.py`: 키(`ANTHROPIC_API_KEY`)가 있으면 검색된 근거로 LLM이 답을 정리. 검색·보류·문서 간 차이·필수 여부는 코드가 정하고, LLM 답은 다시 검사(출처 번호 필수, 근거에 없는 숫자 하나라도 있으면 폐기 → 추출형). 규칙·검수값 답은 그대로 두고 '덧붙임'만. 하루 호출 상한·같은 질문 캐시·`/api/health` 사용량. 가짜 응답 테스트 통과, **실제 API 호출은 키 넣은 뒤 `scripts/llm_eval.py`로 검증 필요**. 근거 서랍: 답에 쓰인 부분 먼저 + 원문 접기(표는 표로) |
| 11.10 | **답 먼저(추출형 답변 구성기)** `backend/core/compose.py`: 근거 문장 나열 대신 질문 유형(연락처·기한·금액·규격·가능 여부)에 맞는 문장·표 행·FAQ 답을 맨 위에. 제출 항목 질문은 규칙 판정(필수 여부·마감·제출처), 금액 질문은 사실값 표, 문서마다 값이 다르면 출처별 값을 먼저 보여준다(하나를 고르지 않음). 구어체 질문('문의랑', '궁금하면', '뭐가 포함돼')이 '문서에 없는 표현'으로 보류되던 문제 수정. 인용 문장은 평가 74문항 142건 모두 근거 청크 원문과 일치(지어낸 문장 0). 화면: 직접 답 크게 + 관련 근거 접기, AI 어시스턴트 대화창을 화면 높이에 고정하고 안에서만 스크롤. Library '원문 파일' 탭(36건 바로 열기) |
| 11.10 | 팀 논의 결정안 작성 · **v0.4**: ask_log, 데모 지식 71청크 적재, EXPO DESK Lite 서버 연결(`/desk/`), 행사 데이터 소싱인마켓 2026으로 통일 |
| 11.10 | **원문 파일을 저장소에 포함**: `data/originals/` 36건(117MB, PDF 29·docx 2·hwp 2·xlsx 1·png 1·jpg 1 — 11/11 밤 실제 파일로 다시 셈. 처음 적은 "PDF 33·docx 2·png 1"은 틀린 내역이었다)을 커밋 → `git pull`만으로 로컬·배포본 모두 Library '원문 PDF 열기'·쪽 이동 동작. 원문 파일은 스트리밍 전송, `robots.txt`·`X-Robots-Tag: noindex` 추가 |
| 11.10 | **홀 도면 판독문 원본 대조**: AISAP 도면 판독 19청크(Hall A·B·C·D 2024 CAD 7쪽 + 2018 매뉴얼 C홀)를 원본 PDF 200dpi로 다시 그려 수치 대조 → 틀린 값 0, 플라츠 도면은 저해상도로 대조 불가. 기록 `data/sources/coex/aisap/_drawing_checks.json`, 상태 '도면 판독 · 원본 도면 대조 일치(사람 확인 전)'. Library 도면 문서에 도면 그림 표시, CAD PDF도 원문 연결(36건) |
| 11.10 | **무료 배포 준비(Render)**: 루트 `render.yaml`(Free · main push 시 자동 배포) + `docs/DEPLOY.md`. `HOST`/`PORT` 환경변수, `ADMIN_PASSWORD`가 있으면 관리자 화면·관리 API에 HTTP Basic 인증(devserver·FastAPI 공통), 새로 clone한 상태에서 빌드→기동 확인(RSS 57MB) |
| 11.10 | **첫 화면 = EXPO DESK**: `http://127.0.0.1:8000/` 을 열면 `/desk/`로 이동(전에는 초기 프로토타입이 떠서 '디자인 반영 안 됨'으로 보였음). 초기 프로토타입은 `frontend/legacy/`·`/legacy/`로 이동. 서버 시작 시 주소 안내 + 브라우저 자동 열기(`NO_BROWSER=1`로 끔), 정적 파일 `no-cache` |
| 11.10 | **원문 PDF 연결**: `scripts/link_originals.py`(파일명으로 매칭 → `data/originals/`, git 제외) + `/api/documents/{id}/file`. Library 문서 카드 '원문 파일' 배지, 열람 창 '원문 PDF 열기', 절·근거 청크마다 '원문 p.N ↗'(해당 쪽으로 이동). 지금 28건 연결(코엑스 PDF 10·소싱 첨부 PDF 15·서식 docx 2·도면 1). 첨부 추출본에 원본 파일명(source_file) 기록 |
| 11.10 | **정적 데모** `scripts/build_static_demo.py`: 서버 없이 브라우저 안에서 백엔드가 도는 데모(`backend/inproc.py` + `frontend/desk/inproc.js`, Pyodide) → `dist-demo/`를 Artifact 링크로 공유. `docs/NEXT_STEPS.md`(앞으로 할 작업) 추가 |
| 11.10 | **v0.9** 프런트 연결(현재 데이터 기준): `/api/facts`(사실값 조회) + 관리자 '사실값' 탭, 충돌 표에 팀 교차검증 수, Library 검색에서 제목 일치 문서 우선, 표 행을 문장 단위 근거로 분리('반입(전시) · 120cm 미만 · 7,900원'), ExBox 요금·규격·신청 기간 사실값 19건(coex_common), 동시 요청 시 SQLite 오류(bad parameter) 수정(연결 잠금) |
| 11.10 | **v0.8** 데이터 전처리 마무리: 코엑스 숫자 167건·소싱 전사 212건 원본 대조(틀린 값 0, 결과 xlsx), 팀 정형 속성 200개 → 사실값 185 적재(연락처 15 제외, 팀 불일치 C1~C17 연결, 사용자 표에는 미표시), ExBox 물류 매뉴얼 26쪽 그림 전사(검색 가능), 2D 위치 도면 4장 설명 문서 |
| 11.10 | **v0.7** 데이터: 팀 수집본 v1.3 적재(EMS 4~15쪽 검색), 충돌 +6(27건), 코엑스 PDF 4종 초안(비상·공사안전·Venue Guide·ExBox), 전사 교차검증 시트. 화면: Library 문서 열람(목차→원문), 소싱인마켓 시나리오 카드 16개, 사무국 공지 서버 연동, 근거 태그에 코엑스/행사 구분 |
| 11.10 | **v0.6** 관리자 모드 `/admin/`: 로우데이터(PDF·md·txt) 업로드·즉시 색인·빼기, 공지, 질문함 승인, 기록·평가·문서 목록 |
| 11.10 | **v0.5** 최소 기능 보강: To-Do·참가 조건 서버 저장(세션별), Library 분류 6종·키워드 검색, 챗봇에 현재 조건 표시·조건 반영 답변(관련 항목 판정) |
| 11.11 | **답 정확도 평가 + 답 구성 보완** `scripts/answer_eval.py`(질문 84개에 "답에 꼭 들어가야 할 말") · 제목이 답 머리가 되지 않게·파일명 줄 제외(`compose.py`) · 대용량 문서 7종 기본 검색 제외(`data/config/search_scope.json`, 검색 대상 1,280→899청크) · 수집자 메모 제외 · 지난 마감 표시 · 구어체 답에 해석 문구와 검수값 머리말. 정답이 들어 있는 답 56→70/84, 정답 없는 직접 답 7→2, 무답 보류 25/26 그대로(Claude 초안 질문·정답 문구 기준, **로컬 측정** — 배포본에 직접 보내 재면 69/84) — [`docs/DATA_AUDIT_20261111.md`](docs/DATA_AUDIT_20261111.md) |
| 11.11 밤 | **구어체 답변·인사 응대** `backend/core/talk.py`: 답 글의 문장 끝 어미만 해요체로("예정입니다"→"예정이에요", 숫자·낱말은 그대로, 근거 원문은 그대로) · "안녕"·"고마워요"·"뭘 물어볼 수 있어?"에 안내 답과 예시 질문 버튼(예전에는 "안녕"에 공지 인사말이 답으로 나갔다) · 제출 목록을 '조건 때문에 추가 / 모두가 내는 항목'으로 나눔. LLM이 꺼져 있어 문장을 새로 쓰지는 않는다 |
| 11.11 밤 | **전처리 2차** 전시홀 정보(소싱인마켓 = Hall C)·'항목 : 값' 줄·한 줄 머리글 18청크·'N분 전'·검수된 값으로 구제·관련 내용 주제어 검사. 답 정확도 로컬 70→75/84, **배포본 69→75/84**(일부는 평가 질문을 보고 고친 것, 질문·정답 문구는 Claude 초안) — [`docs/DATA_AUDIT_20261111.md`](docs/DATA_AUDIT_20261111.md) "11/11 밤 2차". **문서 수치 대조**: 원문 파일 내역·임베딩 측정표·"보류 판정은 같다"는 서술이 실제와 달라 고침 |
| 11.12 | **자료 7종 되돌림 · 구어 사전 문서 대조 · 답 30문항 문서 대조** 기본 검색에서 뺐던 7종을 모두 되돌리고(898 → 1,279조각) 순위만 조금 뒤로(`search_scope.json`의 `low_priority`). 구어 사전 95항목을 문서와 전수 대조해 문서에 그대로 나오는 말(콤프레셔·타카·토치·멀티탭·벽면·금연 등)은 그 말로 찾게 고침. 평가 표본 30문항의 사이트 답을 문서 원문과 대조: 답할 수 있는 25문항 중 맞다 21 · 부분 3 · 못 함 1(**Claude 판정**, [`docs/ANSWER_CHECK_20261112.md`](docs/ANSWER_CHECK_20261112.md)). 거기서 나온 것 수정: 날짜 질문에 금액표 머리 금지, 금지 문장이 있으면 보류하지 않음, 근거가 다루는 '문서마다 다른 값'을 LLM에 모두 전달(합판 손상비 단정 방지), 목록 질문은 LLM 근거 상위 5개, 내용 없는 표 이름표 줄 제외, 질문의 주제가 FAQ 질문에 있으면 그 FAQ 답 먼저('부스 위치는 누가 정하나요?'), 사전에 '부스 자리 → 부스 위치'. LLM 끈 답 84문항을 Claude가 모두 읽음(거짓 양성 1 · 답 머리 틀림 2 · 약한 답 3 → 앞의 셋 고침). 평가(LLM 끔): 정답이 든 답 83 / 84, 무답 보류 26/26. 테스트 50개 |
| 11.12 | **두 가지를 한 번에 묻는 말 · LLM 덧붙임 안전장치** "출입증은 언제 받고 주차는 어디에 해요?"를 물음 단위로 나눠 ①②로 답함(`talk.split_compound`, 규칙 기반 · 평가 세트 답 변화 0건). LLM 덧붙임에서 날짜·시각·금액 문장 제외(다른 항목 마감일을 하나로 단정한 사례 확인), 근거 본문 속 충돌을 모두 LLM에 전달. '어디에 내요' 제출 항목 질문, 직접 답 문장에 주제어 요구. LLM 켠 평가(배포본): 정답 문구가 든 답 79 / 84(끔 82), 무답 보류 26/26, 폐기 0 — 틀림 5건 중 3건은 표현만 다른 맞는 답(Claude 읽기 판정, 사람 판정 전). 테스트 50개 — [`docs/EVERYDAY_PROBE_20261112.md`](docs/EVERYDAY_PROBE_20261112.md) |
| 11.12 | **LLM 실제 연결 · 대화형 입력 처리** 배포본에서 Claude API가 처음 실제로 동작(키 401 → 워크스페이스 400 → temperature 400 순으로 풀림, [`docs/DEPLOY.md`](docs/DEPLOY.md) '안 켜질 때'). `ANTHROPIC_WORKSPACE_ID`·생각 수준(`LLM_EFFORT`) 지원, 검수된 답 머리는 LLM이 다시 쓰지 않음, LLM도 근거 부족이면 관련 답 보류. 문서를 찾을 일이 아닌 말(EMS 상태·대신 해 달라·상담원·되묻기·외국어·위기 표현)·낱말만 던진 말·오타(`backend/core/spell.py`)·"EMS가 뭐예요?" 처리. 팀 수집본의 수집자 메모 절 검색 제외(898청크). 새 질문 30개 첫 측정: 쓸 만한 답 17 · 일부 6 · 틀림 7(LLM 끔, Claude 판정). 테스트 49개 |
| 11.12 | **흔한 질문 점검과 보강** 평가 세트 밖 질문 38개를 새로 물어 보니 쓸 만한 답 13 · 일부 9 · 틀림 16이었다 → 23 · 10 · 5(Claude 판정, 이 문항을 보고 고친 값이라 새 질문 예상치가 아님) — [`docs/EVERYDAY_PROBE_20261112.md`](docs/EVERYDAY_PROBE_20261112.md). 행사 기본 정보(`backend/core/basics.py`) · 제출 항목 목록·부스 단가표 · 문서에 없는 주제 보류(`data/config/known_gaps.json`, **사람 확인 필요**) · 이어 묻는 질문(`talk.followup`, `/api/ask`의 `prev`) · 되는지 묻는 질문에 금지·가능 문장 먼저 · 붙은 표 머리행 수정. 평가 세트: 정답이 든 답 75 → 82 / 84, 직접 답으로 나간 답 35 → 32(그중 정답 33 → 31), 무답 보류 26/26(로컬) |
| 11.12 | **다루지 않는 주제 목록** `data/config/out_of_scope.json`(세무 신고·법률 분쟁): '세금 신고' 질문에 참가비 납부 안내가 나가던 것을 막음 — 소싱인마켓 무답 질문 보류 25/26 → 26/26(이 문항을 보고 넣은 목록). 일반 규칙 4가지는 맞는 답을 2~8개씩 잃고도 못 막아 버림. **문서·보고 대조 2차**: 근거 조각 전수 재확인(답한 133문항 403조각, 원문에 없는 것 0), "보여주는 문장은 원문 그대로"는 말투 변경 뒤 답 글에는 맞지 않아 고침, 숫자 검수 "틀린 값 0"의 대조 세기를 풀어 적고 그림 대조 22건 중 6건을 원본으로 재확인(일치), DATABASE.md의 11/05 수치에 현재 값 표기 |
| 11.11 | **구어체 질문 전처리** `data/glossary/colloquial.json`(구어→문서 용어 88항목(현재 91)·동사 어간 230여 개) + `backend/core/glossary.py`(서술어 가리기) + 두 단계 판정(`qa.py`): 예전 판정에서 떨어진 질문만 사전으로 이어 다시 보고, 통과하면 직접 답이 아니라 **"관련 문서 내용"** 으로 안내(임베딩 순위로 확인). 예전에 답하던 82문항은 답·출처 동일. 미리 고정한 홀드아웃 40문항: 답함 10→20/30, 무답 보류 10→9/10(사전 1차분), 보강 뒤 26/30·10/10(맞춰진 값). Claude 초안 질문 기준 — [`docs/QUESTION_PREP.md`](docs/QUESTION_PREP.md) |
| 11.11 | **임베딩 하이브리드 검색** `backend/core/embed.py`·`unigram.py`·`pipeline/build_embeddings.py`: multilingual-e5-small(ONNX 8비트, 서버 안에서 실행)로 청크 1,280개를 벡터화하고 BM25 순위와 RRF로 결합(`EMBEDDINGS=on`). 보류 판정은 키워드 근거 그대로 → 144개 질문에서 답함/보류 동일. 말 바꾼 질문 5위 안 정답 18/53 → 34/53, 기존 질문 62/62 유지(1위 47 → 47). 보류한 질문에 "참고로 볼 만한 문서" 표시. 측정은 Claude 초안 질문 기준 — [`docs/EMBEDDING.md`](docs/EMBEDDING.md) |
