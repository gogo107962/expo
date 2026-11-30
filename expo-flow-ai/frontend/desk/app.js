/* ED:ITION 서비스 데모 — 서버 없이 동작하는 단일 페이지 앱.
   구조: ED:ITION(팀 데모) / 디자인·AI 대화 방식: 피처링 / 근거 데이터: AISAP COEX 정제 데이터셋(웹 10건 + 도면 9건). */
(function () {
  'use strict';
  var D = window.DEMO, CH = window.KB_CHUNKS || [], DOCS = window.KB_DOCS || [];
  var TODAY = new Date(D.today + 'T00:00:00');
  /* 2026-11-17: 기준일이 실제 오늘이므로 진행 단계(끝나는 날 end가 있는 것)도 오늘에 맞춰 다시 매긴다 */
  Object.keys(D.exhibitions || {}).forEach(function (k) {
    var ph = (D.exhibitions[k] || {}).phases || [], now = false;
    if (!ph.some(function (p) { return p.end; })) return;
    ph.forEach(function (p) { if (p.end && p.end < D.today) p.state = 'done'; else if (!now) { p.state = 'now'; now = true; } else p.state = 'next'; });
  });
  var KEY = 'expo-desk-ax-demo-v2';

  /* ---------- 저장 (브라우저 개인 저장, 실패해도 동작) ---------- */
  function fresh() {
    var done = {}; D.tasks.forEach(function (t) { if (t.done) done[t.id] = true; });
    var sub = {}; D.submissions.forEach(function (s) { sub[s.id] = s.status; });
    var cond = {}; D.conditions.forEach(function (c) { cond[c.id] = c.def; });
    return { role: null, theme: 'light', mode: 'approved', done: done, sub: sub, cond: cond, pre: { 'pre-biz': true, 'pre-profile': true, 'pre-privacy': true }, chats: [], active: null, nudge: true, req: {}, extraReq: [], inq: {}, iss: {}, log: [], assign: {}, sent: [], notiRead: {}, nudgeOff: {}, mails: [], mailDel: {}, cst: {}, notes: [], ntTasks: {} };
  }
  var S = fresh();
  try { var raw = localStorage.getItem(KEY); if (raw) { var p = JSON.parse(raw); for (var k in p) S[k] = p[k]; } } catch (e) {}
  ntMerge();   /* 2026-11-23: 공지에서 '할 일로 보내기'한 항목을 할 일 목록에 다시 넣는다 */
  function save() { syncChats(); try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) {} wfPush(); }

  /* 2026-11-21 [WORKFLOW] 업무 상태 서버 공유: 참가사 제출 → 주최사 검토 → 운영사 승인, 문의·이슈·배정·처리 이력을
     서버(/api/workflow)에 둔다. 전에는 이 브라우저에만 저장돼 다른 기기·다른 사람에게 보이지 않았다.
     서버가 없으면(파일로 열기·GitHub Pages) 예전처럼 이 브라우저에만 저장한다. 두 사람이 몇 초 안에 동시에 바꾸면 나중 것이 남는다. */
  var WF_KEYS = ['req', 'extraReq', 'sub', 'inq', 'iss', 'log', 'assign', 'sent', 'done', 'cst', 'notes'];   /* 2026-11-23: notes = 주최사가 쓴 공지 */
  var WF = { on: false, ver: 0, last: '', timer: null, busy: false };
  function wfPick() { var o = {}; WF_KEYS.forEach(function (k) { if (S[k] !== undefined) o[k] = S[k]; }); return o; }
  function wfPush() {
    if (!WF.on) return;
    var js = JSON.stringify(wfPick());
    if (js === WF.last) return;
    clearTimeout(WF.timer);
    WF.timer = setTimeout(function () {
      var body = JSON.stringify(wfPick());
      if (body === WF.last) return;
      WF.busy = true;
      fetch('/api/workflow', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ space: 'desk-demo', role: S.role, data: JSON.parse(body) }) })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (r) { WF.busy = false; if (r && r.version) { WF.ver = r.version; WF.last = body; } })
        .catch(function () { WF.busy = false; });
    }, 400);
  }
  function wfBusyUi() { var a = document.activeElement; return (a && /^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName)) || !$('#scrim').hidden; }
  function wfPull(first) {
    if (!WF.on || WF.busy || WF.timer && JSON.stringify(wfPick()) !== WF.last) return;
    fetch('/api/workflow?space=desk-demo', { cache: 'no-store' }).then(function (r) { return r.ok ? r.json() : null; }).then(function (r) {
      if (!r) return;
      if (!r.version || !r.data) { WF.last = ''; wfPush(); return; }          // 서버가 비어 있으면(첫 사용·재배포 직후) 지금 상태를 올린다
      if (r.version <= WF.ver) return;
      if (!first && wfBusyUi()) return;                                       // 입력 중이거나 창이 열려 있으면 다음 차례에
      /* 2026-11-23: 다른 사람이 올린 값이라 모양을 확인하고 받는다(목록 3개 · 나머지 객체). 모양이 틀린 값은 버린다 */
      WF_KEYS.forEach(function (k) { var v = r.data[k], arr = /^(extraReq|log|sent|notes)$/.test(k); if (v !== undefined && v !== null && typeof v === 'object' && Array.isArray(v) === arr) S[k] = v; });
      WF.ver = r.version; WF.last = JSON.stringify(wfPick());
      /* 2026-11-23: 저장된 값 가운데 공유 항목만 바꾼다 — 같은 브라우저의 다른 탭이 저장한 역할·대화를 이 탭의 메모리 값으로 덮어쓰지 않게 */
      try { var st = JSON.parse(localStorage.getItem(KEY) || '{}') || {}; WF_KEYS.forEach(function (k) { if (S[k] !== undefined) st[k] = S[k]; }); localStorage.setItem(KEY, JSON.stringify(st)); } catch (e) {}
      if (S.role) soft();
    }).catch(function () {});
  }
  function wfStart() {
    WF.on = true; wfPull(true);
    setInterval(function () { if (!document.hidden) wfPull(); }, 5000);
    document.addEventListener('visibilitychange', function () { if (!document.hidden) wfPull(); });
  }

  /* 2026-11-19: 역할별 대화 분리 — 참가사·주최사·운영사는 서로의 챗봇 대화 기록을 보지 못한다.
     대화(S.chats·S.active)는 S.chatsBy[역할]에 역할마다 따로 두고, 역할이 바뀌면(로그인·로그아웃) 지금 대화를 제 역할 칸에 넣고 새 역할 칸을 꺼낸다.
     예전 기록(역할 구분 없이 한 목록에 섞여 있던 것)은 처음 한 번 owner(질문한 사람 이름)로 나누고, 이름이 없으면 그때 역할 것으로 둔다. */
  function chatOwnerRole(c) {
    if (c && { exhibitor: 1, organizer: 1, operator: 1 }[c.role]) return c.role;   /* 2026-11-19부터 새 대화에는 role이 붙는다 */
    var n = c && c.owner, R = D.roles || {};
    if (!n) return null;
    if (D.user && n === D.user.name) return 'exhibitor';
    for (var k in R) if (k !== 'exhibitor' && R[k] && R[k].name === n) return k;
    return null;
  }
  function syncChats() {
    var cur = S.role || null, by = S.chatsBy;
    if (!by || typeof by !== 'object') {
      by = S.chatsBy = {};
      var fall = cur || 'exhibitor';
      (S.chats || []).forEach(function (c) {
        var r = chatOwnerRole(c) || fall, b = by[r] || (by[r] = { chats: [], active: null });
        b.chats.push(c); if (c.id === S.active) b.active = c.id;
      });
      S.chatRole = undefined;
    }
    if (S.chatRole !== cur) {
      if (S.chatRole) by[S.chatRole] = { chats: S.chats || [], active: S.active || null };
      var nb = cur ? by[cur] : null;
      S.chats = nb ? nb.chats : []; S.active = nb ? nb.active : null; S.chatRole = cur;
    } else if (cur) by[cur] = { chats: S.chats || [], active: S.active || null };
  }

  /* ---------- 아이콘 ---------- */
  var IC = {
    home: '<path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
    cal: '<rect x="3" y="4.5" width="18" height="16.5" rx="2"/><path d="M3 9.5h18M8 2.5v4M16 2.5v4"/>',
    doc: '<path d="M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8z"/><path d="M14 3v5h5M8.5 13h7M8.5 17h5"/>',
    check: '<path d="M9 11.5 11.5 14 16 9"/><path d="M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z"/>',
    spark: '<path d="M12 3c.6 4.2 2.8 6.4 7 7-4.2.6-6.4 2.8-7 7-.6-4.2-2.8-6.4-7-7 4.2-.6 6.4-2.8 7-7z"/><path d="M19 15.5c.25 1.6 1 2.3 2.5 2.5-1.5.25-2.25 1-2.5 2.5-.25-1.5-1-2.25-2.5-2.5 1.5-.2 2.25-.9 2.5-2.5z"/>',
    book: '<path d="M4 4.5A1.5 1.5 0 0 1 5.5 3H20v15H5.5A1.5 1.5 0 0 0 4 19.5z"/><path d="M4 19.5A1.5 1.5 0 0 0 5.5 21H20v-3"/>',
    map: '<path d="M3 6.5 9 4l6 2.5L21 4v13.5L15 20l-6-2.5L3 20z"/><path d="M9 4v13.5M15 6.5V20"/>',
    building: '<rect x="4" y="3" width="16" height="18" rx="1"/><path d="M8.5 7h2M13.5 7h2M8.5 11h2M13.5 11h2M8.5 15h2M13.5 15h2"/>',
    phone: '<rect x="6.5" y="2.5" width="11" height="19" rx="2.5"/><path d="M10.5 18.5h3"/>',
    clip: '<path d="m20 11.5-8.2 8.2a5 5 0 0 1-7.1-7.1l8.6-8.6a3.4 3.4 0 0 1 4.8 4.8l-8.6 8.6a1.7 1.7 0 0 1-2.4-2.4L15 7.1"/>',
    send: '<path d="M12 19V5M5.5 11.5 12 5l6.5 6.5"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    bell: '<path d="M6 16.5V11a6 6 0 1 1 12 0v5.5l1.5 1.5h-15z"/><path d="M10 20.5a2 2 0 0 0 4 0"/>',
    menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
    search: '<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/>',
    chev: '<path d="m9 6 6 6-6 6"/>',
    x: '<path d="M6 6l12 12M18 6 6 18"/>',
    grid: '<rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" height="7" rx="1.5"/><rect x="4" y="13" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/>',
    list: '<path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"/>',
    expand: '<path d="M14 4h6v6M10 20H4v-6M20 4l-7 7M4 20l7-7"/>',
    reset: '<path d="M4 12a8 8 0 1 0 2.4-5.7L4 8.5"/><path d="M4 4v4.5h4.5"/>',
    upload: '<path d="M12 16V4M7 8.5 12 4l5 4.5"/><path d="M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4"/>',
    truck: '<path d="M2.5 6h11v10h-11zM13.5 9.5h4l3 3.5V16h-7z"/><circle cx="6.5" cy="17.5" r="1.8"/><circle cx="17" cy="17.5" r="1.8"/>',
    plug: '<path d="M9 3v5M15 3v5M6.5 8h11v3.5a5.5 5.5 0 0 1-11 0zM12 17v4"/>',
    alert: '<path d="M12 3.5 2.5 20h19z"/><path d="M12 10v4.5M12 17.2v.3"/>',
    users: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0M16 4.8a3.5 3.5 0 0 1 0 6.4M18 14.2a6.5 6.5 0 0 1 3.5 5.8"/>',
    scan: '<path d="M4 8V5a1 1 0 0 1 1-1h3M16 4h3a1 1 0 0 1 1 1v3M20 16v3a1 1 0 0 1-1 1h-3M8 20H5a1 1 0 0 1-1-1v-3M7 12h10"/>',
    chat: '<path d="M4 5h16v11H9l-5 4z"/>',
    ruler: '<path d="M3 16.5 16.5 3 21 7.5 7.5 21z"/><path d="m7 12.5 2 2M10 9.5l2 2M13 6.5l2 2"/>',
    mail: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3.5 6.5 8.5 6.5 8.5-6.5"/>',
    more: '<circle cx="5.5" cy="12" r="1.3" fill="currentColor"/><circle cx="12" cy="12" r="1.3" fill="currentColor"/><circle cx="18.5" cy="12" r="1.3" fill="currentColor"/>',
    gear: '<circle cx="12" cy="12" r="3"/><path d="M12 2.5v2.2M12 19.3v2.2M4.6 4.6l1.6 1.6M17.8 17.8l1.6 1.6M2.5 12h2.2M19.3 12h2.2M4.6 19.4l1.6-1.6M17.8 6.2l1.6-1.6"/>',
    pencil: '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="m13.5 6.5 4 4"/>'
  };
  function ic(n, extra) { return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"' + (extra || '') + '>' + IC[n] + '</svg>'; }

  /* ---------- 유틸 ---------- */
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function $(sel, root) { return (root || document).querySelector(sel); }
  function days(d) { return Math.round((new Date(d + 'T00:00:00') - TODAY) / 864e5); }
  function md(d) { var p = d.split('-'); return p[1] + '.' + p[2]; }
  function ddayHtml(d, done) {
    if (done) return '<span class="dday past">완료</span>';
    var n = days(d), cls = n < 0 ? 'urgent' : n <= 1 ? 'urgent' : n <= 7 ? 'soon' : '';
    return '<span class="dday ' + cls + '">' + (n < 0 ? '지남 ' + (-n) + '일' : n === 0 ? 'D-DAY' : 'D-' + n) + '</span>';
  }
  function chunk(id) { for (var i = 0; i < CH.length; i++) if (CH[i].id === id) return CH[i]; return null; }
  function docOf(id) { for (var i = 0; i < DOCS.length; i++) if (DOCS[i].id === id) return DOCS[i]; return null; }
  function srcLabel(src) {
    if (!src) return '';
    if (src.chunk) { var c = chunk(src.chunk), d = c && docOf(c.doc); return (d ? d.title : src.chunk) + (c && c.sec ? ' · ' + c.sec : ''); }
    return src.label;
  }
  function cite(src, prefix) {
    if (!src) return '';
    var kb = !!src.chunk;
    return '<button class="cite' + (kb ? ' kb' : '') + '" data-src="' + esc(JSON.stringify(src)) + '"><b>' + (prefix || '근거') + '</b>' + esc(shortLabel(src)) + '</button>';
  }
  function shortLabel(src) {
    if (!src.chunk) return src.label;
    var c = chunk(src.chunk); if (!c) return src.chunk;
    var d = docOf(c.doc);
    if (c.ds === 'dwg') return (d ? d.title.replace(/\s*\(.*\)/, '') : '도면') + (c.page ? ' p.' + c.page : '');
    return 'COEX ' + (d ? d.title : '') + ' · ' + (c.sec || '').split('>').pop().trim();
  }
  function statusPill(st) {
    var m = { approved: ['ok', '승인'], submitted: ['acc', '제출됨'], rejected: ['bad', '반려'], draft: ['warn', '작성 중'], todo: ['', '미착수'], na: ['n', '해당 없음'] }[st] || ['', st];
    return '<span class="pill ' + m[0] + '">' + m[1] + '</span>';
  }
  function valPill(status) {
    if (status === 'source_verified') return '<span class="pill ok">원문 확인</span>';
    if (status === 'vision_extracted_needs_review') return '<span class="pill warn">도면 판독 · 검토 필요</span>';
    return '<span class="pill warn">검토 필요</span>';
  }
  var toastT;
  function toast(msg) {
    var t = $('#toast'); t.textContent = msg; t.hidden = false;
    clearTimeout(toastT); toastT = setTimeout(function () { t.hidden = true; }, 2600);
  }
  function ex() { return D.exhibitions[S.mode]; }
  function isPre() { return S.mode === 'pre'; }

  /* ---------- 라우팅 ---------- */
  var ROUTES = {
    home: { t: '대시보드', icon: 'home', group: '준비' },
    notices: { t: '공지사항', icon: 'bell', group: '준비', badge: function () { return allNotices().filter(function (n) { return !S.notiRead[n.id]; }).length; } },   /* 2026-11-23 팀 피드백: 공지를 왼쪽 메뉴에서 따로 확인 */
    apply: { t: '참가 신청 준비', icon: 'doc', group: '준비' },
    schedule: { t: '세부 일정표', icon: 'cal', group: '준비' },
    submissions: { t: '제출·신청 관리', icon: 'doc', group: '준비' },
    check: { t: 'AI 사전 점검', icon: 'check', group: '준비', tag: 'AI', hidden: true },   /* 2026-11-16 결정: 제출·신청 관리 안의 하위 탭으로 합침 */
    assistant: { t: 'AI 어시스턴트', icon: 'spark', group: '지식', tag: 'BETA' },
    library: { t: 'Library', icon: 'book', group: '지식' },
    halls: { t: '홀 맵·도면', icon: 'map', group: '지식', tag: 'NEW' },
    company: { t: '기업 정보·담당자', icon: 'building', group: '회사' },
    booth: { t: '부스 App', icon: 'phone', group: '현장' },
    'ex-mail': { t: '바이어 초청 메일', icon: 'mail', group: '현장', tag: 'NEW' },   /* 2026-11-19: 참가사 콜드메일 활성화 — 주최사 콜드메일 기능을 참가사 바이어 초청용으로 */
    apps: { t: '연동 센터', icon: 'spark', group: '연동', tag: 'MCP' }   /* 2026-11-19 외부 연동 데모(integrations.js) */
  };
  var ORG_ROUTES = {
    'org-home': { t: '주최사 대시보드', icon: 'home', group: '전시 운영' },
    'org-exhibitors': { t: '참가사 현황', icon: 'users', group: '전시 운영' },
    'org-review': { t: '서류 1차 검토', icon: 'check', group: '전시 운영', badge: function () { return reqCount('org'); } },
    'org-inbox': { t: '문의 관리', icon: 'chat', group: '전시 운영', badge: function () { return allInq().filter(function (q) { return inqSt(q) === 'new'; }).length; } },
    'org-map': { t: '부스 배정 맵', icon: 'map', group: '전시 운영' },
    'org-diff': { t: '문서 차이 점검', icon: 'alert', group: '전시 운영', tag: 'AI', badge: function () { return SRV.conf ? SRV.conf.length : 0; } },
    'org-relay': { t: '운영사 제출 현황', icon: 'doc', group: '전시 운영', hidden: true },   /* 2026-11-16 결정(Q13): 탭 삭제 → 주최사 대시보드 카드 + 팝업 */
    'org-exdetail': { t: '참가사 상세', icon: 'users', group: '전시 운영', hidden: true },   /* Q9: 오른쪽 상세 창의 '전체 화면' */
    'org-notices': { t: '공지 쓰기', icon: 'bell', group: '전시 운영' },   /* 2026-11-23: 참가사 '공지사항'에 뜨는 공지를 여기서 쓴다 */
    'org-mail': { t: '콜드메일 발송', icon: 'mail', group: '섭외·협력', tag: 'NEW' },
    assistant: { t: 'AI 어시스턴트', icon: 'spark', group: '지식', tag: 'BETA' },
    library: { t: 'Library', icon: 'book', group: '지식' },
    apps: { t: '연동 센터', icon: 'spark', group: '연동', tag: 'MCP' }
  };
  var OP_ROUTES = {
    'op-home': { t: '통합 관제', icon: 'home', group: '전시장 총괄' },
    'op-approvals': { t: '통합 승인함', icon: 'check', group: '전시장 총괄', badge: function () { return reqCount('op'); } },
    'op-schedule': { t: '전시장 일정', icon: 'cal', group: '전시장 총괄' },
    'op-map': { t: '홀 맵', icon: 'map', group: '전시장 총괄' },
    'op-issues': { t: '현장 이슈', icon: 'alert', group: '전시장 총괄', hidden: true, badge: function () { return D.issues.filter(function (i) { return issueSt(i) === 'new'; }).length; } },
    'op-diff': { t: '문서 차이 점검', icon: 'alert', group: '전시장 총괄', tag: 'AI', badge: function () { return SRV.confCoex ? SRV.confCoex.length : 0; } },
    'op-log': { t: '처리 이력', icon: 'doc', group: '전시장 총괄' },
    'op-mail': { t: '협력업체 메일', icon: 'mail', group: '협력', tag: 'NEW' },
    assistant: { t: 'AI 어시스턴트', icon: 'spark', group: '지식', tag: 'BETA' },
    library: { t: 'Library', icon: 'book', group: '지식' },
    apps: { t: '연동 센터', icon: 'spark', group: '연동', tag: 'MCP' }
  };
  function routesFor() { return S.role === 'organizer' ? ORG_ROUTES : S.role === 'operator' ? OP_ROUTES : ROUTES; }
  var PRE_OPEN = { apply: 1, assistant: 1, library: 1, halls: 1, company: 1, apps: 1 };
  var hallSel = null, libFilter = 'all', subFilter = 'all', schedFilter = 'all', boothTab = 'today', checkSel = 'sub-layout', homeFlow = 0, asstScope = { ev: true, coex: true, hall: true };

  var subTab = 'list', exDetail = null;
  function route() {
    var h = (location.hash || '').replace('#', ''), R = routesFor();
    /* 2026-11-16 결정: 없앤 탭으로 오는 링크는 합친 곳으로 */
    if (h.indexOf('org-exdetail:') === 0) { try { exDetail = decodeURIComponent(h.slice(13)); } catch (e) { exDetail = h.slice(13); } h = 'org-exdetail'; }
    var h0 = h;
    if (S.role === 'exhibitor' && h === 'check') { subTab = 'pre'; h = 'submissions'; }
    if (S.role === 'organizer' && h === 'org-relay') h = 'org-home';
    if (S.role === 'operator' && h === 'op-issues') { opTab = 'iss'; h = 'op-approvals'; }
    if (h !== h0 && h0.indexOf('org-exdetail') !== 0) try { history.replaceState(null, '', '#' + h); } catch (e) {}
    if (S.role === 'organizer') return R[h] ? h : 'org-home';
    if (S.role === 'operator') return R[h] ? h : 'op-home';
    if (!R[h]) h = isPre() ? 'apply' : 'home';
    if (isPre() && !PRE_OPEN[h]) h = 'apply';
    if (!isPre() && h === 'apply') h = 'home';
    return h;
  }
  function go(r) { if (location.hash === '#' + r) render(); else location.hash = r; }

  /* ---------- 결재 체인 상태 (세 역할 공유) ---------- */
  function reqAll() { return D.requests.concat(S.extraReq || []); }
  function reqState(r) { return S.req[r.id] || { stage: r.stage, reason: r.reason, by: r.by }; }
  function reqCount(stage) { return reqAll().filter(function (r) { return reqState(r).stage === stage; }).length; }
  function inqSt(q) { return (S.inq[q.id] || {}).st || q.st; }
  function issueSt(i) { return (S.iss[i.id] || {}).st || i.st; }
  function syncSub() {
    reqAll().forEach(function (r) {
      if (r.from !== 'ex' || r.co !== '㈜한빛로보틱스') return;
      var st = reqState(r).stage;
      S.sub[r.id] = st === 'approved' ? 'approved' : st === 'rejected' ? 'rejected' : 'submitted';
    });
  }
  function chainHtml(st) {
    var s = st.stage, steps = [['ex', '참가사 제출'], ['org', '주최사 검토'], ['op', '운영사 승인']];
    var idx = { org: 1, op: 2, approved: 3, rejected: -1 }[s];
    return '<div class="chain">' + steps.map(function (x, i) {
      var cls = s === 'rejected' && ((st.by === 'org' && i === 1) || (st.by === 'op' && i === 2)) ? 'bad' : i < idx || s === 'approved' ? 'ok' : i === idx ? 'on' : '';
      return '<span class="' + cls + '">' + x[1] + '</span>' + (i < 2 ? '›' : '');
    }).join('') + '</div>';
  }
  function logPush(text) { S.log.unshift({ at: nowStr(), who: (D.roles[S.role] || {}).label || '', text: text }); }
  function nowStr() { var d = new Date(); return md(D.today) + ' ' + String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0'); }

  /* ---------- 테마 (화이트 기본, 나이트 선택) ---------- */
  function applyTheme() { document.documentElement.dataset.theme = S.theme === 'dark' ? 'dark' : 'light'; var b = $('#theme-btn'); if (b) { b.textContent = S.theme === 'dark' ? '🌙' : '☀️'; b.setAttribute('aria-label', S.theme === 'dark' ? '밝은 화면으로 바꾸기' : '나이트 모드로 바꾸기'); b.title = b.getAttribute('aria-label'); } }

  /* ---------- 로그인 ---------- */
  var loginRole = 'exhibitor';
  function viewLogin() {
    var R = D.roles, r = R[loginRole];
    return '<div class="login"><section class="login-brand"><div><div class="row"><img class="brand-wm on-light" src="img/edition-wordmark.svg" alt="ED:ITION" width="128" height="30"><img class="brand-wm on-dark" src="img/edition-wordmark-dark.svg" alt="ED:ITION" width="128" height="30"><span class="pill demo">데모</span></div>'
      + '<h1 style="margin-top:28px">전시를, 편집하다.</h1><p class="brand-tag">Every edition, edited.</p><p>참가기업·주최사·전시장 운영사가 같은 근거 문서를 보고, 같은 결재 흐름 위에서 일합니다.</p></div>'
      + '<div class="flowline"><div><span class="dotc role-pill ex">참</span><span><b>참가사</b>가 서류를 내면</span></div><div><span class="dotc role-pill org">주</span><span><b>주최사</b>가 1차로 검토해 넘기고</span></div><div><span class="dotc role-pill op">운</span><span><b>운영사</b>가 승인하거나 반려합니다. 결과는 세 화면에 바로 반영돼요.</span></div></div>'
      + '<p class="muted" style="font-size:12px;margin:0">회사·전시회·주최사·계정은 모두 가상입니다. COEX 시설·도면 값만 AISAP 정제 데이터셋을 씁니다.</p></section>'
      + '<form class="login-form" id="login-form"><div><h2 style="font-size:22px">로그인</h2><p class="muted" style="margin:4px 0 0;font-size:13px">역할을 고르면 데모 계정이 채워져요. 그대로 로그인하면 됩니다.</p></div>'
      + '<div class="role-cards" role="radiogroup" aria-label="역할">' + ['exhibitor', 'organizer', 'operator'].map(function (k) { var x = R[k]; return '<button type="button" role="radio" aria-checked="' + (k === loginRole) + '" data-lrole="' + k + '" class="' + (k === loginRole ? 'on' : '') + '"><span class="role-pill ' + { exhibitor: 'ex', organizer: 'org', operator: 'op' }[k] + '">' + x.label + '</span><b>' + x.who + '</b><span>' + esc(x.scen ? x.scen + '(데모)' : '참가기업(데모)') + '</span><span>' + esc(x.desc) + '</span></button>'; }).join('') + '</div>'
      + '<div class="field"><label for="login-id">아이디</label><input id="login-id" value="' + esc(r.id) + '" autocomplete="off"></div>'
      + '<div class="field"><label for="login-pw">비밀번호</label><input id="login-pw" type="password" value="demo-only" autocomplete="off"></div>'
      + (loginRole === 'exhibitor' ? '<div class="field"><label>데모 계정 상태</label><div class="seg"><button type="button" data-lmode="pre" class="' + (S.mode === 'pre' ? 'on' : '') + '">참가 신청 전 · 소싱인마켓 2027(가상)</button><button type="button" data-lmode="approved" class="' + (S.mode !== 'pre' ? 'on' : '') + '">신청 승인 완료 · 소싱인마켓 2026</button></div></div>' : '')
      + '<button class="btn primary lg" type="submit">' + r.label + '로 로그인</button><p class="muted" style="font-size:12px;margin:0;text-align:center">' + esc(r.org) + ' · ' + esc(r.name) + ' 님 · 시연 기준일 ' + D.today.replace(/-/g, '.') + ' <span title="개발자 모드의 day 명령으로 바꿔요">(개발자 모드에서 변경)</span></p>'
      + '<a class="dev-entry" href="' + (/\/desk\//.test(location.pathname) || !/^https?:$/.test(location.protocol) ? '/admin/console.html' : 'admin/console.html') + '"><span class="de-ps">&gt;_</span><span><b>개발자 모드</b><small>서버 상태·질문 기록·평가를 터미널 화면에서 · 관리자 비밀번호 필요</small></span><span class="de-go">→</span></a></form></div>';   /* 2026-11-19: 개발자 모드 입구(웹 터미널형, 맥·윈도우 공통) */
  }

  /* ---------- 셸 ---------- */
  function renderSide(cur) {
    var R = routesFor(), groups = {}, role = S.role, rr = D.roles[role];
    Object.keys(R).forEach(function (k) {
      if (k === 'booth' || R[k].hidden) return;
      if (role === 'exhibitor' && (isPre() ? k === 'home' : k === 'apply')) return;
      var r = R[k]; (groups[r.group] = groups[r.group] || []).push(k);
    });
    var unread = D.submissions.filter(function (s) { var st = S.sub[s.id]; return st === 'rejected' || st === 'todo' || st === 'draft'; }).length;
    var h;
    if (role === 'exhibitor') {
      var e = ex();
      h = '<div class="ws"><div class="ws-top"><img class="logo" src="img/edition-icon.svg" alt="ED:ITION" width="28" height="28"><div style="min-width:0"><div class="ws-name">' + esc(D.exhibitions.approved.name) + '</div><div class="ws-sub">' + esc(isPre() ? '참가 신청 전' : e.hall + ' · 부스 ' + e.booth) + '</div></div></div>'
        + '<div class="row"><span class="role-pill ex">참가사</span><span class="pill ' + (isPre() ? 'warn' : 'ok') + '">' + esc(e.status) + '</span><span class="pill demo">데모</span></div></div>';
    } else {
      h = '<div class="ws"><div class="ws-top"><img class="logo" src="img/edition-icon.svg" alt="ED:ITION" width="28" height="28"><div style="min-width:0;flex:1"><div class="ws-name">' + esc(D.exhibitions.approved.name) + '</div><div class="ws-sub">' + esc(role === 'organizer' ? 'Hall C · 참가사 ' + D.exhibitorsList.length + '곳' : 'Hall C · 전시장 운영') + '</div></div></div>'
        + '<div class="row"><span class="role-pill ' + (role === 'organizer' ? 'org' : 'op') + '">' + rr.label + '</span><span class="pill demo">' + esc(rr.scen) + ' · 데모</span></div></div>';
    }
    h += '<nav class="nav" aria-label="주 메뉴">';   /* 2026-11-16: 사이드바 검색창(규정, 서류, 연락처 검색) 삭제 */
    Object.keys(groups).forEach(function (g) {
      h += '<div class="nav-h">' + g + '</div>';
      groups[g].forEach(function (k) {
        var r = R[k], locked = role === 'exhibitor' && isPre() && !PRE_OPEN[k];
        var n = r.badge ? r.badge() : 0;
        var badge = k === 'submissions' && !isPre() ? (EMB.on ? (SRV.judge && SRV.judge.summary ? '<span class="tag n">' + SRV.judge.summary.required + '</span>' : '') : '<span class="tag n">' + unread + '</span>') : n ? '<span class="tag">' + n + '</span>' : r.tag ? '<span class="tag">' + r.tag + '</span>' : '';
        h += '<a href="#' + k + '" title="' + r.t + '" class="' + (k === cur ? 'on' : '') + (locked ? ' locked' : '') + '"' + (k === cur ? ' aria-current="page"' : '') + '>' + ic(r.icon) + '<span>' + r.t + '</span>' + badge + '</a>';
      });
    });
    h += '</nav><div class="side-foot">';
    /* 2026-11-16: '데모 계정 상태'(참가 신청 전 / 신청 승인 완료)는 사이드바 탭 대신 위쪽 알림 옆 '계정 상태' 단추로 옮김 → acctBtn() */
    if (role === 'exhibitor') h += (isPre() ? '' : '<a class="side-link" href="#booth" title="부스 App 열기">' + ic('phone', ' width="16" height="16"') + '<span>부스 App 열기</span> <span class="tag n" style="margin-left:auto">전시 기간</span></a>');
    h += '<button class="side-link" id="reset" title="데모 데이터 초기화">' + ic('reset', ' width="16" height="16"') + '<span>데모 데이터 초기화</span></button>'
      + '<button class="side-link" data-act="logout" title="다른 역할로 로그인">' + ic('users', ' width="16" height="16"') + '<span>다른 역할로 로그인</span></button>'
      + '<div class="me"><div class="avatar">' + esc(rr.name.charAt(0)) + '</div><div><div style="font-weight:600;font-size:13px">' + esc(rr.name) + ' 매니저</div><div class="muted" style="font-size:11.5px">' + esc(rr.org) + ' · ' + rr.label + '</div></div></div></div>';
    return h;
  }

  /* ---------- [SERVER] AI 어시스턴트·Library = 서버 연결판 화면 그대로 (2026-11-16) ----------
     서버(/api/health)가 있으면 이 두 화면은 바뀌기 전 서버 연결판(frontend/lite, 주소 /lite/)의 화면을 그대로 끼워 보여 준다.
     답·자료는 모두 서버(expo.db · /api/ask · /api/library)에서 온다. 우하단 AI 버튼과 화면 곳곳의 질문 버튼도 이 챗봇으로 간다.
     서버가 없으면(파일로 열기 · GitHub Pages) 아래 데모 화면이 그대로 동작한다. 끼워 넣는 쪽 코드는 lite/app.js 의 [EMBED]. */
  var EMB = { on: false, frame: null, ready: false, queue: [], role: null, cur: null, mini: null, miniRole: null, miniReady: false, miniQ: [] };
  /* 2026-11-16 Q7: 우하단 작은 AI 창에도 서버 챗봇을 끼운다(/lite/?embed=1&mini=1). 대화 저장소가 큰 화면과 같아 '크게 보기'로 그대로 이어진다 */
  function miniPost(m) { if (!EMB.mini) return; if (!EMB.miniReady) { EMB.miniQ.push(m); return; } try { EMB.mini.contentWindow.postMessage(m, location.origin); } catch (e) {} }
  function embMini() {
    var m = $('#mini');
    if (EMB.mini && EMB.miniRole === S.role && m.contains(EMB.mini)) return;
    m.innerHTML = ''; EMB.miniReady = false; EMB.miniQ = []; EMB.miniRole = S.role;
    var f = document.createElement('iframe'); f.title = 'AI 어시스턴트 (작은 창)';
    f.src = '../lite/?embed=1&mini=1&day=' + D.today + '&role=' + encodeURIComponent(S.role) + '&theme=' + (S.theme === 'dark' ? 'dark' : 'light') + '#assistant';
    m.appendChild(f); EMB.mini = f;
  }
  var EMB_ROUTES = { assistant: 1, library: 1 };
  /* [SERVER] 2026-11-17: 업무 화면에 실제 AI 결과를 끌어온다 — 문서마다 값이 다른 항목(/api/conflicts), 부스 조건별 필수 항목(/api/judge), 문의 답변 초안(/api/ask) */
  var SRV = { ev: 'sourcing2026', conf: null, judge: null, inqBusy: {} };
  function srvJson(path, body) { return fetch(path, body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : undefined).then(function (r) { return r.ok ? r.json() : null; }); }
  function srvLoad() {
    srvJson('/api/conflicts?event_id=' + SRV.ev).then(function (L) {
      var two = function (c) { var v = {}; (c.sources || []).forEach(function (x) { v[x.value] = 1; }); return Object.keys(v).length >= 2; };
      SRV.conf = (L || []).filter(function (c) { return c.event_scope === SRV.ev && two(c); });
      SRV.confCoex = (L || []).filter(function (c) { return c.event_scope === 'coex' && two(c); });   /* 코엑스 공통 문서끼리 내용이 다른 곳 — 운영사 화면에서 쓴다 */
      render();
    }).catch(function () {});
    srvJson('/api/judge', { event_id: SRV.ev, conditions: { booth: '독립' }, today: D.today }).then(function (j) { SRV.judge = j; render(); }).catch(function () {});
    srvJson('/api/schedule?event_id=' + SRV.ev).then(function (d) { SRV.sched = (d && d.items) || []; render(); }).catch(function () {});
  }
  function confVals(c) { var seen = {}, out = []; (c.sources || []).forEach(function (x) { if (!seen[x.value]) { seen[x.value] = 1; out.push(x.value); } }); return out; }
  /* 문의 답변 초안을 서버 챗봇에서 받는다(문의마다 한 번, 이 브라우저에 저장 — 다시 열어도 LLM을 또 부르지 않는다) */
  function inqDraft(q) {
    S.inqAi = S.inqAi || {};
    if (S.inqAi[q.id] || SRV.inqBusy[q.id]) return S.inqAi[q.id] || null;
    SRV.inqBusy[q.id] = true;
    srvJson('/api/ask', { question: q.q, event_id: SRV.ev, session: 'desk-inbox', role: 'organizer', today: D.today }).then(function (r) {
      if (!r) throw new Error('no answer');
      S.inqAi[q.id] = { st: /딱 맞는 문장은 찾지 못했어요|확정 답은 아니에요/.test(String(r.answer || '')) ? '관련 내용' : r.status, a: String(r.answer || ''), cites: (r.citations || []).slice(0, 4).map(function (c) { return { t: c.title || c.doc_title || c.doc_id, loc: c.loc || c.page || '' }; }), conf: (r.conflicts || []).map(function (c) { return c.topic; }) };
      save(); SRV.inqBusy[q.id] = false; if (route() === 'org-inbox') soft();
    }).catch(function () { SRV.inqBusy[q.id] = false; S.inqAi[q.id] = { st: 'error', a: '', cites: [], conf: [] }; if (route() === 'org-inbox') soft(); });
    return null;
  }
  function draftText(ai) {   /* 답 글에서 출처 번호·안내 줄을 빼고 답장 문장만 남긴다 */
    return String(ai.a || '').replace(/\[\d{1,2}\]/g, '').replace(/^(공식 문서에는 이렇게 적혀 있어요\.|공식 자료에 적힌 금액이에요\.|함께 확인할 내용|덧붙임)\s*$/gm, '').replace(/^⚠.*$/gm, '').replace(/^※ (제출·승인 여부|실제 제출·승인 여부|기준일).*$/gm, '').replace(/[ \t]+([.,])/g, '$1').replace(/\n{3,}/g, '\n\n').trim();
  }
  function embPost(m) {
    if (!EMB.frame || !EMB.ready) { EMB.queue.push(m); return; }
    try { EMB.frame.contentWindow.postMessage(m, location.origin); } catch (e) {}
  }
  function embHost() { var h = $('#embed-host'); if (!h) { h = document.createElement('div'); h.id = 'embed-host'; h.className = 'embed-host'; h.hidden = true; $('#main').appendChild(h); } return h; }
  function embFit() { var h = $('#embed-host'); if (!h || h.hidden) return; window.scrollTo(0, 0); var Z = window.__fitZ || 1; h.style.height = Math.max(360, (window.innerHeight - h.getBoundingClientRect().top) / Z) + 'px'; }
  function embSync(cur) {
    var h = embHost(), show = EMB.on && !!EMB_ROUTES[cur];
    $('#content').style.display = show ? 'none' : '';
    h.hidden = !show;
    if (!show) return false;
    var theme = S.theme === 'dark' ? 'dark' : 'light';
    if (!EMB.frame || EMB.role !== S.role) {          // 처음이거나 역할이 바뀌면 새로 연다
      h.innerHTML = ''; EMB.ready = false; EMB.role = S.role; EMB.cur = cur;
      var f = document.createElement('iframe');
      f.title = 'AI 어시스턴트 · Library (서버 연결)';
      f.src = '../lite/?embed=1&day=' + D.today + '&role=' + encodeURIComponent(S.role) + '&theme=' + theme + '#' + cur;
      h.appendChild(f); EMB.frame = f;
    } else {
      if (EMB.cur !== cur) { EMB.cur = cur; embPost({ type: 'expo-desk-route', route: cur }); }
      embPost({ type: 'expo-desk-theme', theme: theme });
    }
    embFit();
    return true;
  }
  window.addEventListener('resize', embFit);
  window.addEventListener('message', function (ev) {
    if (ev.origin === location.origin && EMB.mini && ev.source === EMB.mini.contentWindow) {   /* 작은 창 */
      var dm = ev.data || {};
      if (dm.type === 'expo-lite-route' && !EMB.miniReady) { EMB.miniReady = true; var mq = EMB.miniQ; EMB.miniQ = []; mq.forEach(miniPost); }
      else if (dm.type === 'expo-lite-expand') { miniOpen = false; go('assistant'); }
      else if (dm.type === 'expo-lite-go') { if (S.role && routesFor()[dm.route]) { miniOpen = false; go(dm.route); } }
      return;
    }
    if (ev.origin !== location.origin || !EMB.frame || ev.source !== EMB.frame.contentWindow) return;
    var d = ev.data || {};
    if (d.type === 'expo-lite-go') { if (S.role && routesFor()[d.route] && !EMB_ROUTES[d.route]) go(d.route); return; }   // 안쪽의 '바로 가기'(대시보드·세부 일정표…)는 바깥 화면이 연다
    if (d.type !== 'expo-lite-route') return;
    if (!EMB.ready) { EMB.ready = true; var q = EMB.queue; EMB.queue = []; q.forEach(embPost); }
    if (EMB_ROUTES[d.route] && d.route !== EMB.cur) { EMB.cur = d.route; if (S.role && route() !== d.route) location.hash = d.route; }   // 안쪽에서 화면을 옮기면(예: Library → AI 어시스턴트) 바깥 메뉴도 따라간다
  });

  var lastRoute = null;
  function render() {
    syncChats();   /* 2026-11-19: 역할이 바뀌었으면 그 역할의 대화만 꺼낸다 */
    applyTheme(); closePop();
    var login = !S.role;
    $('#login').hidden = !login; $('.app').hidden = login;
    if (login) { $('#login').innerHTML = viewLogin(); $('#fab').innerHTML = ''; $('#mini').hidden = true; document.title = '로그인 · ED:ITION'; lastRoute = null; return; }
    syncSub();
    var cur = route(), R = routesFor(), changed = cur !== lastRoute; lastRoute = cur;
    if (changed && cur !== 'org-mail' && cur !== 'op-mail' && cur !== 'ex-mail') mailEd = null;
    $('#side').innerHTML = renderSide(cur); acctBtn(); noticeBar();
    $('.app').classList.toggle('side-mini', !!S.sideMini);   /* Lite v2: 사이드바 접기 */
    $('#side').classList.remove('open');
    var title = D.exhibitions.approved.name;   /* 2026-11-16: 세 역할 모두 같은 전시회(소싱인마켓)로 통일 */
    $('#crumb').innerHTML = (S.role === 'exhibitor' ? '' : '<span class="role-pill ' + { organizer: 'org', operator: 'op' }[S.role] + '">' + D.roles[S.role].label + '</span>') + '<b>'   /* 2026-11-16: 참가사는 '참가사' 표시를 빼고 화면 이름만 */
      + R[cur].t + '</b>';   /* 2026-11-16: 모든 화면에서 행사명은 빼고 화면 이름만(행사명은 왼쪽 위 카드에 있음) */
    var c = $('#content');
    c.className = 'content';
    $('#main').dataset.route = cur;
    var emb = EMB.on && !!EMB_ROUTES[cur];            /* [SERVER] 서버 연결판 화면을 끼워 넣는 화면 */
    c.innerHTML = emb ? '' : ((S.role === 'operator' && { 'op-home': 1, 'op-approvals': 1, 'op-schedule': 1, 'op-log': 1 }[cur] ? opEvBar() : '') + demoNote(cur) + VIEWS[cur]());
    embSync(cur);
    if (!emb) injectHelp(cur, c);
    if (changed) c.classList.add('enter');
    paintBell();
    if (cur === 'assistant') { c.style.padding = '0'; c.style.maxWidth = 'none'; } else { c.style.padding = ''; c.style.maxWidth = ''; }
    mapRedraw = null;
    if (!emb && AFTER[cur]) AFTER[cur]();
    renderFab(cur);
    document.title = R[cur].t + ' · ED:ITION';
    window.scrollTo(0, 0);
  }

  /* ---------- 화면: 홈 ---------- */
  var FLOWS = [
    { t: '서류 점검', i: 'check', cards: [
      { i: 'check', t: '반려된 도면, 다시 내기 전에 점검', d: '반려 사유와 이용안내서 기준으로 수정본을 확인합니다', q: '도면 반려 사유 고치려면?' },
      { i: 'doc', t: '우리 부스에 필요한 서류만 판정', d: '커피머신·배너·자체시공 여부로 필수 서류를 가립니다', go: 'check' },
      { i: 'plug', t: '기술지원 신청서 빠진 칸 찾기', d: '전기·급배수·통신 신청서의 누락 항목을 표시합니다', q: '전기 신청서에 뭐가 빠졌어?' },
      { i: 'cal', t: '이번 주 마감 서류 정리', d: '마감순으로 담당자와 남은 일을 묶어 보여줍니다', q: '이번 주 마감 뭐 있어?' } ] },
    { t: '규정 확인', i: 'book', cards: [
      { i: 'plug', t: '커피머신 급배수 신청', d: '협력업체 시공·서약서·배수관 체결 규정', q: '커피머신 급배수 신청' },
      { i: 'alert', t: 'Hall A 구역 분할 사용', d: '웹 공시와 도면이 다른 항목은 확정하지 않고 함께 보여줍니다', q: 'Hall A 분할 사용 가능해?' },
      { i: 'ruler', t: '천장 배너 하중 확인', d: 'Hall C 포인트 호이스트 기준', q: 'Hall C 천장 배너 하중 얼마까지야?' },
      { i: 'book', t: '정기대관 절차', d: '신청부터 계약까지 5단계', q: '코엑스 정기대관 절차 알려줘' } ] },
    { t: '반입·주차', i: 'truck', cards: [
      { i: 'truck', t: '화물차 무료주차 조건', d: '준비·철거 기간 1일 1회 3시간 기준', q: '준비기간 화물차 무료주차 조건은?' },
      { i: 'map', t: 'Hall C 화물출입구 규격', d: '반입 차량·장비 높이를 도면 기준으로 확인', q: 'Hall C 화물출입구 크기는?' },
      { i: 'truck', t: '로딩독 진입 동선', d: '3층 Hall C·D 진입 경로', q: '3층 로딩독 어떻게 들어가?' },
      { i: 'chat', t: '주차 전반 물어보기', d: '질문이 넓으면 AI가 범위를 되물어봅니다', q: '주차' } ] },
    { t: '현장 운영', i: 'phone', cards: [
      { i: 'alert', t: '전시 중 누수 점검', d: '매일 종료 후 확인 항목', q: '전시 기간 중 급배수 점검은?' },
      { i: 'users', t: '홀매니저실 연락처', d: '현장 기술지원 창구', q: '홀매니저실 연락처' },
      { i: 'phone', t: '부스 App 미리보기', d: '리드 수집·현장 요청·현장 AI', go: 'booth' },
      { i: 'building', t: '편의시설 위치', d: '의무실·물품보관소·휠체어 대여', q: '의무실이랑 물품보관소 어디야?' } ] }
  ];
  /* [SERVER] 서버가 있을 때의 홈 질문 카드: 소싱인마켓 2026 실제 질문(서버 연결판 lite/app.js 의 FLOWS_SRV 문구를 옮김, 2026-11-16).
     가상 행사 시나리오 질문(위 FLOWS)을 서버에 그대로 물으면 엉뚱한 답이 나오거나 보류돼서 바꿨다. 서버가 없으면 위 FLOWS 그대로. */
  var FLOWS_SRV = [
    { t: '서류 점검', i: 'check', cards: [
      { i: 'check', t: '독립부스 필수 서류', d: '부대시설 신청서·장치공사 신고서·자체시공 서류', q: '독립부스는 어떤 서류를 꼭 내야 하나요?' },
      { i: 'cal', t: '참가신청·잔금 마감 확인', d: '문서마다 다른 마감일은 고르지 않고 출처별로 보여줍니다', q: '일반 참가신청 마감일은 언제인가요?' },
      { i: 'doc', t: '출입증 수령', d: '언제 어디서 받는지', q: '출입증은 언제 어디서 받나요?' },
      { i: 'book', t: '보세 전시품 처리', d: '해외 반입 전시품의 전시 후 처리', q: '보세통관으로 전시품을 들여오면 전시가 끝난 뒤 어떻게 처리하나요?' } ] },
    { t: '규정 확인', i: 'book', cards: [
      { i: 'plug', t: '전기·인터넷 비용', d: '부대시설 공식 단가(VAT 별도)', q: '24시간 전기는 kW당 얼마인가요?' },
      { i: 'plug', t: '급배수 시공 규정', d: '코엑스 등록 협력업체만 시공', q: '급배수 공사는 아무 업체나 해도 되나요?' },
      { i: 'ruler', t: '조립부스 높이', d: '홈페이지와 매뉴얼이 달라 확정하지 않습니다', q: '조립부스 높이는 얼마인가요?' },
      { i: 'alert', t: '화재·정전 시 행동요령', d: '코엑스 비상 시 운영 매뉴얼', q: '전시장에서 화재가 나면 어디로 신고하나요?' } ] },
    { t: '반입·주차', i: 'truck', cards: [
      { i: 'truck', t: '화물차 무료주차 조건', d: '준비·철거 기간 1톤 이상 화물차 3시간', q: '화물차량 주차 할인은 어떻게 받나요?' },
      { i: 'map', t: '화물출입구 규격', d: '전시장 반입 차량 높이 기준', q: '전시장 화물출입구 규격은 얼마인가요?' },
      { i: 'truck', t: '철거 시간', d: '주요일정과 준비사항 표기가 다릅니다', q: '철거는 몇 시부터 할 수 있나요?' },
      { i: 'phone', t: '20시 이후 야간작업', d: '준비 기간 연장 작업 신청', q: '준비 기간에 20시 이후 야간작업을 하려면 어떻게 하나요?' } ] },
    { t: '현장 운영', i: 'phone', cards: [
      { i: 'doc', t: '공유기 사용 가능 여부', d: '부스 내 무선 공유기 규정', q: '부스에서 공유기를 써도 되나요?' },
      { i: 'building', t: '비상 연락처', d: '안전상황실·홀매니저실', q: '비상 시 코엑스 안전상황실 전화번호는?' },
      { i: 'check', t: '참관객 명단 제공', d: 'RF 시스템 신청 업체만', q: '참관객 명단(DB)을 받을 수 있나요?' },
      { i: 'alert', t: '타카·피스 사용', d: '기본부스 합판 규정', q: '타카 써도 돼요?' } ] }
  ];
  function composerHtml(id, ph) {
    return '<div class="composer"><div class="chips"><span class="chip on"># 이 전시회 매뉴얼</span><span class="chip on"># COEX 규정·시설</span><span class="chip">@ ' + esc(S.role === 'exhibitor' ? ex().hall : S.role === 'organizer' ? 'Hall C' : '전 홀') + '</span></div>'
      + '<label class="sr" for="' + id + '">질문</label><textarea id="' + id + '" rows="2" placeholder="' + esc(ph) + '"></textarea>'
      + '<div class="bar"><button class="icon-btn" style="width:30px;height:30px" data-act="attach" aria-label="파일 첨부">' + ic('clip') + '</button><span>문서 근거 · 쪽수 표시</span><span class="muted">· 확인 안 되면 확정하지 않음</span><button class="send" data-send="' + id + '" aria-label="보내기">' + ic('send', ' width="18" height="18"') + '</button></div></div>';
  }
  VIEWS_home = function () {
    var e = ex(), dd = days(e.open);
    var reqs = D.submissions.filter(function (s) { return s.req === 'required'; });
    var reqDone = reqs.filter(function (s) { return S.sub[s.id] === 'approved' || S.sub[s.id] === 'submitted'; }).length;
    var tasks = D.tasks.filter(function (t) { return !S.done[t.id]; }).sort(function (a, b) { return a.due < b.due ? -1 : 1; });
    var total = D.tasks.length, doneN = total - tasks.length;
    var week = tasks.filter(function (t) { return days(t.due) <= 7; }).length;
    /* 2026-11-16 결합판(Lite v2 홈): 인사·AI 입력창·시나리오 카드 삭제, D-day 맨 위, 왼쪽 달력 | 오른쪽 요약 숫자 + AI가 먼저 찾은 것. '미완료 할 일' 표는 빼고 '남은 할 일' 카드를 누르면 요약 창 */
    var h = '';
    h += '<section class="card"><div class="event"><div><div class="muted" style="font-size:12px">전시 개막까지</div><div class="dbig">' + (dd > 0 ? 'D-' + dd : dd === 0 ? 'D-DAY' : '개막 +' + (-dd)) + '</div><div class="muted tnum" style="font-size:12px">' + e.open.replace(/-/g, '.') + ' (수)</div></div>'
      + '<div style="min-width:0"><div class="row"><h2 style="font-size:18px">' + esc(e.name) + '</h2><span class="pill demo">데모</span><span class="pill ok">' + esc(e.status) + '</span></div>'
      + '<div class="ev-meta"><span>장소<b>코엑스 ' + esc(e.hall) + '</b></span><span>부스<b>' + esc(e.booth) + ' · ' + esc(e.boothSize) + '</b></span><span>설치<b class="tnum">' + e.install + '</b></span><span>전시<b class="tnum">' + e.show + '</b></span><span>철거<b class="tnum">' + e.teardown + '</b></span></div></div>'
      + '<a class="btn" href="#halls">' + ic('map') + e.hall + ' 도면 보기</a></div>'
      + '<div class="phases">' + e.phases.map(function (p) { return '<div class="phase ' + p.state + '"><i></i><b>' + p.name + '</b><span class="tnum">' + p.date + '</span></div>'; }).join('') + '</div></section>';

    var rej = D.submissions.filter(function (s) { return S.sub[s.id] === 'rejected'; }).length;
    var kTodo = '<button type="button" class="card kpi kpi-btn" data-act="todopop" aria-haspopup="dialog"><span class="k-l">남은 할 일 <span class="pill demo">데모</span></span><span class="k-v">' + tasks.length + ' <small>/ ' + total + '건</small></span>'
      + '<div class="bar-track"><div class="bar-fill" style="width:' + Math.round(doneN / Math.max(1, total) * 100) + '%"></div></div><span class="k-s">완료 ' + doneN + ' · 7일 내 마감 ' + week + ' · <span class="k-more">눌러서 요약 보기</span></span></button>';
    /* 2026-11-16: 반려가 있으면 '남은 할 일'처럼 눌러서 반려된 서류 요약을 본다 */
    var kReq = rej
      ? '<button type="button" class="card kpi kpi-btn" data-act="reqpop" aria-haspopup="dialog"><span class="k-l">필수 제출 서류</span><span class="k-v">' + reqDone + ' <small>/ ' + reqs.length + ' 완료</small></span>'
        + '<div class="bar-track"><div class="bar-fill" style="width:' + Math.round(reqDone / reqs.length * 100) + '%"></div></div><span class="k-s"><span style="color:var(--bad)">반려 ' + rej + '건</span> · <span class="k-more">눌러서 요약 보기</span></span></button>'
      : kpi('#submissions', '필수 제출 서류', reqDone, '/ ' + reqs.length + ' 완료', '마감 임박 1건', reqDone / reqs.length);
    /* [SERVER] 서버가 있으면 가상 제출 현황 대신 소싱인마켓 기준 필수 항목 수를 보여 준다. 낸 서류의 진행 상태는 제출·신청 관리에서(2026-11-28 G1) */
    if (EMB.on) kReq = '<a class="card kpi" href="#submissions"><span class="k-l">꼭 내야 하는 항목</span><span class="k-v">' + (SRV.judge && SRV.judge.summary ? SRV.judge.summary.required : '–') + ' <small>건 · 독립부스 기준</small></span><span class="k-s">소싱인마켓 공식 문서 기준 · 낸 서류 진행은 제출·신청 관리에서</span></a>';
    h += '<section class="grid g-main home-main"><div class="card"><div class="card-h">' + calHead(' 일정') + '<div class="row" style="gap:6px"><span class="pill acc">오늘 ' + md(D.today) + '</span><a class="btn sm" href="#schedule">세부 일정표 →</a></div></div><div class="card-b">' + calendar(calYM()[0], calYM()[1])
      + (EMB.on && SRV.sched ? '<div class="legend-row" style="margin-top:10px"><span><i style="background:var(--info-weak)"></i>소싱인마켓 공식 일정</span><span><i style="background:var(--bad-weak)"></i>문서마다 값이 다른 일정</span></div></div></div>' : '<div class="legend-row" style="margin-top:10px"><span><i style="background:var(--accent-weak)"></i>우리 회사</span><span><i style="background:var(--bad-weak)"></i>마감 임박</span><span><i style="background:var(--info-weak)"></i>주최사</span><span><i style="background:var(--ok-weak)"></i>코엑스</span></div></div></div>')
      + '<div class="home-side"><div class="grid g-2 kpi-pair">' + kTodo + kReq + '</div>'
      + (EMB.on ? aiFoundCard() : '<div class="card"><div class="card-h"><h2>AI가 먼저 찾은 것</h2><span class="tag">AI</span></div><div class="card-b" style="display:flex;flex-direction:column;gap:10px">'
      + '<details class="verdict need xpbox"><summary>' + ic('alert', ' width="18" height="18" style="color:var(--bad);flex:none"') + '<b>도면 수정본에 ' + precheckLine('sub-layout') + '가 남아 있어요</b></summary><div class="t-desc">통로 너비·벽면 이격거리·독립부스 색상 구분</div><a class="link-row" href="#check">제출 전 점검 결과 보기 →</a></details>'
      + '<details class="verdict xpbox"><summary>' + ic('truck', ' width="18" height="18" style="color:var(--accent);flex:none"') + '<b>HB-7 시연 장비 높이를 화물출입구와 비교해 보세요</b></summary><div class="t-desc">Hall C 북측 화물출입구 4개소는 모두 W 5.4m × H 5.0m입니다.</div><div>' + cite({ chunk: 'coex-dwg-hall-c-floor-2024#03-loading' }) + '</div></details>'

      + '</div></div>')
      + '</div></section>';
    return h;
  };
  function todoPopHtml() {
    var open = D.tasks.filter(function (t) { return !S.done[t.id]; }).sort(function (a, b) { return a.due < b.due ? -1 : 1; });
    return '<div class="pop-h"><b>미완료 할 일 ' + open.length + '건</b><button class="icon-btn" data-act="popclose" aria-label="닫기">' + ic('x') + '</button></div>'
      + '<div class="pop-list">' + (open.length ? open.slice(0, 6).map(function (t) { return '<div class="sum-row"><span class="sum-t">' + esc(t.title) + '</span><span class="sum-d tnum muted">' + md(t.due) + '</span>' + ddayHtml(t.due) + '</div>'; }).join('') : '<p class="muted">남은 할 일이 없어요.</p>') + '</div>'
      + '<a class="btn primary sm" href="#schedule" style="margin-top:10px;width:100%;justify-content:center">상세 내용 보기 · 세부 일정표 →</a>';
  }
  function reqPopHtml() {
    var L = D.submissions.filter(function (x) { return S.sub[x.id] === 'rejected'; }).sort(function (a, b) { return a.due < b.due ? -1 : 1; });
    return '<div class="pop-h"><b>반려된 서류 ' + L.length + '건</b><button class="icon-btn" data-act="popclose" aria-label="닫기">' + ic('x') + '</button></div>'
      + '<div class="pop-list">' + (L.length ? L.map(function (x) {
        return '<div class="sum-row"><span class="sum-t">' + esc(x.title) + '</span><span class="sum-d tnum muted">' + md(x.due) + '</span>' + ddayHtml(x.due) + '</div>'
          + (x.reject ? '<div class="sum-why"><b>반려 사유' + (x.rejectDate ? ' · ' + esc(x.rejectDate) : '') + '</b> ' + esc(x.reject) + '</div>' : '');
      }).join('') : '<p class="muted">반려된 서류가 없어요.</p>') + '</div>'
      + '<a class="btn primary sm" href="#submissions" style="margin-top:10px;width:100%;justify-content:center">상세 내용 보기 · 제출·신청 관리 →</a>';
  }
  /* 2026-11-16: 제출 전 점검 결과를 세는 기준을 한 곳에 — 대시보드와 점검 화면이 같은 숫자를 쓴다(고칠 항목 = ✕, 확인 필요 = △) */
  function precheckCount(id) {
    var pc = D.precheck[id] || { items: [] };
    return { bad: pc.items.filter(function (i) { return i.ok === false; }).length, warn: pc.items.filter(function (i) { return i.ok !== true && i.ok !== false; }).length };
  }
  /* [SERVER] 대시보드 'AI가 먼저 찾은 것' — 서버가 소싱인마켓 공식 문서에서 실제로 찾은 것(조건별 필수 항목·문서마다 다른 값)과 질문 입력란 */
  function aiFoundCard() {
    var j = SRV.judge, C = SRV.conf, h = '<div class="card ai-found"><div class="card-h"><h2>AI가 먼저 찾은 것</h2><span class="tag">AI · 공식 문서 기준</span></div><div class="card-b" style="display:flex;flex-direction:column;gap:10px">'
      + '<form class="ai-ask" data-aiask><label class="sr" for="ai-ask-q">AI에게 질문</label><input id="ai-ask-q" type="text" placeholder="소싱인마켓 준비, 무엇이든 물어보세요" autocomplete="off"><button class="btn primary sm" type="submit">' + ic('send', ' width="14" height="14"') + '묻기</button></form>';
    if (!j && !C) h += '<p class="muted" style="font-size:12.5px;margin:0">공식 문서에서 찾는 중이에요…</p>';
    if (j && j.summary) {
      var req = (j.items || []).filter(function (x) { return x.judgement === '필수' || /해당\)/.test(x.judgement); });
      h += '<details class="verdict xpbox" open><summary>' + ic('check', ' width="18" height="18" style="color:var(--accent);flex:none"') + '<b>독립부스 기준 꼭 내야 하는 항목 ' + j.summary.required + '가지</b></summary><div class="t-desc">' + req.map(function (x) { return esc(x.name); }).join(' · ') + '</div>'
        + (j.summary.pending ? '<div class="t-desc">조건(위험물·중량물·보세 등)에 따라 ' + j.summary.pending + '가지가 더 생길 수 있어요. 낸 서류의 진행 상태는 제출·신청 관리에서 볼 수 있어요.</div>' : '')
        + '<div class="follow"><button data-q="독립부스는 뭘 내야 해요?">근거와 함께 보기</button></div></details>';
    }
    if (C && C.length) {
      h += '<details class="verdict need xpbox" open><summary>' + ic('alert', ' width="18" height="18" style="color:var(--bad);flex:none"') + '<b>공식 문서마다 값이 다른 항목 ' + C.length + '건 — 사무국 확인 필요</b></summary>'
        + '<ul class="ai-diff">' + C.filter(function (c) { return /잔금 납부|합판|부대시설 신청·수정/.test(c.topic); }).slice(0, 3).map(function (c) { return '<li><span>' + esc(c.topic) + '</span><b class="tnum">' + confVals(c).map(function (v) { return esc(String(v).replace(/\(.*?\)/g, '').trim()); }).join(' / ') + '</b></li>'; }).join('') + '</ul>'
        + '<div class="follow"><button data-q="잔금은 언제까지 내요?">잔금 마감 묻기</button><button data-q="부대시설 신청은 언제까지 해요?">부대시설 기한 묻기</button></div></details>';
    }
    return h + '</div></div>';
  }
  function precheckLine(id) { var c = precheckCount(id); return [c.bad ? '고칠 항목 ' + c.bad + '개' : '', c.warn ? '확인 필요 ' + c.warn + '개' : ''].filter(Boolean).join(' · '); }
  /* 위쪽 알림 아이콘 옆 '계정 상태' 단추(참가사만). 누르면 참가 신청 전 / 신청 승인 완료를 고르는 작은 창 */
  function acctBtn() {
    var b = $('#acct-btn'), noti = document.querySelector('.topbar [data-act="noti"]');
    if (!b && noti) { b = document.createElement('button'); b.type = 'button'; b.id = 'acct-btn'; b.className = 'acct-btn'; b.setAttribute('data-act', 'acctpop'); b.setAttribute('aria-haspopup', 'dialog'); noti.parentNode.insertBefore(b, noti); }
    if (!b) return;
    b.hidden = S.role !== 'exhibitor';
    b.innerHTML = '<span class="acct-l">계정 상태</span><b>' + (isPre() ? '참가 신청 전' : '신청 승인 완료') + '</b>' + ic('chev', ' width="14" height="14"');
  }
  /* 2026-11-16: 주최사 공지를 위쪽 화면 이름 옆에 한 줄 배너로 — 여러 개면 4초마다 하나씩 넘어감(올리면 멈춤, 누르면 알림 창). 참가 승인된 참가사만 */
  var ntTimer = null, ntIdx = 0;
  function orgNotices() { return allNotices().filter(function (n) { return n.from === '주최사'; }); }
  function noticeBar() {
    var b = $('#nt-bar'), crumb = $('#crumb'), L = orgNotices();
    if (!b && crumb) { b = document.createElement('button'); b.type = 'button'; b.id = 'nt-bar'; b.className = 'nt-bar'; b.setAttribute('data-act', 'ntbar'); crumb.parentNode.insertBefore(b, crumb.nextSibling);
      b.addEventListener('mouseenter', function () { b._hold = true; }); b.addEventListener('mouseleave', function () { b._hold = false; });
      b.addEventListener('focus', function () { b._hold = true; }); b.addEventListener('blur', function () { b._hold = false; }); }
    if (!b) return;
    var show = S.role === 'exhibitor' && !isPre() && L.length > 0;
    b.hidden = !show; if (ntTimer) { clearInterval(ntTimer); ntTimer = null; }
    if (!show) return;
    var paint = function () {
      var n = L[ntIdx % L.length];
      b.setAttribute('aria-label', '주최사 공지 ' + (ntIdx % L.length + 1) + ' / ' + L.length + ': ' + n.title);
      b.innerHTML = '<span class="nt-tag">주최사 공지' + (EMB.on ? ' · 데모' : '') + '</span><span class="nt-view"><span class="nt-line">' + (n.isNew ? '<i class="nt-new">NEW</i>' : '') + '<span class="nt-t">' + esc(n.title) + '</span><span class="nt-d tnum">' + esc(n.date || '') + '</span></span></span>' + (L.length > 1 ? '<span class="nt-n tnum">' + (ntIdx % L.length + 1) + ' / ' + L.length + '</span>' : '');
    };
    if (ntIdx >= L.length) ntIdx = 0;
    paint();
    if (L.length > 1) ntTimer = setInterval(function () { if (b._hold || b.hidden || document.hidden) return; ntIdx = (ntIdx + 1) % L.length; paint(); }, 4000);
  }
  function acctPopHtml() {
    var row = function (m, t, d) { var on = (m === 'pre') === isPre(); return '<button type="button" class="acct-opt' + (on ? ' on' : '') + '" data-mode="' + m + '" aria-pressed="' + on + '"><span><b>' + t + '</b><small>' + d + '</small></span>' + (on ? ic('check', ' width="16" height="16"') : '') + '</button>'; };
    return '<div class="pop-h"><b>데모 계정 상태</b><button class="icon-btn" data-act="popclose" aria-label="닫기">' + ic('x') + '</button></div>'
      + '<div class="acct-list">' + row('pre', '참가 신청 전', esc(D.exhibitions.pre.name)) + row('approved', '신청 승인 완료', esc(D.exhibitions.approved.name)) + '</div>'
      + '<div class="muted" style="font-size:12px;padding:6px 6px 2px">데모용 전환이에요 · 기준 ' + md(D.today) + '</div>';
  }
  function kpi(href, l, v, small, sub, ratio, ai) {
    return '<a class="card kpi" href="' + href + '"><span class="k-l">' + l + (ai ? ' <span class="tag">AI</span>' : '') + '</span><span class="k-v">' + v + ' <small>' + small + '</small></span>'
      + (ratio != null ? '<div class="bar-track"><div class="bar-fill" style="width:' + Math.round(ratio * 100) + '%"></div></div>' : '') + '<span class="k-s">' + sub + '</span></a>';
  }
  var VIEWS_home;

  /* ---------- 화면: 참가 신청 준비 (신청 전 모드) ---------- */
  var preOpen = false;      /* 체크리스트 '더보기'로 펼쳤는지(이 화면에 있는 동안만) */
  function fitPre() {
    var L = $('#pre-list'), B = $('#pre-more'); if (!L || !B) return;
    var sec = L.closest('.apply-main');
    L.style.flex = ''; L.style.height = '';
    if (preOpen) { B.hidden = false; B.textContent = '접기'; sec.classList.remove('pre-clip'); }
    else {
      var K = [].slice.call(L.children), fit = K.filter(function (x) { return x.offsetTop + x.offsetHeight <= L.clientHeight + 1; }), n = K.length - fit.length;   /* 다 보이는 항목 / 안 보이는 항목 수 */
      if (n && fit.length) { var last = fit[fit.length - 1]; L.style.flex = '0 0 auto'; L.style.height = (last.offsetTop + last.offsetHeight) + 'px'; }   /* 항목이 반만 잘려 보이지 않게, 다 보이는 항목까지만 보이고 남는 높이는 '더보기' 위 여백으로 */
      sec.classList.toggle('pre-clip', n > 0); B.hidden = !n; B.textContent = '더보기 · ' + n + '개 더';
    }
    B.onclick = function () { preOpen = !preOpen; soft(); };
  }
  window.addEventListener('resize', function () { if ($('#pre-list')) fitPre(); });
  function viewApply() {
    var e = ex(), items = D.preChecklist, req = items.filter(function (i) { return i.req; });
    var reqDone = req.filter(function (i) { return S.pre[i.id]; }).length, all = reqDone === req.length;
    var h = '<div class="page-h"><div><h1>참가 신청 준비</h1><p>' + esc(e.name) + ' · 신청 마감 ' + md(e.applyDue) + ' ' + ddayHtml(e.applyDue).replace('class="dday', 'class="dday') + '</p></div>'
      + '<button class="btn primary" id="apply-submit"' + (all ? '' : ' disabled style="opacity:.5;cursor:not-allowed"') + '>' + ic('send') + '신청서 제출</button></div>';
    h += '<section class="hero" style="padding:24px 20px"><h1 style="font-size:19px">신청 전에도 물어볼 수 있어요</h1>' + composerHtml('home-q', '예) Hall A 화물출입구 높이가 어떻게 돼?')
      + (EMB.on ? '' : '<div class="follow" style="justify-content:center"><button data-q="Hall A 분할 사용 가능해?">Hall A 분할 사용 가능해?</button><button data-q="코엑스 정기대관 절차 알려줘">정기대관 절차</button><button data-q="Hall A 화물출입구 크기는?">Hall A 화물출입구</button></div>') + '</section>';   /* [SERVER] 서버 연결 시 가상 시나리오 질문 버튼은 숨긴다(실제 챗봇은 소싱인마켓 문서로 답한다) */
    /* 2026-11-23 팀 피드백: 체크리스트만 길게 늘어나 옆 '신청 마감 캘린더'와 아래 끝이 안 맞던 것 → 넓은 화면에서는 오른쪽 카드 높이에 맞추고, 넘치는 항목은 '더보기'로 */
    h += '<section class="grid g-main apply-main' + (preOpen ? ' pre-open' : '') + '"><div class="card"><div class="card-h"><h2>신청 서류 체크리스트</h2><span class="muted tnum">필수 ' + reqDone + ' / ' + req.length + '</span></div><div class="card-b"><div class="bar-track" style="margin-bottom:8px"><div class="bar-fill" style="width:' + Math.round(reqDone / req.length * 100) + '%"></div></div><div class="pre-list" id="pre-list">'
      + items.map(function (i) {
        return '<label class="todo' + (S.pre[i.id] ? ' done' : '') + '"><input type="checkbox" id="pre-' + i.id + '" data-pre="' + i.id + '"' + (S.pre[i.id] ? ' checked' : '') + '><div class="tx"><div class="t-title">' + esc(i.title) + ' ' + (i.req ? '<span class="pill acc">필수</span>' : '<span class="pill">선택</span>') + '</div><div class="t-desc">' + esc(i.desc) + '</div><div style="margin-top:6px">' + cite(i.src) + '</div></div></label>';
      }).join('') + '</div><button type="button" class="pre-more" id="pre-more" hidden></button>' + (all ? '' : '<p class="muted" style="font-size:12.5px;margin:10px 0 0">필수 항목을 모두 체크하면 신청서를 제출할 수 있어요.</p>') + '</div></div>'
      + '<div class="card"><div class="card-h"><h2>신청 마감 캘린더</h2></div><div class="card-b" style="display:flex;flex-direction:column;gap:10px">'
      + D.preCalendar.map(function (c) { return '<div style="display:flex;gap:12px;align-items:center"><div class="tnum" style="font-weight:700;width:44px">' + md(c.date) + '</div><div style="flex:1">' + esc(c.title) + '</div>' + ddayHtml(c.date) + '</div>'; }).join('')
      + '<div class="verdict" style="margin-top:6px">' + ic('map', ' width="18" height="18" style="color:var(--accent);flex:none;margin-top:2px"') + '<div><b>희망 위치를 고르기 전에 Hall A 도면을 보세요</b><div class="t-desc">A1~A4 구역은 각 2,592㎡입니다. 분할 대관 가능 여부는 확인이 필요해요.</div><a class="link-row" href="#halls">Hall A 도면 →</a></div></div></div></div></section>';
    return h;
  }

  /* ---------- 화면: 공지사항 (2026-11-23 팀 피드백) ----------
     참가사: 왼쪽 메뉴 '공지사항'에서 보낸 곳별로 나눠 보고, 읽음·안 읽음, 중요 표시, 최신순, '할 일로 보내기'(세부 일정표 체크리스트에 추가).
     주최사: '공지 쓰기'에서 쓴 공지는 업무 상태 공유(notes)로 참가사 화면에 뜬다. 맨 위 한 줄 배너는 그대로 둔다. */
  var ntFrom = 'all', ntUnread = false;
  function ntDate(n) { return n.at || ('2026-' + String(n.date || '').replace('.', '-')); }
  function allNotices() {
    var L = (S.notes || []).map(function (n) { return Object.assign({ from: '주최사', mine: true }, n); })
      .concat((D.notices || []).map(function (n, i) { return Object.assign({ id: 'nt' + i }, n); }));
    return L.sort(function (a, b) { return ntDate(a) < ntDate(b) ? 1 : ntDate(a) > ntDate(b) ? -1 : 0; });
  }
  function ntTaskId(n) { return 'ntt-' + n.id; }
  function ntMerge() { Object.keys(S.ntTasks || {}).forEach(function (k) { if (!D.tasks.some(function (t) { return t.id === k; })) D.tasks.push(S.ntTasks[k]); }); }
  function ntItem(n, org) {
    var rd = !!S.notiRead[n.id], inTask = D.tasks.some(function (t) { return t.id === ntTaskId(n); });
    return '<article class="nt-item' + (rd || org ? '' : ' unread') + (n.imp ? ' imp' : '') + '"><div class="nt-item-h">' + (rd || org ? '' : '<i class="nt-dot" title="안 읽음"></i>')
      + '<span class="pill ' + (n.from === '주최사' ? 'acc' : n.from === '코엑스' ? '' : 'warn') + '">' + esc(n.from) + '</span>' + (n.imp ? '<span class="pill bad">중요</span>' : '')
      + '<b class="nt-title">' + esc(n.title) + '</b><span class="muted tnum nt-date">' + esc(n.date || '') + '</span></div>'
      + (n.body ? '<p class="nt-body">' + esc(n.body) + '</p>' : '')
      + '<div class="nt-act">' + (n.due ? '<span class="muted tnum" style="font-size:12.5px">기한 ' + md(n.due) + '</span>' : '') + (n.src ? cite(n.src) : '') + '<span class="grow"></span>'
      + (org ? (n.mine ? '<button class="btn sm" data-ntdel="' + esc(n.id) + '">삭제</button>' : '<span class="muted" style="font-size:12px">이전에 보낸 공지</span>')
        : '<button class="btn sm" data-ntread="' + esc(n.id) + '">' + (rd ? '안 읽음으로' : '읽음 표시') + '</button>'
        + (inTask ? '<a class="btn sm" href="#schedule">' + ic('check', ' width="14" height="14"') + '할 일에 있어요</a>' : '<button class="btn sm primary" data-nttask="' + esc(n.id) + '">' + ic('plus', ' width="14" height="14"') + '할 일로 보내기</button>'))
      + '</div></article>';
  }
  function viewNotices() {
    var all = allNotices(), from = ['주최사', '코엑스', '운영사'];
    var L = all.filter(function (n) { return (ntFrom === 'all' || n.from === ntFrom) && (!ntUnread || !S.notiRead[n.id]); });
    var un = all.filter(function (n) { return !S.notiRead[n.id]; }).length;
    return '<div class="page-h"><div><h1>공지사항</h1><p>주최사·코엑스·운영사가 보낸 공지를 최신순으로 모았어요. 할 일이 생기는 공지는 \'할 일로 보내기\'를 누르면 세부 일정표 체크리스트에 들어가요.</p></div>'
      + (un ? '<button class="btn" data-ntall="1">' + ic('check', ' width="14" height="14"') + '모두 읽음</button>' : '') + '</div>'
      + '<div class="card"><div class="card-b"><div class="row" style="justify-content:space-between;flex-wrap:wrap;gap:8px"><div class="filters">'
      + [['all', '전체', all.length]].concat(from.map(function (f) { return [f, f, all.filter(function (n) { return n.from === f; }).length]; })).map(function (x) { return '<button data-ntf="' + x[0] + '" class="' + (ntFrom === x[0] ? 'on' : '') + '">' + x[1] + '<em class="tnum">' + x[2] + '</em></button>'; }).join('')
      + '</div><div class="filters"><button data-ntun="1" class="' + (ntUnread ? 'on' : '') + '" aria-pressed="' + ntUnread + '">안 읽음만<em class="tnum">' + un + '</em></button></div></div></div>'
      + '<div class="nt-list">' + (L.length ? L.map(function (n) { return ntItem(n); }).join('') : emptyState('bell', '해당하는 공지가 없어요', '', ['<button class="btn sm" data-ntf="all">전체 보기</button>'])) + '</div></div>';
  }
  function viewOrgNotices() {
    var mine = (S.notes || []).slice().sort(function (a, b) { return a.at < b.at ? 1 : -1; }), old = (D.notices || []).map(function (n, i) { return Object.assign({ id: 'nt' + i }, n); }).filter(function (n) { return n.from === '주최사'; });
    return '<div class="page-h"><div><h1>공지 쓰기</h1><p>여기서 보낸 공지는 참가사 화면의 \'공지사항\' 메뉴와 맨 위 공지 배너, 알림(종)에 바로 떠요.</p></div></div>'
      + '<section class="grid g-main"><form class="card" data-ntform><div class="card-h"><h2>새 공지</h2><span class="muted" style="font-size:12.5px">받는 곳 · 소싱인마켓 2026 참가사 전체</span></div><div class="card-b nt-form">'
      + '<label>제목<input name="title" maxlength="80" required placeholder="예) 설치 2일차 반입 시간 변경"></label>'
      + '<label>내용<textarea name="body" rows="5" maxlength="600" placeholder="참가사가 알아야 할 내용과 해야 할 일을 적어 주세요"></textarea></label>'
      + '<div class="row" style="gap:16px;flex-wrap:wrap"><label class="row nt-chk"><input type="checkbox" name="imp"> 중요 공지</label><label class="row nt-chk">할 일 기한(선택)<input type="date" name="due"></label></div>'
      + '<div class="row" style="justify-content:flex-end"><button class="btn primary" type="submit">' + ic('send', ' width="14" height="14"') + '공지 보내기</button></div></div></form>'
      + '<div class="card"><div class="card-h"><h2>보낸 공지</h2><span class="muted tnum" style="font-size:12.5px">' + (mine.length + old.length) + '건</span></div><div class="card-b nt-list">'
      + mine.concat(old).map(function (n) { return ntItem(Object.assign({ from: '주최사' }, n), true); }).join('') + '</div></div></section>';
  }

  /* ---------- 화면: 세부 일정표 ---------- */
  /* [SERVER] 2026-11-17: 소싱인마켓 공식 일정 — 서버의 /api/schedule(매뉴얼 '전시회 주요일정'의 날짜·시간과 인용문). 문서마다 다른 값은 고르지 않고 함께 보여 준다 */
  function schedMine() { var b = (S.subCond || {}).booth || '독립'; return (SRV.sched || []).filter(function (x) { return !x.booths || x.booths.indexOf(b) >= 0; }); }
  function realDay() { return D.today; }   /* 2026-11-23: 실제 오늘 대신 시연 기준일(data/demo.js) — 화면과 챗봇이 같은 날을 본다 */   /* 공식 일정의 '지난 일정'은 실제 오늘(한국 시간)로 판단한다 — 챗봇과 같은 기준. 2026-11-17부터 화면 기준일(D.today)도 실제 오늘이다 */
  function schedOfficialHtml() {
    if (!SRV.sched) return '<div class="card"><div class="card-b"><p class="muted" style="margin:0">공식 일정을 불러오는 중이에요…</p></div></div>';
    var b = (S.subCond || {}).booth || '독립', L = schedMine(), other = SRV.sched.length - L.length, now = realDay();
    return '<div class="card"><div class="card-h"><h2>소싱인마켓 2026 공식 일정</h2><span class="muted" style="font-size:12.5px">부스 유형 <b>' + esc(b) + '</b> 기준 · 참가기업 매뉴얼 「전시회 주요일정」</span></div>'
      + '<div class="table-wrap"><table class="stack"><thead><tr><th>날짜</th><th>시간</th><th>일정</th><th>구분</th><th>비고</th><th>근거</th></tr></thead><tbody>'
      + L.map(function (x) {
        var past = (x.end || x.date) < now;
        return '<tr' + (past ? ' class="sch-past"' : '') + '><td data-l="날짜" class="tnum" style="white-space:nowrap"><b>' + md(x.date) + (x.end && x.end !== x.date ? ' ~ ' + md(x.end) : '') + '</b>' + (past ? '<div class="t-desc">지난 일정</div>' : '') + '</td><td data-l="시간" class="tnum" style="font-size:12.5px">' + esc(x.time || '—') + '</td>'
          + '<td data-l="일정"><div class="t-title">' + esc(x.title) + '</div></td><td data-l="구분"><span class="pill">' + esc(x.group) + '</span></td>'
          + '<td data-l="비고" style="font-size:12.5px">' + (x.conflict ? '<span class="pill warn">문서마다 달라요</span> <span class="tnum">' + x.conflict.values.map(function (v) { return esc(String(v).replace(/\(.*?\)/g, '').trim()); }).join(' / ') + '</span>' + (x.note ? '<div class="t-desc">' + esc(x.note) + '</div>' : '') : esc(x.note || '')) + '</td>'
          + '<td data-l="근거">' + (x.source ? '<button class="btn sm" data-schev="' + x.id + '">원문</button>' : '<span class="muted" style="font-size:12px">행사 기간</span>') + '</td></tr>'; }).join('')
      + '</tbody></table></div><div class="card-b muted" style="font-size:12.5px;border-top:1px solid var(--line)">날짜와 시간은 공식 문서에 적힌 그대로예요. \'지난 일정\' 표시는 시연 기준일(' + md(now) + ') 기준이에요. 문서마다 값이 다른 항목은 하나를 고르지 않았으니 사무국에 확인하세요.' + (other ? ' 다른 부스 유형의 일정 ' + other + '건은 숨겼어요(부스 유형은 제출·신청 관리에서 바꿔요).' : '') + '</div></div>';
  }
  /* 2026-11-23 팀 피드백: 세부 일정표를 한 칸 안에서 전환한다.
     · 머리의 전환 버튼 [달력 | 공식 일정 표 | 우리 회사 할 일] — 따로 있던 '공식 일정 표로 보기' 칸을 없앰. .ics·노션 복사는 어느 보기에서나 보인다.
     · 우리 회사 할 일 = 제출·신청 관리의 1·2·3 단계 버튼 모양으로 업무 종류(카테고리)를 전환. 순서가 아니라 종류라서 화살표 없이 번호만.
     · 달력에서 날짜를 누르면 그날 마감인 할 일만 보여 준다(대시보드 달력에서 눌러도 여기로 온다). */
  var schedView = 'cal', schedCat = 'all', schedDay = null;
  function schedOfficialLocal() {
    var L = (D.officialRanges || []).map(function (x) { return { date: x.date, end: x.end, title: x.title, who: x.who }; })
      .concat((D.calendarEvents || []).filter(function (c) { return !(D.officialRanges || []).some(function (r) { return r.date === c.date && r.who === c.who; }); }));
    L.sort(function (a, b) { return a.date < b.date ? -1 : 1; });
    var WHO = { host: '주최사', site: '코엑스', coex: '코엑스' };
    return '<div class="table-wrap"><table class="stack"><thead><tr><th>날짜</th><th>일정</th><th>보낸 곳</th></tr></thead><tbody>' + L.map(function (x) {
      return '<tr><td data-l="날짜" class="tnum" style="white-space:nowrap"><b>' + md(x.date) + (x.end && x.end !== x.date ? ' ~ ' + md(x.end) : '') + '</b></td><td data-l="일정"><div class="t-title">' + esc(x.title) + '</div></td><td data-l="보낸 곳"><span class="pill">' + esc(WHO[x.who] || x.who || '공식') + '</span></td></tr>'; }).join('') + '</tbody></table></div>';
  }
  function schedCats(list) {
    var order = [], by = {};
    list.forEach(function (t) { var c = t.cat || '기타'; if (!by[c]) { by[c] = []; order.push(c); } by[c].push(t); });
    return order.map(function (c) { return { c: c, all: by[c], open: by[c].filter(function (t) { return !S.done[t.id]; }) }; });
  }
  function viewSchedule() {
    var list = D.tasks.slice().sort(function (a, b) { return a.due < b.due ? -1 : 1; });
    var openAll = list.filter(function (t) { return !S.done[t.id]; }), cats = schedCats(list);
    if (schedCat !== 'all' && !cats.some(function (x) { return x.c === schedCat; })) schedCat = 'all';
    var views = [['cal', 'cal', '달력'], ['table', 'doc', '공식 일정 표'], ['tasks', 'check', '우리 회사 할 일', openAll.length]];
    var h = '<div class="page-h"><div><h1>세부 일정표</h1><p>달력·공식 일정 표·우리 회사 할 일을 위 버튼으로 바꿔 봐요. 달력에서 날짜를 누르면 그날 할 일만 보여요.</p></div></div>';
    h += '<div class="card sched-card"><div class="card-h sched-h"><div class="seg sched-v" role="tablist" aria-label="보기 전환">' + views.map(function (v) {
      return '<button role="tab" data-sv="' + v[0] + '" class="' + (schedView === v[0] ? 'on' : '') + '" aria-selected="' + (schedView === v[0]) + '">' + ic(v[1], ' width="15" height="15"') + v[2] + (v[3] != null ? '<em class="tnum">' + v[3] + '</em>' : '') + '</button>'; }).join('') + '</div>'
      + '<div class="row cal-tools">' + (schedView === 'cal' ? '<div class="seg cal-f" role="group" aria-label="달력에 보일 일정"><button data-calf="co" class="' + (CAL_SHOW.co ? 'on' : '') + '" aria-pressed="' + CAL_SHOW.co + '"><i class="sw co"></i>우리 회사 할 일</button><button data-calf="off" class="' + (CAL_SHOW.off ? 'on' : '') + '" aria-pressed="' + CAL_SHOW.off + '"><i class="sw off"></i>공식 일정</button></div>' : '')
      + '<span class="pill acc">오늘 ' + md(D.today) + '</span>'
      + '<button class="btn sm" data-act="ics" title="구글·아웃룩·애플 캘린더에서 가져오기">' + ic('cal', ' width="14" height="14"') + '.ics</button><button class="btn sm" data-act="mdcopy">' + ic('doc', ' width="14" height="14"') + '노션 복사</button></div></div>';
    if (schedView === 'cal') {
      h += '<div class="card-b"><div class="row" style="justify-content:space-between;margin-bottom:10px">' + calHead('') + '<span class="muted" style="font-size:12.5px">날짜를 누르면 그날 할 일을 볼 수 있어요</span></div>' + calendar(calYM()[0], calYM()[1])
        + '<div class="legend" style="margin-top:10px"><span><i style="background:var(--accent-weak)"></i>우리 회사 할 일</span><span><i style="background:var(--bad-weak)"></i>마감 임박·지남</span><span><i style="background:var(--warn-weak)"></i>공식 기간(설치·전시·철거)</span><span><i style="background:var(--info-weak)"></i>주최사</span><span><i style="background:var(--ok-weak)"></i>코엑스</span><span><i class="ovl-key"></i>겹치는 날</span></div></div>';
    } else if (schedView === 'table') {
      h += EMB.on ? schedOfficialHtml().replace(/^<div class="card">/, '<div class="sched-tbl">') : schedOfficialLocal();
    } else {
      var src = list.filter(function (t) { return schedCat === 'all' || (t.cat || '기타') === schedCat; });
      if (schedDay) src = src.filter(function (t) { return t.due === schedDay; });
      var open = src.filter(function (t) { return !S.done[t.id]; }), done = src.filter(function (t) { return S.done[t.id]; });
      if (schedFilter === 'mine') open = open.filter(function (t) { return t.owner === D.user.name; });
      if (schedFilter === 'week') open = open.filter(function (t) { return days(t.due) <= 7; });
      h += '<div class="card-b"><ol class="sub-steps cat-steps" aria-label="할 일 종류">'
        + [{ c: 'all', all: list, open: openAll, n: '전체' }].concat(cats.map(function (x, i) { return Object.assign({ n: String(i + 1) }, x); })).map(function (x) {
          var on = schedCat === x.c, dn = x.all.length - x.open.length;
          return '<li class="' + (on ? 'on' : '') + (x.all.length && !x.open.length ? ' ok' : '') + '"><button type="button" data-scat="' + esc(x.c) + '"' + (on ? ' aria-current="true"' : '') + '><span class="n">' + (x.c === 'all' ? '≡' : x.all.length && !x.open.length ? '✓' : x.n) + '</span><span class="tx"><b>' + (x.c === 'all' ? '전체' : esc(x.c)) + '</b><small class="tnum">' + dn + ' / ' + x.all.length + ' 완료' + (x.open.length ? ' · ' + md(x.open[0].due) + '~' : '') + '</small></span></button></li>'; }).join('') + '</ol>'
        + '<div class="row" style="justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:12px"><div class="filters">' + [['all', '담당자 전체'], ['mine', '내 담당'], ['week', '7일 내 마감']].map(function (x) { return '<button data-sf="' + x[0] + '" class="' + (schedFilter === x[0] ? 'on' : '') + '">' + x[1] + '</button>'; }).join('') + '</div>'
        + (schedDay ? '<button class="btn sm day-chip" data-sday="">' + ic('cal', ' width="14" height="14"') + md(schedDay) + ' 마감만 보는 중 · 해제 ✕</button>' : '<span class="muted" style="font-size:12.5px">주최사·코엑스 일정 제외 · 체크하면 대시보드와 달력에 바로 반영돼요</span>') + '</div>'
        + (open.length ? todoGroups(open, list) : emptyState('check', schedDay ? md(schedDay) + '에 마감인 할 일이 없어요' : '조건에 맞는 할 일이 없어요', '모두 끝냈거나 다른 담당자의 일이에요.', ['<button class="btn sm" data-sday="" data-sf="all">전체 보기</button>']))
        + (done.length ? '<div class="nav-h" style="padding-left:0">완료 ' + done.length + '</div>' + done.map(todoRow).join('') : '') + '</div>';
    }
    return h + '</div>';
  }
  /* 2026-11-19 외부 연동 1단계(로그인 없이, 버튼은 세부 일정표 달력 머리): 남은 할 일을 내 캘린더 파일(.ics)로, 노션에 붙여넣을 체크리스트로.
     .ics는 구글 캘린더·아웃룩·애플 캘린더 모두 가져오기 가능. 계정 연결(OAuth)은 2단계. */
  function openTasks() { return D.tasks.filter(function (t) { return !S.done[t.id] && t.due; }).sort(function (a, b) { return a.due < b.due ? -1 : 1; }); }
  function icsFile() {
    var e = ex(), pad = function (n) { return (n < 10 ? '0' : '') + n; }, stamp = new Date(), ds = stamp.getUTCFullYear() + pad(stamp.getUTCMonth() + 1) + pad(stamp.getUTCDate()) + 'T' + pad(stamp.getUTCHours()) + pad(stamp.getUTCMinutes()) + '00Z';
    var esc2 = function (t) { return String(t || '').replace(/\\/g, '\\\\').replace(/;/g, '\;').replace(/,/g, '\\,').replace(/\n/g, '\\n'); };
    var day = function (iso) { return iso.replace(/-/g, ''); }, next = function (iso) { var d = new Date(iso + 'T00:00:00'); d.setDate(d.getDate() + 1); return d.getFullYear() + pad(d.getMonth() + 1) + pad(d.getDate()); };
    var L = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//ED:ITION//KO', 'CALSCALE:GREGORIAN', 'X-WR-CALNAME:' + esc2(e.name + ' 준비')];
    openTasks().forEach(function (t) {
      L.push('BEGIN:VEVENT', 'UID:' + t.id + '-' + e.id + '@expo-desk', 'DTSTAMP:' + ds, 'DTSTART;VALUE=DATE:' + day(t.due), 'DTEND;VALUE=DATE:' + next(t.due),
        'SUMMARY:' + esc2('[마감] ' + t.title), 'DESCRIPTION:' + esc2((t.desc || '') + (t.owner ? '\n담당: ' + t.owner : '') + (t.src && t.src.label ? '\n근거: ' + t.src.label : '') + '\nED:ITION에서 보냄'),
        'BEGIN:VALARM', 'TRIGGER:-P1D', 'ACTION:DISPLAY', 'DESCRIPTION:' + esc2('내일 마감: ' + t.title), 'END:VALARM', 'END:VEVENT');
    });
    L.push('END:VCALENDAR');
    return L.join('\r\n');
  }
  function tasksMd() {
    var e = ex();
    return '## ' + e.name + ' 준비 체크리스트\n\n' + openTasks().map(function (t) { return '- [ ] ' + t.title + ' — 마감 ' + md(t.due) + (t.owner ? ' · ' + t.owner : '') + (t.src && t.src.label ? ' · 근거 ' + t.src.label : ''); }).join('\n') + '\n\n_ED:ITION에서 ' + md(D.today) + ' 기준으로 복사_\n';
  }
  /* 2026-11-16: 체크리스트를 담당자·날짜 한 줄이 아니라 '무슨 일인지'(큰 범주)로 묶는다.
     묶음 제목 줄에 진행(끝낸 수 / 전체)과 가장 급한 마감을 보여 주고, 급한 묶음이 위로 온다. 묶음 안은 마감일 순. */
  function todoGroups(open, all) {
    var order = [], by = {};
    open.forEach(function (t) { var c = t.cat || '기타'; if (!by[c]) { by[c] = []; order.push(c); } by[c].push(t); });   /* open은 마감일 순 → 급한 묶음이 먼저 */
    return order.map(function (c) {
      var whole = all.filter(function (t) { return (t.cat || '기타') === c; }), dn = whole.filter(function (t) { return S.done[t.id]; }).length;
      return '<section class="todo-grp"><div class="todo-grp-h"><b>' + esc(c) + '</b><span class="muted tnum">' + dn + ' / ' + whole.length + ' 완료</span><span class="grow"></span><span class="muted">가장 급한 마감</span>' + ddayHtml(by[c][0].due) + '</div>'
        + by[c].map(todoRow).join('') + '</section>';
    }).join('');
  }
  function todoRow(t) {
    var d = !!S.done[t.id];
    return '<div class="todo' + (d ? ' done' : '') + '"><input type="checkbox" id="task-' + t.id + '" data-task="' + t.id + '"' + (d ? ' checked' : '') + ' aria-label="' + esc(t.title) + ' 완료"><div class="tx"><div class="t-title">' + esc(t.title) + (t.badge === 'rejected' && !d ? ' <span class="pill bad">반려</span>' : '') + '</div><div class="t-desc">' + esc(t.desc) + '</div>' + (t.src ? '<div style="margin-top:6px">' + cite(t.src) + '</div>' : '') + '</div>'
      + '<div class="side-meta"><span class="tnum">' + md(t.due) + ' · ' + esc(t.owner) + '</span>' + ddayHtml(t.due, d) + '</div></div>';
  }
  /* 2026-11-17: 달력이 2026년 11월로 고정돼 있던 것 → 전시가 열리는 달에서 시작하고 ‹ ›로 달을 넘긴다(기준일이 실제 오늘이라 12월에도 오늘 칸을 볼 수 있어야 한다) */
  var CAL_YM = null, CAL_SHOW = { co: true, off: true };
  function calYM() { if (!CAL_YM) { var o = ((D.exhibitions || {}).approved || {}).open || D.today; CAL_YM = [+o.slice(0, 4), +o.slice(5, 7) - 1]; } return CAL_YM; }
  function calHead(suffix) { var ym = calYM(); return '<div class="cal-nav"><button type="button" class="icon-btn sm" data-calnav="-1" aria-label="이전 달">‹</button><h2 class="tnum">' + ym[0] + '년 ' + (ym[1] + 1) + '월' + suffix + '</h2><button type="button" class="icon-btn sm" data-calnav="1" aria-label="다음 달">›</button></div>'; }
  function calendar(y, m, opt) {
    opt = opt || {};
    var first = new Date(y, m, 1), start = first.getDay(), dim = new Date(y, m + 1, 0).getDate();
    /* 2026-11-19 팀 요청: 우리 회사 할 일과 공식 일정(기간)을 한 달력에 합친다. 기간 일정은 이어진 띠로, 두 가지가 겹치는 날은 '겹침' 표시.
       공식 일정 = 서버가 있으면 /api/schedule(매뉴얼 '전시회 주요일정'), 없으면 데모 공식 일정 + 주최사·코엑스 일정 */
    var ev = {}, co = {}, off = {};
    function put(k, e) { (ev[k] = ev[k] || []).push(e); }
    function iso(d) { return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); }
    function range(x, title, c) {
      if (!x.end || x.end === x.date) { put(x.date, { t: title, c: c, off: 1 }); off[x.date] = 1; return; }
      for (var dd = new Date(x.date + 'T00:00:00'), de = new Date(x.end + 'T00:00:00'); dd <= de; dd.setDate(dd.getDate() + 1)) {
        var k = iso(dd), first = k === x.date, last = k === x.end, wk = dd.getDay() === 0;
        put(k, { t: title + (x.hours && x.hours[k] ? ' ' + x.hours[k] : ''), c: c, off: 1, rng: (first ? ' rs' : '') + (last ? ' re' : '') + (!first && !last ? ' rm' : ''), show: first || wk });
        off[k] = 1;
      }
    }
    if (CAL_SHOW.off) {
      if (EMB.on && SRV.sched) schedMine().forEach(function (x) { range(x, x.id === 'show' ? '전시' : x.title.replace(/\s*\(.*\)/, '') + (x.time && x.time.length < 12 && (!x.end || x.end === x.date) ? ' ' + x.time : ''), x.conflict ? 'bad' : 'host'); });
      else {
        (D.officialRanges || []).forEach(function (x) { range(x, x.title, x.who || 'site'); });
        D.calendarEvents.forEach(function (c) { if ((D.officialRanges || []).some(function (r) { return r.date === c.date && r.who === c.who; })) return; put(c.date, { t: c.title, c: c.who, off: 1 }); off[c.date] = 1; });
      }
    }
    /* 2026-11-23 주최사 대시보드 달력: 참가사 회사 할 일 대신 참가사 전체의 제출 마감(준비 단계별 마감·제출 수) */
    if (opt.org) (D.orgStages || []).forEach(function (st) { var k = calYM()[0] + '-' + st.due.replace('.', '-'), left = st.total - st.done; put(k, { t: st.n.replace(/\s*\(.*\)/, '') + ' 마감 ' + st.done + '/' + st.total, c: left && days(k) <= 1 ? 'bad co' : left ? 'co' : '' }); if (left) co[k] = 1; });
    else if (CAL_SHOW.co) D.tasks.forEach(function (t) { if (!t.due) return; var dn = !!S.done[t.id]; put(t.due, { t: t.title, c: dn ? 'done' : days(t.due) <= 1 ? 'bad co' : 'co' }); if (!dn) co[t.due] = 1; });
    var h = '<div class="cal">' + '일월화수목금토'.split('').map(function (d) { return '<div class="dow">' + d + '</div>'; }).join('');
    for (var i = 0; i < start; i++) h += '<div class="out"></div>';
    for (var d = 1; d <= dim; d++) {
      var key = y + '-' + String(m + 1).padStart(2, '0') + '-' + String(d).padStart(2, '0');
      var E = (ev[key] || []).slice().sort(function (a, b) { return (b.rng ? 1 : 0) - (a.rng ? 1 : 0); }), ov = co[key] && off[key];
      h += '<div class="' + (key === D.today ? 'today' : '') + (ov ? ' ovl' : '') + '" data-calday="' + key + '" title="' + (m + 1) + '월 ' + d + '일 할 일 보기"><span class="d">' + d + (ov ? '<i class="ovl-dot" title="우리 회사 할 일과 공식 일정이 겹치는 날">겹침</i>' : '') + '</span>' + E.map(function (e) { return '<span class="ev ' + (e.c === 'done' ? '' : e.c) + (e.rng ? ' rng' + e.rng : '') + '" title="' + esc(e.t) + '"' + (e.c === 'done' ? ' style="opacity:.5;text-decoration:line-through"' : '') + '>' + (e.rng && !e.show ? '&nbsp;' : esc(e.t)) + '</span>'; }).join('') + '</div>';
    }
    var rest = (7 - (start + dim) % 7) % 7; for (i = 0; i < rest; i++) h += '<div class="out"></div>';
    return h + '</div>';
  }

  /* ---------- 화면: 제출·신청 관리 ---------- */
  /* ---------- 화면: 제출·신청 관리 (2026-11-16 결정: AI 사전 점검을 하위 탭으로 합침) ----------
     a. 제출 서류 체크리스트: 위에 필수 판정표, 아래 체크리스트. 판정 전에는 체크리스트가 비어 있고(Q17: 다 답한 뒤 '판정 완료'를 눌러야 완료),
        판정이 끝나면 판정표는 한 줄로 접히고 우리 부스 필수 서류만 뜬다(Q18). 업로드·재제출·반려 사유·마감은 체크리스트로 옮김(Q19).
     b. 제출 전 점검: 예전 AI 사전 점검의 ① 화면. */
  function judgeSt() { if (!S.judge) S.judge = { ans: {}, done: false, open: false }; return S.judge; }
  function condOn(id) { var J = judgeSt(); return J.done && J.ans[id] === true; }
  function subRow(s) {
        var reqLbl = s.req === 'required' ? '<span class="pill acc">필수</span>' : condOn(s.cond) ? '<span class="pill acc">필수(조건)</span>' : '<span class="pill">선택</span>';
        var st = s.req === 'cond' && !condOn(s.cond) ? 'na' : (s.st === 'na' ? 'todo' : s.st);
        var rq = reqAll().filter(function (r) { return r.id === s.id; })[0], rst = rq ? reqState(rq) : null, rjReason = rst && rst.stage === 'rejected' && rst.reason ? rst.reason : s.reject;
        var act = st === 'rejected' ? '<div class="row" style="flex-wrap:nowrap"><button class="btn sm primary" data-precheck="' + s.id + '">수정본 점검</button><button class="btn sm" data-upload="' + s.id + '">재제출</button></div>' : st === 'draft' ? '<button class="btn sm" data-precheck="' + s.id + '">AI 점검</button>' : st === 'todo' ? '<button class="btn sm" data-upload="' + s.id + '">' + ic('upload') + '업로드</button>' : st === 'na' ? '<span class="muted" style="font-size:12px">해당 없음</span>' : '<button class="btn sm ghost" data-act="view">' + esc(s.file || '보기') + '</button>';
        return '<tr><td><div class="t-title">' + esc(s.title) + '</div><div class="t-desc">' + esc(s.desc) + '</div>' + (rst && st !== 'na' ? '<div style="margin-top:6px">' + chainHtml(rst) + '</div>' : '') + (st === 'rejected' ? '<div class="reject"><b>반려 사유 · ' + (rst && rst.by === 'op' ? '운영사' : '주최사') + (rst && S.req[s.id] ? '' : ' · ' + s.rejectDate) + '</b> ' + esc(rjReason) + '</div>' : '') + '</td>'
          + '<td data-l="구분">' + reqLbl + '</td><td data-l="제출처" style="font-size:12.5px">' + esc(s.to) + '</td><td data-l="근거">' + cite(s.src) + '</td><td data-l="마감" class="tnum" style="white-space:nowrap">' + md(s.due) + '<br>' + ddayHtml(s.due, st === 'approved' || st === 'submitted' || st === 'na') + '</td><td data-l="상태">' + statusPill(st) + '</td><td>' + act + '</td></tr>';
  }
  function precheckCard() {
    var pc = D.precheck[checkSel], sub = D.submissions.filter(function (s) { return s.id === checkSel; })[0];
    var pct = Math.round(pc.score / pc.total * 100);
    var h = '<div class="card"><div class="card-h"><h2>① 제출 전 점검</h2><div class="filters">' + Object.keys(D.precheck).map(function (k) { var s = D.submissions.filter(function (x) { return x.id === k; })[0]; return '<button data-chk="' + k + '" class="' + (k === checkSel ? 'on' : '') + '">' + esc(s.title.replace(/\s*\(.*\)/, '')) + '</button>'; }).join('') + '</div></div><div class="card-b" style="display:flex;flex-direction:column;gap:14px">'
      + '<div class="drop">' + ic('doc', ' width="22" height="22" style="color:var(--accent)"') + '<div style="flex:1;min-width:0"><b class="mono">' + esc(pc.file) + '</b><div class="t-desc">' + esc(sub.title) + ' · 데모 파일</div></div><button class="btn sm" data-act="reupload">' + ic('upload') + '다른 파일</button></div>'
      + '<div style="display:flex;gap:14px;align-items:center"><div class="score-ring" style="--p:' + pct + '"><span>' + pc.score + '/' + pc.total + '</span></div><div><b>' + (pc.score === pc.total ? '제출해도 좋아요' : precheckLine(checkSel) + '가 있어요') + '</b><div class="t-desc">점검 기준: ' + esc(sub.src ? srcLabel(sub.src) : '') + ' · 반려 이력 · 홀 규격</div></div></div><div>'
      + pc.items.map(function (i) { var cls = i.ok === true ? 'ok' : i.ok === 'warn' ? 'warn' : 'no'; return '<div class="check-item"><span class="ck ' + cls + '">' + (i.ok === true ? '✓' : i.ok === 'warn' ? '!' : '✕') + '</span><div style="flex:1;min-width:0"><div style="font-size:13.5px">' + esc(i.text) + '</div>' + (i.src ? '<div style="margin-top:4px">' + cite(i.src) + '</div>' : '') + '</div></div>'; }).join('')
      + '</div><div class="row">' + (EMB.on ? '' : '<button class="btn primary" data-q="' + (checkSel === 'sub-layout' ? '도면 반려 사유 고치려면?' : '전기 신청서에 뭐가 빠졌어?') + '">' + ic('spark') + 'AI에게 고치는 법 묻기</button>') + '<button class="btn" data-act="report">점검 결과 공유용 요약</button></div></div></div>';
    return h.replace(/<h2>① 제출 전 점검<\/h2>/, '<h2>제출 전 점검</h2>');
  }
  /* 2026-11-19 팀 요청(인터뷰): 제출·신청 관리를 1 판정 → 2 서류 → 3 점검 단계로. 판정이 끝나면 한 줄 요약으로 접고 '수정'으로 다시 연다. */
  function subSteps(judged, cur, sum) {
    var st = [['1', '조건 판정', judged ? (sum || '완료') : '우리 부스 조건에 답하기'], ['2', '제출 서류', judged ? '필요한 서류 확인' : '판정을 마치면 열려요'], ['3', '제출 전 점검', '내기 전에 빠진 것 찾기']];
    return '<ol class="sub-steps" aria-label="진행 단계">' + st.map(function (x) {
      var n = +x[0], on = n === cur, ok = n === 1 ? judged : false;
      return '<li class="' + (on ? 'on' : '') + (ok ? ' ok' : '') + '"><button type="button" data-substep="' + n + '"' + (on ? ' aria-current="step"' : '') + '><span class="n">' + (ok ? '✓' : n) + '</span><span class="tx"><b>' + x[1] + '</b><small>' + esc(x[2]) + '</small></span></button></li>';
    }).join('') + '</ol>';
  }
  function judgeCard() {
    var J = judgeSt(), allAns = D.conditions.every(function (c) { return J.ans[c.id] === true || J.ans[c.id] === false; });
    var need = D.conditions.filter(function (c) { return condOn(c.id); });
    if (J.done && !J.open) return '<div class="card judge-min"><div class="card-b row" style="justify-content:space-between"><span class="row" style="gap:8px"><span class="ck ok">✓</span><b>조건 판정 완료</b><span class="muted" style="font-size:12.5px">조건으로 추가된 필수 서류 ' + need.length + '건' + (need.length ? ' · ' + need.map(function (c) { return esc(D.submissions.filter(function (x) { return x.cond === c.id; })[0].title.replace(/\s*\(.*\)/, '')); }).join(', ') : '') + '</span></span><button class="btn sm" data-act="judgeopen">' + ic('pencil', ' width="14" height="14"') + '수정</button></div></div>';
    var n = D.conditions.filter(function (c) { return J.ans[c.id] === true || J.ans[c.id] === false; }).length;
    return '<div class="card"><div class="card-h"><h2>필수 판정표</h2><span class="row" style="gap:8px"><span class="muted tnum" style="font-size:12.5px">' + n + ' / ' + D.conditions.length + ' 답함</span><span class="tag">규칙 + AI 설명</span></span></div><div class="card-b"><p class="muted" style="margin:0 0 6px;font-size:12.5px">우리 부스 계획에 맞게 모두 답한 뒤 \'판정 완료\'를 누르면 필요한 서류가 아래 체크리스트에 떠요.</p>'
      + D.conditions.map(function (c) { var v = J.ans[c.id]; return '<div class="q-row"><span style="font-size:13.5px">' + esc(c.q) + '</span><span class="yn" role="group"><button data-jd="' + c.id + '" data-v="1" class="' + (v === true ? 'on' : '') + '" aria-pressed="' + (v === true) + '">예</button><button data-jd="' + c.id + '" data-v="0" class="' + (v === false ? 'on' : '') + '" aria-pressed="' + (v === false) + '">아니오</button></span></div>'; }).join('')
      + '<div class="row" style="justify-content:flex-end;margin-top:12px">' + (J.done ? '<button class="btn sm" data-act="judgefold">접기</button>' : '') + '<button class="btn primary" data-act="judgedone"' + (allAns ? '' : ' disabled title="모든 질문에 답해 주세요"') + '>' + ic('check') + '판정 완료</button></div></div></div>';
  }
  /* ═══ [SERVER] 2026-11-17 제출·신청 관리(소싱인마켓 2026 공식 문서 기준) ═══
     서버가 있으면 이 화면을 쓴다. 가상 서류 목록 대신
       · 제출 서류 체크리스트 = 서버의 조건별 판정(/api/judge): 서류·필수 여부·제출처·마감·근거 문장 — 모두 공식 문서에서 온 값
       · 제출 전 점검 = /api/precheck: 올린 파일을 읽어 기준별로 확인. 서류 목록은 EMS 매뉴얼 2쪽의 제출서류 8종 + 매뉴얼 본문의 서류 4종. 칸 구성은 EMS 화면의 칸(4종) · 공식 hwp 양식의 칸(2종) · 데모 양식(6종). 기준마다 '공식 문서 근거'인지 '임의 기준(데모)'인지 표시
     2026-11-28(G1): EMS와 '결합'하는 방향으로 — 공식 문서 값(서류·필수 여부·제출처·마감·근거)은 그대로 두고, 낸 서류의 제출·검토·승인 상태를
     '내 서류 진행 상황'과 체크리스트 '상태' 칸에 보여 준다. 상태는 데모 회사(㈜한빛로보틱스) 서류이고 주최사·운영사 화면과 같은 업무 상태 서버(/api/workflow)로 이어진다.
     EMS와 실제로 연결하면 이 자리에 EMS의 제출·승인 상태가 들어온다. */
  var SUB = { judge: null, types: null, sel: 'badge', res: {}, ai: {}, busy: false, labels: { hazardous: '위험물(가스·난방·석유 등) 반입', heavy: '중량물(㎡당 1.5t 이상) 반입', bonded: '해외 반입 전시품(보세)', double_deck: '복층 구조물', self_build: '독립부스 자체시공(지정업체 미사용)', overtime: '준비·철거 중 20시 이후 작업' } };
  var SUB_KEYS = ['hazardous', 'heavy', 'bonded', 'double_deck', 'self_build', 'overtime'];
  var SUB_SAMPLES = [
    { f: 's01_sign_ok.docx', t: 'sign', n: '상호간판명 신청서 (통과)', dl: '01_상호간판명_신청서_통과.docx' },
    { f: 's02_sign_logo_jpg.docx', t: 'sign', n: '상호간판명 신청서 (영문 빈칸 · 로고가 JPG)', dl: '02_상호간판명_신청서_보완필요.docx' },
    { f: 's03_indep_ok.docx', t: 'indep', n: '독립부스 설계도면 표지 (통과)', dl: '03_독립부스_설계도면_통과.docx' },
    { f: 's04_indep_fix.docx', t: 'indep', n: '독립부스 설계도면 표지 (보완 필요)', dl: '04_독립부스_설계도면_보완필요.docx' },
    { f: 's05_facility_fix.docx', t: 'facility', n: '부대시설 신청서 (보완 필요)', dl: '05_부대시설_신청서_보완필요.docx' },
    { f: 's06_facility_ok.docx', t: 'facility', n: '부대시설 신청서 (통과)', dl: '06_부대시설_신청서_통과.docx' },
    { f: 's07_hazard_warn.docx', t: 'hazard', n: '위험물 반입 신고서 (확인 필요)', dl: '07_위험물_반입신고서_확인필요.docx' },
    { f: 's08_deck_late.docx', t: 'deck', n: '복층 구조계산서 제출서 (기한 초과)', dl: '08_복층_구조계산서_기한초과.docx' },
    { f: 's09_badge_fix.docx', t: 'badge', n: '출입증 신청서 (명단에 직위 빠짐)', dl: '09_출입증_신청서_보완필요.docx' },
    { f: 's10_directory_fix.docx', t: 'directory', n: '온라인 디렉토리 등록 내용 (보완 필요)', dl: '10_온라인디렉토리_보완필요.docx' },
    { f: 's11_heavy_warn.docx', t: 'heavy', n: '중량물 반입 신고서 (하중 확인 필요)', dl: '11_중량물_반입신고서_확인필요.docx' },
    { f: 's12_bonded_fix.docx', t: 'bonded', n: '보세 전시품 신고서 (보완 필요)', dl: '12_보세전시품_신고서_보완필요.docx' },
    { f: 's13_pledge_ok.docx', t: 'pledge', n: '자체시공 서약서 (통과)', dl: '13_자체시공_서약서_통과.docx' },
    { f: 's14_pledge_fix.docx', t: 'pledge', n: '자체시공 서약서 (보완 필요)', dl: '14_자체시공_서약서_보완필요.docx' },
    { f: 's15_workreport_ok.docx', t: 'workreport', n: '코엑스 작업신고서 (통과)', dl: '15_코엑스_작업신고서_통과.docx' },
    { f: 's16_workreport_fix.docx', t: 'workreport', n: '코엑스 작업신고서 (보완 필요)', dl: '16_코엑스_작업신고서_보완필요.docx' },
    { f: 's17_event_ok.docx', t: 'event', n: '체험/이벤트 등록 (통과)', dl: '17_체험이벤트_등록_통과.docx' },
    { f: 's18_event_fix.docx', t: 'event', n: '체험/이벤트 등록 (보완 필요)', dl: '18_체험이벤트_등록_보완필요.docx' }
  ];
  function subCond() { if (!S.subCond) S.subCond = { booth: '독립' }; return S.subCond; }
  function subOn() { return route() === 'submissions' || route() === 'check'; }
  function subJudge() { srvJson('/api/judge', { event_id: SRV.ev, conditions: subCond(), today: D.today }).then(function (j) { SUB.judge = j; if (subOn()) soft(); }).catch(function () {}); }
  function subLoad() {
    if (SUB.loading) return; SUB.loading = true;
    srvJson('/api/precheck/types?event_id=' + SRV.ev).then(function (t) { SUB.types = (t && t.types) || []; if (subOn()) soft(); }).catch(function () { SUB.types = []; });
    subJudge();
  }
  function subRun(typeId, filename, b64) {
    SUB.busy = true; SUB.res[typeId] = null; SUB.ai[typeId] = null; soft();
    srvJson('/api/precheck', { event_id: SRV.ev, type: typeId, filename: filename, content_b64: b64 }).then(function (r) { SUB.busy = false; SUB.res[typeId] = r || { error: '서버가 답하지 않았어요.', filename: filename }; if (r && r.log_id && !r.error && SRV.ai && SRV.ai.precheck) subAi(typeId, r.log_id); if (subOn()) soft(); })
      .catch(function () { SUB.busy = false; SUB.res[typeId] = { error: '서버에 닿지 못했어요.', filename: filename }; if (subOn()) soft(); });
  }
  /* 2026-11-19: 제출 전 점검 AI 검토 — 규칙 판정은 그대로, LLM이 종합 의견·수정 제안·예시 값·다시 볼 칸·문의 초안을 쓴다(/api/precheck/ai).
     서버가 AI 글을 서류 값·공식 문서 문장과 대조해, 그 밖의 숫자·연락처가 든 조각은 버리고 보낸다. */
  function subAi(typeId, logId) {
    SUB.ai[typeId] = { busy: true, log: logId }; if (subOn()) soft();
    srvJson('/api/precheck/ai', { log_id: logId }).then(function (d) {
      if (!SUB.ai[typeId] || SUB.ai[typeId].log !== logId) return;      // 그 사이 다른 파일을 점검했으면 버린다
      SUB.ai[typeId] = d ? { log: logId, d: d } : { log: logId, err: 'AI 검토를 받지 못했어요.' }; if (subOn()) soft();
    }).catch(function () { if (SUB.ai[typeId] && SUB.ai[typeId].log === logId) { SUB.ai[typeId] = { log: logId, err: '서버에 닿지 못했어요.' }; if (subOn()) soft(); } });
  }
  function aiBadge(t) { return '<span class="ai-pill">' + ic('spark', ' width="12" height="12"') + (t || 'AI') + '</span>'; }
  function aiPanel(t, r) {
    var a = SUB.ai[t.id];
    if (!a) return '';
    var head = '<div class="aip-h">' + aiBadge('AI 검토') + '<b>AI가 서류를 읽고 정리했어요</b></div>';
    if (a.busy) return '<div class="aip busy">' + head + '<div class="aip-wait"><span class="aip-dots"><i></i><i></i><i></i></span>서류의 칸 ' + Object.keys(r.fields || {}).length + '개와 공식 문서 문장 ' + r.results.filter(function (x) { return x.source && x.status !== 'ok' && x.status !== 'skip'; }).length + '개를 함께 읽는 중이에요…</div><div class="aip-sk"></div><div class="aip-sk short"></div></div>';
    if (a.err) return '<div class="aip off">' + head + '<p class="t-desc" style="margin:0">' + esc(a.err) + ' 규칙 점검 결과는 아래에 그대로 있어요.</p><button class="btn sm" data-pcai="' + t.id + '">' + ic('reset', ' width="14" height="14"') + '다시 시도</button></div>';
    var d = a.d;
    if (!d.on) return '';      // 꺼져 있으면(스위치·키 없음) AI 이전 화면 그대로
    if (!d.ai) return '<div class="aip off">' + head + '<p class="t-desc" style="margin:0">' + esc(d.reason || 'AI 검토를 보여 줄 수 없어요.') + '</p>' + (d.on ? '<button class="btn sm" data-pcai="' + t.id + '">' + ic('reset', ' width="14" height="14"') + '다시 시도</button>' : '') + '</div>';
    var ai = d.ai, nFix = Object.keys(ai.fixes || {}).length, nDraft = Object.keys(ai.fixes || {}).filter(function (k) { return ai.fixes[k].draft; }).length;
    var h = '<div class="aip">' + head;
    if (ai.summary) h += '<p class="aip-sum">' + esc(ai.summary) + '</p>';
    var st = [[nFix, '개 항목에 고치는 방법'], [nDraft, '개 칸에 넣을 예시 값'], [(ai.extra || []).length, '개 규칙 밖 발견']].filter(function (x) { return x[0]; });
    if (st.length) h += '<div class="aip-stats">' + st.map(function (x) { return '<span><b class="tnum">' + x[0] + '</b>' + x[1] + '</span>'; }).join('') + '</div>';
    if (ai.extra && ai.extra.length) h += '<div class="aip-sec"><div class="pc-h">' + ic('scan', ' width="14" height="14" style="vertical-align:-2px;color:var(--accent)"') + ' 규칙에는 없지만 AI가 다시 보라고 한 칸 <span class="muted">참고 · 판정에 넣지 않아요</span></div>'
      + ai.extra.map(function (x) { return '<div class="aip-extra"><span class="aip-f">' + esc(x.field) + '</span><q>' + esc(x.value) + '</q><div>' + esc(x.note) + '</div></div>'; }).join('') + '</div>';
    if (ai.inquiry) h += '<div class="aip-sec"><div class="pc-h">' + ic('chat', ' width="14" height="14" style="vertical-align:-2px;color:var(--accent)"') + ' 주최사에 보낼 문의 초안</div><div class="aip-inq">' + esc(ai.inquiry) + '</div><button class="btn sm" data-pccopy="inq:' + t.id + '">' + ic('doc', ' width="14" height="14"') + '초안 복사</button></div>';
    h += '<p class="aip-foot">판정(✕·!)은 규칙이 정하고, AI는 설명과 제안만 해요. 서류 값·공식 문서 문장에 없는 숫자·연락처·주소가 든 AI 글은 서버가 걸러 내요' + (d.dropped && d.dropped.length ? ' (이번에 걸러 낸 조각 ' + d.dropped.length + '개)' : '') + '. AI 제안은 공식 승인이 아니에요.' + (d.model ? ' · ' + esc(d.model) : '') + '</p>';
    return h + '</div>';
  }
  function aiFix(t, x) {
    var a = SUB.ai[t.id], f = a && a.d && a.d.ai && a.d.ai.fixes && a.d.ai.fixes[x.id];
    if (!f) return a && a.busy && (x.status === 'fail' || x.status === 'warn') ? '<div class="aif wait">' + aiBadge() + '<span class="aip-dots"><i></i><i></i><i></i></span></div>' : '';
    return '<div class="aif">' + aiBadge('AI 수정 제안') + (f.how ? '<div>' + esc(f.how) + '</div>' : '')
      + (f.draft ? '<div class="aif-draft"><span class="muted">' + esc(f.field || '칸') + '에 넣을 예시</span><b>' + esc(f.draft) + '</b><button class="btn sm" data-pccopy="draft:' + t.id + ':' + x.id + '">복사</button></div>' : '') + '</div>';
  }
  function subB64(blob, cb) { var fr = new FileReader(); fr.onload = function () { cb(String(fr.result).split(',')[1] || ''); }; fr.readAsDataURL(blob); }
  function subDue(d) {
    d = d || {};
    if (d.candidates && d.candidates.length) return '<b class="tnum">' + d.candidates.map(function (c) { return esc(String(c).replace(/\(.*?\)/g, '').trim()); }).join(' / ') + '</b><div><span class="pill warn">문서마다 달라요</span></div>';
    if (d.date) return '<b class="tnum">' + md(d.date) + '</b>' + (d.rule ? '<div class="t-desc">' + esc(d.rule) + '</div>' : '');
    if (d.rule) return '<span style="font-size:12.5px">' + esc(d.rule) + '</span>';
    return '<span class="muted" style="font-size:12.5px">문서에 기한 없음</span>';
  }
  function subJPill(j) { return /^필수$|해당\)/.test(j) ? '<span class="pill acc">' + esc(j.replace('조건부 필수(해당)', '필수(조건 해당)')) + '</span>' : /확인 필요/.test(j) ? '<span class="pill warn">필수 여부 문서마다 다름</span>' : /추가 질문/.test(j) ? '<span class="pill">조건을 답하면 정해져요</span>' : '<span class="pill">' + esc(j) + '</span>'; }
  function basisTag(r) { return r.basis === 'doc' ? '<span class="pill ok">공식 문서 근거' + (r.infer ? ' · 해석 포함' : '') + '</span>' : '<span class="pill warn">임의 기준(데모)</span>'; }
  function basisSrc(r) { return r.source ? '<div class="pc-src">' + esc(r.source.title) + (r.list ? ' + ' + esc(r.list) : '') + '<q>' + esc(r.source.quote) + '</q></div>' : r.basis === 'demo' ? '<div class="pc-src">공식 문서에 없는 기준이라 팀이 임의로 정했어요.</div>' : ''; }
  function subPre() {
    var T = SUB.types;
    if (!T) return '<div class="card"><div class="card-b"><p class="muted" style="margin:0">점검 기준을 불러오는 중이에요…</p></div></div>';
    if (!T.length) return '<div class="card">' + emptyState('doc', '점검 기준이 없어요', '', []) + '</div>';
    var t = T.filter(function (x) { return x.id === SUB.sel; })[0] || T[0], r = SUB.res[t.id], samples = SUB_SAMPLES.filter(function (x) { return x.t === t.id; });
    /* 2026-11-18: 서류 목록은 EMS 매뉴얼 2쪽 「제출서류」 8종(번호 그대로) + 매뉴얼 본문에 나오는 서류 */
    var pcBtn = function (x) { return '<button data-pctype="' + x.id + '" class="' + (x.id === t.id ? 'on' : '') + '">' + (x.ems_no ? x.ems_no + '. ' : '') + esc(x.name) + '</button>'; };
    var T8 = T.filter(function (x) { return x.ems_no; }), TX = T.filter(function (x) { return !x.ems_no; });
    var h = '<div class="pc-h" style="margin:0 0 6px">EMS 매뉴얼의 제출서류 ' + T8.length + '종 <span class="muted">(매뉴얼 2쪽 표의 번호)</span></div><div class="filters pc-types">' + T8.map(pcBtn).join('') + '</div>'
      + (TX.length ? '<div class="pc-h" style="margin:10px 0 6px">매뉴얼 본문에 나오는 서류 <span class="muted">(독립부스 · 복층 · 자체시공)</span></div><div class="filters pc-types">' + TX.map(pcBtn).join('') + '</div>' : '');
    h += '<div class="pc-grid"><div class="card"><div class="card-h"><h2>' + esc(t.name) + '</h2><span class="tag"' + (t.official_form ? ' title="' + esc(t.official_form.note || '') + '"' : '') + '>' + (t.official_form ? esc(t.official_form.tag || '공식 양식의 칸') : '데모 양식') + '</span></div><div class="card-b" style="display:flex;flex-direction:column;gap:12px">'
      + '<div class="t-desc">실제 제출처 · ' + esc(t.where || '') + '</div>'
      + '<div class="t-desc">' + (t.official_form ? '양식 · ' + esc(t.official_form.note || '') : '양식 · ' + esc(t.form_note || '칸 구성은 데모용으로 만든 것이에요.')) + '</div>'
      + '<label class="drop pc-drop">' + ic('upload', ' width="22" height="22" style="color:var(--accent)"') + '<div style="flex:1;min-width:0"><b>파일을 올려 점검하기</b><div class="t-desc">DOCX · 글자 PDF · TXT (5MB까지). 올린 파일은 점검만 하고 저장하지 않아요.</div></div><input type="file" id="pc-file" accept=".docx,.pdf,.txt" class="sr"><span class="btn sm">파일 선택</span></label>'
      + '<div><div class="pc-h">예시 파일로 해 보기 <span class="muted">(가상 회사 · 시연용)</span></div>' + samples.map(function (x) { return '<div class="pc-sample"><button class="btn sm" data-pcsample="' + x.f + '">' + ic('spark', ' width="14" height="14"') + esc(x.n) + '</button><a class="muted" href="samples/' + x.f + '" download="' + esc(x.dl) + '">내려받기</a></div>'; }).join('') + '</div>'
      + '<div><div class="pc-h">이 양식의 칸</div><div class="t-desc">' + t.fields.map(esc).join(' · ') + '</div></div>'
      + '<div><div class="pc-h">점검 기준 ' + t.checks.length + '개 <span class="muted">공식 문서 근거 ' + t.basis_count.doc + ' · 임의 기준 ' + t.basis_count.demo + '</span></div><ul class="pc-crit">' + t.checks.map(function (c) { return '<li><span>' + esc(c.label) + '</span>' + basisTag(c) + '</li>'; }).join('') + '</ul></div>'
      + '</div></div>';
    h += '<div class="card"><div class="card-h"><h2>점검 결과' + (SRV.ai && SRV.ai.precheck ? ' <span class="muted" style="font-size:12px;font-weight:500">규칙 판정 + ' + aiBadge('AI 검토') + '</span>' : '') + '</h2>' + (r && !r.error ? '<span class="pill ' + (r.summary.fail ? 'bad' : r.summary.warn ? 'warn' : 'ok') + '">' + esc(r.verdict) + '</span>' : '') + '</div><div class="card-b" style="display:flex;flex-direction:column;gap:12px">';
    if (SUB.busy) h += '<p class="muted" style="margin:0">파일을 읽고 기준과 대조하는 중이에요…</p>';
    else if (!r) h += emptyState('doc', '아직 점검한 파일이 없어요', '왼쪽에서 파일을 올리거나 예시 파일을 눌러 보세요.', []);
    else if (r.error) h += '<div class="reject"><b>점검하지 못했어요</b> ' + esc(r.error) + '</div><div class="t-desc mono">' + esc(r.filename || '') + '</div>';
    else {
      var done = r.results.filter(function (x) { return x.status !== 'skip'; }), okN = r.summary.ok, pct = done.length ? Math.round(okN / done.length * 100) : 0;
      h += '<div style="display:flex;gap:14px;align-items:center"><div class="score-ring" style="--p:' + pct + '"><span>' + okN + '/' + done.length + '</span></div><div style="min-width:0"><b class="mono" style="overflow-wrap:anywhere">' + esc(r.filename) + '</b><div class="t-desc">고칠 항목 ' + r.summary.fail + ' · 확인 필요 ' + r.summary.warn + ' · 통과 ' + okN + (r.summary.skip ? ' · 해당 없음 ' + r.summary.skip : '') + '</div></div></div>';
      if (r.fields_missing && r.fields_missing.length) h += '<div class="t-desc">읽지 못했거나 비어 있는 칸: ' + r.fields_missing.map(esc).join(' · ') + '</div>';
      h += aiPanel(t, r);
      h += '<div>' + done.sort(function (a, b) { var o = { fail: 0, warn: 1, info: 2, ok: 3 }; return o[a.status] - o[b.status]; }).map(function (x) {
        var cls = x.status === 'ok' ? 'ok' : x.status === 'fail' ? 'no' : 'warn', mark = x.status === 'ok' ? '✓' : x.status === 'fail' ? '✕' : x.status === 'info' ? 'i' : '!';
        return '<div class="check-item"><span class="ck ' + cls + '">' + mark + '</span><div style="flex:1;min-width:0"><div class="pc-line"><span style="font-size:13.5px">' + esc(x.message || x.label) + '</span>' + basisTag(x) + '</div>'
          + (x.field && x.status !== 'ok' ? '<div class="t-desc">서류에 적힌 값 · ' + esc(x.field) + ': <b>' + (x.seen ? esc(x.seen) : '(비어 있음)') + '</b></div>' : '') + (x.status !== 'ok' ? aiFix(t, x) + basisSrc(x) : '') + '</div></div>'; }).join('') + '</div>';
      h += '<div class="pc-share">' + (r.shared ? '<span class="pill ok">주최사에 공유했어요</span>' : r.log_id ? '<button class="btn sm" data-pcshare="' + t.id + '">' + ic('send', ' width="14" height="14"') + '주최사에 점검 결과 공유</button>' : '') + '<span class="t-desc">파일은 보내지 않고 결과(걸린 기준)만 공유돼요. 점검을 마치면 2단계 서류 표에서 제출해요.</span></div>';
      h += '<p class="pc-note">' + esc(r.notice) + '</p>';
    }
    return h + '</div></div></div>';
  }
  /* 2026-11-28(G1): 판정 항목 → 데모 서류(한빛로보틱스). 짝이 없는 항목은 참가사가 '제출'을 누르면 'srv-항목' 서류로 새로 생긴다 */
  var SUB_REQ = { indep_construction: 'sub-layout', directory: 'sub-dir' };
  var SUB_ME = { co: '㈜한빛로보틱스', booth: 'C-228' };
  function subMine() { return reqAll().filter(function (r) { return r.from === 'ex' && r.co === SUB_ME.co; }); }
  function subReqOf(x) { var id = SUB_REQ[x.id] || 'srv-' + x.id; return reqAll().filter(function (r) { return r.id === id; })[0]; }
  function subStagePill(st) {
    var m = { approved: ['ok', '승인'], rejected: ['bad', '반려'], op: ['acc', '운영사 승인 대기'], org: ['acc', '주최사 검토 중'] }[st.stage] || ['', st.stage];
    return '<span class="pill ' + m[0] + '">' + m[1] + '</span>';
  }
  function subDueDate(d) {   /* 주최사·운영사 카드의 마감 표시용 날짜(YYYY-MM-DD). 문서마다 다르면 가장 이른 값 */
    d = d || {};
    if (d.date) return d.date;
    var v = (d.sources || []).map(function (x) { return x.value_norm; }).filter(function (x) { return /^\d{4}-\d{2}-\d{2}$/.test(x || ''); }).sort()[0];
    if (v) return v;
    var c = (d.candidates || []).map(function (x) { var m = /^~?(\d{1,2})\.(\d{1,2})/.exec(String(x)); return m ? D.today.slice(0, 4) + '-' + ('0' + m[1]).slice(-2) + '-' + ('0' + m[2]).slice(-2) : ''; }).filter(Boolean).sort()[0];
    return c || D.today;
  }
  function subTypeFor(r) { var k = Object.keys(SUB_REQ).filter(function (k) { return SUB_REQ[k] === r.id; })[0] || (r.id.indexOf('srv-') === 0 ? r.id.slice(4) : ''); var t = (SUB.types || []).filter(function (t) { return t.item === k; })[0]; return t ? t.id : ''; }
  function subTrack() {
    var L = subMine(); if (!L.length) return '';
    var n = function (f) { return L.filter(function (r) { return f(reqState(r).stage); }).length; };
    var rj = n(function (s) { return s === 'rejected'; }), ing = n(function (s) { return s === 'org' || s === 'op'; }), ok = n(function (s) { return s === 'approved'; });
    return '<div class="card"><div class="card-h" style="flex-wrap:wrap;gap:6px"><h2 style="white-space:nowrap">내 서류 진행 상황</h2><span class="row" style="gap:8px;flex-wrap:wrap"><span class="muted tnum" style="font-size:12.5px">반려 ' + rj + ' · 진행 중 ' + ing + ' · 승인 ' + ok + '</span><span class="tag">EMS 연결 데모</span></span></div>'
      + '<div class="card-b" style="display:flex;flex-direction:column;gap:12px"><p class="muted" style="margin:0;font-size:12.5px">EMS와 연결하면 실제 제출·승인 상태가 여기 모여요. 지금은 데모 회사(' + esc(SUB_ME.co) + ') 서류로 보여 드리고, 주최사·운영사 화면과 바로 이어져요.</p>'
      + L.map(function (r) {
        var st = reqState(r), ty = subTypeFor(r);
        var act = st.stage === 'rejected' ? '<div class="row" style="flex-wrap:nowrap">' + (ty ? '<button class="btn sm" data-pcgo="' + ty + '">수정본 점검</button>' : '') + '<button class="btn sm primary" data-upload="' + r.id + '">' + ic('upload') + '재제출</button></div>' : '';
        return '<div class="sub-track" style="display:flex;flex-direction:column;gap:6px;padding-top:12px;border-top:1px solid var(--line)"><div class="row" style="justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:8px"><div style="min-width:0"><div class="t-title">' + esc(r.title) + '</div><div class="t-desc">' + esc(st.file || r.file) + ' · 제출 ' + esc(st.at || r.at) + '</div></div><div class="row" style="gap:8px">' + subStagePill(st) + act + '</div></div>'
          + '<div>' + chainHtml(st) + '</div>'
          + (st.stage === 'rejected' && st.reason ? '<div class="reject"><b>반려 사유 · ' + (st.by === 'op' ? '운영사' : '주최사') + '</b> ' + esc(st.reason) + '</div>' : '')
          + (st.stage === 'approved' ? '<div class="t-desc">' + (S.req[r.id] ? '처리가 끝났어요. 처리 이력에 기록돼 있어요.' : '승인된 서류예요.') + '</div>' : '') + '</div>';
      }).join('') + '</div></div>';
  }
  function viewSubmissionsSrv() {
    subLoad();
    var C = subCond(), j = SUB.judge;
    var h = '<div class="page-h"><div><h1>제출·신청 관리</h1><p>소싱인마켓 2026 공식 문서 기준으로 무엇을 내야 하는지 확인하고, 내기 전에 점검하고, 낸 서류가 주최사·운영사를 거쳐 어디까지 왔는지 봐요.</p></div><div class="row"><a class="btn" href="https://sourcing.ems.coex.co.kr/" target="_blank" rel="noopener" title="행사 공식 EMS(온라인 신청 시스템)로 이동">' + ic('doc') + 'EMS 열기</a></div></div>';
    var allAns = SUB_KEYS.every(function (k) { return C[k] === true || C[k] === false; }), judged = allAns && !!S.subFold;
    var yes = SUB_KEYS.filter(function (k) { return C[k] === true; }).map(function (k) { return SUB.labels[k].replace(/\s*\(.*?\)/, ''); });
    h += subSteps(judged, subTab === 'pre' ? 3 : judged ? 2 : 1, judged ? (C.booth || '') + ' · 해당 조건 ' + yes.length + '개' : '');
    if (subTab === 'pre') return h + subPre();
    if (judged) h += '<div class="card judge-min"><div class="card-b row" style="justify-content:space-between"><span class="row" style="gap:8px;min-width:0"><span class="ck ok">✓</span><b>조건 판정 완료</b><span class="muted" style="font-size:12.5px">' + esc((C.booth || '') + ' 부스 · ' + (yes.length ? yes.join(', ') : '해당 조건 없음')) + '</span></span><button class="btn sm" data-act="subfoldoff">' + ic('pencil', ' width="14" height="14"') + '수정</button></div></div>';
    else h += '<div class="card"><div class="card-h"><h2>우리 부스 조건</h2><span class="tag">조건에 따라 필수 서류가 달라져요</span></div><div class="card-b">'
      + '<div class="q-row"><span style="font-size:13.5px">부스 유형</span><span class="filters">' + ['조립', '알파', '프리미엄', '독립', '픽셀'].map(function (b) { return '<button data-sbooth="' + b + '" class="' + (C.booth === b ? 'on' : '') + '">' + b + '</button>'; }).join('') + '</span></div>'
      + SUB_KEYS.map(function (k) { var v = C[k]; return '<div class="q-row"><span style="font-size:13.5px">' + esc(SUB.labels[k]) + '</span><span class="yn" role="group"><button data-sc="' + k + '" data-v="1" class="' + (v === true ? 'on' : '') + '" aria-pressed="' + (v === true) + '">예</button><button data-sc="' + k + '" data-v="0" class="' + (v === false ? 'on' : '') + '" aria-pressed="' + (v === false) + '">아니오</button></span></div>'; }).join('')
      + '<div class="row" style="justify-content:flex-end;margin-top:12px"><span class="muted tnum" style="font-size:12.5px;margin-right:auto">' + SUB_KEYS.filter(function (k) { return C[k] === true || C[k] === false; }).length + ' / ' + SUB_KEYS.length + ' 답함 · 판정을 마치면 2단계에서 제출 서류(공통 필수 포함)가 떠요</span><button class="btn primary" data-act="subfold"' + (allAns ? '' : ' disabled title="모든 질문에 답해 주세요"') + '>' + ic('check') + '판정 완료</button></div>'
      + '</div></div>';
    /* 2026-11-23 팀 피드백: 조건 판정과 서류를 한 화면에 함께 띄우지 않는다 — 1단계는 조건 질문만, 판정을 마치면 2단계에서 요약·서류 목록(공통 필수는 항상 맨 위) */
    if (!judged) return h + '<div class="card"><div class="card-b sub-more">' + ic('spark', ' width="15" height="15"') + '<span>조건에 모두 답하고 <b>판정 완료</b>를 누르면 2단계 <b>제출 서류</b>가 열려요. 공통 필수 서류' + (j && j.summary ? ' <b class="tnum">' + j.summary.required + '건</b>' : '') + '은 조건과 상관없이 항상 들어가요.</span></div></div>' + subTrack();
    if (!j) return h + '<div class="card"><div class="card-b"><p class="muted" style="margin:0">공식 문서 기준으로 필요한 서류를 정리하는 중이에요…</p></div></div>';
    var s = j.summary, order = function (x) { var g = x.judgement; return /^필수$/.test(g) ? 0 : /해당\)/.test(g) ? 1 : /확인 필요/.test(g) ? 2 : /추가 질문/.test(g) ? 3 : /해당 없음/.test(g) ? 5 : 4; };
    var rows = j.items.filter(function (x) { return order(x) < 5; }).sort(function (a, b) { return order(a) - order(b); }), na = j.items.filter(function (x) { return order(x) === 5; });
    var typeOf = {}; (SUB.types || []).forEach(function (t) { if (!typeOf[t.item]) typeOf[t.item] = t.id;      /* 한 항목에 서류가 둘이면(자체시공: 서약서·작업신고서) 앞의 것을 연다 */ });
    h += kstrip([{ l: '꼭 내야 하는 항목', v: s.required, u: '건', c: 'bad' }, { l: '필수 여부가 문서마다 다름', v: s.level_conflicts, u: '건', c: 'warn' }, { l: '조건을 답하면 정해짐', v: s.pending, u: '건' }, { l: '마감이 문서마다 다름', v: s.deadline_conflicts, u: '건', c: 'warn' }], null, true);
    h += subTrack();
    h += '<div class="card"><div class="card-h"><h2>제출 서류 체크리스트</h2><span class="muted" style="font-size:12.5px">서류·제출처·마감·근거는 공식 문서 값 · 상태는 EMS 연결 데모</span></div>'
      + '<div class="table-wrap"><table class="stack"><thead><tr><th>서류 / 신청</th><th>구분</th><th>제출처</th><th>마감</th><th>근거</th><th>상태</th><th></th></tr></thead><tbody>'
      + rows.map(function (x, i) {
        var ev = (x.evidence || []), g = order(x) === 0 ? 0 : 1, prev = i ? (order(rows[i - 1]) === 0 ? 0 : 1) : -1;
        var grp = g !== prev ? '<tr class="sub-grp"><td colspan="7">' + (g === 0 ? '공통 필수 · 모든 참가사' : allAns ? '조건에 따라 추가된 서류' : '조건을 답하면 정해지는 서류') + '</td></tr>' : '';
        var rq = subReqOf(x), rst = rq ? reqState(rq) : null;
        return grp + (function () {
        return '<tr><td><div class="t-title">' + esc(x.name) + '</div>' + (x.note ? '<div class="t-desc">' + esc(x.note) + '</div>' : '') + '</td><td data-l="구분">' + subJPill(x.judgement) + '</td><td data-l="제출처" style="font-size:12.5px">' + esc(x.where || '') + '</td><td data-l="마감" style="font-size:12.5px">' + subDue(x.deadline) + '</td>'
          + '<td data-l="근거">' + (ev.length ? '<button class="btn sm" data-subev="' + x.id + '">근거 ' + ev.length + '건</button>' : '<span class="muted" style="font-size:12px">—</span>') + '</td>'
          + '<td data-l="상태">' + (rq ? subStagePill(rst) : typeOf[x.id] ? '<span class="pill">미제출</span>' : '<span class="muted" style="font-size:12px" title="제출 서류가 아니라 신청·납부 항목이에요">—</span>') + '</td>'
          + '<td><div class="row" style="flex-wrap:nowrap">' + (typeOf[x.id] ? '<button class="btn sm' + (rq ? '' : ' primary') + '" data-pcgo="' + typeOf[x.id] + '">제출 전 점검</button>' : '')
          + (rq && rst.stage === 'rejected' ? '<button class="btn sm primary" data-upload="' + rq.id + '">재제출</button>' : !rq && typeOf[x.id] ? '<button class="btn sm" data-srvup="' + x.id + '">' + ic('upload') + '제출</button>' : '') + '</div></td></tr>'; })(); }).join('')
      + '</tbody></table></div>'
      + (na.length ? '<div class="card-b muted" style="font-size:12.5px;border-top:1px solid var(--line)">이 조건에서는 해당 없음 · ' + na.map(function (x) { return esc(x.name); }).join(' · ') + '</div>' : '') + '</div>';
    return h;
  }
  function viewSubmissions() {
    if (EMB.on) return viewSubmissionsSrv();
    var J = judgeSt();
    var rows = D.submissions.map(function (s) { return Object.assign({}, s, { st: S.sub[s.id] }); });
    var isReq = function (r) { return r.req === 'required' || (r.req === 'cond' && condOn(r.cond)); };
    var reqRows = rows.filter(isReq), reqDoneN = reqRows.filter(function (r) { return r.st === 'approved' || r.st === 'submitted'; }).length;
    var h = '<div class="page-h"><div><h1>제출·신청 관리</h1><p>필수 판정 → 체크리스트 → 제출 전 점검 순서로 진행해요.</p></div><div class="row"><button class="btn" data-act="inquiry">' + ic('chat') + '주최사에 문의</button><button class="btn" data-act="forms">' + ic('doc') + '양식 일괄 받기</button></div></div>';
    h += subSteps(J.done, subTab === 'pre' ? 3 : J.done && !J.open ? 2 : 1, J.done ? '조건 서류 ' + D.conditions.filter(function (c) { return condOn(c.id); }).length + '건 추가' : '');
    if (subTab === 'pre') return h + precheckCard();
    h += judgeCard();
    if (!J.done || J.open) {
      /* 2026-11-23 팀 피드백: 1단계(조건 판정)에서는 서류를 함께 띄우지 않는다. 판정을 마치면 2단계에서 공통 필수 + 조건 서류가 함께 뜬다 */
      var common = rows.filter(function (r) { return r.req === 'required'; }).length;
      return h + '<div class="card"><div class="card-b sub-more">' + ic('spark', ' width="15" height="15"') + '<span>판정을 마치면 2단계 <b>제출 서류</b>가 열려요. 공통 필수 서류 <b class="tnum">' + common + '건</b>은 조건과 상관없이 항상 들어가요.</span></div></div>';
    }
    var cnt = { all: reqRows.length, rejected: reqRows.filter(function (r) { return r.st === 'rejected'; }).length, done: reqDoneN };
    var f = { all: 1, rejected: 1, done: 1 }[subFilter] ? subFilter : 'all';
    var shown = reqRows.filter(function (r) { return f === 'all' || (f === 'rejected' ? r.st === 'rejected' : r.st === 'approved' || r.st === 'submitted'); });
    var other = rows.filter(function (r) { return !isReq(r); });
    h += '<div class="card"><div class="card-h"><h2>제출 서류 체크리스트</h2><span class="muted tnum" style="font-size:12.5px">필수 ' + reqDoneN + ' / ' + reqRows.length + ' 완료 · 참가사 제출 → 주최사 검토 → 운영사 승인</span></div>'
      + '<div class="card-b" style="padding-bottom:16px"><div class="filters">' + [['all', '전체', cnt.all], ['rejected', '반려', cnt.rejected], ['done', '완료', cnt.done]].map(function (x) { return '<button data-subf="' + x[0] + '" class="' + (f === x[0] ? 'on' : '') + '">' + x[1] + '<em class="tnum">' + x[2] + '</em></button>'; }).join('') + '</div></div>'
      + (shown.length ? '<div class="table-wrap"><table class="stack"><thead><tr><th>서류 / 신청</th><th>구분</th><th>제출처</th><th>근거</th><th>마감</th><th>상태</th><th></th></tr></thead><tbody>' + shown.map(subRow).join('') + '</tbody></table></div>'
        : emptyState('check', '이 조건에 해당하는 서류가 없어요', '', ['<button class="btn sm" data-subf="all">전체 보기</button>']))
      + (other.length ? '<div class="card-b muted" style="font-size:12.5px;border-top:1px solid var(--line)">그 외 신청(필수 아님) · ' + other.map(function (r) { return esc(r.title.replace(/\s*\(.*\)/, '')); }).join(' · ') + '</div>' : '') + '</div>';
    return h;
  }

  /* 예전 AI 사전 점검 화면(주소 #check)은 제출·신청 관리의 '제출 전 점검' 탭으로 옮김 */
  function viewCheck() { subTab = 'pre'; return viewSubmissions(); }

  /* ---------- 화면: Library ---------- */
  function viewLibrary() {
    var kb = DOCS.filter(function (d) { return d.ds === 'web'; }), dw = DOCS.filter(function (d) { return d.ds === 'dwg'; });
    var tabs = [['all', '전체', D.guides.length + kb.length + dw.length + D.contacts.length], ['guide', '안내서·규정', D.guides.length], ['web', 'COEX 웹 지식', kb.length], ['dwg', '도면', dw.length], ['tel', '연락처', D.contacts.length]];
    var h = '<div class="page-h"><div><h1>Library</h1><p>AI 답변의 근거가 되는 문서예요. 상태 배지로 검증 단계를 함께 보여줘요.</p></div><span class="muted" style="font-size:12.5px">AISAP 정제 데이터셋 · 청크 ' + CH.length + '개</span></div>';
    h += '<div class="filters">' + tabs.map(function (t) { return '<button data-lf="' + t[0] + '" class="' + (libFilter === t[0] ? 'on' : '') + '">' + t[1] + '<em class="tnum">' + t[2] + '</em></button>'; }).join('') + '</div>';
    function grid(title, items) { return '<section style="display:flex;flex-direction:column;gap:10px"><h2 style="font-size:15px">' + title + '</h2><div class="grid g-3">' + items + '</div></section>'; }
    if (libFilter === 'all' || libFilter === 'guide') h += grid('안내서·규정', D.guides.map(function (g) { return '<button class="doc" data-act="pdf"><span class="kind">' + g.kind + (g.pages ? ' · ' + g.pages + '쪽' : '') + '</span><b>' + esc(g.title) + '</b><p>' + esc(g.desc) + '</p><span class="row">' + (g.demo ? '<span class="pill demo">데모</span>' : '<span class="pill">원문 PDF 연동 예정</span>') + '</span></button>'; }).join(''));
    if (libFilter === 'all' || libFilter === 'web') h += grid('COEX 웹 지식 <span class="muted" style="font-weight:500;font-size:12.5px">business.coex.co.kr · 2026-11-02 수집</span>', kb.map(function (d) { return '<button class="doc" data-doc="' + d.id + '"><span class="kind">WEB · ' + esc(d.cat.split('.')[0]) + ' · 청크 ' + d.chunks + '</span><b>' + esc(d.title) + '</b><p>' + esc(d.type) + '</p><span class="row">' + valPill(d.status) + '</span></button>'; }).join(''));
    if (libFilter === 'all' || libFilter === 'dwg') h += grid('도면 <span class="muted" style="font-weight:500;font-size:12.5px">CAD PDF·이미지 판독 · 2026-11-05 정제</span>', dw.map(function (d) { return '<button class="doc" data-doc="' + d.id + '"><span class="kind">DWG · ' + esc(d.facility) + ' · ' + d.year + '</span><b>' + esc(d.title) + '</b><p class="mono" style="font-size:11px">' + esc(d.url) + '</p><span class="row">' + valPill('vision_extracted_needs_review') + (d.year < '2024' ? '<span class="pill">구버전 참고</span>' : '') + '</span></button>'; }).join(''));
    if (libFilter === 'all' || libFilter === 'tel') h += grid('연락처', D.contacts.map(function (c) { return '<div class="doc"><span class="kind">TEL</span><b>' + esc(c.name) + '</b><p>' + esc(c.what) + '</p><div class="row"><span class="mono" style="user-select:all;font-size:13px">' + esc(c.tel) + '</span><button class="btn sm" data-copy="' + esc(c.tel) + '">복사</button></div></div>'; }).join(''));
    return h;
  }

  /* ---------- 화면: 홀·도면 ---------- */
  var HALLS = {
    a: { name: 'Hall A', floor: '1F', area: '10,368㎡', booths: '520부스', load: '1.5 t/㎡', ceil: '7.5 / 9.0m', ceilNote: '배너 설치 높이는 가장자리 8.0m 기준', door: '최저 H 4.3m', rig: '호이스트 12기 · 1Point 125kg',
      flags: [{ t: '구역 분할 사용', d: '웹 공시는 "4개실 분할 사용 불가", 2024 도면에는 A1~A4 파티션선이 있어요. 분할 대관 가능 여부는 COEX 확인 전까지 단정하지 않아요.', src: { chunk: 'coex-dwg-hall-a-floor-2024#02-zones' } }],
      dw: ['coex-dwg-hall-a-floor-2024', 'coex-dwg-hall-a-ceiling-2024', 'coex-dwg-hall-a-banner-2024'], web: 'coex-hall-a' },
    b: { name: 'Hall B', floor: '1F', area: '8,010㎡ (S/S 포함)', booths: '360부스', load: '1.5 t/㎡', ceil: '9.5m', ceilNote: '스윙스페이스 6.2m', door: 'W 7.5 × H 4.3m · 2개소', rig: '배너 설비 표시 없는 판', flags: [{ t: '다용도실 면적 소수점 차이', d: '웹 60㎡, 2024 도면 60.7㎡ → 최신 도면 값을 씁니다.', ok: true, src: { chunk: 'coex-dwg-hall-b-floor-2024#02-loading-support' } }],
      dw: ['coex-dwg-hall-b-floor-2024'], web: 'coex-hall-b' },
    c: { name: 'Hall C', floor: '3F', area: '10,348㎡', booths: '520부스', load: '1.5 t/㎡', ceil: '8.0 / 12.3m', ceilNote: 'C2·C3 중앙 무주구간 12.3m', door: 'W 5.4 × H 5.0m · 4개소', rig: '호이스트 12기 · 1Point 150kg',
      flags: [{ t: 'C1 면적', d: '2024 CAD·웹 2,572㎡, 2018 매뉴얼 2,592㎡ → 2024 최신 CAD 기준으로 확정했어요.', ok: true, src: { chunk: 'coex-dwg-hall-c-floor-2024#02-zones' } }, { t: '다용도실 개수', d: '웹 4개소, 2018 매뉴얼 6개소, 2024 도면 5실 → 5실로 확정했어요.', ok: true, src: { chunk: 'coex-dwg-hall-c-floor-2024#04-support-rooms' } }],
      dw: ['coex-dwg-hall-c-floor-2024', 'coex-dwg-hall-c-ceiling-2024'], web: 'coex-hall-c' },
    d: { name: 'Hall D', floor: '3F', area: '7,281㎡ (S/S 포함)', booths: '360부스', load: '1.5 t/㎡', ceil: '17.5m', ceilNote: '전체 무주공간 · 스윙스페이스 9.3m', door: 'W 7.5 × H 4.3m · 2개소', rig: '—',
      flags: [{ t: 'D2 면적 표기', d: '웹 D2 3,645㎡ = 도면 중앙 729㎡ + D2 2,916㎡. 모순이 아니라 표기 차이예요.', ok: true, src: { chunk: 'coex-dwg-hall-d-floor-2024#01-overview' } }],
      dw: ['coex-dwg-hall-d-floor-2024'], web: 'coex-hall-d' },
    p: { name: 'THE PLATZ', floor: '2F', area: '2,224㎡', booths: '최대 114부스 (3×2m)', load: '—', ceil: '4.5m', ceilNote: '실사용 63 × 35.3 × 4.5m', door: '—', rig: '바텐 12개',
      flags: [{ t: '도면 해상도', d: '2010년 PNG 도면은 저해상도라 치수를 읽을 수 없어요. 고해상도 원본이 필요해요.', src: { chunk: 'coex-dwg-the-platz-floor-2010#01-layout' } }],
      dw: ['coex-dwg-the-platz-floor-2010'], web: 'coex-hall-the-platz' }
  };
  var dwSel = {};
  /* ---------- 홀 맵 (2D 기본 / 3D 전환 / 길찾기) ---------- */
  var MS = { mode: '2d', filter: 'all', sel: null, dest: null, from: null, pick: 'to', angle: -28, zoom: 1, q: '' };
  var mapRedraw = null;
  function hmModel(key) {
    var M0 = HallMap.model(key);
    return { hall: M0.hall, booths: M0.booths.map(function (b) {
      var a = S.assign[b.id];
      if (a) return Object.assign({}, b, { st: 'booked', co: a, assigned: true });
      if (b.st === 'mine' && S.role !== 'exhibitor') return Object.assign({}, b, { st: 'booked', co: '㈜한빛로보틱스' });
      return b;
    }) };
  }
  /* 길찾기 끝점 id → 대상: 'booth:C-112' 또는 출입구·시설 id (2026-11-19 출발도 자유 지정) */
  function mapResolve(M, id) {
    if (!id) return null;
    if (id.indexOf('booth:') === 0) { var bid = id.slice(6), b = M.booths.filter(function (x) { return x.id === bid; })[0]; return b ? { booth: true, id: id, x: b.x + 1.5, y: b.y + 1.5, n: b.id + (b.co ? ' · ' + b.co : '') } : null; }
    return HallMap.poiList(M).filter(function (p) { return p.id === id; })[0] || null;
  }
  function mapStart(M) {
    var f = mapResolve(M, MS.from);
    if (f) return { label: f.booth ? f.n : f.n, obj: f, pt: HallMap.anchor(M, f), custom: true };
    var mine = M.booths.filter(function (b) { return b.st === 'mine'; });
    if (S.role === 'exhibitor' && mine.length) { var a = mine[0], z = mine[mine.length - 1]; return { label: '내 부스 ' + a.id + '~' + z.id.split('-')[1], pt: [(a.x + z.x + 3) / 2, a.y + 1.5] }; }
    var g = M.hall.gates[0]; return { label: g.n, pt: [g.x, M.hall.h - .5] };
  }
  function mapDestObj(M) { return mapResolve(M, MS.dest); }
  function mapSet(id) {
    if (MS.pick === 'from') { MS.from = id; MS.pick = 'to'; if (MS.dest === id) MS.dest = null; }
    else { MS.dest = id; if (MS.from === id) MS.from = null; }
  }
  function mapBlock(key, opt) {
    opt = opt || {};
    var M = hmModel(key), H = M.hall, start = mapStart(M), dest = mapDestObj(M);
    var rt = dest ? HallMap.route(M, start.pt, dest) : null;
    var fromId = MS.from && start.custom ? MS.from : null;
    var booked = M.booths.filter(function (b) { return b.st === 'booked'; }).length, vac = M.booths.filter(function (b) { return b.st === 'vacant'; }).length;
    var sel = MS.sel && M.booths.filter(function (b) { return b.id === MS.sel; })[0];
    var nameN = {}; HallMap.poiList(M).forEach(function (p) { nameN[p.n] = (nameN[p.n] || 0) + 1; });
    var poiName = function (p) { var z = (H.zones.filter(function (z) { return p.x >= z.x && p.x < z.x + z.w; })[0] || {}).n; return p.n.replace('화물출입구 ', '화물 ') + (nameN[p.n] > 1 && z ? ' · ' + z : ''); };
    var pois = HallMap.poiList(M), groups = [['화물출입구', pois.filter(function (p) { return p.t === 'door'; })], ['주출입구', pois.filter(function (p) { return p.t === 'gate'; })], ['편의·부대시설', pois.filter(function (p) { return p.t !== 'door' && p.t !== 'gate'; })]];
    var h = '<section class="map-shell"><div class="card map-card"><div class="map-tools"><div class="seg" role="group" aria-label="보기 방식" style="width:150px"><button data-mm="2d" class="' + (MS.mode === '2d' ? 'on' : '') + '">2D 평면</button><button data-mm="3d" class="' + (MS.mode === '3d' ? 'on' : '') + '">3D 입체</button></div>'
      + '<div class="filters"><button data-mf="all" class="' + (MS.filter === 'all' ? 'on' : '') + '">전체 부스</button><button data-mf="vacant" class="' + (MS.filter === 'vacant' ? 'on' : '') + '">공실만</button></div>'
      + '<div class="legend-row" style="margin-left:auto">' + (H.mine.length && S.role === 'exhibitor' ? '<span><i style="background:var(--accent)"></i>내 부스</span>' : '') + '<span><i style="background:var(--map-booked)"></i>입실 ' + booked + '</span><span><i style="background:var(--map-vacant);border:1.5px dashed var(--map-vacant-line)"></i>공실 ' + vac + '</span><span><i style="background:var(--map-door)"></i>화물출입구</span><span><i style="background:var(--map-gate)"></i>주출입구</span></div></div>'
      + '<div class="map-stage">' + (MS.mode === '2d' ? '<div class="map-scroll">' + HallMap.svg2D(M, { sel: MS.sel, dest: MS.dest, from: fromId, route: rt, filter: MS.filter, mine: S.role === 'exhibitor', hi: opt.hi }) + '</div>'
        : '<canvas id="hm3d" aria-label="' + H.name + ' 3D 입체 보기"></canvas><div class="map-3d-ctl"><button data-rot="-15" aria-label="왼쪽으로 회전">⟲</button><button data-rot="15" aria-label="오른쪽으로 회전">⟳</button><button data-zm="1.15" aria-label="확대">＋</button><button data-zm="0.87" aria-label="축소">－</button></div><div class="map-hint">드래그해서 돌려 보세요</div>')
      + '</div><div class="row" style="padding:10px 14px;border-top:1px solid var(--line);justify-content:space-between"><span class="muted" style="font-size:12px">홀 외곽·구역·화물출입구 규격은 2024 CAD 기준 · 부스 배치·번호·예약 현황·편의시설 위치는 데모 개략값</span><button class="btn sm" data-cad="' + key + '">' + ic('doc') + '원본 CAD 도면</button></div></div>';
    h += '<div class="map-side">';
    if (opt.side) h += opt.side(M, sel);
    h += '<div class="card"><div class="card-h"><h2>길찾기</h2>' + (rt || MS.from ? '<button class="link-row" data-mclear="1">처음으로</button>' : '') + '</div><div class="card-b" style="display:flex;flex-direction:column;gap:12px">'
      + '<div class="nav-ends"><button class="nav-end from' + (MS.pick === 'from' ? ' on' : '') + '" data-mpick="from"><i></i><span><small>출발' + (start.custom ? '' : ' · 기본') + '</small><b>' + esc(start.custom && !start.obj.booth ? poiName(start.obj) : start.label) + '</b></span>' + (MS.pick === 'from' ? '<em>지도에서 고르는 중</em>' : '') + '</button>'
      + '<button class="nav-swap" data-mswap="1" aria-label="출발과 도착 바꾸기" title="출발·도착 바꾸기">⇅</button>'
      + '<button class="nav-end to' + (MS.pick === 'to' ? ' on' : '') + '" data-mpick="to"><i></i><span><small>도착</small><b>' + (dest ? esc(dest.booth ? dest.n : poiName(dest)) : '<span class="muted" style="font-weight:500">어디로 갈까요?</span>') + '</b></span>' + (MS.pick === 'to' ? '<em>지도에서 고르는 중</em>' : '') + '</button></div>'
      + '<p class="muted" style="font-size:12px;margin:-4px 0 0">' + (MS.pick === 'from' ? '출발할 곳을 지도나 아래 목록에서 누르세요. 부스·출입구·시설 어디든 돼요.' : '도착할 곳을 지도나 아래 목록에서 누르세요. 출발을 바꾸려면 출발 칸을 먼저 누르세요.') + '</p>'
      + '<form class="row" id="booth-find" style="flex-wrap:nowrap"><label class="sr" for="booth-q">부스 번호</label><input id="booth-q" placeholder="부스 번호 예) ' + H.letter + '-112" value="' + esc(MS.q) + '" style="flex:1;min-width:0;border:1px solid var(--line-2);border-radius:var(--r-sm);padding:7px 10px;background:var(--surface)"><button class="btn sm" type="submit">찾기</button></form>'
      + groups.map(function (g) { return '<div><div class="t-desc" style="margin-bottom:6px">' + g[0] + '</div><div class="poi-list">' + g[1].map(function (p) { return '<button data-mset="' + p.id + '" class="' + (MS.dest === p.id || MS.from === p.id ? 'on' : '') + '">' + (MS.from === p.id ? '출발 · ' : MS.dest === p.id ? '도착 · ' : '') + esc(poiName(p)) + '</button>'; }).join('') + '</div></div>'; }).join('')
      + (rt ? '<div style="border-top:1px solid var(--line);padding-top:12px"><div class="t-desc">도착 · ' + esc(dest.booth ? dest.n : poiName(dest)) + (dest.spec ? ' · ' + dest.spec : '') + '</div><div class="big-metric"><b>' + Math.round(rt.len) + 'm</b><span class="muted">도보 약 ' + Math.max(1, Math.round(rt.len / 70)) + '분</span></div><div class="nav-steps" style="margin-top:6px">' + rt.steps.map(function (s) { return '<div>' + esc(s.dir) + '으로 ' + s.d + 'm</div>'; }).join('') + '<div>도착</div></div></div>' : dest ? '<div class="verdict">경로를 찾지 못했어요.</div>' : '<p class="muted" style="font-size:12.5px;margin:0">가고 싶은 곳을 누르거나 지도의 부스를 눌러 보세요. 통로만 따라 가장 짧은 길을 계산해요.</p>')
      + '</div></div>';
    if (sel) h += '<div class="card"><div class="card-h"><h2>' + sel.id + '</h2>' + (sel.st === 'vacant' ? '<span class="pill ok">공실</span>' : sel.st === 'mine' ? '<span class="pill acc">내 부스</span>' : '<span class="pill">입실</span>') + '</div><div class="card-b" style="display:flex;flex-direction:column;gap:8px"><dl class="meta-grid"><dt>참가사</dt><dd>' + esc(sel.co || '—') + '</dd><dt>규격</dt><dd>3 × 3m (9㎡)</dd><dt>구역</dt><dd>' + esc((H.zones.filter(function (z) { return sel.x >= z.x && sel.x < z.x + z.w; })[0] || {}).n || '') + '</dd></dl>'
      + '<div class="row"><button class="btn sm primary" data-dest="booth:' + sel.id + '">여기로 길찾기</button><button class="btn sm" data-mfrom="booth:' + sel.id + '">여기서 출발</button>' + (opt.selAct ? opt.selAct(sel) : '') + '</div></div></div>';
    return h + '</div></section>';
  }
  function mapAfter() {
    var sc = $('.map-scroll');
    if (sc && sc.scrollWidth > sc.clientWidth) {
      var mk = sc.querySelector('.hm-b.sel') || sc.querySelector('.hm-pin.start') || sc.querySelector('.hm-you');
      if (mk) { var r = mk.getBoundingClientRect(), r0 = sc.getBoundingClientRect(); sc.scrollLeft += r.left - r0.left - sc.clientWidth / 2; }
    }
    var cv = $('#hm3d');
    if (!cv) { mapRedraw = function () {}; return; }
    var key = cv.closest('[data-hallkey]') ? cv.closest('[data-hallkey]').dataset.hallkey : 'c';
    var M = hmModel(key), start = mapStart(M), dest = mapDestObj(M), rt = dest ? HallMap.route(M, start.pt, dest) : null;
    mapRedraw = function () { HallMap.draw3D(cv, M, { angle: MS.angle, zoom: MS.zoom, route: rt, dest: MS.dest, from: MS.from, mine: S.role === 'exhibitor' }); };
    mapRedraw();
    var drag = null;
    cv.addEventListener('pointerdown', function (e) { drag = e.clientX; cv.setPointerCapture(e.pointerId); });
    cv.addEventListener('pointermove', function (e) { if (drag == null) return; MS.angle += (e.clientX - drag) * 0.4; drag = e.clientX; mapRedraw(); });
    cv.addEventListener('pointerup', function () { drag = null; });
  }
  window.addEventListener('resize', function () { if (mapRedraw && $('#hm3d')) mapRedraw(); });

  function viewHalls() {
    if (!hallSel) hallSel = ex().hallKey;
    var H = HALLS[hallSel];
    var h = '<div class="page-h"><div><h1>홀 맵·도면</h1><p>' + (S.role === 'exhibitor' && hallSel === ex().hallKey && !isPre() ? '보라색이 우리 부스예요. 가고 싶은 곳을 고르면 통로를 따라 길을 안내해요.' : '부스 입실·공실 현황과 길찾기를 볼 수 있어요.') + '</p></div><div class="hall-tabs" role="tablist">'
      + Object.keys(HALLS).map(function (k) { return '<button role="tab" aria-selected="' + (k === hallSel) + '" data-hall="' + k + '" class="' + (k === hallSel ? 'on' : '') + '">' + HALLS[k].name + (k === ex().hallKey && S.role === 'exhibitor' ? ' ·우리' : '') + '</button>'; }).join('') + '</div></div>';
    h += '<div class="spec"><div><small>위치</small><b>' + H.floor + '</b></div><div><small>면적</small><b>' + H.area + '</b></div><div><small>수용</small><b>' + H.booths + '</b></div><div><small>바닥 하중</small><b>' + H.load + '</b></div>'
      + '<div><small>천장고</small><b>' + H.ceil + '</b><small>' + H.ceilNote + '</small></div><div><small>화물출입구</small><b style="font-size:15px">' + H.door + '</b></div><div><small>천장 리깅</small><b style="font-size:15px">' + H.rig + (EMB.on && /1Point/.test(H.rig) ? '<small style="display:block;font-weight:500;color:var(--warn)">도면·협력업체 매뉴얼 값 · 시설운영규정은 100kg(문서마다 달라요)</small>' : '') + '</b></div><div><small>근거</small><span class="row" style="margin-top:4px">' + cite({ chunk: H.web + '#02-spec-detail' }, '웹') + '</span></div></div>';
    if (HallMap.HALLS[hallSel]) h += '<div data-hallkey="' + hallSel + '">' + mapBlock(hallSel) + '</div>';
    else h += '<div class="card"><div class="card-b"><div class="empty">THE PLATZ는 2010년 저해상도 도면만 있어 부스 맵을 만들지 않았어요. 고해상도 원본이 들어오면 같은 방식으로 추가할 수 있어요.</div></div></div>';
    h += '<section class="card"><div class="card-h"><h2>자료 간 차이 · 확인 필요</h2><button class="btn sm" data-cad="' + hallSel + '">도면 판독 내용 보기</button></div><div class="card-b grid g-2">'
      + H.flags.map(function (f) { return '<div class="verdict" style="' + (f.ok ? '' : 'background:var(--warn-weak)') + '">' + (f.ok ? '<span class="ck ok">✓</span>' : '<span class="ck warn">!</span>') + '<div style="flex:1;min-width:0"><b>' + esc(f.t) + '</b> ' + (f.ok ? '<span class="pill ok">결정됨</span>' : '<span class="pill warn">확인 필요</span>') + '<div class="t-desc" style="margin-top:4px">' + esc(f.d) + '</div><div style="margin-top:6px">' + cite(f.src) + '</div></div></div>'; }).join('') + '</div></section>';
    return h;
  }
  function openCad(key) {
    var H = HALLS[key], ids = H.dw;
    $('#drawer').innerHTML = '<div class="drawer-h"><div><span class="pill info">원본 CAD</span><h2 style="font-size:17px;margin-top:8px">' + H.name + ' 도면·판독 내용</h2><div class="muted" style="font-size:12.5px">2024 CAD PDF를 렌더링한 원본과 AI 판독 결과예요.</div></div><button class="icon-btn" data-act="close" aria-label="닫기">' + ic('x') + '</button></div><div class="drawer-b">'
      + ids.map(function (id) { var d = docOf(id); return '<div style="display:flex;flex-direction:column;gap:8px"><div class="row"><b>' + esc(d.title) + '</b>' + valPill('vision_extracted_needs_review') + '</div>' + (d.img ? '<div class="drawing" style="max-height:300px"><img src="' + d.img + '" alt="' + esc(d.title) + '"></div>' : '') + CH.filter(function (c) { return c.doc === id; }).map(function (c) { return '<div class="chunk"><b style="font-size:13px">' + esc(c.sec) + '</b><p>' + hl(c.text) + '</p></div>'; }).join('') + '</div>'; }).join('<hr style="border:0;border-top:1px solid var(--line);margin:8px 0">') + '</div>';
    $('#drawer').hidden = false; $('#scrim').hidden = false;
  }
  function hl(t) { return esc(t).replace(/\[(확인 필요|검증 메모)\]/g, '<mark>$1</mark>'); }

  /* ---------- 화면: 기업 정보 ---------- */
  function viewCompany() {
    var c = D.company;
    return '<div class="page-h"><div><h1>기업 정보·담당자</h1><p>신청서와 디렉토리에 자동으로 채워지는 정보예요.</p></div><span class="pill demo">데모 회사</span></div>'
      + '<section class="grid g-2"><div class="card"><div class="card-h"><h2>' + esc(c.name) + '</h2></div><div class="card-b"><dl class="meta-grid"><dt>사업자번호</dt><dd class="tnum">' + esc(c.biz) + '</dd><dt>업종</dt><dd>' + esc(c.industry) + '</dd><dt>주소</dt><dd>' + esc(c.address) + '</dd><dt>홈페이지</dt><dd>' + esc(c.homepage) + '</dd><dt>참가 전시</dt><dd>' + esc(D.exhibitions.approved.name) + ' · ' + esc(D.exhibitions.pre.name) + '</dd></dl></div></div>'
      + '<div class="card"><div class="card-h"><h2>담당자 ' + c.staff.length + '명</h2><button class="btn sm" data-act="invite">담당자 추가</button></div><div class="card-b table-wrap"><table class="stack"><thead><tr><th>이름</th><th>역할</th><th>연락처</th><th>부스 App</th></tr></thead><tbody>'
      + c.staff.map(function (s) { return '<tr><td><b>' + esc(s.name) + '</b></td><td data-l="역할">' + esc(s.role) + '</td><td data-l="연락처" class="tnum">' + esc(s.phone) + '</td><td data-l="App">' + (s.app ? '<span class="pill ok">권한 있음</span>' : '<span class="pill">없음</span>') + '</td></tr>'; }).join('')
      + '</tbody></table></div></div></section>';
  }

  /* ---------- 화면: 부스 App ---------- */
  function viewBooth() {
    var B = D.booth, body = '';
    if (boothTab === 'today') {
      var max = Math.max.apply(null, B.visitors), w = 300, hgt = 52, pts = B.visitors.map(function (v, i) { return [i * (w / (B.visitors.length - 1)), hgt - 4 - (v / max) * (hgt - 10)]; });
      var line = pts.map(function (p, i) { return (i ? 'L' : 'M') + p[0].toFixed(1) + ' ' + p[1].toFixed(1); }).join(' ');
      body = '<div class="alert"><b>주최사 공지 09:20</b><br>' + esc(B.notice) + '</div>'
        + '<div class="ph-card"><div class="row" style="justify-content:space-between"><b>오늘 방문객</b><span class="muted" style="font-size:12px">09:30 개장 이후</span></div><div class="grid" style="grid-template-columns:repeat(3,1fr);gap:8px;margin:10px 0"><div><small class="muted">방문</small><div class="k-v tnum" style="font-size:22px;font-weight:700">' + B.visits + '</div></div><div><small class="muted">리드</small><div class="tnum" style="font-size:22px;font-weight:700">' + B.leads + '</div></div><div><small class="muted">Hot</small><div class="tnum" style="font-size:22px;font-weight:700;color:var(--bad)">' + B.hot + '</div></div></div>'
        + '<svg class="spark" viewBox="0 0 300 56" preserveAspectRatio="none" role="img" aria-label="시간대별 방문객"><path d="' + line + ' L300 56 L0 56 Z" fill="var(--accent-weak)"/><path d="' + line + '" fill="none" stroke="var(--accent)" stroke-width="2"/><circle cx="' + pts[pts.length - 1][0] + '" cy="' + pts[pts.length - 1][1] + '" r="3.5" fill="var(--accent)"/></svg></div>'
        + '<div class="ph-card"><b>오늘 일정</b>' + B.schedule.map(function (s) { return '<div style="display:flex;gap:10px;padding:8px 0;border-bottom:1px solid var(--line);font-size:13px"><span class="tnum muted">' + s.t + '</span><span style="flex:1">' + esc(s.title) + '</span><span class="pill ' + (s.s === '확정' ? 'acc' : '') + '">' + s.s + '</span></div>'; }).join('') + '</div>'
        + '<div class="ph-card"><b>마감 점검 · 매일 종료 후</b><label class="todo" style="padding:8px 0"><input type="checkbox" id="b1"><div class="tx" style="font-size:13px">커피머신 급배수 누수 점검<div style="margin-top:4px">' + cite({ label: '급배수 주의사항 서약 3항' }) + '</div></div></label><label class="todo" style="padding:8px 0"><input type="checkbox" id="b2"><div class="tx" style="font-size:13px">시연 장비 전원 차단<div style="margin-top:4px">' + cite({ label: '시설운영규정 p.9' }) + '</div></div></label></div>'
        + '<div class="ph-card"><b>오늘 알아둘 것</b><p style="margin:6px 0;font-size:13px">전시 기간에는 화물차 무료주차가 되지 않아요. 전시장 입출구 인근 50% 할인 주차권(QR)을 쓰세요.</p>' + cite({ chunk: 'coex-parking-information#02-parking-by-period' }) + '</div>';
    } else if (boothTab === 'leads') {
      body = '<button class="btn primary" data-act="scan" style="justify-content:center">' + ic('scan') + '명함 스캔해서 리드 등록</button>' + B.leadsList.map(function (l) { return '<div class="ph-card"><div class="row" style="justify-content:space-between"><b>' + esc(l.name) + ' · ' + esc(l.co) + '</b><span class="pill ' + (l.grade === 'Hot' ? 'bad' : l.grade === 'Warm' ? 'warn' : '') + '">' + l.grade + '</span></div><div class="t-desc">' + esc(l.interest) + ' · ' + l.time + '</div></div>'; }).join('');
    } else if (boothTab === 'req') {
      body = '<div class="grid" style="grid-template-columns:1fr 1fr;gap:8px">' + ['전기', '누수', '인터넷', '청소'].map(function (x) { return '<button class="btn" data-act="req" style="justify-content:center;padding:14px">' + x + ' 요청</button>'; }).join('') + '</div>'
        + B.requests.map(function (r) { return '<div class="ph-card"><div class="row" style="justify-content:space-between"><b style="font-size:13px">' + esc(r.title) + '</b><span class="pill ' + (r.state === '완료' ? 'ok' : 'warn') + '">' + r.state + '</span></div><div class="t-desc">' + esc(r.who) + ' · ' + r.time + '</div></div>'; }).join('')
        + '<div class="ph-card" style="font-size:12.5px">홀매니저실 <span class="mono" style="user-select:all">02-6000-1143~5</span></div>';
    } else {
      body = '<div class="ph-card" style="font-size:13px">현장 AI는 웹 어시스턴트와 같은 근거를 써요.</div><div class="follow">' + (EMB.on ? ['출입증은 언제 어디서 받아요?', '철거는 몇 시부터 해요?', '타카 써도 돼요?'] : ['전시 기간 중 급배수 점검은?', '의무실이랑 물품보관소 어디야?', '홀매니저실 연락처']).map(function (q) { return '<button data-q="' + q + '">' + q + '</button>'; }).join('') + '</div>';
    }
    var tabs = [['today', 'home', '오늘'], ['leads', 'users', '리드'], ['scan', 'scan', '스캔'], ['req', 'alert', '요청'], ['ai', 'spark', 'AI']];
    return '<div class="page-h"><div><h1>부스 App</h1><p>전시 기간에 부스 스태프가 휴대폰으로 쓰는 화면이에요. 오른쪽은 같은 데이터를 본사에서 보는 모습이에요.</p></div><a class="btn" href="#home">← 웹 대시보드로</a></div><div class="phone-wrap booth-split"><div class="phone"><div class="ph-status"><span class="tnum">10:52</span><span>LTE ▮▮▮</span></div>'
      + '<div class="ph-head"><div class="row" style="justify-content:space-between"><b style="font-size:16px">C-228 한빛로보틱스</b><span class="pill ok">● 운영 중</span></div><div class="t-desc">전시 2일차 · 11.26 (목) · Hall C</div></div><div class="ph-body">' + body + '</div>'
      + '<div class="ph-tabs">' + tabs.map(function (t) { return '<button data-bt="' + t[0] + '" class="' + (boothTab === t[0] ? 'on' : '') + '">' + ic(t[1]) + t[2] + '</button>'; }).join('') + '</div></div>' + boothHQ() + '</div>';
  }
  /* 2026-11-19 팀 요청(인터뷰 (가)): 휴대폰 옆 빈 공간에 '본사에서 보는 같은 데이터'. 휴대폰에서 등록한 리드·요청이 본사 화면에 그대로 모인다는 걸 보여 준다(데모 값). */
  function boothHQ() {
    var B = D.booth, hot = B.leadsList.filter(function (l) { return l.grade === 'Hot'; }), mx = Math.max.apply(null, B.visitors);
    var slots = ['09:30', '10:30', '11:30', '12:30', '13:30', '14:30', '15:30', '16:30'];
    var stc = { '부스': 'ok', '미팅': 'acc', '휴식': '' };
    return '<aside class="booth-hq" aria-label="본사에서 보는 같은 데이터"><div class="bhq-h"><div><b>본사에서 보는 같은 데이터</b><div class="t-desc">휴대폰에서 등록한 리드·요청이 본사 대시보드에 바로 모여요</div></div><span class="pill ok"><i class="live-dot"></i>실시간 · 데모</span></div>'
      + '<div class="bhq-kpi">' + [['방문', B.visits, ''], ['리드', B.leads, ''], ['Hot', B.hot, 'bad'], ['리드 전환', Math.round(B.leads / B.visits * 100) + '%', 'acc']].map(function (k) { return '<div><small>' + k[0] + '</small><b class="tnum ' + k[2] + '">' + k[1] + '</b></div>'; }).join('') + '</div>'
      + '<div class="card"><div class="card-h"><h2>시간대별 방문</h2><span class="muted" style="font-size:12px">오늘 · 1시간 단위</span></div><div class="card-b"><div class="bhq-bars" role="img" aria-label="시간대별 방문객 막대">' + B.visitors.map(function (v, i) { return '<div title="' + slots[i] + ' · ' + v + '명"><span class="tnum">' + v + '</span><i style="height:' + Math.round(v / mx * 100) + '%"' + (v === mx ? ' class="pk"' : '') + '></i><small>' + slots[i].slice(0, 2) + '</small></div>'; }).join('') + '</div></div></div>'
      + '<div class="card"><div class="card-h"><h2>Hot 리드 <span class="pill bad">' + hot.length + '</span></h2><a class="btn sm" href="#ex-mail">' + ic('mail', ' width="14" height="14"') + '후속 메일</a></div><div class="table-wrap"><table class="stack"><thead><tr><th>이름 · 회사</th><th>관심</th><th>등록</th></tr></thead><tbody>'
      + hot.map(function (l) { return '<tr><td><b>' + esc(l.name) + '</b><div class="t-desc">' + esc(l.co) + '</div></td><td data-l="관심" style="font-size:12.5px">' + esc(l.interest) + '</td><td data-l="등록" class="tnum muted" style="font-size:12.5px">' + l.time + '</td></tr>'; }).join('') + '</tbody></table></div></div>'
      + '<div class="bhq-2"><div class="card"><div class="card-h"><h2>스태프</h2><span class="muted" style="font-size:12px">' + B.staff.filter(function (x) { return x.st !== '휴식'; }).length + ' / ' + B.staff.length + '명 근무</span></div><div class="card-b" style="padding-top:4px">'
      + B.staff.map(function (x) { return '<div class="bhq-row"><span class="av">' + esc(x.name.slice(0, 1)) + '</span><span style="flex:1;min-width:0"><b>' + esc(x.name) + '</b> <small class="muted">' + esc(x.role) + '</small></span><span class="tnum muted" style="font-size:12px">리드 ' + x.leads + '</span><span class="pill ' + stc[x.st] + '">' + x.st + '</span></div>'; }).join('') + '</div></div>'
      + '<div class="card"><div class="card-h"><h2>현장 요청</h2></div><div class="card-b" style="padding-top:4px">' + B.requests.map(function (r) { return '<div class="bhq-row"><span style="flex:1;min-width:0;font-size:13px">' + esc(r.title) + '<div class="t-desc">' + esc(r.who) + ' · ' + r.time + '</div></span><span class="pill ' + (r.state === '완료' ? 'ok' : 'warn') + '">' + r.state + '</span></div>'; }).join('') + '</div></div></div>'
      + '</aside>';
  }

  /* ---------- AI 어시스턴트 엔진 (데모: 준비된 시나리오 + 데이터셋 검색) ---------- */
  function C(id) { return { chunk: id }; }
  function G(l) { return { label: l }; }
  var SCRIPTS = [
    { re: /지연\s?참가사|독려\s?대상|진행률.*낮/, run: function () {
      var L = D.exhibitorsList.map(function (e) { var d = exDocs(e); return { e: e, d: d, p: d[0] / d[1] }; }).filter(function (x) { return x.e.late || x.p < .5; }).sort(function (a, b) { return a.p - b.p; });
      return { steps: [['참가사 ' + D.exhibitorsList.length + '곳의 서류 진행률을 계산했어요', '필수 서류 기준'], ['도면 마감(11.06)과 대조했어요', '진행률 50% 미만 ' + L.length + '곳']],
        html: '<p>필수 서류 진행률이 50% 아래인 참가사는 <b>' + L.length + '곳</b>이에요.</p><ul>' + L.map(function (x) { return '<li><b>' + esc(x.e.co) + '</b> · ' + x.d[0] + '/' + x.d[1] + ' (' + Math.round(x.p * 100) + '%) · 담당 ' + esc(x.e.mgr) + (x.e.late ? ' · 지연' : '') + '</li>'; }).join('') + '</ul><p>부스 디자인 도면 마감은 <b>11.06</b>이에요. 참가사 현황에서 골라 한 번에 독려할 수 있어요.</p>',
        cites: [G('참가업체 매뉴얼(데모) 제출 일정')], follow: ['참가사 현황 열기', '참가사 문의 많이 온 주제는?'] }; } },
    { re: /문의.*(주제|많이|자주)/, run: function () { return {
      steps: [['문의함을 분류했어요', '최근 문의 ' + allInq().length + '건']],
      html: '<p>최근 문의는 <b>반입·주차</b>와 <b>시설 규정</b>이 가장 많아요.</p><ul><li>반입·화물출입구·주차 2건 · 근거 문서로 바로 답할 수 있어요[1]</li><li>천장 배너 하중 1건 · Hall C 1Point 150kg 기준[2]</li><li>급배수(커피머신) 1건</li><li>출입증 추가 발급·바닥 앵커 2건 · 매뉴얼에 기준이 없어 운영사 확인이 필요해요</li></ul>',
      cites: [C('coex-dwg-hall-c-floor-2024#03-loading'), C('coex-dwg-hall-c-ceiling-2024#01-rigging')], follow: ['문의 관리 열기', '서류 지연 참가사 정리해줘'] }; } },
    { re: /회신률|회신\s?현황/, run: function (q) {
      var kind = /협력/.test(q) || S.role === 'operator' ? 'partner' : 'prospect', L = mailsAll().filter(function (m) { return m.kind === kind && m.st === 'sent'; });
      var to = L.reduce(function (n, m) { return n + m.to.length; }, 0), op = L.reduce(function (n, m) { return n + m.open; }, 0), rp = L.reduce(function (n, m) { return n + m.reply; }, 0);
      return { steps: [['메일 발송 기록을 모았어요', (kind === 'partner' ? '협력업체' : '개별섭외업체') + ' ' + L.length + '건'], ['열람·회신을 집계했어요', '데모 집계']],
        html: L.length ? '<p>' + (kind === 'partner' ? '협력업체' : '개별섭외업체') + '에 보낸 메일 ' + L.length + '건, 받은 곳 ' + to + '곳 중 <b>' + rp + '곳이 회신</b>했어요. 회신률 ' + Math.round(rp / to * 100) + '%, 열람 ' + op + '곳이에요.</p><ul>' + L.map(function (m) { return '<li>' + esc(m.title) + ' · ' + m.to.length + '곳 · 열람 ' + m.open + ' · 회신 ' + m.reply + '</li>'; }).join('') + '</ul><p>안 읽은 곳에는 제목을 바꿔 한 번 더 보내 보세요.</p>' : '<p>아직 보낸 메일이 없어요.</p>',
        cites: [], follow: ['콜드메일 열기'] }; } },
    { re: /먼저\s?승인|승인.*(우선|순서)/, run: function () {
      var L = reqAll().filter(function (r) { return reqState(r).stage === 'op'; }).sort(function (a, b) { return a.due < b.due ? -1 : 1; });
      return { steps: [['통합 승인함을 확인했어요', '승인 대기 ' + L.length + '건'], ['마감과 안전 항목으로 정렬했어요', '위험물·하중 우선']],
        html: '<p>운영사 승인 대기 <b>' + L.length + '건</b>을 마감순으로 정리했어요. 위험물처럼 안전과 관련된 건은 먼저 보세요.[1]</p><ol>' + L.map(function (r) { return '<li><b>' + md(r.due) + '</b> ' + esc(r.co) + ' · ' + esc(r.title) + (r.type === '위험물' ? ' · 안전 확인 필요' : '') + '</li>'; }).join('') + '</ol>',
        cites: [G('이용안내서 p.57')], follow: ['통합 승인함 열기'] }; } },
    { re: /커피|급배수|싱크|물\s?쓰/, not: /점검|누수/, run: function () { return {
      steps: [['이 전시회 매뉴얼을 찾았어요', '기술지원 신청 마감'], ['코엑스 규정을 살펴봤어요', '급배수 주의사항 1~3항'], ['우리 제출 현황과 대조했어요', '급배수 신청 미착수']],
      html: '<p>급배수는 직접 설치할 수 없고 <b>코엑스에 등록된 서비스협력업체</b>가 시공해야 해요.[1]</p><ol><li>기술지원 신청서에 급배수 사용을 표기하세요. 이 전시회는 주최사가 <b>11.16</b>까지 취합해요.[2]</li><li>급배수 사용 서약서에 전시주최·참가업체·공사업체가 모두 날인해요.[1]</li><li>배수관은 장비와 1:1로 연결하고, 중간에 T관으로 잇는 공사는 금지예요.[1]</li></ol><p>지금 우리 회사 상태: <span class="pill">미착수</span> · 마감까지 11일 남았어요.</p>',
      cites: [G('급배수 주의사항 서약 1~3항'), G('참가업체 매뉴얼(데모) p.14')],
      follow: ['서약서 양식 받기', '전시 기간 중 급배수 점검은?', '시공업체는 어떻게 찾아?'] }; } },
    { re: /누수|급배수\s?점검|기간\s?중.*급배수/, run: function () { return {
      steps: [['코엑스 규정을 살펴봤어요', '급배수 주의사항 3항']],
      html: '<p>전시 기간에는 <b>매일 행사 종료 후</b> 누수 여부를 확인하세요.[1] 부스 App의 "마감 점검"에 매일 체크 항목으로 들어가 있어요.</p>',
      cites: [G('급배수 주의사항 서약 3항')], follow: ['부스 App 열기', '홀매니저실 연락처'] }; } },
    { re: /도면.*(반려|고치|수정)|반려.*도면/, run: function () { return {
      steps: [['제출 이력을 확인했어요', 'C228_layout_v2.pdf · 11.03 반려'], ['이용안내서 기준을 찾았어요', 'p.26 부스 도면 요건'], ['수정본을 점검했어요', '6개 항목 중 3개 미충족']],
      html: '<p>11.03 반려 사유는 <b>통로 너비·벽면 이격거리 표기 누락</b>과 <b>독립부스 색상 미구분</b>이에요.[1] 수정본(v3 초안)에도 세 항목이 그대로 남아 있어요.</p><ol><li>통로 쪽 너비 치수를 넣어 주세요.</li><li>벽면 이격거리를 표기해 주세요.</li><li>독립부스 구역을 색상으로 구분하고 A3 3부로 출력해요.[1]</li></ol><p>부스 높이 4.5m는 Hall C 천장고(8.0m) 안이지만, 주최사 높이 제한은 별도로 확인이 필요해요.[2]</p>',
      cites: [G('이용안내서 p.26'), C('coex-dwg-hall-c-ceiling-2024#01-rigging')], follow: ['AI 사전 점검 열기', '박정훈 님에게 수정 요청 초안 써줘'] }; } },
    { re: /전기|기술지원\s?신청/, run: function () { return {
      steps: [['작성 중인 신청서를 열었어요', '기술지원신청서_작성중.xlsx'], ['필수 기재 항목과 비교했어요', '5개 중 4개 완료']],
      html: '<p>전기 신청서는 거의 다 됐어요. <b>계약자 직인</b>만 비어 있어요.[1] 전력 용량(단상 220V 5kW), 사용 시간, 분전반 위치, A3 도면은 모두 들어가 있어요.</p><p>주최사 취합 마감은 <b>11.16</b>이에요.</p>',
      cites: [G('이용안내서 p.26')], follow: ['급배수도 같이 신청해야 해?', '이번 주 마감 뭐 있어?'] }; } },
    { re: /분할|A1|A4|나눠|나누어/, run: function () { return {
      steps: [['COEX 웹 공시를 확인했어요', 'Hall A 상세정보'], ['2024 CAD 도면을 확인했어요', 'Hall A 평면도 구역 표기'], ['두 자료를 비교했어요', '내용 불일치']],
      hold: '두 자료가 서로 달라 가능 여부를 확정하지 않았어요.',
      html: '<p><b>웹 공시</b>에는 Hall A가 "4개실 분할 사용 불가"로 되어 있어요.[1] 반면 <b>2024 CAD 평면도</b>에는 A1~A4 구역(각 2,592㎡)과 구역 경계 파티션선이 표시되어 있어요.[2]</p><p>도면 표시만으로 구역별 분할 대관이 된다고 볼 수는 없어요. 분할 대관이 필요하면 코엑스 전시서비스팀(02-6000-1112)에 확인해 주세요.</p>',
      cites: [C('coex-hall-a#02-spec-detail'), C('coex-dwg-hall-a-floor-2024#02-zones')], follow: ['Hall A 도면 보기', 'Hall B는 분할 돼?', '정기대관 절차 알려줘'] }; } },
    { re: /hall\s?b.*분할|B홀.*분할/i, run: function () { return {
      steps: [['COEX 웹 공시를 확인했어요', 'Hall B 상세정보']],
      html: '<p>Hall B는 <b>2개실 분할 사용이 가능</b>하다고 공시되어 있어요. B1·B2 각 3,645㎡예요.[1][2]</p>',
      cites: [C('coex-hall-b#02-spec-detail'), C('coex-dwg-hall-b-floor-2024#01-overview')], follow: ['Hall B 도면 보기'] }; } },
    { re: /배너|호이스트|리깅|매달|하중/, run: function () { return {
      steps: [['Hall C 천장평면도를 확인했어요', '2024 CAD p.2']],
      html: '<p>Hall C에는 전동식 포인트 호이스트가 <b>12기</b> 있고, 1기당 4Point예요. <b>1Point 적정 인양하중은 150kg</b>이에요.[1]</p><ul><li>천장고: C2·C3 중앙 무주구간 12.3m, 그 외 8.0m</li><li>참고로 Hall A는 1Point 125kg이라 더 낮아요.[2]</li></ul><p>천장 배너를 쓰면 "천장 배너·호이스트 사용 신청"이 필수 서류로 추가돼요.</p>',
      cites: [C('coex-dwg-hall-c-ceiling-2024#01-rigging'), C('coex-dwg-hall-a-banner-2024#01-rigging')], follow: ['조건별 필수 판정 열기', 'Hall C 도면 보기'] }; } },
    { re: /(hall\s?a|a홀).*(화물|출입구|반입)/i, run: function () { return {
      steps: [['Hall A 평면도를 확인했어요', '2024 CAD 북측 화물출입구']],
      html: '<p>Hall A 북측 화물출입구는 위치마다 크기가 달라요. 가장 낮은 곳은 <b>A4 쪽 W 6.5m × H 4.3m</b>이고, 나머지는 높이 5.5m예요.[1] 반입 차량·장비 높이를 출입구별로 맞춰 보세요.</p>',
      cites: [C('coex-dwg-hall-a-floor-2024#03-loading')], follow: ['Hall A 도면 보기', '1층 로딩독 동선은?'] }; } },
    { re: /화물\s?출입구|반입\s?(문|규격|크기)|출입구\s?(크기|높이)/, run: function () { return {
      steps: [['Hall C 평면도를 확인했어요', '2024 CAD 북측']],
      html: '<p>Hall C 북측 화물출입구는 <b>4개소, 모두 W 5.4m × H 5.0m</b>예요.[1] 우리 부스(C-228)와 가까운 출입구는 반입 시간대 배정(설치 1일차 08:00–11:00)과 함께 주최사에 확인해 주세요.</p><p>HB-7 시연 장비를 실은 차량이나 지게차 높이가 5.0m를 넘지 않는지 확인이 필요해요.</p>',
      cites: [C('coex-dwg-hall-c-floor-2024#03-loading')], follow: ['3층 로딩독 어떻게 들어가?', '준비기간 화물차 무료주차 조건은?'] }; } },
    { re: /로딩|동선|진입/, run: function () { return {
      steps: [['COEX 주차안내를 확인했어요', '화물차 로딩독 진입 동선']],
      html: '<p>Hall C·D(3층)는 테헤란로에서 현대백화점을 끼고 우회전한 뒤, 전방 200m 우측 <b>서문 GATE로 들어가 바로 우회전</b>해서 지상 3층까지 올라가요.[1] Hall A·B(1층)는 서문 GATE로 들어가 직진하면 돼요.</p>',
      cites: [C('coex-parking-information#01-loading-dock-route')], follow: ['준비기간 화물차 무료주차 조건은?'] }; } },
    { re: /화물차|트럭|무료\s?주차/, run: function () { return {
      steps: [['COEX 주차안내를 확인했어요', '화물차 무료주차 대상·적용과정'], ['우리 일정과 맞춰 봤어요', '준비 11.23–24 · 철거 11.27']],
      html: '<p>준비·철거 기간에만 <b>작업용 화물차</b>에 무료주차가 적용돼요.[1]</p><ul><li>대상: 1톤 이상 화물차(트럭)와 승합차(번호 앞자리 7·8·9)</li><li>시간: 코엑스 진입 후 <b>1일 1회 3시간</b>, 차량 수 제한 없음</li><li>출차할 때 경비원에게 작업차량 QR 등록을 안내받아요.[2]</li></ul><p>승용·SUV는 해당되지 않고, 전시 기간(11.25–27)에는 무료주차가 없어요.[3]</p>',
      cites: [C('coex-parking-information#03-truck-free-parking'), C('coex-parking-information#04-truck-free-parking'), C('coex-parking-information#02-parking-by-period')], follow: ['전시기간 주차권 사전구매는?', '3층 로딩독 어떻게 들어가?'] }; } },
    { re: /주차권|사전\s?구매|카카오/, run: function () { return {
      steps: [['COEX 주차안내를 확인했어요', '주차권 사전구매']],
      html: '<p>참가업체는 <b>카카오 T 주차 For Manager</b> 계정을 만들고 운영업체 승인을 받은 뒤 온라인으로 할인권·주차권을 살 수 있어요.[1]</p><ul><li>가입할 때 입주사명은 "전시회명 + 회사명"으로 적어요. 예) 소싱인마켓 2026 한빛로보틱스</li><li>3일 이상 연속된 일자만 살 수 있고, 등록 후 차량 변경·환불이 안 돼요.</li><li>승인 문의: 코엑스 주차관리실 02-6002-7130</li></ul>',
      cites: [C('coex-parking-information#05-parking-pass-prepurchase')], follow: ['준비기간 화물차 무료주차 조건은?'] }; } },
    { re: /정기\s?대관|대관\s?절차|대관/, run: function () { return {
      steps: [['COEX 정기대관 안내를 확인했어요', '5단계 절차']],
      html: '<p>코엑스 정기대관은 5단계로 진행돼요.[1]</p><ol><li><b>신청</b> · 2년 뒤 개최 전시회를 받아요. 공고 후 약 1개월 접수[2]</li><li><b>배정작업</b> · 신청 시기와 규모 기준</li><li><b>배정심의</b> · 대관운영위원회</li><li><b>조정</b> · 시기·면적 조정 신청</li><li><b>계약체결</b></li></ol><p>참가기업이 아니라 주최사가 진행하는 절차예요.</p>',
      cites: [C('coex-lease-procedure#01-process-overview'), C('coex-lease-procedure#02-step1-application')], follow: ['대관문의는 어떻게 해?'] }; } },
    { re: /홀매니저|연락처|전화/, run: function () { return {
      steps: [['연락처를 찾았어요', 'Library · 연락처']],
      html: '<p>코엑스 <b>홀매니저실</b>은 전시장 현장운영과 기술지원 창구예요. 번호는 <span class="mono" style="user-select:all">02-6000-1143~5, 1148</span>이에요.[1]</p>',
      cites: [G('이용안내서 p.13')], follow: ['Library 연락처 전체 보기'] }; } },
    { re: /의무실|물품\s?보관|휠체어|편의/, run: function () { return {
      steps: [['COEX 편의시설 안내를 확인했어요', '1층 편의시설']],
      html: '<p>의무실, 물품보관소, 휠체어 대여는 모두 <b>1층</b>에 있어요.[1][2][3] 정확한 위치는 각 근거의 원문을 눌러 확인하세요.</p>',
      cites: [C('coex-amenities#03-medical-room'), C('coex-amenities#09-storage'), C('coex-amenities#05-wheelchair')], follow: ['홀매니저실 연락처'] }; } },
    { re: /이번\s?주|마감\s?뭐|할\s?일/, run: function () {
      var list = D.tasks.filter(function (t) { return !S.done[t.id] && days(t.due) <= 7; });
      return { steps: [['세부 일정표를 확인했어요', '7일 내 마감 ' + list.length + '건']],
        html: '<p>7일 안에 마감되는 일은 <b>' + list.length + '건</b>이에요.</p><ul>' + list.map(function (t) { return '<li><b>' + md(t.due) + '</b> ' + esc(t.title) + ' · ' + esc(t.owner) + '</li>'; }).join('') + '</ul>',
        cites: [], follow: ['세부 일정표 열기', '도면 반려 사유 고치려면?'] }; } },
    { re: /수정 요청 초안|초안/, run: function () { return {
      steps: [['반려 사유와 점검 결과를 묶었어요', '보낼 사람: 박정훈']],
      html: '<p>아래 초안을 복사해서 쓰세요. 보내기 전에 내용을 확인해 주세요.</p><div class="quote" style="font-size:13px">정훈님, C-228 부스 도면이 11.03 반려됐어요. 수정본에 아래 세 가지를 반영해 11.06까지 다시 부탁드려요.<br>1) 통로 쪽 너비 치수 2) 벽면 이격거리 3) 독립부스 색상 구분(A3 3부)</div>',
      cites: [G('이용안내서 p.26')], follow: ['AI 사전 점검 열기'] }; } }
  ];
  var CLARIFY = { re: /^\s*주차\s*\??$|주차\s*(어떻게|알려|안내)\s*\??$/, ask: '어떤 주차를 찾으세요?', opts: ['준비기간 화물차 무료주차 조건은?', '전시기간 주차권 사전구매는?', '3층 로딩독 어떻게 들어가?'] };
  var NAV_FOLLOW = { 'AI 사전 점검 열기': 'check', '조건별 필수 판정 열기': 'check', 'Hall A 도면 보기': 'halls:a', 'Hall B 도면 보기': 'halls:b', 'Hall C 도면 보기': 'halls:c', '세부 일정표 열기': 'schedule', '부스 App 열기': 'booth', 'Library 연락처 전체 보기': 'library:tel', '서약서 양식 받기': 'toast', '시공업체는 어떻게 찾아?': 'toast', '참가사 현황 열기': 'org-exhibitors', '문의 관리 열기': 'org-inbox', '콜드메일 열기': 'mail', '통합 승인함 열기': 'op-approvals' };

  function bigrams(s) { s = s.toLowerCase().replace(/[^0-9a-z가-힣]/g, ''); var o = []; for (var i = 0; i < s.length - 1; i++) o.push(s.substr(i, 2)); return o; }
  function retrieve(q) {
    var qb = bigrams(q); if (!qb.length) return [];
    var hall = (q.match(/hall\s?([a-d])|([a-d])\s?홀/i) || []);
    var hk = (hall[1] || hall[2] || '').toUpperCase();
    return CH.map(function (c) {
      var t = (c.sec + ' ' + c.text).toLowerCase().replace(/[^0-9a-z가-힣]/g, ''), hit = 0;
      qb.forEach(function (b) { if (t.indexOf(b) >= 0) hit++; });
      var sc = hit / qb.length; if (hk && c.facility && c.facility.indexOf('Hall ' + hk) === 0) sc += .25;
      return { c: c, s: sc };
    }).filter(function (x) { return x.s >= .45; }).sort(function (a, b) { return b.s - a.s; }).slice(0, 3);
  }
  function answer(q) {
    if (CLARIFY.re.test(q)) return { steps: [['질문 범위를 확인했어요', '주차 관련 문서 6건']], ask: CLARIFY.ask, opts: CLARIFY.opts };
    for (var i = 0; i < SCRIPTS.length; i++) { var s = SCRIPTS[i]; if (s.re.test(q) && !(s.not && s.not.test(q))) return s.run(q); }
    var r = retrieve(q);
    if (!r.length) return { steps: [['이 전시회 매뉴얼과 COEX 데이터를 찾아봤어요', '맞는 근거 없음']], hold: '근거를 찾지 못해 답을 확정하지 않았어요.',
      html: '<p>지금 등록된 문서에서는 이 질문에 답할 근거를 찾지 못했어요. 행사별 규정이면 주최사 사무국에, 시설·현장 문의는 홀매니저실(<span class="mono">02-6000-1143~5</span>)에 확인해 주세요.</p>', cites: [], follow: ['커피머신 급배수 신청', '준비기간 화물차 무료주차 조건은?'] };
    return { steps: [['COEX 데이터셋을 검색했어요', '관련 근거 ' + r.length + '건'], ['원문을 발췌했어요', '데모: 생성형 요약 대신 원문 그대로']],
      html: '<p>찾은 근거를 원문 그대로 보여드려요. 실제 서비스에서는 이 근거로 답을 요약해요.</p><ul>' + r.map(function (x, k) { var t = x.c.text.replace(/\[검증 메모\].*$/, ''); return '<li>' + esc(t.length > 180 ? t.slice(0, 180) + '…' : t) + '[' + (k + 1) + ']</li>'; }).join('') + '</ul>',
      cites: r.map(function (x) { return C(x.c.id); }), follow: ['홀매니저실 연락처'] };
  }
  function ansHtml(res, mi) {
    var h = '<div class="msg-a">';
    if (res.steps) h += '<button class="steps" aria-expanded="false" data-steps="' + mi + '">' + ic('chev') + res.steps.length + '가지 업무를 진행했어요</button><div class="step-list" id="st-' + mi + '" hidden>' + res.steps.map(function (s) { return '<div>✓ ' + esc(s[0]) + ' <em>· ' + esc(s[1]) + '</em></div>'; }).join('') + '</div>';
    if (res.ask) return h + '<div class="ask"><b>' + esc(res.ask) + '</b><span class="muted" style="font-size:12px">하나 선택</span><div class="opts">' + res.opts.map(function (o, i) { return '<button data-q="' + esc(o) + '"><i>' + (i + 1) + '</i>' + esc(o) + '</button>'; }).join('') + '</div></div></div>';
    var body = (res.html || '').replace(/\[(\d)\]/g, function (m, n) { return '<sup class="n" data-ci="' + mi + ':' + (n - 1) + '" title="근거 ' + n + '">' + n + '</sup>'; });
    h += '<div class="ans">' + (res.hold ? '<div class="hold">' + ic('alert', ' width="16" height="16" style="flex:none;margin-top:2px"') + '<span><b>확정 보류</b> · ' + esc(res.hold) + '</span></div>' : '') + body;
    if (res.cites && res.cites.length) h += '<div class="row" style="margin-top:10px">' + res.cites.map(function (c, i) { return cite(c, String(i + 1)); }).join('') + '</div>';
    h += '</div>';
    if ((res.follow && res.follow.length) || (res.hold && S.role === 'exhibitor')) h += '<div class="follow">' + (res.hold && S.role === 'exhibitor' ? '<button data-act="inquiry">주최사에 문의 보내기</button>' : '') + (res.follow || []).map(function (f) { return '<button data-q="' + esc(f) + '">' + esc(f) + '</button>'; }).join('') + '</div>';
    return h + '</div>';
  }
  function activeChat() { for (var i = 0; i < S.chats.length; i++) if (S.chats[i].id === S.active) return S.chats[i]; return null; }
  function ask(q, opts) {
    q = (q || '').trim(); if (!q) return;
    var nav = NAV_FOLLOW[q];
    if (nav) { if (nav === 'toast') { toast('데모에서는 양식 파일 연결 대신 안내만 보여줘요.'); return; } var p = nav.split(':'); if (p[0] === 'mail') p[0] = S.role === 'operator' ? 'op-mail' : S.role === 'exhibitor' ? 'ex-mail' : 'org-mail'; if (p[0] === 'halls') hallSel = p[1]; if (p[0] === 'library') libFilter = p[1]; miniOpen = false; go(p[0]); return; }
    if (EMB.on) { if (route() === 'assistant') { embPost({ type: 'expo-desk-ask', q: q }); return; } miniOpen = true; renderFab(route()); miniPost({ type: 'expo-desk-ask', q: q }); return; }   /* [SERVER] 질문은 서버 챗봇으로. 2026-11-16 Q7: 다른 화면에서는 그 화면의 작은 창에서 답한다 */
    var chat = activeChat();
    if (!chat || (opts && opts.fresh)) { chat = { id: 'c' + Date.now(), title: q.slice(0, 22), at: '오늘', msgs: [], role: S.role }; S.chats.unshift(chat); S.active = chat.id; }
    chat.msgs.push({ r: 'u', t: q }); chat.pending = true; save();
    paintThreads();
    setTimeout(function () { chat.pending = false; chat.msgs.push({ r: 'a', res: answer(q) }); save(); paintThreads(); }, 650);
  }
  function threadHtml() {
    var chat = activeChat();
    if (!chat) return '<div class="msg-a"><div class="ans"><p>안녕하세요. 전시 준비 중 궁금한 점을 물어보세요. <b>이 전시회 매뉴얼</b>과 <b>COEX 시설·규정 데이터</b>를 근거로 답하고, 근거가 부족하거나 자료끼리 다르면 확정하지 않고 알려드려요.</p></div><div class="follow">' + ['커피머신 급배수 신청', '도면 반려 사유 고치려면?', 'Hall A 분할 사용 가능해?', '주차', 'Hall C 천장 배너 하중 얼마까지야?'].map(function (q) { return '<button data-q="' + q + '">' + q + '</button>'; }).join('') + '</div></div>';
    var h = '';
    chat.msgs.forEach(function (m, i) { h += m.r === 'u' ? '<div class="msg-u">' + esc(m.t) + '</div>' : ansHtml(m.res, i); });
    if (chat.pending) h += '<div class="msg-a"><span class="steps">' + ic('spark') + '근거 문서를 찾는 중</span><span class="typing"><i></i><i></i><i></i></span></div>';
    return h;
  }
  function ctxHtml() {
    var chat = activeChat(), cites = [], steps = [];
    if (chat) chat.msgs.forEach(function (m) { if (m.r === 'u') steps.push({ q: m.t, s: [] }); else if (m.res) { if (steps.length) steps[steps.length - 1].s = m.res.steps || []; (m.res.cites || []).forEach(function (c) { var k = JSON.stringify(c); if (!cites.some(function (x) { return JSON.stringify(x) === k; })) cites.push(c); }); } });
    var h = '<h3>대화 맥락 <span class="muted" style="font-weight:500">' + esc(ex().short) + '</span></h3><div class="row"><span class="chip on"># 이 전시회 매뉴얼</span><span class="chip on"># COEX 규정·시설</span><span class="chip on">@ ' + esc(ex().hall) + '</span></div>';
    h += '<h3>진행 상황</h3><div class="tl">' + (steps.length ? steps.map(function (st) { return '<div><i>✓</i><div><b style="font-size:12.5px">' + esc(st.q) + '</b>' + st.s.map(function (s) { return '<div class="muted" style="font-size:12px">' + esc(s[0]) + '</div>'; }).join('') + '</div></div>'; }).join('') : '<span class="muted">질문하면 AI가 한 일이 여기에 쌓여요.</span>') + '</div>';
    h += '<h3>근거 문서 <span class="muted tnum">' + cites.length + '건</span></h3>' + (cites.length ? cites.map(function (c, i) {
      var ch = c.chunk && chunk(c.chunk);
      return '<div class="src-card" data-src="' + esc(JSON.stringify(c)) + '"><div class="h"><sup class="n">' + (i + 1) + '</sup>' + esc(shortLabel(c)) + '</div><div class="q">' + esc(ch ? ch.text : '원문 PDF 연동 예정 (데모)') + '</div>' + (ch ? valPill(ch.status) : '<span class="pill">외부 문서</span>') + '</div>';
    }).join('') : '<div class="muted" style="font-size:12.5px">아직 근거가 없어요.</div>');
    return h;
  }
  function paintThreads() {
    ['#thread', '#mini-thread'].forEach(function (s) { var el = $(s); if (el) { el.innerHTML = threadHtml(); el.scrollTop = el.scrollHeight; } });
    var ctx = $('#ctx'); if (ctx) ctx.innerHTML = ctxHtml();
    var list = $('#conv-list'); if (list) list.innerHTML = convList();
  }
  function convList() {
    return '<div class="h">대화 기록</div>' + (S.chats.length ? S.chats.map(function (c) { return '<button class="conv' + (c.id === S.active ? ' on' : '') + '" data-conv="' + c.id + '">' + esc(c.title) + '</button>'; }).join('') : '<span class="muted" style="font-size:12px;padding:0 8px">아직 대화가 없어요</span>');
  }
  function viewAssistant() {
    return '<div class="asst"><aside class="asst-list"><button class="btn primary" data-act="newchat" style="justify-content:center">+ 새 대화</button><div id="conv-list">' + convList() + '</div></aside>'
      + '<section class="asst-main"><div class="thread" id="thread" aria-live="polite"></div><div class="asst-input">' + composerHtml('asst-q', '진행할 업무를 문장으로 적어 주세요') + '</div></section><aside class="ctx" id="ctx"></aside></div>';
  }

  /* ---------- 플로팅 AI ---------- */
  var miniOpen = false;
  function renderFab(cur) {
    var f = $('#fab');
    if (cur === 'assistant') { f.innerHTML = ''; miniOpen = false; $('#mini').hidden = true; return; }   /* Lite v2: '크게 보기'로 들어가면 작은 창을 닫는다 */
    f.innerHTML = (cur === 'booth' ? '' : nudgeHtml(cur))   /* Lite v2·Q16: 반짝임 아이콘만, 이름은 마우스를 올리면 */
      + '<button class="fab-btn icon-only" data-act="mini" title="' + (miniOpen ? 'AI 어시스턴트 닫기' : 'AI 어시스턴트') + '" aria-label="' + (miniOpen ? 'AI 어시스턴트 닫기' : 'AI 어시스턴트 열기') + '" aria-expanded="' + miniOpen + '">' + ic(miniOpen ? 'x' : 'spark') + '</button>';
    var m = $('#mini');
    m.hidden = !miniOpen;
    m.classList.toggle('mini-emb', EMB.on);
    if (EMB.on) { if (miniOpen) embMini(); return; }
    if (miniOpen) { m.innerHTML = '<div class="mini-h"><b>AI 어시스턴트 <span class="tag">BETA</span></b><a class="link-row" href="#assistant">크게 보기 →</a></div><div class="thread" id="mini-thread"></div><div class="asst-input">' + composerHtml('mini-q', '무엇이든 물어보세요') + '</div>'; paintThreads(); }
  }

  /* ---------- 근거 드로어 ---------- */
  function openSrc(src) {
    var h, c = src.chunk && chunk(src.chunk);
    if (c) {
      var d = docOf(c.doc);
      h = '<div class="drawer-h"><div><div class="row">' + (c.ds === 'dwg' ? '<span class="pill info">도면</span>' : '<span class="pill acc">COEX 웹</span>') + valPill(c.status) + '</div><h2 style="font-size:17px;margin-top:8px">' + esc(d ? d.title : c.doc) + '</h2><div class="muted" style="font-size:13px">' + esc(c.sec) + '</div></div><button class="icon-btn" data-act="close" aria-label="닫기">' + ic('x') + '</button></div>'
        + '<div class="drawer-b"><div class="quote">' + hl(c.text) + '</div>' + (c.img ? '<div class="drawing" style="max-height:300px"><img src="' + c.img + '" alt="도면 원본"></div>' : '')
        + '<dl class="meta-grid"><dt>청크 ID</dt><dd class="mono">' + esc(c.id) + '</dd><dt>시설</dt><dd>' + esc(c.facility || '—') + '</dd><dt>출처</dt><dd>' + (c.url ? '<a href="' + esc(c.url) + '" target="_blank" rel="noopener">' + esc(c.url) + '</a>' : esc(c.file) + (c.page ? ' p.' + c.page : '')) + '</dd>' + (c.year ? '<dt>도면 연도</dt><dd>' + c.year + '</dd>' : '') + '<dt>검증 단계</dt><dd>' + esc(c.status) + '</dd></dl>'
        + (c.ds === 'dwg' ? '<a class="btn" href="#halls" data-hallgo="' + (c.facility || '').replace('Hall ', '').toLowerCase().replace('the platz', 'p') + '">홀·도면에서 보기 →</a>' : '') + '</div>';
    } else {
      h = '<div class="drawer-h"><div><span class="pill">외부 문서</span><h2 style="font-size:17px;margin-top:8px">' + esc(src.label) + '</h2></div><button class="icon-btn" data-act="close" aria-label="닫기">' + ic('x') + '</button></div><div class="drawer-b"><div class="quote">이 근거는 코엑스 이용안내서·주최사 매뉴얼 원문 PDF의 해당 쪽을 가리켜요. 데모에서는 원문 PDF를 연결하지 않았어요. 실제 서비스에서는 이 버튼을 누르면 해당 쪽이 바로 열려요.</div><p class="muted" style="font-size:12.5px;margin:0">파란 태그는 AISAP이 정제한 COEX 데이터셋 원문으로 바로 열려요.</p></div>';
    }
    $('#drawer').innerHTML = h; $('#drawer').hidden = false; $('#scrim').hidden = false;
  }
  function openDoc(id) {
    var d = docOf(id), cs = CH.filter(function (c) { return c.doc === id; });
    $('#drawer').innerHTML = '<div class="drawer-h"><div><div class="row">' + (d.ds === 'dwg' ? '<span class="pill info">도면</span>' : '<span class="pill acc">COEX 웹</span>') + valPill(d.ds === 'dwg' ? 'vision_extracted_needs_review' : d.status) + '</div><h2 style="font-size:17px;margin-top:8px">' + esc(d.title) + '</h2><div class="muted" style="font-size:12.5px">' + esc(d.type) + ' · 수집 ' + d.date + ' · 청크 ' + cs.length + '</div></div><button class="icon-btn" data-act="close" aria-label="닫기">' + ic('x') + '</button></div>'
      + '<div class="drawer-b">' + (d.img ? '<div class="drawing" style="max-height:280px"><img src="' + d.img + '" alt=""></div>' : '') + cs.map(function (c) { return '<div class="chunk"><div class="row"><b style="font-size:13px">' + esc(c.sec) + '</b><span class="mono muted" style="font-size:10.5px">' + esc(c.id.split('#')[1]) + '</span></div><p>' + hl(c.text) + '</p></div>'; }).join('')
      + (d.url ? '<p class="muted" style="font-size:12px;margin:0;word-break:break-all">출처 · ' + (d.url.indexOf('http') === 0 ? '<a href="' + esc(d.url) + '" target="_blank" rel="noopener">' + esc(d.url) + '</a>' : esc(d.url)) + '</p>' : '') + '</div>';
    $('#drawer').hidden = false; $('#scrim').hidden = false;
  }
  function closeDrawer() { $('#drawer').hidden = true; $('#scrim').hidden = true; var m = $('#modal'); if (m) m.hidden = true; }

  /* ================= 주최사 · 운영사 콘솔 ================= */
  /* [SERVER] 2026-11-17: 서버가 있으면 문의 예시를 소싱인마켓 문서로 답할 수 있는 질문으로 바꾼다.
     예전 예시(화물출입구·천장 배너·커피머신·출입증 8매)는 배포본에 실제로 물어보니 4건 모두 초안이 나오지 않았다(가까운 내용만 3건, 보류 1건).
     새 예시는 배포본에서 근거 있는 답 2건 · 문서마다 값이 다른 답 1건이 나오는 것을 확인했고, 초안이 나오지 않는 문의 1건(s4)은 그대로 남겼다. 회사·담당자는 가상이다. */
  var INQ_SRV = [
    { id: 's1', co: '미래오토텍', who: '한지민', at: md(D.today) + ' 09:12', q: '출입증은 언제 어디서 받을 수 있나요?', ask: '출입증 수령', st: 'new' },
    { id: 's2', co: '케이드라이브', who: '최하람', at: md(D.today) + ' 08:40', q: '잔금 납부 기한이 언제까지인가요?', ask: '잔금 납부 기한', st: 'new' },
    { id: 's3', co: '세온비전', who: '이수빈', at: '11.04 17:22', q: '기본부스 벽면에 타카나 피스를 써도 되나요?', ask: '기본부스 타카', st: 'new' },
    { id: 's4', co: '도담테크', who: '강예린', at: '11.04 11:30', q: '출입증을 8매 넘게 추가 발급받을 수 있나요?', ask: '출입증 추가 발급', st: 'new' },
    { id: 's5', co: '케이드라이브', who: '최하람', at: '11.04 15:05', q: '준비기간에 1톤 트럭 주차는 무료인가요?', ask: '준비기간 화물차 무료주차 조건은?', st: 'answered' },
    { id: 's6', co: '청람에너지', who: '배성민', at: '11.03 16:48', q: '부스 바닥에 앵커를 박아 장비를 고정해도 되나요?', ask: '부스 바닥에 앵커 박아도 돼?', st: 'escalated' }
  ];
  function allInq() { return (EMB.on ? INQ_SRV : D.inquiries).concat(S.sent || []); }
  var inqSel = null, opTab = 'op', opSel = {};
  /* [SERVER] 2026-11-17 점검: 서버에 연결된 화면에서는 실제 문서·AI 화면과 가상 데이터 화면이 섞여 있다 → 통째로 가상 데이터인 화면 위에 한 줄로 밝힌다 */
  var DEMO_NOTE = {
    halls: '홀 규격은 코엑스 공식 자료예요. 부스 배치·입실 현황·우리 부스 위치는 데모 데이터예요(2026 부스배치도는 공식 게시 전).',
    booth: '이 화면의 방문객 수·일정·공지는 데모 데이터예요.',
    'org-exhibitors': '참가사 이름·담당자·진행 상태는 데모 데이터예요. 실제 EMS 접수·승인 현황이 아니에요.',
    'org-inbox': '문의를 보낸 회사와 대화 내용은 데모 데이터예요. AI 답변 초안만 서버 챗봇이 공식 문서로 써요.',
    'org-map': '부스 배치·입실 현황은 데모 데이터예요(2026 부스배치도는 공식 게시 전).',
    'org-relay': '운영사에 낸 신청 내용은 데모 데이터예요.',
    'org-mail': '받는 회사·발송 기록·열람률은 데모 데이터예요. 실제 메일은 나가지 않아요.',
    'op-schedule': '소싱인마켓 2026을 뺀 행사와 일정은 데모 데이터예요.',
    'op-map': '홀 규격은 코엑스 공식 자료예요. 부스 배치·입실 현황은 데모 데이터예요.',
    'op-log': '처리 이력은 데모 데이터예요.',
    'op-mail': '받는 회사·발송 기록·열람률은 데모 데이터예요. 실제 메일은 나가지 않아요.',
    'ex-mail': '바이어 회사·발송 기록·열람률은 데모 데이터예요. 실제 메일은 나가지 않아요.',
    'op-approvals': '신청 건·회사·첨부 파일은 데모 데이터예요. 「코엑스 규정 근거 찾기」만 서버 챗봇이 공식 문서에서 찾아요.'
  };
  function demoNote(r) { return EMB.on && DEMO_NOTE[r] ? '<div class="demo-note"><span class="pill demo">데모 데이터</span><span>' + esc(DEMO_NOTE[r]) + '</span></div>' : ''; }
  function doUpload(id, name) { var b = document.createElement('button'); b.dataset.uploadgo = id; b.dataset.fname = name; b.style.display = 'none'; ($('#content') || document.body).appendChild(b); b.click(); b.remove(); }
  /* 좁은 화면에서는 휴대폰 틀이 내용 길이만큼 늘어나 하단 탭이 화면 아래에 붙어 있다(CSS sticky).
     탭을 바꿨을 때 휴대폰 윗부분이 화면 위로 지나가 있으면, 새 탭 내용이 처음부터 보이도록 휴대폰 머리까지만 올린다(페이지 맨 위가 아니라). */
  function boothTop(y0) {
    if (!window.matchMedia('(max-width:440px)').matches) {   /* 넓은 화면: 하단 탭이 누르기 전과 같은 자리에 있도록 */
      var tb = $('.ph-tabs'); if (tb) window.scrollBy(0, tb.getBoundingClientRect().top - y0); return;
    }
    var ph = $('.phone'); if (!ph) return;
    var cover = ['.topbar', '.banner'].reduce(function (m, q) { var e = $(q); return e ? Math.max(m, e.getBoundingClientRect().bottom) : m; }, 0);   /* 위에 붙은 상단바에 가리지 않게 */
    var t = ph.getBoundingClientRect().top - cover; if (t < 0) window.scrollTo(0, window.scrollY + t - 8);
  }
  function soft() { var y = window.scrollY; render(true); window.scrollTo(0, y); }
  function exDocs(e) {
    if (!e.live) return e.docs;
    var req = D.submissions.filter(function (s) { return s.req === 'required'; });
    return [req.filter(function (s) { return S.sub[s.id] === 'approved' || S.sub[s.id] === 'submitted'; }).length, req.length];
  }
  function exRejected(e) { return e.live ? reqAll().filter(function (r) { return r.co === e.co && reqState(r).stage === 'rejected'; }).length : (e.rej || 0); }
  function pctBar(a, b) { var p = b ? a / b : 0; return '<div class="row" style="flex-wrap:nowrap;gap:8px"><div class="bar-track" style="flex:1;min-width:60px"><div class="bar-fill" style="width:' + Math.round(p * 100) + '%;' + (p < .5 ? 'background:var(--warn)' : '') + '"></div></div><span class="tnum muted" style="font-size:12px">' + a + '/' + b + '</span></div>'; }
  function stagePill(st) {
    return { org: '<span class="pill info">주최사 검토</span>', op: '<span class="pill warn">운영사 승인 대기</span>', approved: '<span class="pill ok">승인</span>', rejected: '<span class="pill bad">반려</span>' }[st.stage] || '';
  }
  function briefing(items) {
    return '<div class="card"><div class="card-h"><h2>AI 브리핑</h2><span class="pill demo" title="참가사 수·도면 제출 현황·신청 내용은 데모 데이터예요. 문의 답변 초안과 문서 차이는 실제 서버 결과예요.">데모 데이터 포함</span></div><div class="card-b" style="display:flex;flex-direction:column;gap:10px">'
      + items.map(function (x) { return '<div class="verdict' + (x.need ? ' need' : '') + '">' + ic(x.i || 'alert', ' width="18" height="18" style="color:' + (x.need ? 'var(--bad)' : 'var(--accent)') + ';flex:none;margin-top:2px"') + '<div style="flex:1;min-width:0"><b>' + x.t + '</b><div class="t-desc">' + x.d + '</div>' + (x.src ? '<div style="margin-top:6px">' + cite(x.src) + '</div>' : '') + (x.go ? '<div style="margin-top:8px"><a class="btn sm" href="#' + x.go + '">' + x.btn + '</a></div>' : '') + '</div></div>'; }).join('') + '</div></div>';
  }
  function reqCard(r, actor) {
    var st = reqState(r), canAct = (actor === 'org' && st.stage === 'org') || (actor === 'op' && (st.stage === 'op' || st.stage === 'org'));
    return '<div class="card rq' + (opSel[r.id] && actor === 'op' ? ' sel' : '') + '"><div class="card-b" style="display:flex;flex-direction:column;gap:10px"><div class="row" style="justify-content:space-between;align-items:flex-start;flex-wrap:nowrap"><div style="min-width:0">'
      + '<div class="row">' + (actor === 'op' && canAct ? '<input type="checkbox" data-rqsel="' + r.id + '" aria-label="선택"' + (opSel[r.id] ? ' checked' : '') + '>' : '') + '<span class="pill">' + esc(r.type) + '</span><span class="role-pill ' + (r.from === 'org' ? 'org' : 'ex') + '" style="font-size:11px;padding:1px 8px">' + (r.from === 'org' ? '주최사' : '참가사') + '</span>' + stagePill(st) + (r.flag ? '<span class="pill bad">AI · ' + esc(r.flag) + '</span>' : '') + '</div>'
      + '<div class="t-title" style="margin-top:6px">' + esc(r.title) + '</div><div class="t-desc">' + esc(r.co) + ' · 부스 ' + esc(r.booth) + ' · ' + esc(st.file || r.file) + ' · 제출 ' + (st.at || r.at) + '</div></div>'
      + '<div style="text-align:right;flex:none"><div class="tnum" style="font-size:12px">마감 ' + md(r.due) + '</div>' + ddayHtml(r.due, st.stage === 'approved') + '</div></div>'
      + '<div class="row" style="justify-content:space-between">' + chainHtml(st) + '<span>' + cite(r.src) + '</span></div>'
      + (st.stage === 'rejected' && st.reason ? '<div class="reject"><b>반려 사유 · ' + (st.by === 'op' ? '운영사' : '주최사') + '</b> ' + esc(st.reason) + '</div>' : '')
      + (actor === 'op' ? reqRuleHtml(r) : '')
      + (canAct ? '<div class="row" style="justify-content:flex-end"><button class="btn sm" data-rqno="' + r.id + '">반려</button><button class="btn sm primary" data-rqok="' + r.id + '">' + (actor === 'org' ? '검토 통과 · 운영사로' : st.stage !== 'op' ? '직권 승인' : '승인') + '</button></div>' : '')
      + '</div></div>';
  }
  function decide(id, ok, reason) {
    var r = reqAll().filter(function (x) { return x.id === id; })[0], st = reqState(r), me = S.role === 'organizer' ? 'org' : 'op';
    var keep = { file: st.file, at: st.at };   /* 2026-11-28: 다시 낸 파일 이름은 검토·승인 뒤에도 유지 */
    if (ok) S.req[id] = Object.assign(keep, { stage: me === 'org' ? 'op' : 'approved', by: me });
    else S.req[id] = Object.assign(keep, { stage: 'rejected', by: me, reason: reason });
    logPush((ok ? (me === 'org' ? '1차 검토 통과 → 운영사 · ' : '승인 · ') : '반려 · ') + r.co + ' · ' + r.title);
    delete opSel[id];
    save();
  }

  /* ----- 모달 ----- */
  function openModal(html, cls) { closePop(); var m = $('#modal'); if (!m) { m = document.createElement('div'); m.id = 'modal'; m.setAttribute('role', 'dialog'); m.setAttribute('aria-modal', 'true'); document.body.appendChild(m); } m.className = 'modal ' + (cls || ''); m.innerHTML = html; m.hidden = false; $('#scrim').hidden = false; var f = m.querySelector('textarea,select,input:not([type=checkbox])'); if (f) f.focus(); }
  function closeModal() { var m = $('#modal'); if (m) m.hidden = true; }
  function rejectModal(id) {
    var r = reqAll().filter(function (x) { return x.id === id; })[0];
    openModal('<div class="modal-h"><div><span class="pill bad">반려</span><h2 style="font-size:17px;margin-top:8px">' + esc(r.title) + '</h2><div class="muted" style="font-size:12.5px">' + esc(r.co) + ' · ' + esc(r.file) + '</div></div><button class="icon-btn" data-act="mclose" aria-label="닫기">' + ic('x') + '</button></div>'
      + '<div class="modal-b"><div class="field"><label for="rj-text">반려 사유 <span class="tag">AI 초안</span></label><textarea id="rj-text" rows="5">' + esc(D.rejectDrafts[r.type] || '보완이 필요합니다. 확인 후 다시 제출해 주세요.') + '</textarea></div>'
      + '<div class="verdict"><span class="ck warn">!</span><div style="flex:1;min-width:0"><b>근거</b><div class="t-desc">반려 사유와 함께 아래 근거가 ' + (r.from === 'org' ? '주최사' : '참가사') + '에게 전달돼요.</div><div style="margin-top:6px">' + cite(r.src) + '</div></div></div></div>'
      + '<div class="modal-f"><button class="btn" data-act="mclose">취소</button><button class="btn primary" data-rjgo="' + id + '" style="background:var(--bad);border-color:var(--bad)">반려 보내기</button></div>');
  }
  function inquiryModal() {
    openModal('<div class="modal-h"><div><span class="role-pill org">주최사에 문의</span><h2 style="font-size:17px;margin-top:8px">사무국에 질문 보내기</h2><div class="muted" style="font-size:12.5px">주최사 문의함에 바로 들어가요. 답변이 오면 알림으로 알려드려요.</div></div><button class="icon-btn" data-act="mclose" aria-label="닫기">' + ic('x') + '</button></div>'
      + '<div class="modal-b"><div class="field"><label for="iq-text">문의 내용</label><textarea id="iq-text" rows="4" placeholder="예) 부스 안에서 시연용 지게차를 써도 되나요?"></textarea></div></div>'
      + '<div class="modal-f"><button class="btn" data-act="mclose">취소</button><button class="btn primary" data-act="iqsend">보내기</button></div>');
  }
  function assignModal(id) {
    var opts = D.exhibitorsList.map(function (e) { return '<option>' + esc(e.co) + '</option>'; }).join('') + '<option>신규 참가사(대기)</option>';
    openModal('<div class="modal-h"><div><span class="pill ok">공실</span><h2 style="font-size:17px;margin-top:8px">' + id + ' 부스 배정</h2><div class="muted" style="font-size:12.5px">3 × 3m · 배정하면 홀 맵에 바로 입실로 표시돼요.</div></div><button class="icon-btn" data-act="mclose" aria-label="닫기">' + ic('x') + '</button></div>'
      + '<div class="modal-b"><div class="field"><label for="as-co">참가사</label><select id="as-co">' + opts + '</select></div></div>'
      + '<div class="modal-f"><button class="btn" data-act="mclose">취소</button><button class="btn primary" data-asgo="' + id + '">배정하기</button></div>');
  }
  function relayModal() {
    var types = ['기술지원 취합', '반입 계획', '광고시설물', '부대시설 대관'];
    openModal('<div class="modal-h"><div><span class="role-pill org">운영사에 신청</span><h2 style="font-size:17px;margin-top:8px">새 신청 올리기</h2><div class="muted" style="font-size:12.5px">운영사 통합 승인함으로 바로 들어가요.</div></div><button class="icon-btn" data-act="mclose" aria-label="닫기">' + ic('x') + '</button></div>'
      + '<div class="modal-b"><div class="field"><label for="rl-type">구분</label><select id="rl-type">' + types.map(function (t) { return '<option>' + t + '</option>'; }).join('') + '</select></div><div class="field"><label for="rl-title">신청 내용</label><input id="rl-title" value="기술지원 신청 취합본 (2차)"></div></div>'
      + '<div class="modal-f"><button class="btn" data-act="mclose">취소</button><button class="btn primary" data-act="rlsend">신청 올리기</button></div>');
  }

  /* ----- 주최사 ----- */
  /* [SERVER] 2026-11-17 저녁: 주최사 대시보드에 소싱인마켓 공식 일정(모든 부스 유형) — 참가사 세부 일정표와 같은 자료(/api/schedule). 지난 일정은 접어 둔다 */
  /* 2026-11-23 팀 요청: 주최사 대시보드 달력 카드에서 [달력 | 공식 일정 표]를 참가사 세부 일정표처럼 전환. 아래에 따로 있던 공식 일정 카드는 이 전환으로 옮김. */
  var orgCalView = 'cal';
  function orgSchedCard() {
    if (!SRV.sched) return '<div class="card-b"><p class="muted" style="margin:0">공식 일정을 불러오는 중이에요…</p></div>';
    var now = realDay(), up = SRV.sched.filter(function (x) { return (x.end || x.date) >= now; }), past = SRV.sched.length - up.length;
    var row = function (x) {
      return '<tr><td data-l="날짜" class="tnum" style="white-space:nowrap"><b>' + md(x.date) + (x.end && x.end !== x.date ? ' ~ ' + md(x.end) : '') + '</b></td><td data-l="시간" class="tnum" style="font-size:12.5px">' + esc(x.time || '—') + '</td><td data-l="일정"><div class="t-title">' + esc(x.title) + '</div></td>'
        + '<td data-l="대상">' + (x.booths ? esc(x.booths.join('·')) : '전체') + '</td><td data-l="비고" style="font-size:12.5px">' + (x.conflict ? '<span class="pill warn">문서마다 달라요</span> <span class="tnum">' + x.conflict.values.map(function (v) { return esc(String(v).replace(/\(.*?\)/g, '').trim()); }).join(' / ') + '</span>' : esc(x.note || '')) + '</td>'
        + '<td data-l="근거">' + (x.source ? '<button class="btn sm" data-schev="' + x.id + '">원문</button>' : '<span class="muted" style="font-size:12px">행사 기간</span>') + '</td></tr>'; };
    return '<div class="card-b muted" style="font-size:12.5px;padding-bottom:8px">소싱인마켓 2026 공식 일정 · 남은 일정 <b>' + up.length + '건</b> · 참가기업 매뉴얼 「전시회 주요일정」 · 지난 일정 ' + past + '건은 참가사 세부 일정표에서 볼 수 있어요</div>'
      + (up.length ? '<div class="table-wrap"><table class="stack"><thead><tr><th>날짜</th><th>시간</th><th>일정</th><th>대상 부스</th><th>비고</th><th>근거</th></tr></thead><tbody>' + up.map(row).join('') + '</tbody></table></div>' : '<div class="card-b"><p class="muted" style="margin:0">남은 공식 일정이 없어요.</p></div>');
  }
  function viewOrgHome() {
    var e = D.exhibitions.approved, L = D.exhibitorsList, late = L.filter(function (x) { return x.late; });
    var newInq = allInq().filter(function (q) { return inqSt(q) === 'new'; }).length, mine = reqAll().filter(function (r) { return r.from === 'org'; });
    var h = '', dd = days(e.open);   /* Lite v2: 인사·AI 입력창 구역 삭제 */
    /* 2026-11-16: 참가사 대시보드처럼 개막까지 남은 날을 맨 위에 */
    h += '<section class="card"><div class="event"><div><div class="muted" style="font-size:12px">전시 개막까지</div><div class="dbig">' + (dd > 0 ? 'D-' + dd : dd === 0 ? 'D-DAY' : '개막 +' + (-dd)) + '</div><div class="muted tnum" style="font-size:12px">' + e.open.replace(/-/g, '.') + ' (' + '일월화수목금토'.charAt(new Date(e.open + 'T00:00:00').getDay()) + ')</div></div>'
      + '<div style="min-width:0"><div class="row"><h2 style="font-size:18px">' + esc(e.name) + '</h2><span class="pill demo">데모</span></div>'
      + '<div class="ev-meta"><span>장소<b>코엑스 ' + esc(e.hall) + '</b></span><span>참가사<b class="tnum">' + L.length + '곳</b></span><span>설치<b class="tnum">' + e.install + '</b></span><span>전시<b class="tnum">' + e.show + '</b></span><span>철거<b class="tnum">' + e.teardown + '</b></span></div></div>'
      + '<a class="btn" href="#org-map">' + ic('map') + '부스 배정 맵</a></div>'
      + (e.phases ? '<div class="phases">' + e.phases.map(function (p) { return '<div class="phase ' + p.state + '"><i></i><b>' + p.name + '</b><span class="tnum">' + p.date + '</span></div>'; }).join('') + '</div>' : '') + '</section>';
    var kp = '<div class="grid g-2 kpi-pair">' + kpi('#org-exhibitors', '참가사', L.length, '곳', '독려 필요 ' + late.length + '곳', null)
      + kpi('#org-review', '서류 1차 검토', reqCount('org'), '건 대기', EMB.on ? '데모 데이터 · 의심 표시 1건' : 'AI 의심 표시 1건', null, true)
      + kpi('#org-inbox', '새 문의', newInq, '건', EMB.on ? '열면 AI가 공식 문서로 초안을 써요' : 'AI 답변 초안 준비됨', null, true)
      + '<button type="button" class="card kpi kpi-btn" data-act="relaylist"><span class="k-l">운영사에 낸 신청</span><span class="k-v">' + mine.filter(function (r) { return reqState(r).stage === 'op'; }).length + ' <small>/ ' + mine.length + '건 승인 대기</small></span><span class="k-s">누르면 신청서 내용을 볼 수 있어요</span></button></div>';   /* Q13: 운영사 제출 현황 탭 → 카드 + 팝업 */
    /* 2026-11-23 팀 피드백: 참가사 대시보드와 같은 배치 — 연결된 앱 띠(맨 위) → D-day·준비 단계 → 왼쪽 달력 | 오른쪽 요약 숫자 + AI 브리핑 → 아래 단계별 현황·공식 일정 */
    var ocv = [['cal', 'cal', '달력'], ['table', 'doc', '공식 일정 표']];
    h += '<section class="grid g-main home-main' + (orgCalView === 'table' ? ' org-tbl' : '') + '"><div class="card sched-card"><div class="card-h sched-h"><div class="seg sched-v org-v" role="tablist" aria-label="보기 전환">' + ocv.map(function (v) {
        return '<button role="tab" data-osv="' + v[0] + '" class="' + (orgCalView === v[0] ? 'on' : '') + '" aria-selected="' + (orgCalView === v[0]) + '">' + ic(v[1], ' width="15" height="15"') + v[2] + '</button>'; }).join('') + '</div>'
      + '<div class="row" style="gap:6px"><span class="pill acc">오늘 ' + md(D.today) + '</span><a class="btn sm" href="#org-exhibitors">참가사 현황 →</a></div></div>'
      + (orgCalView === 'cal'
        ? '<div class="card-b"><div style="margin-bottom:10px">' + calHead(' 일정') + '</div>' + calendar(calYM()[0], calYM()[1], { org: true })
          + '<div class="legend-row" style="margin-top:10px"><span><i style="background:var(--accent-weak)"></i>참가사 제출 마감(낸 곳 / 전체)</span><span><i style="background:var(--warn-weak)"></i>공식 기간</span><span><i style="background:var(--info-weak)"></i>주최사·공식 일정</span></div></div>'
        : '<div class="org-sched">' + (EMB.on ? orgSchedCard() : schedOfficialLocal()) + '</div>') + '</div>'
      + '<div class="home-side">' + kp + briefing([
        { need: true, t: '천장 배너 신청 1건이 기준 하중을 넘어요', d: EMB.on ? '케이드라이브 로고 배너 2개 · 각 180kg(데모 데이터). Hall C 1Point 하중은 도면·협력업체 매뉴얼 150kg, 시설운영규정 100kg으로 문서마다 달라요. 어느 값으로 봐도 넘어요.' : '케이드라이브 로고 배너 2개 · 각 180kg. Hall C 1Point 적정 인양하중은 150kg이에요.', src: { chunk: 'coex-dwg-hall-c-ceiling-2024#01-rigging' }, go: 'org-review', btn: '검토하러 가기' },
        { t: '도면을 아직 내지 않은 참가사가 6곳이에요 (마감 11.06)', d: '그린팩토리·도담테크는 서류 진행률이 30% 아래예요. 독려 알림을 보내 보세요.', i: 'bell', go: 'org-exhibitors', btn: '참가사 현황' },
        (EMB.on ? { t: '새 문의 ' + newInq + '건 — AI가 공식 문서로 답변 초안을 써 둬요', d: '출입증 수령, 잔금 납부 기한, 기본부스 타카 사용 등', i: 'chat', go: 'org-inbox', btn: '문의 관리' } : { t: '새 문의 ' + newInq + '건 중 3건은 근거 문서로 바로 답할 수 있어요', d: '화물출입구 크기, 천장 배너 하중, 커피머신 급배수', i: 'chat', go: 'org-inbox', btn: '문의 관리' })
      ]) + '</div></section>';
    h += '<section class="grid g-main"><div class="card"><div class="card-h"><h2>전시 준비 단계별 현황</h2><span class="muted" style="font-size:12px;display:inline-flex;align-items:center;gap:6px"><span class="pill demo">데모 데이터</span>참가사 ' + L.length + '곳 · 마감일도 가상</span></div><div class="card-b stage-bars">'
      + D.orgStages.map(function (s) { var p = s.done / s.total; return '<div class="sb"><span style="min-width:0">' + esc(s.n) + '<br><span class="muted tnum" style="font-size:11.5px">마감 ' + s.due + '</span></span><div class="bar-track"><div class="bar-fill" style="width:' + Math.round(p * 100) + '%;' + (p < .5 ? 'background:var(--warn)' : '') + '"></div></div><span class="tnum" style="text-align:right">' + s.done + '/' + s.total + '</span></div>'; }).join('') + '</div></div>'
      + '<div class="card"><div class="card-h"><h2>최근 보낸 공지</h2><a class="link-row" href="#org-notices">공지 쓰기 →</a></div><div class="card-b nt-list">' + allNotices().filter(function (n) { return n.from === '주최사'; }).slice(0, 3).map(function (n) { return ntItem(n, true); }).join('') + '<a class="btn sm" href="#org-notices">' + ic('plus', ' width="14" height="14"') + '새 공지 쓰기</a></div></div></section>';
    return h;
  }
  var exSel = {}, exQ = '', revQ = '', revTab = 'org', inboxTab = 'all', issQ = '';
  var EXST = { late: ['bad', '지연'], fix: ['warn', '보완 중'], prog: ['n', '진행 중'], done: ['ok', '완료'] };
  function exStatus(e) { var d = exDocs(e), rj = exRejected(e); return e.late ? 'late' : rj ? 'fix' : d[0] === d[1] ? 'done' : 'prog'; }
  /* 2026-11-16 결정(Q9): 참가사 현황은 참가사명·담당자·상태·문의만. 줄을 누르면 오른쪽 상세 창, 확대 버튼은 새 탭 전체 화면. ··· 메뉴는 뺌 */
  var exPick = null;
  function exDetailHtml(co, full) {
    var e = D.exhibitorsList.filter(function (x) { return x.co === co; })[0];
    if (!e) return emptyState('users', '참가사를 찾을 수 없어요', '', []);
    var d = exDocs(e), rj = exRejected(e), k = exStatus(e), done = k === 'done';
    var R = reqAll().filter(function (r) { return r.co === e.co; }), Q = allInq().filter(function (q) { return q.co === e.co; });
    return '<div class="exd-h"><div style="min-width:0"><div class="row"><h2 style="font-size:' + (full ? 22 : 17) + 'px">' + esc(e.co) + '</h2><span class="pill st-big ' + (EXST[k][0] === 'n' ? '' : EXST[k][0]) + '">' + EXST[k][1] + '</span></div><div class="muted" style="font-size:12.5px;margin-top:2px">담당 ' + esc(e.mgr) + ' · 부스 ' + esc(e.booth) + ' · ' + e.size + '㎡</div></div>'
      + (full ? '' : '<button type="button" class="icon-btn" data-act="mclose" title="닫기" aria-label="닫기">' + ic('x', ' width="16" height="16"') + '</button>') + '</div>'
      + '<div class="exd-kv"><div><span class="muted">필수 서류</span>' + pctBar(d[0], d[1]) + '</div><div><span class="muted">반려</span><b class="tnum">' + (rj || 0) + '건</b></div><div><span class="muted">문의</span><b class="tnum">' + (e.inq ? '<span class="inq-blink"></span>' : '') + (e.inq || 0) + '건</b></div></div>'
      + '<div class="row" style="flex-wrap:wrap;gap:6px"><button class="btn sm primary" data-nudge="' + esc(e.co) + '"' + (done ? ' disabled title="서류를 모두 낸 참가사예요"' : '') + '>' + ic('bell') + '독려 알림 보내기</button><button class="btn sm" data-exmap="' + esc(e.co) + '">' + ic('map') + '부스 위치 보기</button><a class="btn sm" href="#org-review">서류 검토로</a></div>'
      + '<div class="exd-sec"><h3>제출한 서류 ' + R.length + '건</h3>' + (R.length ? R.map(function (r) { var st = reqState(r); return '<div class="sum-row"><span class="sum-t">' + esc(r.title) + '</span>' + chainHtml(st) + '</div>'; }).join('') : '<p class="muted" style="font-size:12.5px;margin:0">아직 낸 서류가 없어요.</p>') + '</div>'
      + '<div class="exd-sec"><h3>문의 ' + Q.length + '건</h3>' + (Q.length ? Q.map(function (q) { return '<div class="sum-row"><span class="sum-t">' + esc(q.q) + '</span><span class="muted tnum" style="font-size:12px">' + q.at + '</span></div>'; }).join('') + '<a class="link-row" href="#org-inbox">문의 관리에서 답하기 →</a>' : '<p class="muted" style="font-size:12.5px;margin:0">문의가 없어요.</p>') + '</div>';
  }
  function viewOrgExDetail() {
    return '<div class="page-h"><div><a class="link-row" href="#org-exhibitors">← 참가사 현황</a></div></div><div class="card exd exd-full"><div class="card-b">' + exDetailHtml(exDetail, true) + '</div></div>';
  }
  function viewOrgExhibitors() {
    var all = D.exhibitorsList, cnt = { late: 0, fix: 0, prog: 0, done: 0 }; all.forEach(function (e) { cnt[exStatus(e)]++; });
    var L = all.filter(function (e) { return fpass('ex', 'st', exStatus(e)) && fpass('ex', 'inq', e.inq ? 'y' : 'n') && (!exQ || (e.co + e.mgr + e.booth).indexOf(exQ) >= 0); });
    var nsel = Object.keys(exSel).filter(function (k) { return exSel[k]; }).length, allOn = L.length && L.every(function (e) { return exSel[e.co] || exStatus(e) === 'done'; });
    var h = '<div class="page-h"><div><h1>참가사 현황</h1><p>줄을 누르면 참가사 카드가 떠요. 도면 마감 11.06 · 기술지원 11.16</p></div><button class="btn" data-act="nudgeall">' + ic('bell') + '지연 참가사 일괄 독려</button></div>';
    h += kstrip([{ l: '참가사', v: all.length, u: '곳' }, { l: '지연', v: cnt.late, u: '곳', c: 'bad' }, { l: '보완 중', v: cnt.fix, u: '곳', c: 'warn' }, { l: '진행 중', v: cnt.prog, u: '곳', c: 'n' }, { l: '완료', v: cnt.done, u: '곳', c: 'ok' }], null, true);
    /* 2026-11-16: 필터는 눌러서 펼치는 드롭다운 대신, 항목 아래에 선택지를 바로 펼쳐 둔다 */
    h += '<div class="frows">' + frow('ex', 'st', '상태', Object.keys(EXST).map(function (k) { return [k, EXST[k][1], EXST[k][0], cnt[k]]; }))
      + frow('ex', 'inq', '문의', [['y', '문의 있음', null, all.filter(function (e) { return e.inq; }).length], ['n', '문의 없음', null, all.filter(function (e) { return !e.inq; }).length]]) + '</div>';
    h += '<div class="toolbar"><label class="search grow-s">' + ic('search', ' width="14" height="14"') + '<span class="sr">참가사 검색</span><input id="ex-q" placeholder="참가사·담당자·부스 검색" value="' + esc(exQ) + '"></label>'
      + '<div class="row" style="margin-left:auto"><button class="btn sm" data-act="exnudge"' + (nsel ? '' : ' disabled') + '>' + ic('bell') + '선택 ' + nsel + '곳 독려</button></div></div>';
    h += fsum(L.length, all.length, '곳', 'ex');
    if (!L.length) return h + '<div class="card">' + emptyState('search', '조건에 맞는 참가사가 없어요', '필터를 바꾸거나 초기화해 보세요.', ['<button class="btn sm" data-freset="ex">필터 초기화</button>']) + '</div>';
    h += '<div class="card"><div class="table-wrap tall freeze"><table class="stack hov ex-tbl"><thead><tr><th class="cbx"><input type="checkbox" data-exall="1" aria-label="전체 선택"' + (allOn ? ' checked' : '') + '></th><th>참가사</th><th>담당자</th><th>상태</th><th>문의</th></tr></thead><tbody>'
      + L.map(function (e) {
        var k = exStatus(e), on = !!exSel[e.co];
        return '<tr class="' + (on ? 'sel ' : '') + '" data-exrow="' + esc(e.co) + '"><td class="cbx"><input type="checkbox" data-exsel="' + esc(e.co) + '" aria-label="' + esc(e.co) + ' 선택"' + (on ? ' checked' : '') + (k === 'done' ? ' disabled title="완료한 참가사는 독려할 필요가 없어요"' : '') + '></td><td><div class="t-title">' + esc(e.co) + (e.live ? ' <span class="pill acc">실시간</span>' : '') + '</div></td><td data-l="담당자">' + esc(e.mgr) + '</td><td data-l="상태"><span class="pill st-big ' + (EXST[k][0] === 'n' ? '' : EXST[k][0]) + '">' + EXST[k][1] + '</span></td><td data-l="문의" class="tnum">' + (e.inq ? '<span class="inq-blink" title="답하지 않은 문의가 있어요"></span><b class="inq-n">' + e.inq + '</b>' : '<span class="muted">—</span>') + '</td></tr>';
      }).join('') + '</tbody></table></div></div>';
    return h;
  }
  /* 2026-11-16 결정(Q10): 서류 1차 검토 = 위에 요약 카드(챙길 서류), 아래 표. 마감일·참가사로 거르고 회사 검색 */
  var revDue = 'all', revCo = '', revView = 'card';
  /* [SERVER] 2026-11-17: 제출 전 점검 현황 — 참가사들이 제출 전 점검에서 어떤 기준에 자주 걸리는지(익명 집계)와, 참가사가 공유한 점검 결과. 서버의 실제 기록이다 */
  var revMode = 'queue', PCS = { data: null, busy: false };
  function pcStatsLoad() { PCS.busy = true; srvJson('/api/precheck/stats?event_id=' + SRV.ev).then(function (d) { PCS.busy = false; PCS.data = d; if (route() === 'org-review') soft(); }).catch(function () { PCS.busy = false; }); }
  function pcStatsHtml() {
    var d = PCS.data;
    if (!d) { if (!PCS.busy) pcStatsLoad(); return '<div class="card"><div class="card-b"><p class="muted" style="margin:0">점검 기록을 불러오는 중이에요…</p></div></div>'; }
    var h = kstrip([{ l: '제출 전 점검', v: d.total, u: '회', c: 'info' }, { l: '점검 통과', v: d.pass, u: '회', c: 'ok' }, { l: '고칠 항목 있음', v: d.fix, u: '회', c: 'bad' }, { l: '공유받은 결과', v: d.shared.length, u: '건', c: 'warn' }], null, true);
    h += '<div class="toolbar"><span class="muted" style="font-size:12.5px">참가사가 서류를 내기 전에 스스로 점검한 기록이에요. 제출·승인 현황은 서류 검토 탭에 있어요. ' + esc(d.note) + '</span><button class="btn sm" data-act="pcstats" style="margin-left:auto">새로 고침</button></div>';
    if (!d.total) return h + '<div class="card">' + emptyState('doc', '아직 점검 기록이 없어요', '참가사 화면의 ‘제출·신청 관리 › 제출 전 점검’에서 파일을 점검하면 여기에 쌓여요.', []) + '</div>';
    h += '<div class="pc-grid"><div class="card"><div class="card-h"><h2>자주 걸리는 기준</h2><span class="tag">익명 집계</span></div><div class="card-b">'
      + (d.top_fails.length ? '<ul class="pc-crit">' + d.top_fails.map(function (f) { return '<li><span><b class="tnum">' + f.count + '회</b> · ' + esc(f.label) + '<span class="muted"> — ' + esc(f.type_name) + '</span></span>' + basisTag(f) + '</li>'; }).join('') + '</ul>' : '<p class="muted" style="margin:0;font-size:12.5px">고칠 항목이 나온 점검이 아직 없어요.</p>')
      + '<div class="pc-h" style="margin-top:14px">서류별 점검 횟수</div><ul class="pc-crit">' + d.by_type.map(function (b) { return '<li><span>' + esc(b.name) + '</span><span class="muted tnum">' + b.runs + '회 · 통과 ' + b.pass + ' · 고칠 항목 ' + b.fix + ' · 확인 필요 ' + b.warn + '</span></li>'; }).join('') + '</ul></div></div>';
    h += '<div class="card"><div class="card-h"><h2>참가사가 공유한 점검 결과</h2><span class="tag">' + d.shared.length + '건</span></div><div class="card-b" style="display:flex;flex-direction:column;gap:12px">'
      + (d.shared.length ? d.shared.map(function (x) { return '<div class="pc-shared"><div class="rv-top"><b class="t-title">' + esc(x.company || '참가사') + (x.booth ? ' · ' + esc(x.booth) : '') + '</b><span class="pill ' + (x.fails.length ? 'bad' : x.warns.length ? 'warn' : 'ok') + '">' + esc(x.verdict) + '</span></div><div class="t-desc">' + esc(x.type_name) + ' · <span class="mono">' + esc(x.filename || '') + '</span> · ' + esc(x.at) + '</div>'
          + (x.fails.length ? '<ul class="pc-fails">' + x.fails.map(function (f) { return '<li class="no">' + esc(f.label) + '</li>'; }).join('') + x.warns.map(function (f) { return '<li class="warn">' + esc(f.label) + '</li>'; }).join('') + '</ul>' : x.warns.length ? '<ul class="pc-fails">' + x.warns.map(function (f) { return '<li class="warn">' + esc(f.label) + '</li>'; }).join('') + '</ul>' : '') + '</div>'; }).join('')
        : '<p class="muted" style="margin:0;font-size:12.5px">아직 공유받은 결과가 없어요. 참가사가 점검 결과에서 ‘주최사에 점검 결과 공유’를 누르면 여기에 보여요.</p>')
      + '</div></div></div>';
    return h;
  }
  function viewOrgReview() {
    if (EMB.on) {
      var mh = '<div class="page-h"><div><h1>서류 1차 검토</h1><p>참가사가 낸 서류를 먼저 살펴보고, 참가사들이 제출 전 점검에서 어디에 자주 걸리는지 확인해요.</p></div></div>'
        + utabs([['queue', '서류 검토 (데모 데이터)'], ['pc', '제출 전 점검 현황 (실제 기록)', PCS.data ? PCS.data.total : null]], revMode, 'rvmode');
      if (revMode === 'pc') return mh + pcStatsHtml();
      return mh + viewOrgReviewQueue();
    }
    return viewOrgReviewQueue();
  }
  function viewOrgReviewQueue() {
    var ex = reqAll().filter(function (r) { return r.from === 'ex'; }), stg = function (r) { var s = reqState(r).stage; return s === 'op' || s === 'approved' ? 'pass' : s; };
    var cnt = { org: 0, pass: 0, rejected: 0 }; ex.forEach(function (r) { cnt[stg(r)]++; });
    var cos = {}; ex.forEach(function (r) { cos[r.co] = 1; });
    var L = ex.filter(function (r) { return stg(r) === revTab && (!revQ || (r.co + ' ' + r.title + ' ' + r.booth).indexOf(revQ) >= 0) && (!revCo || r.co === revCo) && (revDue === 'all' || (revDue === 'week' ? days(r.due) <= 7 : days(r.due) > 7)); })
      .sort(function (a, b) { return a.due < b.due ? -1 : 1; });
    var h = kstrip([{ l: '검토 대기', v: cnt.org, u: '건', c: 'info' }, { l: '통과', v: cnt.pass, u: '건', c: 'ok' }, { l: '반려', v: cnt.rejected, u: '건', c: 'bad' }, { l: 'AI 의심 표시', v: ex.filter(function (r) { return r.flag && stg(r) === 'org'; }).length, u: '건', c: 'warn' }], null, true);
    h += utabs([['org', '검토 대기', cnt.org], ['pass', '통과', cnt.pass], ['rejected', '반려', cnt.rejected]], revTab, 'rvtab');
    h += '<div class="toolbar"><label class="search grow-s">' + ic('search', ' width="14" height="14"') + '<span class="sr">참가 회사 검색</span><input id="rv-q" placeholder="참가 회사·서류명·부스 검색" value="' + esc(revQ) + '"></label>'
      + '<label class="sel-l"><span class="sr">마감</span><select id="rv-due"><option value="all"' + (revDue === 'all' ? ' selected' : '') + '>마감 전체</option><option value="week"' + (revDue === 'week' ? ' selected' : '') + '>7일 안 마감</option><option value="later"' + (revDue === 'later' ? ' selected' : '') + '>8일 이후 마감</option></select></label>'
      + '<label class="sel-l"><span class="sr">참가사</span><select id="rv-co"><option value="">참가사 전체</option>' + Object.keys(cos).map(function (c) { return '<option' + (revCo === c ? ' selected' : '') + '>' + esc(c) + '</option>'; }).join('') + '</select></label>'
      + '<div class="seg view-seg" role="group" aria-label="보기 방식" style="margin-left:auto"><button type="button" data-rvview="card" class="' + (revView === 'card' ? 'on' : '') + '" aria-pressed="' + (revView === 'card') + '">' + ic('grid', ' width="14" height="14"') + '카드</button><button type="button" data-rvview="table" class="' + (revView !== 'card' ? 'on' : '') + '" aria-pressed="' + (revView !== 'card') + '">' + ic('list', ' width="14" height="14"') + '표</button></div></div>';
    var es = { org: ['검토할 서류가 없어요', '참가사가 서류를 내면 여기로 들어와요.'], pass: ['통과시킨 서류가 없어요', ''], rejected: ['반려한 서류가 없어요', ''] }[revTab];
    if (!L.length) return h + '<div class="card">' + emptyState(revQ || revCo || revDue !== 'all' ? 'search' : 'check', revQ || revCo || revDue !== 'all' ? '조건에 맞는 서류가 없어요' : es[0], es[1], ['<a class="btn sm" href="#org-exhibitors">참가사 현황 보기</a>']) + '</div>';
    h += '<div class="fsum"><span><b class="tnum">' + L.length + '건</b> · 마감이 빠른 순</span></div>';
    /* 2026-11-16: 카드와 표를 함께 두지 않고, 같은 목록을 카드 또는 표로 바꿔 본다 */
    if (revView === 'card') return h + '<section class="rv-cards">' + L.map(function (r) { var st = reqState(r);
      return '<div class="card rv-card' + (r.flag && st.stage === 'org' ? ' flag' : '') + '"><div class="card-b"><div class="rv-top"><b class="t-title">' + esc(r.co) + '</b>' + ddayHtml(r.due, st.stage !== 'org') + '</div><div class="rv-title">' + esc(r.title) + '</div>'
        + '<div class="rv-meta"><span class="tnum">마감 ' + md(r.due) + '</span><span>' + esc(r.type) + '</span><span>부스 ' + esc(r.booth) + '</span></div>'
        + (r.flag ? '<div class="rv-flag">' + ic('alert', ' width="14" height="14"') + 'AI · ' + esc(r.flag) + '</div>' : '')
        + (st.stage === 'rejected' && st.reason ? '<div class="rv-reason">' + esc(st.reason) + '</div>' : '')
        + '<div class="rv-foot"><span class="rv-src">' + cite(r.src) + '</span>' + (st.stage === 'org' ? '<span class="row" style="flex-wrap:nowrap;gap:6px"><button class="btn sm" data-rqno="' + r.id + '">반려</button><button class="btn sm primary" data-rqok="' + r.id + '">통과</button></span>' : chainHtml(st)) + '</div></div></div>';
    }).join('') + '</section>';
    h += '<div class="card"><div class="table-wrap"><table class="stack hov"><thead><tr><th>참가사</th><th>서류명</th><th>마감</th><th>근거</th><th>' + (revTab === 'org' ? '' : '상태') + '</th></tr></thead><tbody>'
      + L.map(function (r) { var st = reqState(r);
        return '<tr><td><b>' + esc(r.co) + '</b></td><td data-l="서류명">' + esc(r.title) + (r.flag ? ' <span class="pill bad">AI 의심</span>' : '') + (st.stage === 'rejected' && st.reason ? '<div class="t-desc" style="color:var(--bad)">' + esc(st.reason) + '</div>' : '') + '</td><td data-l="마감" class="tnum" style="white-space:nowrap">' + md(r.due) + ' ' + ddayHtml(r.due, st.stage !== 'org') + '</td><td data-l="근거">' + cite(r.src) + '</td>'
          + '<td>' + (st.stage === 'org' ? '<div class="row" style="flex-wrap:nowrap;justify-content:flex-end"><button class="btn sm" data-rqno="' + r.id + '">반려</button><button class="btn sm primary" data-rqok="' + r.id + '">통과 · 운영사로</button></div>' : chainHtml(st)) + '</td></tr>';
      }).join('') + '</tbody></table></div></div>';
    return h;
  }
  /* 2026-11-16: 문의 관리 = 채팅방. 문의마다 방이 하나 있고, 답을 주고받다가 '대화 완료'를 누르면 '완료된 대화'로 옮겨진다(다시 열 수 있다) */
  function inqMsgs(q) {
    var s = S.inq[q.id] || {}, M = [{ r: 'ex', t: q.q, at: q.at }];
    if (s.msgs && s.msgs.length) M = M.concat(s.msgs); else if (s.reply) M.push({ r: 'org', t: s.reply, at: '' });
    if (inqSt(q) === 'escalated') M.push({ r: 'sys', t: '운영사 현장 이슈로 넘겼어요. 운영사 화면에서 처리돼요.' });
    else if (inqSt(q) === 'answered') M.push({ r: 'sys', t: '대화를 완료했어요.' });
    return M;
  }
  function viewOrgInbox() {
    var A = allInq(), open = A.filter(function (q) { return inqSt(q) === 'new'; }), done = A.filter(function (q) { return inqSt(q) !== 'new'; });
    if (inboxTab !== 'done') inboxTab = 'new';
    var L = inboxTab === 'done' ? done : open;
    var head = '<div class="page-h"><div><h1>문의 관리</h1><p>문의마다 채팅방이 하나씩 있어요. 답을 주고받다가 끝나면 ‘대화 완료’를 눌러 완료된 대화로 옮겨요.</p></div></div>';
    if (!A.length) return head + '<div class="card">' + emptyState('chat', '아직 문의가 없어요', '새 문의가 오면 알림으로 알려 드려요.', []) + '</div>';
    if (!inqSel || !L.some(function (q) { return q.id === inqSel; })) inqSel = (L[0] || {}).id || null;
    var stp = function (x) { var st = inqSt(x), replied = ((S.inq[x.id] || {}).msgs || []).some(function (m) { return m.r === 'org'; }); return st === 'escalated' ? '<span class="pill warn">운영사 이관</span>' : st === 'answered' ? '<span class="pill ok">대화 완료</span>' : replied ? '<span class="pill acc">답변함 · 진행 중</span>' : '<span class="pill bad">새 문의</span>'; };
    var rooms = '<div class="card chat-rooms">' + utabs([['new', '새 문의', open.length], ['done', '완료된 대화', done.length]], inboxTab, 'ibtab')
      + '<div class="chat-list">' + (L.length ? L.map(function (x) { var M = inqMsgs(x).filter(function (m) { return m.r !== 'sys'; }), last = M[M.length - 1];
        return '<button class="inq' + (x.id === inqSel ? ' on' : '') + '" data-inq="' + x.id + '"><span class="top"><span><b>' + esc(x.co) + '</b> · ' + esc(x.who) + '</span><span class="tnum">' + esc(last.at || x.at) + '</span></span><span class="inq-prev">' + (last.r === 'org' ? '<span class="muted">나: </span>' : '') + esc(last.t) + '</span><span>' + stp(x) + '</span></button>'; }).join('')
        : '<p class="muted" style="padding:14px 16px;font-size:12.5px;margin:0">' + (inboxTab === 'done' ? '아직 완료된 대화가 없어요.' : '새 문의를 모두 처리했어요.') + '</p>') + '</div></div>';
    if (!inqSel) return head + '<div class="inbox chat">' + rooms + '<div class="card">' + emptyState('chat', inboxTab === 'done' ? '완료된 대화가 없어요' : '열려 있는 문의가 없어요', inboxTab === 'done' ? '대화를 완료하면 여기에서 다시 볼 수 있어요.' : '완료된 대화 탭에서 지난 대화를 볼 수 있어요.', []) + '</div></div>';
    var q = A.filter(function (x) { return x.id === inqSel; })[0], st = inqSt(q), M = inqMsgs(q), replied = M.some(function (m) { return m.r === 'org'; });
    var res = answer(q.ask), draft = replied ? '' : (q.draft || (res.html || '').replace(/<[^>]+>/g, '').replace(/\[\d\]/g, '').replace(/\s+/g, ' ').trim());
    /* [SERVER] 서버가 있으면 초안은 서버 챗봇(소싱인마켓·코엑스 공식 문서)이 쓴다. 근거를 못 찾으면 초안을 비우고 보류라고 알린다 */
    var ai = EMB.on && st === 'new' && !replied ? (inqDraft(q) || { st: 'loading' }) : null;
    if (ai) draft = ai.st === 'loading' || ai.st === 'error' || ai.st === '확인 필요' || ai.st === '관련 내용' ? '' : draftText(ai);
    var room = '<div class="card chat-room"><div class="card-h"><div style="min-width:0"><h2>' + esc(q.co) + ' · ' + esc(q.who) + '</h2></div><div class="row" style="flex-wrap:nowrap;gap:6px">' + stp(q)
      + (st === 'new' ? '<button class="btn sm" data-inqesc="' + q.id + '">운영사로 이관</button><button class="btn sm" data-inqclose="' + q.id + '">' + ic('check', ' width="14" height="14"') + '대화 완료</button>' : '<button class="btn sm" data-inqreopen="' + q.id + '">다시 열기</button>') + '</div></div>'
      + '<div class="chat-thread" id="chat-thread">' + M.map(function (m) {
        if (m.r === 'sys') return '<div class="chat-sys">' + esc(m.t) + '</div>';
        return '<div class="chat-msg ' + (m.r === 'org' ? 'me' : 'them') + '"><div class="chat-who">' + (m.r === 'org' ? '주최사(나)' : esc(q.who)) + (m.at ? ' · <span class="tnum">' + esc(m.at) + '</span>' : '') + '</div><div class="chat-bub">' + esc(m.t).replace(/\n/g, '<br>') + '</div></div>'; }).join('') + '</div>';
    if (st === 'new') room += '<div class="chat-compose">'
      + (replied ? '' : ai ? '<div class="chat-ai' + (ai.st === '확인 필요' || ai.st === 'error' ? ' hold' : ai.st === '사무국 확인 필요' || ai.st === '관련 내용' ? ' warn' : '') + '">' + ic('spark', ' width="14" height="14"') + '<span>'
          + (ai.st === 'loading' ? 'AI가 공식 문서에서 답을 찾는 중이에요…' : ai.st === 'error' ? 'AI 초안을 받지 못했어요. 직접 답해 주세요.' : ai.st === '확인 필요' ? '<b>확정 보류</b> · 공식 문서에서 근거를 찾지 못했어요. 직접 답하거나 운영사로 이관하세요.' : ai.st === '관련 내용' ? '<b>딱 맞는 근거는 못 찾았어요</b> · 가까운 문서 내용만 아래에 붙였어요. 초안은 쓰지 않았으니 확인하고 직접 답해 주세요.<span class="chat-ref">' + esc(draftText(ai).replace(/^질문[^\n]*\n?/, '').slice(0, 320)).replace(/\n/g, '<br>') + '</span>' : ai.st === '사무국 확인 필요' ? '<b>문서마다 값이 달라요</b>' + (ai.conf && ai.conf.length ? ' (' + ai.conf.slice(0, 2).map(esc).join(' · ') + ')' : '') + ' · 초안은 어느 값도 고르지 않았어요. 맞는 값을 정해 고쳐서 보내세요.' : 'AI가 공식 문서를 근거로 답변 초안을 써 뒀어요. 확인하고 고쳐서 보내세요.') + '</span></div>'
        : '<div class="chat-ai">' + ic('spark', ' width="14" height="14"') + '<span>' + (res.hold ? '<b>확정 보류</b> · ' + esc(res.hold) + ' 운영사 이관을 권해요.' : 'AI가 근거 문서로 답변 초안을 써 뒀어요. 확인하고 고쳐서 보내세요.') + '</span></div>')
      + (ai && ai.cites && ai.cites.length && !replied ? '<div class="chat-src"><span class="muted">근거</span>' + ai.cites.map(function (c, i) { return '<span class="pill">' + (i + 1) + ' · ' + esc(String(c.t).slice(0, 34)) + (c.loc && /^\d+$/.test(String(c.loc)) ? ' ' + c.loc + '쪽' : '') + '</span>'; }).join('') + '</div>'
        : !ai && res.cites && res.cites.length && !replied ? '<div class="row" style="gap:6px"><span class="muted" style="font-size:12px">근거</span>' + res.cites.map(function (c, i) { return cite(c, String(i + 1)); }).join('') + '</div>' : '')
      + '<div class="chat-input"><label class="sr" for="inq-reply">답변 입력</label><textarea id="inq-reply" rows="' + (draft ? 4 : 2) + '" placeholder="답변을 입력하세요">' + esc(draft) + '</textarea><button class="btn primary" data-inqok="' + q.id + '">' + ic('send') + '보내기</button></div></div>';
    return head + '<div class="inbox chat">' + rooms + room + '</div></div>';
  }
  /* [SERVER] 2026-11-17: 문서 차이 점검 — 공식 매뉴얼·FAQ·홈페이지·EMS 화면에 같은 항목이 서로 다른 값으로 적힌 곳. 어느 값이 맞는지는 고르지 않는다 */
  var diffQ = '';
  /* [SERVER] 2026-11-17 저녁: 운영사용 문서 차이 점검 — 코엑스 공통 문서끼리 다른 곳(규정 개정 전 문구를 인용한 안내문 등)과, 행사(소싱인마켓) 문서의 차이를 탭으로 본다 */
  var opDiffTab = 'coex';
  function viewOpDiff() {
    var head = '<div class="page-h"><div><h1>문서 차이 점검</h1><p>코엑스 공식 문서끼리, 또는 행사 문서끼리 같은 항목이 다르게 적힌 곳이에요. AI는 어느 쪽이 맞는지 고르지 않고, 챗봇 답에는 “확인 필요”로 안내해요.</p></div></div>';
    if (!EMB.on) return head + '<div class="card">' + emptyState('alert', '서버에 연결되면 볼 수 있어요', '이 화면은 팀 DB(코엑스·소싱인마켓 공식 문서)에서 찾은 차이를 보여 줘요.', []) + '</div>';
    if (!SRV.conf || !SRV.confCoex) return head + '<div class="card"><div class="card-b"><p class="muted" style="margin:0">공식 문서를 대조하는 중이에요…</p></div></div>';
    head += utabs([['coex', '코엑스 문서', SRV.confCoex.length], ['ev', '소싱인마켓 2026 문서', SRV.conf.length]], opDiffTab, 'opdiff');
    return opDiffTab === 'coex' ? viewOrgDiff(SRV.confCoex, head, '코엑스 문서 정비 필요') : viewOrgDiff(SRV.conf, head, '사무국 확인 필요');
  }
  function viewOrgDiff(CF0, head0, tag0) {
    if (CF0) return diffBody(CF0, head0, tag0);
    var head = '<div class="page-h"><div><h1>문서 차이 점검</h1><p>공식 매뉴얼·FAQ·홈페이지·EMS 화면에 같은 항목이 서로 다른 값으로 적힌 곳이에요. AI는 어느 값이 맞는지 고르지 않고, 참가사 답변에는 “사무국 확인 필요”로 안내해요.</p></div></div>';
    if (!EMB.on) return head + '<div class="card">' + emptyState('alert', '서버에 연결되면 볼 수 있어요', '이 화면은 팀 DB(소싱인마켓 2026 공식 문서)에서 찾은 차이를 보여 줘요.', []) + '</div>';
    if (!SRV.conf) return head + '<div class="card"><div class="card-b"><p class="muted" style="margin:0">공식 문서를 대조하는 중이에요…</p></div></div>';
    return diffBody(SRV.conf, head, '사무국 확인 필요');
  }
  function diffBody(CF, head, tag) {
    var kinds = {}; CF.forEach(function (c) { var k = /마감|기한|기간|기산/.test(c.topic) ? '날짜·기한' : /규정|문구|표기/.test(String(c.kind || '')) ? '규정·표기' : /비|료|원|금액|단가/.test(c.topic + confVals(c).join('')) ? '금액' : '규정·표기';   /* 서버가 '규정 문구'로 분류한 것은 그대로 따른다('설비'의 '비'가 금액으로 잡히던 것) */ c._k = k; kinds[k] = (kinds[k] || 0) + 1; });
    var L = CF.filter(function (c) { return !diffQ || c._k === diffQ; });
    var h = head + kstrip([{ l: '차이가 있는 항목', v: CF.length, u: '건', c: 'bad' }, { l: '날짜·기한', v: kinds['날짜·기한'] || 0, u: '건', c: 'warn' }, { l: '금액', v: kinds['금액'] || 0, u: '건' }, { l: '규정·표기', v: kinds['규정·표기'] || 0, u: '건' }], null, true);
    h += '<div class="toolbar"><div class="filters">' + [['', '전체'], ['날짜·기한', '날짜·기한'], ['금액', '금액'], ['규정·표기', '규정·표기']].map(function (t) { return '<button data-diffq="' + t[0] + '" class="' + (diffQ === t[0] ? 'on' : '') + '">' + t[1] + '</button>'; }).join('') + '</div></div>';
    h += '<section class="diff-list">' + L.map(function (c) {
      var by = {}, order = []; (c.sources || []).forEach(function (x) { if (!by[x.value]) { by[x.value] = []; order.push(x.value); } by[x.value].push(x); });
      return '<div class="card diff-card"><div class="card-b"><div class="diff-top"><b class="t-title">' + esc(c.topic) + '</b><span class="pill">' + c._k + '</span><span class="pill warn">' + esc(tag) + '</span></div>'
        + '<div class="diff-vals">' + order.map(function (v) { return '<div class="diff-val"><b class="tnum">' + esc(v) + '</b>' + by[v].map(function (x) { return '<span class="diff-src">' + esc(String(x.title || x.doc_id || '').split(' · ')[0]) + (x.loc && /^\d+$/.test(String(x.loc)) ? ' ' + x.loc + '쪽' : x.loc ? ' · ' + esc(String(x.loc)) : '') + '</span>' + (x.quote ? '<q>' + esc(String(x.quote).slice(0, 90)) + '</q>' : ''); }).join('') + '</div>'; }).join('') + '</div>'
        + (c.note && !/^규칙 파일/.test(c.note) ? '<p class="diff-note">' + esc(c.note) + '</p>' : '') + '</div></div>';
    }).join('') + '</section>';
    return h;
  }
  function viewOrgMap() {
    var h = '<div class="page-h"><div><h1>부스 배정 맵</h1><p>Hall C 입실·공실 현황이에요. 공실을 누르면 참가사를 배정할 수 있어요.</p></div></div>';
    return h + '<div data-hallkey="c">' + mapBlock('c', { selAct: function (b) { return b.st === 'vacant' ? '<button class="btn sm" data-assign="' + b.id + '">참가사 배정</button>' : b.assigned ? '<button class="btn sm" data-unassign="' + b.id + '">배정 취소</button>' : ''; } }) + '</div>';
  }
  function relayListHtml() {
    var L = reqAll().filter(function (r) { return r.from === 'org'; });
    return '<div class="modal-h"><div><span class="role-pill org">주최사 → 운영사</span><h2 style="font-size:17px;margin-top:8px">운영사에 낸 신청 ' + L.length + '건</h2><div class="muted" style="font-size:12.5px">신청서 내용과 승인 진행 상황이에요.</div></div><button class="icon-btn" data-act="mclose" aria-label="닫기">' + ic('x') + '</button></div>'
      + '<div class="modal-b" style="display:flex;flex-direction:column;gap:10px;max-height:calc(var(--vh,1vh)*62);overflow:auto">' + (L.length ? L.map(function (r) { return reqCard(r, 'view'); }).join('') : '<p class="muted">아직 낸 신청이 없어요.</p>') + '</div>'
      + '<div class="modal-f"><button class="btn" data-act="mclose">닫기</button><button class="btn primary" data-act="relay">' + ic('send') + '운영사에 새 신청</button></div>';
  }
  function viewOrgRelay() {
    var L = reqAll().filter(function (r) { return r.from === 'org'; });
    var h = '<div class="page-h"><div><h1>운영사 제출 현황</h1><p>주최사가 운영사에 올린 신청과 승인 상태예요.</p></div><button class="btn primary" data-act="relay">' + ic('send') + '운영사에 새 신청</button></div>';
    return h + L.map(function (r) { return reqCard(r, 'view'); }).join('');
  }

  /* ----- 운영사 ----- */
  function gantt(compact) {
    var start = new Date('2026-11-01T00:00:00'), N = 61, pos = function (d) { return (new Date(d + 'T00:00:00') - start) / 864e5 / N * 100; };
    var h = '<div class="gantt"><div class="gh">홀</div><div class="gh row" style="justify-content:space-between"><span>11월</span><span>12월</span><span>12.31</span></div>';
    D.venueSchedule.forEach(function (row, ri) {
      h += '<div class="gl">' + row.hall + '</div><div class="gr">' + row.items.map(function (it, ii) {
        var sd = new Date(new Date(it.s + 'T00:00:00') - it.setup * 864e5), sIso = sd.getFullYear() + '-' + String(sd.getMonth() + 1).padStart(2, '0') + '-' + String(sd.getDate()).padStart(2, '0');
        var a = pos(sIso), b = pos(it.s), c = pos(it.e) + 100 / N;
        return '<div class="bar setup" style="left:' + a + '%;width:' + (b - a) + '%" title="설치 ' + it.setup + '일"></div><div class="bar' + (it.ours ? ' ours' : '') + '"' + (compact ? '' : ' data-opev="' + ri + '|' + ii + '" role="button" tabindex="0" style="cursor:pointer;') + (compact ? ' style="' : '') + 'left:' + b + '%;width:' + (c - b) + '%" title="' + esc(it.n) + ' ' + md(it.s) + '~' + md(it.e) + '">' + (compact ? '' : esc(it.n)) + '</div>';
      }).join('') + '<div class="today-line" style="left:' + pos(D.today) + '%" title="오늘 ' + md(D.today) + '"></div></div>';
    });
    return h + '</div><div class="legend-row" style="margin-top:8px"><span><i style="background:var(--warn-weak)"></i>설치</span><span><i style="background:var(--accent-weak)"></i>전시</span><span><i style="background:var(--accent)"></i>소싱인마켓</span><span><i style="background:var(--bad)"></i>오늘</span></div>';
  }
  /* [SERVER] 2026-11-17 저녁: 운영사 화면의 실제 AI — 가상 브리핑 대신 (1) 코엑스 문서로 답하는 질문 입력 (2) 코엑스 문서끼리 다른 곳 (3) 문서와 대조해 둔 운영 질문.
     승인함의 신청 카드에는 '코엑스 규정 근거 찾기' — 신청 구분마다 정해 둔 질문을 운영사 역할(코엑스 문서 우선)로 서버 챗봇에 묻는다. 신청 자체는 데모 데이터다. */
  var OP_QS = ['전시장 바닥 하중은 얼마인가요?', '전시장 안에서 톱질이나 용접해도 돼요?', '준비 기간에 20시 이후 야간작업을 하려면 어떻게 하나요?', '전시장에서 화재가 나면 어디로 신고하나요?'];
  function opAiCard() {
    var C = SRV.confCoex, h = '<div class="card ai-found"><div class="card-h"><h2>AI가 먼저 찾은 것</h2><span class="tag">AI · 코엑스 공식 문서 기준</span></div><div class="card-b" style="display:flex;flex-direction:column;gap:10px">'
      + '<form class="ai-ask" data-aiask><label class="sr" for="ai-ask-q">AI에게 질문</label><input id="ai-ask-q" type="text" placeholder="코엑스 시설·시공·안전 규정, 무엇이든 물어보세요" autocomplete="off"><button class="btn primary sm" type="submit">' + ic('send', ' width="14" height="14"') + '묻기</button></form>';
    if (!C) h += '<p class="muted" style="font-size:12.5px;margin:0">공식 문서에서 찾는 중이에요…</p>';
    if (C && C.length) h += '<details class="verdict need xpbox" open><summary>' + ic('alert', ' width="18" height="18" style="color:var(--bad);flex:none"') + '<b>코엑스 문서끼리 내용이 다른 곳 ' + C.length + '건 — 문서 정비 필요</b></summary>'
      + '<ul class="ai-diff">' + C.slice(0, 3).map(function (c) { return '<li><span>' + esc(c.topic) + '</span><b>' + confVals(c).map(function (v) { return esc(String(v).slice(0, 44) + (String(v).length > 44 ? '…' : '')); }).join(' / ') + '</b></li>'; }).join('') + '</ul>'
      + '<div class="follow"><a class="btn sm" href="#op-diff">문서 차이 점검 열기</a></div></details>';
    if (SRV.conf && SRV.conf.length) h += '<div class="t-desc">소싱인마켓 2026 문서에서도 값이 다른 항목 ' + SRV.conf.length + '건을 찾았어요. <a class="link-row" href="#op-diff" data-opdiff="ev">보기 →</a></div>';
    h += '<details class="verdict xpbox" open><summary>' + ic('check', ' width="18" height="18" style="color:var(--accent);flex:none"') + '<b>코엑스 문서로 바로 답하는 운영 질문</b></summary><div class="follow">' + OP_QS.map(function (q) { return '<button data-q="' + esc(q) + '">' + esc(q) + '</button>'; }).join('') + '</div></details>';
    return h + '<p class="t-desc" style="margin:0">승인 대기·현장 이슈 숫자와 신청 내용은 데모 데이터예요. 이 카드의 내용만 팀 DB의 공식 문서에서 가져와요.</p></div></div>';
  }
  var REQ_Q = { '위험물': '위험물을 반입하려면 어떻게 하나요?', '천장 배너': '천장 호이스트 1포인트 하중은 얼마까지예요?', '급배수': '급배수 공사는 아무 업체나 해도 되나요?', '부스 도면': '부스 최대 높이는 얼마인가요?', '방염': '방염 처리는 어떤 자재에 해야 하나요?', '광고시설물': '광고안내시설물은 어떻게 신청하나요?' };
  function reqRule(type) {   /* 신청 구분마다 한 번만 묻고 이 브라우저에 저장한다(다시 열어도 LLM을 또 부르지 않는다) */
    S.reqAi = S.reqAi || {};
    if (!REQ_Q[type] || (S.reqAi[type] && S.reqAi[type].st !== 'error') || SRV.inqBusy['rq:' + type]) return;
    SRV.inqBusy['rq:' + type] = true; S.reqAi[type] = { st: 'loading' }; soft();
    srvJson('/api/ask', { question: REQ_Q[type], event_id: SRV.ev, session: 'desk-approvals', role: 'operator', today: realDay() }).then(function (r) {
      if (!r) throw new Error('no answer');
      S.reqAi[type] = { st: /딱 맞는 문장은 찾지 못했어요|확정 답은 아니에요/.test(String(r.answer || '')) ? '관련 내용' : r.status, a: String(r.answer || ''), cites: (r.citations || []).slice(0, 4).map(function (c) { return { t: c.title || c.doc_title || c.doc_id, loc: c.loc || c.page || '' }; }) };
      SRV.inqBusy['rq:' + type] = false; save(); soft();
    }).catch(function () { SRV.inqBusy['rq:' + type] = false; S.reqAi[type] = { st: 'error' }; soft(); });
  }
  function clipLines(t, n) {   /* 긴 답은 문장 중간이 아니라 줄 끝에서 자르고, 잘랐다는 것을 적는다 */
    if (t.length <= n) return t;
    var cut = t.lastIndexOf('\n', n); if (cut < n * 0.5) cut = n;
    return t.slice(0, cut).trim() + '\n… (뒤는 줄였어요. 전체 답은 AI 어시스턴트에서 같은 질문으로 볼 수 있어요)';
  }
  function reqRuleHtml(r) {
    if (!EMB.on || !REQ_Q[r.type]) return '';
    var ai = (S.reqAi || {})[r.type];
    if (!ai) return '<div class="rq-rule"><button class="btn sm" data-rqrule="' + esc(r.type) + '">' + ic('spark', ' width="14" height="14"') + '코엑스 규정 근거 찾기</button><span class="t-desc">“' + esc(REQ_Q[r.type]) + '” 를 코엑스 문서에서 찾아요</span></div>';
    if (ai.st === 'loading') return '<div class="rq-rule on"><span class="t-desc">AI가 코엑스 공식 문서에서 근거를 찾는 중이에요…</span></div>';
    if (ai.st === 'error') return '<div class="rq-rule on"><span class="t-desc">근거를 받지 못했어요.</span><button class="btn sm" data-rqrule="' + esc(r.type) + '">다시 찾기</button></div>';
    return '<div class="rq-rule on' + (ai.st === '근거 있음' ? '' : ' warn') + '"><div class="rq-rule-h">' + ic('spark', ' width="14" height="14"') + '<b>코엑스 규정 근거</b><span class="pill ' + (ai.st === '근거 있음' ? 'ok' : 'warn') + '">' + esc(ai.st === '확인 필요' ? '근거 못 찾음' : ai.st) + '</span><span class="t-desc">질문: ' + esc(REQ_Q[r.type]) + '</span></div>'
      + '<div class="rq-rule-a">' + esc(clipLines(draftText(ai), 700)).replace(/\n/g, '<br>') + '</div>'
      + (ai.cites && ai.cites.length ? '<div class="chat-src"><span class="muted">근거</span>' + ai.cites.map(function (c, i) { return '<span class="pill">' + (i + 1) + ' · ' + esc(String(c.t).slice(0, 34)) + (c.loc && /^\d+$/.test(String(c.loc)) ? ' ' + c.loc + '쪽' : '') + '</span>'; }).join('') + '</div>' : '')
      + '<div class="t-desc">규정 문장만 찾아 준 것이에요. 이 신청이 규정에 맞는지는 AI가 판단하지 않았고, 신청 내용은 데모 데이터예요.</div></div>';
  }
  function viewOpHome() {
    var iss = D.issues.filter(function (i) { return issueSt(i) !== 'done'; }), esc2 = allInq().filter(function (q) { return inqSt(q) === 'escalated'; }).length;
    var h = '';   /* Lite v2: 인사·AI 입력창 구역 삭제 */
    h += '<section class="grid g-4">' + kpi('#op-approvals', '운영사 승인 대기', reqCount('op'), '건', '참가사·주최사 신청', null)
      + kpi('#op-approvals', '주최사 검토 중', reqCount('org'), '건', '직권 처리 가능', null)
      + kpi('#op-issues', '현장 이슈·이관 문의', iss.length, '건 진행', '긴급 ' + iss.filter(function (i) { return i.lvl === 'high'; }).length + ' · 이관 문의 ' + esc2, null)
      + kpi('#op-schedule', '11~12월 행사', D.venueSchedule.reduce(function (n, r) { return n + r.items.length; }, 0), '건', '5개 홀 · 오늘 기준', null) + '</section>';
    h += '<section class="card"><div class="card-h"><h2>전시장 일정 <span class="pill demo">데모</span></h2><a class="link-row" href="#op-schedule">크게 보기 →</a></div><div class="card-b">' + gantt(true) + '</div></section>';
    h += '<section class="grid g-main">' + (EMB.on ? opAiCard() : briefing([
      { need: true, t: '위험물(LPG) 반입 허가 1건이 승인 대기예요', d: '알파모션 · C-118 시연용. 코엑스 승인 물품 여부와 안전관리 계획 확인이 필요해요.', src: { label: '이용안내서 p.57' }, go: 'op-approvals', btn: '승인함 열기' },
      { need: true, t: 'Hall B 급배수 누수 · 담당 미배정', d: '푸드테크 쇼(데모) B-214 · 10:40 접수', i: 'alert', go: 'op-issues', btn: '이슈 배정' },
      { t: '주최사 검토 단계에 하중 초과 의심 신청이 있어요', d: '케이드라이브 천장 배너 180kg > 1Point 150kg. 운영사가 직권으로 반려할 수 있어요.', src: { chunk: 'coex-dwg-hall-c-ceiling-2024#01-rigging' } }
    ])) + '<div class="card"><div class="card-h"><h2>최근 처리 이력 <span class="pill demo">데모</span></h2><a class="link-row" href="#op-log">전체 →</a></div><div class="card-b tl">' + logRows().slice(0, 6).map(function (l) { return '<div><i>✓</i><span><b class="tnum">' + esc(l.at) + '</b> · ' + esc(l.who) + ' · ' + esc(l.text) + '</span></div>'; }).join('') + '</div></div></section>';
    return h;
  }
  function viewOpApprovals() {
    var all = evOn(OURS) ? reqAll() : [], grp = function (r) { var s = reqState(r).stage; return s === 'approved' || s === 'rejected' ? 'done' : s; };   /* 데모 신청은 모두 소싱인마켓 건 */
    var cnt = { op: 0, org: 0, done: 0 }; all.forEach(function (r) { cnt[grp(r)]++; });
    cnt.iss = D.issues.filter(function (i) { return issueSt(i) !== 'done' && evOn(i.ex); }).length + (evOn(OURS) ? allInq().filter(function (q) { return inqSt(q) === 'escalated'; }).length : 0);
    var L = all.filter(function (r) { return grp(r) === opTab && fpass('ap', 'from', r.from) && fpass('ap', 'type', r.type); });
    var nsel = Object.keys(opSel).filter(function (k) { return opSel[k]; }).length, allOn = opTab !== 'done' && L.length && L.every(function (r) { return opSel[r.id]; });
    var types = {}; all.forEach(function (r) { types[r.type] = 1; });
    var h = '<div class="page-h"><div><h1>통합 승인함</h1><p>참가사와 주최사가 올린 모든 신청을 최종 승인하거나 반려해요. 주최사 검토 중인 건도 직권으로 처리할 수 있어요.</p></div></div>';
    h += kstrip([{ l: '승인 대기', v: cnt.op, u: '건', c: 'warn' }, { l: '주최사 검토 중', v: cnt.org, u: '건', c: 'info' }, { l: '처리 완료', v: cnt.done, u: '건', c: 'ok' }, { l: '안전 관련', v: all.filter(function (r) { return grp(r) !== 'done' && (r.type === '위험물' || r.flag); }).length, u: '건', c: 'bad' }]);
    h += utabs([['op', '승인 대기', cnt.op], ['org', '주최사 검토 중', cnt.org], ['done', '처리 완료', cnt.done], ['iss', '현장 이슈·이관 문의', cnt.iss]], opTab, 'optab');   /* Q15: 현장 이슈 탭을 여기로 합침 */
    if (opTab === 'iss') return h + viewOpIssues().replace(/^<div class="page-h">[\s\S]*?<\/div><\/div>/, '');
    h += '<div class="toolbar">' + fchip('ap', 'from', '올린 곳', [['ex', '참가사', 'acc'], ['org', '주최사', 'info']]) + fchip('ap', 'type', '구분', Object.keys(types).map(function (t) { return [t, t]; }))
      + (opTab !== 'done' ? '<label class="row" style="gap:6px;font-size:12.5px;color:var(--text-2)"><input type="checkbox" data-selall="1"' + (allOn ? ' checked' : '') + '>이 탭 전체 선택</label>' : '') + '</div>';
    h += fsum(L.length, cnt[opTab], '건', 'ap');
    if (opTab !== 'done') h += '<div class="bulkbar' + (nsel ? ' on' : '') + '"><span><b class="tnum">' + nsel + '건</b> 선택' + (nsel ? '' : ' · 카드의 체크박스를 눌러 고르세요') + '</span><div class="row"><button class="btn sm" data-act="selnone"' + (nsel ? '' : ' disabled') + '>선택 해제</button><button class="btn sm primary" data-act="batchok"' + (nsel ? '' : ' disabled') + '>' + ic('check') + nsel + '건 일괄 승인</button></div></div>';
    return h + (L.length ? L.map(function (r) { return reqCard(r, opTab === 'done' ? 'view' : 'op'); }).join('') : '<div class="card">' + emptyState('check', opTab === 'op' ? '승인할 신청이 없어요' : '해당하는 신청이 없어요', factive('ap') ? '필터 때문에 안 보일 수 있어요.' : '새 신청이 오면 알림으로 알려 드려요.', factive('ap') ? ['<button class="btn sm" data-freset="ap">필터 초기화</button>'] : []) + '</div>');
  }
  /* 2026-11-16 결정(Q14): 운영사는 여러 행사를 운영 → 위에 행사 선택 탭(기본 '전체'). 고르면 그 행사의 승인·이슈·일정만 */
  var OURS = '소싱인마켓 2026';
  function evBase(n) { return String(n || '').replace(/\(데모\)/g, '').replace(/^2026\s*/, '').trim(); }
  function opEvt() { return S.opEvt || 'all'; }
  function evOn(name) { return opEvt() === 'all' || evBase(name) === evBase(opEvt()); }
  function opEvBar() {
    var L = []; D.venueSchedule.forEach(function (r) { r.items.forEach(function (it) { L.push([it.n, r.hall, it.s]); }); });
    L.sort(function (a, b) { return a[2] < b[2] ? -1 : 1; });
    return '<div class="ev-tabs" role="tablist" aria-label="행사 선택"><button role="tab" data-opevt="all" class="' + (opEvt() === 'all' ? 'on' : '') + '" aria-selected="' + (opEvt() === 'all') + '">전체 <em class="tnum">' + L.length + '</em></button>'
      + L.map(function (x) { var on = opEvt() === x[0]; return '<button role="tab" data-opevt="' + esc(x[0]) + '" class="' + (on ? 'on' : '') + '" aria-selected="' + on + '">' + esc(x[0].replace('(데모)', '')) + ' <em>' + esc(x[1]) + '</em></button>'; }).join('') + '</div>';
  }
  /* 전시장 일정 보강 (2026-11-16 팀 피드백): 겹치는 날 알림 · 이번 주 반입·설치·철거 · 선택한 행사 */
  var opEv = null;
  function isoAdd(iso, n) { var d = new Date(new Date(iso + 'T00:00:00').getTime() + n * 864e5); return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); }
  function wdK(iso) { return '일월화수목금토'[new Date(iso + 'T00:00:00').getDay()]; }
  function venueJobs() {
    var J = [];
    D.venueSchedule.forEach(function (row, ri) {
      row.items.forEach(function (it, ii) {
        var key = ri + '|' + ii;
        for (var k = it.setup; k >= 1; k--) J.push({ d: isoAdd(it.s, -k), hall: row.hall, n: it.n, job: '설치', t: '08:00 ~ 20:00', key: key });
        for (var d = it.s; d <= it.e; d = isoAdd(d, 1)) J.push({ d: d, hall: row.hall, n: it.n, job: '전시', t: '10:00 ~ 18:00', key: key });
        J.push({ d: it.e, hall: row.hall, n: it.n, job: '철거', t: '17:00 ~ 24:00', key: key });
      });
    });
    var O = { 설치: 0, 전시: 1, 철거: 2 };
    return J.sort(function (a, b) { return a.d < b.d ? -1 : a.d > b.d ? 1 : O[a.job] - O[b.job]; });
  }
  function viewOpSchedule() {
    var J = venueJobs(), JP = { 설치: 'warn', 전시: 'acc', 철거: '' };
    var h = '<div class="page-h"><div><h1>전시장 일정</h1><p>2026년 11~12월 홀별 행사와 설치 기간이에요. 막대를 누르면 아래 ‘선택한 행사’가 바뀌어요. 행사명은 소싱인마켓을 빼고 모두 가상이에요.</p></div></div><div class="card"><div class="card-b table-wrap">' + gantt(false) + '</div></div>';
    var byD = {}; J.forEach(function (j) { if (j.job !== '전시' && j.d >= D.today) (byD[j.d] = byD[j.d] || []).push(j); });
    var clash = Object.keys(byD).sort().filter(function (d) { var hs = {}; byD[d].forEach(function (j) { hs[j.hall] = 1; }); return Object.keys(hs).length >= 2; }).slice(0, 3);
    h += '<section class="card"><div class="card-h"><h2>겹치는 날 알림</h2><span class="muted" style="font-size:12px">같은 날 여러 홀에서 반입·반출이 있는 날</span></div><div class="card-b" style="display:flex;flex-direction:column;gap:10px">'
      + (clash.length ? clash.map(function (d) {
        var L = byD[d], ours = L.some(function (j) { return /소싱인마켓/.test(j.n); });
        return '<div class="clash"><span style="flex:none">' + ic('alert', ' width="18" height="18"') + '</span><span style="flex:1;min-width:0"><b>' + md(d) + '(' + wdK(d) + ') · ' + L.map(function (j) { return esc(j.hall) + ' ' + j.job; }).join(' + ') + '</b><br><span class="muted" style="font-size:12.5px">' + L.map(function (j) { return esc(j.n); }).join(' · ') + ' — 화물 출입 동선이 겹쳐요. 반입·반출 시간대를 나눠 안내해 주세요.</span></span>'
          + (ours ? (EMB.on ? '' : '<a class="btn sm" data-q="' + esc(md(d) + ' 화물 반입 차량 주차와 대기 동선 안내해줘') + '" href="#">주차 안내 보기</a>') : '<a class="btn sm" href="#op-mail">두 주최사에 메일 쓰기</a>') + '</div>';
      }).join('') : '<p class="muted" style="margin:0">앞으로 겹치는 반입·반출 일정이 없어요.</p>') + '</div></section>';
    var wEnd = isoAdd(D.today, 6), W = J.filter(function (j) { return j.d >= D.today && j.d <= wEnd; });
    h += '<section class="grid g-main"><div class="card"><div class="card-h"><h2>이번 주 반입·설치·철거</h2><span class="muted tnum" style="font-size:12px">' + md(D.today) + ' ~ ' + md(wEnd) + '</span></div><div class="table-wrap"><table class="stack hov"><thead><tr><th>날짜</th><th>홀</th><th>행사</th><th>작업</th><th>시간</th></tr></thead><tbody>'
      + (W.length ? W.map(function (j) { return '<tr data-opev="' + j.key + '" style="cursor:pointer"><td class="tnum">' + md(j.d) + '(' + wdK(j.d) + ')</td><td data-l="홀">' + esc(j.hall) + '</td><td data-l="행사">' + esc(j.n) + '</td><td data-l="작업"><span class="pill ' + JP[j.job] + '">' + j.job + '</span></td><td data-l="시간" class="tnum">' + j.t + '</td></tr>'; }).join('') : '<tr><td colspan="5" class="muted">이번 주에는 작업이 없어요.</td></tr>')
      + '</tbody></table></div></div>';
    var key = opEv, row, it;
    if (!key) D.venueSchedule.forEach(function (r, ri) { r.items.forEach(function (x, ii) { if (x.ours) key = ri + '|' + ii; }); });
    row = D.venueSchedule[+key.split('|')[0]]; it = row.items[+key.split('|')[1]];
    var su = isoAdd(it.s, -it.setup), iss = D.issues.filter(function (i) { return i.hall === row.hall && issueSt(i) !== 'done' && it.n.indexOf(i.ex.replace('(데모)', '')) >= 0; }).length;
    var kv = function (k, v) { return '<div class="row" style="justify-content:space-between;padding:6px 0;border-bottom:1px solid var(--line)"><span class="muted">' + k + '</span><b class="tnum" style="font-weight:600">' + v + '</b></div>'; };
    h += '<div class="card"><div class="card-h"><h2>선택한 행사</h2></div><div class="card-b"><div style="font-size:16px;font-weight:700;margin-bottom:6px">' + esc(it.n) + ' <span class="pill acc">' + esc(row.hall) + '</span></div>'
      + kv('설치', md(su) + '(' + wdK(su) + ') ~ ' + md(isoAdd(it.s, -1)) + '(' + wdK(isoAdd(it.s, -1)) + ')')
      + kv('전시', md(it.s) + '(' + wdK(it.s) + ') ~ ' + md(it.e) + '(' + wdK(it.e) + ')')
      + kv('철거', md(it.e) + '(' + wdK(it.e) + ') 17:00 ~ 24:00')
      + (it.ours ? kv('참가사', D.exhibitorsList.length + '곳') + kv('승인 대기', reqCount('op') + '건') : '')
      + kv('현장 이슈', iss + '건')
      + '<div class="row" style="margin-top:12px;flex-wrap:wrap">' + (it.ours ? '<a class="btn sm primary" href="#op-approvals">통합 승인함에서 보기</a>' : '') + '<a class="btn sm" href="#op-map">홀 맵</a><a class="btn sm" href="#op-mail">주최사에 메일</a></div>'
      + '<p class="muted" style="font-size:12px;margin:8px 0 0">위 간트 막대나 이번 주 표의 줄을 누르면 여기 내용이 바뀌어요.</p></div></div></section>';
    return h;
  }
  function viewOpMap() {
    if (!hallSel || !HallMap.HALLS[hallSel]) hallSel = 'c';
    var h = '<div class="page-h"><div><h1>홀 맵</h1><p>홀별 입실·공실과 동선을 봐요. 화물출입구·편의시설까지 길찾기를 할 수 있어요.</p></div><div class="hall-tabs" role="tablist">'
      + ['a', 'b', 'c', 'd'].map(function (k) { return '<button role="tab" aria-selected="' + (k === hallSel) + '" data-hall="' + k + '" class="' + (k === hallSel ? 'on' : '') + '">' + HALLS[k].name + '</button>'; }).join('') + '</div></div>';
    return h + '<div data-hallkey="' + hallSel + '">' + mapBlock(hallSel) + '</div>';
  }
  var TEAMS = ['홀매니저실', '전기 협력업체', '설비(급배수) 협력업체', '보안·안전팀', '통신 협력업체'];
  function viewOpIssues() {
    var lv = { high: '<span class="pill bad">긴급</span>', mid: '<span class="pill warn">보통</span>', low: '<span class="pill">낮음</span>' };
    var sp = { new: '<span class="pill bad">미배정</span>', assigned: '<span class="pill info">처리 중</span>', done: '<span class="pill ok">완료</span>' };
    var h = '<div class="page-h"><div><h1>현장 이슈</h1><p>홀별 현장 문제와 주최사가 넘긴 문의를 담당 팀에 배정하고 닫아요.</p></div></div>';
    var I = D.issues.filter(function (i) { return evOn(i.ex); }), cs = { new: 0, assigned: 0, done: 0 }; I.forEach(function (i) { cs[issueSt(i)]++; });
    h += kstrip([{ l: '긴급', v: I.filter(function (i) { return i.lvl === 'high' && issueSt(i) !== 'done'; }).length, u: '건', c: 'bad' }, { l: '미배정', v: cs.new, u: '건', c: 'warn' }, { l: '처리 중', v: cs.assigned, u: '건', c: 'info' }, { l: '완료', v: cs.done, u: '건', c: 'ok' }]);
    var halls = {}; I.forEach(function (i) { halls[i.hall] = (halls[i.hall] || 0) + 1; });
    h += '<div class="toolbar">' + fchip('iss', 'hall', '홀', Object.keys(halls).map(function (k) { return [k, k, null, halls[k]]; })) + fchip('iss', 'lvl', '등급', [['high', '긴급', 'bad'], ['mid', '보통', 'warn'], ['low', '낮음', 'n']]) + fchip('iss', 'st', '상태', [['new', '미배정', 'bad'], ['assigned', '처리 중', 'info'], ['done', '완료', 'ok']]) + '</div>';
    var IL = I.filter(function (i) { return fpass('iss', 'hall', i.hall) && fpass('iss', 'lvl', i.lvl) && fpass('iss', 'st', issueSt(i)); });
    h += fsum(IL.length, I.length, '건', 'iss');
    h += '<div class="card">' + (IL.length ? '' : emptyState('search', '조건에 맞는 이슈가 없어요', '', ['<button class="btn sm" data-freset="iss">필터 초기화</button>'])) + '<div class="table-wrap"' + (IL.length ? '' : ' hidden') + '><table class="stack hov"><thead><tr><th>이슈</th><th>홀</th><th>등급</th><th>담당</th><th>상태</th><th></th></tr></thead><tbody>'
      + IL.map(function (i) { var st = issueSt(i), team = (S.iss[i.id] || {}).team || i.team; return '<tr><td><div class="t-title">' + esc(i.title) + '</div><div class="t-desc">' + esc(i.ex) + ' · ' + i.at + '</div></td><td data-l="홀">' + i.hall + '</td><td data-l="등급">' + lv[i.lvl] + '</td><td data-l="담당"><label class="sr" for="tm-' + i.id + '">담당 팀</label><select id="tm-' + i.id + '" data-issteam="' + i.id + '"' + (st === 'done' ? ' disabled' : '') + '><option value="">선택</option>' + TEAMS.concat(team && TEAMS.indexOf(team) < 0 ? [team] : []).map(function (t) { return '<option' + (t === team ? ' selected' : '') + '>' + t + '</option>'; }).join('') + '</select></td><td data-l="상태">' + sp[st] + '</td><td>' + (st !== 'done' ? '<button class="btn sm" data-issdone="' + i.id + '">완료 처리</button>' : '') + '</td></tr>'; }).join('') + '</tbody></table></div></div>';
    var esq = evOn(OURS) ? allInq().filter(function (q) { return inqSt(q) === 'escalated'; }) : [];
    h += '<div class="card"><div class="card-h"><h2>주최사가 넘긴 문의</h2><span class="muted" style="font-size:12px">' + esq.length + '건</span></div><div class="card-b" style="display:flex;flex-direction:column;gap:10px">'
      + (esq.length ? esq.map(function (q) { var res = answer(q.ask); return '<div class="verdict"><span class="ck warn">!</span><div style="flex:1;min-width:0"><b>' + esc(q.q) + '</b><div class="t-desc">' + esc(q.co) + ' · ' + q.at + '</div>' + (res.cites && res.cites.length ? '<div class="row" style="margin-top:6px">' + res.cites.map(function (c, k) { return cite(c, String(k + 1)); }).join('') + '</div>' : '<div class="t-desc" style="margin-top:4px">근거 문서 없음 · 운영사 판단 필요</div>') + '</div><button class="btn sm" data-inqdone="' + q.id + '">답변 완료</button></div>'; }).join('') : emptyState('chat', '넘어온 문의가 없어요', '주최사가 시설 문의를 이관하면 여기로 와요.')) + '</div></div>';
    return h;
  }
  var LOG_SEED = [{ at: '11.04 17:40', who: '운영사', text: '승인 · ㈜한빛로보틱스 · 참가업체 디렉토리 정보' }, { at: '11.04 16:05', who: '주최사', text: '반려 · ㈜한빛로보틱스 · 부스 디자인 도면 (Lay-out)' }, { at: '11.04 11:20', who: '운영사', text: '배정 · Hall A 화물출입구 2 반입 지연 → 홀매니저실' }];
  function logRows() { return (S.log || []).concat(LOG_SEED); }
  function viewOpLog() {
    var A = logRows(), L = A.filter(function (l) { return fpass('log', 'who', l.who); }), wc = {}; A.forEach(function (l) { wc[l.who] = (wc[l.who] || 0) + 1; });
    return '<div class="page-h"><div><h1>처리 이력</h1><p>세 역할이 승인·반려·배정한 기록이에요. ' + (EMB.on ? '서버에 저장돼 다른 기기에서도 같이 보여요.' : '이 브라우저 안에서만 남아요.') + '</p></div></div><div class="toolbar">' + fchip('log', 'who', '처리자', ['운영사', '주최사', '참가사'].map(function (k) { return [k, k, { 운영사: 'warn', 주최사: 'info', 참가사: 'acc' }[k], wc[k] || 0]; })) + '</div>' + fsum(L.length, A.length, '건', 'log') + '<div class="card"><div class="table-wrap tall"><table class="stack"><thead><tr><th>시각</th><th>처리자</th><th>내용</th></tr></thead><tbody>'
      + L.map(function (l) { return '<tr><td data-l="시각" class="tnum">' + esc(l.at) + '</td><td data-l="처리자"><span class="role-pill ' + (l.who === '운영사' ? 'op' : l.who === '주최사' ? 'org' : 'ex') + '">' + esc(l.who) + '</span></td><td data-l="내용">' + esc(l.text) + '</td></tr>'; }).join('') + '</tbody></table></div></div>';
  }

  /* ================= v3 · 피처링에서 가져온 공통 부품 ================= */
  /* 상태 탭(밑줄) + 건수 */
  function utabs(list, cur, attr) {
    return '<div class="utabs" role="tablist">' + list.map(function (t) { return '<button role="tab" aria-selected="' + (t[0] === cur) + '" data-' + attr + '="' + t[0] + '" class="' + (t[0] === cur ? 'on' : '') + '">' + t[1] + (t[2] != null ? '<em class="tnum">' + t[2] + '</em>' : '') + '</button>'; }).join('') + '</div>';
  }
  /* KPI 상태 스트립: 색 점 + 건수 한 줄 */
  function kstrip(items, extra, even) {
    return '<div class="kstrip' + (even ? ' even' : '') + '"' + (even ? ' style="--ks-n:' + items.length + '"' : '') + '>' + items.map(function (x) { return '<div class="ks"><span class="ks-l">' + (x.c ? '<i class="sdot ' + x.c + '"></i>' : '') + x.l + '</span><b class="tnum">' + x.v + (x.u ? '<small>' + x.u + '</small>' : '') + '</b></div>'; }).join('') + (extra ? '<div class="ks-x">' + extra + '</div>' : '') + '</div>';
  }
  function quota(a, b, l) { var p = a / b; return '<span class="quota' + (p > .9 ? ' bad' : p > .7 ? ' warn' : '') + '">' + l + ' <b class="tnum">' + a + '</b><span class="tnum">/' + b + '</span></span>'; }
  /* 빈 상태: 아이콘 + 제목 + 선행 조건 안내 + 바로가기 */
  function emptyState(icon, title, desc, ctas) {
    return '<div class="empty-st"><span class="es-ic">' + ic(icon) + '</span><b>' + title + '</b>' + (desc ? '<p>' + desc + '</p>' : '') + (ctas && ctas.length ? '<div class="row" style="justify-content:center">' + ctas.join('') + '</div>' : '') + '</div>';
  }
  function infoBanner(icon, title, desc, btn) {
    return '<div class="info-bn"><span class="ib-ic">' + ic(icon) + '</span><div style="flex:1;min-width:0"><b>' + title + '</b><p>' + desc + '</p></div>' + (btn || '') + '</div>';
  }
  /* 필터 칩 드롭다운 (체크박스 + 상태 점) */
  var FL = {}, FOPT = {};
  function fsel(pg, key) { return ((FL[pg] || {})[key]) || {}; }
  function fpass(pg, key, v) { var s = fsel(pg, key), on = Object.keys(s).filter(function (k) { return s[k]; }); return !on.length || !!s[v]; }
  function factive(pg) { var f = FL[pg] || {}; return Object.keys(f).some(function (k) { return Object.keys(f[k]).some(function (v) { return f[k][v]; }); }); }
  function fchip(pg, key, label, opts) {
    FOPT[pg + '|' + key] = { label: label, opts: opts };
    var s = fsel(pg, key), n = opts.filter(function (o) { return s[o[0]]; }).length;
    return '<button class="fchip' + (n ? ' on' : '') + '" data-fchip="' + pg + '|' + key + '" aria-haspopup="true">' + label + (n ? '<b class="tnum">' + n + '</b>' : '') + ic('chev', ' class="cv" width="12" height="12"') + '</button>';
  }
  /* 펼쳐 둔 필터 줄: 항목 이름 + 선택지 버튼(여러 개 선택). '전체'는 선택을 모두 푼다 */
  function frow(pg, key, label, opts) {
    var s = fsel(pg, key), any = opts.some(function (o) { return s[o[0]]; });
    return '<div class="frow" role="group" aria-label="' + label + '"><span class="frow-l">' + label + '</span><div class="filters"><button type="button" data-ftog="' + pg + '|' + key + '|*" class="' + (any ? '' : 'on') + '" aria-pressed="' + !any + '">전체</button>'
      + opts.map(function (o) { return '<button type="button" data-ftog="' + pg + '|' + key + '|' + o[0] + '" class="' + (s[o[0]] ? 'on' : '') + '" aria-pressed="' + !!s[o[0]] + '">' + (o[2] ? '<i class="sdot ' + o[2] + '"></i> ' : '') + o[1] + (o[3] != null ? '<em class="tnum">' + o[3] + '</em>' : '') + '</button>'; }).join('') + '</div></div>';
  }
  function fsum(shown, total, unit, pg) {
    return '<div class="fsum"><span>현재 조건 기준 <b class="tnum">' + shown + unit + '</b> / 전체 ' + total + unit + ' · 기준일 ' + md(D.today) + '</span>' + (pg && factive(pg) ? '<button class="link-row" data-freset="' + pg + '">' + ic('reset', ' width="13" height="13"') + ' 필터 초기화</button>' : '') + '</div>';
  }
  function fchipPop(id) {
    var o = FOPT[id], p = id.split('|'), s = fsel(p[0], p[1]);
    return '<div class="pop-h"><b>' + o.label + '</b><button class="link-row" data-fclear="' + id + '">선택 해제</button></div><div class="pop-list">' + o.opts.map(function (x) { return '<label class="pop-opt"><input type="checkbox" data-fopt="' + id + '|' + x[0] + '"' + (s[x[0]] ? ' checked' : '') + '>' + (x[2] ? '<i class="sdot ' + x[2] + '"></i>' : '') + '<span>' + x[1] + '</span>' + (x[3] != null ? '<em class="tnum">' + x[3] + '</em>' : '') + '</label>'; }).join('') + '</div>';
  }

  /* 팝오버 (데스크톱은 기준 버튼 아래, 767px 이하는 바텀시트) */
  var popAnchor = null, popJust = false;
  function openPop(anchor, html, cls) {
    var p = $('#pop');
    if (p && !p.hidden && popAnchor === anchor) { closePop(); return; }
    if (!p) { p = document.createElement('div'); p.id = 'pop'; p.setAttribute('role', 'dialog'); document.body.appendChild(p); }
    p.className = 'pop ' + (cls || ''); p.innerHTML = html; p.hidden = false; popAnchor = anchor; popJust = true;
    if (anchor) anchor.setAttribute('aria-expanded', 'true');
    placePop();
  }
  function placePop() {
    var p = $('#pop'); if (!p || p.hidden || !popAnchor) return;
    if (innerWidth <= 767) { p.classList.add('sheet'); p.style.left = p.style.top = ''; return; }
    p.classList.remove('sheet');
    /* 화면 배율(fit.js)이 1이 아니면 좌표를 배율로 나눠 CSS 단위로 맞춘다 */
    var Z = window.__fitZ || 1, R = popAnchor.getBoundingClientRect(), r = { left: R.left / Z, top: R.top / Z, bottom: R.bottom / Z }, w = p.offsetWidth, h = p.offsetHeight, IW = innerWidth / Z, IH = innerHeight / Z;
    var left = Math.min(Math.max(8, r.left), IW - w - 8), top = r.bottom + 6;
    if (top + h > IH - 8 && r.top - h - 6 > 8) top = r.top - h - 6;
    p.style.left = left + 'px'; p.style.top = Math.max(8, top) + 'px';
  }
  function closePop() { var p = $('#pop'); if (p) p.hidden = true; if (popAnchor) popAnchor.setAttribute('aria-expanded', 'false'); popAnchor = null; }
  function refreshPop(html) { var p = $('#pop'); if (p && !p.hidden) { p.innerHTML = html; placePop(); } }

  /* ---------- 알림 팝오버: 전체 / 읽지 않음 / 읽음 ---------- */
  var NOTI_SEED = {
    exhibitor: [{ id: 'ne1', from: '주최사', at: '11.03 16:05', t: '부스 디자인 도면이 반려됐어요', d: '통로 너비·벽면 이격거리 표기 누락 · 마감 11.06', go: 'submissions' }, { id: 'ne2', from: '운영사', at: '11.04 17:40', t: '참가업체 디렉토리 정보가 승인됐어요', go: 'submissions' }, { id: 'ne3', from: '주최사', at: '11.02 09:00', t: '기술지원 신청 취합 마감은 11.16이에요', go: 'schedule' }],
    organizer: [{ id: 'no1', from: '참가사', at: md(D.today) + ' 09:12', t: '미래오토텍이 새 문의를 보냈어요', go: 'org-inbox' }, { id: 'no2', from: 'AI', at: md(D.today) + ' 08:50', t: '케이드라이브 천장 배너가 하중 기준을 넘는 것 같아요', d: '180kg > 1Point 150kg', go: 'org-review' }, { id: 'no3', from: '콜드메일', at: '11.04 18:20', t: '한결로봇·그리드AMR이 참가 제안에 회신했어요', go: 'org-mail' }],
    operator: [{ id: 'np1', from: '현장', at: md(D.today) + ' 10:40', t: 'Hall B 급배수 누수가 접수됐어요', d: 'B-214 · 담당 미배정', go: 'op-issues' }, { id: 'np2', from: '주최사', at: md(D.today) + ' 09:30', t: '기술지원 취합본 1차가 올라왔어요', go: 'op-approvals' }, { id: 'np3', from: '참가사', at: '11.03 11:00', t: '알파모션 위험물 반입 허가 신청이 들어왔어요', go: 'op-approvals' }]
  };
  var notiTab = 'all';
  function notis() {
    var me = D.roles[S.role].label;
    var L = (S.log || []).filter(function (l) { if (l.who === me) return false; return S.role === 'exhibitor' ? /한빛로보틱스/.test(l.text) : true; }).map(function (l) {
      var go = S.role === 'exhibitor' ? 'submissions' : S.role === 'organizer' ? (/문의/.test(l.text) ? 'org-inbox' : 'org-review') : (/문의|이슈/.test(l.text) ? 'op-issues' : 'op-approvals');
      return { id: 'l' + l.at + l.text, from: l.who, at: l.at, t: l.text, go: go };
    });
    if (S.role === 'exhibitor') L = L.concat(allNotices().map(function (n) { return { id: n.id, from: n.from, at: n.date || '', t: n.title, go: 'notices' }; }));   /* Lite v2: 공지·변경사항은 알림(종)으로 */
    return L.concat(NOTI_SEED[S.role] || []);
  }
  function unreadN() { return notis().filter(function (n) { return !S.notiRead[n.id]; }).length; }
  function notiHtml() {
    var L = notis(), un = L.filter(function (n) { return !S.notiRead[n.id]; }), rd = L.length - un.length;
    var shown = notiTab === 'unread' ? un : notiTab === 'read' ? L.filter(function (n) { return S.notiRead[n.id]; }) : L;
    return '<div class="pop-h"><b>알림</b><div class="row" style="gap:10px"><button class="link-row" data-act="notiall"' + (un.length ? '' : ' disabled') + '>모두 읽기</button><button class="icon-btn" style="width:28px;height:28px" data-act="notiset" aria-label="알림 설정">' + ic('gear') + '</button></div></div>'
      + utabs([['all', '전체', L.length], ['unread', '읽지 않음', un.length], ['read', '읽음', rd]], notiTab, 'ntab')
      + '<div class="noti-list">' + (shown.length ? shown.map(function (n) { return '<button class="noti' + (S.notiRead[n.id] ? '' : ' new') + '" data-noti="' + esc(n.id) + '" data-ngo="' + (n.go || '') + '"><span class="nfrom">' + esc(n.from) + '</span><span class="nt">' + esc(n.t) + '</span>' + (n.d ? '<span class="nd">' + esc(n.d) + '</span>' : '') + '<span class="nat tnum">' + n.at + '</span></button>'; }).join('')
        : emptyState('bell', notiTab === 'unread' ? '읽지 않은 알림이 없어요' : '아직 알림이 없어요', '승인·반려·문의 답변이 생기면 여기로 모여요.')) + '</div>';
  }
  function paintBell() { var d = $('.topbar .dot'); if (d) d.hidden = !S.role || !unreadN(); }

  /* ---------- "?" 화면 안내 팝오버 ---------- */
  var HELP = {
    home: { q: '대시보드에서 무엇을 보나요?', know: ['개막까지 남은 날과 준비 단계', '필수 서류·기술지원 신청 진행률', 'AI가 먼저 찾은 위험(반려 사유, 반입 규격)'], parts: ['AI 입력창과 시나리오 카드', '전시 일정 · 준비 단계', 'KPI 4개', '미완료 할 일 · 공지'] },
    apply: { q: '신청 전에 무엇을 하나요?', know: ['신청 서류 체크리스트', '신청 마감 캘린더', '희망 홀의 도면 값'], parts: ['AI 입력창', '체크리스트', '마감 캘린더'] },
    schedule: { q: '세부 일정표는 어떻게 쓰나요?', know: ['담당자별 할 일과 마감', '주최사·코엑스 일정'], parts: ['체크리스트', '11월 캘린더'], warn: '체크하면 대시보드 진행률에 바로 반영돼요.' },
    submissions: { q: '제출·신청 관리에서 알 수 있는 것', know: ['서류마다 필수 여부와 제출처', '참가사 제출 → 주최사 검토 → 운영사 승인 단계', '반려·보류 사유'], parts: ['상태 탭(건수)', '요약 스트립', '서류 표'], warn: '조건부 서류는 AI 사전 점검 답에 따라 필수 여부가 바뀌어요.' },
    check: { q: 'AI 사전 점검은 무엇을 하나요?', know: ['반려 이력과 규정으로 수정본 점검', '부스 계획에 따라 필요한 서류 판정'], parts: ['① 제출 전 점검', '② 조건별 필수 판정'], warn: '판정은 규칙으로, 설명은 AI가 맡아요.' },
    library: { q: 'Library의 문서는 무엇인가요?', know: ['AI 답변의 근거 문서', '문서별 검증 단계(원문 확인 · 검토 필요)'], parts: ['안내서·규정', 'COEX 웹 지식', '도면', '연락처'] },
    halls: { q: '홀 맵·도면에서 알 수 있는 것', know: ['홀 규격(면적·천장고·하중·화물출입구)', '부스 입실·공실과 내 부스 위치', '통로를 따라 계산한 길찾기'], parts: ['홀 탭', '규격 표', '2D/3D 맵', '길찾기', '자료 간 차이'], warn: '부스 배치·번호·편의시설 위치는 데모 개략값이에요.' },
    company: { q: '기업 정보는 어디에 쓰이나요?', know: ['신청서·디렉토리에 자동으로 채워지는 정보', '담당자와 부스 App 권한'], parts: ['회사 정보', '담당자 표 · 초대'] },
    booth: { q: '부스 App은 무엇인가요?', know: ['전시 기간 현장용 화면', '리드 수집·현장 요청·현장 AI'], parts: ['오늘', '리드', '요청', 'AI'] },
    'org-home': { q: '주최 대시보드에서 무엇을 보나요?', know: ['참가사 준비 단계별 진행률', '검토 대기 서류와 새 문의', 'AI가 먼저 찾은 위험'], parts: ['AI 입력창', 'KPI 4개', 'AI 인사이트 질문', '단계별 현황 · AI 브리핑'] },
    'org-exhibitors': { q: '참가사 현황은 어떻게 쓰나요?', know: ['참가사별 필수 서류 진행률', '반려·문의 건수와 상태'], parts: ['상태 스트립', '필터 칩 · 검색', '선택 후 일괄 독려', '행 ··· 메뉴'], warn: '㈜한빛로보틱스는 참가사 화면의 실제 상태가 반영돼요.' },
    'org-review': { q: '서류 1차 검토는 어떻게 하나요?', know: ['참가사 서류를 근거 문서와 대조', '통과하면 운영사 승인함으로 넘어감'], parts: ['검토 대기 · 보류 · 통과 · 반려 탭', '서류 카드'], warn: '보류는 참가사에게 확인을 요청하고 결정을 미루는 상태예요.' },
    'org-inbox': { q: '문의 관리는 어떻게 하나요?', know: ['참가사 문의와 AI 답변 초안', '근거로 답할 수 없으면 확정 보류'], parts: ['상태 탭', '문의 목록', '답변 · 근거 · 이관'] },
    'org-map': { q: '부스 배정 맵', know: ['Hall C 입실·공실'], parts: ['맵', '부스 카드 · 배정'], warn: '배정은 이 브라우저에서만 저장돼요.' },
    'org-relay': { q: '운영사 제출 현황', know: ['주최사가 운영사에 올린 신청과 승인 상태'], parts: ['신청 카드', '새 신청'] },
    'org-mail': { q: '콜드메일 발송은 어떻게 하나요?', know: ['협력업체·개별섭외업체에 개인화 메일 일괄 발송', '발송·열람·회신 현황'], parts: ['이용 현황 스트립', '상태 탭', '메일 표', '3단계 편집기(받는 사람 → 작성 → 확인)'], warn: '데모라 실제 메일은 나가지 않아요. 수신 거부한 곳은 자동으로 빠져요.' },
    'op-home': { q: '통합 관제에서 무엇을 보나요?', know: ['승인 대기와 현장 이슈', '전시장 일정'], parts: ['KPI 4개', 'AI 인사이트', '일정 간트', '브리핑 · 처리 이력'] },
    'op-approvals': { q: '통합 승인함', know: ['참가사·주최사 신청 전체', '주최사 검토 중인 건의 직권 처리'], parts: ['상태 탭', '선택 후 일괄 승인', '반려 사유 AI 초안'] },
    'op-schedule': { q: '전시장 일정', know: ['11~12월 홀별 행사와 설치 기간'], parts: ['간트 차트'] },
    'op-map': { q: '홀 맵', know: ['홀별 입실·공실과 동선'], parts: ['홀 탭', '맵', '길찾기'] },
    'op-issues': { q: '현장 이슈', know: ['홀별 현장 문제와 등급', '주최사가 넘긴 문의'], parts: ['상태 스트립', '필터 칩', '이슈 표 · 담당 배정'] },
    'op-log': { q: '처리 이력', know: ['세 역할의 승인·반려·배정 기록'], parts: ['처리자 필터', '이력 표'] },
    'op-mail': { q: '협력업체 메일', know: ['전기·급배수·통신 등 협력업체에 일괄 안내·요청'], parts: ['이용 현황', '상태 탭', '3단계 편집기'], warn: '데모라 실제 메일은 나가지 않아요.' },
    'ex-mail': { q: '바이어 초청 메일은 어떻게 쓰나요?', know: ['바이어·기존 고객·잠재 고객에게 부스 초청·상담 예약 메일을 한 번에 발송', '{회사명}·{담당자}·{부스위치}가 받는 곳마다 채워짐', '발송·열람·회신 현황'], parts: ['이용 현황', '상태 탭', '3단계 편집기(받는 사람 → 작성 → 확인)', '메일 앱으로 열기'], warn: '데모라 실제 메일은 나가지 않아요. 수신 거부한 곳은 자동으로 빠져요.' }
  };
  function helpPop(r) {
    var H = HELP[r] || { q: '이 화면은?', know: [routesFor()[r].t + ' 화면이에요.'], parts: [] };
    return '<div class="pop-h"><b>' + esc(H.q) + '</b></div><div class="help-b"><div class="h-sec"><span>이 화면에서 알 수 있는 것</span><ul>' + H.know.map(function (k) { return '<li>' + esc(k) + '</li>'; }).join('') + '</ul></div>'
      + (H.parts.length ? '<div class="h-sec"><span>화면 구성</span><div class="h-parts">' + H.parts.map(function (k, i) { return '<div><i>' + (i + 1) + '</i>' + esc(k) + '</div>'; }).join('') + '</div></div>' : '')
      + (H.warn ? '<div class="h-warn">' + ic('alert', ' width="15" height="15" style="flex:none;margin-top:2px"') + '<span>' + esc(H.warn) + '</span></div>' : '') + '</div>';
  }
  function injectHelp(cur, c) {
    if (cur === 'assistant') return;
    var chip = '<button class="qchip" data-help="' + cur + '" aria-haspopup="true"><b>?</b><span>' + esc((HELP[cur] || {}).q || '이 화면은?') + '</span></button>';
    var h1 = c.querySelector('.page-h h1'), hero = c.querySelector('.hero');
    if (h1) h1.insertAdjacentHTML('beforeend', chip);
    else if (hero) hero.insertAdjacentHTML('afterbegin', '<div class="hero-help">' + chip + '</div>');
  }

  /* ---------- 화면별 AI 넛지 (스크롤하면 문구가 바뀜) ---------- */
  var NUDGES = {
    home: [['도면 수정본에 반려 사유가 남아 있어요. 지금 볼까요?', { go: 'check' }], ['이번 주 마감 서류를 정리해 드릴까요?', { q: '이번 주 마감 뭐 있어?' }]],
    apply: [['Hall A 분할 사용이 되는지 확인해 드릴까요?', { q: 'Hall A 분할 사용 가능해?' }], ['정기대관 절차를 정리해 드릴까요?', { q: '코엑스 정기대관 절차 알려줘' }]],
    schedule: [['7일 안에 끝낼 일을 정리해 드릴까요?', { q: '이번 주 마감 뭐 있어?' }]],
    submissions: [['반려된 도면을 다시 내기 전에 점검해 드릴까요?', { go: 'check' }], ['커피머신을 쓰면 급배수 신청이 필요해요. 확인할까요?', { q: '커피머신 급배수 신청' }]],
    check: [['수정 요청 초안을 대신 써 드릴까요?', { q: '박정훈 님에게 수정 요청 초안 써줘' }]],
    library: [['찾는 규정을 문장으로 물어보시겠어요?', { q: 'Hall C 천장 배너 하중 얼마까지야?' }]],
    halls: [['반입 차량 높이를 화물출입구와 비교해 드릴까요?', { q: 'Hall C 화물출입구 크기는?' }], ['로딩독 진입 동선을 알려 드릴까요?', { q: '3층 로딩독 어떻게 들어가?' }]],
    'org-home': [['서류가 늦은 참가사를 정리해 드릴까요?', { q: '서류 지연 참가사 정리해줘' }], ['새 문의에 답변 초안을 확인할까요?', { go: 'org-inbox' }]],
    'org-exhibitors': [['지연 참가사에 독려 알림을 보낼까요?', { act: 'nudgeall' }], ['진행률이 낮은 참가사를 골라 드릴까요?', { q: '서류 지연 참가사 정리해줘' }]],
    'org-review': [['하중 초과 의심 신청의 기준을 볼까요?', { q: 'Hall C 천장 배너 하중 얼마까지야?' }]],
    'org-inbox': [['자주 오는 문의 주제를 정리해 드릴까요?', { q: '참가사 문의 많이 온 주제는?' }]],
    'org-map': [['공실만 골라 볼까요?', { act: 'vacant' }]],
    'org-relay': [['반입 배정표를 화물출입구 규격과 맞춰 볼까요?', { q: 'Hall C 화물출입구 크기는?' }]],
    'org-mail': [['개별섭외 회신률을 알려 드릴까요?', { q: '개별섭외 회신률 알려줘' }]],
    'op-home': [['오늘 먼저 승인할 신청을 골라 드릴까요?', { q: '오늘 먼저 승인할 신청 알려줘' }]],
    'op-approvals': [['마감이 가까운 신청부터 정리해 드릴까요?', { q: '오늘 먼저 승인할 신청 알려줘' }]],
    'op-issues': [['누수 이슈의 점검 기준을 볼까요?', { q: '전시 기간 중 급배수 점검은?' }]],
    'op-schedule': [['Hall C 반입 계획 승인 건을 볼까요?', { go: 'op-approvals' }]],
    'op-map': [['화물출입구 규격을 알려 드릴까요?', { q: 'Hall C 화물출입구 크기는?' }]],
    'op-mail': [['협력업체 회신 현황을 알려 드릴까요?', { q: '협력업체 회신 현황 알려줘' }]],
    'ex-mail': [['아직 연락 안 한 기존 고객에게 초청 메일을 쓸까요?', { go: 'ex-mail' }]]
  };
  /* [SERVER] 서버가 있으면 가상 행사 시나리오 질문을 던지는 넛지는 띄우지 않는다(서버 챗봇은 소싱인마켓 자료로만 답한다). 화면 이동·동작 넛지는 그대로. */
  function nudgesFor(r) { var L = NUDGES[r]; if (L && EMB.on) L = r === 'submissions' || r === 'check' ? null : L.filter(function (x) { return !x[1].q && x[1].go !== 'check' && x[1].go !== 'submissions'; }); return L && L.length ? L : null; }   /* 제출·신청 관리의 넛지는 가상 서류(반려된 도면) 이야기라 서버 연결 시 띄우지 않는다 */
  function nudgeHtml(cur) {
    var L = nudgesFor(cur); if (!L || S.nudgeOff[cur] || miniOpen) return '';
    var i = window.scrollY > 280 && L[1] ? 1 : 0;
    return '<div class="nudge" id="nudge" data-i="' + i + '" data-r="' + cur + '">' + ic('spark', ' width="15" height="15" style="flex:none"') + '<button class="nudge-t" data-nudgego="1">' + esc(L[i][0]) + '</button><button data-act="nudge-x" aria-label="이 화면에서 닫기">' + ic('x', ' width="14" height="14"') + '</button></div>';
  }
  function nudgeGo() {
    var n = $('#nudge'); if (!n) return; var NL = nudgesFor(n.dataset.r); if (!NL || !NL[+n.dataset.i]) return; var a = NL[+n.dataset.i][1];
    if (a.q) { S.active = null; go('assistant'); setTimeout(function () { ask(a.q, { fresh: true }); }, 30); }
    else if (a.go) go(a.go);
    else if (a.act === 'nudgeall') $('[data-act=nudgeall]') && $('[data-act=nudgeall]').click();
    else if (a.act === 'vacant') { MS.filter = 'vacant'; soft(); }
  }

  /* ---------- 행 ··· 메뉴 ---------- */
  function rowMenuPop(kind, id) {
    if (kind === 'ex') { var exDone = D.exhibitorsList.some(function (e) { return e.co === id && exStatus(e) === 'done'; }); return '<div class="menu"><button data-nudge="' + esc(id) + '"' + (exDone ? ' disabled title="서류를 모두 낸 참가사예요"' : '') + '>' + ic('bell') + '독려 알림 보내기' + (exDone ? ' (완료)' : '') + '</button><button data-exmap="' + esc(id) + '">' + ic('map') + '부스 위치 보기</button><button data-go="org-review">' + ic('check') + '서류 검토로 가기</button></div>'; }
    if (kind === 'mail') return '<div class="menu"><button data-mopen="' + id + '">' + ic('doc') + '열기</button><button class="danger" data-mdel="' + id + '">' + ic('x') + '삭제</button></div>';
    return '';
  }

  /* ================= 콜드메일 일괄 발송 ================= */
  var MC = D.mailContacts, MT = D.mailTemplates, mailTab = 'all', mailEd = null;
  var MST = { new: ['', '미접촉'], sent: ['info', '발송함'], opened: ['acc', '열람'], replied: ['ok', '회신'], optout: ['bad', '수신 거부'] };
  function mailOwner() { return S.role === 'operator' ? 'operator' : S.role === 'exhibitor' ? 'exhibitor' : 'organizer'; }
  /* 받는 곳 종류: prospect 개별섭외(주최사) · partner 협력업체(주최사·운영사) · buyer 바이어(참가사) */
  var MKIND = { prospect: ['acc', '개별섭외'], partner: ['info', '협력업체'], buyer: ['ok', '바이어'] };
  function kindsFor() { return S.role === 'operator' ? ['partner'] : S.role === 'exhibitor' ? ['buyer'] : ['prospect', 'partner']; }
  function adKind(k) { return k === 'prospect' || k === 'buyer'; }
  function pastLabel(k) { return k === 'prospect' ? '참가 이력' : k === 'buyer' ? '거래 이력' : '코엑스 등록'; }
  function pastOpts(k) { return k === 'prospect' ? ['2025 참가', '2024 참가', '미참가'] : k === 'buyer' ? ['기존 고객', '상담 이력', '신규'] : ['코엑스 등록', '미등록']; }
  function mailsAll() {
    var mine = (S.mails || []), ids = {}; mine.forEach(function (m) { ids[m.id] = 1; });
    return mine.concat(D.mailSeed.filter(function (m) { return !ids[m.id]; })).filter(function (m) { return m.owner === mailOwner() && !S.mailDel[m.id]; });
  }
  function contactOf(id) { return MC.prospect.concat(MC.partner, MC.buyer || []).filter(function (c) { return c.id === id; })[0]; }
  function cst(c) { return S.cst[c.id] || c.st; }
  function merge(s, c) { return String(s || '').replace(/\{회사명\}/g, c.co).replace(/\{담당자\}/g, c.who).replace(/\{분야\}/g, c.cat).replace(/\{부스위치\}/g, S.role === 'exhibitor' ? ex().hall + ' ' + ex().booth.replace(' 외 3', '~231') : 'Hall C 공실 구역').replace(/\{전시일정\}/g, ex().show); }
  function mailCounts(L) { return { all: L.length, draft: L.filter(function (m) { return m.st === 'draft'; }).length, sent: L.filter(function (m) { return m.st === 'sent'; }).length }; }
  function monthUsed() { return mailsAll().filter(function (m) { return m.st !== 'draft'; }).reduce(function (n, m) { return n + m.to.length; }, 0) + 41; }
  function viewMail() {
    if (mailEd) return viewMailEditor();
    var op = S.role === 'operator', exr = S.role === 'exhibitor', L = mailsAll(), cnt = mailCounts(L), sent = L.filter(function (m) { return m.st === 'sent'; });
    var nTo = sent.reduce(function (n, m) { return n + m.to.length; }, 0), nOpen = sent.reduce(function (n, m) { return n + m.open; }, 0), nRep = sent.reduce(function (n, m) { return n + m.reply; }, 0);
    var optout = kindsFor().reduce(function (a, k) { return a.concat(MC[k]); }, []).filter(function (c) { return cst(c) === 'optout'; }).length;
    var shown = L.filter(function (m) { return mailTab === 'all' || m.st === mailTab; });
    var h = '<div class="page-h"><div><h1>' + (op ? '협력업체 메일' : exr ? '바이어 초청 메일' : '콜드메일 발송') + '</h1><p>' + (op ? '전기·급배수·통신 협력업체에 근거 문서 값이 들어간 메일을 한 번에 보내요.' : exr ? '바이어·고객사에 ' + esc(ex().short) + ' 부스 초청과 상담 예약 메일을 한 번에 보내요.' : '협력업체와 개별섭외업체에 근거 문서 값이 들어간 메일을 한 번에 보내요.') + '</p></div><div class="row"><button class="btn" data-help="' + route() + '">' + ic('book') + '발송 가이드</button><button class="btn primary" data-mx="new">+ 새 ' + (op ? '메일' : exr ? '초청 메일' : '콜드메일') + '</button></div></div>';
    h += infoBanner('send', '받는 사람 고르기 → AI 초안 → 확인·발송, 3단계예요', '받는 사람마다 {회사명}·{담당자}가 채워지고, 수신 거부한 곳은 자동으로 빠져요. 데모라 실제 메일은 나가지 않아요.', '<button class="btn sm" data-help="' + route() + '">사용 방법 보기</button>');
    h += kstrip([{ l: '보낸 메일', v: sent.length, u: '건' }, { l: '받은 곳', v: nTo, u: '곳' }, { l: '열람률', v: nTo ? Math.round(nOpen / nTo * 100) : 0, u: '%', c: 'acc' }, { l: '회신', v: nRep, u: '곳', c: 'ok' }, { l: '수신 거부', v: optout, u: '곳', c: 'bad' }], quota(monthUsed(), 500, '이번 달 발송'));
    h += utabs([['all', '전체', cnt.all], ['draft', '작성 중', cnt.draft], ['sent', '발송 완료', cnt.sent]], mailTab, 'mtab');
    if (!shown.length) return h + '<div class="card">' + emptyState('send', mailTab === 'draft' ? '작성 중인 메일이 없어요' : '아직 보낸 메일이 없어요', '받는 사람을 고르면 AI가 근거가 들어간 초안을 써 줘요.', ['<button class="btn primary sm" data-mx="new">+ 새 메일 쓰기</button>']) + '</div>';
    var stp = { draft: '<span class="pill warn">작성 중</span>', sent: '<span class="pill ok">발송 완료</span>' };
    h += '<div class="card"><div class="table-wrap"><table class="stack hov"><thead><tr><th>메일</th><th>받는 곳</th><th>열람</th><th>회신</th><th>상태</th><th>날짜</th><th></th></tr></thead><tbody>'
      + shown.map(function (m) {
        return '<tr class="clickrow" data-mopen="' + m.id + '"><td><div class="t-title trunc" data-tip="' + esc(m.title) + '">' + esc(m.title) + '</div><div class="t-desc"><span class="pill ' + MKIND[m.kind][0] + '" style="font-size:10.5px">' + MKIND[m.kind][1] + '</span> ' + esc(MT[m.tpl].n.split(' (')[0]) + '</div></td>'
          + '<td data-l="받는 곳" class="tnum">' + m.to.length + '곳</td><td data-l="열람" class="tnum">' + (m.st === 'sent' ? m.open + ' <span class="muted">(' + Math.round(m.open / m.to.length * 100) + '%)</span>' : '—') + '</td><td data-l="회신" class="tnum">' + (m.st === 'sent' ? m.reply : '—') + '</td><td data-l="상태">' + stp[m.st] + '</td><td data-l="날짜" class="tnum">' + esc(m.at) + '</td>'
          + '<td><button class="rowmenu" data-rowmenu="mail|' + m.id + '" aria-label="더 보기">' + ic('more') + '</button></td></tr>';
      }).join('') + '</tbody></table></div></div>';
    return h;
  }
  /* 편집기 */
  function newMail(kind, to) {
    var ks = kindsFor(); kind = ks.indexOf(kind) >= 0 ? kind : ks[0];
    mailEd = { id: 'mx' + Date.now(), step: 1, kind: kind, to: {}, tpl: kind === 'prospect' ? 'recruit' : kind === 'buyer' ? 'invite' : 'quote', title: '', ad: adKind(kind), saved: nowStr().slice(6), pv: 0, q: '', excl: true };
    (to || []).forEach(function (id) { mailEd.to[id] = true; });
    applyTpl();
  }
  function applyTpl() { var t = MT[mailEd.tpl]; mailEd.subject = t.subject; mailEd.body = t.body; mailEd.title = mailEd.title || (t.n.split(' (')[0] + ' · ' + md(D.today)); }
  function edTo() { return Object.keys(mailEd.to).filter(function (k) { return mailEd.to[k]; }); }
  function edPool() {
    var pool = MC[mailEd.kind];
    return pool.filter(function (c) {
      var s = cst(c);
      if (mailEd.q && (c.co + c.who + c.email + c.cat).indexOf(mailEd.q) < 0) return false;
      return fpass('mr', 'cat', c.cat) && fpass('mr', 'st', s) && fpass('mr', 'past', c.past);
    });
  }
  function edSaved() { mailEd.saved = nowStr().slice(6); var s = $('#ed-saved'); if (s) { s.textContent = '자동 저장됨 ' + mailEd.saved; s.classList.remove('flash'); void s.offsetWidth; s.classList.add('flash'); } }
  function edValid() { if (mailEd.step === 1) return edTo().length > 0; if (mailEd.step === 2) return !!(mailEd.subject.trim() && mailEd.body.trim()); return true; }
  function edSubject(c) { return (adKind(mailEd.kind) && mailEd.ad ? '(광고) ' : '') + merge(mailEd.subject, c); }
  function viewMailEditor() {
    var E = mailEd, n = edTo().length, steps = ['받는 사람', '메일 작성', '확인·발송'];
    var h = '<div class="ed-head"><div class="row" style="min-width:0;flex:1"><span class="stepb">STEP ' + E.step + '</span><label class="sr" for="ed-title">메일 이름</label><input class="ed-title" id="ed-title" value="' + esc(E.title) + '">' + ic('pencil', ' width="15" height="15" style="color:var(--text-3)"') + '<span class="saved" id="ed-saved">자동 저장됨 ' + E.saved + '</span></div>'
      + '<div class="row"><button class="btn" data-mx="exit">나가기</button>' + (E.step > 1 ? '<button class="btn" data-mx="prev">이전</button>' : '') + (E.step < 3 ? '<button class="btn primary" data-mx="next"' + (edValid() ? '' : ' disabled') + '>다음</button>' : '<button class="btn primary" data-mx="send">' + ic('send') + n + '곳에 보내기</button>') + '</div></div>';
    h += '<ol class="stepper">' + steps.map(function (s, i) { return '<li class="' + (i + 1 < E.step ? 'done' : i + 1 === E.step ? 'on' : '') + '"><i>' + (i + 1 < E.step ? '✓' : i + 1) + '</i>' + s + '</li>'; }).join('') + '</ol>';
    if (E.step === 1) h += edStep1(); else if (E.step === 2) h += edStep2(); else h += edStep3();
    return h;
  }
  function edStep1() {
    var E = mailEd, pool = MC[E.kind], L = edPool(), n = edTo().length, op = kindsFor().length < 2;
    var pg = L, cats = {}; pool.forEach(function (c) { cats[c.cat] = (cats[c.cat] || 0) + 1; });
    var selectable = function (c) { var s = cst(c); return s !== 'optout' && !(E.excl && s === 'replied'); };
    var pgSel = pg.filter(selectable), allOn = pgSel.length && pgSel.every(function (c) { return E.to[c.id]; });
    var h = (op ? '' : '<div class="seg" role="group" aria-label="받는 사람 종류" style="max-width:420px"><button data-mkind="prospect" class="' + (E.kind === 'prospect' ? 'on' : '') + '">개별섭외업체 <span class="muted tnum">' + MC.prospect.length + '</span></button><button data-mkind="partner" class="' + (E.kind === 'partner' ? 'on' : '') + '">협력업체 <span class="muted tnum">' + MC.partner.length + '</span></button></div>');
    h += '<div class="toolbar">' + fchip('mr', 'cat', '분야', Object.keys(cats).map(function (k) { return [k, k, null, cats[k]]; }))
      + fchip('mr', 'st', '상태', Object.keys(MST).map(function (k) { return [k, MST[k][1], MST[k][0] || 'n', pool.filter(function (c) { return cst(c) === k; }).length]; }))
      + fchip('mr', 'past', pastLabel(E.kind), pastOpts(E.kind).map(function (k) { return [k, k]; }))
      + '<label class="search grow-s">' + ic('search', ' width="14" height="14"') + '<span class="sr">회사 검색</span><input id="mr-q" placeholder="회사·담당자·이메일 검색" value="' + esc(E.q) + '"></label>'
      + '<label class="row" style="gap:6px;font-size:12.5px;color:var(--text-2)"><input type="checkbox" data-mexcl="1"' + (E.excl ? ' checked' : '') + '>이미 회신한 곳 빼기</label></div>';
    h += fsum(L.length, pool.length, '곳', 'mr');
    if (!L.length) return h + '<div class="card">' + emptyState('search', '조건에 맞는 곳이 없어요', '필터를 바꾸거나 초기화해 보세요.', ['<button class="btn sm" data-freset="mr">필터 초기화</button>']) + '</div>' + edBar();
    h += '<div class="card"><div class="table-wrap tall freeze"><table class="hov"><thead><tr><th class="cbx"><input type="checkbox" data-mall="1" aria-label="보이는 곳 전체 선택"' + (allOn ? ' checked' : '') + '></th><th>회사</th><th>분야</th><th>담당</th><th>이메일</th><th>' + pastLabel(E.kind) + '</th><th>상태</th></tr></thead><tbody>'
      + pg.map(function (c) {
        var s = cst(c), can = selectable(c), on = !!E.to[c.id];
        return '<tr class="' + (on ? 'sel' : '') + (can ? '' : ' off') + '"><td class="cbx"><input type="checkbox" data-mto="' + c.id + '" aria-label="' + esc(c.co) + ' 선택"' + (on ? ' checked' : '') + (can ? '' : ' disabled') + '></td><td><b>' + esc(c.co) + '</b></td><td>' + esc(c.cat) + '</td><td>' + esc(c.who) + '</td><td class="mono trunc" style="max-width:220px" data-tip="' + esc(c.email) + '">' + esc(c.email) + '</td><td>' + esc(c.past) + '</td><td><span class="pill ' + MST[s][0] + '">' + MST[s][1] + '</span></td></tr>';
      }).join('') + '</tbody></table></div></div>';
    return h + edBar();
  }
  function edBar() { var n = edTo().length; return '<div class="bulkbar' + (n ? ' on' : '') + '"><span><b class="tnum">' + n + '곳</b> 선택 · ' + quota(monthUsed() + n, 500, '이번 달 발송') + '</span><div class="row"><button class="btn sm" data-mx="clear"' + (n ? '' : ' disabled') + '>선택 해제</button><button class="btn sm primary" data-mx="next"' + (n ? '' : ' disabled') + '>다음 · 메일 작성</button></div></div>'; }
  function edStep2() {
    var E = mailEd, to = edTo().map(contactOf), c = to[E.pv % to.length] || to[0];
    var tpls = Object.keys(MT).filter(function (k) { return MT[k].kind === E.kind; });
    var h = '<div class="ed2"><div class="card"><div class="card-b" style="display:flex;flex-direction:column;gap:12px">' + maiBox(to)
      + '<div class="field"><label for="ed-tpl">템플릿</label><select id="ed-tpl" data-mtpl="1">' + tpls.map(function (k) { return '<option value="' + k + '"' + (k === E.tpl ? ' selected' : '') + '>' + esc(MT[k].n) + '</option>'; }).join('') + '</select></div>'
      + '<div class="field"><label for="ed-subj">제목 <span class="req">*</span></label><input id="ed-subj" value="' + esc(E.subject) + '">'
      + (adKind(E.kind) ? '<label class="row hint" style="gap:6px"><input type="checkbox" data-mad="1"' + (E.ad ? ' checked' : '') + '>제목 앞에 (광고) 붙이고 끝에 수신 거부 안내 넣기 <span class="pill warn" style="font-size:10.5px">권장</span></label>' : '') + '</div>'
      + '<div class="field"><label for="ed-body">본문 <span class="req">*</span></label><div class="row" style="gap:6px">' + ['{회사명}', '{담당자}', '{분야}', '{부스위치}', '{전시일정}'].map(function (t) { return '<button class="chip" data-mtag="' + t + '">' + t + '</button>'; }).join('') + '</div><textarea id="ed-body" rows="12">' + esc(E.body) + '</textarea><p class="hint"><span class="tnum" id="ed-len">' + E.body.length + '</span>자 · {중괄호} 자리는 받는 곳마다 바뀌어요</p></div>'
      + '<div><div class="t-desc" style="margin-bottom:6px">초안에 들어간 근거 · 원문 값으로 확인했어요</div><div class="row">' + MT[E.tpl].cites.map(function (s, i) { return cite(s, String(i + 1)); }).join('') + '</div></div>'
      + '<div class="row"><span class="t-desc">첨부</span><span class="chip">' + ic('clip', ' width="12" height="12"') + (E.kind === 'prospect' ? '참가 안내서(데모).pdf' : E.kind === 'buyer' ? '제품 소개서(데모).pdf' : '설치 일정표(데모).xlsx') + '</span><span class="chip">' + ic('map', ' width="12" height="12"') + (E.kind === 'buyer' ? '내 부스 위치 안내(데모).png' : 'Hall C 부스 배치도(데모).png') + '</span></div>'
      + '</div></div><div class="card pv"><div class="card-h"><h2>미리보기</h2><div class="row" style="gap:4px"><button class="icon-btn" style="width:28px;height:28px" data-mpv="-1" aria-label="이전 받는 곳">‹</button><span class="tnum muted" style="font-size:12px" id="pv-n">' + ((E.pv % to.length) + 1) + ' / ' + to.length + '</span><button class="icon-btn" style="width:28px;height:28px" data-mpv="1" aria-label="다음 받는 곳">›</button></div></div><div class="card-b" id="pv">' + pvHtml(c) + '</div></div></div>';
    return h;
  }
  /* 2026-11-19: 메일 초안 AI — 지금 초안(템플릿·직접 쓴 글)을 요청에 맞게 LLM이 다시 쓴다(/api/mail/draft).
     받는 곳의 이름·이메일은 보내지 않고 분야만 보낸다. 서버가 근거 없는 숫자·링크·자리 표시·과장이 든 초안은 버린다. 스위치 AI_MAIL(docs/ROLLBACK.md) */
  var MAI_PRESET = ['더 짧고 읽기 쉽게', '상담 예약 회신을 부르게', '더 정중하게', '영어로'];
  function maiOn() { return !!(SRV.ai && SRV.ai.mail); }
  function maiBox(to) {
    if (!maiOn()) return '';
    var A = mailEd.ai || {}, cats = {}; (to || []).forEach(function (c) { if (c) cats[c.cat] = 1; });
    var h = '<div class="mai"><div class="aip-h">' + aiBadge('AI 초안') + '<b>AI에게 초안 맡기기</b><span class="muted" style="font-size:12px">받는 곳 ' + (to || []).length + '곳 · 분야 ' + Object.keys(cats).length + '개 · 행사 공식 정보를 보고 써요</span></div>'
      + '<div class="row" style="gap:6px;flex-wrap:wrap">' + MAI_PRESET.map(function (p) { return '<button class="chip" data-maip="' + esc(p) + '">' + esc(p) + '</button>'; }).join('') + '</div>'
      + '<div class="mai-ask"><input id="mai-q" maxlength="300" placeholder="요청을 적어 주세요 (예: 협동로봇 시연을 앞세우고 11월 25일 상담을 제안해 주세요)" value="' + esc(A.q || '') + '"><button class="btn primary sm" data-mx="ai"' + (A.busy ? ' disabled' : '') + '>' + ic('spark', ' width="14" height="14"') + (A.busy ? '쓰는 중…' : 'AI 초안 쓰기') + '</button></div>';
    if (A.busy) h += '<div class="aip-wait"><span class="aip-dots"><i></i><i></i><i></i></span>지금 초안을 요청에 맞게 다시 쓰는 중이에요…</div><div class="aip-sk"></div>';
    else if (A.err) h += '<div class="mai-err">' + esc(A.err) + '</div>';
    else if (A.notes) h += '<div class="mai-done"><b>AI가 아래 제목·본문을 다시 썼어요.</b>' + (A.notes.length ? '<ul>' + A.notes.map(function (n) { return '<li>' + esc(n) + '</li>'; }).join('') + '</ul>' : '') + '<div class="row" style="gap:8px"><button class="btn sm" data-mx="aiundo">' + ic('reset', ' width="14" height="14"') + '이전 초안으로 되돌리기</button><span class="t-desc">보내기 전에 내용을 꼭 확인하세요.</span></div></div>';
    return h + '<p class="aip-foot">AI는 지금 초안·요청·행사 공식 정보에 있는 사실만 써요. 근거 없는 숫자·링크·자리 표시·과장이 든 초안은 서버가 버려요. 받는 곳의 이름·이메일은 AI에 보내지 않아요.</p></div>';
  }
  function maiRun() {
    var E = mailEd, q = ($('#mai-q') || {}).value || '', rr = D.roles[S.role] || {}, to = edTo().map(contactOf), cats = {};
    to.forEach(function (c) { if (c) cats[c.cat] = 1; });
    E.ai = { busy: true, q: q.trim() }; soft();
    var mine = E.id;
    srvJson('/api/mail/draft', { event_id: SRV.ev, kind: E.kind, instruction: q.trim(), subject: E.subject, body: E.body, sender: (rr.name || '') + ' · ' + (rr.org || ''), cats: Object.keys(cats) }).then(function (d) {
      if (!mailEd || mailEd.id !== mine) return;
      if (d && d.subject && d.body) { mailEd.ai = { q: q.trim(), notes: d.notes || [], prev: { subject: mailEd.subject, body: mailEd.body } }; mailEd.subject = d.subject; mailEd.body = d.body; edSaved(); toast('AI가 초안을 다시 썼어요. 보내기 전에 확인하세요'); }
      else mailEd.ai = { q: q.trim(), err: (d && d.reason) || 'AI 초안을 받지 못했어요.' };
      soft();
    }).catch(function () { if (mailEd && mailEd.id === mine) { mailEd.ai = { q: q.trim(), err: '서버에 닿지 못했어요.' }; soft(); } });
  }
  function pvHtml(c) {
    var E = mailEd;
    return '<dl class="meta-grid"><dt>받는 사람</dt><dd>' + esc(c.who) + ' · ' + esc(c.co) + '<br><span class="mono muted">' + esc(c.email) + '</span></dd><dt>제목</dt><dd><b>' + esc(edSubject(c)) + '</b></dd></dl><div class="mail-body">' + esc(merge(E.body, c)).replace(/\n/g, '<br>') + (adKind(E.kind) && E.ad ? '<div class="optout">이 메일은 ' + (E.kind === 'buyer' ? '전시 부스 초청' : '전시 참가 제안') + '을 위해 보냈어요. 더 받지 않으려면 회신으로 "수신 거부"라고 보내 주세요.</div>' : '') + '</div>';
  }
  function paintPv() { var to = edTo().map(contactOf), c = to[mailEd.pv % to.length]; var p = $('#pv'); if (p && c) p.innerHTML = pvHtml(c); var n = $('#pv-n'); if (n) n.textContent = ((mailEd.pv % to.length) + 1) + ' / ' + to.length; var l = $('#ed-len'); if (l) l.textContent = mailEd.body.length; var nx = $('[data-mx=next]'); if (nx) nx.disabled = !edValid(); }
  function edStep3() {
    var E = mailEd, to = edTo().map(contactOf), pool = MC[E.kind];
    var excluded = pool.filter(function (c) { var s = cst(c); return s === 'optout' || (E.excl && s === 'replied'); }).length;
    var unknown = (E.subject + E.body).match(/\{[^}]+\}/g) || [], bad = unknown.filter(function (t) { return ['{회사명}', '{담당자}', '{분야}', '{부스위치}', '{전시일정}'].indexOf(t) < 0; });
    var checks = [[true, '받는 곳 ' + to.length + '곳 모두 {회사명}·{담당자}가 채워져요'], [!bad.length, bad.length ? '알 수 없는 자리표시 ' + bad.join(', ') + ' 가 있어요' : '알 수 없는 자리표시가 없어요'], [true, '수신 거부·' + (E.excl ? '이미 회신한 곳 ' : '') + excluded + '곳은 자동으로 뺐어요'], [true, '근거 값 ' + MT[E.tpl].cites.length + '개는 원문과 대조했어요']];
    if (adKind(E.kind)) checks.push([E.ad, E.ad ? '제목에 (광고) 표기와 수신 거부 안내가 들어가요' : '(광고) 표기가 꺼져 있어요. 영리 목적 제안 메일이면 켜 두세요']);
    return '<div class="grid g-2"><div class="card"><div class="card-h"><h2>보내기 전 확인</h2></div><div class="card-b"><dl class="meta-grid"><dt>메일 이름</dt><dd>' + esc(E.title) + '</dd><dt>받는 곳</dt><dd>' + to.length + '곳 · ' + MKIND[E.kind][1] + (E.kind === 'buyer' ? '' : '업체') + '<div class="t-desc">' + esc(to.slice(0, 4).map(function (c) { return c.co; }).join(', ')) + (to.length > 4 ? ' 외 ' + (to.length - 4) + '곳' : '') + '</div></dd><dt>제목</dt><dd>' + esc(edSubject(to[0])) + '</dd><dt>템플릿</dt><dd>' + esc(MT[E.tpl].n) + '</dd></dl>'
      + '<div style="margin-top:14px">' + checks.map(function (x) { return '<div class="check-item"><span class="ck ' + (x[0] ? 'ok' : 'warn') + '">' + (x[0] ? '✓' : '!') + '</span><div style="font-size:13px">' + esc(x[1]) + '</div></div>'; }).join('') + '</div></div></div>'
      + '<div class="card"><div class="card-h"><h2>보내기 전에</h2></div><div class="card-b" style="display:flex;flex-direction:column;gap:12px"><p class="muted" style="font-size:13px;margin:0">받는 곳마다 따로 한 통씩 나가요. 다른 받는 사람의 주소는 보이지 않아요.</p>' + mailtoBtn(to[0]) + '<div class="verdict">' + ic('alert', ' width="16" height="16" style="flex:none;margin-top:2px;color:var(--warn)"') + '<div class="t-desc" style="margin:0">보낸 메일은 되돌릴 수 없어요. 데모라 실제로는 나가지 않고 상태만 바뀌어요.</div></div></div></div></div>';
  }
  function edSaveDraft() {
    var E = mailEd, m = { id: E.id, title: E.title || '제목 없는 메일', kind: E.kind, tpl: E.tpl, to: edTo(), at: nowStr(), st: 'draft', open: 0, reply: 0, owner: mailOwner(), subject: E.subject, body: E.body, ad: E.ad };
    S.mails = (S.mails || []).filter(function (x) { return x.id !== E.id; }); S.mails.unshift(m); save();
  }
  function openDraft(m) {
    mailEd = { id: m.id, step: 1, kind: m.kind, to: {}, tpl: m.tpl, title: m.title, subject: m.subject || MT[m.tpl].subject, body: m.body || MT[m.tpl].body, ad: m.ad !== false && adKind(m.kind), saved: nowStr().slice(6), pv: 0, q: '', excl: true };
    m.to.forEach(function (id) { mailEd.to[id] = true; });
  }
  /* 지메일 연동 1단계(로그인 없이): 내 메일 앱에 초안을 연다. 받는 사람·제목·본문이 채워진 상태. 실제 발송은 사용자가 메일 앱에서 직접 */
  function mailtoBtn(c) {
    if (!c) return '';
    var u = 'mailto:' + encodeURIComponent(c.email) + '?subject=' + encodeURIComponent(edSubject(c)) + '&body=' + encodeURIComponent(merge(mailEd.body, c));
    return '<a class="btn sm" style="align-self:flex-start" href="' + esc(u) + '">' + ic('mail') + '내 메일 앱으로 열기 (' + esc(c.co) + ')</a><p class="hint" style="margin:0">지메일·아웃룩 등 이 기기의 기본 메일 앱에 첫 번째 받는 곳 초안이 열려요. 계정 연결(2단계)은 준비 중이에요.</p>';
  }
  function sendMail() {
    var E = mailEd, to = edTo();
    S.mails = (S.mails || []).filter(function (x) { return x.id !== E.id; });
    S.mails.unshift({ id: E.id, title: E.title || '제목 없는 메일', kind: E.kind, tpl: E.tpl, to: to, at: nowStr(), st: 'sent', open: 0, reply: 0, owner: mailOwner(), subject: E.subject, body: E.body, ad: E.ad });
    to.forEach(function (id) { var c = contactOf(id); if (cst(c) === 'new') S.cst[id] = 'sent'; });
    logPush('콜드메일 발송 · ' + (E.title || '') + ' · ' + to.length + '곳');
    mailEd = null; mailTab = 'sent'; FL.mr = {}; save();
    return to.length;
  }
  function mailDetail(id) {
    var m = mailsAll().filter(function (x) { return x.id === id; })[0]; if (!m) return;
    var rs = m.to.map(function (cid, i) { var c = contactOf(cid); return { c: c, s: m.st !== 'sent' ? 'draft' : i < m.reply ? 'replied' : i < m.open ? 'opened' : 'sent' }; });
    var lbl = { replied: ['ok', '회신'], opened: ['acc', '열람'], sent: ['info', '발송'], draft: ['warn', '작성 중'] };
    var c0 = contactOf(m.to[0]), subj = (adKind(m.kind) && m.ad !== false ? '(광고) ' : '') + merge(m.subject || MT[m.tpl].subject, c0);
    $('#drawer').innerHTML = '<div class="drawer-h"><div><div class="row"><span class="pill ' + MKIND[m.kind][0] + '">' + MKIND[m.kind][1] + '</span><span class="pill ' + lbl[m.st === 'sent' ? 'replied' : m.st][0] + '">' + (m.st === 'sent' ? '발송 완료' : '작성 중') + '</span></div><h2 style="font-size:17px;margin-top:8px">' + esc(m.title) + '</h2><div class="muted" style="font-size:12.5px">' + m.at + ' · ' + m.to.length + '곳</div></div><button class="icon-btn" data-act="close" aria-label="닫기">' + ic('x') + '</button></div>'
      + '<div class="drawer-b">' + (m.st === 'sent' ? kstrip([{ l: '받은 곳', v: m.to.length, u: '곳' }, { l: '열람', v: m.open, u: '곳', c: 'acc' }, { l: '회신', v: m.reply, u: '곳', c: 'ok' }]) : '')
      + '<div><div class="t-desc" style="margin-bottom:6px">받는 곳별 상태</div><div class="rcp">' + rs.map(function (r) { return '<div><span style="min-width:0"><b>' + esc(r.c.co) + '</b> <span class="muted">' + esc(r.c.who) + '</span></span><span class="pill ' + lbl[r.s][0] + '">' + lbl[r.s][1] + '</span></div>'; }).join('') + '</div></div>'
      + '<div><div class="t-desc" style="margin-bottom:6px">보낸 내용 · ' + esc(c0.co) + ' 기준</div><div class="quote"><b>' + esc(subj) + '</b><br><br>' + esc(merge(m.body || MT[m.tpl].body, c0)).replace(/\n/g, '<br>') + '</div><div class="row" style="margin-top:8px">' + MT[m.tpl].cites.map(function (s, i) { return cite(s, String(i + 1)); }).join('') + '</div></div>'
      + (m.reply ? '<div class="verdict"><span class="ck ok">↩</span><div><b>' + esc(contactOf(m.to[0]).co) + ' 회신</b><div class="t-desc">"' + (m.kind === 'prospect' ? '부스 3곳 정도 검토 중입니다. 안내서와 Hall C 잔여 위치를 보내 주세요.' : m.kind === 'buyer' ? '11.26 오후 2시에 부스로 방문하겠습니다. 협동로봇 데모 시연 부탁드립니다.' : '설치기간 2일 모두 인원 배치 가능합니다. 견적서 첨부드립니다.') + '" (데모)</div></div></div>' : '')
      + (m.st === 'draft' ? '<div class="row"><button class="btn primary" data-medit="' + m.id + '">이어서 쓰기</button></div>' : '') + '</div>';
    $('#drawer').hidden = false; $('#scrim').hidden = false;
  }
  function confirmModal(title, desc, okAttr, okLabel, danger) {
    openModal('<div class="modal-h"><div><h2 style="font-size:17px">' + esc(title) + '</h2></div><button class="icon-btn" data-act="mclose" aria-label="닫기">' + ic('x') + '</button></div><div class="modal-b"><p style="margin:0;color:var(--text-2)">' + desc + '</p></div><div class="modal-f"><button class="btn" data-act="mclose">취소</button><button class="btn primary" ' + okAttr + (danger ? ' style="background:var(--bad);border-color:var(--bad)"' : '') + '>' + okLabel + '</button></div>');
  }

  function mailAct(x) {
    if (x === 'new') { newMail(); render(); return; }
    if (!mailEd) return;
    if (x === 'exit') { if (edTo().length) { edSaveDraft(); toast('작성 중으로 저장했어요. 목록에서 이어서 쓸 수 있어요.'); } mailEd = null; FL.mr = {}; render(); return; }
    if (x === 'prev') { mailEd.step--; render(); return; }
    if (x === 'next') { if (!edValid()) return; mailEd.step++; mailEd.pv = 0; edSaved(); render(); return; }
    if (x === 'clear') { mailEd.to = {}; soft(); return; }
    if (x === 'ai') { if (!(mailEd.ai && mailEd.ai.busy)) maiRun(); return; }
    if (x === 'aiundo') { var pv0 = mailEd.ai && mailEd.ai.prev; if (pv0) { mailEd.subject = pv0.subject; mailEd.body = pv0.body; mailEd.ai = { q: mailEd.ai.q }; edSaved(); soft(); toast('AI 이전 초안으로 되돌렸어요'); } return; }
    if (x === 'send') { var n = edTo().length; confirmModal(n + '곳에 메일을 보낼까요?', '받는 곳마다 {회사명}·{담당자}가 채워진 메일이 한 통씩 나가요. 보낸 메일은 되돌릴 수 없어요.<br><span class="muted" style="font-size:12.5px">데모라 실제로는 나가지 않아요.</span>', 'data-mx="sendgo"', n + '곳에 보내기'); return; }
    if (x === 'sendgo') { closeDrawer(); var k = sendMail(); render(); toast(k + '곳에 보냈어요. 데모라 실제 발송은 없어요.'); }
  }
  function refocus(id) { var el = $('#' + id); if (el) { el.focus(); var v = el.value; try { el.setSelectionRange(v.length, v.length); } catch (e) {} } }
  var qT;

  /* ---------- 이벤트 ---------- */
  document.addEventListener('click', function (ev) {
    var t = ev.target.closest('button,a,[data-src],sup.n,[data-booth],[data-poi],[data-mopen],[data-opev],[data-exrow],[data-calday]'); if (!t) return;
    var ds = t.dataset;
    if (t.closest('#pop .menu')) setTimeout(closePop, 0);
    if (ds.help) { ev.preventDefault(); openPop(t, helpPop(ds.help), 'help-pop'); return; }
    if (ds.fchip) { openPop(t, fchipPop(ds.fchip), 'fpop'); return; }
    if (ds.fclear) { var fp = ds.fclear.split('|'); (FL[fp[0]] = FL[fp[0]] || {})[fp[1]] = {}; soft(); return; }
    if (ds.freset) { FL[ds.freset] = {}; if (ds.freset === 'ex') exQ = ''; if (ds.freset === 'mr' && mailEd) mailEd.q = ''; soft(); return; }
    if (ds.rowmenu) { var rm = ds.rowmenu.split('|'); openPop(t, rowMenuPop(rm[0], rm.slice(1).join('|')), 'menu-pop'); return; }
    if (ds.ntab) { notiTab = ds.ntab; refreshPop(notiHtml()); return; }
    if (ds.noti) { S.notiRead[ds.noti] = true; save(); closePop(); paintBell(); if (ds.ngo) go(ds.ngo); return; }
    if (ds.nudgego) { nudgeGo(); return; }
    if (ds.rvtab) { revTab = ds.rvtab; render(); return; }
    if (ds.opev) { opEv = ds.opev; soft(); return; }
    if (ds.opevt) { S.opEvt = ds.opevt; save(); if (ds.opevt !== 'all') D.venueSchedule.forEach(function (r, ri) { r.items.forEach(function (it, ii) { if (it.n === ds.opevt) opEv = ri + '|' + ii; }); }); soft(); return; }
    if (ds.exrow) { if (ev.target.closest('input')) return; exPick = ds.exrow; openModal('<div class="modal-b exd-card">' + exDetailHtml(ds.exrow) + '</div>', 'wide exd-modal'); return; }
    if (ds.ftog) { var ft = ds.ftog.split('|'); FL[ft[0]] = FL[ft[0]] || {}; FL[ft[0]][ft[1]] = FL[ft[0]][ft[1]] || {}; if (ft[2] === '*') FL[ft[0]][ft[1]] = {}; else FL[ft[0]][ft[1]][ft[2]] = !FL[ft[0]][ft[1]][ft[2]]; soft(); return; }
    if (ds.rvview) { revView = ds.rvview; soft(); return; }
    if (ds.diffq != null && ev.target.closest('[data-diffq]')) { diffQ = ds.diffq; soft(); return; }
    if (ds.ibtab) { inboxTab = ds.ibtab; inqSel = null; render(); return; }
    if (ds.mtab) { mailTab = ds.mtab; render(); return; }
    if (ds.maip) { var mq = $('#mai-q'); if (mq) { mq.value = ds.maip; mq.focus(); } return; }
    if (ds.mx) { mailAct(ds.mx); return; }
    if (ds.mkind) { if (mailEd && mailEd.kind !== ds.mkind) { mailEd.kind = ds.mkind; mailEd.to = {}; mailEd.tpl = ds.mkind === 'prospect' ? 'recruit' : 'quote'; mailEd.ad = ds.mkind === 'prospect'; mailEd.title = ''; applyTpl(); FL.mr = {}; soft(); } return; }
    if (ds.mtag) { var ta = $('#ed-body'), a0 = ta.selectionStart || ta.value.length; ta.value = ta.value.slice(0, a0) + ds.mtag + ta.value.slice(ta.selectionEnd || a0); mailEd.body = ta.value; ta.focus(); ta.setSelectionRange(a0 + ds.mtag.length, a0 + ds.mtag.length); paintPv(); edSaved(); return; }
    if (ds.mpv) { var nn = edTo().length; mailEd.pv = (mailEd.pv + +ds.mpv + nn) % nn; paintPv(); return; }
    if (ds.mopen) { var mo = mailsAll().filter(function (x) { return x.id === ds.mopen; })[0]; if (mo && mo.st === 'draft') { openDraft(mo); render(); } else mailDetail(ds.mopen); return; }
    if (ds.medit) { var me2 = mailsAll().filter(function (x) { return x.id === ds.medit; })[0]; closeDrawer(); openDraft(me2); render(); return; }
    if (ds.mdel) { confirmModal('메일을 삭제할까요?', '목록에서 사라져요. 이미 보낸 메일은 받는 곳에 그대로 남아 있어요.', 'data-mdelgo="' + ds.mdel + '"', '삭제', true); return; }
    if (ds.mdelgo) { S.mailDel[ds.mdelgo] = true; save(); closeDrawer(); soft(); toast('삭제했어요.'); return; }
    if (ds.exmap) { var ee = D.exhibitorsList.filter(function (x) { return x.co === ds.exmap; })[0], bid = ee.booth.split('~')[0]; MS.sel = bid; MS.dest = 'booth:' + bid; go('org-map'); return; }
    if (ds.src) { ev.preventDefault(); openSrc(JSON.parse(ds.src)); return; }
    if (ds.ci) { var p = ds.ci.split(':'), ch = activeChat(); if (ch && ch.msgs[p[0]] && ch.msgs[p[0]].res.cites[p[1]]) openSrc(ch.msgs[p[0]].res.cites[p[1]]); return; }
    if (ds.mode) { closePop(); S.mode = ds.mode; hallSel = null; save(); location.hash = ds.mode === 'pre' ? 'apply' : 'home'; render(); return; }
    if (ds.flow) { homeFlow = +ds.flow; render(); return; }
    if (ds.go) { ev.preventDefault(); go(ds.go); return; }
    if (ds.q) { ev.preventDefault(); var r = route(); if (r !== 'assistant' && !NAV_FOLLOW[ds.q]) { if (!miniOpen) { miniOpen = true; S.active = null; renderFab(r); } ask(ds.q, { fresh: !EMB.on }); } else ask(ds.q); return; }   /* 2026-11-16 Q7: 화면 안의 질문은 그 화면의 작은 창에서 */
    if (ds.send) { var ta = $('#' + ds.send), v = ta.value; ta.value = ''; if (!v.trim()) return; if (ds.send === 'home-q') { S.active = null; go('assistant'); setTimeout(function () { ask(v, { fresh: true }); }, 30); } else ask(v); return; }
    if (ds.steps) { var el = $('#st-' + ds.steps, t.parentNode.parentNode) || t.nextElementSibling; var open = t.getAttribute('aria-expanded') === 'true'; t.setAttribute('aria-expanded', String(!open)); t.nextElementSibling.hidden = open; return; }
    if (ds.conv) { S.active = ds.conv; save(); paintThreads(); return; }
    if (ds.sday !== undefined) { schedDay = ds.sday || null; if (ds.sf) schedFilter = ds.sf; render(); return; }
    if (ds.sf) { schedFilter = ds.sf; render(); return; }
    if (ds.sv) { schedView = ds.sv; render(); return; }
    if (ds.osv) { var sg0 = $('.org-v'), y0 = sg0 ? sg0.getBoundingClientRect().top : 0; orgCalView = ds.osv; soft(); var sg = $('.org-v'); if (sg0 && sg) window.scrollBy(0, sg.getBoundingClientRect().top - y0); return; }   /* 전환 버튼이 누르기 전 자리에 그대로 */
    if (ds.scat) { schedCat = ds.scat; render(); return; }
    if (ds.calday) { if (S.role !== 'exhibitor') return; schedDay = ds.calday; schedView = 'tasks'; schedCat = 'all'; schedFilter = 'all'; go('schedule'); window.scrollTo(0, 0); return; }
    if (ds.ntf) { ntFrom = ds.ntf; render(); return; }
    if (ds.ntun) { ntUnread = !ntUnread; render(); return; }
    if (ds.ntall) { allNotices().forEach(function (n) { S.notiRead[n.id] = true; }); save(); paintBell(); render(); return; }
    if (ds.ntread) { S.notiRead[ds.ntread] = !S.notiRead[ds.ntread]; save(); paintBell(); render(); return; }
    if (ds.nttask) { var nn = allNotices().filter(function (x) { return x.id === ds.nttask; })[0]; if (nn) { var tk = { id: ntTaskId(nn), title: nn.title, due: nn.due || D.today, owner: D.user.name, cat: '공지에서 온 일', desc: nn.from + ' 공지 ' + (nn.date || '') }; S.ntTasks = S.ntTasks || {}; S.ntTasks[tk.id] = tk; ntMerge(); S.notiRead[nn.id] = true; save(); paintBell(); render(); toast('세부 일정표 체크리스트에 넣었어요'); } return; }
    if (ds.ntdel) { S.notes = (S.notes || []).filter(function (x) { return x.id !== ds.ntdel; }); save(); render(); return; }
    if (ds.subf) { subFilter = ds.subf; render(); return; }
    if (ds.lf) { libFilter = ds.lf; render(); return; }
    if (ds.chk) { checkSel = ds.chk; render(); return; }
    if (ds.precheck) { checkSel = ds.precheck; subTab = 'pre'; go('submissions'); return; }
    if (ds.subtab) { subTab = ds.subtab; render(); return; }
    if (ds.substep) { var n2 = +ds.substep; subTab = n2 === 3 ? 'pre' : 'list'; if (n2 === 1) { if (EMB.on) S.subFold = false; else if (judgeSt().done) judgeSt().open = true; save(); } if (n2 === 2) { if (EMB.on) { if (SUB_KEYS.every(function (k) { var v = subCond()[k]; return v === true || v === false; })) S.subFold = true; } else if (judgeSt().done) judgeSt().open = false; save(); } render(); return; }
    if (ds.sbooth) { subCond().booth = ds.sbooth; save(); soft(); subJudge(); return; }
    if (ds.sc) { subCond()[ds.sc] = ds.v === '1'; save(); soft(); subJudge(); return; }
    if (ds.pcgo) { subTab = 'pre'; SUB.sel = ds.pcgo; render(); window.scrollTo(0, 0); return; }
    if (ds.pctype) { SUB.sel = ds.pctype; soft(); return; }
    if (ds.calf) { CAL_SHOW[ds.calf] = !CAL_SHOW[ds.calf]; if (!CAL_SHOW.co && !CAL_SHOW.off) CAL_SHOW[ds.calf === 'co' ? 'off' : 'co'] = true; soft(); return; }
    if (ds.calnav) { var cy = calYM(), cd = new Date(cy[0], cy[1] + (+ds.calnav), 1); CAL_YM = [cd.getFullYear(), cd.getMonth()]; soft(); return; }
    if (ds.schev) { var sx = (SRV.sched || []).filter(function (x) { return x.id === ds.schev; })[0]; if (sx) openModal('<div class="modal-h"><h2>' + esc(sx.title) + ' · 공식 문서 원문</h2><button type="button" class="icon-btn" data-act="mclose" aria-label="닫기">' + ic('x', ' width="16" height="16"') + '</button></div><div class="modal-b"><div class="pc-ev"><b>' + esc(sx.source.title) + '</b><q>' + esc(sx.source.quote) + '</q></div>' + (sx.conflict ? '<p class="pc-note">문서마다 달라요 · ' + esc(sx.conflict.topic) + ': ' + sx.conflict.values.map(esc).join(' / ') + '</p>' : '') + '</div>', 'wide'); return; }
    if (ds.pcshare) { var pr = SUB.res[ds.pcshare]; if (pr && pr.log_id) srvJson('/api/precheck/share', { log_id: pr.log_id, company: (D.company || {}).name || '참가사', booth: ex().booth }).then(function (x) { if (x && x.ok) { pr.shared = true; toast('주최사 화면의 ‘서류 1차 검토 › 제출 전 점검 현황’에 보여요.'); soft(); } }).catch(function () {}); return; }
    if (ds.rvmode) { revMode = ds.rvmode; if (revMode === 'pc') pcStatsLoad(); soft(); return; }
    if (ds.act === 'pcstats') { pcStatsLoad(); return; }
    if (ds.pcai) { var rr0 = SUB.res[ds.pcai]; if (rr0 && rr0.log_id) subAi(ds.pcai, rr0.log_id); return; }
    if (ds.pccopy) { var cp = ds.pccopy.split(':'), A = SUB.ai[cp[1]], AI = A && A.d && A.d.ai, ctext = !AI ? '' : cp[0] === 'inq' ? AI.inquiry : ((AI.fixes || {})[cp[2]] || {}).draft;
      if (ctext) (navigator.clipboard && navigator.clipboard.writeText ? navigator.clipboard.writeText(ctext) : Promise.reject()).then(function () { toast(cp[0] === 'inq' ? '문의 초안을 복사했어요. 보내기 전에 내용을 확인하세요' : '예시 값을 복사했어요: ' + ctext); }, function () { toast('복사가 막혀 있어요. 브라우저 권한을 확인해 주세요'); });
      return; }
    if (ds.pcsample) { var sm = SUB_SAMPLES.filter(function (x) { return x.f === ds.pcsample; })[0]; fetch('samples/' + sm.f).then(function (r) { return r.blob(); }).then(function (b) { subB64(b, function (b64) { subRun(sm.t, sm.dl, b64); }); }).catch(function () { SUB.res[sm.t] = { error: '예시 파일을 불러오지 못했어요.', filename: sm.dl }; soft(); }); return; }
    if (ds.subev) { var si = ((SUB.judge || {}).items || []).filter(function (x) { return x.id === ds.subev; })[0]; if (si) openModal('<div class="modal-h"><h2>' + esc(si.name) + ' · 공식 문서 근거</h2><button type="button" class="icon-btn" data-act="mclose" aria-label="닫기">' + ic('x', ' width="16" height="16"') + '</button></div><div class="modal-b">' + (si.evidence || []).map(function (e) { return '<div class="pc-ev"><b>' + esc(e.title) + '</b><q>' + esc(e.quote) + '</q></div>'; }).join('') + ((si.deadline || {}).note ? '<p class="pc-note">마감 메모 · ' + esc(si.deadline.note) + '</p>' : '') + '</div>', 'wide'); return; }
    if (ds.jd) { var J = judgeSt(); J.ans[ds.jd] = ds.v === '1'; save(); soft(); return; }
    if (ds.cond) { S.cond[ds.cond] = ds.v === '1'; save(); render(); return; }
    if (ds.hall) { hallSel = ds.hall; MS.sel = MS.dest = MS.from = null; MS.pick = 'to'; MS.q = ''; soft(); return; }
    if (ds.lrole) { loginRole = ds.lrole; render(); return; }
    if (ds.lmode) { S.mode = ds.lmode; save(); render(); return; }
    if (ds.mm) { MS.mode = ds.mm; soft(); return; }
    if (ds.mf) { MS.filter = ds.mf; soft(); return; }
    if (ds.rot) { MS.angle += +ds.rot; if (mapRedraw) mapRedraw(); return; }
    if (ds.zm) { MS.zoom = Math.max(.6, Math.min(2.5, MS.zoom * +ds.zm)); if (mapRedraw) mapRedraw(); return; }
    if (ds.dest) { MS.dest = ds.dest; soft(); return; }
    if (ds.mclear) { MS.dest = MS.from = null; MS.pick = 'to'; soft(); return; }
    if (ds.mpick) { MS.pick = ds.mpick; soft(); return; }
    if (ds.mswap) { var fr = MS.from; if (!MS.dest && !fr) return; MS.from = MS.dest; MS.dest = fr; soft(); return; }
    if (ds.mset) { mapSet(ds.mset); soft(); return; }
    if (ds.mfrom) { MS.from = ds.mfrom; MS.pick = 'to'; if (MS.dest === ds.mfrom) MS.dest = null; soft(); return; }
    if (ds.booth) { MS.sel = ds.booth; mapSet('booth:' + ds.booth); soft(); return; }
    if (ds.poi) { mapSet(ds.poi); soft(); return; }
    if (ds.cad) { openCad(ds.cad); return; }
    if (ds.assign) { assignModal(ds.assign); return; }
    if (ds.asgo) { var co = $('#as-co').value; S.assign[ds.asgo] = co; logPush('부스 배정 · ' + ds.asgo + ' → ' + co); save(); closeDrawer(); soft(); toast(ds.asgo + ' 부스를 ' + co + '에 배정했어요.'); return; }
    if (ds.unassign) { delete S.assign[ds.unassign]; logPush('배정 취소 · ' + ds.unassign); save(); soft(); return; }
    if (ds.rqok) { decide(ds.rqok, true); soft(); toast(S.role === 'organizer' ? '운영사 승인함으로 넘겼어요.' : '승인했어요. 참가사·주최사 화면에 바로 반영돼요.'); return; }
    if (ds.rqno) { rejectModal(ds.rqno); return; }
    if (ds.rjgo) { decide(ds.rjgo, false, $('#rj-text').value.trim() || '보완이 필요합니다.'); closeDrawer(); soft(); toast('반려 사유와 근거를 보냈어요.'); return; }
    if (ds.optab) { opTab = ds.optab; opSel = {}; render(); return; }
    if (ds.opdiff) { opDiffTab = ds.opdiff; diffQ = ''; render(); return; }
    if (ds.rqrule) { reqRule(ds.rqrule); return; }
    if (ds.inq) { inqSel = ds.inq; soft(); return; }
    if (ds.inqok) { var iv = $('#inq-reply').value.trim(); if (!iv) { $('#inq-reply').focus(); return; } var io = S.inq[ds.inqok] = S.inq[ds.inqok] || {}; io.st = 'new'; io.msgs = (io.msgs || []).concat([{ r: 'org', t: iv, at: nowStr() }]); io.reply = iv; logPush('문의 답변 · ' + (allInq().filter(function (q) { return q.id === ds.inqok; })[0] || {}).co); save(); soft(); toast('참가사에게 답변을 보냈어요. 대화가 끝나면 ‘대화 완료’를 눌러 주세요.'); return; }
    if (ds.inqclose) { var ic0 = S.inq[ds.inqclose] = S.inq[ds.inqclose] || {}; ic0.st = 'answered'; logPush('문의 대화 완료 · ' + (allInq().filter(function (q) { return q.id === ds.inqclose; })[0] || {}).co); save(); inqSel = null; soft(); toast('완료된 대화로 옮겼어요.'); return; }
    if (ds.inqreopen) { var ir = S.inq[ds.inqreopen] = S.inq[ds.inqreopen] || {}; ir.st = 'new'; save(); inboxTab = 'new'; inqSel = ds.inqreopen; soft(); toast('대화를 다시 열었어요.'); return; }
    if (ds.inqesc) { S.inq[ds.inqesc] = Object.assign(S.inq[ds.inqesc] || {}, { st: 'escalated' }); inqSel = null; logPush('문의 이관 → 운영사 · ' + (allInq().filter(function (q) { return q.id === ds.inqesc; })[0] || {}).co); save(); soft(); toast('운영사 현장 이슈로 넘겼어요.'); return; }
    if (ds.inqdone) { S.inq[ds.inqdone] = { st: 'answered' }; logPush('이관 문의 답변 완료'); save(); soft(); return; }
    if (ds.issdone) { S.iss[ds.issdone] = Object.assign({}, S.iss[ds.issdone], { st: 'done' }); logPush('이슈 완료 · ' + D.issues.filter(function (i) { return i.id === ds.issdone; })[0].title); save(); soft(); return; }
    if (ds.nudge) { logPush('독려 알림 · ' + ds.nudge); save(); toast(ds.nudge + '에 서류 제출 독려 알림을 보냈어요. (데모)'); return; }
    if (ds.hallgo) { hallSel = ds.hallgo || hallSel; closeDrawer(); }
    if (ds.dw) { dwSel[hallSel] = ds.dw; render(); return; }
    if (ds.doc) { openDoc(ds.doc); return; }
    if (ds.bt) { if (ds.bt === 'scan') { toast('데모: 카메라 대신 명함 사진 업로드로 연결될 예정이에요.'); return; } var tb0 = $('.ph-tabs'), y0 = tb0 ? tb0.getBoundingClientRect().top : 0; boothTab = ds.bt; soft(); boothTop(y0); return; }   /* 2026-11-23: 하단 탭을 누르면 화면이 맨 위로 올라가던 것 → 스크롤 위치 유지 */
    if (ds.upload) {
      /* 2026-11-21: '업로드'·'재제출'이 파일을 고르지 않고 상태만 바꾸던 것을 → 실제로 파일을 골라야 제출되게(파일 이름이 주최사·운영사 화면에 보임). 파일 내용은 서버에 보관하지 않는다 */
      var upId = ds.upload, fin = document.createElement('input');
      fin.type = 'file'; fin.accept = '.pdf,.docx,.hwp,.hwpx,.jpg,.jpeg,.png,.txt,.xlsx'; fin.style.display = 'none';
      fin.addEventListener('change', function () { var f = fin.files && fin.files[0]; fin.remove(); if (f) doUpload(upId, f.name); });
      document.body.appendChild(fin); fin.click(); return;
    }
    if (ds.srvup) {
      /* 2026-11-28(G1): 서버판 체크리스트에서 처음 내는 서류 — 파일을 골라야 제출되고, 주최사 1차 검토로 들어간다(파일 내용은 보관하지 않고 이름만) */
      var it = ((SUB.judge && SUB.judge.items) || []).filter(function (x) { return x.id === ds.srvup; })[0], fi = document.createElement('input');
      if (!it) return;
      fi.type = 'file'; fi.accept = '.pdf,.docx,.hwp,.hwpx,.jpg,.jpeg,.png,.txt,.xlsx'; fi.style.display = 'none';
      fi.addEventListener('change', function () {
        var f = fi.files && fi.files[0]; fi.remove(); if (!f) return;
        var nid = 'srv-' + it.id, ev0 = (it.evidence || [])[0];
        S.extraReq = (S.extraReq || []).filter(function (x) { return x.id !== nid; });
        S.extraReq.push({ id: nid, from: 'ex', co: SUB_ME.co, booth: SUB_ME.booth, type: it.name.split(/[ (·]/)[0], title: it.name, file: f.name, at: md(D.today), due: subDueDate(it.deadline), stage: 'org', src: { label: ev0 && ev0.title ? ev0.title : '소싱인마켓 2026 공식 문서' } });
        S.req[nid] = { stage: 'org' }; logPush('제출 · ' + SUB_ME.co + ' · ' + it.name); save(); soft();
        toast(f.name + ' 파일을 제출했어요. 주최사 1차 검토 → 운영사 승인 순서로 진행돼요.');
      });
      document.body.appendChild(fi); fi.click(); return;
    }
    if (ds.uploadgo) {
      var sid = ds.uploadgo, upName = ds.fname, sb = D.submissions.filter(function (x) { return x.id === sid; })[0], has = reqAll().filter(function (x) { return x.id === sid; }).length;
      if (has) S.extraReq.forEach(function (x) { if (x.id === sid) { x.file = upName; x.at = md(D.today); } });
      if (!has && sb) S.extraReq.push({ id: sid, from: 'ex', co: '㈜한빛로보틱스', booth: 'C-228', type: sb.title.split(/[ (]/)[0], title: sb.title, file: upName || sb.file || (sb.title + '.pdf'), at: md(D.today), due: sb.due, stage: 'org', src: sb.src });
      S.req[sid] = { stage: 'org', file: upName || undefined, at: md(D.today) }; S.sub[sid] = 'submitted'; logPush('제출 · ' + ((sb && sb.title) || sid)); save(); soft();   /* 2026-11-28: 다시 낸 파일 이름·날짜를 상태에 남겨 주최사·운영사 카드에도 새 파일이 보이게 */ toast((upName ? upName + ' 파일을 ' : '') + '제출했어요. 주최사 1차 검토 → 운영사 승인 순서로 진행돼요.'); return;
    }
    if (ds.copy) { var txt = ds.copy; try { navigator.clipboard.writeText(txt).then(function () { toast('복사했어요: ' + txt); }, function () { toast('번호를 길게 눌러 복사하세요: ' + txt); }); } catch (e) { toast('번호를 길게 눌러 복사하세요: ' + txt); } return; }
    var a = ds.act;
    if (!a) return;
    if (a === 'close') closeDrawer();
    else if (a === 'mini') { miniOpen = !miniOpen; renderFab(route()); }   /* 2026-11-16 Q7: 서버가 있어도 작은 창으로 연다(서버 챗봇을 작은 창에 끼움) */
    else if (a === 'sidetg') { S.sideMini = !S.sideMini; save(); $('.app').classList.toggle('side-mini', S.sideMini); t.setAttribute('aria-label', S.sideMini ? '사이드바 펴기' : '사이드바 접기'); t.title = t.getAttribute('aria-label'); }
    else if (a === 'nudge-x') { S.nudgeOff[route()] = true; save(); renderFab(route()); }
    else if (a === 'noti') openPop(t, notiHtml(), 'noti-pop');
    else if (a === 'ntbar') { var nb = document.querySelector('.topbar [data-act="noti"]'); if (nb) openPop(nb, notiHtml(), 'noti-pop'); }
    else if (a === 'notiall') { notis().forEach(function (n) { S.notiRead[n.id] = true; }); save(); refreshPop(notiHtml()); paintBell(); }
    else if (a === 'notiset') toast('데모: 알림 설정은 연결 전이에요.');
    else if (a === 'popclose') closePop();
    else if (a === 'judgedone') { var J2 = judgeSt(); J2.done = true; J2.open = false; D.conditions.forEach(function (c) { S.cond[c.id] = J2.ans[c.id] === true; }); save(); render(); toast('필수 판정을 마쳤어요. 체크리스트에 필요한 서류가 떴어요.'); }
    else if (a === 'subfold') { S.subFold = true; save(); render(); toast('조건 판정을 마쳤어요. 필요한 서류를 확인하세요.'); }
    else if (a === 'subfoldoff') { S.subFold = false; save(); soft(); }
    else if (a === 'judgeopen') { judgeSt().open = true; save(); soft(); }
    else if (a === 'judgefold') { judgeSt().open = false; save(); soft(); }
    else if (a === 'todopop') openPop(t, todoPopHtml(), 'todo-pop');
    else if (a === 'reqpop') openPop(t, reqPopHtml(), 'todo-pop');
    else if (a === 'acctpop') openPop(t, acctPopHtml(), 'acct-pop');
    else if (a === 'relaylist') openModal(relayListHtml(), 'wide');
    else if (a === 'selnone') { opSel = {}; soft(); }
    else if (a === 'exnudge') { var cs2 = Object.keys(exSel).filter(function (k) { return exSel[k]; }); logPush('선택 독려 · ' + cs2.join(', ')); exSel = {}; save(); soft(); toast(cs2.length + '곳에 서류 제출 독려 알림을 보냈어요. (데모)'); }
    else if (a === 'newchat') { S.active = null; save(); paintThreads(); }
    else if (a === 'menu') { $('#side').classList.toggle('open'); }
    else if (a === 'ics') { var bl = new Blob([icsFile()], { type: 'text/calendar;charset=utf-8' }), u = URL.createObjectURL(bl), dl = document.createElement('a'); dl.href = u; dl.download = 'expo-desk-' + ex().id + '-schedule.ics'; document.body.appendChild(dl); dl.click(); setTimeout(function () { dl.parentNode.removeChild(dl); URL.revokeObjectURL(u); }, 2000); toast('남은 할 일 ' + openTasks().length + '건을 캘린더 파일로 받았어요'); }
    else if (a === 'mdcopy') { var txt = tasksMd(); (navigator.clipboard && navigator.clipboard.writeText ? navigator.clipboard.writeText(txt) : Promise.reject()).then(function () { toast('체크리스트를 복사했어요. 노션에 붙여넣으면 할 일 목록이 돼요'); }, function () { toast('복사가 막혀 있어요. 브라우저 권한을 확인해 주세요'); }); }
    else if (a === 'theme') { S.theme = S.theme === 'dark' ? 'light' : 'dark'; save(); applyTheme(); if (mapRedraw) mapRedraw(); if (EMB.frame) embPost({ type: 'expo-desk-theme', theme: S.theme === 'dark' ? 'dark' : 'light' }); miniPost({ type: 'expo-desk-theme', theme: S.theme === 'dark' ? 'dark' : 'light' }); }   /* [SERVER] 끼워 넣은 화면도 같은 테마로 */
    else if (a === 'logout') { S.role = null; save(); history.replaceState(null, '', location.pathname); render(); }
    else if (a === 'mclose') closeDrawer();
    else if (a === 'inquiry') inquiryModal();
    else if (a === 'iqsend') { var v = $('#iq-text').value.trim(); if (!v) { $('#iq-text').focus(); return; } S.sent.push({ id: 's' + Date.now(), co: '㈜한빛로보틱스', who: '김서윤', at: nowStr(), q: v, ask: v, st: 'new' }); logPush('문의 등록 · ㈜한빛로보틱스'); save(); closeDrawer(); toast('주최사 문의함에 보냈어요. 주최사로 로그인하면 확인할 수 있어요.'); }
    else if (a === 'relay') relayModal();
    else if (a === 'rlsend') { var ty = $('#rl-type').value, ti = $('#rl-title').value.trim() || ty; S.extraReq.push({ id: 'x' + Date.now(), from: 'org', co: '소싱인마켓 사무국', booth: '전체', type: ty, title: ti, file: '(데모 첨부)', at: md(D.today), due: '2026-11-23', stage: 'op', src: { label: '이용안내서 p.26' } }); logPush('운영사 신청 · ' + ti); save(); closeDrawer(); soft(); toast('운영사 통합 승인함에 올렸어요.'); }
    else if (a === 'batchok') { var ids = Object.keys(opSel).filter(function (k) { return opSel[k]; }); ids.forEach(function (id) { decide(id, true); }); opSel = {}; soft(); toast(ids.length + '건을 승인했어요.'); }
    else if (a === 'nudgeall') { var late = D.exhibitorsList.filter(function (e) { return e.late; }).map(function (e) { return e.co; }); logPush('일괄 독려 · ' + late.join(', ')); save(); toast(late.join(', ') + '에 독려 알림을 보냈어요. (데모)'); }
    else if (t.id === 'reset' || a === 'reset') {}
    else toast({ attach: '데모: 파일 첨부는 알림으로만 보여줘요.', forms: '데모: 양식 일괄 다운로드는 연결 전이에요.', view: '데모: 원본 파일 열기는 연결 전이에요.', reupload: '데모: 점검할 파일은 고정 예시를 써요.', report: '데모: 점검 요약 공유는 다음 단계에서 연결해요.', invite: '데모: 담당자 초대는 연결 전이에요.', pdf: '데모: 원문 PDF 열기는 연결 전이에요.', scan: '데모: 명함 스캔은 사진 업로드로 연결될 예정이에요.', req: '데모: 현장 요청을 접수한 것처럼 보여줘요.' }[a] || '데모 동작이에요.');
  });
  document.addEventListener('click', function (ev) {
    if (ev.target.closest('#reset')) { var keepR = S.role, keepT = S.theme; S = fresh(); S.role = keepR; S.theme = keepT; save(); hallSel = null; miniOpen = false; MS.sel = MS.dest = MS.from = null; MS.pick = 'to'; location.hash = keepR === 'organizer' ? 'org-home' : keepR === 'operator' ? 'op-home' : 'home'; render(); toast('데모 데이터를 처음 상태로 돌렸어요.'); }
    if (ev.target.closest('#apply-submit') && !ev.target.closest('#apply-submit').disabled) toast('데모: 신청서를 제출한 것으로 표시했어요. 실제 제출은 주최사 시스템에서 해요.');
    if (ev.target.closest('#drawing')) $('#drawing').classList.toggle('zoom');
    if (ev.target.id === 'scrim') closeDrawer();
    var pp = $('#pop'); if (pp && !pp.hidden) { if (popJust) popJust = false; else if (document.contains(ev.target) && !ev.target.closest('#pop')) closePop(); }
  });
  document.addEventListener('change', function (ev) {
    if (ev.target.id === 'pc-file') { var pf = ev.target.files && ev.target.files[0]; if (pf) { if (pf.size > 5 * 1024 * 1024) { SUB.res[SUB.sel] = { error: '파일이 너무 커요(5MB까지).', filename: pf.name }; soft(); } else subB64(pf, function (b64) { subRun(SUB.sel, pf.name, b64); }); } return; }
    var t = ev.target;
    if (t.dataset.task) { S.done[t.dataset.task] = t.checked; save(); render(); }
    if (t.id === 'rv-due') { revDue = t.value; soft(); }
    if (t.id === 'rv-co') { revCo = t.value; soft(); }
    if (t.dataset.pre) { S.pre[t.dataset.pre] = t.checked; save(); render(); }
    if (t.dataset.rqsel) { opSel[t.dataset.rqsel] = t.checked; soft(); }
    if (t.dataset.selall) { document.querySelectorAll('[data-rqsel]').forEach(function (c) { opSel[c.dataset.rqsel] = t.checked; }); soft(); }
    if (t.dataset.fopt) { var fa = t.dataset.fopt.split('|'), fk = fa[0] + '|' + fa[1]; FL[fa[0]] = FL[fa[0]] || {}; FL[fa[0]][fa[1]] = FL[fa[0]][fa[1]] || {}; FL[fa[0]][fa[1]][fa.slice(2).join('|')] = t.checked; soft(); var na = $('[data-fchip="' + fk + '"]'); if (na) { openPop(na, fchipPop(fk), 'fpop'); popJust = false; } }
    if (t.dataset.exsel) { exSel[t.dataset.exsel] = t.checked; soft(); }
    if (t.dataset.exall) { document.querySelectorAll('[data-exsel]').forEach(function (c) { if (!c.disabled) exSel[c.dataset.exsel] = t.checked; }); soft(); }
    if (t.dataset.mto) { mailEd.to[t.dataset.mto] = t.checked; soft(); }
    if (t.dataset.mall) { document.querySelectorAll('[data-mto]:not(:disabled)').forEach(function (c) { mailEd.to[c.dataset.mto] = t.checked; }); soft(); }
    if (t.dataset.mexcl) { mailEd.excl = t.checked; if (t.checked) edTo().forEach(function (id) { if (cst(contactOf(id)) === 'replied') delete mailEd.to[id]; }); soft(); }
    if (t.dataset.mtpl) { mailEd.tpl = t.value; mailEd.title = ''; applyTpl(); edSaved(); soft(); }
    if (t.dataset.mad) { mailEd.ad = t.checked; paintPv(); edSaved(); }
    if (t.dataset.issteam) { var iid = t.dataset.issteam; S.iss[iid] = { st: t.value ? 'assigned' : 'new', team: t.value }; if (t.value) logPush('이슈 배정 · ' + D.issues.filter(function (i) { return i.id === iid; })[0].title + ' → ' + t.value); save(); soft(); }
  });
  document.addEventListener('submit', function (ev) {
    var f = ev.target; ev.preventDefault();
    if (f.hasAttribute('data-ntform')) {
      var fd = new FormData(f), tt = String(fd.get('title') || '').trim().slice(0, 80);
      if (!tt) { toast('제목을 적어 주세요'); return; }
      var now = D.today + new Date(Date.now() + 9 * 3600000).toISOString().slice(10);   /* 날짜는 시연 기준일, 시각만 지금 */
      S.notes = (S.notes || []).concat([{ id: 'nn' + Date.now().toString(36), from: '주최사', title: tt, body: String(fd.get('body') || '').trim().slice(0, 600), imp: !!fd.get('imp'), due: String(fd.get('due') || '') || null, at: now.slice(0, 16), date: now.slice(5, 7) + '.' + now.slice(8, 10), isNew: true }]).slice(-30);
      save(); render(); toast('공지를 보냈어요 · 참가사 공지사항에 떠요'); return;
    }
    if (f.hasAttribute('data-aiask')) { var aq = $('#ai-ask-q').value.trim(); if (aq) { $('#ai-ask-q').value = ''; ask(aq); } return; }
    if (f.id === 'login-form') { S.role = loginRole; save(); var home = loginRole === 'organizer' ? 'org-home' : loginRole === 'operator' ? 'op-home' : (isPre() ? 'apply' : 'home'); if (location.hash === '#' + home) render(); else location.hash = home; render(); return; }
    if (f.id === 'booth-find') {
      var v = $('#booth-q').value.trim().toUpperCase().replace(/\s/g, ''), key = (f.closest('[data-hallkey]') || {}).dataset ? f.closest('[data-hallkey]').dataset.hallkey : 'c';
      if (/^\d+$/.test(v)) v = key.toUpperCase() + '-' + v;
      MS.q = v; var b = hmModel(key).booths.filter(function (x) { return x.id === v; })[0];
      if (b) { MS.sel = b.id; mapSet('booth:' + b.id); soft(); } else toast(v + ' 부스를 찾지 못했어요. 예) ' + key.toUpperCase() + '-112');
    }
  });
  document.addEventListener('keydown', function (ev) {
    if (ev.key === 'Escape') { if ($('#pop') && !$('#pop').hidden) closePop(); else closeDrawer(); }
    /* 2026-11-29: 한글 입력 중(조합 중) 엔터를 무시한다 — 안 그러면 보낸 뒤 마지막 글자('안내'의 '내')가 한 번 더 질문으로 나간다 */
    if (ev.key === 'Enter' && !(ev.isComposing || ev.keyCode === 229) && !ev.shiftKey && ev.target.tagName === 'TEXTAREA') { ev.preventDefault(); var b = ev.target.closest('.composer').querySelector('[data-send]'); if (b) b.click(); }
  });
  document.addEventListener('input', function (ev) {
    var id = ev.target.id;
    if (id === 'ex-q' || id === 'mr-q' || id === 'rv-q') { var v = ev.target.value; clearTimeout(qT); qT = setTimeout(function () { if (id === 'ex-q') exQ = v.trim(); else if (id === 'rv-q') revQ = v.trim(); else if (mailEd) mailEd.q = v.trim(); soft(); refocus(id); }, 250); }
    if (id === 'ed-title' && mailEd) { mailEd.title = ev.target.value; edSaved(); }
    if (id === 'ed-subj' && mailEd) { mailEd.subject = ev.target.value; paintPv(); edSaved(); }
    if (id === 'ed-body' && mailEd) { mailEd.body = ev.target.value; paintPv(); edSaved(); }
  });
  document.addEventListener('keydown', function (ev) {
    if (ev.target.id === 'side-search' && ev.key === 'Enter' && !(ev.isComposing || ev.keyCode === 229) && ev.target.value.trim()) { var v = ev.target.value; ev.target.value = ''; S.active = null; go('assistant'); setTimeout(function () { ask(v, { fresh: true }); }, 30); }
  });

  var VIEWS = { home: function () { return VIEWS_home(); }, apply: viewApply, schedule: viewSchedule, submissions: viewSubmissions, check: viewCheck, assistant: viewAssistant, library: viewLibrary, halls: viewHalls, company: viewCompany, booth: viewBooth,
    'org-home': viewOrgHome, 'org-exdetail': viewOrgExDetail, 'org-exhibitors': viewOrgExhibitors, 'org-review': viewOrgReview, 'org-inbox': viewOrgInbox, 'org-diff': viewOrgDiff, 'org-map': viewOrgMap, 'org-relay': viewOrgRelay, notices: viewNotices, 'org-notices': viewOrgNotices,
    'op-home': viewOpHome, 'op-approvals': viewOpApprovals, 'op-schedule': viewOpSchedule, 'op-map': viewOpMap, 'op-issues': viewOpIssues, 'op-log': viewOpLog, 'op-diff': viewOpDiff, 'org-mail': viewMail, 'op-mail': viewMail, 'ex-mail': viewMail,
    apps: function () { return window.Integ ? window.Integ.view(S.role) : '<div class="page-h"><h1>연동 센터</h1></div>'; } };
  if (window.Integ) window.Integ.onChange = soft;
  var AFTER = { assistant: paintThreads, halls: mapAfter, 'org-map': mapAfter, 'op-map': mapAfter, apply: fitPre };
  window.addEventListener('hashchange', function () { var m = $('#modal'); if (m && !m.hidden && /exd-modal/.test(m.className)) closeDrawer(); });
  window.addEventListener('hashchange', render);
  window.addEventListener('scroll', function () {
    var n = $('#nudge'); if (n && nudgesFor(n.dataset.r)) { var L = nudgesFor(n.dataset.r), i = window.scrollY > 280 && L[1] ? 1 : 0; if (+n.dataset.i !== i) { n.dataset.i = i; var tx = n.querySelector('.nudge-t'); tx.textContent = L[i][0]; tx.classList.remove('swap'); void tx.offsetWidth; tx.classList.add('swap'); } }
    placePop();
  }, { passive: true });
  window.addEventListener('resize', placePop);
  render();
  /* [SERVER] 서버가 있는지 확인: 있으면 AI 어시스턴트·Library를 서버 연결판 화면으로 바꾼다 */
  if (/^https?:$/.test(location.protocol) && window.fetch) {
    fetch('/api/health').then(function (r) { return r.ok ? r.json() : null; }).then(function (h) {
      if (!h || !h.ok) return;
      EMB.on = true; miniOpen = false;
      SRV.ai = h.ai_features || {};      /* 2026-11-19: AI 기능 스위치(롤백용) — 꺼진 기능은 화면에서 AI 표시를 하지 않는다 */
      srvLoad();
      wfStart();
      var b = document.querySelector('.banner span');
      if (b) b.innerHTML = '<b>ED:ITION 서비스 데모</b> · <b>AI 어시스턴트·Library는 서버 연결됨</b>(팀 DB · 소싱인마켓 2026) · 제출·검토·승인 흐름은 서버에 저장돼 다른 기기에서도 이어짐 · 회사·계정은 가상';
      render();
    }).catch(function () {});
  }
})();

/* ---------- [도면 확대·축소] 2026-11-16 ----------
   도면 그림(.drawing)을 처음에는 칸 크기에 맞춰 전체가 보이게 하고, 오른쪽 위 − / + 단추로 확대·축소한다.
   (예전: 그림이 칸보다 크게 나와 잘리고, 사용자가 스크롤로 옮겨 가며 봐야 했다.) 홀 맵의 큰 도면(#drawing)은 그대로 둔다. */
(function () {
  var STEPS = [1, 1.5, 2, 3, 4];
  function fit(box) {
    var img = box.querySelector('.zm-vp img'), z = STEPS[+box.dataset.zi || 0], lab = box.querySelector('.zm-lab');
    if (!img) return;
    if (z === 1) { img.style.width = ''; img.style.maxWidth = ''; img.style.maxHeight = ''; box.dataset.bw = ''; }
    else {
      if (!box.dataset.bw) box.dataset.bw = img.getBoundingClientRect().width || img.clientWidth || 0;
      if (+box.dataset.bw) { img.style.maxWidth = 'none'; img.style.maxHeight = 'none'; img.style.width = Math.round(+box.dataset.bw * z) + 'px'; }
    }
    if (lab) lab.textContent = Math.round(z * 100) + '%';
    var b = box.querySelectorAll('.zm-ctl button'); if (b[0]) b[0].disabled = (+box.dataset.zi || 0) === 0; if (b[1]) b[1].disabled = (+box.dataset.zi || 0) === STEPS.length - 1;
  }
  function enhance() {
    /* 서버 연결판의 도면 미리보기(.img-thumb: 눌러야 큰 창이 열리던 것)도 같은 방식으로 바꾼다 — 그 자리에서 전체 보기 + − / + */
    var T = document.querySelectorAll('button.img-thumb'), k, t, im, bx;
    for (k = 0; k < T.length; k++) {
      t = T[k]; im = t.querySelector('img'); if (!im) continue;
      bx = document.createElement('div'); bx.className = 'drawing'; bx.style.maxHeight = '340px'; bx.style.marginTop = '10px';
      im.removeAttribute('loading'); bx.appendChild(im); t.parentNode.replaceChild(bx, t);
    }
    var L = document.querySelectorAll('.drawing:not([data-zm]):not(#drawing)');
    for (var i = 0; i < L.length; i++) {
      var box = L[i], img = box.querySelector('img'); if (!img) continue;
      var h = parseInt(box.style.maxHeight, 10) || 360;
      box.setAttribute('data-zm', '1'); box.dataset.zi = '0'; box.style.maxHeight = 'none';
      var vp = document.createElement('div'); vp.className = 'zm-vp'; vp.style.height = h + 'px';
      box.insertBefore(vp, img); vp.appendChild(img); img.style.setProperty('--zm-h', h + 'px');
      var ctl = document.createElement('div'); ctl.className = 'zm-ctl';
      ctl.innerHTML = '<button type="button" data-zmb="-" aria-label="축소" title="축소">−</button><span class="zm-lab">100%</span><button type="button" data-zmb="+" aria-label="확대" title="확대">+</button>';
      box.appendChild(ctl); fit(box);
    }
  }
  document.addEventListener('click', function (ev) {
    var b = ev.target.closest && ev.target.closest('[data-zmb]'); if (!b) return;
    ev.preventDefault(); ev.stopPropagation();
    var box = b.closest('.drawing'), vp = box.querySelector('.zm-vp'), zi = +box.dataset.zi || 0;
    var cx = vp.scrollWidth ? (vp.scrollLeft + vp.clientWidth / 2) / vp.scrollWidth : 0.5, cy = vp.scrollHeight ? (vp.scrollTop + vp.clientHeight / 2) / vp.scrollHeight : 0.5;
    zi = Math.max(0, Math.min(STEPS.length - 1, zi + (b.dataset.zmb === '+' ? 1 : -1))); box.dataset.zi = zi; fit(box);
    vp.scrollLeft = cx * vp.scrollWidth - vp.clientWidth / 2; vp.scrollTop = cy * vp.scrollHeight - vp.clientHeight / 2;   /* 보던 가운데를 유지 */
  }, true);
  if (window.MutationObserver) new MutationObserver(enhance).observe(document.documentElement, { childList: true, subtree: true });
  enhance();
})();
