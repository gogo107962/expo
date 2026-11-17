# 소싱인마켓 EMS 매뉴얼 새 판(2026-10-19) 기준 수정안

- 작성: 2026-11-16, 데이터 파트
- 사용자 결정: 2026-11-16 "새 판 기준 수정안 만들기" (팀 저장소 파일은 직접 고치지 않고 팀이 반영)
- 반영 대상(팀 코드): `trewqyu/expo` → `expo-flow-ai/data/rules/sourcing2026.json` 한 파일
- 반영 방법: expo 저장소 루트에서 `git apply 작업기록/데이터/EMS매뉴얼_새판기준_수정안_20261116/sourcing2026.json.diff` (경로는 이 폴더 위치에 맞게), 그다음 `python -m backend.pipeline.build_db`

## 왜 바꾸나요

EMS 매뉴얼은 두 판이 있어요. 2쪽 제출서류 표의 비고 문구만 다르고 나머지 쪽은 글자가 같아요.

| 판 | PDF 생성일 | 팀 데이터 위치 | 2쪽 비고 |
| --- | --- | --- | --- |
| 옛 판 | 2026-10-12 | `data/sources/sourcing/attachments/ems_manual_2026.json`, `data/originals/sourcing2026-att-ems-manual-2026.pdf` | "※ 제출서류 4번 = 해당 참가업체 필수 제출", "5번 = 독립부스 참가업체 필수 제출", "6,7,8번 = 해당 참가업체 필수 제출" 있음 |
| 새 판 | 2026-10-19 | `data/sources/sourcing/attachments/ems_manual_2026_variant_form.json` (이미 수집됨) | 위 세 줄이 빠짐. 4번 체험/이벤트는 "선택 제출 항목… 제출을 권장" 설명만 남음 |

- 사용자가 11-16에 올린 PDF와 `ems_manual_2026_variant_form.json`의 sha256이 같아요(`7bbb69629abf14b2…`). 새 파일을 추가로 받을 필요는 없어요.
- 6·7·8번(위험물·중량물·보세)은 새 판 설명 글에도 "해당 품목을 반입하는 참가업체에 한해 필수 제출"이 그대로 있어서 바뀌는 것이 없어요.
- 지금 규칙 파일은 옛 판 2쪽의 "4번 = 해당 참가업체 필수 제출"을 인용해 `known_conflicts.event_level`(체험·이벤트: 선택 vs 필수)을 만들고 있어요. 새 판에는 그 문구가 없으니 충돌이 사라지고 '선택(권장)'만 남아요.

## 바꾸는 것 (diff 4곳)

1. `refs`에 `ems_1019`(새 판 = `ems_manual_2026_variant_form.json`) 추가. 기존 `ems`에는 "2쪽 외 동일" 메모만 추가.
   - 기존 `ems`를 통째로 새 판으로 돌리지 않은 이유: 빌드가 새 판 문서에는 옛 판과 다른 쪽(2·6·11쪽)만 본문으로 싣기 때문에, 1·6·7·11~14쪽 인용이 '원문에 없음'으로 떨어져요(시험해 봄: 점검 6번 경고 61/66).
2. 2쪽 표를 인용하는 3곳을 `ref: ems_1019`로 바꾸고, 쪽 번호를 `loc: 1` → `loc: 2`로 고침(원래 2쪽에 있는 문구인데 1쪽으로 적혀 있었음 — 두 판 모두 2쪽).
   - `items[facility]` "5. 부대시설 사용 신청서"
   - `known_conflicts.sign_indep`, `known_conflicts.indep_construction_listed`
3. `known_conflicts.event_level` 삭제.
4. `items[event]`(체험·이벤트 등록)의 `note`를 새 판 기준으로 고치고, `flag`("문서 내 표기 차이 · 사무국 확인 필요") 삭제.

`level`(선택), 마감, 다른 항목은 그대로예요.

## 시험 결과 (클라우드 사본에서 실행)

| 항목 | 바꾸기 전 | 바꾼 뒤 |
| --- | --- | --- |
| `build_db` 실행 | 성공 | 성공 |
| 점검 6 (인용이 원문에 있음) | 통과 evidence 66/66, facts 378/378 | 통과 evidence 66/66, facts 376/376 |
| conflicts | 33 | 32 (event_level 1건 감소) |
| conflict_facts | 109 | 107 |
| `tests/test_rules.py`, `tests/test_search.py` | — | 21 passed |

`data/processed/enriched.json`의 event_level 항목 2개는 빌드 산출물이라 다시 빌드하면 사라져요.

## 팀이 정할 것 (선택)

- `data/originals/`의 PDF를 새 판으로 바꿀지, 두 판을 함께 둘지. 이 수정안은 PDF를 건드리지 않아요.
- 화면이나 답변에서 "체험·이벤트는 필수일 수 있음" 안내를 쓰고 있다면 문구 정리. UI 부문 대조표: https://claude.ai/artifact/PZJ6JQHBEi7NuRM2jxgbF6
