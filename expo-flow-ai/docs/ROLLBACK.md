# 롤백(되돌리기) 방법

배포본(https://expo-flow-ai.onrender.com)은 GitHub `main`에 올라가면 Render가 자동으로 다시 배포한다(render.yaml `autoDeployTrigger: commit`).
새 기능이 데모·사용자 테스트에서 문제를 일으키면 아래 순서로 되돌린다. **1단계부터** 쓴다.

## 1단계 — AI 기능만 끄기 (코드 그대로, 1~2분)

AI 기능마다 환경변수 스위치가 있다. 끄면 그 화면은 AI를 붙이기 전과 같은 모습으로 돌아간다(규칙 점검·기존 화면은 그대로 동작).

| 환경변수 | 끄는 것 |
|---|---|
| `AI_PRECHECK=off` | 제출 전 점검의 AI 검토(종합 의견·AI 수정 제안·규칙 밖 발견·문의 초안) |
| `AI_MAIL=off` | 메일 초안 AI 작성 |

방법: Render 대시보드 → `expo-flow-ai` 서비스 → **Environment** → 변수 추가(`AI_PRECHECK` 값 `off`) → 저장. 저장하면 서비스가 다시 시작된다(빌드는 다시 하지 않음).
켜기: 변수를 지우거나 값을 `on`으로.
확인: `https://expo-flow-ai.onrender.com/api/health` 의 `ai_features` 가 `{"precheck": false, ...}` 로 바뀐다.

LLM 전체(챗봇 포함)를 끄려면 `ANTHROPIC_API_KEY` 값을 비운다 → 모든 답이 추출형으로 돌아간다.

## 2단계 — 코드 되돌리기 (git revert, 재배포 3~5분)

기능을 올리기 직전 커밋을 `rollback/…` **브랜치**로 남겨 둔다(작업 환경에서 태그를 올릴 수 없어 브랜치로 표시. 이 브랜치에는 커밋하지 않는다).
목록: `git branch -r --list "origin/rollback/*"`

| 브랜치 | 가리키는 커밋 | 뜻 |
|---|---|---|
| `rollback/2026-11-19-before-precheck-ai` | `36b7d90` | 제출 전 점검 AI 검토를 올리기 직전(역할별 챗봇 분리까지 들어간 상태) |
| `rollback/2026-11-19-before-mail-ai` | `2d6076c` | 메일 초안 AI를 올리기 직전(제출 전 점검 AI까지 들어간 상태) |

되돌리기(기록을 지우지 않고, 되돌리는 커밋을 새로 만든다):

```bash
git fetch origin
git checkout main && git pull
# 그 뒤에 올라간 커밋을 먼저 본다(다른 사람이 올린 커밋도 함께 되돌려지니 확인)
git log --oneline origin/rollback/2026-11-19-before-mail-ai..main
git revert --no-edit origin/rollback/2026-11-19-before-mail-ai..main
git push origin main          # → Render가 되돌린 코드로 다시 배포
```

특정 기능 커밋 하나만 되돌리려면 `git revert --no-edit <커밋>`.
`git reset --hard` + 강제 push 는 쓰지 않는다(팀원 작업이 사라질 수 있다).

## 3단계 — Render에서 이전 배포로

Render 대시보드 → 서비스 → **Events** 에서 이전 배포를 골라 다시 배포할 수 있으면 그것을 쓴다. 이 경우 `main`은 그대로이므로, 다음 push 때 문제 코드가 다시 배포된다 → 2단계로 코드도 되돌려 둔다.

## 기록

| 날짜 | 올린 것 | 되돌리는 법 |
|---|---|---|
| 11/19 | 역할별 챗봇 대화 분리(`36b7d90`) | `git revert 36b7d90` |
| 11/19 | 제출 전 점검 AI 검토(`2d6076c`) | `AI_PRECHECK=off` 또는 `git revert 2d6076c` |
| 11/19 | 메일 초안 AI | `AI_MAIL=off` 또는 브랜치 `rollback/2026-11-19-before-mail-ai` 이후 커밋 revert |
