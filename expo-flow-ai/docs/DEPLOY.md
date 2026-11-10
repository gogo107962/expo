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
| Build Command | `pip install -r requirements.txt && python -m backend.pipeline.build_db` |
| Start Command | `python -m backend.devserver` |
| Instance Type | **Free** |
| Environment Variables | 없음(비워 둠). 관리자 화면을 쓰려면 나중에 `ADMIN_PASSWORD` 추가 |
| Health Check Path (Advanced) | `/api/health` |
| Auto-Deploy (Advanced) | On Commit |

## 주소

| 화면 | 주소 |
|---|---|
| 참가사(EXPO DESK) | `https://<서비스 주소>/` → `/desk/`로 이동 |
| 관리자 | `https://<서비스 주소>/admin/` — 브라우저가 아이디·비밀번호를 묻는다. 아이디는 아무거나, 비밀번호는 `ADMIN_PASSWORD` |
| API 상태 | `https://<서비스 주소>/api/health` |

관리자 화면과 관리 API(업로드·공지 등록·질문함·질문 기록)는 `ADMIN_PASSWORD`로 잠겨 있다. Blueprint로 만들면 값이 자동 생성되고,
Render 대시보드 → 서비스 → **Environment**에서 확인·변경한다. `/admin/`에서 브라우저가 묻는 비밀번호가 이 값이다(아이디는 아무거나).
이 변수가 없으면(수동 설정 등) 배포본의 관리자 기능은 꺼진다(403). 참가사 화면은 항상 열려 있다.

## 그다음부터

- `main`에 push(또는 PR 병합) → 1~3분 뒤 자동 반영. `expo-flow-ai/` 밖의 파일(루트 README, `ui-demo/`)만 바뀐 커밋은 배포를 일으키지 않는다.
- 배포 기록·로그: Render 대시보드 → 서비스 → Events / Logs. 빌드가 실패하면 직전 버전이 계속 서비스된다.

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
