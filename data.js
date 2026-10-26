// ExpoReady AI — prototype data layer.
// Source-backed values and illustrative values are intentionally labeled separately.
const SOURCES = {
  manual: 'https://sourcinginmarket.oopy.io/',
  faq: 'https://www.sourcinginmarket.co.kr/sub-12',
  registration: 'https://www.sourcinginmarket.co.kr/sub-03',
  vendors: 'https://business.coex.co.kr/exhibition-hall/cooperative-firm/',
  coexGuides: 'https://business.coex.co.kr/exhibition-hall/coex-lease-info/guide/'
};
const EVENT_CATALOG = {
  sourcing: {
    id: 'sourcing', title: '소싱인마켓 2026', subtitle:'COEX Hall C · 2026.11.25 – 11.27',
    venue: '코엑스 C홀', dates: ['2026-11-25','2026-11-27'],
    sourceType:'official', tags:['소비재','유통','바이어 상담'],
    pricing: { shell:{early:2500000,normal:2900000}, alpha:{early:3000000,normal:3400000}, premium:{early:3500000,normal:3900000}, independent:{early:2200000,normal:2600000} },
    cornerPrice:300000,
    sourceUrl:SOURCES.registration
  },
  food: {id:'food', title:'식품 전시회 · 확장 시나리오',subtitle:'실제 행사 아님 · 구조 검증용 예시',venue:'가상 행사', dates:['2026-12-10','2026-12-12'],sourceType:'demo',tags:['식품','시식','냉장'],pricing:{shell:{early:2200000,normal:2700000},alpha:{early:2500000,normal:3100000},premium:{early:3300000,normal:3700000},independent:{early:1900000,normal:2400000}},cornerPrice:300000},
  industrial:{id:'industrial',title:'산업기술 전시회 · 확장 시나리오',subtitle:'실제 행사 아님 · 구조 검증용 예시',venue:'가상 행사',dates:['2027-03-10','2027-03-12'],sourceType:'demo',tags:['장비','안전','고전력'],pricing:{shell:{early:3000000,normal:3500000},alpha:{early:3300000,normal:3800000},premium:{early:4000000,normal:4500000},independent:{early:2800000,normal:3300000}},cornerPrice:300000}
};
const BOOTHS = [
  {id:'shell',title:'조립부스',caption:'기본 집기·전기 일부 포함 (행사 규정 확인)'},
  {id:'alpha',title:'알파부스',caption:'행사별 제공 사양 확인 필요'},
  {id:'premium',title:'프리미엄부스',caption:'행사별 제공 사양 확인 필요'},
  {id:'independent',title:'독립부스',caption:'면적 제공·별도 시공 (소싱인마켓 2부스 이상)'}
];
const TASK_DEFS = [
  {id:'badge',title:'참가기업 출입증 신청서',category:'서류',due:'2026-10-23',dueType:'official',required:true,source:'manual',type:'upload',note:'전 참가기업 필수. 사무국 온라인 신청 시스템에서 접수.'},
  {id:'sign',title:'현황판 및 상호간판명 신청서',category:'서류',due:'2026-10-23',dueType:'official',required:true,source:'manual',type:'upload',note:'현황판과 부스 간판에 표시될 회사명 확인.'},
  {id:'directory',title:'참가기업 온라인 디렉토리 등록',category:'서류',due:'2026-10-23',dueType:'demo',required:true,source:'manual',type:'external',note:'공식 매뉴얼 필수 항목. 상세 제출 기한은 최종 공지 확인 필요.'},
  {id:'facilities',title:'부대시설 사용 신청서',category:'시설',due:'2026-10-23',dueType:'demo',required:false,source:'manual',type:'upload',note:'독립부스 필수. 예시 기한이며 행사 최신 공지 재확인 필요.',when:['independent','electric','internet','refrigeration']},
  {id:'contractor',title:'장치업체 선정 및 시공 관련 서류',category:'시설',due:'2026-11-05',dueType:'demo',required:true,source:'manual',type:'upload',when:['independent'],note:'독립부스 대상. 날짜는 프로토타입 임의 일정.'},
  {id:'internet',title:'유선 인터넷 신청 조건 확인',category:'시설',due:'2026-11-08',dueType:'demo',required:false,source:'faq',type:'external',when:['internet'],note:'유선 LAN은 신청 업체에만 제공됨. 날짜는 예시.'},
  {id:'cold',title:'냉장·냉동 장비 전력 사용 조건 확인',category:'시설',due:'2026-11-08',dueType:'demo',required:false,source:'faq',type:'external',when:['refrigeration'],note:'24시간 전력 등 관련 조건 확인. 날짜는 예시.'},
  {id:'transport',title:'전시품 운송 및 반입 계획 확정',category:'운영',due:'2026-11-18',dueType:'demo',required:true,source:'manual',type:'task',note:'반입 동선·설치 일정·담당자를 사무국 안내에 맞춰 확인.'},
  {id:'setup',title:'현장 설치 및 부스 최종 점검',category:'현장',due:'2026-11-23',dueType:'official',required:true,source:'registration',type:'task',note:'소싱인마켓 설치 기간 11/23~11/24.'},
  {id:'opening',title:'전시 운영 개시',category:'현장',due:'2026-11-25',dueType:'official',required:true,source:'registration',type:'task',note:'소싱인마켓 11/25~11/27.'},
  {id:'teardown',title:'전시품 반출 및 철거',category:'현장',due:'2026-11-27',dueType:'official',required:true,source:'registration',type:'task',note:'실제 반출시간은 현장 안내 확인.'},
  {id:'hygiene',title:'시식·식품 취급 관련 운영요건 확인',category:'운영',due:'2026-12-02',dueType:'demo',required:true,when:['food'],type:'task',note:'식품 전시 특성의 가상 예시. 구체적 의무사항은 주최 측 규정 확인.'},
  {id:'machinery',title:'장비 반입·안전 조건 사전 확인',category:'시설',due:'2027-03-01',dueType:'demo',required:true,when:['industrial'],type:'task',note:'산업기술 전시 특성의 가상 예시.'}
];
const LIBRARY = [
  {id:'manual',title:'소싱인마켓 2026 참가기업 매뉴얼',category:'참가 가이드',desc:'전시회 주요 사항, 신청 양식, 장치공사·반입 등',url:SOURCES.manual,official:true,kind:'온라인 문서'},
  {id:'faq',title:'소싱인마켓 참가업체 FAQ',category:'FAQ',desc:'부스 유형, 참가비, 인터넷·전기, 시공 관련 자주 묻는 질문',url:SOURCES.faq,official:true,kind:'웹페이지'},
  {id:'registration',title:'2026 부스 참가신청 안내',category:'참가 가이드',desc:'부스 타입별 공개 참가비, 참가 절차, 설치·철거 일정',url:SOURCES.registration,official:true,kind:'웹페이지'},
  {id:'vendors',title:'코엑스 서비스 협력업체',category:'협력업체',desc:'부문별 등록 업체 현황 및 문의처 확인',url:SOURCES.vendors,official:true,kind:'공식 업체 목록'},
  {id:'coexGuides',title:'코엑스 전시장 안내자료',category:'운영규정',desc:'전시장 이용 안내서, 시설운영 규정 등',url:SOURCES.coexGuides,official:true,kind:'자료실'}
];
const PARTNERS = [
 {name:'(주)경동기획',area:'전시디자인설치',phone:'02-2038-5905',source:SOURCES.vendors},
 {name:'(주)그룹엠코',area:'전시디자인설치',phone:'031-915-3300',source:SOURCES.vendors},
 {name:'SK브로드밴드',area:'전화·무선인터넷',phone:'02-6000-1588',source:SOURCES.vendors},
 {name:'KTNET',area:'유선인터넷',phone:'02-6000-2356',source:SOURCES.vendors}
];
const FACILITIES = [
 {id:'power',name:'전기 추가 신청',unit:'kW',price:60000,note:'견적용 예시 단가 · 실제 행사 견적 확인'},
 {id:'lan',name:'유선 인터넷',unit:'포트',price:150000,note:'견적용 예시 단가 · 실제 행사 견적 확인'},
 {id:'water',name:'급배수',unit:'건',price:150000,note:'견적용 예시 단가 · 실제 행사 견적 확인'},
 {id:'furniture',name:'추가 가구·비품',unit:'건',price:100000,note:'견적용 예시 단가 · 실제 업체 견적 확인'}
];
