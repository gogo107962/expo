# COEX 업무지식 데이터 수집 결과 및 품질 검증 보고서

- 데이터셋: AX Assistant AI — COEX 업무지식 데이터셋 1차 (전시장 시설·임대·현장이용 10개 페이지)
- 작성일: 2026-11-02 · 버전 v1.0 · 운영사: COEX(코엑스)
- 저장 위치: `/mnt/project-files/coex_dataset/` (프로젝트 공유 폴더)

---

## 1. 요약

| 항목 | 결과 |
| --- | --- |
| 대상 URL | 10개 |
| 원문 수집 | 10/10 수집 완료 (본문·표·목록·링크·이미지 주소·첨부 주소) |
| 정제 문서(md) / 청크(jsonl) / 정형(json) | 각 10개 |
| RAG 청크 | 52개 (`all_chunks.jsonl`에 통합본 포함) |
| 이미지 메타데이터 | 54건 (지식성 지도·도면 22건, 홍보 사진·QR 32건) |
| 첨부파일 연결 정보 | 14건 (다운로드는 하지 않음) |
| 검증 이슈(원문 오류 의심·확인 필요) | 45건 |
| JSONL 유효성 | 52줄 모두 유효한 JSON, 필수 필드 누락 0, chunk_id 중복 0 |

**'전체 수집 완료'가 아닌 부분:** 이미지·도면의 내용 분석(OCR/Vision)은 하지 않았습니다. 이미지가 있다는 사실과 원본 주소만 기록했고, `analysis_status: 미분석`으로 표시했습니다.

## 2. 수집 방법과 제약

1. 클라우드 작업공간에서 `business.coex.co.kr` 접속은 네트워크 정책으로 차단되었습니다(프록시 403). WebFetch는 원문 전문 대신 요약만 돌려주어 원천 데이터로 쓰지 않았습니다.
2. 그래서 사용자 PC에 연결된 Chrome(Claude in Chrome 확장)으로 각 페이지를 열고, JS로 본문 영역(`article`, 없으면 `#site-content`)의 DOM을 순서대로 읽어 텍스트·표·링크·이미지를 추출했습니다.
3. 화면에 보이지 않는 **숨김 탭 내용**(편의시설 2F~4F, 홀별 레이아웃 '상세 위치' 이미지)도 DOM 속성(`data-link`, `data-check`)에서 함께 수집했습니다.
4. 표의 병합 셀(rowspan/colspan)은 Raw에 `⟨병합⟩` 표시로 펼쳐 원 구조를 보존했습니다.
5. 대관문의 양식은 입력하거나 제출하지 않았습니다. 화면 문구와 입력 필드 속성만 기록했습니다.
6. 첨부파일(PDF·DWG·JPG 도면)은 인수인계 기록상 사용자가 이미 받은 것으로 되어 있어 다시 내려받지 않았습니다. 파일명·원본 URL·형식·관련 페이지만 기록했습니다. *Hall B·C·D·THE PLATZ 도면도 확보되어 있는지는 한 번 확인해 주세요.*

## 3. 데이터 구조 (3계층)

| 계층 | 위치 | 내용 |
| --- | --- | --- |
| A. Raw | `raw/<document_id>.raw.md` | DOM 추출 원문. 원문 오류·띄어쓰기도 그대로 둠. URL·수집 시각 기록 |
| B. Cleaned | `documents/<document_id>.md`, `.jsonl` | 섹션 분류, 2열×2쌍 표를 '항목 \| 내용'으로 펼침, 검색용 청크 |
| C. Enriched | `.md` 5장, `.json`의 `validation_issues`·`normalized_value` | 원문 오류 의심, 검산 결과, 정규화 값, 관련 문서 연결 |

정형 JSON의 수치는 `source_value`(원문)와 `normalized_value`(정규화)를 분리했습니다. 의심 값은 `normalized_value`를 비우거나 `validation_status: suspected_error / needs_review`로 표시했습니다.

### 상위 분류 체계

| 대분류 | 소분류 | 문서 |
| --- | --- | --- |
| A. 전시홀 시설·규격 | 전시홀 목록 | coex-facilities-information |
| | 전시홀 상세 | coex-hall-a, coex-hall-b, coex-hall-the-platz, coex-hall-c, coex-hall-d |
| B. 임대·대관 절차 | 임대 절차 | coex-lease-procedure |
| | 대관 문의 | coex-rental-inquiry |
| C. 현장 이용 안내 | 주차 운영 정책 | coex-parking-information |
| | 편의시설 안내 | coex-amenities |

## 4. 문서별 수집 상태

| document_id | 페이지 | 수집 상태 | 검증 상태 | 청크 | 이미지 | 첨부 | 이슈 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| coex-parking-information | 전시장 주차안내 | 수집 완료 | needs_review | 6 | 3 | 0 | 6 |
| coex-lease-procedure | 임대절차 및 상담(정기대관) | 수집 완료 | needs_review | 6 | 0 | 0 | 5 |
| coex-amenities | 편의시설 | 수집 완료 | source_verified | 10 | 10 | 0 | 5 |
| coex-rental-inquiry | 대관문의 | 수집 완료 | needs_review | 4 | 0 | 0 | 5 |
| coex-facilities-information | COEX 시설안내 | 수집 완료 | source_verified | 6 | 5 | 0 | 4 |
| coex-hall-a | Hall A | 수집 완료 | needs_review | 4 | 6 | 4 | 3 |
| coex-hall-b | Hall B | 수집 완료 | source_verified | 4 | 6 | 3 | 3 |
| coex-hall-the-platz | THE PLATZ(더플라츠) | 수집 완료 | needs_review | 4 | 12 | 1 | 6 |
| coex-hall-c | Hall C | 수집 완료 | needs_review | 4 | 6 | 3 | 5 |
| coex-hall-d | Hall D | 수집 완료 | source_verified | 4 | 6 | 3 | 3 |

'수집 완료'는 텍스트·표·링크·이미지/첨부 주소 기준입니다. 이미지 내용 분석은 모든 문서에서 '미분석'입니다.
'source_verified'도 원문과 대조했다는 뜻이며, 코엑스가 확인한 값이라는 뜻은 아닙니다.

## 5. 주요 원문 오류 의심·확인 필요 사항

원문은 고치지 않았고, 아래는 분석 결과(Enriched)입니다. 코엑스나 주최측 확인이 필요합니다.

| 문서 | 내용 | 판단 근거 |
| --- | --- | --- |
| Hall A | 세부규격 규모(Ft) "42.4 > 472.4x236.2" | 144×72m를 환산하면 472.4×236.2ft. 앞의 "42.4 >"는 표기 오류로 보임 (기존 샘플과 같은 판단) |
| Hall C | C1 면적 2,572m² (C2~C4는 2,592m²) | 규모가 모두 36.0×72.0m(=2,592m²)로 같음. 다만 합계 10,348m²와는 맞음 |
| Hall C | 전체 면적 Ft² 111,600 | 10,348m²를 환산하면 약 111,385ft². 111,600은 Hall A(10,368m²) 값과 같음 |
| THE PLATZ | 도면기준 면적 ft² "2,3939" | 쉼표 위치 오류로 보임 (2,224m²는 약 23,939ft²) |
| THE PLATZ | 부속룸1: 15×6.5m인데 87.5m² | 15×6.5=97.5m². ft² 942는 87.5m²와 맞음 |
| THE PLATZ | "JPG" 다운로드 버튼이 .dwg 파일로 연결됨 | 원문 링크 그대로 |
| THE PLATZ | 세부규격 표의 열 수가 맞지 않음 | 머리글 4셀, 데이터 행은 5열 병합 |
| 주차안내 | 화물차 무료주차 소제목이 "Hall A,B (1층)"만 있음 | Hall C·D에도 같은 기준이 적용되는지 원문에 없음 |
| 주차안내 | "QR 코드 배치 예정" | '예정' 표현이라 최신성 확인 필요 |
| 대관문의 | 선택지 "쵤영/제작발표회" | '촬영'의 오타로 보임 |
| 편의시설 | 장애인 화장실 운영시간은 1F에만 기재 | 2F~4F 운영시간은 원문에 정보 없음 |
| 임대절차 | 대관운영위원회 내부위원(2명) 역할 칸이 비어 있음 | 원문 그대로 |

전체 45건은 각 문서 `.md` 5장과 `.json`의 `validation_issues`에 있습니다.

## 6. 품질 점검 (지침 6장 10개 항목)

| # | 점검 항목 | 결과 |
| --- | --- | --- |
| 1 | 제목·본문 누락 | 자동 대조: Raw 문장 중 정제본에 없는 것은 메뉴 앵커, 링크 화살표, 필드 속성 줄(정제본에서 표로 재구성)뿐임 |
| 2 | 표 행·열 보존 | 10개 문서의 모든 표를 행 단위로 옮김. 병합 구조는 Raw에 보존. THE PLATZ 표 구조 오류는 이슈로 기록 |
| 3 | 숫자·날짜·단위·조건 일치 | 자동 대조: Raw의 숫자 토큰 246개가 모두 정제본 md에 있음 (예외: Raw 메모에 쓴 '1000' 1개, 원문 값 아님) |
| 4 | 중복 수집 | chunk_id 52개 모두 고유. 시설안내 목록 요약과 홀 상세는 내용이 겹치지만 출처 페이지가 달라 별도 문서로 두고 related_documents로 연결 |
| 5 | 이미지·첨부 참조 | 이미지 54건, 첨부 14건 모두 원본 URL 기록. storage_path는 실제 보관 경로를 확인하지 못해 null |
| 6 | 원문 / 추론 분리 | 원문은 Raw·정제 본문, 추론은 '5. 주의사항(Enriched)'과 normalized_value·validation_note에만 둠. 개요 문장 중 정제 시 작성한 것은 "(정제 시 작성)"으로 표시 |
| 7 | JSONL 유효성 | 52줄 모두 json.loads 통과, 필수 10개 필드 누락 0 |
| 8 | 청크 독립성 | 모든 청크 content가 "코엑스 + 시설/메뉴명 + 섹션" 접두어로 시작 |
| 9 | 출처 추적 | 모든 청크에 source_url, page_title, collected_at, document_id 포함 |
| 10 | 미수집 사유 | 이미지 내용 미분석, 첨부 미다운로드, 범위 밖 링크 미수집 사유를 manifest와 각 문서에 기록 |

## 7. 최초 범위 밖에서 발견한 관련 페이지 (미수집)

| URL | 내용 | 발견 위치 |
| --- | --- | --- |
| https://business.coex.co.kr/exhibition-hall/rental-cost/ | 임대 비용 (홀별 #hall-a~d) | Hall A~D |
| https://business.coex.co.kr/exhibition-hall/rental-cost/rent/ | 임대비용(임대비 & 관리비) | 임대절차 |
| https://business.coex.co.kr/exhibition-hall/coex-lease-info/notice/ | 임대관련자료(도면, 기술지원신청서 등) | 임대절차 |
| https://business.coex.co.kr/exhibition-hall/facilities-information-floor/ | 시설안내 도면보기 | 시설안내 |
| https://business.coex.co.kr/meeting-room/lease-procedure/ | 회의실 임대절차 (THE PLATZ 임대문의 경로) | 시설안내 |
| https://www.coexstore.co.kr/exh-rnt/exh-rnt-info?exhRntId=23 | 대관신청 사이트 | 임대절차 |
| https://business.coex.co.kr/guide/conference-room-parking-information/ | 회의실 주차안내 | 사이트 메뉴 |
| https://business.coex.co.kr/exhibition-hall/coex-lease-info/guide/ · /form/ | 안내자료 · 신청서 및 신고서 | 사이트 메뉴 |
| https://business.coex.co.kr/online-work-report/ | 온라인 작업신고 | 사이트 메뉴 |

참가기업 질문에 자주 나올 만한 순서로 보면 임대 비용, 신청서 및 신고서, 안내자료(이용안내서)가 다음 수집 우선순위로 적합해 보입니다.

## 8. 이전 작업과의 관계

- 인수인계 샘플(`research_notes/COEX_데이터수집/샘플_HallA.md`)의 document_id(`coex-hall-a`), 분류 체계(A/B/C), "⚠ 확인 필요" 표시 방식을 그대로 썼습니다.
- Hall A는 다시 수집해 샘플 값과 대조했고 모두 일치했습니다. 샘플 이후 달라진 점은 VR 링크에 `sid` 파라미터가 붙어 있다는 것 하나입니다.
- 샘플 검수 질문 중 "2열 쌍 표를 '항목|내용'으로 펼쳐도 되는가"는 아직 답을 받지 못해, 샘플 방식(펼침)을 유지하고 Raw에 원 구조를 남겼습니다.

## 9. 다음 선택지

1. 도면·지도 이미지 Vision 분석: 주차 동선 지도, 홀별 평면도 5장, 편의시설 층 지도 4장. 로딩덕·출입구 위치처럼 텍스트에 없는 정보를 보강할 수 있습니다.
2. 7장의 범위 밖 페이지 추가 수집 (임대 비용부터).
3. 5장의 확인 필요 항목을 코엑스에 문의할 질문 목록으로 정리.

## 10. 재현 방법

- `tools/build.py`, `tools/halls.py`, `tools/guides.py`: Raw에서 옮겨 적은 값으로 md·jsonl·json·manifest를 만드는 스크립트 (`python3 tools/build.py <출력폴더>`)
- `tools/validate.py`: JSONL 유효성, 필수 필드, 중복, Raw 대비 숫자·문장 누락을 자동으로 점검
