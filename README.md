# EXPO FLOW AI — 코엑스 전시 참가기업을 위한 공식 규정 기반 AI 업무지원·사전점검 Assistant

KTcs 프로젝트형 일경험 「생성형 AI 기반 기업 업무지식 검색·활용 Assistant 구축」 (2026.10.12 ~ 12.06) · 팀 AISAP(김형준·임서현·김하영·유승현)

> **현재 상태(2026-11-10)**: 공식 자료 수집·정제 완료, 지식 DB(expo.db)·백엔드 v0.4·평가 세트 동작, 팀원 데모(EXPO DESK Lite)를 서버에 연결한 화면까지 올라와 있다.
> 실제 코엑스·주최사와의 제휴·도입·EMS 연동이 확정된 프로젝트는 아니다. 신청·제출·결제·승인은 행사 공식 시스템(EMS) 몫이고, 이 서비스는 그 **앞단**(무엇을 언제 내야 하는지, 규정 근거, 문서끼리 다른 값)을 맡는다.

## 저장소 구성

| 폴더 | 내용 | 상태 |
|---|---|---|
| [`expo-flow-ai/`](expo-flow-ai/) | **MVP 본체** — 수집 자료, 지식 DB 빌드, 백엔드(API), 평가, EXPO DESK 연결 화면. 자세한 설명은 [`expo-flow-ai/README.md`](expo-flow-ai/README.md) | 개발 중(주 작업 폴더) |
| [`ui-demo/`](ui-demo/) | 유승현 EXPO DESK UI 데모 원본(전체 기능 v3 · `lite/` = Lite v2 · `lite-v1/`) — AISAP 저장소에서 옮겨 옴(PR #1). 서버 없이 도는 데모. `expo-flow-ai/frontend/lite/`(주소 `/lite/`)는 이 `lite/`에 서버 연결(`[SERVER]`)을 얹은 판, `frontend/desk/`(첫 화면)는 v3와 같은 파일 | 디자인 원본(유승현) |
| `dist/`, `preview.cjs` | 초기 프론트엔드 프로토타입(EXPO FLOW v0.2, 주최사·참가기업 포털 화면) | 보존(수정 안 함) |

## 바로 실행

```bash
git clone https://github.com/trewqyu/expo.git
cd expo/expo-flow-ai
python -m backend.pipeline.build_db     # 지식 DB 생성(처음 한 번) — 파이썬 3.10+
python -m backend.devserver             # http://127.0.0.1:8000   (설치 없음)
```

- **첫 화면 = 전체 데모 v3** (2026-11-16~): http://127.0.0.1:8000/desk/ — 서버 연결 없이 준비된 데모 답변으로 동작
- **서버 연결판(Lite v2 기반)**: http://127.0.0.1:8000/lite/ — 참가사로 로그인 → AI 어시스턴트·AI 사전 점검·대시보드·Library가 팀 DB·서버로 동작 (11-16 전까지 `/desk/`)
- FastAPI로 띄우려면 `pip install -r requirements.txt` 후 `uvicorn backend.app:app --reload` (API 문서 `/docs`)
- 초기 프로토타입만 보려면 저장소 루트에서 `node preview.cjs` → http://127.0.0.1:4173

## 팀 공유 링크 (무료 배포)

`main`에 push하면 Render 무료 웹 서비스로 자동 배포된다(설정 `render.yaml`). 처음 한 번 연결하는 방법과 한계는 [`expo-flow-ai/docs/DEPLOY.md`](expo-flow-ai/docs/DEPLOY.md).

## 핵심 기능 3가지

1. **제출 전 점검** — 참가 조건으로 필요한 제출 항목·마감·참고 견적·관련 서식. 마감이 문서마다 다르면 날짜를 고르지 않고 후보와 출처를 보여준다.
2. **조건별 필수 판정** — 부스 유형·전기·급배수·반입품 등 조건을 규칙(조건식)으로 판정. 모르는 조건은 짐작하지 않고 되묻고, 필수/선택 표기가 문서마다 다르면 "필수 여부 확인 필요".
3. **근거 질의응답** — 공식 매뉴얼·FAQ·공지·코엑스 규정을 검색해 출처(문서·쪽)를 붙여 답한다. 근거가 없거나 다른 행사·전시장 질문이면 보류하고 사무국 질문함으로, 등록된 충돌이면 출처별 값 표와 함께 "사무국 확인 필요".

사무국은 질문함의 답을 승인하면 그 답이 바로 다음 답변의 근거(승인 FAQ)가 된다.

## 지키는 원칙

공식 문서에 없는 사실을 만들지 않는다 · 문서끼리 다르면 고르지 않고 사무국 확인 · 사람(조건)마다 다르면 되묻는다 · EMS 제출·승인 상태를 안다고 말하지 않는다 · "자동 충돌 탐지"가 아니라 사람이 등록한 출처별 값 비교와 확답 보류라고 말한다 · 개인정보(담당자 연락처)는 넣지 않는다.

## 시범 행사·데이터

- **소싱인마켓 2026**(2026.11.25~27, 코엑스 C홀): 참가기업 매뉴얼 51p, 공식 홈페이지 전수(2회), FAQ, 첨부 22종, EMS 매뉴얼
- **푸드위크 2026**(두 번째 행사), **코엑스 공통**: 전시장 이용 안내서·시설운영규정·협력업체 705곳·홀·도면 등
- 지식 DB: 문서 226 · 청크 2,350(검색 1,280) · 제출 항목 38 · 사실값 419 · 등록 충돌 32 · 평가 질문 74 → [`expo-flow-ai/docs/DATABASE.md`](expo-flow-ai/docs/DATABASE.md)

## 진행 기록과 다음 단계

[`expo-flow-ai/README.md`](expo-flow-ai/README.md) 5~7절과 [`expo-flow-ai/docs/NEXT_STEPS.md`](expo-flow-ai/docs/NEXT_STEPS.md)(앞으로 할 작업, 담당·완료 기준) 참고. 5주차(11/9~15)는 화면 연결·평가 질문 검토, 6주차(11/16~22)는 11/20 데모와 시간 비교 실험, 7~8주차는 서류 사전검증 1종·보고서·발표.

## 브랜치

- `main`: 확인된 상태
- `feature/ai-assistant-mvp`: 진행 중인 작업. 확인되면 `main`으로 올린다.
