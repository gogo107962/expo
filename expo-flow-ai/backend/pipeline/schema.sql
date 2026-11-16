-- EXPO FLOW AI 지식 DB (expo.db) 스키마 v1 — 2026-11-05
-- 원칙: 파일(정제본 md·규칙 json)이 원본, 이 DB는 build_db.py가 매번 새로 만드는 결과물.
--       서버는 읽기만 한다. 사용자가 만드는 데이터(질문함·공지·승인 FAQ)는 expoflow.db(store.py)에 따로 둔다.
-- 여러 값 필드(audience, topics, halls, fields …)는 JSON 배열 문자열로 저장한다.

PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

-- 행사 (코엑스 공통은 event_id='coex')
CREATE TABLE events (
  event_id      TEXT PRIMARY KEY,
  name          TEXT NOT NULL,
  series        TEXT,
  year          INTEGER,
  period_start  TEXT,           -- YYYY-MM-DD, 모르면 NULL
  period_end    TEXT,
  venue         TEXT,
  hall          TEXT,
  organizer     TEXT,
  homepage      TEXT,
  ems_url       TEXT,
  has_rules     INTEGER NOT NULL DEFAULT 0,   -- 규칙 파일(data/rules)이 있는 행사
  note          TEXT
);

-- 문서 (정제본 1개 = 1행). 공통 머리말 v1 (DB 계획서 5장)
CREATE TABLE documents (
  doc_id            TEXT PRIMARY KEY,
  event_scope       TEXT NOT NULL REFERENCES events(event_id),  -- coex / sourcing2026 / sourcing2025 / foodweek2026 / <faq 행사 id>
  title             TEXT NOT NULL,
  source_owner      TEXT NOT NULL,          -- 발행 기관
  doc_type          TEXT NOT NULL,          -- 규정 / 매뉴얼 / FAQ / 요율표 / 전시회 정보 …
  audience          TEXT,                   -- JSON 배열: 참가업체·주최자·시공업체·참관객
  stage             TEXT,                   -- JSON 배열
  topics            TEXT,                   -- JSON 배열
  halls             TEXT,                   -- JSON 배열
  source_file       TEXT,
  source_url        TEXT NOT NULL,          -- 모르면 '미확인'
  source_posted     TEXT,                   -- 게시일, 모르면 '미확인'
  source_version    TEXT NOT NULL,
  collected_at      TEXT NOT NULL,
  validation_status TEXT NOT NULL,          -- 원문 대조 완료 / 사람 검수 필요 / 격리 / …
  superseded_by     TEXT REFERENCES documents(doc_id),
  cleaned_path      TEXT,                   -- 저장소 안 정제본 경로
  raw_sha256        TEXT,
  meta_auto         INTEGER NOT NULL DEFAULT 0,  -- audience/stage를 자동 추정한 문서 = 1
  origin            TEXT NOT NULL,          -- 어느 파이프라인에서 왔나: coex_md / manifest / raw_json / homepage_page / homepage_post
  note              TEXT
);

-- 검색 단위
CREATE TABLE chunks (
  chunk_id          TEXT PRIMARY KEY,
  doc_id            TEXT NOT NULL REFERENCES documents(doc_id),
  seq               INTEGER NOT NULL,       -- 문서 안 순서
  heading_path      TEXT,                   -- '2. 전시장 시설 > 제28조 …'
  page_from         INTEGER,
  page_to           INTEGER,
  loc               TEXT,                   -- 쪽이 없을 때 위치 설명(URL·게시글 번호 등)
  content           TEXT NOT NULL,          -- 검색·답변이 쓰는 글
  display           TEXT,                   -- Library 화면용 글(줄바꿈 복원 + 줄 정리 layout_fixes). 비어 있으면 content와 같다. 검색·답변은 쓰지 않는다
  display_title     TEXT,                   -- Library 화면용 소제목(쪽 번호 대신 내용을 읽고 붙인 제목, chunk_titles.json). 검색·답변은 쓰지 않는다
  content_type      TEXT NOT NULL,          -- 본문 / 표 / 사람 전사 / OCR / 사무국 답변
  human_transcribed INTEGER NOT NULL DEFAULT 0,
  review_status     TEXT NOT NULL,          -- 원문 대조 완료 / 사람 검수 필요 / 검수 완료 / 지난 회차
  searchable        INTEGER NOT NULL DEFAULT 1,
  char_count        INTEGER NOT NULL
);
CREATE INDEX idx_chunks_doc ON chunks(doc_id);
CREATE INDEX idx_chunks_search ON chunks(searchable, content_type);

-- 벡터 (임베딩을 추가할 때만 채움)
CREATE TABLE chunk_vec (
  chunk_id  TEXT PRIMARY KEY REFERENCES chunks(chunk_id),
  model     TEXT NOT NULL,
  dim       INTEGER NOT NULL,
  vector    BLOB NOT NULL                   -- float32 little-endian
);

-- 판정용 조건 정의 (행사별)
CREATE TABLE conditions (
  event_id  TEXT NOT NULL REFERENCES events(event_id),
  cond_key  TEXT NOT NULL,
  label     TEXT NOT NULL,
  type      TEXT NOT NULL,                  -- bool / enum / number
  options   TEXT,                           -- enum이면 JSON 배열
  PRIMARY KEY (event_id, cond_key)
);

-- 제출 항목 (필수/조건부 필수/선택)
CREATE TABLE requirement_items (
  item_id              TEXT NOT NULL,
  event_id             TEXT NOT NULL REFERENCES events(event_id),
  phase                TEXT,                -- 신청 전 / 승인 후 / 행사 전 / 현장 …
  name                 TEXT NOT NULL,
  level                TEXT NOT NULL,       -- 필수 / 조건부 필수 / 선택
  condition_expr       TEXT NOT NULL,       -- always | <key> | <key> == 'v' | <key> in [..] | <key> > n
  where_to_submit      TEXT,
  submitter_role       TEXT NOT NULL DEFAULT '참가기업',
  form_id              TEXT,
  deadline_fact_id     TEXT,                -- 단일 마감일이면
  deadline_conflict_id TEXT,                -- 마감일 후보가 여럿이면 충돌을 가리킴
  level_conflict_id    TEXT,                -- 필수/선택 표기가 문서마다 다르면 충돌을 가리킴
  deadline_rule        TEXT,                -- 날짜가 아닌 상대 기한('인보이스 발행일로부터 7일 이내', '작업 당일 16:00까지')
  deadline_by_booth    TEXT,                -- 부스 유형별 마감 {"조립": fact_id, …} (JSON)
  deadline_note        TEXT,                -- 마감에 대한 확인 메모('공식 문서에 기한 없음 — 확인한 문서 …')
  note                 TEXT,
  PRIMARY KEY (event_id, item_id)
);

-- 항목 근거 (원문 인용)
CREATE TABLE evidence (
  evidence_id   INTEGER PRIMARY KEY,
  event_id      TEXT NOT NULL,
  item_id       TEXT NOT NULL,
  doc_id        TEXT REFERENCES documents(doc_id),
  ref_key       TEXT,                       -- 규칙 파일의 refs 키
  ref_title     TEXT,
  loc           TEXT,                       -- 쪽 / 문항 번호
  quote         TEXT NOT NULL,
  quote_verified INTEGER NOT NULL DEFAULT 0 -- 빌드 때 원문에서 찾았는지
);
CREATE INDEX idx_evidence_item ON evidence(event_id, item_id);

-- 사실값 (날짜·금액·수치) — 출처 1개 = 1행
CREATE TABLE facts (
  fact_id      TEXT PRIMARY KEY,
  event_scope  TEXT NOT NULL REFERENCES events(event_id),
  topic        TEXT NOT NULL,
  kind         TEXT NOT NULL,               -- 날짜 / 금액 / 수치
  value_raw    TEXT NOT NULL,
  value_norm   TEXT,                        -- 2026-10-23 / 60000 / 10368
  unit         TEXT,                        -- KRW / m² / kW …
  doc_id       TEXT REFERENCES documents(doc_id),
  ref_key      TEXT,
  ref_title    TEXT,
  loc          TEXT,
  quote        TEXT,
  validation_status TEXT NOT NULL,
  origin       TEXT NOT NULL                -- rules / structured / rental_table
);
CREATE INDEX idx_facts_topic ON facts(event_scope, topic);

-- 문서 간 충돌 (사람이 확정하기 전까지 '확인 필요')
CREATE TABLE conflicts (
  conflict_id   TEXT PRIMARY KEY,
  event_scope   TEXT NOT NULL REFERENCES events(event_id),
  topic         TEXT NOT NULL,
  kind          TEXT NOT NULL,
  status        TEXT NOT NULL DEFAULT '사무국 확인 필요',   -- 사무국 확인 필요 / 확정 / 기각
  decided_value TEXT,
  decided_by    TEXT,
  decided_at    TEXT,
  note          TEXT
);
CREATE TABLE conflict_facts (
  conflict_id TEXT NOT NULL REFERENCES conflicts(conflict_id),
  fact_id     TEXT NOT NULL REFERENCES facts(fact_id),
  PRIMARY KEY (conflict_id, fact_id)
);

-- 서식 (신청서·신고서)
CREATE TABLE forms (
  form_id     TEXT PRIMARY KEY,
  event_scope TEXT NOT NULL REFERENCES events(event_id),
  name        TEXT NOT NULL,
  submitter   TEXT,                         -- 참가기업 / 시공업체 / 주최자
  submit_to   TEXT,                         -- 홀매니저실 / 사무국 / EMS
  related_item TEXT,
  fields      TEXT,                         -- JSON 배열(기재 항목), 미추출이면 NULL
  file_name   TEXT,
  file_sha256 TEXT,
  source_url  TEXT,
  posted      TEXT,
  note        TEXT,
  duplicate_of TEXT                         -- 같은 서식이 두 경로(웹 목록·공유 파일)로 수집된 경우 대표 서식의 form_id. NULL이면 대표
);

-- 참고 표
CREATE TABLE partners (
  partner_id  INTEGER PRIMARY KEY,
  category    TEXT NOT NULL,
  company     TEXT NOT NULL,
  phone_raw   TEXT,
  phone       TEXT,
  homepage    TEXT,
  doc_id      TEXT REFERENCES documents(doc_id),
  source_url  TEXT
);
CREATE TABLE halls (
  hall            TEXT PRIMARY KEY,
  floor           TEXT,
  area_raw        TEXT,
  area_m2         INTEGER,
  capacity_raw    TEXT,
  booth_capacity  INTEGER,
  use             TEXT,
  doc_id          TEXT REFERENCES documents(doc_id),
  source_url      TEXT,
  validation_status TEXT
);
CREATE TABLE directory (
  entry_id     INTEGER PRIMARY KEY,
  event_scope  TEXT NOT NULL,
  year         INTEGER NOT NULL,
  company      TEXT,
  company_eng  TEXT,
  product      TEXT,
  product_eng  TEXT,
  industry     TEXT,
  country      TEXT,
  homepage     TEXT,
  description  TEXT,
  detail_url   TEXT
);

-- 평가
CREATE TABLE eval_questions (
  qid        TEXT PRIMARY KEY,
  event_id   TEXT NOT NULL REFERENCES events(event_id),
  set_name   TEXT NOT NULL,                 -- dev / holdout
  qtype      TEXT NOT NULL,                 -- 정상 / 충돌 / 근거없음 / 교란 / 역할
  question   TEXT NOT NULL,
  conditions TEXT,                          -- JSON
  expect     TEXT NOT NULL,                 -- answer / abstain
  gold_refs  TEXT                           -- JSON [[doc_id, page], …]
);
CREATE TABLE eval_runs (
  run_id   TEXT PRIMARY KEY,
  at       TEXT NOT NULL,
  config   TEXT
);
CREATE TABLE eval_results (
  run_id        TEXT NOT NULL REFERENCES eval_runs(run_id),
  qid           TEXT NOT NULL REFERENCES eval_questions(qid),
  retrieved_ids TEXT,
  answer        TEXT,
  status        TEXT,
  scores        TEXT,
  PRIMARY KEY (run_id, qid)
);

-- 빌드 기록
CREATE TABLE build_info (
  built_at     TEXT NOT NULL,
  key          TEXT NOT NULL,
  value        TEXT
);
CREATE TABLE build_sources (
  built_at  TEXT NOT NULL,
  path      TEXT NOT NULL,
  sha256    TEXT NOT NULL
);
CREATE TABLE build_checks (
  built_at  TEXT NOT NULL,
  check_no  INTEGER NOT NULL,
  name      TEXT NOT NULL,
  result    TEXT NOT NULL,                  -- 통과 / 경고 / 실패
  detail    TEXT
);
