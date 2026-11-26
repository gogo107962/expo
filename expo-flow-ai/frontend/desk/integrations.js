/* EXPO DESK 외부 연동 데모 (2026-11-19)
   사용자 결정: 추천한 외부 연동 도구를 모두 UI 데모에 '붙는 모습'으로 보여 준다. 정식 연결(OAuth·API 키)은 하지 않는다.
   - 연동 센터 화면(#apps): 서비스 구역별로 앱을 보여 주고, 데모 연결·해제를 할 수 있다.
   - 각 업무 화면 맨 위에 '연결된 앱' 띠를 붙인다(11-23부터 모든 화면에서 맨 위)(app.js는 거의 건드리지 않고, 화면이 그려질 때 끼워 넣음).
   - 앱 버튼을 누르면 단계 애니메이션 → 그 앱에 생길 결과 미리보기를 보여 준다. 실제로 보내거나 저장하지 않는다.
   연결 상태는 이 브라우저(localStorage)에만 남는 데모 값이다.
   2026-11-19 추가: 서버에 키가 있으면 구글 캘린더·Gmail·드라이브·노션 4개는 실제 연결(아래 LIVE).
   2026-11-23: 연결 유지 — 서버가 잠들었다 깨어나도 끊기지 않는다(LIVE.mode === 'keep').
   2026-11-25 (사용자 지시): ① 구글 도구 전체(문서·스프레드시트·프레젠테이션·Meet 추가, 새 권한 없음) ② 무료이고 플랫폼 심사가 없는 것은 실제 연결
   (지도·길안내 = 지도 앱 주소, Teams = 웹훅, Figma = 읽기 전용 키), 유료·심사 대상(알림톡·전자서명·결제·번역·미리캔버스·Canva)은
   APPS 의 mock 표시로 '목업'만 유지 ③ 역할(참가사·주최사·운영사)별 업무 화면에 맞는 도구를 다시 배치(STRIP). */
(function () {
  'use strict';
  var KEY = 'expo-desk-integ-v1';
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function D() { return window.DEMO || {}; }

  /* ---------- 앱 목록 (로고 대신 글자 타일) ---------- */
  var APPS = {
    gcal:   { n: 'Google 캘린더', area: 'docs', mono: '31', bg: '#1A73E8', fg: '#fff', what: '마감·일정을 내 캘린더에 자동으로', scope: ['캘린더 일정 보기·추가'], at: ['대시보드', '세부 일정표', '공지사항', '전시장 일정'] },
    gmail:  { n: 'Gmail', area: 'msg', mono: 'M', bg: '#EA4335', fg: '#fff', what: '초청·협력 메일 초안을 내 Gmail에 (보내기는 직접)', scope: ['임시보관함에 초안 만들기', '보내지 않음 — 확인 후 직접 보내기'], at: ['바이어 초청 메일', '콜드메일', '협력업체 메일'] },
    gdocs:  { n: 'Google 문서', area: 'docs', mono: 'Do', bg: '#4285F4', fg: '#fff', what: '검토 결과·답변·안내문을 구글 문서로', scope: ['이 앱이 만든 문서만 다루기'], at: ['제출·신청 관리', '서류 1차 검토', '문의 관리', '문서 차이 점검'] },
    gsheets: { n: 'Google 스프레드시트', area: 'docs', mono: 'Sh', bg: '#0F9D58', fg: '#fff', what: '할 일·참가사 현황·승인 내역을 표로', scope: ['이 앱이 만든 시트만 다루기'], at: ['세부 일정표', '참가사 현황', '통합 승인함', '처리 이력'] },
    gslides: { n: 'Google 프레젠테이션', area: 'docs', mono: 'Sl', bg: '#F4B400', fg: '#191919', what: '주간 브리핑·현장 브리핑 장표 초안', scope: ['이 앱이 만든 발표 자료만 다루기'], at: ['주최사 대시보드', '통합 관제'] },
    gmeet:  { n: 'Google Meet', area: 'msg', mono: 'Me', bg: '#00897B', fg: '#fff', what: '바이어·협력업체 화상 상담 링크 만들기', scope: ['Meet 링크가 달린 일정 만들기', '초대 메일은 보내지 않음'], at: ['바이어 초청 메일', '콜드메일', '협력업체 메일'] },
    gdrive: { n: 'Google 드라이브', area: 'docs', mono: 'Dr', bg: '#188038', fg: '#fff', what: '제출 서류·도면을 팀 폴더에 보관', scope: ['EXPO DESK 폴더에 파일 만들기'], at: ['제출·신청 관리', 'Library', '홀 맵'] },
    notion: { n: 'Notion', area: 'docs', mono: 'N', bg: '#191919', fg: '#fff', what: '체크리스트·회의 메모를 팀 위키로', scope: ['선택한 페이지에 쓰기'], at: ['세부 일정표', '문의 관리'] },
    kakao:  { n: '카카오 알림톡', area: 'msg', mono: 'K', bg: '#FEE500', fg: '#191919', what: '반입·마감 알림을 담당자 휴대폰으로', scope: ['승인된 알림톡 템플릿 발송'], at: ['세부 일정표', '부스 App', '통합 승인함'], mock: '비즈 채널 심사 · 발송 건당 요금' },
    slack:  { n: 'Slack', area: 'msg', mono: '#', bg: '#4A154B', fg: '#fff', what: '팀 채널에 진행 상황 공유', scope: ['선택한 채널에 글 쓰기'], at: ['대시보드', '서류 1차 검토', '공지 쓰기', '통합 승인함'] },
    teams:  { n: 'Microsoft Teams', area: 'msg', mono: 'T', bg: '#5059C9', fg: '#fff', what: '사내 메신저가 Teams인 회사용', scope: ['선택한 팀 채널에 글 쓰기'], at: ['주최사 대시보드', '통합 관제', '통합 승인함'], sub: '채널 웹훅' },
    esign:  { n: '전자서명', area: 'deal', mono: '✍', bg: '#0F7FA8', fg: '#fff', what: '참가 계약서·서약서를 온라인 서명으로', scope: ['서명 요청 보내기', '서명 완료 문서 받기'], at: ['제출·신청 관리', '참가사 현황'], sub: '모두싸인·DocuSign 류', mock: '전자서명 서비스 유료 계약' },
    pay:    { n: '결제', area: 'deal', mono: '₩', bg: '#3182F6', fg: '#fff', what: '참가비·부대시설 비용 결제 링크', scope: ['결제 링크 만들기', '결제 결과 받기'], at: ['제출·신청 관리', '참가사 현황'], sub: '토스페이먼츠 등 PG', mock: 'PG사 가맹 심사 · 수수료' },
    biz:    { n: '사업자등록 상태 조회', area: 'check', mono: '사', bg: '#2E7D32', fg: '#fff', what: '참가사 사업자 상태(계속·휴업·폐업) 확인', scope: ['사업자번호로 상태 조회'], at: ['참가사 현황', '기업 정보·담당자', '참가 신청 준비'], sub: '국세청 공공데이터 API' },
    maps:   { n: '지도·길안내', area: 'check', mono: '⌖', bg: '#03C75A', fg: '#fff', what: '역·주차장에서 홀 입구까지 길안내', scope: ['장소 검색·길찾기'], at: ['홀 맵', '부스 App', '전시장 일정'], sub: '카카오맵·네이버 지도 · 키 없이 바로' },
    trans:  { n: '번역', area: 'content', mono: 'A文', bg: '#00A3FF', fg: '#fff', what: '해외 바이어 메일·안내문 번역', scope: ['보낸 글 번역'], at: ['바이어 초청 메일', 'AI 어시스턴트'], sub: '파파고·DeepL', mock: '번역 API 사용료' },
    miri:   { n: '미리캔버스', area: 'content', mono: 'Mi', bg: '#7B61FF', fg: '#fff', what: '부스 배너·초청장 템플릿 바로 만들기', scope: ['새 디자인 만들기'], at: ['부스 App', '바이어 초청 메일'], mock: '파트너 API 심사' },
    canva:  { n: 'Canva', area: 'content', mono: 'C', bg: '#00C4CC', fg: '#fff', what: '해외용 홍보물·SNS 이미지', scope: ['새 디자인 만들기'], at: ['부스 App'], mock: '앱 공개 심사' },
    figma:  { n: 'Figma', area: 'content', mono: 'F', bg: '#1E1E1E', fg: '#fff', what: '부스 디자인 시안 공유·검토', scope: ['시안 파일 이름·수정 시각·댓글 수 읽기'], at: ['제출·신청 관리', '부스 배정 맵'], sub: '읽기 전용' }
  };
  var AREAS = [
    ['docs', '일정·문서', '마감과 서류가 내 도구에 저절로 쌓이게'],
    ['msg', '알림·소통', '메일·메신저·알림톡으로 사람에게 닿게'],
    ['deal', '계약·결제', '서명과 결제를 화면 안에서 끝내게'],
    ['check', '확인·현장', '진짜 회사인지, 어떻게 오는지'],
    ['content', '콘텐츠·디자인', '번역과 홍보물을 바로']
  ];
  var DEFAULT_ON = { gcal: 1, gmail: 1, gdrive: 1, gdocs: 1, gsheets: 1, gslides: 1, gmeet: 1, notion: 1, maps: 1 };   /* 사용자가 처음 고른 4개는 연결된 상태로 시작 */
  function load() { try { var v = JSON.parse(localStorage.getItem(KEY) || 'null'); if (v && typeof v === 'object') return v; } catch (e) {} return Object.assign({}, DEFAULT_ON); }
  var ON = load();
  function save() { try { localStorage.setItem(KEY, JSON.stringify(ON)); } catch (e) {} }
  /* 2026-11-23 이 브라우저가 실제 구글 연결을 한 적이 있는지 기억 → 서버가 다시 켜져 연결이 풀리면 알려 준다 */
  var WAS = 'expo-desk-integ-was-live';
  function was(v) { try { if (v === undefined) return localStorage.getItem(WAS) === '1'; if (v) localStorage.setItem(WAS, '1'); else localStorage.removeItem(WAS); } catch (e) {} return false; }
  function lost() { return !!(LIVE && LIVE.google.configured && !LIVE.google.connected && was()); }

  /* ---------- 2026-11-19 실제 연결(시연용 테스트 모드) ----------
     서버(/api/integ/*)에 구글·노션 키가 있으면, 구글 캘린더·Gmail·드라이브·노션은 데모 대신 실제로 연결·실행한다.
     토큰은 서버에만 있고 화면은 쿠키로만 구분된다. 서버가 없거나 키가 없으면 지금까지처럼 데모로 동작한다. */
  var LIVE = null, GAPPS = { gcal: 1, gmail: 1, gdrive: 1, gdocs: 1, gsheets: 1, gslides: 1, gmeet: 1 };
  var GNEED = { gdocs: 'gdrive', gsheets: 'gdrive', gslides: 'gdrive', gmeet: 'gcal' };   /* 2026-11-25 새 구글 도구는 이미 받은 권한(드라이브·캘린더)으로 동작 */
  var LINKAPPS = { maps: 1 };   /* 키·서버 없이 지도 앱 주소만 여는 실제 연결 */
  /* 2026-11-23 Slack(웹훅)·사업자등록 조회(국세청 API)도 노션처럼 서버 키 하나로 실제 실행 */
  var KAPPS = { notion: 'Notion API', slack: 'Slack 웹훅', biz: '국세청 API', teams: 'Teams 웹훅', figma: 'Figma API' };
  var LIVE_ACTS = { 'gcal:sync': 1, 'gmail:send': 1, 'gdrive:docs': 1, 'notion:tasks': 1, 'slack:share': 1, 'slack:review': 1, 'biz:check': 1, 'gdocs:new': 1, 'gsheets:new': 1, 'gslides:new': 1, 'gmeet:call': 1, 'teams:share': 1, 'figma:design': 1 };
  function srvOf(k) { var A = ACT[k]; return (A && A.srv) || k; }   /* 화면 버튼 → 서버 작업 이름(여러 버튼이 같은 서버 작업을 쓴다) */
  function liveAvail(app) { return !!(LINKAPPS[app] || (LIVE && (GAPPS[app] ? LIVE.google.configured : KAPPS[app] && LIVE[app] && LIVE[app].configured))); }
  function isLive(app) { return !!(LINKAPPS[app] || (LIVE && (GAPPS[app] ? LIVE.google.connected && LIVE.google.apps.indexOf(GNEED[app] || app) >= 0 : KAPPS[app] && LIVE[app] && LIVE[app].connected))); }
  function liveLoad(then) {
    if (!/^https?:$/.test(location.protocol) || !window.fetch) return;
    fetch('/api/integ/status', { credentials: 'same-origin' }).then(function (r) { return r.ok ? r.json() : null; }).then(function (st) {
      if (!st || !st.google) return;
      LIVE = st; Object.keys(GAPPS).concat(Object.keys(KAPPS)).forEach(function (a) { if (isLive(a)) ON[a] = 1; });
      if (st.google.connected) was(1);
      refreshStrips(); rerender(); if (then) then();
    }).catch(function () {});
  }

  /* ---------- 화면별로 붙는 동작 ---------- */
  var ACT = {
    'gcal:sync': { app: 'gcal', t: '남은 마감을 캘린더에', go: '남은 마감 넣기 (최대 10건)' },
    'gcal:venue': { app: 'gcal', srv: 'gcal:sync', t: '전시장 일정을 캘린더에', go: '일정 넣기' },
    'gcal:notice': { app: 'gcal', srv: 'gcal:sync', t: '공지 속 마감을 캘린더에', go: '일정 넣기' },
    'gmeet:buyer': { app: 'gmeet', srv: 'gmeet:call', t: '바이어 화상 상담 잡기', go: 'Meet 링크 만들기' },
    'gmeet:partner': { app: 'gmeet', srv: 'gmeet:call', t: '협력업체 화상 회의 잡기', go: 'Meet 링크 만들기' },
    'gdocs:check': { app: 'gdocs', srv: 'gdocs:new', t: '제출 서류 점검표를 문서로', go: '문서 만들기' },
    'gdocs:apply': { app: 'gdocs', srv: 'gdocs:new', t: '참가 신청 준비물을 문서로', go: '문서 만들기' },
    'gdocs:answer': { app: 'gdocs', srv: 'gdocs:new', t: 'AI 답변을 문서로 저장', go: '문서 만들기' },
    'gdocs:review': { app: 'gdocs', srv: 'gdocs:new', t: '검토 결과 보고서 만들기', go: '문서 만들기' },
    'gdocs:notice': { app: 'gdocs', srv: 'gdocs:new', t: '공지 안내문을 문서로', go: '문서 만들기' },
    'gdocs:diff': { app: 'gdocs', srv: 'gdocs:new', t: '문서 차이 점검 결과를 문서로', go: '문서 만들기' },
    'gsheets:tasks': { app: 'gsheets', srv: 'gsheets:new', t: '할 일 목록을 표로', go: '시트 만들기' },
    'gsheets:exh': { app: 'gsheets', srv: 'gsheets:new', t: '참가사 현황을 표로', go: '시트 만들기' },
    'gsheets:appr': { app: 'gsheets', srv: 'gsheets:new', t: '승인 요청 내역을 표로', go: '시트 만들기' },
    'gsheets:venue': { app: 'gsheets', srv: 'gsheets:new', t: '홀별 행사 일정을 표로', go: '시트 만들기' },
    'gslides:org': { app: 'gslides', srv: 'gslides:new', t: '주간 브리핑 장표 만들기', go: '발표 자료 만들기' },
    'gslides:op': { app: 'gslides', srv: 'gslides:new', t: '현장 브리핑 장표 만들기', go: '발표 자료 만들기' },
    'notion:tasks': { app: 'notion', t: '체크리스트를 Notion으로', go: '페이지 만들기' },
    'notion:answer': { app: 'notion', srv: 'notion:tasks', t: 'AI 답변을 Notion에 저장', go: '페이지 만들기' },
    'notion:inbox': { app: 'notion', srv: 'notion:tasks', t: '문의 정리를 Notion으로', go: '페이지 만들기' },
    'kakao:due': { app: 'kakao', t: '마감 알림톡 보내기', go: '담당자 3명에게 보내기' },
    'kakao:booth': { app: 'kakao', t: '반입 시간 알림톡', go: '보내기' },
    'kakao:approve': { app: 'kakao', t: '승인 결과 알림톡', go: '보내기' },
    'gmail:send': { app: 'gmail', t: 'Gmail 초안 만들기', go: '내 Gmail에 초안 만들기' },
    'trans:mail': { app: 'trans', t: '영문으로 번역', go: '번역하기' },
    'trans:answer': { app: 'trans', t: '답변 영문 번역', go: '번역하기' },
    'miri:invite': { app: 'miri', t: '초청장 디자인 만들기', go: '템플릿 열기' },
    'gdrive:docs': { app: 'gdrive', t: '서류를 드라이브에 보관', go: '폴더에 저장' },
    'gdrive:map': { app: 'gdrive', srv: 'gdrive:docs', t: '홀 도면을 드라이브에', go: '저장' },
    'esign:contract': { app: 'esign', t: '참가 서약서 서명 요청', go: '서명 요청 보내기' },
    'pay:fee': { app: 'pay', t: '부대시설 비용 결제 링크', go: '결제 링크 만들기' },
    'figma:design': { app: 'figma', t: '부스 시안 Figma로 검토', go: '검토 링크 만들기' },
    'slack:share': { app: 'slack', t: '팀 채널에 오늘 할 일 공유', go: '팀 채널에 올리기' },
    'slack:review': { app: 'slack', t: '검토 결과 채널 공유', go: '팀 채널에 올리기' },
    'slack:notice': { app: 'slack', srv: 'slack:share', t: '새 공지를 팀 채널에', go: '팀 채널에 올리기' },
    'slack:appr': { app: 'slack', srv: 'slack:review', t: '승인 대기 건을 채널에', go: '팀 채널에 올리기' },
    'teams:share': { app: 'teams', t: 'Teams 채널에 공유', go: '올리기' },
    'biz:check': { app: 'biz', t: '참가사 사업자 상태 확인', go: '일괄 조회' },
    'esign:bulk': { app: 'esign', t: '참가 계약서 일괄 서명 요청', go: '서명 요청 보내기' },
    'pay:bulk': { app: 'pay', t: '미납 참가비 결제 링크', go: '링크 보내기' },
    'maps:route': { app: 'maps', t: '역에서 홀 입구까지', go: '길안내 열기' },
    'canva:sns': { app: 'canva', t: '해외 홍보 이미지 만들기', go: '템플릿 열기' },
    'miri:banner': { app: 'miri', t: '부스 배너 만들기', go: '템플릿 열기' }
  };
  /* 2026-11-25 역할별 재배치. 원칙: 그 화면에서 하는 일의 '다음 한 걸음'이 되는 도구만, 실제 연결을 앞에, 목업을 뒤에.
     참가사(준비 담당자) = 내 일정·서류·팀 공유 / 주최사(사무국) = 참가사 전체 현황·검토·공지 / 운영사(전시장) = 승인·홀 일정·현장 */
  var STRIP = {
    /* 참가사 */
    home: ['gcal:sync', 'slack:share', 'gsheets:tasks', 'kakao:due'],
    notices: ['gcal:notice', 'slack:notice'],
    apply: ['gdocs:apply', 'biz:check', 'gdrive:docs', 'esign:contract'],
    schedule: ['gcal:sync', 'gsheets:tasks', 'notion:tasks', 'slack:share', 'kakao:due'],
    submissions: ['gdrive:docs', 'gdocs:check', 'figma:design', 'esign:contract', 'pay:fee'],
    company: ['biz:check'],
    library: ['gdrive:docs', 'notion:tasks'],
    halls: ['maps:route', 'gdrive:map'],
    booth: ['maps:route', 'kakao:booth', 'miri:banner', 'canva:sns'],
    'ex-mail': ['gmail:send', 'gmeet:buyer', 'trans:mail', 'miri:invite'],
    /* 주최사 */
    'org-home': ['gslides:org', 'gsheets:exh', 'slack:share', 'teams:share'],
    'org-exhibitors': ['gsheets:exh', 'biz:check', 'esign:bulk', 'pay:bulk'],
    'org-review': ['gdocs:review', 'slack:review', 'gdrive:docs'],
    'org-inbox': ['notion:inbox', 'gdocs:answer', 'kakao:approve'],
    'org-map': ['gdrive:map', 'figma:design', 'maps:route'],
    'org-diff': ['gdocs:diff', 'slack:review'],
    'org-notices': ['slack:notice', 'gdocs:notice', 'kakao:due'],
    'org-mail': ['gmail:send', 'gmeet:buyer', 'trans:mail'],
    /* 운영사 */
    'op-home': ['gslides:op', 'slack:share', 'teams:share'],
    'op-approvals': ['gsheets:appr', 'slack:appr', 'teams:share', 'kakao:approve', 'esign:bulk'],
    'op-schedule': ['gcal:venue', 'gsheets:venue', 'maps:route'],
    'op-map': ['maps:route', 'gdrive:map'],
    'op-diff': ['gdocs:diff', 'slack:review'],
    'op-log': ['gsheets:appr', 'gdocs:review'],
    'op-mail': ['gmail:send', 'gmeet:partner', 'trans:mail']
  };

  function tile(id, sz) { var a = APPS[id]; return '<span class="ig-tile" style="background:' + a.bg + ';color:' + a.fg + (sz ? ';width:' + sz + 'px;height:' + sz + 'px;font-size:' + Math.round(sz * .38) + 'px' : '') + '" aria-hidden="true">' + esc(a.mono) + '</span>'; }

  /* ---------- 업무 화면에 붙는 띠 ---------- */
  function strip(route) {
    var L = STRIP[route]; if (!L) return '';
    return '<div class="ig-strip" data-ig-strip="' + route + '"><span class="ig-strip-l">연결된 앱</span>'
      + L.map(function (k) { var a = ACT[k], on = ON[a.app]; var mk = APPS[a.app].mock, lv = isLive(a.app); return '<button class="ig-chip' + (on || lv ? ' on' : '') + (mk ? ' mock' : '') + (lv ? ' real' : '') + '" data-ig-act="' + k + '" title="' + (mk ? '목업 · 실서비스 때 연결' : lv ? '실제 연결됨' : '') + '">' + tile(a.app, 20) + '<span>' + esc(a.t) + '</span>' + (mk ? '<em>목업</em>' : lv ? '' : on ? '' : '<em>연결</em>') + '</button>'; }).join('')
      + '<a class="ig-more" href="#apps">연동 센터 ›</a></div>';
  }
  var DASH = { home: 1, 'org-home': 1, 'op-home': 1 };
  function inject() {
    var main = document.getElementById('main'); if (!main) return;
    var r = main.dataset.route; if (!r || !STRIP[r]) return;
    var c = document.getElementById('content') || main; if (c.querySelector('.ig-strip')) return;
    /* 2026-11-23 팀 피드백: 대시보드(참가사·주최사·운영사)는 연동이 잘 보이게 '연결된 앱' 띠를 맨 위(D-day 카드 위)에 둔다.
       같은 날 추가 요청: 띠가 있는 모든 화면에서 맨 위(화면 제목·데모 안내보다 위)로 올린다. */
    if (!DASH[r] && !c.querySelector('.page-h')) return;      // 화면 제목이 없는 화면(Library 등 끼워 넣은 화면)에는 전처럼 붙이지 않는다
    var top = c.querySelector('.ig-top-slot') || c.firstElementChild;
    if (top) top.insertAdjacentHTML('beforebegin', strip(r)); else c.insertAdjacentHTML('afterbegin', strip(r));
  }
  var q = false;
  new MutationObserver(function () { if (q) return; q = true; requestAnimationFrame(function () { q = false; inject(); }); })
    .observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ['data-route'] });

  /* ---------- 연동 센터 화면 ---------- */
  function logOf(app) { var L = window.MCP_LOG; if (!L) return null; return Object.keys(L.acts).filter(function (k) { return L.acts[k].app === app; })[0] || null; }
  function view(role) {
    var ids = Object.keys(APPS), n = ids.filter(function (k) { return ON[k]; }).length;
    var real = !!LIVE, nLive = ids.filter(isLive).length, nCan = ids.filter(function (k) { return !APPS[k].mock; }).length, nMock = ids.length - nCan;
    var h = '<div class="page-h"><div><h1>연동 센터</h1><p>EXPO DESK에 붙는 외부 도구예요. ' + (real ? '<b>실제 연결</b>은 버튼을 누르면 진짜 계정·채널에서 실행돼요. 유료이거나 플랫폼 심사가 필요한 도구는 <b>목업</b>으로 두어, 실서비스 때 붙는 모습만 보여 줘요.' : '지금은 서버 없이 보는 화면이라 실제 계정에 연결하지 않고, 붙었을 때의 모습만 보여 줘요.') + '</p></div>'
      + '<div class="ig-sum">' + (real ? '<b>' + nLive + '</b><span>/ ' + nCan + ' 실제 연결 · 목업 ' + nMock + '</span>' : '<b>' + n + '</b><span>/ ' + ids.length + ' 연결됨 · 데모</span>') + '</div></div>';
    if (lost()) h += '<div class="ig-mcp card ig-lost"><div><b>구글 연결이 풀렸어요</b><span>서버가 잠들었다 깨거나 새로 배포되면 연결이 풀려요. 다시 로그인하면 바로 이어서 쓸 수 있어요.</span></div><div class="row"><button class="btn sm primary" data-ig-real="google">구글 다시 연결</button></div></div>';
    if (window.MCP_LOG) h += '<div class="ig-mcp card"><div><b><span class="ig-live-dot"></span>MCP 실제 실행 검증</b><span>구글 캘린더 · Gmail · 드라이브 · 노션은 Claude가 MCP 커넥터로 시연자 개인 계정에서 실제로 실행해 봤어요 (' + esc(window.MCP_LOG.at) + '). 각 카드의 \'MCP 실행 기록\'으로 호출 과정을 다시 볼 수 있어요.</span></div>'
      + '<div class="row">' + Object.keys(window.MCP_LOG.acts).map(function (k) { return '<button class="btn sm" data-ig-log="' + k + '">' + tile(window.MCP_LOG.acts[k].app, 18) + esc(APPS[window.MCP_LOG.acts[k].app].n) + '</button>'; }).join('') + '</div></div>';
    h += '<div class="ig-flow card"><div class="ig-flow-s"><i>1</i><div><b>앱 고르기</b><span>필요한 도구만 켜요</span></div></div><span class="ig-flow-a">›</span><div class="ig-flow-s"><i>2</i><div><b>권한 확인</b><span>EXPO DESK가 할 수 있는 일만 요청</span></div></div><span class="ig-flow-a">›</span><div class="ig-flow-s"><i>3</i><div><b>업무 화면에서 바로</b><span>각 화면 위 \'연결된 앱\' 띠</span></div></div></div>';
    AREAS.forEach(function (ar) {
      var list = ids.filter(function (k) { return APPS[k].area === ar[0]; });
      h += '<section class="ig-area"><div class="ig-area-h"><h2>' + ar[1] + '</h2><span>' + ar[2] + '</span></div><div class="ig-grid">'
        + list.map(function (k) {
          var a = APPS[k], on = !!ON[k];
          return '<article class="ig-card' + (on || isLive(k) ? ' on' : '') + (a.mock ? ' mock' : '') + '"><div class="ig-card-h">' + tile(k, 40) + '<div class="ig-card-t"><b>' + esc(a.n) + '</b>' + (a.sub ? '<small>' + esc(a.sub) + '</small>' : '') + '</div>'
            + '<button class="ig-sw' + ((liveAvail(k) ? isLive(k) : on) ? ' on' : '') + '" role="switch" aria-checked="' + (liveAvail(k) ? isLive(k) : on) + '" aria-label="' + esc(a.n) + ' 연결" data-ig-toggle="' + k + '"><i></i></button></div>'
            + '<p>' + esc(a.what) + '</p><div class="ig-at"><span>붙는 곳</span>' + a.at.map(function (x) { return '<em>' + esc(x) + '</em>'; }).join('') + '</div>'
            + '<div class="ig-card-f">' + (logOf(k) ? '<button class="ig-st live" data-ig-log="' + logOf(k) + '"><span class="ig-live-dot"></span>MCP 기록</button>' : '') + (a.mock ? '<span class="ig-st mock" title="' + esc(a.mock) + '">목업 · ' + esc(a.mock) + '</span>' : isLive(k) ? '<span class="ig-st ok real">● 실제 연결됨</span>' : liveAvail(k) ? '<span class="ig-st real-can">실제 연결 가능</span>' : LIVE ? '<span class="ig-st">서버 키 등록 전</span>' : on ? '<span class="ig-st ok">● 연결됨 (데모)</span>' : '<span class="ig-st">연결 안 됨</span>') + '<button class="btn sm" data-ig-try="' + k + '">미리 보기</button></div></article>';
        }).join('') + '</div></section>';
    });
    h += '<p class="ig-foot">실제 연결은 권한을 그 일에 필요한 최소로만 받아요(구글: 일정 넣기 · Gmail 초안만 · 이 앱이 만든 파일만). 키는 서버 환경 변수에만 두고 화면·기록에 남기지 않아요. 목업으로 둔 도구는 유료 계약이나 플랫폼 심사를 마치면 같은 자리에 실제로 붙어요.</p>';
    return h;
  }

  /* ---------- 미리보기 시트 ---------- */
  var sheet, timer;
  function ensure() {
    if (sheet) return sheet;
    sheet = document.createElement('div'); sheet.className = 'ig-scrim'; sheet.hidden = true;
    sheet.innerHTML = '<div class="ig-sheet" role="dialog" aria-modal="true" aria-labelledby="ig-sheet-t"></div>';
    document.body.appendChild(sheet);
    sheet.addEventListener('click', function (e) { if (e.target === sheet) close(); });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && !sheet.hidden) close(); });
    return sheet;
  }
  function close() { clearTimeout(timer); if (sheet) sheet.hidden = true; }
  function frame(appId, title, body) {
    var a = APPS[appId];
    return '<div class="ig-sh-h">' + tile(appId, 36) + '<div><small>' + esc(a.n) + (a.mock ? ' · 목업' : isLive(appId) ? ' · 실제 연결됨' : liveAvail(appId) ? ' · 실제 연결 전' : ON[appId] ? ' · 연결됨 (데모)' : '') + '</small><b id="ig-sheet-t">' + esc(title) + '</b></div><button class="ig-x" data-ig-close aria-label="닫기">×</button></div>' + body;
  }
  function connectFlow(appId, then) {
    var a = APPS[appId], s = ensure();
    s.firstChild.innerHTML = frame(appId, a.n + ' 연결하기', '<div class="ig-consent"><div class="ig-pair">' + '<span class="ig-tile ig-me">ED</span><span class="ig-dots"><i></i><i></i><i></i></span>' + tile(appId, 44) + '</div>'
      + '<p><b>EXPO DESK</b>가 ' + esc(a.n) + '에서 이 일만 하도록 요청해요.</p><ul>' + a.scope.map(function (x) { return '<li>✓ ' + esc(x) + '</li>'; }).join('') + '</ul>'
      + '<p class="ig-demo">' + (a.mock ? '목업이에요(' + esc(a.mock) + '). 실제 로그인 창은 열리지 않고, 실서비스에서 붙었을 때의 모습만 보여 줘요.' : '데모예요. 실제 로그인 창은 열리지 않고 연결된 것처럼만 보여 줘요.') + '</p>'
      + '<div class="ig-sh-f"><button class="btn" data-ig-close>취소</button><button class="btn primary" data-ig-allow="' + appId + '">허용하고 연결</button></div></div>');
    s.hidden = false; s._then = then;
  }
  function run(actKey) {
    var A = ACT[actKey]; if (!A) return;
    if (LINKAPPS[A.app]) { mapsSheet(); return; }
    if (LIVE_ACTS[srvOf(actKey)] && liveAvail(A.app)) { if (!isLive(A.app)) realConnect(A.app); else if (actKey === 'biz:check') bizForm(); else liveRun(actKey); return; }
    if (!ON[A.app]) { connectFlow(A.app, function () { run(actKey); }); return; }
    var s = ensure(), P = PREV[actKey] || autoPrev(actKey) || PREV._;
    var steps = ['연결 확인', P.mid || '내용 만들기', P.end || '보내기'];
    s.firstChild.innerHTML = frame(A.app, A.t, '<ol class="ig-steps">' + steps.map(function (x, i) { return '<li data-i="' + i + '"><i></i>' + esc(x) + '</li>'; }).join('') + '</ol><div class="ig-prev" hidden>' + P.html() + '</div>'
      + '<div class="ig-sh-f"><span class="ig-demo">' + (APPS[A.app].mock ? '목업 · 실제로 보내지 않아요 · 실서비스 때 연결(' + esc(APPS[A.app].mock) + ')' : '데모: 실제로 보내거나 저장하지 않았어요') + '</span>' + (LOG(actKey) ? '<button class="btn" data-ig-log="' + actKey + '">' + '<span class="ig-live-dot"></span>실제 실행 기록 (MCP)</button>' : '') + '<button class="btn primary" data-ig-close>확인</button></div>');
    s.hidden = false;
    clearTimeout(timer);
    var lis = s.querySelectorAll('.ig-steps li'), k = 0, box = s.firstChild.innerHTML;
    (function nx() { if (!document.body.contains(lis[0])) return; if (k > 0) lis[k - 1].className = 'done'; if (k < lis.length) { lis[k].className = 'on'; k++; timer = setTimeout(nx, 420); } else { var pv = s.querySelector('.ig-prev'); pv.hidden = false; pv.classList.add('in'); } })();
  }
  /* 2026-11-19 MCP 실제 실행 기록 재생 (data/mcp-log.js). 데모 미리보기와 달리, 같은 작업을 Claude가 MCP 커넥터로 시연자 개인 계정에서 실제로 실행한 호출 기록을 순서대로 다시 보여 준다 */
  function LOG(k) { var L = window.MCP_LOG; return L && L.acts && L.acts[k]; }
  function jsonLine(o) { return Object.keys(o).map(function (k) { return '<span class="k">' + esc(k) + '</span>: <span class="v">' + esc(typeof o[k] === 'string' ? '"' + o[k] + '"' : String(o[k])) + '</span>'; }).join(', '); }
  function replay(actKey) {
    var R = LOG(actKey), M = window.MCP_LOG, A = APPS[R.app], s = ensure();
    s.firstChild.innerHTML = frame(R.app, '실제 실행 기록 · ' + ACT[actKey].t,
      '<div class="ig-log-meta"><span class="ig-live"><span class="ig-live-dot"></span>실제 실행</span><span>' + esc(M.who) + '</span><span>' + esc(M.by) + '</span><span class="tnum">' + esc(M.at) + '</span></div>'
      + '<div class="ig-flow-line"><span class="ig-node">EXPO DESK</span><i></i><span class="ig-node acc">Claude</span><i></i><span class="ig-node">' + esc(R.server) + '</span><i></i>' + tile(R.app, 22) + '</div>'
      + '<ol class="ig-log">' + R.calls.map(function (c, i) { return '<li data-i="' + i + '"><div class="ig-log-h"><i></i><code>' + esc(R.server.replace(/ MCP$/, '')) + ' · ' + esc(c.tool) + '</code><span class="ms tnum">' + c.ms + 'ms</span></div><div class="ig-log-in">' + jsonLine(c.in) + '</div><div class="ig-log-out">→ ' + esc(c.out) + '</div></li>'; }).join('') + '</ol>'
      + '<div class="ig-log-res" hidden><b>✓ ' + esc(R.result) + '</b><div class="row">' + R.links.map(function (l) { return '<a class="btn sm" href="' + esc(l.u) + '" target="_blank" rel="noopener">' + esc(l.t) + ' ↗</a>'; }).join('') + '</div><small>링크는 시연자 계정에서만 열려요. 다른 사람에게는 권한 없음으로 보여요.</small></div>'
      + '<div class="ig-sh-f"><span class="ig-demo">기록 재생 · 화면에서 다시 실행하지는 않아요</span><button class="btn" data-ig-log="' + actKey + '">다시 재생</button><button class="btn primary" data-ig-close>확인</button></div>');
    s.hidden = false; clearTimeout(timer);
    var lis = s.querySelectorAll('.ig-log li'), k = 0;
    (function nx() {
      if (!lis.length || !document.body.contains(lis[0])) return;
      if (k > 0) lis[k - 1].className = 'done';
      if (k < lis.length) { lis[k].className = 'on'; var d = Math.min(1400, 380 + R.calls[k].ms * 0.6); k++; timer = setTimeout(nx, d); }
      else { var r = s.querySelector('.ig-log-res'); r.hidden = false; r.classList.add('in'); }
    })();
  }
  function realConnect(appId) {
    var a = APPS[appId], s = ensure(), g = !!GAPPS[appId];
    s.firstChild.innerHTML = frame(appId, a.n + ' 실제로 연결하기', '<div class="ig-consent"><div class="ig-pair"><span class="ig-tile ig-me">ED</span><span class="ig-dots"><i></i><i></i><i></i></span>' + tile(appId, 44) + '</div>'
      + (g ? '<p>구글 로그인 창으로 이동해요. 로그인하면 <b>EXPO DESK</b>가 아래 일만 할 수 있어요.</p><ul><li>✓ 캘린더에 일정 넣기 (Meet 링크 포함)</li><li>✓ Gmail 임시보관함에 초안 만들기 (보내지 않아요)</li><li>✓ 이 앱이 만든 드라이브 파일·폴더만 다루기 (문서·스프레드시트·프레젠테이션 포함)</li></ul>'
        + '<p class="ig-demo">' + (LIVE && LIVE.mode === 'keep' ? '한 번 연결하면 이 브라우저에서 계속 유지돼요(서버가 다시 켜져도 그대로, 쓸 때마다 180일 연장). 끊으려면 카드의 스위치를 끄세요. ' : '') + '"Google에서 확인하지 않은 앱" 화면이 나오면 \'고급 → 계속\'을 누르세요.</p><div class="ig-sh-f"><button class="btn" data-ig-close>취소</button><button class="btn primary" data-ig-real="google">구글 로그인으로 연결</button></div>'
        : appId !== 'notion' ? '<p>' + esc(a.n) + '은(는) 서버에 등록된 팀 키로 실행돼요. 지금은 서버에서 꺼져 있어서 \'미리 보기\'나 \'MCP 실행 기록\'으로 보여 드려요.</p><div class="ig-sh-f"><button class="btn primary" data-ig-close>확인</button></div>'
        : (LIVE && LIVE.notion && LIVE.notion.oauth
          ? '<p>노션 로그인 창으로 이동해요. 로그인한 뒤 <b>EXPO DESK가 쓸 페이지를 하나 골라 주세요.</b> EXPO DESK는 아래 일만 할 수 있어요.</p><ul><li>✓ 내가 고른 페이지 아래에 새 페이지 만들기 (체크리스트·정리 메모)</li><li>✓ 고르지 않은 페이지는 보지도 고치지도 못해요</li></ul>'
            + '<p class="ig-demo">한 번 연결하면 이 브라우저에서 계속 유지돼요(서버가 다시 켜져도 그대로). 끊으려면 카드의 스위치를 끄세요.</p><div class="ig-sh-f"><button class="btn" data-ig-close>취소</button><button class="btn primary" data-ig-real="notion">노션 로그인으로 연결</button></div>'
          : LIVE && LIVE.notion && LIVE.notion.needs_switch
          ? '<p>노션은 서버에 등록된 팀 통합 키 하나로 연결돼요. 아무나 팀 노션에 쓰지 못하도록, <b>시연할 때만 서버에서 켜 두는 스위치</b>(NOTION_OPEN)가 켜져 있을 때만 실행돼요. 지금은 꺼져 있어서 \'MCP 실행 기록\'으로 보여 드려요.</p><div class="ig-sh-f"><button class="btn" data-ig-close>닫기</button>' + (LOG('notion:tasks') ? '<button class="btn primary" data-ig-log="notion:tasks"><span class="ig-live-dot"></span>MCP 실행 기록 보기</button>' : '') + '</div>'
          : '<p>노션은 서버에 등록된 팀 통합 키로 연결돼요. 서버 키를 확인해 주세요.</p><div class="ig-sh-f"><button class="btn primary" data-ig-close>확인</button></div>')) + '</div>');
    s.hidden = false;
  }
  function payload(actKey) {
    var T = tasks(10);
    if (actKey === 'gcal:sync') return { events: T.map(function (t) { return { title: t.title, date: t.due, note: 'EXPO DESK 세부 일정표 · 담당 ' + (t.owner || '-') }; }) };
    if (actKey === 'gmail:send') return { subject: '소싱인마켓 2026 부스 초청 안내', body: '안녕하세요.\n\n11월 25일부터 27일까지 코엑스 Hall C에서 열리는 소싱인마켓 2026에 참가합니다. 저희 부스에서 제품 시연을 준비했습니다.\n방문 가능한 날짜와 시간을 알려 주시면 상담 시간을 맞춰 두겠습니다.\n\n감사합니다.\n\n(EXPO DESK 바이어 초청 메일에서 만든 초안)' };
    if (actKey === 'gdrive:docs') return { name: '제출 서류 보관함 ' + (D().today || '') };
    if (actKey === 'slack:share') return { title: '오늘 할 일 ' + md(D().today || ''), lines: tasks(5).map(function (t) { return md(t.due) + ' 마감 · ' + t.title + (t.owner ? ' (' + t.owner + ')' : ''); }) };
    if (actKey === 'slack:review') { var L = (D().exhibitorsList || []).filter(function (e) { return e.docs; }); return { title: '참가사 서류 1차 검토 ' + md(D().today || ''), lines: ['검토 대상 ' + L.length + '곳 · 서류 모두 낸 곳 ' + L.filter(function (e) { return e.docs[0] >= e.docs[1]; }).length + '곳'].concat(L.filter(function (e) { return e.docs[0] < e.docs[1]; }).slice(0, 6).map(function (e) { return e.co + ' · 서류 ' + e.docs[0] + '/' + e.docs[1] + (e.rej ? ' · 반려 ' + e.rej + '건' : '') + (e.late ? ' · 마감 지남' : ''); })) }; }
    var E = D().exhibitorsList || [], today = D().today || '';
    function docsOf(e) { return e.docs ? e.docs[0] + '/' + e.docs[1] : '-'; }
    function reqs(n) { return (D().requests || []).slice(0, n || 30); }
    var STG = { rejected: '반려', op: '운영사 확인 중', org: '주최사 검토 중', done: '승인', approved: '승인' };
    if (actKey === 'gcal:venue') { var ev = []; (D().venueSchedule || []).forEach(function (h) { (h.items || []).forEach(function (it) { if (it.s >= today) ev.push({ title: h.hall + ' · ' + it.n + ' 개막', date: it.s, note: 'EXPO DESK 전시장 일정 · ' + md(it.s) + '–' + md(it.e) }); }); }); return { events: ev.sort(function (a, b) { return a.date < b.date ? -1 : 1; }).slice(0, 10) }; }
    if (actKey === 'gcal:notice') return { events: T.slice(0, 5).map(function (t) { return { title: '[공지 마감] ' + t.title, date: t.due, note: 'EXPO DESK 공지사항에서 보냄' }; }) };
    if (actKey === 'gmeet:buyer' || actKey === 'gmeet:partner') return { title: actKey === 'gmeet:buyer' ? '바이어 화상 상담 (소싱인마켓 2026)' : '협력업체 화상 회의', date: today, time: '15:00', note: 'EXPO DESK에서 만든 화상 상담 일정이에요. 참석자에게는 Meet 링크를 직접 전달해 주세요.' };
    if (actKey === 'gdrive:map') return { name: '홀 도면 보관함 ' + today };
    if (actKey === 'gsheets:tasks') return { title: '우리 회사 할 일 ' + today, rows: [['마감', '분류', '할 일', '담당', '근거']].concat((D().tasks || []).slice().sort(function (a, b) { return a.due < b.due ? -1 : 1; }).map(function (t) { return [t.due, t.cat || '', t.title, t.owner || '', (t.src && t.src.label) || '']; })) };
    if (actKey === 'gsheets:exh') return { title: '참가사 현황 ' + today, rows: [['참가사', '부스', '면적(㎡)', '담당자', '서류', '문의', '비고']].concat(E.map(function (e) { return [e.co, e.booth || '', String(e.size || ''), e.mgr || '', docsOf(e), String(e.inq || 0), (e.rej ? '반려 ' + e.rej + '건 ' : '') + (e.late ? '마감 지남' : '')]; })) };
    if (actKey === 'gsheets:appr') return { title: '승인 요청 내역 ' + today, rows: [['참가사', '부스', '종류', '제목', '낸 날', '마감', '상태']].concat(reqs().map(function (r) { return [r.co || '', r.booth || '', r.type || '', r.title || '', r.at || '', r.due || '', STG[r.stage] || r.stage || '']; })) };
    if (actKey === 'gsheets:venue') { var vr = [['홀', '행사', '시작', '끝', '설치(일)']]; (D().venueSchedule || []).forEach(function (h) { (h.items || []).forEach(function (it) { vr.push([h.hall, it.n, it.s, it.e, String(it.setup || '')]); }); }); return { title: '홀별 행사 일정 ' + today, rows: vr }; }
    if (actKey === 'gdocs:check' || actKey === 'gdocs:apply') return { title: (actKey === 'gdocs:check' ? '제출 서류 점검표 ' : '참가 신청 준비물 ') + today, intro: 'EXPO DESK 제출·신청 관리 기준으로 정리했어요. 근거 문서는 표의 마지막 칸을 보세요.', rows: [['마감', '할 일', '담당', '근거']].concat(tasks(15).map(function (t) { return [t.due, t.title, t.owner || '', (t.src && t.src.label) || '']; })) };
    if (actKey === 'gdocs:review' || actKey === 'gdocs:diff') { var L2 = E.filter(function (e) { return e.docs; }); return { title: (actKey === 'gdocs:review' ? '참가사 서류 1차 검토 결과 ' : '문서 차이 점검 결과 ') + today, intro: '검토 대상 ' + L2.length + '곳 · 서류를 모두 낸 곳 ' + L2.filter(function (e) { return e.docs[0] >= e.docs[1]; }).length + '곳', lines: reqs(8).map(function (r) { return (r.co || '') + ' · ' + (r.title || '') + ' · ' + (STG[r.stage] || r.stage || '') + (r.reason ? ' · ' + r.reason : ''); }), rows: [['참가사', '부스', '서류', '비고']].concat(L2.map(function (e) { return [e.co, e.booth || '', docsOf(e), (e.rej ? '반려 ' + e.rej + '건 ' : '') + (e.late ? '마감 지남' : '')]; })) }; }
    if (actKey === 'gdocs:answer') return { title: '문의 답변 정리 ' + today, intro: 'EXPO DESK AI 어시스턴트·문의 관리의 답변 초안이에요. 보내기 전에 근거 문서를 확인해 주세요.', lines: (D().inquiries || []).slice(0, 8).map(function (q) { return (q.co ? q.co + ' · ' : '') + (q.draft || q.q || ''); }) };
    if (actKey === 'gdocs:notice') return { title: '참가사 공지 안내문 ' + today, intro: '주최사 공지 쓰기 화면에서 만든 안내문 초안이에요.', lines: (D().notices || []).slice(0, 10).map(function (n) { return (n.date ? md(n.date) + ' · ' : '') + (n.title || n.t || ''); }).concat(tasks(5).map(function (t) { return '마감 ' + md(t.due) + ' · ' + t.title; })) };
    if (actKey === 'gslides:org' || actKey === 'gslides:op') { var org = actKey === 'gslides:org', L3 = E.filter(function (e) { return e.docs; }), R = reqs(); return { title: (org ? '주최사 주간 브리핑 ' : '전시장 현장 브리핑 ') + today, slides: [
      { title: (org ? '소싱인마켓 2026 주간 브리핑' : '전시장 현장 브리핑') + ' · ' + md(today), lines: ['EXPO DESK에서 만든 초안', '기준일 ' + today] },
      { title: '참가사 서류 현황', lines: ['검토 대상 ' + L3.length + '곳', '모두 낸 곳 ' + L3.filter(function (e) { return e.docs[0] >= e.docs[1]; }).length + '곳', '마감 지난 곳 ' + L3.filter(function (e) { return e.late; }).length + '곳', '반려 ' + L3.reduce(function (a, e) { return a + (e.rej || 0); }, 0) + '건'] },
      { title: '승인 요청', lines: R.slice(0, 5).map(function (r) { return (r.co || '') + ' · ' + (r.title || '') + ' · ' + (STG[r.stage] || r.stage || ''); }) },
      { title: '이번 주 마감', lines: tasks(5).map(function (t) { return md(t.due) + ' · ' + t.title; }) }] }; }
    if (actKey === 'slack:notice') return { title: '새 공지 ' + md(today), lines: (D().notices || []).slice(0, 4).map(function (n) { return n.title || n.t || ''; }).filter(Boolean).concat(tasks(3).map(function (t) { return '마감 ' + md(t.due) + ' · ' + t.title; })) };
    if (actKey === 'slack:appr') return { title: '승인 대기 ' + md(today), lines: reqs().filter(function (r) { return r.stage === 'op' || r.stage === 'org'; }).slice(0, 8).map(function (r) { return (r.co || '') + ' · ' + (r.title || '') + ' · 마감 ' + md(r.due); }) };
    if (actKey === 'teams:share') return { title: '오늘 할 일 ' + md(today), lines: tasks(5).map(function (t) { return md(t.due) + ' 마감 · ' + t.title + (t.owner ? ' (' + t.owner + ')' : ''); }) };
    if (actKey === 'notion:answer') return { title: 'AI 답변 정리 ' + today, intro: 'EXPO DESK AI 어시스턴트의 답변을 옮겼어요. 근거 문서를 함께 확인해 주세요.', todos: [], notes: (D().inquiries || []).slice(0, 8).map(function (q) { return (q.co ? q.co + ' · ' : '') + (q.draft || q.q || ''); }) };
    if (actKey === 'notion:inbox') return { title: '참가사 문의 정리 ' + today, intro: 'EXPO DESK 문의 관리에서 보낸 정리예요.', todos: [], notes: (D().inquiries || []).slice(0, 12).map(function (q) { return (q.co ? q.co + ' · ' : '') + (q.draft || q.q || ''); }) };
    if (actKey === 'notion:tasks') return { title: '우리 회사 할 일 체크리스트 ' + (D().today || ''), todos: T.map(function (t) { return { text: md(t.due) + ' · ' + t.title + (t.owner ? ' · ' + t.owner : '') }; }), notes: (D().officialRanges || []).map(function (r) { return '공식 일정 · ' + r.title + ' ' + md(r.date) + (r.end ? '–' + md(r.end) : ''); }) };
    return {};
  }
  function bizForm() {
    var s = ensure();
    s.firstChild.innerHTML = frame('biz', '실제 조회 · 사업자 상태 확인', '<div class="ig-consent"><p>사업자번호를 한 줄에 하나씩 넣어 주세요(최대 20건). 국세청 공공데이터 API로 <b>계속·휴업·폐업</b> 상태만 조회하고, 저장하지 않아요.</p>'
      + '<textarea class="ig-biz-in" rows="4" placeholder="예) 123-45-67890" aria-label="사업자번호" style="width:100%;font:inherit;padding:8px;border:1px solid var(--line);border-radius:8px;resize:vertical"></textarea>'
      + '<div class="ig-sh-f"><span class="ig-demo">데모 참가사는 가상 회사라 번호가 없어요. 실제 번호로 시험해 주세요.</span><button class="btn" data-ig-close>취소</button><button class="btn primary" data-ig-bizgo>조회</button></div></div>');
    s.hidden = false; var ta = s.querySelector('.ig-biz-in'); if (ta) ta.focus();
  }
  function liveRun(actKey, extra) {
    var A = ACT[actKey], s = ensure(), srv = GAPPS[A.app] ? 'Google API' : KAPPS[A.app];
    s.firstChild.innerHTML = frame(A.app, '실제 실행 · ' + A.t,
      '<div class="ig-log-meta"><span class="ig-live"><span class="ig-live-dot"></span>실제 실행</span><span>' + (LIVE && LIVE.mode === 'keep' ? '연결 유지' : '테스트 모드') + '</span><span>EXPO DESK 서버</span></div>'
      + '<div class="ig-flow-line"><span class="ig-node">EXPO DESK</span><i></i><span class="ig-node acc">서버</span><i></i><span class="ig-node">' + srv + '</span><i></i>' + tile(A.app, 22) + '</div>'
      + '<ol class="ig-log"><li class="on"><div class="ig-log-h"><i></i><code>요청 보내는 중…</code></div></li></ol><div class="ig-log-res" hidden></div>'
      + '<div class="ig-sh-f"><span class="ig-demo">' + (A.app === 'biz' ? '조회만 해요 · 저장하지 않아요' : A.app === 'figma' ? '읽기만 해요 · 시안을 바꾸지 않아요' : A.app === 'slack' || A.app === 'teams' ? '채널에 실제로 올라가요 · [EXPO DESK] 표시' : A.app === 'gmeet' ? '내 캘린더에 일정이 생겨요 · 초대 메일은 보내지 않아요' : '실제로 계정에 만들어져요 · [EXPO DESK] 표시') + '</span><button class="btn primary" data-ig-close>닫기</button></div>');
    s.hidden = false; clearTimeout(timer);
    var body = Object.assign(payload(actKey), extra || {}); body.act = srvOf(actKey);
    fetch('/api/integ/run', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, code: r.status, j: j }; }); })
      .then(function (x) {
        var ol = s.querySelector('.ig-log'), res = s.querySelector('.ig-log-res'); if (!ol || !res) return;
        var steps = (x.j && x.j.steps) || [];
        ol.innerHTML = steps.map(function (c) { return '<li class="' + (c.ok ? 'done' : '') + '"><div class="ig-log-h"><i></i><code>' + esc(c.tool) + '</code><span class="ms tnum">' + c.ms + 'ms</span></div><div class="ig-log-in">' + jsonLine(c.in || {}) + '</div><div class="ig-log-out">→ ' + esc(c.out || ('HTTP ' + c.status)) + '</div></li>'; }).join('');
        if (x.ok) res.innerHTML = '<b>✓ ' + esc(x.j.result) + '</b>' + (x.j.rows ? '<table class="ig-tb"><tr><th>사업자번호</th><th>상태</th><th>과세 유형</th></tr>' + x.j.rows.map(function (r) { return '<tr><td class="tnum" style="white-space:nowrap">' + esc(r.no) + '</td><td class="' + (r.ok ? 'o' : 'w') + '">' + esc(r.status) + (r.end ? ' · ' + esc(r.end) : '') + '</td><td>' + esc(r.tax) + '</td></tr>'; }).join('') + '</table>' : '') + '<div class="row">' + (x.j.links || []).filter(function (l) { return l.u; }).map(function (l) { return '<a class="btn sm" href="' + esc(l.u) + '" target="_blank" rel="noopener">' + esc(l.t) + ' ↗</a>'; }).join('') + '</div>';
        else {
          res.className = 'ig-log-res bad';
          res.innerHTML = '<b>' + esc((x.j && x.j.error) || '실행하지 못했어요') + '</b>' + (x.j && x.j.detail && x.j.detail.message ? '<small>' + esc(x.j.detail.message) + '</small>' : '') + '<div class="row">' + (x.code === 409 && GAPPS[A.app] ? '<button class="btn sm primary" data-ig-real="google">' + '다시 연결' + '</button>' : x.code === 409 && A.app === 'notion' && LIVE && LIVE.notion && LIVE.notion.oauth ? '<button class="btn sm primary" data-ig-real="notion">' + '노션 다시 연결' + '</button>' : '')
            + (LOG(actKey) ? '<button class="btn sm" data-ig-log="' + actKey + '"><span class="ig-live-dot"></span>MCP 실행 기록으로 보기</button>' : '') + '</div>';
          if (x.code === 409) liveLoad();
        }
        res.hidden = false; res.classList.add('in');
      }).catch(function () { var res = s.querySelector('.ig-log-res'); if (res) { res.className = 'ig-log-res bad'; res.innerHTML = '<b>서버에 연결하지 못했어요</b><small>서버가 잠에서 깨는 중이면 30초쯤 뒤에 다시 눌러 주세요.</small>' + (LOG(actKey) ? '<div class="row"><button class="btn sm" data-ig-log="' + actKey + '"><span class="ig-live-dot"></span>MCP 실행 기록으로 보기</button></div>' : ''); res.hidden = false; } });
  }
  /* 2026-11-25 지도·길안내: 키·서버 없이 지도 앱 주소를 여는 실제 연결(무료, 심사 없음). 목적지는 코엑스 전시장. */
  function mapsSheet() {
    var s = ensure(), nm = encodeURIComponent('코엑스 전시장'), lat = 37.5117, lng = 127.0592;
    var L = [['카카오맵 길찾기', 'https://map.kakao.com/link/to/' + nm + ',' + lat + ',' + lng], ['네이버 지도에서 보기', 'https://map.naver.com/p/search/' + encodeURIComponent('코엑스 Hall C')], ['구글 지도 길찾기', 'https://www.google.com/maps/dir/?api=1&destination=' + lat + ',' + lng]];
    s.firstChild.innerHTML = frame('maps', '코엑스 전시장까지 길안내', '<div class="ig-log-meta"><span class="ig-live"><span class="ig-live-dot"></span>실제 연결</span><span>지도 앱 주소 열기</span><span>키·로그인 없음</span></div>' + PREV['maps:route'].html()
      + '<div class="ig-log-res in"><b>지도 앱을 골라 주세요</b><div class="row">' + L.map(function (l) { return '<a class="btn sm" href="' + esc(l[1]) + '" target="_blank" rel="noopener noreferrer">' + esc(l[0]) + ' ↗</a>'; }).join('') + '</div><small>출발지는 지도 앱이 지금 위치로 잡아요. EXPO DESK는 위치를 받거나 저장하지 않아요.</small></div>'
      + '<div class="ig-sh-f"><span class="ig-demo">새 창에서 지도 앱이 열려요</span><button class="btn primary" data-ig-close>닫기</button></div>');
    s.hidden = false; clearTimeout(timer);
  }
  /* 2026-11-25 서버 없이 볼 때(미리 보기): 실제로 보낼 내용(payload)을 그대로 표·목록·장표 모양으로 보여 준다 */
  function autoPrev(actKey) {
    var A = ACT[actKey], sv = srvOf(actKey); if (!A || !LIVE_ACTS[sv]) return null;
    var end = { 'gdocs:new': '구글 문서로 저장', 'gsheets:new': '스프레드시트로 저장', 'gslides:new': '발표 자료로 저장', 'gmeet:call': 'Meet 링크 만들기', 'gcal:sync': '캘린더에 넣기', 'gdrive:docs': '드라이브에 저장' }[sv] || '보내기';
    return { mid: '내용 만들기', end: end, html: function () {
      var b = payload(actKey), h = '<div class="ig-mock ig-notion"><h3>' + esc(b.title || b.name || A.t) + '</h3>';
      if (b.intro) h += '<p>' + esc(b.intro) + '</p>';
      if (sv === 'gmeet:call') h += '<div class="ig-nprop"><span>날짜</span><em>' + esc(md(b.date)) + ' ' + esc(b.time) + '</em><span>길이</span><em>30분</em></div><div class="ig-quote">meet.google.com/… 링크가 일정에 붙어요 · 초대 메일은 보내지 않아요</div>';
      (b.events || []).slice(0, 5).forEach(function (e) { h += '<label><i></i>' + esc(e.title) + ' <small>' + esc(md(e.date)) + '</small></label>'; });
      (b.lines || b.notes || []).slice(0, 5).forEach(function (x) { h += '<label><i></i>' + esc(String(x).slice(0, 80)) + '</label>'; });
      (b.slides || []).forEach(function (x, i) { h += '<label><i></i>' + (i + 1) + '장 · ' + esc(x.title) + '</label>'; });
      if (b.rows && b.rows.length) h += '<table class="ig-tb">' + b.rows.slice(0, 5).map(function (r, i) { return '<tr>' + r.slice(0, 5).map(function (c) { return (i ? '<td>' : '<th>') + esc(String(c).slice(0, 24)) + (i ? '</td>' : '</th>'); }).join('') + '</tr>'; }).join('') + '</table>' + (b.rows.length > 5 ? '<small class="ig-nsrc">외 ' + (b.rows.length - 5) + '줄</small>' : '');
      return h + '<small class="ig-nsrc">EXPO DESK에서 보냄 · [EXPO DESK] 표시</small></div>'; } };
  }
  function tasks(n) { var td = D().today || '', T = (D().tasks || []).filter(function (t) { return t.due && t.due >= td; }).sort(function (a, b) { return a.due < b.due ? -1 : 1; }); return T.slice(0, n || 4); }
  function md(iso) { var p = String(iso || '').split('-'); return p.length === 3 ? (+p[1]) + '.' + (+p[2]) : iso; }
  function exs(n) { return (D().exhibitorsList || []).slice(0, n || 5); }
  var PREV = {
    _: { html: function () { return '<div class="ig-mock">완료</div>'; } },
    'gcal:sync': { mid: '일정 만들기', end: '캘린더에 넣기', html: function () {
      return '<div class="ig-mock ig-cal"><div class="ig-cal-h">11월 · 내 캘린더 <span>EXPO DESK 준비</span></div>' + tasks(4).map(function (t) { return '<div class="ig-ev"><b>' + md(t.due) + '</b><span><i></i>[마감] ' + esc(t.title) + '<small>하루 전 알림 · ' + esc(t.owner || '') + '</small></span></div>'; }).join('') + (tasks(10).length > 4 ? '<div class="ig-more-n">외 ' + (tasks(10).length - 4) + '건</div>' : '') + '</div>'; } },
    'gcal:venue': { mid: '일정 만들기', end: '캘린더에 넣기', html: function () { return PREV['gcal:sync'].html(); } },
    'notion:tasks': { mid: '페이지 쓰기', end: 'Notion에 저장', html: function () {
      return '<div class="ig-mock ig-notion"><div class="ig-np">📋</div><h3>소싱인마켓 2026 준비 체크리스트</h3><div class="ig-nprop"><span>상태</span><em>진행 중</em><span>마감</span><em>11.25</em></div>' + tasks(4).map(function (t) { return '<label><i></i>' + esc(t.title) + ' <small>' + md(t.due) + '</small></label>'; }).join('') + '<small class="ig-nsrc">EXPO DESK에서 보냄 · 근거 문서 링크 포함</small></div>'; } },
    'notion:answer': { mid: '답변·근거 정리', end: 'Notion에 저장', html: function () {
      return '<div class="ig-mock ig-notion"><div class="ig-np">💬</div><h3>Q. 부스 시공은 언제부터 들어갈 수 있나요?</h3><p>설치 기간 11.23–11.24, 08:00부터 반입 가능. 화물출입구 배정 시간을 지켜야 해요.</p><div class="ig-quote">근거 · 소싱인마켓 이용안내서 p.12 / 코엑스 반입 규정</div></div>'; } },
    'notion:inbox': { mid: '문의 묶기', end: 'Notion에 저장', html: function () {
      return '<div class="ig-mock ig-notion"><div class="ig-np">🗂</div><h3>이번 주 참가사 문의 정리</h3><table class="ig-tb"><tr><th>주제</th><th>건수</th><th>상태</th></tr><tr><td>반입 시간</td><td>4</td><td>답변 완료</td></tr><tr><td>전기 신청</td><td>3</td><td>확인 중</td></tr><tr><td>도면 반려</td><td>2</td><td>새 문의</td></tr></table></div>'; } },
    'kakao:due': { mid: '템플릿 채우기', end: '알림톡 보내기', html: function () {
      var t = tasks(1)[0] || { title: '부스 디자인 도면 재제출', due: '2026-11-06' };
      return '<div class="ig-mock ig-kakao"><div class="ig-kk-h">알림톡 · EXPO DESK</div><div class="ig-kk-b"><b>[마감 알림]</b><p>' + esc(t.title) + ' 마감이 ' + md(t.due) + '이에요.<br>제출하지 않으면 반입이 늦어질 수 있어요.</p><span>담당 · ' + esc(t.owner || '박정훈') + '</span><button>EXPO DESK에서 열기</button></div><div class="ig-kk-to">받는 사람 3명 · 문자 대체 발송 켜짐</div></div>'; } },
    'kakao:booth': { mid: '템플릿 채우기', end: '알림톡 보내기', html: function () {
      return '<div class="ig-mock ig-kakao"><div class="ig-kk-h">알림톡 · EXPO DESK</div><div class="ig-kk-b"><b>[반입 안내]</b><p>11.23(월) 08:00–10:00 화물 2 출입구로 반입해 주세요.<br>차량 번호 사전 등록이 필요해요.</p><button>반입 경로 보기</button></div><div class="ig-kk-to">시공업체·운송 기사 2명</div></div>'; } },
    'kakao:approve': { mid: '템플릿 채우기', end: '알림톡 보내기', html: function () {
      return '<div class="ig-mock ig-kakao"><div class="ig-kk-h">알림톡 · EXPO DESK</div><div class="ig-kk-b"><b>[승인 완료]</b><p>전기 추가 신청(3kW)이 승인됐어요.<br>설치 당일 08:00부터 사용할 수 있어요.</p><button>내역 보기</button></div><div class="ig-kk-to">신청 담당자 1명</div></div>'; } },
    'gmail:send': { mid: '받는 곳마다 채우기', end: 'Gmail 초안 만들기', html: function () {
      var b = ((D().mailContacts || {}).buyer || []).slice(0, 3);
      return '<div class="ig-mock ig-mail"><div class="ig-ml-r"><span>보낸 사람</span>me@company-demo.kr <em>Gmail</em></div><div class="ig-ml-r"><span>받는 사람</span>' + (b.length ? b.map(function (c) { return esc(c.co); }).join(', ') : '바이어 3곳') + '</div><div class="ig-ml-r"><span>제목</span>[소싱인마켓 2026] Hall C 부스로 초대합니다</div><div class="ig-ml-b">안녕하세요, {담당자}님.<br>11.25–11.27 코엑스 Hall C C-228~231 부스에서 신제품을 소개합니다…</div><div class="ig-ml-s">임시보관함에 초안 · 확인 후 직접 보내요</div></div>'; } },
    'trans:mail': { mid: '번역', end: '초안에 넣기', html: function () {
      return '<div class="ig-mock ig-tr"><div><small>한국어</small><p>11.25–11.27 코엑스 Hall C 부스에서 신제품을 소개합니다. 상담 시간을 예약해 주세요.</p></div><div><small>English</small><p>We will showcase our new products at COEX Hall C, Nov 25–27. Please book a meeting slot with us.</p></div></div>'; } },
    'trans:answer': { mid: '번역', end: '답변 아래에 넣기', html: function () { return PREV['trans:mail'].html(); } },
    'miri:invite': { mid: '템플릿에 채우기', end: '디자인 열기', html: function () { return designMock('초청장', '소싱인마켓 2026 · Hall C C-228', ['#6E56CF', '#F2B24F']); } },
    'miri:banner': { mid: '템플릿에 채우기', end: '디자인 열기', html: function () { return designMock('부스 배너 900×2400', '㈜한빛로보틱스 · C-228~231', ['#3B2DBF', '#5CC3E8']); } },
    'canva:sns': { mid: '템플릿에 채우기', end: '디자인 열기', html: function () { return designMock('SNS 1080×1080 (영문)', 'Visit us at COEX Hall C', ['#00C4CC', '#7B61FF']); } },
    'gdrive:docs': { mid: '파일 모으기', end: '드라이브에 저장', html: function () {
      return '<div class="ig-mock ig-drive"><div class="ig-dr-p">내 드라이브 › EXPO DESK › 소싱인마켓 2026</div>' + ['부스 디자인 도면_v3.pdf', '전기 신청서.pdf', '시공업체 계약서.pdf', '참가 서약서.pdf'].map(function (f, i) { return '<div class="ig-dr-f"><i>PDF</i><span>' + f + '</span><small>' + (i ? '방금' : '방금 · 새 버전') + '</small></div>'; }).join('') + '</div>'; } },
    'gdrive:map': { mid: '도면 내보내기', end: '드라이브에 저장', html: function () {
      return '<div class="ig-mock ig-drive"><div class="ig-dr-p">내 드라이브 › EXPO DESK › 도면</div><div class="ig-dr-f"><i>PDF</i><span>Hall C 부스 배치도_길찾기.pdf</span><small>방금</small></div><div class="ig-dr-f"><i>PNG</i><span>Hall C 3D 보기.png</span><small>방금</small></div></div>'; } },
    'esign:contract': { mid: '서명 위치 지정', end: '서명 요청 보내기', html: function () {
      return '<div class="ig-mock ig-sign"><div class="ig-doc"><b>참가 서약서</b><span></span><span></span><span class="s"></span><em>서명</em></div><ol><li class="ok">대표 · 김서윤 <small>요청 보냄</small></li><li>시공 책임자 · 박정훈 <small>대기</small></li></ol><small>서명이 끝나면 제출·신청 관리에 자동으로 붙어요</small></div>'; } },
    'esign:bulk': { mid: '받는 사람 정리', end: '서명 요청 보내기', html: function () {
      return '<div class="ig-mock ig-sign"><table class="ig-tb"><tr><th>참가사</th><th>문서</th><th>상태</th></tr>' + exs(4).map(function (e, i) { return '<tr><td>' + esc(e.co) + '</td><td>참가 계약서</td><td>' + (i ? '요청 보냄' : '서명 완료') + '</td></tr>'; }).join('') + '</table></div>'; } },
    'pay:fee': { mid: '금액 계산', end: '결제 링크 만들기', html: function () {
      return '<div class="ig-mock ig-pay"><div class="ig-py-r"><span>전기 추가 3kW</span><b>165,000원</b></div><div class="ig-py-r"><span>급배수 1구</span><b>88,000원</b></div><div class="ig-py-r t"><span>합계 (VAT 포함)</span><b>253,000원</b></div><div class="ig-py-l">pay.demo/expo-desk/7Hc2 · 11.20까지 유효</div><div class="ig-py-m"><span>카드</span><span>계좌이체</span><span>세금계산서</span></div></div>'; } },
    'pay:bulk': { mid: '미납 찾기', end: '결제 링크 보내기', html: function () {
      return '<div class="ig-mock ig-pay"><table class="ig-tb"><tr><th>참가사</th><th>미납</th><th>링크</th></tr>' + exs(3).map(function (e, i) { return '<tr><td>' + esc(e.co) + '</td><td>' + ['330,000', '88,000', '165,000'][i] + '원</td><td>보냄</td></tr>'; }).join('') + '</table></div>'; } },
    'figma:design': { mid: '시안 올리기', end: '검토 링크 만들기', html: function () {
      return '<div class="ig-mock ig-fig"><div class="ig-fg-c"><span class="a"></span><span class="b"></span><span class="c"></span><i class="pin">1</i><i class="pin p2">2</i></div><ul><li><b>1</b> 통로 쪽 벽 이격 1m 표기 필요 · 박정훈</li><li><b>2</b> 상호 간판 높이 2.5m 넘음 · 주최사</li></ul></div>'; } },
    'slack:share': { mid: '요약 만들기', end: '채널에 올리기', html: function () {
      return '<div class="ig-mock ig-slack"><div class="ig-sl-c"># expo-준비</div><div class="ig-sl-m"><span class="ig-tile ig-me">ED</span><div><b>EXPO DESK <em>앱</em></b><p>오늘 할 일 3건 · 마감 임박 1건</p>' + tasks(3).map(function (t) { return '<p>• ' + esc(t.title) + ' (' + md(t.due) + ')</p>'; }).join('') + '<button>EXPO DESK에서 보기</button></div></div></div>'; } },
    'slack:review': { mid: '요약 만들기', end: '채널에 올리기', html: function () {
      return '<div class="ig-mock ig-slack"><div class="ig-sl-c"># 참가사-서류</div><div class="ig-sl-m"><span class="ig-tile ig-me">ED</span><div><b>EXPO DESK <em>앱</em></b><p>1차 검토 완료 12건 · 반려 2건 · 보완 요청 1건</p><button>검토함 열기</button></div></div></div>'; } },
    'teams:share': { mid: '요약 만들기', end: '채널에 올리기', html: function () {
      return '<div class="ig-mock ig-slack ig-teams"><div class="ig-sl-c">전시 운영팀 › 일반</div><div class="ig-sl-m"><span class="ig-tile ig-me">ED</span><div><b>EXPO DESK</b><p>오늘 처리할 승인 5건 · 현장 이슈 2건</p><button>통합 관제 열기</button></div></div></div>'; } },
    'biz:check': { mid: '사업자번호 조회', end: '결과 정리', html: function () {
      return '<div class="ig-mock"><table class="ig-tb"><tr><th>참가사</th><th>사업자번호</th><th>상태</th></tr>' + exs(5).map(function (e, i) { var bad = i === 3; return '<tr><td>' + esc(e.co) + '</td><td>' + (100 + i * 37) + '-8' + i + '-*****</td><td class="' + (bad ? 'w' : 'o') + '">' + (bad ? '휴업 · 확인 필요' : '계속사업자') + '</td></tr>'; }).join('') + '</table><small class="ig-nsrc">데모 번호예요. 정식 연결 때 국세청 공공데이터 API로 조회해요.</small></div>'; } },
    'maps:route': { mid: '경로 찾기', end: '지도 앱 열기', html: function () {
      return '<div class="ig-mock ig-map"><svg viewBox="0 0 300 120" aria-hidden="true"><rect width="300" height="120" rx="10" class="bg"/><path d="M20 95 H120 V40 H230 V25" class="rd"/><path d="M20 95 H120 V40 H230 V25" class="rt"/><circle cx="20" cy="95" r="6" class="st"/><rect x="215" y="8" width="44" height="22" rx="5" class="hl"/><text x="237" y="23">C홀</text><text x="20" y="114">삼성역 5번 출구</text></svg><div class="ig-mp-r"><b>도보 6분 · 420m</b><span>지하 코엑스몰 경유 · 비 와도 젖지 않음</span></div><div class="ig-mp-r"><b>차량</b><span>코엑스 주차장 B2 → 화물 2 출입구</span></div></div>'; } }
  };
  function designMock(kind, line, c) {
    return '<div class="ig-mock ig-des"><div class="ig-ds-c" style="background:linear-gradient(135deg,' + c[0] + ',' + c[1] + ')"><small>' + esc(kind) + '</small><b>' + esc(line) + '</b><span>11.25–11.27 · COEX</span></div><div class="ig-ds-t"><i style="background:' + c[0] + '"></i><i style="background:' + c[1] + '"></i><i></i></div><small class="ig-nsrc">회사명·부스 위치·일정이 템플릿에 자동으로 채워져요</small></div>';
  }

  /* ---------- 클릭 ---------- */
  document.addEventListener('click', function (e) {
    var t = e.target.closest && e.target.closest('[data-ig-act],[data-ig-try],[data-ig-toggle],[data-ig-close],[data-ig-allow],[data-ig-log],[data-ig-real],[data-ig-bizgo]'); if (!t) return;
    var d = t.dataset;
    if ('igBizgo' in d) { var ta = sheet && sheet.querySelector('.ig-biz-in'), nos = ta ? ta.value.split(/[\n,]+/).map(function (x) { return x.trim(); }).filter(Boolean) : []; if (!nos.length) { if (ta) ta.focus(); return; } liveRun('biz:check', { nos: nos }); return; }
    if (d.igLog) { e.preventDefault(); if (LOG(d.igLog)) replay(d.igLog); return; }
    if (d.igAct) { e.preventDefault(); e.stopPropagation(); run(d.igAct); return; }
    if (d.igTry) { var k = Object.keys(ACT).filter(function (x) { return ACT[x].app === d.igTry; })[0]; if (k) run(k); return; }
    if (d.igToggle && LINKAPPS[d.igToggle]) { mapsSheet(); return; }
    if (d.igToggle && liveAvail(d.igToggle)) { if (GAPPS[d.igToggle]) { if (isLive(d.igToggle)) { was(0); fetch('/api/integ/google/disconnect', { method: 'POST', credentials: 'same-origin' }).then(function () { Object.keys(GAPPS).forEach(function (a) { delete ON[a]; }); save(); liveLoad(); }); } else realConnect(d.igToggle); } else if (d.igToggle === 'notion' && LIVE.notion.mine) { fetch('/api/integ/notion/disconnect', { method: 'POST', credentials: 'same-origin' }).then(function () { delete ON.notion; save(); liveLoad(); }); } else if (!isLive(d.igToggle)) realConnect(d.igToggle); return; }
    if (d.igReal) { location.href = d.igReal === 'notion' ? '/api/integ/notion/start' : '/api/integ/google/start?apps=gcal,gmail,gdrive'; return; }
    if (d.igToggle) { if (ON[d.igToggle]) { delete ON[d.igToggle]; save(); rerender(); } else connectFlow(d.igToggle, null); return; }
    if (d.igAllow) { ON[d.igAllow] = 1; save(); var then = sheet && sheet._then; if (sheet) sheet._then = null; refreshStrips(); rerender(); if (then) then(); else close(); return; }
    if ('igClose' in d) { close(); }
  }, true);
  function refreshStrips() { Array.prototype.forEach.call(document.querySelectorAll('.ig-strip'), function (s) { s.outerHTML = strip(s.dataset.igStrip); }); }
  function rerender() { var m = document.getElementById('main'); if (m && m.dataset.route === 'apps' && window.Integ.onChange) window.Integ.onChange(); }

  window.Integ = { view: view, apps: APPS, run: run, onChange: null };
  (function () {
    var m = /[?&]integ=(\w+)/.exec(location.search); if (!m) { liveLoad(); return; }
    try { history.replaceState(null, '', location.pathname + location.hash); } catch (e) {}
    var msg = { google: ['구글에 연결됐어요', '이제 캘린더·Meet·Gmail·드라이브·문서·스프레드시트·프레젠테이션 버튼이 실제로 동작해요.'], notion: ['노션에 연결됐어요', '이제 노션 버튼이 실제로 동작해요. 고른 페이지 아래에 새 페이지가 만들어져요.'], denied: ['연결을 취소했어요', '로그인 창에서 허용하지 않았어요.'], expired: ['연결 요청이 만료됐어요', '같은 브라우저에서 다시 눌러 주세요.'], error: ['연결하지 못했어요', '테스트 사용자로 등록된 계정인지 확인해 주세요.'] }[m[1]] || ['연동', ''];
    liveLoad(function () { var s = ensure(); s.firstChild.innerHTML = frame(m[1] === 'notion' ? 'notion' : 'gcal', msg[0], '<p>' + esc(msg[1]) + '</p><div class="ig-sh-f"><button class="btn primary" data-ig-close>확인</button></div>'); s.hidden = false; });
  })();

})();
