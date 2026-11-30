# 개발용 점검 스크립트

`expo-flow-ai` 폴더에서 `EMBEDDINGS=on`으로 실행한다(배포본과 같은 검색 방식). LLM은 호출하지 않는다.

- `python scripts/dev/reg.py <이름>` — 두 행사 평가 전체(소싱인마켓 110, 푸드위크 약 74문항)를 돌려 문항별 판정과 답을 `scripts/dev/_reg/<이름>.json`에 저장하고 판정 수를 출력한다. 고치기 전·후를 각각 저장해 문항별로 비교한다(판정이 바뀐 문항, 답 글이 바뀐 문항).
- `python scripts/dev/probe.py <질문 파일.txt>` — 한 줄에 질문 하나. 답을 차례로 출력한다. `N=300`으로 출력 길이, `EV=foodweek2026`으로 행사 지정.
- `python scripts/dev/race_index.py` — 색인을 다시 만드는 동안(공지 쓰기·답 승인·문서 올리기) 들어온 검색이 오류를 내는지 본다. 오류가 있으면 종료 코드 1. `EMBEDDINGS` 없이 돈다.
- `python scripts/dev/dbg.py "질문" ["질문2" …]` — 답과 함께 판정 단계(tier), 보류 이유, 고른 문장을 보여 준다.

판정은 정답 문구의 글자 일치다. 거짓 양성이 있을 수 있으니 바뀐 답은 직접 읽는다(`docs/ANSWER_CHECK_20261112.md`).
