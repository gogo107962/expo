# EXPO DESK UI 데모 모음 (AISAP 저장소에서 옮김)

leomessiisgod/AISAP 저장소의 UI 데모 작업을 그대로 옮긴 폴더예요. 서버 없이 각 폴더의 `index.html`을 더블클릭하면 열려요.
기존 `expo-flow-ai/frontend/desk/`(서버 연결판)는 건드리지 않았어요.

| 폴더 | 내용 | 날짜 |
|---|---|---|
| `./` (index.html, app.js, app.css, hallmap.js, data/, img/) | 전체 기능 원본 **v3**: 3역할 로그인, 결재 흐름, 홀 맵, 피처링 목록 패턴, 콜드메일 | 2026-11-05 |
| `lite/` | **Lite v2**: 필수 기능만(대시보드·체크리스트, AI 어시스턴트, Library, AI 사전 점검) + 팀 UI 수정 9건 + 개발자 모드 RAW 데이터 삽입 | 2026-11-10 |
| `lite-v1/` | Lite v1 보존본 (필수 기능만 켠 첫 경량판) | 2026-11-08 |

- 자세한 설명: [`DEMO_README.md`](DEMO_README.md)(원본), [`lite/README.md`](lite/README.md)(Lite v2)
- 회사·전시회·계정·연락처는 모두 가상(데모)이고, COEX 시설·도면 값만 AISAP 정제 데이터셋을 써요.
- Lite v2의 개발자 모드는 `lite/app.js`의 `RawStore` 한 곳에서 저장해요. 지금은 브라우저 DB(IndexedDB)이고, `RAW_API`에 서버 주소를 넣으면 `GET/POST/DELETE {RAW_API}/raw`로 서버 DB에 저장하도록 바꿀 수 있어요.
