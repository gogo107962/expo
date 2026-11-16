# EXPO DESK UI 데모 모음 (AISAP 저장소에서 옮김)

leomessiisgod/AISAP 저장소의 UI 데모 작업을 그대로 옮긴 폴더예요. 서버 없이 각 폴더의 `index.html`을 더블클릭하면 열려요.
기존 `expo-flow-ai/frontend/desk/`(서버 연결판)는 건드리지 않았어요.

| 폴더 | 내용 | 날짜 |
|---|---|---|
| `./` (index.html, app.js, app.css, hallmap.js, data/, img/) | 전체 기능 원본 **v3**: 3역할 로그인, 결재 흐름, 홀 맵, 피처링 목록 패턴, 콜드메일 | 2026-11-05 |
| `lite/` | **Lite v2 (주력)**: 필수 기능만(대시보드·체크리스트, AI 어시스턴트, Library, AI 사전 점검). 2026-11-11부터 `expo-flow-ai/frontend/desk/`(서버 연결판)와 같은 파일 — 서버가 없으면 준비된 데모 답변으로 동작 | 2026-11-16 |
| `lite-v1/` | Lite v1 보존본 (필수 기능만 켠 첫 경량판) | 2026-11-08 |

- 자세한 설명: [`DEMO_README.md`](DEMO_README.md)(원본), [`lite/README.md`](lite/README.md)(Lite v2)
- 회사·전시회·계정·연락처는 모두 가상(데모)이고, COEX 시설·도면 값만 AISAP 정제 데이터셋을 써요.
- Lite v2의 개발자 모드는 `lite/app.js`의 `RawStore` 한 곳에서 저장해요. 지금은 브라우저 DB(IndexedDB)이고, `RAW_API`에 서버 주소를 넣으면 `GET/POST/DELETE {RAW_API}/raw`로 서버 DB에 저장하도록 바꿀 수 있어요.

## 작업 기록 (2026-11-16 합침)
AISAP 저장소의 데모 커밋 기록(v1 2026-11-05 → v2 → v3 → Lite v1 → Lite v2 → 서버판 동기화)을 이 폴더 경로(`ui-demo/`)로 옮겨 이 저장소 기록에 합쳤어요.
`git log -- ui-demo/` 로 버전별 변경을 볼 수 있어요. 각 커밋 메시지 끝의 `(AISAP xxxxxxx)`는 원래 AISAP 커밋 번호예요.
AISAP 저장소에만 있던 팀 저장소 사본(`team-expo/`)과 Vercel 설정(`.vercelignore`)은 옮기지 않았어요.
