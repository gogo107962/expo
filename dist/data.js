/* EXPO FLOW demonstration fixtures. NOT official COEX/organizer data. */
window.EXPO_FLOW_SEED = {
  version: 2,
  events: [
    {
      id: 'smart26', name: '2026 스마트 비즈 엑스포', organizer: '스마트 비즈 전시 사무국 (가상)',
      venue: '코엑스 Hall A (예시)', starts: '2026-11-12', ends: '2026-11-14',
      summary: '산업·기술 전시형 시연 행사', category: 'industry', demo: true,
      boothPrices: { standard: 2500000, independent: 1800000 },
      facilities: [
        { id: 'electric', name: '추가 전기 (kW)', unitPrice: 120000 },
        { id: 'internet', name: '유선 인터넷 (회선)', unitPrice: 180000 },
        { id: 'water', name: '급·배수 (식)', unitPrice: 230000 },
        { id: 'furniture', name: '가구 세트', unitPrice: 150000 }
      ],
      tasks: [
        { id: 's1', title: '참가 계약 및 결제 내역 확인', due: '2026-10-19', category: '참가 계약', condition: 'all', owner: '참가기업' },
        { id: 's2', title: '사업자등록증 준비', due: '2026-10-28', category: '필수 서류', condition: 'all', owner: '참가기업', docId: 'sd1' },
        { id: 's3', title: '부대시설 신청서 확인', due: '2026-10-30', category: '부대시설', condition: 'all', owner: '참가기업', docId: 'sd2' },
        { id: 's4', title: '독립부스 설계도면 준비', due: '2026-11-02', category: '부스 시공', condition: 'independent', owner: '장치업체·참가기업', docId: 'sd3' },
        { id: 's5', title: '조립부스 기본 제공 시설 확인', due: '2026-11-02', category: '부스 준비', condition: 'standard', owner: '참가기업' },
        { id: 's6', title: '전시품 반입 계획 수립', due: '2026-11-06', category: '현장 준비', condition: 'all', owner: '참가기업', docId: 'sd4' },
        { id: 's7', title: '출입증 명단 등록', due: '2026-11-09', category: '현장 준비', condition: 'all', owner: '참가기업', docId: 'sd5' },
        { id: 's8', title: '전기 안전 및 시연 장비 점검', due: '2026-11-10', category: '시설·안전', condition: 'electric', owner: '참가기업·시설업체' }
      ],
      documents: [
        { id: 'sd1', title: '사업자등록증', due: '2026-10-28', condition: 'all', types: 'pdf,jpg,jpeg,png', hint: '상호·사업자번호·대표자 정보 확인' },
        { id: 'sd2', title: '부대시설 신청서', due: '2026-10-30', condition: 'all', types: 'pdf,xlsx,xls', hint: '시설 수량 및 신청인 정보 확인' },
        { id: 'sd3', title: '독립부스 설치 도면', due: '2026-11-02', condition: 'independent', types: 'pdf,jpg,png', hint: '부스 크기·동선·시공업체 기재 확인' },
        { id: 'sd4', title: '전시품 반입 신고서', due: '2026-11-06', condition: 'all', types: 'pdf,xlsx,xls', hint: '반입 물품 및 담당자 확인' },
        { id: 'sd5', title: '참가인원 출입증 명단', due: '2026-11-09', condition: 'all', types: 'pdf,xlsx,xls', hint: '출입 인원 및 담당자 확인' }
      ],
      notices: [
        { id: 'sn1', title: '시연 행사 준비자료 공개', date: '2026-10-26', body: '모든 기한과 시설비는 프로토타입 테스트용 예시입니다. 실제 전시회 규정은 주최사의 공지를 확인하세요.', level: 'info', condition: 'all' }
      ],
      guides: [
        { id: 'sg1', title: '참가기업 통합 준비 가이드', category: '운영 안내', text: '참가 확정 이후 계약·비용·서류·현장 준비를 점검합니다. 전시별 업무 마감일은 주최사 안내를 우선합니다.', source: '관리자 등록 데모 문서' },
        { id: 'sg2', title: '독립부스 시공 가이드', category: '부스 시공', text: '독립부스는 공간 제공 조건이므로 장치업체 선정, 도면, 안전 승인 등을 반드시 확인해야 합니다. 본 내용은 일반적인 예시입니다.', source: '관리자 등록 데모 문서' },
        { id: 'sg3', title: '부대시설 신청 가이드', category: '시설 안내', text: '추가 전기·유선 인터넷·급배수·가구의 사용량과 필요 여부를 사무국에 확인해 신청서를 작성합니다.', source: '관리자 등록 데모 문서' }
      ]
    },
    {
      id: 'food26', name: '2026 푸드 라이프 페어', organizer: '푸드 라이프 운영 사무국 (가상)',
      venue: '코엑스 Hall C (예시)', starts: '2026-11-25', ends: '2026-11-27',
      summary: '식품·시식 전시형 시연 행사', category: 'food', demo: true,
      boothPrices: { standard: 2750000, independent: 1950000 },
      facilities: [
        { id: 'electric', name: '추가 전기 (kW)', unitPrice: 130000 },
        { id: 'internet', name: '유선 인터넷 (회선)', unitPrice: 175000 },
        { id: 'water', name: '급·배수 (식)', unitPrice: 255000 },
        { id: 'furniture', name: '가구 세트', unitPrice: 165000 }
      ],
      tasks: [
        { id: 'f1', title: '참가 계약·결제 확인', due: '2026-11-03', category: '참가 계약', condition: 'all', owner: '참가기업' },
        { id: 'f2', title: '참가기업 정보 등록', due: '2026-11-06', category: '필수 서류', condition: 'all', owner: '참가기업', docId: 'fd1' },
        { id: 'f3', title: '시식·위생 운영 조건 확인', due: '2026-11-10', category: '식품 운영', condition: 'tasting', owner: '참가기업', docId: 'fd2' },
        { id: 'f4', title: '냉장장비 전력 및 안전 점검', due: '2026-11-12', category: '시설·안전', condition: 'cold', owner: '참가기업·시설업체' },
        { id: 'f5', title: '독립부스 시공계획 확인', due: '2026-11-15', category: '부스 시공', condition: 'independent', owner: '장치업체·참가기업', docId: 'fd3' },
        { id: 'f6', title: '출입증 등록', due: '2026-11-20', category: '현장 준비', condition: 'all', owner: '참가기업', docId: 'fd4' }
      ],
      documents: [
        { id: 'fd1', title: '참가기업 정보 확인서', due: '2026-11-06', condition: 'all', types: 'pdf,xlsx', hint: '업체·전시 품목·담당자 정보' },
        { id: 'fd2', title: '시식 운영계획서', due: '2026-11-10', condition: 'tasting', types: 'pdf,xlsx', hint: '시식 방식·위생관리 계획' },
        { id: 'fd3', title: '독립부스 시공계획서', due: '2026-11-15', condition: 'independent', types: 'pdf,jpg,png', hint: '시공업체 및 도면' },
        { id: 'fd4', title: '출입증 신청 명단', due: '2026-11-20', condition: 'all', types: 'pdf,xlsx', hint: '현장 담당자 정보' }
      ],
      notices: [
        { id: 'fn1', title: '식품 전시 준비 체크', date: '2026-10-26', body: '시식 예정 기업은 위생·냉장시설 요구사항을 추가로 확인하세요. 모두 데모 규칙이며 공식 의무를 뜻하지 않습니다.', level: 'attention', condition: 'tasting' }
      ],
      guides: [
        { id: 'fg1', title: '식품 전시 참가 안내', category: '운영 안내', text: '제품·시식·냉장설비 여부에 따라 준비사항이 달라집니다. 행사 주최사 확정 문서를 기준으로 판단하세요.', source: '관리자 등록 데모 문서' },
        { id: 'fg2', title: '시식 운영 사전 점검', category: '식품 운영', text: '시식 운영 방법과 위생·시설 계획을 사전에 검토합니다. 실제 제출 의무는 해당 행사 지침을 확인하세요.', source: '관리자 등록 데모 문서' }
      ]
    }
  ],
  partners: [
    { name: '스페이스웍스', category: '부스 시공', description: '조립·독립부스 제작·설치 (가상 업체)' },
    { name: '라이트온 렌탈', category: '가구·장비', description: '전시 가구 및 디스플레이 대여 (가상 업체)' },
    { name: '무브엑스 물류', category: '운송·물류', description: '전시품 운송 및 반입 계획 (가상 업체)' },
    { name: '프린트스튜디오', category: '홍보·인쇄', description: '전시 홍보물·배너 제작 (가상 업체)' }
  ]
};