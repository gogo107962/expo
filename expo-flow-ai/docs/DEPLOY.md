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

## 외부 연동 켜기 (선택 · 시연용 테스트 모드: 구글·노션)

연동 센터의 **구글 캘린더·Gmail·드라이브·노션** 4개는 아래 키를 넣으면 데모가 아니라 실제로 동작한다(2026-11-19). 키가 없으면 지금처럼 데모로 보인다.
상업 서비스가 아니라 시연용이라 구글 앱은 **'테스트' 상태 그대로** 둔다 — 동의 화면에 등록한 테스트 사용자(최대 100명)만 로그인된다. 심사는 필요 없다.

**구글 (약 15분, console.cloud.google.com)**
1. 위 프로젝트 선택 → **새 프로젝트** (이름 예: EXPO DESK 시연).
2. **API 및 서비스 → 라이브러리**에서 `Google Calendar API`, `Gmail API`, `Google Drive API`를 각각 **사용**.
3. **Google 인증 플랫폼(OAuth 동의 화면) → 시작하기**: 앱 이름 `EXPO DESK`, 지원 이메일, 대상 **외부**, 연락처 이메일 → 만들기.
4. **대상(Audience) → 테스트 사용자 → Add users**: 시연에 쓸 구글 계정 이메일. 게시 상태는 **테스트** 그대로.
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

확인: `https://expo-flow-ai.onrender.com/api/integ/status` 에서 `configured: true` 가 보이면 된다. 연동 센터에서 구글 카드의 스위치 → **구글 로그인으로 연결** → 테스트 사용자 계정으로 로그인 → "Google에서 확인하지 않은 앱" 화면이 나오면 **계속**.

- 권한은 최소: 캘린더 일정 넣기 · Gmail **초안만**(보내지 않음) · 드라이브는 이 앱이 만든 파일만. 만드는 것에는 `[EXPO DESK]` 가 붙는다.
- 로그인 정보(토큰)는 서버 메모리에만 있다. 서버가 다시 시작되거나 잠들었다 깨면 **다시 연결**해야 한다.
- (2026-11-23) 노션은 **이 브라우저에서 구글 로그인을 마친 뒤**에만 실행된다(팀 키를 아무나 쓰지 못하게). 선택 변수: `NOTION_OPEN=on`(구글 로그인 없이 노션 허용, 시연 직전에만), `INTEG_DAILY_MAX`(작업 종류마다 하루 실행 상한, 기본 30). 시연 당일 순서는 `DEMO_RUNBOOK_20261123.md`.
- 키는 저장소·채팅에 붙여 넣지 않는다. Render 환경 변수에만 둔다.
- 검사: `python tests/test_integ.py` (구글·노션 응답을 가짜로 바꿔 로그인·실행·토큰 비노출을 확인).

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
