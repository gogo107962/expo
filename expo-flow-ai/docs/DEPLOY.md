# 배포 (무료 · GitHub 연동 자동 배포)

**현재 배포 주소: https://expo-flow-ai.onrender.com** (2026-11-10 연결, Free 인스턴스, Blueprint 관리)

팀원이 링크 하나로 같이 볼 수 있게 **Render 무료 웹 서비스**에 올린다. 결제 수단 등록 없이 쓰는 무료 플랜이고,
GitHub `main`에 push하면 Render가 알아서 다시 빌드·배포한다. 설정은 저장소 루트의 [`render.yaml`](../../render.yaml)에 있다.

> GitHub Pages를 쓰지 않는 이유: 이 저장소는 비공개이고, 무료 계정의 GitHub Pages는 공개 저장소에서만 된다.
> 또 Pages는 정적 파일만 올릴 수 있어 서버(질문 기록·공지·사무국 질문함)가 팀원끼리 공유되지 않는다.

## 처음 한 번 (저장소 주인이 5분)

1. https://render.com → **Get Started** → **GitHub로 로그인**(Sign in with GitHub). 카드 정보는 넣지 않는다.
2. 대시보드에서 **+ New → Blueprint**.
3. GitHub 연결 화면이 나오면 **Only select repositories → `trewqyu/expo`** 만 허용하고 Install.
4. 목록에서 `trewqyu/expo`를 고르고 **Connect**. Render가 `render.yaml`을 읽어 서비스 `expo-flow-ai`(Free)를 보여준다.
5. **Apply**(또는 Deploy Blueprint). 2~4분 뒤 상태가 **Live**가 되면 주소가 나온다: `https://expo-flow-ai-xxxx.onrender.com`
   - 금액이 표시되거나 결제 수단을 요구하면 진행하지 말 것 — Instance Type이 **Free**인지 확인(아래 '수동 설정').

Blueprint 메뉴가 안 보이거나 결제 수단을 요구하면 **수동 설정**으로 같은 결과를 만든다: **+ New → Web Service → `trewqyu/expo`**

| 항목 | 값 |
|---|---|
| Name | `expo-flow-ai` |
| Region | Singapore |
| Branch | `main` |
| Root Directory | `expo-flow-ai` |
| Runtime | Python 3 |
| Build Command | `pip install -r requirements.txt && python -m backend.pipeline.build_db && python -m backend.pipeline.build_embeddings` |
| Start Command | `python -m backend.devserver` |
| Instance Type | **Free** |
| Environment Variables | 없음(비워 둠). 관리자 화면을 쓰려면 나중에 `ADMIN_PASSWORD` 추가 |
| Health Check Path (Advanced) | `/api/health` |
| Auto-Deploy (Advanced) | On Commit |

## 주소

| 화면 | 주소 |
|---|---|
| 참가사(EXPO DESK 전체 데모 v3) | `https://<서비스 주소>/` → `/desk/`로 이동 (2026-11-16~) |
| 서버 연결판(Lite v2 기반) | `https://<서비스 주소>/lite/` (11-16 전까지 `/desk/`) |
| 관리자 | `https://<서비스 주소>/admin/` — 브라우저가 아이디·비밀번호를 묻는다. 아이디는 아무거나, 비밀번호는 `ADMIN_PASSWORD` |
| API 상태 | `https://<서비스 주소>/api/health` |

관리자 화면과 관리 API(업로드·공지 등록·질문함·질문 기록)는 `ADMIN_PASSWORD`로 잠겨 있다. Blueprint로 만들면 값이 자동 생성되고,
Render 대시보드 → 서비스 → **Environment**에서 확인·변경한다. `/admin/`에서 브라우저가 묻는 비밀번호가 이 값이다(아이디는 아무거나).
이 변수가 없으면(수동 설정 등) 배포본의 관리자 기능은 꺼진다(403). 참가사 화면은 항상 열려 있다.

## 그다음부터

- `main`에 push(또는 PR 병합) → 1~3분 뒤 자동 반영. `expo-flow-ai/` 밖의 파일(루트 README, `ui-demo/`)만 바뀐 커밋은 배포를 일으키지 않는다.
- 배포 기록·로그: Render 대시보드 → 서비스 → Events / Logs. 빌드가 실패하면 직전 버전이 계속 서비스된다.

## LLM 답변 켜기 (선택 · Claude API)

켜지 않아도 서비스는 그대로 돈다(추출형 답변). 켜면 검색된 근거를 LLM이 질문에 맞게 정리해 답한다.

**무엇이 달라지나** — 근거 검색·보류 판정·문서 간 차이·필수 여부는 지금처럼 코드가 정하고, LLM은 그 근거로 문장만 쓴다.
쓴 답은 다시 검사한다: 출처 번호가 없거나, 근거에 없는 숫자(날짜·금액·전화·규격)가 하나라도 있으면 그 답을 버리고 추출형 답으로 돌아간다.
규칙·검수값으로 만든 답(필수 서류 목록, 단가, 문서마다 다른 값)은 그대로 두고 LLM은 아래에 '덧붙임'만 쓴다.

**켜는 순서** (키는 본인만 넣는다 — 채팅·저장소·문서에 붙여 넣지 말 것)
1. claude.ai > Settings > Billing > **API credits** 에서 *Link organization* 으로 Console 조직을 연결한다(Max 월 $100 / Ultra 월 $200 크레딧, 플랜 가입 7일 뒤부터, 매 결제 주기 초기화·이월 없음).
2. Claude Console(연결한 조직) > API keys 에서 키를 만든다.
3. **배포본**: Render 대시보드 > expo-flow-ai > Environment > Add Environment Variable → `ANTHROPIC_API_KEY` = 키 → Save(자동 재배포).
   **내 PC**: `expo-flow-ai/.env.example` 을 `.env` 로 복사하고 키를 넣는다(`.env` 는 .gitignore — 커밋되지 않는다).
4. 화면 맨 위 띠가 `LLM on (claude-sonnet-5-5)` 로 바뀌면 켜진 것. `/api/health` 의 `llm_status` 에 오늘 호출 수·토큰·마지막 오류가 나온다.

| 환경변수 | 기본값 | 뜻 |
|---|---|---|
| `ANTHROPIC_API_KEY` | (없음) | 없으면 LLM 꺼짐 |
| `LLM_MODEL` | `claude-sonnet-5-5` | 더 싸게는 `claude-haiku-5-5` |
| `LLM_DAILY_LIMIT` | `300` | 하루 호출 상한. 넘으면 그날은 추출형 답변으로 자동 전환 |
| `ANTHROPIC_WORKSPACE_ID` | (없음) | 키가 워크스페이스에 묶여 있지 않을 때만 필요. Console > Settings > Workspaces 의 ID(`wrkspc_…`) |
| `LLM_EFFORT` | `low` | 생각 수준(low·medium·high). 근거를 정리하는 일이라 low로 둔다 |

**안 켜질 때** — `/api/health` 의 `llm_status.last_error` 와 `key_shape`(예·아니오만 나온다. 키 값·길이는 나오지 않는다)를 본다. 2026-11-12에 실제로 겪은 순서:

| `last_error` | 원인 | 고치는 법 |
|---|---|---|
| `HTTP 401 invalid x-api-key` | 키 값이 틀림. Console 목록의 줄임 표시(`sk-ant-…abc...xyz`)를 복사하면 이렇게 된다 | 키를 새로 만들고, 만든 직후 창의 Copy로 전체를 복사 |
| `HTTP 400 … not scoped to a workspace` | 워크스페이스에 묶이지 않은 키 | `ANTHROPIC_WORKSPACE_ID` 를 넣거나, 워크스페이스를 골라 키를 새로 만든다 |
| `HTTP 400 temperature is deprecated` | (코드 문제였음) Claude 5.5 계열은 `temperature` 를 받지 않는다 | 63726ab에서 고침 |

키가 거절되면 10분 동안은 LLM을 부르지 않고 추출형으로만 답한다(맨 위 띠: `키 설정 문제 — 추출형 답변으로 동작 중`). 환경변수를 고쳐 저장하면 서버가 다시 뜨면서 풀린다.

**돈이 더 나가지 않게**
- 월 크레딧을 다 쓰면 다음 주기까지 API 요청이 멈출 뿐, Claude 플랜으로 청구되지 않는다. 단 Console에서 **크레딧을 따로 사거나 auto-reload를 켜 두면 그쪽에서 계속 나간다 → 켜지 말 것.**
- 배포 주소는 누구나 열 수 있으므로 `LLM_DAILY_LIMIT` 로 하루 호출을 막아 둔다. 실측(2026-11-12 배포본, 평가 110문항 = LLM 호출 82회): 입력 249,083 · 출력 53,625 토큰 → 질문 1개 ≈ 입력 3천 · 출력 650 토큰(생각 수준을 낮추기 전 값). 요금은 Console의 Usage·가격표에서 확인한다(이 문서에 단가를 적지 않는다 — 바뀐다).
- 같은 질문·같은 근거는 서버가 기억해 다시 부르지 않는다. 보류되는 질문(근거 없음)은 LLM을 부르지 않는다.
- 사용자가 입력한 질문과 검색된 공식 문서 일부가 Anthropic API로 전송된다(보고서 '한계'에 적을 것). 개인정보를 질문에 넣지 않도록 안내한다.

**켠 뒤 점검** — `python scripts/llm_eval.py` : 평가 74문항을 LLM 경로로 돌려 검사 통과·탈락 수와 비용을 찍고, 사람이 읽어 볼 `data/eval/llm_review_*.csv` 를 만든다. 답이 맞는지는 사람이 근거와 대조해 판정한다.

## 외부 연동 켜기 (선택 · 구글·노션 · 연결 유지)

연동 센터의 **구글 캘린더·Gmail·드라이브·노션** 4개는 아래 키를 넣으면 데모가 아니라 실제로 동작한다(2026-11-19). 키가 없으면 지금처럼 데모로 보인다.
**한 번 연결하면 계속 붙어 있다(2026-11-23).** 서버가 잠들었다 깨어나거나 다시 배포돼도 끊기지 않는다. 끊기는 경우는 ① 사용자가 카드 스위치를 끄거나 ② 구글 계정에서 권한을 거두거나 ③ 180일 동안 한 번도 안 쓸 때뿐이다.
- 그러려면 구글 앱을 **'프로덕션(게시)'** 상태로 둬야 한다. '테스트' 상태에서는 구글이 로그인을 **7일 뒤 자동 만료**시킨다.
- 구글 심사(앱 확인)는 받지 않는다. 그래서 로그인할 때 "Google에서 확인하지 않은 앱" 화면이 나오고(고급 → 계속), 처음 연결하는 계정은 **최대 100개**까지다. 심사·시연용으로 충분하다. 실서비스로 갈 때만 구글 심사(Gmail 권한은 보안 평가 포함)를 받는다.

**구글 (약 15분, console.cloud.google.com)**
1. 위 프로젝트 선택 → **새 프로젝트** (이름 예: EXPO DESK 시연).
2. **API 및 서비스 → 라이브러리**에서 `Google Calendar API`, `Gmail API`, `Google Drive API`를 각각 **사용**.
3. **Google 인증 플랫폼(OAuth 동의 화면) → 시작하기**: 앱 이름 `EXPO DESK`, 지원 이메일, 대상 **외부**, 연락처 이메일 → 만들기.
4. **대상(Audience) → 앱 게시(Publish app) → 확인**: 게시 상태가 **프로덕션 단계**가 된다(7일 만료 없음). 테스트 사용자 목록은 남겨 둬도 된다.
5. **클라이언트 → 클라이언트 만들기**: 유형 **웹 애플리케이션**, 승인된 리디렉션 URI에 `https://expo-flow-ai.onrender.com/api/integ/google/callback` → 만들기. 클라이언트 ID와 **보안 비밀**을 복사(비밀은 창을 닫으면 다시 못 볼 수 있다).

**노션 (약 5분)**
1. notion.so/profile/integrations → **새 통합**: 이름 `EXPO DESK`, 워크스페이스 선택, 유형 **내부** → 저장 → **내부 통합 시크릿**(`ntn_…`) 복사.
2. 노션에 페이지 하나(예: `EXPO DESK 시연`)를 만들고 오른쪽 위 **••• → 연결(Connections) → EXPO DESK** 추가.
3. 그 페이지 링크의 마지막 32자리(영문·숫자)가 페이지 ID.

**Render → 서비스 → Environment** 에 넣고 Save(자동 재배포):

| 이름 | 값 |
|---|---|
| `GOOGLE_CLIENT_ID` | 구글 5단계의 클라이언트 ID |
| `GOOGLE_CLIENT_SECRET` | 구글 5단계의 보안 비밀 |
| `INTEG_BASE_URL` | `https://expo-flow-ai.onrender.com` |
| `NOTION_TOKEN` | 노션 1단계의 시크릿 |
| `NOTION_PARENT_PAGE_ID` | 노션 3단계의 페이지 ID |
| `NOTION_CLIENT_ID` | (11-26) 노션 **공개 통합**의 OAuth 클라이언트 ID. 아래 '노션 정식 연결' 참고 |
| `NOTION_CLIENT_SECRET` | (11-26) 같은 통합의 OAuth 클라이언트 시크릿 |
| `SLACK_WEBHOOK_URL` | (11-23) Slack 앱 **EXPO DESK** → Incoming Webhooks 표의 주소(`https://hooks.slack.com/services/…`). 표 옆 Copy, 위쪽 curl 예시 상자의 Copy가 아님 |
| `BIZ_API_KEY` | (11-23) 공공데이터포털 '국세청_사업자등록정보 진위확인 및 상태조회 서비스' 활용 신청 → 마이페이지 **일반 인증키(Decoding)** |
| `SLACK_OPEN` | (선택) `off`면 Slack 실행을 막는다. 비워 두면 켜짐 |
| `TEAMS_WEBHOOK_URL` | (11-25 · 선택) Teams 채널 → **워크플로** → '웹후크 요청을 받으면 채널에 게시' 로 만든 주소. `*.logic.azure.com` · `*.api.powerplatform.com` · `*.webhook.office.com` 주소만 받는다 |
| `TEAMS_OPEN` | (선택) `off`면 Teams 실행을 막는다 |
| `FIGMA_TOKEN` | (11-25 · 선택) Figma → Settings → Security → **Personal access tokens**. 권한은 **File content: Read**, **Comments: Read** 두 개만 |
| `FIGMA_FILE_KEY` | (11-25 · 선택) 보여 줄 시안 파일 주소 `figma.com/design/<이 부분>/…` (영문·숫자) |

`INTEG_SECRET`(연결 유지용 서버 키)는 `render.yaml`이 자동으로 만든다. 대시보드에 없어도 동작한다(그때는 `GOOGLE_CLIENT_SECRET`에서 따로 뽑아 쓴다). 이 값을 바꾸면 모두 한 번씩 다시 연결해야 한다.

확인: `https://expo-flow-ai.onrender.com/api/integ/status` 에서 `configured: true`, `"mode": "keep"` 이 보이면 된다. 연동 센터에서 구글 카드의 스위치 → **구글 로그인으로 연결** → 로그인 → "Google에서 확인하지 않은 앱" 화면이 나오면 **고급 → 계속**. 참가사·주최사·운영사 어느 화면에서 연결해도 같은 연결을 쓴다(같은 브라우저 기준).

- 권한은 최소: 캘린더 일정 넣기 · Gmail **초안만**(보내지 않음) · 드라이브는 이 앱이 만든 파일만. 만드는 것에는 `[EXPO DESK]` 가 붙는다.
- 연결 유지 방식: 구글 refresh 토큰을 서버 키로 **암호화·서명**해 브라우저 쿠키(`ed_integ_keep`, HttpOnly·Secure·SameSite=Lax, 180일, 쓸 때마다 연장)에 둔다. 화면 스크립트는 못 읽고, 서버 키 없이는 풀거나 고칠 수 없다. DB가 필요 없고, 사람마다(브라우저마다) 자기 계정 연결만 갖는다.
- 노션은 서버의 팀 통합 키로 연결돼 처음부터 계속 붙어 있다(만료 없음).
- (2026-11-23) 노션은 서버의 팀 키 하나를 모두가 같이 쓰므로, **`NOTION_OPEN=on`일 때만** 실행된다(구글 앱을 '게시' 상태로 두면 아무 구글 계정이나 로그인할 수 있어서 로그인으로는 막을 수 없음). 시연 직전에 켜고 끝나면 지운다. 선택 변수 `INTEG_DAILY_MAX`: 작업 종류마다 하루 성공 실행 상한(기본 30, 서버 메모리라 재시작하면 0부터). 시연 당일 순서는 `DEMO_RUNBOOK_20261123.md`.
- (2026-11-23) **Slack**: 웹훅에 정해 둔 채널 하나에만 글을 쓴다. 글은 서버가 `[EXPO DESK] 제목 + 줄 10개` 모양으로만 만들고 `<`·`>`·`&`를 바꿔 `@channel`·링크 표기가 동작하지 않는다. 작업마다 하루 10번까지. 팀 채널이 도배되면 `SLACK_OPEN=off`.
- (2026-11-23) **사업자등록 상태 조회**: 읽기만 한다(저장 없음). 한 번에 20건, 숫자 10자리만. 화면·기록에는 번호 뒤 5자리와 상태(계속·휴업·폐업)만 남긴다. 주최사 '참가사 현황'·참가사 '기업 정보'의 버튼에서 번호를 넣어 조회한다(데모 참가사는 가상 회사라 번호가 없다).
- (2026-11-25) **구글 도구 전체**: 문서·스프레드시트·프레젠테이션·Meet 를 **새 권한 없이** 붙였다. 문서·시트·발표 자료는 `drive.file`(이 앱이 만든 파일만), Meet 는 `calendar.events` 로 만든다. 그래서 구글 콘솔 설정도, 다시 로그인도 필요 없다.
  - 문서: HTML을 드라이브에 올리며 구글 문서로 바꾼다. 글자는 모두 `html.escape`. 줄 40개·표 50줄×8칸까지.
  - 스프레드시트: CSV를 올리며 시트로 바꾼다. `=`·`+`·`-`·`@` 로 시작하는 칸은 수식으로 실행되지 않게 `'` 를 붙인다.
  - 프레젠테이션: 빈 발표 자료를 만들고 장표(최대 6장)를 채운다. **장표 채우기만** 구글 콘솔에서 `Google Slides API`를 **사용**으로 켜야 한다(안 켜면 빈 발표 자료만 생기고 화면에 그렇게 안내된다).
  - Meet: Meet 링크가 달린 30분 일정을 만든다. 참석자를 넣지 않고 초대 메일도 보내지 않는다.
- (2026-11-25) **Teams**(웹훅)·**Figma**(읽기 전용)는 키가 있을 때만 실제로 동작한다. Teams 는 허용한 호스트의 https 주소만 받고 하루 10번, 글의 마크다운 링크·멘션 표기는 지운다. Figma 는 파일 이름·수정 시각·댓글 수만 읽고 아무것도 바꾸지 않는다.
- (2026-11-25) **지도·길안내**는 키·서버 없이 카카오맵·네이버 지도·구글 지도 주소를 새 창으로 여는 방식이다. 위치를 받거나 저장하지 않는다.
- (2026-11-25) **목업으로 두는 것**(사용자 결정: 유료이거나 플랫폼 심사가 필요한 것): 카카오 알림톡 · 전자서명 · 결제 · 번역 · 미리캔버스 · Canva. `integrations.js`의 `APPS`에 `mock: '이유'` 로 표시돼 있고, 연동 센터와 업무 화면 띠에 '목업'으로 보인다. 실제로 붙일 때는 `mock` 을 지우고 아래 4단계를 따른다.
- (2026-11-26) **노션 정식 연결**: 팀 키 하나를 같이 쓰는 대신, 구글처럼 **각자 자기 노션 계정으로 로그인해 연결**한다. 그래서 `NOTION_OPEN` 스위치 없이 계속 붙어 있다.
  1. notion.so/profile/integrations → **새 통합** → 유형 **공개(Public)**. 이름 `EXPO DESK`, 회사·웹사이트는 서비스 주소, **리디렉션 URI** 에 `https://expo-flow-ai.onrender.com/api/integ/notion/callback`. 기능은 **콘텐츠 읽기 · 콘텐츠 입력** 만(사용자 정보 없음). 노션 심사는 통합 갤러리에 올릴 때만 필요하고, 로그인 연결에는 필요 없다.
  2. 만든 통합의 **OAuth 클라이언트 ID · 시크릿**을 Render 환경 변수 `NOTION_CLIENT_ID` · `NOTION_CLIENT_SECRET` 에 넣는다.
  3. 화면: 연동 센터 → Notion 스위치 → '노션 로그인으로 연결' → 노션에서 **EXPO DESK가 쓸 페이지를 하나 고른다** → 그 페이지 아래에만 새 페이지가 생긴다.
  - 토큰은 구글과 같은 암호화 쿠키(`ed_integ_keep`)에만 둔다. 응답·기록에 나가지 않는다. 다른 브라우저는 쓰지 못한다.
  - 두 키가 없으면 예전 방식(팀 키 + `NOTION_OPEN`)으로 그대로 동작한다. 두 키가 있으면 팀 키는 `NOTION_OPEN=on` 일 때만 예비로 쓰인다.
- 키는 저장소·채팅에 붙여 넣지 않는다. Render 환경 변수에만 둔다.
- 검사: `python tests/test_integ.py` (구글·노션 응답을 가짜로 바꿔 로그인·실행·토큰 비노출, 서버 재시작 뒤 연결 유지, 고친 쿠키 거절, 끊기 시 쿠키 삭제를 확인).

### 새 연동(MCP) 추가하는 법

연동은 최종 시연까지 계속 늘어난다. 하나 늘릴 때마다 아래 4곳만 손댄다.

1. **서버 `backend/core/integ.py`**
   - 키 확인 함수(`xxx_ready()`)와 `status()`의 한 줄(`configured`·`connected`)을 추가한다.
   - `run()`에 작업 하나(`"앱:동작"`, 예: `slack:notice`)를 추가한다. 외부 호출은 반드시 `log(...)`로 감싼다(실행 기록·오류 표시가 자동). 만드는 것에는 `TAG`를 붙이고 개수·길이 상한을 둔다.
   - 로그인형(OAuth)이면 구글처럼 시작·콜백·토큰 갱신을 만들고, 끝에 `_keep(s)`를 불러 연결 유지 쿠키에 담는다. 키형(노션처럼 팀 키 하나)이면 환경 변수만 읽는다.
2. **화면 `frontend/desk/integrations.js`**
   - 키형이면 `KAPPS`, 구글이면 `GAPPS`(+기존 권한을 쓰면 `GNEED`)에 앱 이름을 추가하고, `LIVE_ACTS`에 서버 작업 이름을, `ACT`에 버튼을 추가한다. 버튼 여러 개가 같은 서버 작업을 쓰면 `srv: '서버 작업'` 으로 잇고 `payload()` 에 보낼 내용을 적는다.
   - `STRIP` 에서 그 버튼이 붙을 화면을 정한다(역할별: 참가사·주최사 `org-`·운영사 `op-`). 그 화면의 다음 한 걸음이 되는 도구만, 실제 연결을 앞에 둔다.
3. **키**: Render Environment와 `render.yaml`(값 없이 `sync: false`)에 이름을 추가하고, 이 문서의 표에 한 줄 적는다.
4. **검사**: `tests/test_integ.py`의 `fake()`에 가짜 응답을 넣고, 실행 모양과 토큰 비노출을 확인하는 검사를 추가한다.

권한은 그 일에 필요한 최소만 받는다. 보내기·삭제처럼 되돌릴 수 없는 일은 초안이나 미리보기로 대신한다.

## 임베딩 검색 (키워드 + 의미)

`render.yaml`에 `EMBEDDINGS=on`이 들어 있어 배포본은 하이브리드 검색으로 돈다. 빌드 때 임베딩 모델(118MB)을 Hugging Face 공식 주소에서 받는다(무료, 결제 없음). 자세한 내용과 측정값은 [`EMBEDDING.md`](EMBEDDING.md).

- **확인**: `https://expo-flow-ai.onrender.com/api/health` → `"search": "hybrid (키워드 + 임베딩)"`이면 켜진 것. `"bm25 …"`이면 꺼져 있거나 못 쓰는 상태이고 이유가 `embeddings.error`에 나온다(그래도 서비스는 키워드 검색으로 정상 동작).
- **끄기**: Render 대시보드 → `expo-flow-ai` → **Environment** → `EMBEDDINGS` 값을 `off`로 바꾸고 저장(자동 재배포). 사이트가 자주 멈추거나 느리면 먼저 이것부터 끈다.
- **로컬과 답이 조금 다를 수 있다**: 배포 서버의 CPU가 개발 PC와 달라 임베딩 값이 조금 다르다(`/api/health` → `embeddings.probe_cos` 0.9943). 평가 110문항 중 1문항이 로컬과 다르게 나온다. 배포본 수치가 필요하면 배포 사이트에 직접 질문을 보내 잰다([`EMBEDDING.md`](EMBEDDING.md) "배포본 실측").
- 빌드 때 문서 벡터를 서버에서 전부 다시 만드는 옵션(`EMBED_REBUILD_BELOW=0.9995`)은 **켜지 않는다**: 빌드가 약 19분 걸리고 효과가 없었다.
- 메모리: 모델을 올리면 서버 전체가 약 290MB를 쓴다(로컬 실측, 무료 한도 512MB). 여유가 모자라면 서버가 스스로 임베딩을 끈다.

## 무료 플랜의 한계 (알고 쓰기)

- **잠들기**: 15분쯤 접속이 없으면 서버가 멈추고, 다음 접속 때 다시 켜지는 데 1분 안팎 걸린다. 회의 직전에 한 번 열어 둘 것.
- **기록이 남지 않음**: 디스크가 임시라 재배포·재시작·잠들기 뒤에는 To-Do·질문 기록·공지·사무국 답변·업로드 문서가 초기화된다. 지식 DB(expo.db)는 빌드 때마다 저장소 자료로 다시 만들어지므로 그대로다.
- **원문 PDF**: 2026-11-10부터 원문 36건(117MB)을 저장소 `data/originals/`에 넣어 배포본 Library에서도 '원문 PDF 열기'가 된다. 원문에는 공식 문서에 실린 담당자 연락처가 그대로 있으므로 주소는 팀·코치 외에 돌리지 않는다(검색엔진 수집은 `robots.txt`·`noindex`로 막아 둠).
- **성능**: 0.1 CPU · 512MB. 답변 1건은 문제없지만 여러 명이 동시에 연타하면 느려진다.
- **공개 범위**: 주소를 아는 사람은 누구나 참가사 화면을 볼 수 있다. 자료는 공개 문서이고 담당자 연락처는 DB에 넣지 않았지만, 주소는 팀·코치 외에 돌리지 않는다.

## 돈이 나가지 않게 하는 법

Render는 **결제 수단이 등록돼 있지 않으면 청구할 수 없다.** 무료 한도를 넘으면 청구 대신 서비스가 멈춘다(Render 문서 기준):
무료 인스턴스 시간(작업공간당 월 750시간) 초과 → 다음 달 초까지 정지 / 대역폭 초과 → 결제 수단이 없으면 그달 남은 기간 정지 / 빌드 시간 초과 → 그달 새 빌드 중단.

1. **카드를 등록하지 않는다.** 대시보드 왼쪽 위 작업공간 → **Billing**에서 Payment method가 비어 있는지 확인. 이미 넣었다면 거기서 삭제.
2. **Upgrade / Upgrade your instance / Compute의 Edit 버튼을 누르지 않는다.** 인스턴스가 `Free · $0/month`로 남아 있어야 한다.
3. **`render.yaml`의 `plan: free` 줄을 지우지 않는다.** 이 서비스는 Blueprint 관리라 저 파일이 인스턴스 종류를 정한다. `plan`을 빼면 Render 기본값이 유료다.
4. **무료 웹 서비스는 이것 하나만 둔다.** 750시간은 서비스 1개를 한 달 내내 켜 둘 수 있는 양이다. 서비스를 더 만들면 시간이 나뉘어 월말에 멈춘다.
5. 디스크(Disks)·데이터베이스·Cron·유료 작업공간 플랜(Professional 등)을 추가하지 않는다.
6. 프로젝트가 끝나면(12/6 이후) 서비스를 지운다(아래 '내리기').

## 내리기

Render 대시보드 → 서비스 → Settings → **Delete Web Service**. GitHub 쪽 연결은 GitHub → Settings → Applications → Render에서 해제.
