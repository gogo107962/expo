# COEX 데이터셋 v1.1 변경 내역 (2026-11-16)

기준: v1.0 (2026-11-02, `/mnt/project-files/coex_dataset/`). 사용자 승인: 2026-11-16 "원문 오류 45건 추천안대로 전부 진행".
정리표: https://claude.ai/artifact/7VNU5Cx1TVMzX5iLkGEL44

## 바뀐 것
- 원문 오류 의심 45건 모두에 처리 결과를 붙였습니다 (`validation_issues[].group / resolution_status / resolution / inquiry_id`).
- 숫자 보정 4건 (`normalized_value`): Hall A 규모 472.4×236.2ft, Hall C 전체 약 111,385ft², THE PLATZ 23,939ft², THE PLATZ 부속룸1 87.5m²(치수는 확인 필요).
- 11/5 도면 결정 3건 연결: Hall A 천장고 7.5/9.0m(배너 8.0m), Hall C C1 2,572m², Hall C 다용도실 5실.
- 청크 15개 끝에 "※ 정제 보정 안내(원문 아님, v1.1)" 문구를 붙였습니다. AI가 틀린 숫자나 없는 정보를 말하지 않도록 하기 위함입니다.
- 각 문서 md에 "5-1. v1.1 보정 내역" 표를 넣었습니다.
- 코엑스 문의 목록 12건: `코엑스_문의목록_20261116.md`.

## 바뀌지 않은 것
- raw/ 원문 10개 (diff 결과 동일).
- 청크 수 52개, chunk_id, 청킹 기준, 필드 구성.
- `tools/validate.py` 결과가 v1.0과 같음 (오류 0, 숫자 누락 0).

## 묶음별 건수
A 숫자 오류 7 · B 정보 없음 10 · C 최신성 2 · D 답변 가이드 6 · E 표기 차이 7 · F 표 구조 기록 7 · G 미분석·범위 밖 6 = 45

## 재현
`python3 tools/patch_v1_1.py <v1.0 폴더> <새 출력 폴더>`
