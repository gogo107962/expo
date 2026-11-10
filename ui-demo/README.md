# AISAP
AI for the AX

## EXPO DESK 서비스 데모
전시 참가기업·주최사·전시장 운영사의 준비 업무를 돕는 AX Assistant UI 데모입니다.

- 바로 보기 (Vercel, main에 올리면 자동 배포)
  - 전체 데모 v3 (원형 보존용): https://aisap-expo-desk.vercel.app/
  - **Lite v2 (주력, 수정 중)**: https://aisap-expo-desk.vercel.app/lite/
  - Lite v1 보존본: https://aisap-expo-desk.vercel.app/lite-v1/
- 서버 없이 `index.html`을 더블클릭해도 열립니다.
- v2: 참가사·주최사·운영사 3역할 로그인, 결재 흐름 공유, 홀 맵(2D/3D·길찾기), ☀️/🌙 테마.
- 회사·전시회·계정은 모두 가상이며, COEX 시설·도면 값만 AISAP 정제 데이터셋을 사용합니다. 자세한 내용은 [DEMO_README.md](DEMO_README.md).

## 저장소 구성과 동기화 규칙 (2026-11-11)
| 폴더 | 내용 |
|---|---|
| 루트 (`index.html` 등) | 전체 데모 v3. 원형 보존용이라 수정하지 않음 |
| `lite/` | 주력 데모 Lite v2. 팀 저장소 서버 연결판(`team-expo/expo-flow-ai/frontend/desk/`)과 **같은 파일**을 쓰고, 서버가 없으면 준비된 데모 답변으로 동작 |
| `lite-v1/` | Lite v1 보존본 |
| `team-expo/` | 팀 저장소 [trewqyu/expo](https://github.com/trewqyu/expo) `main` 전체 미러(커밋 기록 포함). 팀 자산 보관용. **`.vercelignore`로 웹 배포에서 제외**(원본 PDF에 담당자 연락처 포함) |

- 화면 수정은 서버 연결판(`frontend/desk/`)과 `lite/`에 똑같이 반영한다. 두 판은 따로 가지 않는다.
- 팀 저장소 내용 갱신: `git subtree pull --prefix=team-expo https://github.com/trewqyu/expo.git main`
- 이 저장소는 비공개로 유지하고, API 키는 커밋하지 않는다(키는 Render 환경 변수에만).
