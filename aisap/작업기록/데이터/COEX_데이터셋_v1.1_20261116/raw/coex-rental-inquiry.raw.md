---
source_url: https://business.coex.co.kr/rental-inquiry/
page_title: 대관문의 | 코엑스 BUSINESS
collected_at: 2026-11-02T08:10Z
method: 사용자 Chrome(확장 프로그램) → #site-content DOM 순회 추출(JS) + 양식 입력필드 속성(type/name/placeholder/accept) 조회. 양식은 입력·제출하지 않음.
extract_root: DIV#site-content (article 요소 없음)
---

- HOME ⟨링크: https://business.coex.co.kr/⟩
- 대관문의 ⟨링크: https://business.coex.co.kr/rental-inquiry/#;⟩

## 대관문의

### 신청 양식

• 아래 양식에 따라 대관문의를 남겨주시면 영업일 기준 2-3일 내에 메일로 회신 드립니다.

• 임대가 확정된 경우라도 제출서류가 사실과 다를 경우 대관이 취소될 수 있습니다.

• 임대서류 접수 후 검토를 위해 추가 서류를 요청할 수 있습니다.

• 임대 시 반영이 반드시 필요한 사항(부스 설치, 행사 진행이 불가능한 장소, 기간 및 사유 등)이 있을 경우 신청서 '참고사항' 란에 명시하여 주시기 바랍니다.

• 임대 일정, 규모는 국가 행사, 국제 행사 등 특이사항 발생 시 일부 조정, 변경될 수 있습니다.

계약체결 기한을 지키지 못하는 경우 임대가 자동으로 취소됩니다.

### 신청하기

업체명/기관명 *

문의업체 유형 *
- 주최사
- 대행사
- 기타

담당자 정보(이름/직함) *

전화번호 *

이메일 *
@
[배경이미지] url("https://business.coex.co.kr/wp-content/themes/coex-biz/assets/images/icon/ico_triangle_arrow.svg") 선택 하세요. 네이버 네이트 g메일 야후 한메일 다음 카카오

행사명 *

행사구분 *
- 기업회의
- 공공회의
- 학술회의
- 전시부대세미나
- 공연/이벤트
- 쵤영/제작발표회
- 전시회/박람회
- 공공캠페인
- 기타

행사규모 (참석자수/면적) *

희망 대관일자 (준비/철거 일정 포함) *
[배경이미지] ico_calendar02_black.svg ×2

기타 희망일자 및 요청사항 (선택사항)

희망 개최장소 *
- 전문 전시장
- 회의실
- 광장/로비

코엑스 이벤트 서비스
- 전시부스
- 행사연출(무대, 조명)
- 촬영/중계
- AV(LED/고사양 빔프로젝터 등)
- 배너
- VIP 가구
- 기타

행사소개 및 특이사항 기재 *

행사개요 첨부(선택)
파일첨부
파일업로드

### 개인정보 수집·이용 동의 [필수]
1. 수집 항목 : 소속, 이름, 이메일 주소, 전화번호

2. 수집·이용 목적

- 문의/요청 사항 접수 및 처리 결과 회신
- 분쟁조정을 위한 기록 보전

개인정보 수집·이용에 대한 동의를 하셔야 문의를 등록하실 수 있습니다.

동의

### 개인정보 마케팅 활용 동의 [선택]
1. 수집 항목 : 소속, 이름, 이메일 주소, 전화번호

2. 수집·이용 목적

- 코엑스 소식, 서비스 및 이벤트 정보 안내(전화, 이메일, SMS 발송)

3. 보유·이용 기간 : 동의 철회 시 까지

(「정보통신망 이용촉진 및 정보보호 등에 관한 법률」에 따라 2년마다 수신동의 안내)

상기 마케팅 정보 활용에 동의하지 않을 권리가 있습니다.

단, 동의하지 않으실 경우 정보 수신이 제한될 수 있습니다.

동의

※ 임대문의에 대한 답변은 영업일 기준 2~3일 내에 메일로 회신 드립니다.

[버튼] 문의하기

=FORM FIELDS (DOM 속성, 순서대로)=
INPUT:text:contact_rental_company_name
INPUT:radio:contact_inquiry_company_type = 주최사 / 대행사 / 기타
INPUT:text:contact_inquiry_company_type_etc  placeholder="기타사항을 적어주세요."
INPUT:text:contact_rental_user_name
INPUT:text:contact_rental_user_tell  placeholder="-을 제외한 숫자만 입력해 주세요."
INPUT:text:contact_rental_email_id  placeholder="Email"
INPUT:text:contact_rental_email_domain  placeholder="직접입력"
SELECT:email_domain_list
INPUT:text:contact_rental_exhibition_title
INPUT:checkbox:contact_rental_exhibition_type = 기업회의 / 공공회의 / 학술회의 / 전시부대세미나 / 공연/이벤트 / 쵤영/제작발표회 / 전시회/박람회 / 공공캠페인 / 기타
INPUT:text:contact_rental_exhibition_type_etc  placeholder="기타사항을 적어주세요."
INPUT:text:contact_rental_exhibition_scale
INPUT:text:contact_rental_start_date  placeholder="시작일자 선택"
INPUT:text:contact_rental_end_date  placeholder="종료일자 선택"
INPUT:text:contact_rental_request_text  placeholder="* 차순위 일정 및 선호하는 요일 등 필요 시 기재"
INPUT:checkbox:contact_rental_exhibition_place = 전문 전시장 / 회의실 / 광장/로비
INPUT:checkbox:contact_rental_svent_service = 전시부스 / 행사연출(무대, 조명) / 촬영/중계 / AV(LED/고사양 빔프로젝터 등) / 배너 / VIP 가구 / 기타
INPUT:text:contact_rental_svent_service_etc  placeholder="기타사항을 적어주세요."
INPUT:text:contact_rental_note
INPUT:file:contact_attach  accept=".pdf, .doc, .xls, .xlsx, .hwp, .docx, .ppt, .pptx"
INPUT:checkbox:contact_agree
INPUT:checkbox:marketing_agree
(hidden: exhibitions_nonce, _wp_http_referer — 값 미수집)
※ HTML required 속성은 어느 필드에도 없음. 필수 여부는 화면 라벨의 "*" 표시로만 확인됨.

=LINKS=
HOME -> https://business.coex.co.kr/
대관문의 -> https://business.coex.co.kr/rental-inquiry/#;
=IMGS=
아이콘(배경) ico_triangle_arrow.svg, ico_calendar02_black.svg ×2 — UI 아이콘, 지식 가치 없음
