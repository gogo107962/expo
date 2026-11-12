# EXPO FLOW AI 지식 DB (expo.db) 설명서

빌드일 2026-11-05 · 스키마 v1 · `backend/pipeline/schema.sql`, `backend/pipeline/build_db.py`

이 문서는 "우리 DB가 무엇을, 왜, 어떻게 담고 있는가"를 팀원이 발표·개발 때 그대로 설명할 수 있도록 쓴 것이다. 수치는 모두 2026-11-05 빌드 결과다(`data/db/build_report.md`). **지금 값은 다르다 — 2026-11-12 기준: 문서 226 · 청크 2,350(기본 검색 대상 899) · 사실값 419 · 충돌 32(소싱인마켓 28) · 행사 32 · 빌드 점검 13종.** 아래 본문의 개수는 11/05 시점의 설명으로 읽을 것.

## 1. 한 줄 요약

공식 자료 179개 문서를 청크 1,948개로 나눠 넣고, 그 위에 **규칙(제출 항목 38개)·사실값(159개)·충돌(18개)·근거 인용(61개)** 을 문서·쪽·원문 인용과 연결해 둔 SQLite 파일 하나(3.4MB)다. 챗봇의 숫자·필수 여부는 LLM이 아니라 이 표에서 나온다.

## 2. 원칙

| 원칙 | DB에서 어떻게 지키나 |
|---|---|
| 파일이 원본, DB는 결과물 | `build_db.py`가 매번 DB를 지우고 새로 만든다. 원본 65개 파일의 sha256을 `build_sources`에 적는다. DB를 손으로 고치지 않는다 |
| 모든 답에 출처 | `chunks`는 문서·쪽·절 경로, `facts`·`evidence`는 문서·위치·원문 인용을 갖는다. 인용은 빌드 때 원문에서 다시 찾아 `quote_verified`에 적는다(61건 중 검증 대상 26건 모두 일치) |
| 모르면 '미확인', 다르면 '확인 필요' | 출처 URL·게시일을 모르면 글자 그대로 `미확인`. 문서끼리 값이 다르면 `conflicts`에 넣고 `status='사무국 확인 필요'`. 빌드는 어느 값도 고르지 않는다 |
| 판정은 규칙, 설명은 LLM | 필수 여부는 `requirement_items.condition_expr`, 마감일·금액은 `facts`. LLM은 사용자 문장을 조건으로 바꾸고 근거를 설명하는 데만 쓴다 |
| OCR은 근거로 쓰지 않음 | `chunks.content_type='OCR'`은 `searchable=0`. 사람이 옮긴 글자는 `human_transcribed=1` + `review_status='사람 검수 필요'` |
| 행사 범위 분리 | 모든 문서에 `event_scope`. 검색은 "선택 행사 + coex(공통)"로만 |
| 개인정보 없음 | 디렉토리 담당자 필드 제외, 게시글 속 휴대폰 번호는 `01X-****-****`로 가림 |
| 새 기술 최소화 | SQLite 표준만. 벡터는 `chunk_vec`에 BLOB로 넣을 자리만 있음(현재 0행) |

## 3. 파일 위치와 빌드

```
data/db/expo.db            지식 DB (저장소에 넣지 않음 — 빌드로 만든다)
data/db/build_report.md    빌드 리포트(행 수·점검 결과)
backend/pipeline/schema.sql
backend/pipeline/build_db.py
data/rules/coex_common.json  코엑스 공통 문서 간 충돌(신규)
```

```
python -m backend.pipeline.build_db           # 빌드 + 리포트 출력 (약 10초)
python -m backend.pipeline.build_db --check   # DB를 쓰지 않고 점검만
```

빌드는 입력 파일만 읽는다. 정제본 md나 규칙 json을 고친 뒤 다시 돌리면 그대로 반영된다.

## 4. 무엇을 읽어서 만드나 (입력 원본)

| 입력 | 내용 | DB에 들어가는 곳 |
|---|---|---|
| `data/sources/coex/library/정제본/*.md` (8개) | 팀원 정제 코엑스 문서 5 + 추가 정제 3. YAML 머리말, `<!-- p.N -->` 쪽 표시 | `documents`(origin=coex_md), `chunks` |
| `…/library/_source_metadata_supplement.json`, `_originals_manifest.json` | 출처 URL·게시일 보충, 원본 파일 sha256 | `documents.source_url/posted/raw_sha256`, `forms` |
| `data/processed/master_manifest.json`, `chunks.jsonl`, `raw_catalog.json` | 기존 파이프라인(`build.py`) 결과: 소싱인마켓 매뉴얼·첨부·FAQ·코엑스 웹 기록, 문서 130개·청크 752개 | `documents`(origin=manifest), `chunks` |
| `data/raw/*.json` (2개) | 쪽 단위 원문: 푸드위크 가이드, 코엑스 이용 안내서 추출본 | `documents`(origin=raw_json), `chunks` |
| `data/sources/sourcing/homepage/*` | 공식 홈페이지 2차 수집: 페이지 34, 게시판 5(글 597), 디렉토리 401 | `documents`(origin=homepage_*), `chunks`, `directory` |
| `data/rules/sourcing2026.json`, `foodweek2026.json` | 조건·제출 항목·가격·마감 후보·알려진 충돌 | `conditions`, `requirement_items`, `evidence`, `facts`, `conflicts` |
| `data/rules/coex_common.json` | 급배수 주의사항 ↔ 시설운영규정 조문 차이 2건 | `conflicts`, `facts` |
| `data/processed/structured.json` | 일정 17·비용 17·전시홀 5·협력업체 705 | `facts`, `halls`, `partners` |
| `data/sources/events.json` | 행사 31개 | `events` |
| `data/sources/records/coex_lease_forms.json` | 코엑스 신청서 목록 7건 | `forms` |
| `data/eval/questions.json`, `holdout.json` | 푸드위크 평가 질문 30 + 14 | `eval_questions` |

## 5. 테이블 설명

핵심 9개 + 참고 3개 + 평가 3개 + 빌드 기록 3개. 여러 값이 들어가는 필드(audience, topics, halls, fields …)는 JSON 배열 문자열이다.

### 5-1. 문서·검색

**`events`** (32행) — 행사. `event_id`가 모든 범위 분리의 기준. `coex`는 전시장 공통, `sourcing2025`는 지난 회차. `has_rules=1`은 규칙 파일이 있는 행사(소싱인마켓·푸드위크).

**`documents`** (179행) — 정제본 1개 = 1행. 공통 머리말 v1(DB 계획서 5장) 필드를 모두 가진다.

| 필드 | 뜻 | 비고 |
|---|---|---|
| `event_scope` | coex / sourcing2026 / sourcing2025 / foodweek2026 / 다른 행사 FAQ id | 검색 필터 1순위 |
| `audience`, `stage`, `topics`, `halls` | 대상·단계·주제·홀 | 코엑스 md는 팀원 머리말 값, 나머지는 자동 추정(`meta_auto=1`, 171개) |
| `source_url`, `source_posted`, `source_version`, `collected_at` | 출처·게시일·판·수집일 | 모르면 `미확인` |
| `validation_status` | 검수 상태 | 원문 대조 완료 / 사람 검수 필요 / 팀원 정제본으로 대체 … |
| `superseded_by` | 이 문서를 대체하는 문서 | 내 이용 안내서 추출본 → 팀원 정제본 1건 |
| `origin` | 어느 입력에서 왔나 | coex_md 8 · manifest 130 · raw_json 2 · homepage_page 34 · homepage_post 5 |

**`chunks`** (1,948행, 검색 대상 1,154행) — 검색 단위.

| 필드 | 뜻 |
|---|---|
| `heading_path` | '제2장 전시장 시설운영 > 제4절 제한' 같은 절 경로. 본문 첫 줄에도 `[절 경로]`로 붙어 있어 검색어와 같이 매칭된다 |
| `page_from`, `page_to` | 원본 쪽. 쪽이 없는 웹 글은 `loc`에 URL·글 번호 |
| `content_type` | 본문 1,942 · 표 286 · 사람 전사 63 · 도면 판독 19 · OCR 38(검색 제외) — 2026-11-10 기준 |
| `human_transcribed` | 그림을 사람이 보고 옮긴 구간이면 1 (100개) |
| `review_status` | 원문 대조 완료 / 사람 검수 필요(그림 전사) / 지난 회차 / 문서 간 차이 … |
| `searchable` | 기본 검색 포함 여부 (아래 6장 규칙) |

**`chunk_vec`** (0행) — 임베딩을 추가할 때 채운다. `vector`는 float32 BLOB.

### 5-2. 근거·사실값·충돌

**`facts`** (159행) — 날짜·금액·수치 한 출처 = 한 행. 같은 주제에 출처가 셋이면 세 행이다.

| origin | 행 | 내용 |
|---|---|---|
| rules | 79 | 규칙 파일의 마감 후보·단가·충돌 출처 (`sourcing2026:apply_deadline#1` 같은 id) |
| structured | 34 | 일정 17 + 비용 17 (기존 구조화 표) |
| rental_table | 46 | 2026 임대료·관리비 예치금 표(홀 8개 × 열) — 원본 DOCX와 숫자 일치 확인 |

`value_raw`는 원문 표기 그대로("10.23", "36,540,000"), `value_norm`은 정규화("2026-10-23", "36540000"). `quote`가 있는 115행은 모두 원문에서 다시 찾아 확인했다.

**`conflicts`** (18행) + **`conflict_facts`** (42행) — 문서 간 값 차이. 소싱인마켓 16건(참가신청 마감 10.23/10.30/10.31, 잔금 마감, 부대시설 기한, 부스 높이, 입장료 …) + 코엑스 공통 2건(급배수 조문 28·29조). 모두 `status='사무국 확인 필요'`. 사람이 확정하면 `decided_value`·`decided_by`·`decided_at`을 채운다 — 이건 규칙 파일에 적고 재빌드한다.

**`evidence`** (61행) — 제출 항목의 근거. `requirement_items`(event_id, item_id) ↔ 문서·위치·인용. 소싱인마켓 항목 18개 중 17개가 근거를 가짐(`balance`는 규칙 파일에 sources 없음 → 보완 필요).

### 5-3. 판정

**`conditions`** (28행) — 행사별 조건 정의. 소싱인마켓 16(부스 유형 enum, 추가 전기 number, 냉장·급배수·위험물·중량물·보세·자체시공·복층·야간작업 … bool) + 푸드위크 12(이번 빌드에서 규칙 파일에 추가).

**`requirement_items`** (38행) — 제출 항목. 소싱인마켓 18(필수 6 · 조건부 필수 7 · 선택 5), 푸드위크 20.

| 필드 | 뜻 |
|---|---|
| `condition_expr` | `always` / `hazardous` / `booth == '독립'` / `booth in ['조립','알파','프리미엄']` / `power_kw > 0`. 백엔드 `rules.py`가 직접 파싱(파이썬 eval 아님). 빌드 점검 8번이 모든 키가 `conditions`에 있는지 확인 |
| `deadline_fact_id` | 마감일이 하나면 그 사실값 |
| `deadline_rule` | 날짜가 아닌 상대 기한(예: '계약금 인보이스 발행일로부터 7일 이내', '작업 당일 16:00까지') |
| `deadline_by_booth` | 부스 유형별 마감 `{"조립": fact_id, …}` — 시공사가 달라 날짜가 다른 항목(그래픽 제출) |
| `deadline_note` | 마감에 대한 확인 메모('공식 문서에 기한 없음 — 확인한 문서 …', '공지 제목은 ~10/23, EMS 화면은 ~10/31') |
| `deadline_conflict_id` | 마감일 후보가 여럿이면 충돌을 가리킴(참가신청·잔금). 이때 D-day는 계산하지 않고 후보를 모두 보여준다 |
| `level_conflict_id` | 필수/선택 표기가 문서마다 다르면 충돌을 가리킴(소싱 부대시설 신청서·체험 이벤트, 푸드위크 장치공사 신고서·위험물 등 3종). 판정은 "필수 여부 확인 필요"로 나가고 후보·출처를 함께 보여준다. 규칙 파일 `known_conflicts[].kind == "필수 여부"`를 항목 id 접두 또는 `items` 목록으로 연결 |
| `where_to_submit`, `submitter_role` | EMS 경로, 담당(참가기업/시공업체/사무국) |

**`forms`** (36행) — 서식. 코엑스 신청서 목록 7 + 팀 공유 서식 파일 23(sha256 포함) + 소싱인마켓 신청서 양식 문서 6. `fields`(기재 항목)는 24건에 자동 추출 초안이 들어 있다(`scripts/extract_form_fields.py`가 DOCX/XLSX의 표 셀·`라벨:` 줄에서 뽑아 `_form_fields.json`에 저장 → 빌드가 sha256으로 맞춰 적재; HWP 2종은 정제본 텍스트에서). **사람 검토 전**이며 `note`에 그렇게 적혀 있다. `related_item`으로 제출 항목(self_build·facility·hazardous·overtime·badge)과 연결되어 ① 제출 전 점검의 `forms`에 붙는다.

### 5-4. 참고·평가·빌드 기록

- **`partners`** 705 — 코엑스 서비스 협력업체(분류·회사·대표번호·홈페이지). **`halls`** 5 — 홀별 면적·수용 부스. **`directory`** 401 — e-소싱 참가업체(2025: 144, 2024: 257), 담당자 필드 없음.
- **`eval_questions`** 74 — 푸드위크 dev 30 + holdout 14, 소싱인마켓 dev 20 + holdout 10(`qtype` 정상/충돌/근거없음/교란/역할, `conditions`에 기대 충돌 id). `gold_refs`는 [[문서, 쪽|null]].
- **`eval_runs`·`eval_results`** — `python -m backend.eval.run`이 쓴다. 빌드는 이 두 표를 지우지 않는다.
- **`build_info`**, **`build_sources`**(원본 68개 sha256), **`build_checks`**(점검 13종 결과).

## 6. 적재 규칙 (어떤 자료가 검색에 들어가나)

| 자료 | `searchable` | 이유 |
|---|---|---|
| 코엑스 공통 문서 8개 (418/472 청크) | 1 | 전시장 공통 규정. 사람 전사 구간은 검색되되 "검수 전" 표시 |
| 소싱인마켓 매뉴얼·첨부·FAQ·1차 홈페이지 | 1 | 시범 행사 핵심 자료 |
| 소싱인마켓 2025 자료 (67 청크) | 0 | 지난 회차. `include_archive` 옵션에서만 |
| 홈페이지 2차 수집: 새 페이지 23개 | 1 | 참가혜택·바이어·프로그램 등 1차에 없던 내용 |
| 홈페이지 2차 수집: 1차와 겹치는 11개 | 0 | 1차본이 규칙·충돌 인용과 연결돼 있음. 글자가 다르면 "사이트 변경 후보"로 보고(다음 빌드에 추가 예정) |
| 홈페이지 기타·추가 발견 메뉴(로그인·약관 등) | 0 | 보조 화면 |
| 공지사항 게시글: 2026년 글 | 1 / 그 외 0 | 2021~2025 공지는 지난 회차 안내 |
| 보도자료·트렌드리포트·갤러리·지원사업 게시글 | 0 | 참가 준비 업무와 관련 약함(추정). 검색 결과를 흐릴 수 있음 |
| 내 이용 안내서 추출본 (`coex2026-hall-guide`) | 0 | 팀원 정제본으로 대체(`superseded_by`). 기존 청크 ID·평가 근거 보존용으로 적재 |
| 다른 행사 FAQ 17개 | 1 (행사 필터로 분리) | 교란 질문 시험용. 소싱인마켓을 선택하면 검색되지 않음 |
| 참가업체 디렉토리 | 표만 | 업무 질문과 무관 |
| 검색 대상 중복 청크 | 뒤의 것 0 | 점검 9번이 자동 처리(1건) |

## 7. 청킹 규칙

| 문서 유형 | 단위 | 쪽 번호 |
|---|---|---|
| 코엑스 md | `##`/`###` 절. 표는 통째로(`content_type=표`) | `<!-- p.N -->` 추적, 절이 쪽을 넘으면 `page_from`~`page_to`. 게이트 미디어 md는 제목 안 `(p.N)`도 인식 |
| 기존 청크 752개 | 기존 절 단위 유지, ID 유지 | 기존 `loc`("3쪽", "1쪽~2쪽") 파싱 |
| 홈페이지 페이지 | 페이지 1개 = 1청크(탭 글 포함) | 없음, `loc`=URL |
| 게시글 | 1글 = 1청크 | 없음, `loc`=글 URL |
| 모든 청크 | 1,000자 넘으면 문단 → 문장 → 글자 순으로 나눔 | 나뉜 조각은 같은 쪽·절 경로를 상속 |

모든 청크 본문 첫 줄에 `[문서·절 경로]`가 붙는다. 검색 토큰(기존 `text.py`: 조사 제거 + 2글자 조각)이 절 제목과도 맞도록 한 것이다.

## 8. 빌드 점검 12종 (2026-11-09 결과 · 2026-11-10에 점검 10 확장·점검 12 추가)

> 2026-11-11 추가: **점검 13** = 기본 검색 범위. `data/config/search_scope.json`에 적힌 문서(대용량 7종)의 청크를 검색에서 뺀다(문서·청크는 남아 Library에서 열림). 없는 문서 ID가 적혀 있으면 경고.
>
> 2026-11-10 추가: **점검 10** = 담당자(성명+직책) 줄의 이름·휴대폰·개인 이메일을 빌드 때 가리고 남은 것이 없는지(회사 전화 칸에 실린 휴대폰 번호는 유지 — 팀 결정 필요). **점검 12** = 깨진 표 교정(`data/sources/sourcing/corrections/table_fixes.json`)이 원문에 그대로 적용됐는지 — find가 원문에 없거나 find·replace의 숫자가 하나라도 다르면 실패.
> 표 `forms`에 `duplicate_of`(같은 서식이 웹 목록·공유 파일 두 경로로 들어온 경우 대표 서식) 추가. 간지·표지·목차 쪽 청크는 `searchable=0`.

| # | 점검 | 결과 | 내용 |
|---|---|---|---|
| 1 | 머리말 필수 필드(source_url·version·validation_status) | 통과 | 빈 값 0 |
| 2 | 청크 ≤ 1,000자(+200 허용), 빈 청크 0 | 통과 | |
| 3 | 청크 없는 문서 | 경고 | 16개 — 그림만 있는 매뉴얼 페이지(sourcing2026-manual-09 등), 로그인 화면, 부스배치도 페이지. 문서 목록에는 남김 |
| 4 | 코엑스 md → 청크 글자 보존율 ≥ 90% | 통과 | 8개 모두 100~106% |
| 5 | 참조 무결성(superseded_by·event_scope·conflict_facts) | 통과 | |
| 6 | 근거·사실값 인용이 원문에 있음 | 통과 | evidence 66/66, facts 122/122 (잔금 항목 근거 3건, 푸드위크 20개 항목 인용 채움) |
| 7 | OCR 청크 검색 제외 | 통과 | |
| 8 | 조건식 키가 conditions에 있음 | 통과 | 푸드위크 규칙에 conditions 12개 추가 후 통과 |
| 9 | 검색 대상 중복 청크 | 경고 | 1개 자동 제외 |
| 10 | 게시글 휴대폰 번호 | 통과 | 6개 청크의 번호를 가림 |
| 11 | 홈페이지 1차(2026-10)·2차(2026-11-03) 수집본 수치·날짜 비교 | 경고 | 겹치는 11쪽을 difflib 유사도 + 한쪽에만 있는 수치로 비교. 2쪽(전시회 개요·아카이브)에서 2차에만 있는 수치 → 수집 범위 차이이지 값 변경은 아님. 표는 build_report '홈페이지 수집본 비교' |

## 9. 기능별로 DB를 어떻게 쓰나 (SQL 예)

**② 조건별 필수 판정** — 소싱인마켓 항목과 조건식, 마감일(단일/충돌), 근거 수

```sql
SELECT i.item_id, i.level, i.condition_expr,
       COALESCE(f.value_norm, '(충돌: '||i.deadline_conflict_id||')', '-') AS deadline,
       (SELECT COUNT(*) FROM evidence e WHERE e.event_id=i.event_id AND e.item_id=i.item_id) AS evidence_n
FROM requirement_items i LEFT JOIN facts f ON f.fact_id = i.deadline_fact_id
WHERE i.event_id = 'sourcing2026' ORDER BY i.level, i.item_id;
```
→ `apply`(참가신청)는 마감이 `(충돌: sourcing2026:apply_deadline)`으로 나온다. 화면은 날짜 대신 후보 3개를 보여준다.

**③ 충돌 보류** — 한 충돌의 출처별 값

```sql
SELECT c.topic, c.status, f.value_raw, f.ref_title, f.loc, f.quote
FROM conflicts c JOIN conflict_facts cf USING(conflict_id) JOIN facts f USING(fact_id)
WHERE c.conflict_id = 'sourcing2026:apply_deadline';
```
→ 10.23(FAQ 1번·홈페이지 부스신청·EMS 매뉴얼 1쪽), 10.30(매뉴얼 주요일정), 10.31(EMS 화면 전사). 상태 '사무국 확인 필요'.

**③ 근거 질의응답** — 검색 후보 집합

```sql
SELECT c.chunk_id, c.content, c.page_from, d.title, d.source_url, c.human_transcribed, c.review_status
FROM chunks c JOIN documents d USING(doc_id)
WHERE d.event_scope IN ('sourcing2026','coex') AND c.searchable = 1 AND c.content_type <> 'OCR';
```
→ 910개 청크. 여기에 BM25(기존 `index.py`)를 돌린다. 스모크 테스트 "급배수 Y자 라인을 직접 시공해도 되나요?"의 상위 3건은 급배수 주의사항·협력업체 매뉴얼 9장·시설운영규정 제4절이었다.

**① 제출 전 점검** — ②의 결과에 `facts`(마감일·단가)와 `forms`를 붙인다. 상태는 항상 "제출 여부 확인 필요"(EMS 연동 없음).

## 9-1. 2026-11-10 데이터 추가분

| 추가 | 내용 | 검색 |
|---|---|---|
| 데모 지식(AISAP) 19문서 71청크 | 코엑스 홀 A~D·더플라츠 웹, CAD 도면 9건 판독문 | 59청크 검색(주차·시설정보 2문서는 팀 정제본과 겹쳐 제외) |
| 팀 수집본 v1.3 23문서 177청크 | 같은 소싱인마켓 매뉴얼을 독립 정제한 세트(`data/sources/sourcing/team_v13/`) | EMS 화면 4~15쪽 16청크만 검색, 나머지는 교차검증·참고 |
| 코엑스 PDF 4종 | 비상 시 운영 매뉴얼(24쪽), 공사안전관리 교육자료(42쪽), Venue Guide 2025(23쪽), ExBox 물류 매뉴얼(26쪽, 그림만) — `scripts/pdf_to_md.py` 자동 추출 초안, `validation_status: 텍스트 추출본 · 원문 대조 전` | 텍스트 쪽만 검색(79청크), OCR 쪽 67청크는 검색 제외 |
| ExBox 물류 매뉴얼 그림 전사 | 26쪽 전부 이미지라 OCR 초안을 버리고 Claude가 원본 그림(80·150dpi)을 보고 옮겨 적음(요금표·규격·신청 기간·FAQ·취급금지품목). 담당자 휴대전화는 가림. `HUMAN_PAGES`에 등록 → 사람 전사(검수 필요)로 검색 대상 | 28청크 검색 |
| 2D 위치 도면 설명 `coex-floor-diagrams-2d` | 1F·2F 측면, Hall A 평면 라벨 전사. '3F 측면.png'은 1F 파일과 sha256이 같아 재수집 대상 | 5청크 |
| 팀 정형 속성 → facts 185 | `문서별/*_정형데이터.json` 200개 중 연락처·담당자 15개 제외. `fact_id = team:<doc>:<n>`, origin `team_v13`. 팀 불일치 C1~C17 → 우리 `known_conflicts`에 `conflict_facts`로 연결(C14는 우리 본문에 없어 미연결, C17은 참가신청·부대시설만). OCR 원문을 그대로 적은 12건은 교정본의 같은 표 행을 인용으로 대체(`인용은 교정본 행`). `KnowledgeDB.conflict()`는 기본적으로 팀 facts를 사용자 표에서 빼고 `team_confirms` 수만 센다 | 점검 6: facts 320/320 |
| 충돌 6건 | 팀 불일치 C6·C8·C11·C12·C13·C16 반영 → 소싱 23·전체 27건 | — |

교차검증: 우리 사람 전사 62청크의 숫자 246개 중 팀 전사와 같은 쪽에서 34개 확인(가격표·시설현황·부대사용·개요 전부 일치). 나머지는 팀 세트가 다루지 않은 홍보 페이지 → `data/db/소싱_전사_교차검증_20261110.xlsx`.

원본 대조(2026-11-10, Claude): 코엑스 숫자 검수목록 167건 → 135 OCR 일치(같은 쪽 73 · 앞뒤 쪽 37 · 같은 절 ±4쪽 25 — 뒤로 갈수록 약한 대조) · 22 그림 대조 일치(11/12에 22건 전부를 원본 쪽을 다시 그려 확인 — 일치. ±4쪽 25건도 24건을 해당 쪽에서 확인 — 일치, 1건은 정제본 안내 문구라 대상 아님. xlsx "원본 쪽 재확인" 열) · 9 조각 · 1 쪽 미상(`data/db/숫자_검수목록_코엑스정제본_20261109.xlsx`). 소싱 전사 212건 → 203 OCR 일치 · 9 그림 대조 일치, 틀린 값 0(`소싱_전사_교차검증_20261110.xlsx`). 정제본 쪽 표기 오류 2건(게이트 치수표 '2쪽'→원본 4·6·7·8, 입구현판 '30쪽'→61)은 정제본 수정 대상.

## 10. 알려진 한계와 다음 할 일

| 한계 | 할 일 | 담당(안) |
|---|---|---|
| 사람 전사 구간 128청크(코엑스 65 + 소싱인마켓 63)가 사람 검수 전 | 숫자는 Claude가 원본과 대조해 틀린 값 0 확인 → 팀원이 xlsx 결과 훑어 서명, ExBox 26쪽·2D 도면은 원본 PDF와 대조 | 임서현 |
| ~~`balance` 근거 없음, 푸드위크 인용 없음~~ → 채움(2026-11-09) | 푸드위크 인용은 Claude가 정제본에서 골랐으므로 원문 대조 | 김하영 |
| `forms.fields` 자동 추출 초안(검토 전) | 24건 라벨 검토·정리, 서류 사전검증(D)에 쓸 필수 항목 표시 | 6주차 |
| ~~홈페이지 1차·2차 비교 미구현~~ → 점검 11 추가 | 수치 차이가 나오면 규칙 파일 known_conflicts 갱신 | Claude |
| 벡터 없음 | Recall@5 측정 후 필요 시 bge-m3로 `chunk_vec` 채움 | 임서현 |
| 소싱인마켓 평가 질문 30개는 Claude 초안 | 검토 시트(`data/eval/소싱인마켓_평가질문_검토시트_20261109.xlsx`)로 검토 후 손대지 않은 holdout 10개 추가 | 김형준 |
| `documents.audience/stage` 171개가 자동 추정 | 필요한 문서부터 사람이 확인해 머리말에 적기 | 전원 |
| ~~백엔드가 아직 `data/raw`를 읽음~~ → expo.db 연결 완료(v0.2-db), API 정리·테스트 완료(v0.3) | 프런트 `/api/judge`·충돌 표시 연결 | 유승현 |

## 11. 재빌드 절차

1. 정제본 md 또는 규칙 json을 고친다(저장소에서).
2. `python -m backend.pipeline.build_db --check`로 점검만 먼저 본다.
3. 점검이 통과하면 `python -m backend.pipeline.build_db`로 `expo.db`를 다시 만든다.
4. `data/db/build_report.md`를 커밋한다(DB 파일 자체는 커밋하지 않음).
5. 서버를 다시 켠다(서버는 시작할 때 DB를 읽는다).
