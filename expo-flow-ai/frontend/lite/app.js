/* ED:ITION Lite v2 (2026-11-10: UI 수정 9건 + 개발자 모드 RAW 삽입)
   + ED:ITION 서버 연결판: [SERVER] 표시한 곳만 원본(leomessiisgod/AISAP lite v2, 6cdb036)과 다르다. 서버(window.EXPO_API.on)가 없으면 원본 그대로 동작한다.
   ED:ITION Lite — 필수 기능(챗봇·업무현황 대시보드·업무지식 라이브러리 + 조건 선택)만 켠 경량 데모.
   켜는 화면은 LITE_ON 한 곳에서 관리해요. 다른 화면 코드는 남겨 두고 비활성 안내만 보여줘요.
   원본: ED:ITION 서비스 데모 v3 — 서버 없이 동작하는 단일 페이지 앱.
   구조: ED:ITION(팀 데모) / 디자인·AI 대화 방식: 피처링 / 근거 데이터: AISAP COEX 정제 데이터셋(웹 10건 + 도면 9건). */
(function () {
  'use strict';
  var D = window.DEMO, CH = window.KB_CHUNKS || [], DOCS = window.KB_DOCS || [];
  var TODAY = new Date(D.today + 'T00:00:00');
  /* [EMBED] 2026-11-16: 첫 화면(/desk/, 전체 데모 v3) 안에 AI 어시스턴트·Library만 끼워 넣는 모드 — /lite/?embed=1&role=…&theme=…#assistant
     배너·사이드바·상단바·우하단 버튼을 숨기고(app.css html.embed) 두 화면만 연다. 역할·테마·화면 전환은 바깥 화면(desk/app.js EMB)과 postMessage로 맞춘다.
     대화 기록은 /lite/ 를 직접 열었을 때와 섞이지 않게 따로 저장한다. */
  var EMBED = /[?&]embed=1(&|$)/.test(location.search) && window.parent !== window;
  var EQ = {}; location.search.replace(/[?&]([^=&]+)=([^&]*)/g, function (_, k, v) { try { EQ[k] = decodeURIComponent(v); } catch (e) {} });
  var EMBED_ON = { assistant: 1, library: 1 };
  var EMBED_MINI = EMBED && EQ.mini === '1';   /* [EMBED] 2026-11-16 인터뷰 Q7: 각 화면의 작은 AI 창(/desk/ 우하단)도 이 챗봇을 쓴다. 대화는 큰 화면과 같은 저장소라 '크게 보기'로 그대로 이어진다 */
  /* 2026-11-19: 끼워 넣기 모드는 역할마다 저장 키를 따로 쓴다 — 다른 역할의 iframe이 같은 키를 덮어써 대화가 섞이지 않게.
     (바깥 화면 /desk/ 는 역할이 바뀌면 iframe을 새로 연다. 큰 화면·작은 창은 같은 역할이면 같은 키라 대화가 그대로 이어진다) */
  var EROLE = { exhibitor: 1, organizer: 1, operator: 1 }[EQ.role] ? EQ.role : 'exhibitor';
  var KEY_OLD_EMBED = 'expo-desk-ax-lite-v1-embed';   /* 역할 구분 없이 쓰던 예전 키 — 지우지 않고 처음 한 번 제 역할 대화만 옮겨 온다 */
  var KEY = EMBED ? KEY_OLD_EMBED + ':' + EROLE : 'expo-desk-ax-lite-v1';

  /* ---------- 저장 (브라우저 개인 저장, 실패해도 동작) ---------- */
  function fresh() {
    var done = {}; D.tasks.forEach(function (t) { if (t.done) done[t.id] = true; });
    var sub = {}; D.submissions.forEach(function (s) { sub[s.id] = s.status; });
    var cond = {}; D.conditions.forEach(function (c) { cond[c.id] = c.def; });
    return { sideMini: false, role: null, theme: 'light', mode: 'approved', done: done, sub: sub, cond: cond, pre: { 'pre-biz': true, 'pre-profile': true, 'pre-privacy': true }, chats: [], active: null, nudge: true, srvCond: {}, req: {}, extraReq: [], inq: {}, iss: {}, log: [], assign: {}, sent: [], notiRead: {}, nudgeOff: {}, mails: [], mailDel: {}, cst: {} };
  }
  /* ---------- 개발자 모드: RAW 데이터 → DB 저장 ----------
     RawStore 한 곳에서만 저장해요. 지금은 브라우저 내장 DB(IndexedDB, 안 되면 localStorage),
     서버가 생기면 RAW_API에 주소만 넣으면 같은 레코드를 서버로 보내요.
       GET {RAW_API}/raw → [레코드]   POST {RAW_API}/raw (JSON 배열) → 저장   DELETE {RAW_API}/raw → 전부 삭제
     레코드: { key: kind + ':' + id, kind: 'chunk' | 'task' | 'event', data: {원본 필드}, inserted_at } */
  var RAW_API = '';
  var RawStore = (function () {
    var DBN = 'expo-desk-ax-lite', STN = 'raw', LSK = 'expo-desk-ax-lite-raw-db', dbp = null;
    function idb() {
      if (!dbp) dbp = new Promise(function (res, rej) {
        try { var r = indexedDB.open(DBN, 1); r.onupgradeneeded = function () { r.result.createObjectStore(STN, { keyPath: 'key' }); }; r.onsuccess = function () { res(r.result); }; r.onerror = function () { rej(r.error); }; } catch (e) { rej(e); }
      });
      return dbp;
    }
    function tx(mode, fn) { return idb().then(function (db) { return new Promise(function (res, rej) { var t = db.transaction(STN, mode), st = t.objectStore(STN), out = fn(st); t.oncomplete = function () { res(out && out.result !== undefined ? out.result : out); }; t.onerror = function () { rej(t.error); }; }); }); }
    function lsAll() { try { return JSON.parse(localStorage.getItem(LSK) || '[]'); } catch (e) { return []; } }
    function lsSet(L) { try { localStorage.setItem(LSK, JSON.stringify(L)); } catch (e) {} }
    var mode = RAW_API ? 'server' : 'idb';
    return {
      mode: function () { return mode; },
      all: function () {
        if (mode === 'server') return fetch(RAW_API + '/raw').then(function (r) { return r.json(); });
        return tx('readonly', function (st) { return st.getAll(); }).catch(function () { mode = 'local'; return lsAll(); });
      },
      put: function (recs) {
        if (mode === 'server') return fetch(RAW_API + '/raw', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(recs) });
        if (mode === 'local') { var L = lsAll().filter(function (x) { return !recs.some(function (r) { return r.key === x.key; }); }); lsSet(L.concat(recs)); return Promise.resolve(); }
        return tx('readwrite', function (st) { recs.forEach(function (r) { st.put(r); }); }).catch(function () { mode = 'local'; return RawStore.put(recs); });
      },
      clear: function () {
        if (mode === 'server') return fetch(RAW_API + '/raw', { method: 'DELETE' });
        lsSet([]); return tx('readwrite', function (st) { st.clear(); }).catch(function () {});
      }
    };
  })();
  var RAW_SPEC = {
    chunk: { label: 'RAG 청크', req: ['chunk_id', 'document_id', 'content'], rec: ['operator', 'category', 'document_type', 'section', 'source_url', 'collected_at'], opt: ['facility', 'page_title', 'validation_status'], id: 'chunk_id', where: 'AI 답변 근거 · Library' },
    task: { label: '체크리스트(할 일)', req: ['task_id', 'title', 'due', 'owner'], rec: ['desc'], opt: ['source_chunk_id', 'badge'], id: 'task_id', where: '대시보드 · 세부 일정표 · 달력' },
    event: { label: '일정(달력)', req: ['event_id', 'date', 'title'], rec: ['who'], opt: [], id: 'event_id', where: '대시보드 달력' }
  };
  var rawRecs = [], rawKind = 'chunk', rawLast = null;
  function kindOf(o, tab) { if (o.type === 'task' || o.task_id != null) return 'task'; if (o.type === 'event' || o.event_id != null) return 'event'; if (o.type === 'chunk' || o.chunk_id != null) return 'chunk'; return tab === 'chunk' ? 'chunk' : 'task'; }
  function rawApply(recs) {
    recs.forEach(function (rec) {
      var r = rec.data, k = rec.kind;
      if (k === 'chunk') {
        if (!CH.some(function (c) { return c.id === r.chunk_id; })) CH.push({ id: r.chunk_id, doc: r.document_id, ds: 'raw', facility: r.facility || '', sec: r.section || r.page_title || '', text: r.content, url: r.source_url || '', file: '', page: null, status: r.validation_status || 'raw', year: '', img: null });
        var d = DOCS.filter(function (x) { return x.id === r.document_id; })[0];
        if (!d) DOCS.push(d = { id: r.document_id, ds: 'raw', title: r.page_title || r.document_id, type: r.document_type || 'RAW 삽입 문서', facility: r.facility || '', cat: r.category || 'RAW', url: r.source_url || '', status: r.validation_status || 'raw', date: r.collected_at || '', chunks: 0, operator: r.operator || '' });
        if (d.ds === 'raw') d.chunks = CH.filter(function (c) { return c.doc === d.id; }).length;
      } else if (k === 'task') {
        if (!D.tasks.some(function (t) { return t.id === r.task_id; })) D.tasks.push({ id: r.task_id, title: r.title, desc: r.desc || '', owner: r.owner, due: r.due, badge: r.badge || '', src: r.source_chunk_id ? { chunk: r.source_chunk_id } : null, raw: true });
      } else if (k === 'event') {
        if (!D.calendarEvents.some(function (e) { return e.id === r.event_id; })) D.calendarEvents.push({ id: r.event_id, date: r.date, title: r.title, who: { 주최사: 'host', host: 'host', 코엑스: 'coex', coex: 'coex', 현장: 'site', site: 'site' }[r.who] || '', raw: true });
      }
    });
  }
  function rawParse(txt, tab) {
    var out = { ok: [], err: [], warn: [] }, rows = [], t = (txt || '').trim();
    if (!t) return out;
    if (t.charAt(0) === '[') { try { rows = JSON.parse(t).map(function (o, i) { return { n: i + 1, o: o }; }); } catch (e) { out.err.push('JSON 배열을 읽지 못했어요: ' + e.message); return out; } }
    else t.split(/\r?\n/).forEach(function (line, i) { line = line.trim(); if (!line) return; try { rows.push({ n: i + 1, o: JSON.parse(line) }); } catch (e) { out.err.push(i + 1 + '줄: JSON 형식이 아니에요'); } });
    var seen = {}, have = {};
    CH.forEach(function (c) { have['chunk:' + c.id] = 1; }); D.tasks.forEach(function (x) { have['task:' + x.id] = 1; }); D.calendarEvents.forEach(function (x) { if (x.id) have['event:' + x.id] = 1; });
    rows.forEach(function (r) {
      var o = r.o || {}; if (typeof o !== 'object') { out.err.push(r.n + '줄: 객체가 아니에요'); return; }
      var k = kindOf(o, tab), sp = RAW_SPEC[k];
      if (tab === 'chunk' && k !== 'chunk') { out.err.push(r.n + '줄: 일정·체크리스트 데이터예요. 위 탭을 바꿔 주세요'); return; }
      if (tab !== 'chunk' && k === 'chunk') { out.err.push(r.n + '줄: RAG 청크예요. 위 탭을 바꿔 주세요'); return; }
      var miss = sp.req.filter(function (f) { return o[f] == null || String(o[f]).trim() === ''; });
      if (miss.length) { out.err.push(r.n + '줄(' + sp.label + '): 필수 필드 없음 (' + miss.join(', ') + ')'); return; }
      if ((k === 'task' && !/^\d{4}-\d{2}-\d{2}$/.test(o.due)) || (k === 'event' && !/^\d{4}-\d{2}-\d{2}$/.test(o.date))) { out.err.push(r.n + '줄: 날짜는 YYYY-MM-DD 형식이어야 해요'); return; }
      var key = k + ':' + o[sp.id];
      if (seen[key] || have[key]) { out.err.push(r.n + '줄: ' + sp.id + ' 중복 (' + o[sp.id] + ')'); return; }
      seen[key] = 1;
      var rec = sp.rec.filter(function (f) { return o[f] == null || o[f] === ''; });
      if (rec.length) out.warn.push(r.n + '줄: 권장 필드 없음 (' + rec.join(', ') + ')');
      out.ok.push({ key: key, kind: k, data: o, inserted_at: new Date().toISOString() });
    });
    return out;
  }
  function rawResHtml(r) {
    if (!r) return '';
    var by = {}; r.ok.forEach(function (x) { by[x.kind] = (by[x.kind] || 0) + 1; });
    return '<div class="raw-res"><div class="row"><span class="pill ok">삽입 가능 ' + r.ok.length + '줄</span>' + Object.keys(by).map(function (k) { return '<span class="pill">' + RAW_SPEC[k].label + ' ' + by[k] + '</span>'; }).join('') + (r.err.length ? '<span class="pill bad">오류 ' + r.err.length + '</span>' : '') + (r.warn.length ? '<span class="pill warn">경고 ' + r.warn.length + '</span>' : '') + '</div>'
      + (r.err.length || r.warn.length ? '<ul>' + r.err.slice(0, 8).map(function (e) { return '<li class="e">' + esc(e) + '</li>'; }).join('') + r.warn.slice(0, 5).map(function (e) { return '<li>' + esc(e) + '</li>'; }).join('') + '</ul>' : '') + '</div>';
  }
  function rawCount(k) { return rawRecs.filter(function (x) { return !k || x.kind === k; }).length; }
  function specHtml(k) { var sp = RAW_SPEC[k]; return '<b>' + sp.label + '</b> → ' + sp.where + '<br>필수 ' + sp.req.map(function (f) { return '<code>' + f + '</code>'; }).join(' ') + (sp.rec.length ? ' · 권장 ' + sp.rec.map(function (f) { return '<code>' + f + '</code>'; }).join(' ') : '') + (sp.opt.length ? ' · 선택 ' + sp.opt.map(function (f) { return '<code>' + f + '</code>'; }).join(' ') : ''); }
  function devBody() {
    var ph = rawKind === 'chunk' ? '한 줄에 JSON 하나(JSONL) 또는 JSON 배열\n{"chunk_id":"coex-test#01","document_id":"coex-test","operator":"COEX","category":"A. 전시홀 시설·규격","document_type":"웹페이지","section":"개요","content":"…","source_url":"https://…","collected_at":"2026-11-10"}'
      : '할 일과 일정을 섞어 넣어도 돼요\n{"type":"task","task_id":"t-raw-01","title":"전기 신청서 제출","due":"2026-11-16","owner":"이도현","desc":"…"}\n{"type":"event","event_id":"e-raw-01","date":"2026-11-20","title":"주최사 설명회","who":"주최사"}';
    return '<div class="seg raw-seg" role="tablist"><button type="button" data-rawk="chunk" class="' + (rawKind === 'chunk' ? 'on' : '') + '">RAG 청크</button><button type="button" data-rawk="schedule" class="' + (rawKind !== 'chunk' ? 'on' : '') + '">일정·체크리스트</button></div>'
      + '<div class="raw-schema">' + (rawKind === 'chunk' ? specHtml('chunk') : specHtml('task') + '<br>' + specHtml('event') + '<br><span class="muted">who: 주최사 · 코엑스 · 현장 (비우면 우리 회사)</span>') + '</div>'
      + '<label class="sr" for="raw-text">RAW 데이터</label><textarea id="raw-text" rows="8" class="mono" spellcheck="false" placeholder="' + esc(ph) + '"></textarea>'
      + '<div class="row"><label class="btn sm" for="raw-file">' + ic('clip', ' width="15" height="15"') + '파일 선택 (.jsonl · .json)</label><input id="raw-file" type="file" accept=".jsonl,.json,.txt,application/json" hidden><button class="btn sm" data-act="rawsample">샘플 넣기</button><button class="btn sm" data-act="rawcheck">검사</button></div>'
      + '<div id="raw-res">' + rawResHtml(rawLast) + '</div>'
      + '<div class="raw-now"><span>DB에 저장된 데이터 · 청크 <b class="tnum">' + rawCount('chunk') + '</b> · 할 일 <b class="tnum">' + rawCount('task') + '</b> · 일정 <b class="tnum">' + rawCount('event') + '</b> <span class="pill">' + { idb: '브라우저 DB(IndexedDB)', local: '브라우저 저장소', server: '서버 DB' }[RawStore.mode()] + '</span></span>' + (rawRecs.length ? '<button class="link-row" data-act="rawclear" style="color:var(--bad)">저장 데이터 지우기</button>' : '') + '</div>';
  }
  function devModal() {
    openModal('<div class="modal-h"><div><span class="pill acc">개발자 모드</span><h2 style="font-size:17px;margin-top:6px">RAW 데이터 삽입</h2><p class="muted" style="margin:4px 0 0;font-size:12.5px">검사를 통과한 줄만 DB에 저장하고 화면에 바로 반영해요.</p></div><button class="icon-btn" data-act="mclose" aria-label="닫기">' + ic('x') + '</button></div>'
      + '<div class="modal-b" id="dev-b" style="display:flex;flex-direction:column;gap:10px">' + devBody() + '</div>'
      + '<div class="modal-f"><button class="btn" data-act="mclose">닫기</button><button class="btn primary" data-act="rawinsert">검사 후 DB에 저장</button></div>', 'raw-modal');
  }
  var RAW_SAMPLE = {
    chunk: [
      { chunk_id: 'coex-raw-sample#01-hall-c-loading', document_id: 'coex-raw-sample', operator: 'COEX', category: 'C. 반입·주차', document_type: '수집 샘플', section: 'Hall C 화물 반입 시간', content: '(샘플) Hall C 설치 1일차 화물 반입은 08:00부터 가능하며 로딩독 진입은 3층 경사로를 이용합니다.', source_url: 'https://business.coex.co.kr/', collected_at: '2026-11-10', page_title: 'RAW 샘플 · 반입 안내', facility: 'Hall C' },
      { chunk_id: 'coex-raw-sample#02-forklift', document_id: 'coex-raw-sample', operator: 'COEX', category: 'C. 반입·주차', document_type: '수집 샘플', section: '지게차 사용', content: '(샘플) 전시장 내 지게차는 지정 협력업체 장비만 사용할 수 있으며 홀매니저실에 사전 신청합니다.', source_url: 'https://business.coex.co.kr/', collected_at: '2026-11-10', page_title: 'RAW 샘플 · 반입 안내', facility: 'Hall C' }
    ],
    schedule: [
      { type: 'task', task_id: 't-raw-forklift', title: '지게차 사용 사전 신청', due: '2026-11-18', owner: '이도현', desc: '(샘플) 홀매니저실에 지정 협력업체 장비 사용 신청', source_chunk_id: 'coex-raw-sample#02-forklift' },
      { type: 'task', task_id: 't-raw-badge', title: '출입증 8매 사전 등록', due: '2026-11-25', owner: '정하늘', desc: '(샘플) 부스당 8매 · 현장 인력 명단 기준' },
      { type: 'event', event_id: 'e-raw-briefing', date: '2026-11-20', title: '(샘플) 반입 동선 브리핑', who: '코엑스' }
    ]
  };

  var S = fresh();
  try { var raw = localStorage.getItem(KEY); if (!raw && EMBED) raw = localStorage.getItem(KEY_OLD_EMBED); if (raw) { var p = JSON.parse(raw); for (var k in p) S[k] = p[k]; } } catch (e) {}
  S.srvCond = S.srvCond || {}; /* [SERVER] */
  if (EMBED) { /* [EMBED] 역할·테마는 바깥 화면을 따른다(로그인 화면 없음) */
    S.role = EROLE;   /* 저장 키와 같은 역할 */
    if (EQ.theme) S.theme = EQ.theme === 'dark' ? 'dark' : 'light';
    document.documentElement.classList.add('embed');
    if (EMBED_MINI) document.documentElement.classList.add('embed-mini');
  }
  if (EMBED) {   /* 2026-11-19: 이 키에는 제 역할 대화만 남긴다(예전 키에서 옮겨 온 다른 역할 대화는 버린다 — 예전 키는 그대로라 그 역할 화면이 따로 옮겨 간다) */
    syncChats();
    for (var rk in S.chatsBy) if (rk !== EROLE) delete S.chatsBy[rk];
  }
  S.mode = 'approved';
  function save() { syncChats(); try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) {} }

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
    bell: '<path d="M6 16.5V11a6 6 0 1 1 12 0v5.5l1.5 1.5h-15z"/><path d="M10 20.5a2 2 0 0 0 4 0"/>',
    menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
    search: '<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    chev: '<path d="m9 6 6 6-6 6"/>',
    x: '<path d="M6 6l12 12M18 6 6 18"/>',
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
  function days(d) { if (!d) return 9999; /* [SERVER] 마감 미정·충돌 */ return Math.round((new Date(d + 'T00:00:00') - TODAY) / 864e5); }
  function md(d) { if (!d) return '—'; var p = d.split('-'); return p[1] + '.' + p[2]; }
  function ddayHtml(d, done) {
    if (done) return '<span class="dday past">완료</span>';
    if (!d) return '<span class="dday soon" title="마감일이 문서마다 다르거나 표기가 없어 날짜를 고르지 않았어요">마감 확인 필요</span>'; /* [SERVER] */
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
    if (src.srv) { var own = /^(coex|aisap)-/.test(src.srv.doc_id || '') ? '코엑스 · ' : ''; return own + (src.srv.title || src.srv.doc_id || '').replace(/\s*\(.*\)$/, '').replace(/^코엑스 /, '').slice(0, 26) + (src.srv.page ? ' p.' + src.srv.page : ''); } /* [SERVER] */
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
    if (status === 'raw') return '<span class="pill">미검증 RAW</span>';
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
    apply: { t: '참가 신청 준비', icon: 'doc', group: '준비' },
    schedule: { t: '세부 일정표', icon: 'cal', group: '준비' },
    submissions: { t: '제출·신청 관리', icon: 'doc', group: '준비' },
    check: { t: 'AI 사전 점검', icon: 'check', group: '준비', tag: 'AI' },
    assistant: { t: 'AI 어시스턴트', icon: 'spark', group: '지식', tag: 'BETA' },
    library: { t: 'Library', icon: 'book', group: '지식' },
    halls: { t: '홀 맵·도면', icon: 'map', group: '지식', tag: 'NEW' },
    company: { t: '기업 정보·담당자', icon: 'building', group: '회사' },
    booth: { t: '부스 App', icon: 'phone', group: '현장' }
  };
  var ORG_ROUTES = {
    'org-home': { t: '주최 대시보드', icon: 'home', group: '전시 운영' },
    'org-exhibitors': { t: '참가사 현황', icon: 'users', group: '전시 운영' },
    'org-review': { t: '서류 1차 검토', icon: 'check', group: '전시 운영', badge: function () { return reqCount('org'); } },
    'org-inbox': { t: '문의 관리', icon: 'chat', group: '전시 운영', badge: function () { return allInq().filter(function (q) { return inqSt(q) === 'new'; }).length; } },
    'org-map': { t: '부스 배정 맵', icon: 'map', group: '전시 운영' },
    'org-relay': { t: '운영사 제출 현황', icon: 'doc', group: '전시 운영' },
    'org-mail': { t: '콜드메일 발송', icon: 'mail', group: '섭외·협력', tag: 'NEW' },
    assistant: { t: 'AI 어시스턴트', icon: 'spark', group: '지식', tag: 'BETA' },
    library: { t: 'Library', icon: 'book', group: '지식' }
  };
  var OP_ROUTES = {
    'op-home': { t: '통합 관제', icon: 'home', group: '전시장 총괄' },
    'op-approvals': { t: '통합 승인함', icon: 'check', group: '전시장 총괄', badge: function () { return reqCount('op'); } },
    'op-schedule': { t: '전시장 일정', icon: 'cal', group: '전시장 총괄' },
    'op-map': { t: '홀 맵', icon: 'map', group: '전시장 총괄' },
    'op-issues': { t: '현장 이슈', icon: 'alert', group: '전시장 총괄', badge: function () { return D.issues.filter(function (i) { return issueSt(i) === 'new'; }).length; } },
    'op-log': { t: '처리 이력', icon: 'doc', group: '전시장 총괄' },
    'op-mail': { t: '협력업체 메일', icon: 'mail', group: '협력', tag: 'NEW' },
    assistant: { t: 'AI 어시스턴트', icon: 'spark', group: '지식', tag: 'BETA' },
    library: { t: 'Library', icon: 'book', group: '지식' }
  };
  /* ---------- Lite: 켜는 화면 (필수 제공기능) ---------- */
  var LITE_ON = { home: 1, schedule: 1, check: 1, assistant: 1, library: 1, 'org-home': 1, 'op-home': 1 };
  var LITE_INFO = {
    apply: ['참가 신청 준비', '신청 서류 체크리스트를 채우고 신청서를 제출하는 화면', '플랫폼 외관'],
    submissions: ['제출·신청 관리', '서류별 마감·상태 관리, 업로드와 반려 서류 재제출', '플랫폼 외관'],
    halls: ['홀 맵·도면', '홀 2D/3D 맵, 내 부스 위치, 화물출입구까지 길찾기', '부가 기능'],
    company: ['기업 정보·담당자', '회사 정보와 담당자별 할 일 배정', '플랫폼 외관'],
    booth: ['부스 App', '전시 기간용 모바일 화면: 명함 등록, 리드 관리, 현장 요청', '부가 기능'],
    'org-exhibitors': ['참가사 현황', '참가사별 서류 진행률과 독려 메일', '플랫폼 외관'],
    'org-review': ['서류 1차 검토', '참가사 서류를 검토해 운영사로 넘기거나 반려', '플랫폼 외관'],
    'org-inbox': ['문의 관리', '참가사 문의를 모아 답변하고 FAQ로 쌓기', '플랫폼 외관'],
    'org-map': ['부스 배정 맵', '홀 맵에서 공실을 보고 부스를 배정', '부가 기능'],
    'org-relay': ['운영사 제출 현황', '운영사에 넘긴 신청의 승인 진행 상황', '플랫폼 외관'],
    'org-mail': ['콜드메일 발송', '개별섭외업체·협력업체 일괄 메일 발송', '부가 기능'],
    'op-approvals': ['통합 승인함', '주최사가 넘긴 신청을 승인하거나 반려', '플랫폼 외관'],
    'op-schedule': ['전시장 일정', '홀별 준비·전시·철거 일정', '플랫폼 외관'],
    'op-map': ['홀 맵', '전 홀 입실·공실 현황과 동선', '부가 기능'],
    'op-issues': ['현장 이슈', '누수·전기 등 현장 이슈 접수와 처리', '부가 기능'],
    'op-log': ['처리 이력', '승인·반려·처리 기록', '플랫폼 외관'],
    'op-mail': ['협력업체 메일', '협력업체 일괄 메일 발송', '부가 기능']
  };
  function liteOff(k) { var k0 = String(k || '').split(':')[0]; return EMBED ? !EMBED_ON[k0] : !LITE_ON[k0]; }   /* [EMBED] 끼워 넣기 모드에서는 AI 어시스턴트·Library만 */
  function viewOff(k) {
    var r = routesFor()[k] || { t: k, icon: 'doc' }, inf = LITE_INFO[k] || [r.t, '', '부가 기능'];
    var home = S.role === 'organizer' ? 'org-home' : S.role === 'operator' ? 'op-home' : 'home';
    return '<section class="lite-off"><div class="lite-off-ic">' + ic(r.icon) + '</div><span class="pill">다음 개발 단계</span>'
      + '<h1>' + esc(r.t) + '</h1><p>' + esc(inf[1]) + '. 경량 데모에서는 꺼 두었어요.</p>'
      + '<dl class="lite-off-meta"><dt>구현 등급</dt><dd>' + esc(inf[2]) + '</dd><dt>지금 쓸 수 있는 기능</dt><dd>대시보드·체크리스트, AI 어시스턴트(근거·확답 보류), Library' + (S.role === 'exhibitor' ? ', AI 사전 점검(조건 선택)' : '') + '</dd></dl>'
      + '<div class="row" style="justify-content:center"><a class="btn primary" href="#' + home + '">대시보드로</a><a class="btn" href="#assistant">AI 어시스턴트에 묻기</a></div></section>';
  }
  function markOff(root) {
    [].forEach.call(root.querySelectorAll('a[href^="#"], [data-go], [data-hallgo]'), function (el) {
      var k = el.dataset.go || (el.dataset.hallgo != null ? 'halls' : (el.getAttribute('href') || '').slice(1));
      if (!k || !routesFor()[k.split(':')[0]] || !liteOff(k)) return;
      if (el.classList.contains('kpi') || el.classList.contains('card')) { var dv = document.createElement('div'); dv.className = el.className + ' nolink'; dv.innerHTML = el.innerHTML; el.parentNode.replaceChild(dv, el); }
      else el.parentNode.removeChild(el);
    });
  }
  function routesFor() { return S.role === 'organizer' ? ORG_ROUTES : S.role === 'operator' ? OP_ROUTES : ROUTES; }
  var PRE_OPEN = { apply: 1, assistant: 1, library: 1, halls: 1, company: 1 };
  var hallSel = null, libFilter = 'all', subFilter = 'all', schedFilter = 'all', boothTab = 'today', checkSel = 'sub-layout', homeFlow = 0, asstScope = { ev: true, coex: true, hall: true };

  function homeKey() { if (EMBED) return 'assistant'; return S.role === 'organizer' ? 'org-home' : S.role === 'operator' ? 'op-home' : 'home'; }
  function route() { var r = route0(); return liteOff(r) ? homeKey() : r; }
  function route0() {
    var h = (location.hash || '').replace('#', ''), R = routesFor();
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
  function nowStr() { var d = new Date(); return '11.05 ' + String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0'); }

  /* ---------- 테마 (화이트 기본, 나이트 선택) ---------- */
  function applyTheme() { document.documentElement.dataset.theme = S.theme === 'dark' ? 'dark' : 'light'; var b = $('#theme-btn'); if (b) { b.textContent = S.theme === 'dark' ? '🌙' : '☀️'; b.setAttribute('aria-label', S.theme === 'dark' ? '밝은 화면으로 바꾸기' : '나이트 모드로 바꾸기'); b.title = b.getAttribute('aria-label'); } }

  /* ---------- 로그인 ---------- */
  var loginRole = 'exhibitor';
  function viewLogin() {
    var R = D.roles, r = R[loginRole];
    return '<div class="login"><section class="login-brand"><div><div class="row"><img class="brand-wm on-light" src="img/edition-wordmark.svg" alt="ED:ITION" width="128" height="30"><img class="brand-wm on-dark" src="img/edition-wordmark-dark.svg" alt="ED:ITION" width="128" height="30"><span class="pill demo">데모</span><span class="pill acc">Lite</span></div>'
      + '<h1 style="margin-top:28px">전시를, 편집하다.</h1><p class="brand-tag">Every edition, edited.</p><p><span class="pill acc">Lite</span> 필수 기능만 켠 경량 데모예요. 대시보드·체크리스트, 근거 달린 AI 어시스턴트, 업무지식 Library, 조건별 필수 서류 판정이 동작하고, 나머지 기능은 개발 단계에서 하나씩 더해요.</p><p>참가기업·주최사·전시장 운영사가 같은 근거 문서를 보고, 같은 결재 흐름 위에서 일합니다.</p></div>'
      + '<div class="flowline"><div><span class="dotc role-pill ex">참</span><span><b>참가사</b>가 서류를 내면</span></div><div><span class="dotc role-pill org">주</span><span><b>주최사</b>가 1차로 검토해 넘기고</span></div><div><span class="dotc role-pill op">운</span><span><b>운영사</b>가 승인하거나 반려합니다. 결과는 세 화면에 바로 반영돼요.</span></div></div>'
      + '<p class="muted" style="font-size:12px;margin:0">회사·전시회·주최사·계정은 모두 가상입니다. COEX 시설·도면 값만 AISAP 정제 데이터셋을 씁니다.</p></section>'
      + '<form class="login-form" id="login-form"><div><h2 style="font-size:22px">로그인</h2><p class="muted" style="margin:4px 0 0;font-size:13px">역할을 고르면 데모 계정이 채워져요. 그대로 로그인하면 됩니다.</p></div>'
      + '<div class="role-cards" role="radiogroup" aria-label="역할">' + ['exhibitor', 'organizer', 'operator'].map(function (k) { var x = R[k]; return '<button type="button" role="radio" aria-checked="' + (k === loginRole) + '" data-lrole="' + k + '" class="' + (k === loginRole ? 'on' : '') + '"><span class="role-pill ' + { exhibitor: 'ex', organizer: 'org', operator: 'op' }[k] + '">' + x.label + '</span><b>' + x.who + '</b><span>' + esc(x.scen ? x.scen + '(데모)' : '참가기업(데모)') + '</span><span>' + esc(x.desc) + '</span></button>'; }).join('') + '</div>'
      + '<div class="field"><label for="login-id">아이디</label><input id="login-id" value="' + esc(r.id) + '" autocomplete="off"></div>'
      + '<div class="field"><label for="login-pw">비밀번호</label><input id="login-pw" type="password" value="demo-only" autocomplete="off"></div>'
      + (false ? '<div class="field"><label>데모 계정 상태</label><div class="seg"><button type="button" data-lmode="pre" class="' + (S.mode === 'pre' ? 'on' : '') + '">참가 신청 전 · 2027 스마트물류 위크</button><button type="button" data-lmode="approved" class="' + (S.mode !== 'pre' ? 'on' : '') + '">신청 승인 완료 · 2026 스마트제조</button></div></div>' : '')
      + '<button class="btn primary lg" type="submit">' + r.label + '로 로그인</button><p class="muted" style="font-size:12px;margin:0;text-align:center">' + esc(r.org) + ' · ' + esc(r.name) + ' 님 · 화면 기준일 2026.11.05</p><button type="button" class="dev-link" data-act="devmode">' + ic('gear', ' width="14" height="14"') + '개발자 모드 · RAW 데이터 삽입' + (rawRecs.length ? ' <span class="pill warn">DB ' + rawRecs.length + '건</span>' : '') + '</button></form></div>';
  }

  /* ---------- 셸 ---------- */
  function renderSide(cur) {
    var R = routesFor(), groups = {}, role = S.role, rr = D.roles[role];
    Object.keys(R).forEach(function (k) {
      if (k === 'booth' || liteOff(k)) return;
      if (role === 'exhibitor' && (isPre() ? k === 'home' : k === 'apply')) return;
      var r = R[k]; (groups[r.group] = groups[r.group] || []).push(k);
    });
    var unread = D.submissions.filter(function (s) { var st = S.sub[s.id]; return st === 'rejected' || st === 'todo' || st === 'draft'; }).length;
    var h;
    if (role === 'exhibitor') {
      var e = ex();
      h = '<div class="ws"><div class="ws-top"><img class="logo" src="img/edition-icon.svg" alt="ED:ITION" width="28" height="28"><div style="min-width:0"><div class="ws-name">' + esc(e.name) + '</div></div></div></div>';   /* 2026-11-10 팀 피드백: 홀·부스·역할·데모 표시 삭제 */
    } else {
      h = '<div class="ws"><div class="ws-top"><img class="logo" src="img/edition-icon.svg" alt="ED:ITION" width="28" height="28"><div style="min-width:0;flex:1"><div class="ws-name">' + esc(role === 'organizer' ? D.exhibitions.approved.name : '전시장 통합 관제') + '</div></div></div></div>';
    }
    h += '<nav class="nav" aria-label="주 메뉴">';   /* 2026-11-10 팀 피드백: 사이드바 검색란 삭제(질문은 AI 어시스턴트로) */
    Object.keys(groups).forEach(function (g) {
      h += '<div class="nav-h">' + g + '</div>';
      groups[g].forEach(function (k) {
        var r = R[k], locked = false, off = liteOff(k);
        var n = r.badge ? r.badge() : 0;
        var badge = off ? '<span class="tag off">준비 중</span>' : k === 'submissions' && !isPre() ? '<span class="tag n">' + unread + '</span>' : n ? '<span class="tag">' + n + '</span>' : r.tag ? '<span class="tag">' + r.tag + '</span>' : '';
        h += '<a href="#' + k + '" title="' + r.t + '" class="' + (k === cur ? 'on' : '') + (locked ? ' locked' : '') + '' + '"' + (k === cur ? ' aria-current="page"' : '') + '>' + ic(r.icon) + '<span>' + r.t + '</span>' + badge + '</a>';
      });
    });
    h += '</nav><div class="side-foot">';
    if (false) h += '<div class="mode"><div class="mode-row"><span>데모 계정 상태</span><span class="muted">기준 11.05</span></div><div class="seg" role="group" aria-label="데모 계정 상태">'
      + '<button data-mode="pre" class="' + (isPre() ? 'on' : '') + '">참가 신청 전</button><button data-mode="approved" class="' + (!isPre() ? 'on' : '') + '">신청 승인 완료</button></div></div>'
      + (isPre() ? '' : '<a class="side-link" href="#booth" title="부스 App 열기">' + ic('phone', ' width="16" height="16"') + '<span>부스 App 열기</span> <span class="tag n" style="margin-left:auto">전시 기간</span></a>');
    h += '<button class="side-link" id="reset" title="데모 데이터 초기화">' + ic('reset', ' width="16" height="16"') + '<span>데모 데이터 초기화</span></button>'
      + '<button class="side-link" data-act="logout" title="로그아웃">' + ic('users', ' width="16" height="16"') + '<span>로그아웃</span></button>'
      + '<div class="me"><div class="avatar">' + esc(rr.name.charAt(0)) + '</div><div><div style="font-weight:600;font-size:13px">' + esc(rr.name) + ' 매니저</div><div class="muted" style="font-size:11.5px">' + esc(rr.org) + ' · ' + rr.label + '</div></div></div></div>';
    return h;
  }

  var lastRoute = null;
  function render() {
    syncChats();   /* 2026-11-19: 역할이 바뀌었으면 그 역할의 대화만 꺼낸다 */
    applyTheme(); closePop();
    var login = !S.role;
    $('#login').hidden = !login; $('.app').hidden = login;
    if (login) { $('#login').innerHTML = viewLogin(); $('#fab').innerHTML = ''; $('#mini').hidden = true; document.title = '로그인 · ED:ITION'; lastRoute = null; return; }
    syncSub();
    var cur = route(), R = routesFor(), changed = cur !== lastRoute; lastRoute = cur;
    if (changed && cur !== 'org-mail' && cur !== 'op-mail') mailEd = null;
    $('#side').innerHTML = renderSide(cur);
    $('.app').classList.toggle('side-mini', !!S.sideMini); var stg = $('[data-act=sidetg]'); if (stg) { stg.setAttribute('aria-label', S.sideMini ? '사이드바 펴기' : '사이드바 접기'); stg.title = stg.getAttribute('aria-label'); stg.setAttribute('aria-expanded', String(!S.sideMini)); }
    $('#side').classList.remove('open');
    var title = S.role === 'exhibitor' ? ex().name : S.role === 'organizer' ? D.exhibitions.approved.name : '전시장 운영본부';
    $('#crumb').innerHTML = '<span class="role-pill ' + { exhibitor: 'ex', organizer: 'org', operator: 'op' }[S.role] + '">' + D.roles[S.role].label + '</span><b>' + R[cur].t + '</b>';   /* 2026-11-10 팀 피드백: 제목은 한 번만(행사명은 본문에) */
    var c = $('#content');
    c.className = 'content';
    $('#main').dataset.route = cur;
    var off = liteOff(cur);
    c.innerHTML = off ? viewOff(cur) : VIEWS[cur]();
    if (!off) { injectHelp(cur, c); markOff(c); }
    if (changed) c.classList.add('enter');
    paintBell();
    if (cur === 'assistant') { c.style.padding = '0'; c.style.maxWidth = 'none'; fitAsst(); } else { c.style.padding = ''; c.style.maxWidth = ''; }
    mapRedraw = null;
    if (!off && AFTER[cur]) AFTER[cur]();
    renderFab(cur);
    document.title = R[cur].t + ' · ED:ITION';
    window.scrollTo(0, 0);
    if (EMBED) {   /* [EMBED] 바깥 화면에 지금 화면을 알린다. 이 모드에 없는 화면(대시보드·세부 일정표·AI 사전 점검…)으로 가는 링크를 누르면 바깥 화면이 그 화면을 연다 */
      var want = (location.hash || '').replace('#', '').split(':')[0];
      try {
        window.parent.postMessage({ type: 'expo-lite-route', route: cur }, location.origin);
        if (want && !EMBED_ON[want] && R[want]) { history.replaceState(null, '', location.pathname + location.search + '#' + cur); window.parent.postMessage({ type: 'expo-lite-go', route: want }, location.origin); }
      } catch (e) {}
    }
  }

  /* ---------- 화면: 홈 ---------- */
  var FLOWS_SRV = [ /* [SERVER] 소싱인마켓 2026 실제 질문 */
    { t: '서류 점검', i: 'check', cards: [
      { i: 'doc', t: '우리 부스에 필요한 서류만 판정', d: '부스 유형·전기·급배수·반입품 조건으로 필수 서류를 가립니다', go: 'check' },
      { i: 'cal', t: '참가신청·잔금 마감 확인', d: '문서마다 다른 마감일은 고르지 않고 출처별로 보여줍니다', q: '일반 참가신청 마감일은 언제인가요?' },
      { i: 'check', t: '독립부스 필수 서류', d: '부대시설 신청서·장치공사 신고서·자체시공 서류', q: '독립부스는 어떤 서류를 꼭 내야 하나요?' },
      { i: 'doc', t: '출입증 수령', d: '언제 어디서 받는지', q: '출입증은 언제 어디서 받나요?' } ] },
    { t: '규정 확인', i: 'book', cards: [
      { i: 'plug', t: '전기·인터넷 비용', d: '부대시설 공식 단가(VAT 별도)', q: '24시간 전기는 kW당 얼마인가요?' },
      { i: 'plug', t: '급배수 시공 규정', d: '코엑스 등록 협력업체만 시공', q: '급배수 공사는 아무 업체나 해도 되나요?' },
      { i: 'ruler', t: '조립부스 높이', d: '홈페이지와 매뉴얼이 달라 확정하지 않습니다', q: '조립부스 높이는 얼마인가요?' },
      { i: 'alert', t: '화재·정전 시 행동요령', d: '코엑스 비상 시 운영 매뉴얼', q: '전시장에서 화재가 나면 어디로 신고하나요?' } ] },
    { t: '반입·주차', i: 'truck', cards: [
      { i: 'truck', t: '화물차 무료주차 조건', d: '준비·철거 기간 1톤 이상 화물차 3시간', q: '화물차량 주차 할인은 어떻게 받나요?' },
      { i: 'map', t: '화물출입구 규격', d: '전시장 반입 차량 높이 기준', q: '전시장 화물출입구 규격은 얼마인가요?' },
      { i: 'truck', t: '철거 시간', d: '주요일정과 준비사항 표기가 다릅니다', q: '철거는 몇 시부터 할 수 있나요?' },
      { i: 'book', t: '보세 전시품 처리', d: '해외 반입 전시품의 전시 후 처리', q: '보세통관으로 전시품을 들여오면 전시가 끝난 뒤 어떻게 처리하나요?' } ] },
    { t: '현장 운영', i: 'phone', cards: [
      { i: 'phone', t: '20시 이후 야간작업', d: '준비 기간 연장 작업 신청', q: '준비 기간에 20시 이후 야간작업을 하려면 어떻게 하나요?' },
      { i: 'doc', t: '공유기 사용 가능 여부', d: '부스 내 무선 공유기 규정', q: '부스에서 공유기를 써도 되나요?' },
      { i: 'building', t: '비상 연락처', d: '안전상황실·홀매니저실', q: '비상 시 코엑스 안전상황실 전화번호는?' },
      { i: 'check', t: '참관객 명단 제공', d: 'RF 시스템 신청 업체만', q: '참관객 명단(DB)을 받을 수 있나요?' } ] }
  ];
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
  function condChips() { /* [SERVER] 현재 조건(점검 화면에서 답한 값) */
    if (!(window.EXPO_API && EXPO_API.on) || S.role !== 'exhibitor') return '';
    var defs = EXPO_API.conditions || [], out = [];
    defs.forEach(function (c) { var v = S.srvCond[c.cond_key]; if (v == null || v === '' || v === false) return; out.push('<span class="chip on" title="AI 사전 점검에서 답한 조건">' + esc(EXPO_API.condLabel({ key: c.cond_key, label: c.label, value: v })) + '</span>'); });
    return out.length ? out.join('') : '<a class="chip" href="#check" title="조건을 답하면 우리 부스 기준으로 답해요">조건 없음 · 점검에서 입력</a>';
  }
  function composerHtml(id, ph) {
    return '<div class="composer"><div class="chips"><span class="chip on"># 이 전시회 매뉴얼</span><span class="chip on"># COEX 규정·시설</span><span class="chip">@ ' + esc(S.role === 'exhibitor' ? ex().hall : S.role === 'organizer' ? 'Hall C' : '전 홀') + '</span>' + condChips() + '</div>'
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
    var f = FLOWS[homeFlow];
    /* 2026-11-10 팀 피드백 반영 홈: ① D-day(날짜 크게, 장소·부스만) ② 왼쪽 달력 | 오른쪽 KPI 2개(남은 할 일·필수 서류) + AI가 먼저 찾은 것
       '미완료 할 일 · 마감순' 표는 빼고, '남은 할 일' 카드를 누르면 요약 창이 열린다(상세는 세부 일정표). 스크롤 없이 한눈에. */
    var h = '<section class="card ev-card"><div class="event"><div class="ev-dday"><div class="muted" style="font-size:12px">전시 개막까지</div><div class="dbig">D-' + dd + '</div><div class="ev-date tnum">' + e.open.replace(/-/g, '.') + ' (' + '일월화수목금토'.charAt(new Date(e.open + 'T00:00:00').getDay()) + ') 개막</div></div>'
      + '<div style="min-width:0"><div class="row"><h2 style="font-size:18px">' + esc(e.name) + '</h2><span class="pill ok">' + esc(e.status) + '</span></div>'
      + '<div class="ev-meta"><span>장소<b>코엑스 ' + esc(e.hall) + '</b></span><span>부스<b>' + esc(String(e.booth).replace(/\s*\(데모\)/, '')) + ' · ' + esc(String(e.boothSize).replace(/\s*\(데모\)/, '')) + '</b></span></div></div></div>'
      + '<div class="phases">' + e.phases.map(function (p) { return '<div class="phase ' + p.state + '"><i></i><b>' + p.name + '</b><span class="tnum">' + p.date + '</span></div>'; }).join('') + '</div></section>';

    var srv = !!(window.EXPO_API && EXPO_API.on && SRV.check);
    var rej = D.submissions.filter(function (s) { return S.sub[s.id] === 'rejected'; }).length;
    var kTodo = '<button type="button" class="card kpi kpi-btn" data-act="todopop" aria-haspopup="dialog" aria-expanded="false"><span class="k-l">남은 할 일</span><span class="k-v">' + tasks.length + ' <small>/ ' + total + '건</small></span>'
      + '<div class="bar-track"><div class="bar-fill" style="width:' + Math.round(doneN / Math.max(1, total) * 100) + '%"></div></div><span class="k-s">완료 ' + doneN + ' · 7일 내 마감 ' + week + ' · <span class="k-more">눌러서 요약 보기</span></span></button>';
    var kReq = srv ? kpi('#check', '필수 서류(규칙 판정)', SRV.check.summary.required, '건', '필수 여부 확인 ' + (SRV.check.summary.level_conflicts || 0) + ' · 조건 미입력 ' + SRV.check.summary.pending, null, true) /* [SERVER] */
      : kpi('#check', '필수 제출 서류', reqDone, '/ ' + reqs.length + ' 완료', (rej ? '<span style="color:var(--bad)">반려 ' + rej + '건</span>' : '마감 임박 1건'), reqDone / reqs.length);
    var found = (window.EXPO_API && EXPO_API.on) ? ( /* [SERVER] 점검 결과에서 사람이 꼭 봐야 할 것 */
        (SRV.check ? SRV.check.items.filter(function (i) { return (i.deadline && i.deadline.candidates) || i.judgement === '필수 여부 확인 필요'; }).slice(0, 2).map(function (i) {
          return '<div class="verdict need xpbox">' + ic('alert', ' width="18" height="18" style="color:var(--warn,#c98a00);flex:none;margin-top:2px"') + '<div style="min-width:0;flex:1">' + xpBtn(esc(i.name)) + '<div class="xp-more"><div class="t-desc">' + (i.deadline && i.deadline.candidates ? '마감이 문서마다 달라요: ' + esc(i.deadline.candidates.join(' / ')) : '') + (i.judgement === '필수 여부 확인 필요' ? ' 필수/선택 표기가 문서마다 달라요: ' + esc(i.level_conflict.candidates.join(' / ')) : '') + ' → 사무국 확인 전에는 확정하지 않아요.</div><button class="link-row" data-go="check" style="margin-top:4px">점검 결과 보기 →</button></div></div></div>';
        }).join('') : '<div class="muted" style="font-size:12.5px">점검 결과를 불러오는 중…</div>')
        + '<button class="link-row" data-go="check">조건을 답하면 필수 서류가 정해져요 · AI 사전 점검 →</button>'
      ) : (
      '<div class="verdict need xpbox">' + ic('alert', ' width="18" height="18" style="color:var(--bad);flex:none;margin-top:2px"') + '<div style="min-width:0">' + xpBtn('도면 수정본에 반려 사유 3개가 남아 있어요') + '<div class="xp-more"><div class="t-desc">통로 너비·벽면 이격거리·독립부스 색상 구분</div><button class="link-row" data-go="check" style="margin-top:4px">점검 결과 보기 →</button></div></div></div>'
      + '<div class="verdict xpbox">' + ic('truck', ' width="18" height="18" style="color:var(--accent);flex:none;margin-top:2px"') + '<div style="min-width:0">' + xpBtn('HB-7 시연 장비 높이를 확인하세요') + '<div class="xp-more"><div class="t-desc">Hall C 북측 화물출입구 4개소는 모두 W 5.4m × H 5.0m입니다.</div><div style="margin-top:6px">' + cite({ chunk: 'coex-dwg-hall-c-floor-2024#03-loading' }) + '</div></div></div></div>');
    var cm = calMonth();
    h += '<section class="grid g-main home-main"><div class="card"><div class="card-h"><h2>' + cm[0] + '년 ' + (cm[1] + 1) + '월 일정</h2><div class="row" style="gap:6px"><span class="pill acc">오늘 ' + md(D.today) + '</span><button class="btn sm" data-act="mytaskadd">' + ic('plus', ' width="14" height="14"') + '내 일정 추가</button></div></div><div class="card-b">' + calendar(cm[0], cm[1]) + calLegend() + '</div></div>'
      + '<div class="home-side"><div class="grid g-2 kpi-pair">' + kTodo + kReq + '</div>'
      + '<div class="card"><div class="card-h"><h2>AI가 먼저 찾은 것</h2><span class="tag">AI</span></div><div class="card-b" style="display:flex;flex-direction:column;gap:10px">' + found + '</div></div></div></section>';
    return h;
  };
  /* 내 일정: 서버가 있으면 /api/my_tasks(세션별 저장), 없으면 이 브라우저에만 */
  function myTasks() { return (window.EXPO_API && EXPO_API.on) ? (SRV.my || []) : (S.myTasks || []); }
  function dayItems(key) {
    var L = [];
    myTasks().forEach(function (x) { if (x.date === key) L.push({ t: x.title, c: 'mine', id: x.id }); });
    D.tasks.forEach(function (t) { if (t.due === key) L.push({ t: t.title, c: S.done[t.id] ? 'done' : 'task' }); });
    D.calendarEvents.forEach(function (c) { if (c.date === key) L.push({ t: c.title, c: c.who }); });
    return L;
  }
  function dayPopHtml(key) {
    var p = key.split('-'), dw = '일월화수목금토'.charAt(new Date(key + 'T00:00:00').getDay()), L = dayItems(key);
    var lbl = { mine: '내 일정', task: '우리 할 일', done: '완료', host: '주최사', coex: '코엑스', site: '현장', bad: '마감 임박' };
    return '<div class="pop-h"><b>' + (+p[1]) + '월 ' + (+p[2]) + '일 (' + dw + ')</b><button class="icon-btn" data-act="popclose" aria-label="닫기">' + ic('x') + '</button></div>'
      + '<div class="pop-list">' + (L.length ? L.map(function (e) { return '<div class="sum-row"><i class="sdot ev-dot ' + e.c + '"></i><span class="sum-t">' + esc(e.t) + '</span><span class="muted" style="font-size:11.5px">' + (lbl[e.c] || '') + '</span>' + (e.c === 'mine' ? '<button class="icon-btn sm" data-mydel="' + esc(String(e.id)) + '" data-day="' + key + '" aria-label="' + esc(e.t) + ' 삭제" title="삭제">' + ic('x', ' width="14" height="14"') + '</button>' : '') + '</div>'; }).join('') : '<p class="muted" style="font-size:13px;margin:4px 0">이 날은 일정이 없어요.</p>') + '</div>'
      + myTaskForm(key);
  }
  function myTaskForm(key) {
    return '<form class="my-form" id="my-form"><label class="sr" for="my-title">내 일정</label><input id="my-date" type="date" value="' + esc(key || D.today) + '" aria-label="날짜"><input id="my-title" maxlength="80" placeholder="예: 부스 그래픽 시안 확인" autocomplete="off"><button class="btn primary sm" type="submit">추가</button></form>'
      + '<p class="muted" style="font-size:11.5px;margin:6px 0 0">' + ((window.EXPO_API && EXPO_API.on) ? '서버에 저장돼 다른 기기에서도 보여요.' : '서버가 없어 이 브라우저에만 저장돼요.') + ' 공식 마감·제출 상태와는 따로 관리돼요.</p>';
  }
  function addMyTask(date, title) {
    if (window.EXPO_API && EXPO_API.on) return EXPO_API.addMyTask(date, title).then(function (r) { SRV.my = r.items; });
    S.myTasks = (S.myTasks || []).concat([{ id: 'l' + Date.now(), date: date, title: title }]); save(); return Promise.resolve();
  }
  function delMyTask(id) {
    if (window.EXPO_API && EXPO_API.on) return EXPO_API.delMyTask(id).then(function (r) { SRV.my = r.items; });
    S.myTasks = (S.myTasks || []).filter(function (x) { return String(x.id) !== String(id); }); save(); return Promise.resolve();
  }
  function calMonth() { var p = (D.today || '2026-11-05').split('-'); return [+p[0], +p[1] - 1]; }
  /* 남은 할 일 요약 창: 마감 빠른 순 5건, 상세는 세부 일정표 */
  function todoPopHtml() {
    var open = D.tasks.filter(function (t) { return !S.done[t.id]; }).sort(function (a, b) { return (a.due || '9') < (b.due || '9') ? -1 : 1; });
    var nConf = open.filter(function (t) { return !t.due; }).length;
    return '<div class="pop-h"><b>미완료 할 일 ' + open.length + '건</b><button class="icon-btn" data-act="popclose" aria-label="닫기">' + ic('x') + '</button></div>'
      + '<div class="todo-sum">' + STAGES.map(function (sg) { var n = open.filter(function (t) { return stageOf(t) === sg.k; }).length; return '<span class="stg-chip ' + sg.k + '">' + ic(sg.icon, ' width="13" height="13"') + sg.t + ' <b class="tnum">' + n + '</b></span>'; }).join('') + '</div>'
      + '<div class="pop-list">' + (open.length ? open.slice(0, 6).map(function (t) { return '<div class="sum-row"><span class="sum-t">' + esc(t.title) + '</span>' + (t.due ? '<span class="tnum muted" style="font-size:12px">' + md(t.due) + '</span>' : '') + ddayHtml(t.due) + '</div>'; }).join('') : '<p class="muted" style="font-size:13px;margin:6px 0">남은 할 일이 없어요.</p>') + '</div>'
      + (nConf ? '<p class="muted" style="font-size:12px;margin:6px 0 0">\'마감 확인 필요\' ' + nConf + '건은 문서마다 날짜가 달라 사무국 확인 전까지 날짜를 고르지 않았어요.</p>' : '')
      + '<button class="btn primary sm" data-go="schedule" style="margin-top:10px;width:100%;justify-content:center">상세 내용 보기 · 세부 일정표 →</button>';
  }
  function calLegend() { return '<div class="legend" style="margin-top:10px"><span><i class="lg-mine"></i>내 일정</span><span><i style="background:var(--accent-weak)"></i>우리 회사</span><span><i style="background:var(--bad-weak)"></i>마감 임박</span><span><i style="background:var(--info-weak)"></i>주최사</span><span><i style="background:var(--ok-weak)"></i>코엑스</span></div>'; }
  function xpBtn(label) { return '<button type="button" class="xp" data-xp="1" aria-expanded="false"><span class="t-title">' + label + '</span>' + ic('chev', ' width="14" height="14"') + '</button>'; }
  function kpi(href, l, v, small, sub, ratio, ai) {
    return '<a class="card kpi" href="' + href + '"><span class="k-l">' + l + (ai ? ' <span class="tag">AI</span>' : '') + '</span><span class="k-v">' + v + ' <small>' + small + '</small></span>'
      + (ratio != null ? '<div class="bar-track"><div class="bar-fill" style="width:' + Math.round(ratio * 100) + '%"></div></div>' : '') + '<span class="k-s">' + sub + '</span></a>';
  }
  var VIEWS_home;

  /* ---------- 화면: 참가 신청 준비 (신청 전 모드) ---------- */
  function viewApply() {
    var e = ex(), items = D.preChecklist, req = items.filter(function (i) { return i.req; });
    var reqDone = req.filter(function (i) { return S.pre[i.id]; }).length, all = reqDone === req.length;
    var h = '<div class="page-h"><div><h1>참가 신청 준비</h1><p>' + esc(e.name) + ' · 신청 마감 ' + md(e.applyDue) + ' ' + ddayHtml(e.applyDue).replace('class="dday', 'class="dday') + '</p></div>'
      + '<button class="btn primary" id="apply-submit"' + (all ? '' : ' disabled style="opacity:.5;cursor:not-allowed"') + '>' + ic('send') + '신청서 제출</button></div>';
    h += '<section class="hero" style="padding:24px 20px"><h1 style="font-size:19px">신청 전에도 물어볼 수 있어요</h1>' + composerHtml('home-q', '예) Hall A 화물출입구 높이가 어떻게 돼?')
      + '<div class="follow" style="justify-content:center"><button data-q="Hall A 분할 사용 가능해?">Hall A 분할 사용 가능해?</button><button data-q="코엑스 정기대관 절차 알려줘">정기대관 절차</button><button data-q="Hall A 화물출입구 크기는?">Hall A 화물출입구</button></div></section>';
    h += '<section class="grid g-main"><div class="card"><div class="card-h"><h2>신청 서류 체크리스트</h2><span class="muted tnum">필수 ' + reqDone + ' / ' + req.length + '</span></div><div class="card-b"><div class="bar-track" style="margin-bottom:8px"><div class="bar-fill" style="width:' + Math.round(reqDone / req.length * 100) + '%"></div></div>'
      + items.map(function (i) {
        return '<label class="todo' + (S.pre[i.id] ? ' done' : '') + '"><input type="checkbox" id="pre-' + i.id + '" data-pre="' + i.id + '"' + (S.pre[i.id] ? ' checked' : '') + '><div class="tx"><div class="t-title">' + esc(i.title) + ' ' + (i.req ? '<span class="pill acc">필수</span>' : '<span class="pill">선택</span>') + '</div><div class="t-desc">' + esc(i.desc) + '</div><div style="margin-top:6px">' + cite(i.src) + '</div></div></label>';
      }).join('') + (all ? '' : '<p class="muted" style="font-size:12.5px;margin:10px 0 0">필수 항목을 모두 체크하면 신청서를 제출할 수 있어요.</p>') + '</div></div>'
      + '<div class="card"><div class="card-h"><h2>신청 마감 캘린더</h2></div><div class="card-b" style="display:flex;flex-direction:column;gap:10px">'
      + D.preCalendar.map(function (c) { return '<div style="display:flex;gap:12px;align-items:center"><div class="tnum" style="font-weight:700;width:44px">' + md(c.date) + '</div><div style="flex:1">' + esc(c.title) + '</div>' + ddayHtml(c.date) + '</div>'; }).join('')
      + '<div class="verdict" style="margin-top:6px">' + ic('map', ' width="18" height="18" style="color:var(--accent);flex:none;margin-top:2px"') + '<div><b>희망 위치를 고르기 전에 Hall A 도면을 보세요</b><div class="t-desc">A1~A4 구역은 각 2,592㎡입니다. 분할 대관 가능 여부는 확인이 필요해요.</div><a class="link-row" href="#halls">Hall A 도면 →</a></div></div></div></div></section>';
    return h;
  }

  /* ---------- 화면: 세부 일정표 ---------- */
  function viewSchedule() {
    var list = D.tasks.slice().sort(function (a, b) { return a.due < b.due ? -1 : 1; });
    var open = list.filter(function (t) { return !S.done[t.id]; });
    if (schedFilter === 'mine') open = open.filter(function (t) { return t.owner === D.user.name; });
    if (schedFilter === 'week') open = open.filter(function (t) { return days(t.due) <= 7; });
    var done = list.filter(function (t) { return S.done[t.id]; });
    var openAll = list.filter(function (t) { return !S.done[t.id]; });
    var h = '<div class="page-h"><div><h1>세부 일정표</h1><p>체크하면 대시보드에 바로 반영돼요. 항목을 누르면 세부 내용이 열려요.</p></div><a class="btn sm" href="#home">' + ic('cal', ' width="15" height="15"') + '달력은 대시보드에서</a></div>'
      + utabs([['all', '전체', openAll.length], ['mine', '내 할 일', openAll.filter(function (t) { return t.owner === D.user.name; }).length], ['week', '7일 내 마감', openAll.filter(function (t) { return days(t.due) <= 7; }).length]], schedFilter, 'sf');
    h += '<section><div class="card"><div class="card-h"><h2>체크리스트</h2><span class="muted tnum">' + done.length + ' / ' + list.length + ' 완료</span></div><div class="card-b">'
      + stageCards(open, done)
      + '<div class="nav-h" style="padding-left:0">완료 ' + done.length + '</div>' + done.map(todoRow).join('') + '</div></div></section>';
    return h;
  }
  /* 2026-11-10 팀 결정(Q8-a): 할 일을 준비 단계 3개로 묶어 색 박스로 보여준다. 단계는 제출 항목 id로 정한다(서버 rules의 item id). */
  var STAGES = [
    { k: 'apply', t: '참가신청 마감', icon: 'send', phase: '참가신청 마감', ids: ['apply', 'deposit'], re: /참가신청|신청서 제출|계약금/ },
    { k: 'fac', t: '부대시설·잔금', icon: 'plug', phase: '부대시설·잔금', ids: ['balance', 'facility', 'overtime'], re: /잔금|부대시설|전기|급배수|인터넷|시간 외/ },
    { k: 'docs', t: '서류·점검', icon: 'doc', phase: '서류·점검', ids: null, re: null }
  ];
  function stageOf(t) {
    var id = String(t.id || '').replace(/^srv-/, '');
    for (var i = 0; i < 2; i++) { var s = STAGES[i]; if (s.ids.indexOf(id) >= 0 || (!t.srv && s.re.test(t.title || ''))) return s.k; }
    return 'docs';
  }
  /* 2026-11-10 사용자 요청: 단계 박스를 Library 출처 탭처럼 카드 3개로. 카드를 누르면 그 단계 체크리스트가 아래로 펼쳐지고,
     「접기」나 같은 카드를 다시 누르면 카드만 남는다. 넓은 화면은 카드 줄 아래, 좁은 화면(한 줄씩)은 누른 카드 바로 아래에 펼친다 */
  var schStage = null;
  function stageCards(open, done) {
    var sel = STAGES.filter(function (sg) { return sg.k === schStage; })[0];
    var h = '<div class="stg-cards">' + STAGES.map(function (sg, i) {
      var n = open.filter(function (t) { return stageOf(t) === sg.k; }).length, d = done.filter(function (t) { return stageOf(t) === sg.k; }).length;
      var ph = (ex().phases || []).filter(function (p) { return p.name === sg.phase; })[0], on = sg.k === schStage;
      return '<button class="stg-card ' + sg.k + (on ? ' on' : '') + '" data-stg="' + sg.k + '" aria-expanded="' + on + '" aria-controls="stg-panel" style="order:' + (i * 2 + 1) + '">'
        + '<span class="stg-ic">' + ic(sg.icon, ' width="16" height="16"') + '</span>'
        + '<span class="stg-tx"><b>' + sg.t + '</b><small>' + (ph ? esc(ph.date) + (ph.state === 'now' ? ' · 지금 단계' : ph.state === 'done' ? ' · 지난 단계' : '') : '준비 단계') + '</small></span>'
        + '<span class="stg-cnt"><b class="tnum">' + n + '</b><small>남음' + (d ? ' · 완료 ' + d : '') + '</small></span>'
        + '<span class="stg-chev">' + ic('chev', ' width="16" height="16"') + '</span></button>';
    }).join('');
    if (sel) {
      var i = STAGES.indexOf(sel), items = open.filter(function (t) { return stageOf(t) === sel.k; });
      h += '<section id="stg-panel" class="stg-panel ' + sel.k + '" style="--mo:' + (i * 2 + 2) + '" aria-label="' + sel.t + ' 체크리스트">'
        + '<div class="stg-ph"><b>' + sel.t + '</b><span class="stg-n tnum">' + items.length + '건</span><button class="btn sm ghost" data-stg="" aria-label="' + sel.t + ' 체크리스트 접기">접기<span class="stg-up">' + ic('chev', ' width="14" height="14"') + '</span></button></div>'
        + (items.length ? items.map(todoRow).join('') : '<p class="muted" style="font-size:12.5px;margin:10px 4px">' + (open.length ? '이 단계의 남은 할 일이 없어요.' : '조건에 맞는 할 일이 없어요. 모두 끝냈거나 다른 담당자의 일이에요.') + '</p>') + '</section>';
    }
    return h + '</div>' + (sel ? '' : '<p class="muted stg-hint">카드를 누르면 그 단계의 체크리스트가 펼쳐져요.</p>');
  }
  function stageBox(sg, open) {
    var ph = (ex().phases || []).filter(function (p) { return p.name === sg.phase; })[0];
    return '<section class="stg-box ' + sg.k + '"><div class="stg-h"><span class="stg-ic">' + ic(sg.icon, ' width="16" height="16"') + '</span><b>' + sg.t + '</b>' + (ph ? '<span class="tnum muted" style="font-size:12px">' + esc(ph.date) + (ph.state === 'now' ? ' · 지금 단계' : ph.state === 'done' ? ' · 지난 단계' : '') + '</span>' : '') + '<span class="stg-n tnum">' + open.length + '건</span></div>'
      + (open.length ? open.map(todoRow).join('') : '<p class="muted" style="font-size:12.5px;margin:8px 4px">이 단계의 남은 할 일이 없어요.</p>') + '</section>';
  }
  function todoRow(t) {
    var d = !!S.done[t.id];
    return '<div class="todo xpbox' + (d ? ' done' : '') + '"><input type="checkbox" id="task-' + t.id + '" data-task="' + t.id + '"' + (d ? ' checked' : '') + ' aria-label="' + esc(t.title) + ' 완료"><div class="tx">' + xpBtn(esc(t.title) + (t.badge === 'rejected' && !d ? ' <span class="pill bad">반려</span>' : t.badge === 'conflict' ? ' <span class="pill warn">마감 문서마다 다름</span>' : t.badge === 'ask' ? ' <span class="pill">조건 확인</span>' : t.badge === 'level' ? ' <span class="pill warn">필수 여부 확인</span>' : '') /* [SERVER] */) + '<div class="xp-more"><div class="t-desc">' + esc(t.desc) + '</div>' + (t.src ? '<div style="margin-top:6px">' + cite(t.src) + '</div>' : '') + '</div></div>'
      + '<div class="side-meta"><span class="tnum">' + md(t.due) + ' · ' + esc(t.owner) + '</span>' + ddayHtml(t.due, d) + '</div></div>';
  }
  function calendar(y, m) {
    var first = new Date(y, m, 1), start = first.getDay(), dim = new Date(y, m + 1, 0).getDate();
    var ev = {};
    D.tasks.forEach(function (t) { if (!t.due) return; /* [SERVER] 마감 충돌은 달력에 찍지 않는다 */ (ev[t.due] = ev[t.due] || []).push({ t: t.title, c: S.done[t.id] ? 'done' : days(t.due) <= 1 ? 'bad' : '' }); });
    D.calendarEvents.forEach(function (c) { (ev[c.date] = ev[c.date] || []).push({ t: c.title, c: c.who }); });
    myTasks().forEach(function (x) { (ev[x.date] = ev[x.date] || []).unshift({ t: x.title, c: 'mine' }); });   /* 2026-11-10: 사용자가 넣은 내 일정 */
    var h = '<div class="cal">' + '일월화수목금토'.split('').map(function (d) { return '<div class="dow">' + d + '</div>'; }).join('');
    for (var i = 0; i < start; i++) h += '<div class="out"></div>';
    for (var d = 1; d <= dim; d++) {
      var key = y + '-' + String(m + 1).padStart(2, '0') + '-' + String(d).padStart(2, '0');
      var L = ev[key] || [];
      h += '<div class="cday' + (key === D.today ? ' today' : '') + '" data-day="' + key + '" role="button" tabindex="0" aria-label="' + (m + 1) + '월 ' + d + '일 일정 ' + L.length + '건 · 눌러서 보기·추가"><span class="d">' + d + '</span>' + L.slice(0, 3).map(function (e) { return '<span class="ev ' + (e.c === 'done' ? '' : e.c) + '" title="' + esc(e.t) + '"' + (e.c === 'done' ? ' style="opacity:.5;text-decoration:line-through"' : '') + '>' + esc(e.t) + '</span>'; }).join('') + (L.length > 3 ? '<span class="ev-more">+' + (L.length - 3) + '건</span>' : '') + '</div>';
    }
    var rest = (7 - (start + dim) % 7) % 7; for (i = 0; i < rest; i++) h += '<div class="out"></div>';
    return h + '</div>';
  }

  /* ---------- 화면: 제출·신청 관리 ---------- */
  function viewSubmissions() {
    var rows = D.submissions.map(function (s) { return Object.assign({}, s, { st: S.sub[s.id] }); });
    var counts = { all: rows.length, required: rows.filter(function (r) { return r.req === 'required' || (r.req === 'cond' && S.cond[r.cond]); }).length, cond: rows.filter(function (r) { return r.req === 'cond'; }).length, rejected: rows.filter(function (r) { return r.st === 'rejected'; }).length, done: rows.filter(function (r) { return r.st === 'approved' || r.st === 'submitted'; }).length };
    var shown = rows.filter(function (r) {
      if (subFilter === 'required') return r.req === 'required' || (r.req === 'cond' && S.cond[r.cond]);
      if (subFilter === 'cond') return r.req === 'cond';
      if (subFilter === 'rejected') return r.st === 'rejected';
      if (subFilter === 'done') return r.st === 'approved' || r.st === 'submitted';
      return true;
    });
    var h = '<div class="page-h"><div><h1>제출·신청 관리</h1><p>주최사·코엑스에 낼 서류와 기술지원 신청을 한 곳에서 관리해요.</p></div><div class="row"><button class="btn" data-act="inquiry">' + ic('chat') + '주최사에 문의</button><button class="btn" data-act="forms">' + ic('doc') + '양식 일괄 받기</button><button class="btn primary" data-go="check">' + ic('check') + 'AI 사전 점검</button></div></div>';
    var reqRows = rows.filter(function (r) { return r.req === 'required' || (r.req === 'cond' && S.cond[r.cond]); }), reqDoneN = reqRows.filter(function (r) { return r.st === 'approved' || r.st === 'submitted'; }).length;
    var inRev = reqAll().filter(function (r) { var st = reqState(r).stage; return r.co === '㈜한빛로보틱스' && (st === 'org' || st === 'op'); }).length;
    var soon = rows.filter(function (r) { return !(r.st === 'approved' || r.st === 'submitted') && r.st !== 'na' && days(r.due) <= 7; }).length;
    h += kstrip([{ l: '필수 완료', v: reqDoneN + '/' + reqRows.length, c: 'acc' }, { l: '검토 중', v: inRev, u: '건', c: 'info' }, { l: '반려', v: counts.rejected, u: '건', c: 'bad' }, { l: '7일 내 마감', v: soon, u: '건', c: 'warn' }], '<span class="muted" style="font-size:12px">참가사 제출 → 주최사 검토 → 운영사 승인</span>');
    h += utabs([['all', '전체', counts.all], ['required', '우리 부스 필수', counts.required], ['cond', '조건부', counts.cond], ['rejected', '반려', counts.rejected], ['done', '완료', counts.done]], subFilter, 'subf');
    if (!shown.length) return h + '<div class="card">' + emptyState('check', '이 탭에 해당하는 서류가 없어요', subFilter === 'rejected' ? '반려된 서류가 없어요. 이대로 마감까지 가면 돼요.' : '다른 탭을 골라 보세요.', ['<button class="btn sm" data-subf="all">전체 보기</button>']) + '</div>';
    h += '<div class="card"><div class="table-wrap"><table class="stack"><thead><tr><th>서류 / 신청</th><th>구분</th><th>제출처</th><th>근거</th><th>마감</th><th>상태</th><th></th></tr></thead><tbody>'
      + shown.map(function (s) {
        var reqLbl = s.req === 'required' ? '<span class="pill acc">필수</span>' : S.cond[s.cond] ? '<span class="pill acc">필수(조건)</span>' : '<span class="pill">선택</span>';
        var st = s.req === 'cond' && !S.cond[s.cond] ? 'na' : (s.st === 'na' ? 'todo' : s.st);
        var rq = reqAll().filter(function (r) { return r.id === s.id; })[0], rst = rq ? reqState(rq) : null, rjReason = rst && rst.stage === 'rejected' && rst.reason ? rst.reason : s.reject;
        var act = st === 'rejected' ? '<div class="row" style="flex-wrap:nowrap"><button class="btn sm primary" data-precheck="' + s.id + '">수정본 점검</button><button class="btn sm" data-upload="' + s.id + '">재제출</button></div>' : st === 'draft' ? '<button class="btn sm" data-precheck="' + s.id + '">AI 점검</button>' : st === 'todo' ? '<button class="btn sm" data-upload="' + s.id + '">' + ic('upload') + '업로드</button>' : st === 'na' ? '<span class="muted" style="font-size:12px">해당 없음</span>' : '<button class="btn sm ghost" data-act="view">' + esc(s.file || '보기') + '</button>';
        return '<tr><td><div class="t-title">' + esc(s.title) + '</div><div class="t-desc">' + esc(s.desc) + '</div>' + (rst && st !== 'na' ? '<div style="margin-top:6px">' + chainHtml(rst) + '</div>' : '') + (st === 'rejected' ? '<div class="reject"><b>반려 사유 · ' + (rst && rst.by === 'op' ? '운영사' : '주최사') + (rst && S.req[s.id] ? '' : ' · ' + s.rejectDate) + '</b> ' + esc(rjReason) + '</div>' : '') + '</td>'
          + '<td data-l="구분">' + reqLbl + '</td><td data-l="제출처" style="font-size:12.5px">' + esc(s.to) + '</td><td data-l="근거">' + cite(s.src) + '</td><td data-l="마감" class="tnum" style="white-space:nowrap">' + md(s.due) + '<br>' + ddayHtml(s.due, st === 'approved' || st === 'submitted' || st === 'na') + '</td><td data-l="상태">' + statusPill(st) + '</td><td>' + act + '</td></tr>';
      }).join('') + '</tbody></table></div></div>'
      + '<p class="muted" style="font-size:12.5px;margin:0">조건부 서류는 <a href="#check">AI 사전 점검 › 조건별 필수 판정</a>의 답에 따라 필수 여부가 바뀌어요.</p>';
    return h;
  }

  /* ---------- 화면: AI 사전 점검 (제출 전 점검 + 조건별 필수 판정) ---------- */
  /* [SERVER] Library: 분류·검색 상태 */
  var LIB = { summary: null, category: '', q: '', docs: null, busy: false, contacts: null, partners: null, pcat: '', pq: '' };   /* partners: 협력업체 리스트(2026-11-16) */
  function loadLib() {
    if (!(window.EXPO_API && EXPO_API.on)) return;
    LIB.busy = true;
    var o = { category: LIB.category || null, q: LIB.q || null };
    var seq = LIB.seq = (LIB.seq || 0) + 1;   /* 2026-11-16: 늦게 온 예전 검색 결과가 새 결과를 덮지 않게 */
    Promise.all([LIB.summary ? Promise.resolve(LIB.summary) : EXPO_API.library(), EXPO_API.docs(o), EXPO_API.docsCoex(o)]).then(function (r) {
      if (seq !== LIB.seq) return;
      LIB.summary = r[0]; var ids = {}; LIB.docs = r[1].concat(r[2]).filter(function (d) { if (ids[d.doc_id]) return false; ids[d.doc_id] = 1; return true; }); LIB.busy = false;
      if (LIB.q) { LIB.docs = LIB.docs.map(function (d, i) { return [d.match ? 1 : 0, i, d]; }).sort(function (a, b) { return a[0] - b[0] || a[1] - b[1]; }).map(function (x) { return x[2]; }); } /* 제목·주제가 맞는 문서(행사·코엑스 모두)를 본문 검색 결과보다 앞에 */
      if (route() === 'library') { var hadId = document.activeElement && /^lib-g?q$/.test(document.activeElement.id || '') ? document.activeElement.id : '', had = !!hadId; render(); if (had) { var el = $('#' + hadId); if (el) { el.focus(); el.setSelectionRange(el.value.length, el.value.length); } } }
    }).catch(function () { if (seq !== LIB.seq) return; LIB.busy = false; LIB.docs = []; if (route() === 'library') render(); });
  }
  /* [SERVER] ② 조건별 필수 판정 + ① 제출 전 점검 — 서버 /api/judge, /api/checklist */
  var SRV = { judge: null, check: null, busy: false, err: null, notices: null, my: [] };
  function srvCondInput(c) {
    var v = S.srvCond[c.cond_key];
    if (c.type === 'enum') return '<select data-scond="' + c.cond_key + '"><option value="">모름</option>' + (c.options || []).map(function (o) { return '<option' + (v === o ? ' selected' : '') + '>' + esc(o) + '</option>'; }).join('') + '</select>';
    if (c.type === 'number') return '<input type="number" min="0" step="0.5" style="width:84px" data-scond="' + c.cond_key + '" value="' + (v == null ? '' : v) + '" placeholder="kW">';
    return '<span class="yn" role="group"><button data-scond="' + c.cond_key + '" data-v="1" class="' + (v === true ? 'on' : '') + '">예</button><button data-scond="' + c.cond_key + '" data-v="0" class="' + (v === false ? 'on' : '') + '">아니오</button><button data-scond="' + c.cond_key + '" data-v="" class="' + (v == null ? 'on' : '') + '">모름</button></span>';
  }
  function runJudge() {
    SRV.busy = true; SRV.err = null; render();
    var cond = {}; Object.keys(S.srvCond).forEach(function (k) { if (S.srvCond[k] != null && S.srvCond[k] !== '') cond[k] = S.srvCond[k]; });
    EXPO_API.setProfile(cond).catch(function () {});  // 조건을 서버에도 저장(세션별)
    Promise.all([EXPO_API.judge(cond, D.today), EXPO_API.checklist(cond, D.today)]).then(function (r) {
      SRV.judge = r[0]; SRV.check = r[1]; SRV.busy = false;
      D.tasks = EXPO_API.mapTasks(r[1].items); checkStep = 'result'; save(); render(); window.scrollTo(0, 0); toast('팀 DB 규칙으로 판정했어요 · 필수 ' + r[0].summary.required + '건, 추가 질문 ' + r[0].summary.pending + '건');
    }).catch(function (e) { SRV.busy = false; SRV.err = e.message + (e.detail && e.detail.errors ? ' — ' + e.detail.errors.map(function (x) { return x.key + ': ' + x.reason; }).join(', ') : ''); render(); });
  }
  /* 2026-11-10 팀 결정(Q9·Q10): AI 사전 점검을 2단계로.
     1단계 조건별 필수 판정 = "우리 부스에 이 서류가 필요한가?" (조건 답하기 → 필수/조건부/확인 필요/추가 질문)
     2단계 제출 전 점검 = "필요한 서류를 언제까지·어디에·얼마에?" + 규칙 리스크(마감 임박·지남, 문서마다 다른 마감, 필수 여부 확인, 조건 미입력, 독립부스 전기)
     서류 파일 내용 검증은 하지 않는다(팀 결정안 7: MVP 범위 밖). */
  var checkStep = null;
  function checkRisks(ck) {
    var R = [], it = ck.items || [], cond = S.srvCond || {};
    var past = it.filter(function (i) { return i.days_left != null && i.days_left < 0 && !S.done['srv-' + i.id]; });
    var soon = it.filter(function (i) { return i.days_left != null && i.days_left >= 0 && i.days_left <= 7 && !S.done['srv-' + i.id]; });
    var conf = it.filter(function (i) { return i.deadline && i.deadline.candidates; });
    var lvl = it.filter(function (i) { return i.judgement === '필수 여부 확인 필요'; });
    var ask = it.filter(function (i) { return i.judgement === '추가 질문'; });
    if (cond.booth === '독립' && !(+cond.power_kw >= 1)) R.push({ lv: 'high', t: '독립부스는 기본 전력이 없어요', d: '최소 1kW 이상 전기 신청이 필요해요. 1단계에서 추가 전기(kW)를 넣어 주세요.', go: 'cond' });
    if (past.length) R.push({ lv: 'high', t: '마감이 지난 항목 ' + past.length + '건', d: past.map(function (i) { return i.name; }).join(', ') + ' · 늦은 제출이 되는지 사무국에 확인하세요.' });
    if (soon.length) R.push({ lv: 'high', t: '7일 안에 마감 ' + soon.length + '건', d: soon.map(function (i) { return i.name + ' (' + (i.dday || '') + ')'; }).join(', ') });
    if (conf.length) R.push({ lv: 'mid', t: '마감이 문서마다 다른 항목 ' + conf.length + '건', d: conf.map(function (i) { return i.name; }).join(', ') + ' · 날짜를 고르지 않았어요. 사무국 확인 전에는 가장 이른 날짜에 맞춰 준비하세요.' });
    if (lvl.length) R.push({ lv: 'mid', t: '필수 여부가 문서마다 다른 항목 ' + lvl.length + '건', d: lvl.map(function (i) { return i.name; }).join(', ') });
    if (ask.length) R.push({ lv: 'info', t: '조건을 답하지 않아 정해지지 않은 항목 ' + ask.length + '건', d: '1단계에서 답하면 필요한지 바로 정해져요.', go: 'cond' });
    return R;
  }
  function viewCheckServer() {
    var conds = EXPO_API.conditions || [], j = SRV.judge, ck = SRV.check;
    var step = checkStep || (j ? 'result' : 'cond');
    var answered = conds.filter(function (c) { var v = S.srvCond[c.cond_key]; return v != null && v !== ''; }).length;
    var h = '<div class="page-h"><div><h1>AI 사전 점검 <span class="pill acc">팀 DB</span></h1><p>조건을 답하면 우리 부스에 필요한 서류를 규칙으로 정하고, 그 서류의 마감·제출처·참고 견적과 놓치기 쉬운 위험을 보여줘요. 모르는 조건은 짐작하지 않아요.</p></div></div>';
    h += '<div class="steps2" role="tablist" aria-label="점검 단계"><button role="tab" data-cstep="cond" aria-selected="' + (step === 'cond') + '" class="' + (step === 'cond' ? 'on' : '') + '"><span class="sn">1</span><span><b>조건별 필수 판정</b><small>우리 부스에 이 서류가 필요한가? · 답한 조건 ' + answered + '/' + conds.length + '</small></span></button>'
      + '<span class="steps2-arrow" aria-hidden="true">→</span><button role="tab" data-cstep="result" aria-selected="' + (step === 'result') + '" class="' + (step === 'result' ? 'on' : '') + '"' + (ck ? '' : ' disabled') + '><span class="sn">2</span><span><b>제출 전 점검</b><small>언제까지·어디에·얼마에? + 위험 표시</small></span></button></div>';
    if (step === 'cond') {
      h += '<section class="card"><div class="card-h"><h2>1. 우리 부스 조건 답하기</h2><span class="tag">규칙 · ' + esc(ex().short) + '</span></div><div class="card-b">'
        + '<p class="muted" style="margin:0 0 6px;font-size:12.5px">아는 것만 답하세요. \'모름\'으로 두면 그 서류는 \'추가 질문\'으로 남고, 짐작해서 필수로 정하지 않아요.</p><div class="q-grid">'
        + conds.map(function (c) { return '<div class="q-row"><span style="font-size:13.5px">' + esc(c.label) + (c.help ? ' <span class="muted" style="font-size:12px">' + esc(c.help) + '</span>' : '') + '</span>' + srvCondInput(c) + '</div>'; }).join('') + '</div>'
        + '<div class="row" style="margin-top:12px"><button class="btn primary" data-act="judge"' + (SRV.busy ? ' disabled' : '') + '>' + ic('check') + (SRV.busy ? '판정 중…' : '판정하고 결과 보기 →') + '</button>' + (SRV.err ? '<span class="pill bad">' + esc(SRV.err) + '</span>' : '') + '</div></div></section>';
      return h;
    }
    if (!ck) return h + '<div class="card">' + emptyState('check', '아직 결과가 없어요', '1단계에서 조건을 답하고 판정해 주세요.', ['<button class="btn sm primary" data-cstep="cond">조건 답하기</button>']) + '</div>';
    var risks = checkRisks(ck);
    h += '<section class="card"><div class="card-h"><h2>놓치기 쉬운 위험 ' + risks.length + '건</h2><span class="tag">규칙</span></div><div class="card-b" style="display:flex;flex-direction:column;gap:8px">'
      + (risks.length ? risks.map(function (r) { return '<div class="risk ' + r.lv + '">' + ic(r.lv === 'info' ? 'check' : 'alert', ' width="18" height="18"') + '<div style="flex:1;min-width:0"><b>' + esc(r.t) + '</b><div class="t-desc">' + esc(r.d) + '</div></div>' + (r.go ? '<button class="btn sm" data-cstep="' + r.go + '">조건 답하기</button>' : '') + '</div>'; }).join('') : '<p class="muted" style="font-size:13px;margin:0">지금 조건으로는 눈에 띄는 위험이 없어요.</p>')
      + '<p class="muted" style="font-size:12px;margin:2px 0 0">EMS 제출 상태는 연동되지 않아 모든 항목이 \'제출 여부 확인 필요\'예요. 서류 파일의 내용 검사는 하지 않아요.</p></div></section>';
    var order = { '필수': 0, '조건부 필수(해당)': 1, '필수 여부 확인 필요': 2, '추가 질문': 3, '선택': 4 };
    var items = ck.items.filter(function (i) { return i.judgement !== '해당 없음'; }).slice().sort(function (a, b) { return (order[a.judgement] == null ? 9 : order[a.judgement]) - (order[b.judgement] == null ? 9 : order[b.judgement]); });
    var jcls = function (jv) { return jv === '필수' || jv === '조건부 필수(해당)' ? 'acc' : jv === '필수 여부 확인 필요' ? 'warn' : ''; };
    h += '<section class="card"><div class="card-h"><h2>필요한 서류 ' + items.length + '건</h2><span class="muted" style="font-size:12.5px">필수 ' + ck.summary.required + ' · 확인 필요 ' + (ck.summary.level_conflicts || 0) + ' · 추가 질문 ' + ck.summary.pending + (ck.summary.not_applicable ? ' · 해당 없음 ' + ck.summary.not_applicable : '') + '</span></div><div class="table-wrap"><table class="stack chk-t"><thead><tr><th>서류</th><th>판정</th><th>마감</th><th>제출처</th><th>서식·근거</th></tr></thead><tbody>'
      + items.map(function (i) { var dl = i.deadline || {};
        return '<tr><td><b>' + esc(i.name) + '</b><div class="muted" style="font-size:12px">' + esc(i.role || '') + '</div></td><td data-l="판정"><span class="pill ' + jcls(i.judgement) + '">' + esc(i.judgement) + '</span></td>'
          + '<td data-l="마감" class="tnum" style="font-size:12.5px">' + (dl.candidates ? '<span class="dday soon">문서마다 다름</span><div class="muted">' + esc(dl.candidates.join(' / ')) + '</div>' : dl.date ? esc(dl.raw || dl.date) + '<div>' + ddayHtml(dl.date, S.done['srv-' + i.id]) + '</div>' : '<span class="muted">표기 없음</span>') + '</td>'
          + '<td data-l="제출처" style="font-size:12.5px">' + esc(i.where || '—') + '</td>'
          + '<td data-l="서식·근거"><div class="row" style="gap:4px">' + (i.forms && i.forms.length ? '<span class="pill">서식 ' + i.forms.length + '</span>' : '') + (i.evidence || []).slice(0, 2).map(function (ev2, k) { return cite({ srv: { doc_id: ev2.doc_id, title: ev2.title, page: ev2.loc, quote: ev2.quote } }, String(k + 1)); }).join('') + '</div></td></tr>';
      }).join('') + '</tbody></table></div></section>';
    var est = ck.estimate || { lines: [], total: 0, missing: [] };
    h += '<section class="grid g-2"><div class="card"><div class="card-h"><h2>참고 견적</h2><span class="muted" style="font-size:12px">공식 단가 · VAT 별도</span></div><div class="card-b">' + (est.lines.length ? '<table class="conf-t"><tbody>' + est.lines.map(function (l) { return '<tr><td>' + esc(l.name) + '</td><td class="tnum" style="text-align:right">' + l.amount.toLocaleString() + '원</td></tr>'; }).join('') + '<tr><td><b>합계</b></td><td class="tnum" style="text-align:right"><b>' + est.total.toLocaleString() + '원</b></td></tr></tbody></table>' : '<p class="muted" style="font-size:12.5px;margin:0">전기·인터넷·급배수 조건을 넣으면 참고 견적이 나와요.</p>') + (est.missing && est.missing.length ? '<p class="muted" style="font-size:12px">단가 미확인: ' + esc(est.missing.join(', ')) + '</p>' : '') + '<p class="muted" style="font-size:12px;margin:8px 0 0">실제 청구는 사무국 인보이스 기준이에요.</p></div></div>'
      + '<div class="card"><div class="card-h"><h2>관련 서식</h2></div><div class="card-b" style="display:flex;flex-direction:column;gap:6px">' + (ck.items.filter(function (i) { return i.forms && i.forms.length && i.judgement !== '해당 없음'; }).map(function (i) { return '<div class="t-desc"><b>' + esc(i.name) + '</b> · ' + i.forms.map(function (f) { return esc(f.name) + (f.fields ? ' (기재 항목 ' + f.fields.length + '개)' : ''); }).join(', ') + '</div>'; }).join('') || '<p class="muted" style="font-size:12.5px;margin:0">연결된 서식이 없어요.</p>') + '</div></div></section>';
    h += '<div class="row"><button class="btn" data-cstep="cond">← 조건 다시 답하기</button><a class="btn" href="#schedule">세부 일정표에서 챙기기 →</a></div>';
    return h;
  }
  function viewCheck() {
    if (window.EXPO_API && EXPO_API.on) return viewCheckServer(); /* [SERVER] */
    var pc = D.precheck[checkSel], sub = D.submissions.filter(function (s) { return s.id === checkSel; })[0];
    var pct = Math.round(pc.score / pc.total * 100);
    var needed = D.conditions.filter(function (c) { return S.cond[c.id]; });
    var h = '<div class="page-h"><div><h1>AI 사전 점검</h1><p>EMS나 주최사에 내기 전에, 규정 기준으로 빠진 항목과 우리 부스에 필요한 서류를 먼저 확인해요.</p></div></div>';
    h += '<section class="grid g-2"><div class="card"><div class="card-h"><h2>① 제출 전 점검</h2><div class="filters">' + Object.keys(D.precheck).map(function (k) { var s = D.submissions.filter(function (x) { return x.id === k; })[0]; return '<button data-chk="' + k + '" class="' + (k === checkSel ? 'on' : '') + '">' + esc(s.title.replace(/\s*\(.*\)/, '')) + '</button>'; }).join('') + '</div></div><div class="card-b" style="display:flex;flex-direction:column;gap:14px">'
      + '<div class="drop">' + ic('doc', ' width="22" height="22" style="color:var(--accent)"') + '<div style="flex:1;min-width:0"><b class="mono">' + esc(pc.file) + '</b><div class="t-desc">' + esc(sub.title) + ' · 데모 파일</div></div><button class="btn sm" data-act="reupload">' + ic('upload') + '다른 파일</button></div>'
      + '<div style="display:flex;gap:14px;align-items:center"><div class="score-ring" style="--p:' + pct + '"><span>' + pc.score + '/' + pc.total + '</span></div><div><b>' + (pc.score === pc.total ? '제출해도 좋아요' : '고칠 항목 ' + pc.items.filter(function (i) { return i.ok !== true; }).length + '개가 있어요') + '</b><div class="t-desc">점검 기준: ' + esc(sub.src ? srcLabel(sub.src) : '') + ' · 반려 이력 · 홀 규격</div></div></div><div>'
      + pc.items.map(function (i) { var cls = i.ok === true ? 'ok' : i.ok === 'warn' ? 'warn' : 'no'; return '<div class="check-item"><span class="ck ' + cls + '">' + (i.ok === true ? '✓' : i.ok === 'warn' ? '!' : '✕') + '</span><div style="flex:1;min-width:0"><div style="font-size:13.5px">' + esc(i.text) + '</div>' + (i.src ? '<div style="margin-top:4px">' + cite(i.src) + '</div>' : '') + '</div></div>'; }).join('')
      + '</div><div class="row"><button class="btn primary" data-q="' + (checkSel === 'sub-layout' ? '도면 반려 사유 고치려면?' : '전기 신청서에 뭐가 빠졌어?') + '">' + ic('spark') + 'AI에게 고치는 법 묻기</button><button class="btn" data-act="report">점검 결과 공유용 요약</button></div></div></div>';
    h += '<div class="card"><div class="card-h"><h2>② 조건별 필수 판정</h2><span class="tag">규칙 + AI 설명</span></div><div class="card-b"><p class="muted" style="margin:0 0 6px;font-size:12.5px">우리 부스 계획에 맞게 답하면 필요한 서류가 바로 정해져요. 판정은 규칙으로, 설명은 AI가 맡습니다.</p>'
      + D.conditions.map(function (c) { var v = S.cond[c.id]; return '<div class="q-row"><span style="font-size:13.5px">' + esc(c.q) + '</span><span class="yn" role="group"><button data-cond="' + c.id + '" data-v="1" class="' + (v ? 'on' : '') + '">예</button><button data-cond="' + c.id + '" data-v="0" class="' + (!v ? 'on' : '') + '">아니오</button></span></div>'; }).join('')
      + '<div class="nav-h" style="padding-left:0">판정 결과 · 추가로 필요한 서류 ' + needed.length + '건</div><div style="display:flex;flex-direction:column;gap:8px">'
      + (needed.length ? needed.map(function (c) { var s = D.submissions.filter(function (x) { return x.cond === c.id; })[0]; return '<div class="verdict need"><span class="ck ok" style="background:var(--accent);color:var(--on-accent)">+</span><div style="flex:1;min-width:0"><b>' + esc(s.title) + '</b><div class="t-desc">' + esc(c.yes) + ' 마감 ' + md(s.due) + '</div><div style="margin-top:4px">' + cite(s.src) + '</div></div></div>'; }).join('') : '<div class="verdict">조건부 서류는 필요 없어요. 기본 필수 서류만 챙기면 됩니다.</div>')
      + '</div></div></div></section>';
    return h;
  }

  /* ---------- 화면: Library ---------- */
  /* 2026-11-10 팀 결정(Q12-a·Q14-a): Library는 출처로 먼저 나눈다(소싱인마켓 2026 공식 자료 / 코엑스 규정·안내).
     원문·문서·도면·연락처는 그 안의 종류 필터. 자료는 역할과 상관없이 같고, 처음 열리는 출처 탭과 추천 자료만 역할마다 다르다. */
  var libSrc = null;
  var LIB_REC = { exhibitor: [/참가기업 매뉴얼/, /EMS 매뉴얼/, /공식 FAQ/], organizer: [/주요일정|주요 일정/, /참가기업 매뉴얼/, /공지/], operator: [/이용 ?안내서/, /시설운영규정/, /비상|안전/] };
  /* 2026-11-16: Library '목록'에서만 숨기는 문서(지우지 않음 — 챗봇 답·근거 창·전체 검색에는 그대로 나온다)
     - ALL: 겹치는 판본, 홍보·지난 사례 등 참가 준비와 거리가 먼 문서
     - EX: 주최자용이거나 C홀과 무관한 코엑스 자료 → 참가사 Library에서만 숨김(주최사·운영사는 그대로)
     - PKG: '참가업체 마케팅 지원 패키지' 한 묶음으로 모아 보여주는 업체별 문서(+첨부 파일) */
  var LIB_HIDE_ALL = ['sourcing2026-att-ems-manual-2026-variant-form', 'team-sim2026-pdf-ems-manual', 'sourcing2026-att-brochure-2026-en', 'sourcing2026-att-result-report-2025', 'sourcing2026-att-sponsorship-2026', 'sourcing2026-web-sub-07',
    'sourcing2026-manual-49', 'sourcing2026-manual-50', 'sourcing2026-manual-51', 'sourcing2026-manual-27', 'hp2026-show-goods', 'hp2026-sub-17', 'sourcing2026-manual-12',
    'sourcing2026-manual-13', 'coex-web-facilities-information', 'coex-web-parking-information', 'coex-floor-diagrams-2d',
    'sourcing2026-manual-17', 'sourcing2026-att-coex-designated-firms-2026', 'coex-table-cooperative-firms'];   /* 협력업체는 '협력업체 리스트'(등록업체 현황) 한 곳에서 본다 */   /* coex-floor-diagrams-2d: 그림 없이 글로만 풀어 쓴 설명 + 3층 그림이 잘못 모인 덜 끝난 자료 */   /* 2026-11-18: 영상 링크뿐인 쪽 · 'COEX 웹 지식'과 같은 쪽을 한 번 더 모은 수집본 */
  var LIB_HIDE_EX = ['seoul-mice-esg-guideline', 'coex-eco-friendly-event-guide', 'coex-media-gate-manual', 'coex-venue-guide-2025', 'coex-hall-rental-rates-2026', 'coex-construction-safety-training',
    'coex-lease-procedure', 'coex-rental-inquiry'   /* 2026-11-18: 홀(Hall A·B·D·더플라츠) 자료는 참가사에게도 전부 보이게 */
    ];   /* 2026-11-18: 도면은 세 역할 모두 전부 보이게(참가사 숨김에서 뺌) */
  var LIB_PKG = [['sourcing2026-manual-28'], ['sourcing2026-manual-29'], ['sourcing2026-manual-30', 'sourcing2026-att-emi-performance-service'], ['sourcing2026-manual-31'], ['sourcing2026-manual-34'],
    ['sourcing2026-manual-35', 'sourcing2026-att-goodplan-furniture-rental'], ['sourcing2026-manual-36'], ['sourcing2026-manual-37'], ['sourcing2026-manual-38']];
  /* 2026-11-16(4차): 큰 항목 → 작은 항목 묶음. 참가기업 매뉴얼의 실제 구조(Section → 하위 페이지, 수집 원본의 parent 관계)와 공식 홈페이지 쪽들을 그대로 묶는다.
     num: 카드에 순번 표시 · sort: 가나다순(없으면 적은 순서 = 매뉴얼 순서) */
  var M = function (n) { return ['sourcing2026-manual-' + n]; }, W = function (n) { return ['sourcing2026-web-' + n]; }, H = function (n) { return ['hp2026-' + n]; };
  var LIB_GROUPS = [
    { id: 'sec1', title: '주요 체크리스트', note: '참가기업 매뉴얼 Section 1', items: [M('19'), M('20'), M('21'), M('04'), M('32'), M('22'), M('02'), M('33')] },
    { id: 'sec2', title: '각종신청 및 이용안내', note: '참가기업 매뉴얼 Section 2', items: [M('23'), M('03')] },
    { id: 'sec3', title: '장치공사 및 전시품 반/출입', note: '참가기업 매뉴얼 Section 3', items: [M('24'), M('25'), M('26')] },
    { id: 'pkg', title: '참가업체 마케팅 지원 패키지', note: '참가기업 매뉴얼 Section 4', index: 'sourcing2026-manual-12', num: true, sort: true, items: LIB_PKG },
    { id: 'sec6', title: '참가업체 프로모션 가이드', note: '참가기업 매뉴얼 Section 6', items: [M('39'), M('40')] },
    { id: 'sec7', title: '선적/운송/통관', note: '참가기업 매뉴얼 Section 7', items: [M('41'), M('42'), M('43'), M('44'), M('45')] },
    { id: 'sec8', title: '교통 · 주차 안내', note: '참가기업 매뉴얼 Section 8', items: [M('46'), M('47')] },
    { id: 'cal', title: '전시회 일정 캘린더', note: '참가기업 매뉴얼 · 사전등록일 · 장치공사일 · 전시일 · 철거일', items: [M('05'), M('06'), M('07'), M('08')] },
    { id: 'hp', title: '공식 홈페이지', note: 'sourcinginmarket.co.kr 쪽별 수집본', num: true, items: [H('home'), W('sub-01'), W('sub-02'), H('sub-14'), W('sub-03'), H('sub-13'), W('sub-15'), H('sub-18'), H('sub-05'), H('sub-08'), W('sub-09'), W('sub-10'), W('sub-11'), W('sub-16'), H('product-directories'), H('booth-events'), H('souring-story'), W('notices'), H('board-136')] }
  ];
  var LIB_PKG_SET = {}; LIB_GROUPS.forEach(function (G) { G.items.forEach(function (g) { g.forEach(function (id) { LIB_PKG_SET[id] = G.id; }); }); });
  /* 2026-11-18: 그림을 봐야 이해되는 문서(부스 매뉴얼 5종 · EMS 매뉴얼)는 원문 PDF의 쪽 그림을 같이 보여 준다(img/pages/<dir>/pNN.webp) */
  var LIB_DWG_EXTRA = [{"title": "Hall A 하우스조명", "facility": "Hall A", "img": "img/dwg/hall-a-light.webp"}, {"title": "Hall B 하우스조명", "facility": "Hall B", "img": "img/dwg/hall-b-light.webp"}, {"title": "Hall B 천장 배너걸이 배치도 (1F Hall B 천정도)", "facility": "Hall B", "img": "img/dwg/sign-b-banner.webp"}, {"title": "Hall C 하우스조명", "facility": "Hall C", "img": "img/dwg/hall-c-light.webp"}, {"title": "Hall D 평면도 (면적 표시)", "facility": "Hall D", "img": "img/dwg/hall-d-plan.webp"}, {"title": "Hall D 배너걸이 위치 1", "facility": "Hall D", "img": "img/dwg/hall-d-batten-1.webp"}, {"title": "Hall D 배너걸이 위치 2", "facility": "Hall D", "img": "img/dwg/hall-d-batten-2.webp"}, {"title": "전시장 부스 배치 시 기본 도면 — 1층 (Hall A, B)", "facility": "1층", "img": "img/dwg/booth-base-1f.webp"}, {"title": "전시장 부스 배치 시 기본 도면 — 3층 (Hall C, D)", "facility": "3층", "img": "img/dwg/booth-base-3f.webp"}, {"title": "부대시설 위치 도면 — Hall A", "facility": "Hall A", "img": "img/dwg/facility-map-1.webp"}, {"title": "부대시설 위치 도면 — Hall B", "facility": "Hall B", "img": "img/dwg/facility-map-2.webp"}, {"title": "부대시설 위치 도면 — Hall C", "facility": "Hall C", "img": "img/dwg/facility-map-3.webp"}, {"title": "부대시설 위치 도면 — Hall D", "facility": "Hall D", "img": "img/dwg/facility-map-4.webp"}, {"title": "1층 전체평면도", "facility": "1층", "img": "img/dwg/floor-1f.webp"}, {"title": "3층 전체평면도", "facility": "3층", "img": "img/dwg/floor-3f.webp"}, {"title": "화물차량 동선 안내도면 (로딩덕 진입)", "facility": "공통", "img": "img/dwg/truck-route.webp"}, {"title": "VIP 동선 안내도면", "facility": "공통", "img": "img/dwg/vip-route.webp"}];
  /* 2026-11-22: 도면 칩·검색에도 새 도면 17장이 나오게 DOCS에 넣고, 그림이 없던 구버전 도면 2장(C홀 2018, 플라츠홀 2010)에 원본 그림을 붙인다 */
  (function () { var have = {}, fix = { 'coex-dwg-hall-c-manual-2018': 'img/dwg/hall-c-manual-2018.webp', 'coex-dwg-the-platz-floor-2010': 'img/dwg/the-platz-2010.webp' };
    DOCS.forEach(function (x) { have[x.id] = 1; if (x.ds === 'dwg' && !x.img && fix[x.id]) x.img = fix[x.id]; });
    LIB_DWG_EXTRA.forEach(function (x) { var id = 'x-dwg-' + x.img.split('/').pop().replace('.webp', ''); if (!have[id]) DOCS.push({ id: id, ds: 'dwg', title: x.title, facility: x.facility, img: x.img, type: '도면 그림', year: '', url: '', date: '2026-11-18', status: 'drawing_only', extra: true }); }); })();
  /* 2026-11-22: 코엑스 웹 문서(홀 상세·주차·편의시설 등) 조각을 화면에서만 항목·표·목록으로 나눠 보여 준다.
     글자·숫자는 그대로 두고 줄만 나눈다. 챗봇이 읽는 글(KB_CHUNKS.text)은 바꾸지 않는다. */
  function kbSplit(t, sep) { var out = [], depth = 0, cur = '';            /* 괄호 안의 구분자는 자르지 않는다 */
    for (var i = 0; i < t.length; i++) { var ch = t[i];
      if (ch === '(' || ch === '[') depth++; else if ((ch === ')' || ch === ']') && depth) depth--;
      if (!depth && t.substr(i, sep.length) === sep) { out.push(cur); cur = ''; i += sep.length - 1; continue; }
      cur += ch; }
    out.push(cur); return out.map(function (x) { return x.trim(); }).filter(Boolean); }
  function kbLink(t) {                                                    /* esc 된 글에서 주소를 누를 수 있게 */
    return t.replace(/([^\s(]+\.(?:pdf|dwg|jpg|png))\s*\((https?:\/\/[^\s)]+)\)/g, function (m, n, u) { return '<a href="' + u + '" target="_blank" rel="noopener">' + n + ' ↗</a>'; })
      .replace(/(^|[\s:])(https?:\/\/[^\s<]+?)([.,;]?)(?=\s|$)/g, function (m, pre, u, tail) { var l = u.replace(/^https?:\/\//, '').split('?')[0].replace(/\/$/, ''), seg = l.split('/').pop();
        try { seg = decodeURIComponent(seg); } catch (e) {}
        return pre + '<a href="' + u + '" target="_blank" rel="noopener">' + esc(l.indexOf('/') < 0 ? l : seg) + ' ↗</a>' + tail; }); }
  function kbVal(v) { var e = function (x) { return kbLink(esc(x)); };
    if ((v.match(/ → /g) || []).length >= 2 && /^(\d\)|0?1 )/.test(v)) return '<ol class="kb-ol">' + v.split(/ → (?=0?\d[) ])/).map(function (x) { return '<li>' + e(x.replace(/^0?\d\)?\s*/, '')) + '</li>'; }).join('') + '</ol>';
    var sl = kbSplit(v, ' / '); if (sl.length >= 3 && sl.every(function (x) { return x.length < 30; })) return '<span class="kb-chips">' + sl.map(function (x) { return '<span>' + e(x) + '</span>'; }).join('') + '</span>';
    var cs = kbSplit(v, ', ');
    if (cs.length >= 3) { var sub = []; var colon = /\s:\s|:\s/; cs.forEach(function (x) { if (sub.length && !colon.test(x) && colon.test(sub[sub.length - 1])) sub[sub.length - 1] += ', ' + x; else sub.push(x); });   /* 'X : a, b, c'는 한 줄로 */
      var grouped = sub.length < cs.length, longs = cs.every(function (x) { return x.length > 12; });
      if (!grouped && cs.length >= 6 && cs.every(function (x) { return x.length <= 24; })) return '<span class="kb-chips">' + cs.map(function (x) { return '<span>' + e(x) + '</span>'; }).join('') + '</span>';   /* 짧은 항목이 많으면 칩 */
      if ((grouped && sub.length >= 3) || (!grouped && (cs.length >= 4 || longs))) return '<ul class="kb-ul">' + sub.map(function (x) { return '<li>' + e(x) + '</li>'; }).join('') + '</ul>'; }
    return e(v); }
  function kbTable(body) { var tail = '', mt = body.match(/\.\s+([가-힣][^.]*(바랍니다|참조|참고)[^.]*\.?)$/);   /* 표 끝에 붙은 안내 문장은 표 아래로 */
    if (mt) { tail = '<p class="muted" style="font-size:12.5px;margin-top:6px">' + esc(mt[1]) + '</p>'; body = body.slice(0, mt.index); }
    var cells1 = kbSplit(body.replace(/\.\s*$/, ''), ', '), hd = /^(구분|\*?[^ ,]*\([^)]*\))\s+(.+)$/;
    if (cells1.length >= 4 && !/ \/ 구분 /.test(body) && cells1.every(function (x) { return hd.test(x); }) && cells1.filter(function (x) { return /^구분 /.test(x); }).length === 1)   /* 줄이 하나뿐인 표 → 항목 */
      return '<div class="kb-kv">' + cells1.map(function (x) { var q = x.match(hd); return '<div class="kb-k">' + esc(q[1]) + '</div><div class="kb-v">' + esc(q[2]) + '</div>'; }).join('') + '</div>' + tail;
    var rows = kbSplit(body.replace(/\.\s*$/, ''), ' / ').map(function (r) { return kbSplit(r, ', '); });
    if (rows.length < 2) return ''; var n = rows[0].length; if (n < 3 || !rows.every(function (r) { return r.length === n; })) return '';
    var head = [], vals = rows.map(function () { return []; });
    for (var j = 0; j < n; j++) { var col = rows.map(function (r) { return r[j]; }), pre = col[0];
      col.forEach(function (x) { while (x.indexOf(pre) !== 0) pre = pre.slice(0, -1); });
      var k = pre === col[0] && col.every(function (x) { return x === pre; }) ? pre.lastIndexOf(' ') : pre.lastIndexOf(' ');
      if (k <= 0) return ''; var h = col[0].slice(0, k); head.push(h); col.forEach(function (x, i) { vals[i].push(x.slice(k + 1) || '–'); }); }
    return '<div class="kb-tw"><table class="kb-tbl"><tr>' + head.map(function (h) { return '<th>' + esc(h) + '</th>'; }).join('') + '</tr>' + vals.map(function (r) { return '<tr>' + r.map(function (v) { return '<td>' + esc(v) + '</td>'; }).join('') + '</tr>'; }).join('') + '</table></div>' + tail; }
  function kbHallList(body) {                                              /* '1F Hall A: 규모 …, 수용능력 …, 주요용도 … / 1F Hall B: …' → 표 */
    if (!/^\d+F [^:]{1,30}: 규모 /.test(body)) return '';
    var tail = '', mt = body.match(/\.\s+([^.]*참조\.?)$/); if (mt) { tail = mt[1]; body = body.slice(0, mt.index); }
    var keys = ['규모', '수용능력', '주요용도'], rows = body.replace(/\.\s*$/, '').split(/ \/ (?=\d+F )/).map(function (r) {
      var m = r.match(/^([^:]+):\s*(.+)$/); if (!m) return null; var v = {}, cur = null;
      kbSplit(m[2], ', ').forEach(function (x) { var k = keys.filter(function (kk) { return x.indexOf(kk + ' ') === 0; })[0];
        if (k) { cur = k; v[k] = x.slice(k.length + 1); } else if (cur) v[cur] += ', ' + x; });
      return [m[1]].concat(keys.map(function (k) { return v[k] || '–'; })); });
    if (rows.some(function (r) { return !r; })) return '';
    return '<div class="kb-tw"><table class="kb-tbl kb-wrap"><tr><th>홀</th>' + keys.map(function (k) { return '<th>' + k + '</th>'; }).join('') + '</tr>'
      + rows.map(function (r) { return '<tr>' + r.map(function (x, i) { return i ? '<td>' + esc(x) + '</td>' : '<td><b>' + esc(x) + '</b></td>'; }).join('') + '</tr>'; }).join('') + '</table></div>'
      + (tail ? '<p class="muted" style="font-size:12.5px;margin-top:6px">' + esc(tail) + '</p>' : ''); }
  function kbFmt(c, lineMode) { var t = String(c.text || ''), note = '';   /* lineMode: 도면 판독 글 — 문장마다 한 줄 */
    var mi = t.search(/\s*\[(검증 메모|확인 필요)\]/); if (mi >= 0) { note = t.slice(mi).trim(); t = t.slice(0, mi).trim(); }
    var m = t.match(/^(코엑스[^.]{0,70}?(?: > [^.]*)?(?:표|\))?)\.\s+/); var body = t;
    if (m && (m[1].indexOf(' > ') >= 0 || /표$/.test(m[1]) || /^코엑스 [^.]*(개요|도면 및 레이아웃)/.test(m[1]))) body = t.slice(m[0].length);
    var html = kbHallList(body) || kbTable(body);
    if (!html) { var segs = kbSplit(body, '; ');
      segs = segs.reduce(function (a, x) { return a.concat(kbSplit(x, '. ')); }, []);   /* '; '로 나눈 뒤 문장('. ')으로도 나눈다 */
      var kv = /^([^:：(]{1,26}(?:\([^)]{0,20}\))?)\s*[:：]\s*(.+)$/;
      var nKv = segs.filter(function (x) { return kv.test(x) && !/^https?$/.test(x.split(':')[0]); }).length;
      if (nKv >= 2 || (lineMode && segs.length >= 2) || (segs.length === 1 && kv.test(segs[0]) && (segs[0].match(/ → /g) || []).length >= 2)) html = '<div class="kb-kv">' + segs.map(function (x) { var q = x.replace(/\.$/, '').match(kv);
          return q && !/^https?$/.test(q[1]) ? '<div class="kb-k">' + esc(q[1]) + '</div><div class="kb-v">' + kbVal(q[2]) + '</div>' : '<div class="kb-full">' + kbLink(hl(x.replace(/\.$/, ''))) + '</div>'; }).join('') + '</div>';   /* 줄글 문장은 쉼표에서 자르지 않는다 */
      else if (segs.length >= 3 && /도면|레이아웃|첨부/.test(c.sec || '')) html = '<ul class="kb-ul">' + segs.map(function (x) { return '<li>' + kbLink(esc(x.replace(/\.$/, ''))) + '</li>'; }).join('') + '</ul>';
      else html = '<p>' + kbLink(esc(body)) + '</p>'; }
    return html + (note ? '<div class="kb-note">' + hl(note) + '</div>' : ''); }
  /* 홀 상세(웹) 문서를 열면 그 홀과 그 층의 도면 그림을 함께 보여 준다 */
  var HALL_DWG = { 'coex-hall-a': ['Hall A', '1층'], 'coex-hall-b': ['Hall B', '1층'], 'coex-hall-c': ['Hall C', '3층'], 'coex-hall-d': ['Hall D', '3층'], 'coex-hall-the-platz': ['The PLATZ'] };
  function hallDwgHtml(id) { var f = HALL_DWG[id]; if (!f) return '';
    var g = DOCS.filter(function (x) { return x.ds === 'dwg' && x.img && f.indexOf(x.facility) >= 0; });
    g.sort(function (a, b) { return (a.facility === f[0] ? 0 : 1) - (b.facility === f[0] ? 0 : 1); });
    if (!g.length) return '';
    return '<div class="dv-h" style="margin-top:6px">이 홀의 도면 ' + g.length + '장 <span class="muted" style="font-weight:500">· 누르면 크게 보고 확대·축소할 수 있어요</span></div><div class="hall-dwg">'
      + g.map(function (x) { return '<button type="button" class="hall-dwg-i" data-imgv="' + esc(x.img) + '" data-alt="' + esc(x.title) + '"><img src="' + esc(x.img) + '" alt="' + esc(x.title) + '" loading="lazy"><span>' + esc(x.title) + (x.year ? ' · ' + esc(x.year) : '') + '</span></button>'; }).join('') + '</div>'; }
  var LIB_PAGES = {"sourcing2026-att-booth-manual-alpha-2026": {"dir": "booth-alpha", "n": 9}, "sourcing2026-att-booth-manual-assembly-2026": {"dir": "booth-assembly", "n": 11}, "sourcing2026-att-booth-manual-pixel-2026": {"dir": "booth-pixel", "n": 11}, "sourcing2026-att-booth-manual-premiumA-2026": {"dir": "booth-premium-a", "n": 7}, "sourcing2026-att-booth-manual-premiumB-2026": {"dir": "booth-premium-b", "n": 7}, "sourcing2026-att-ems-manual-2026": {"dir": "ems-manual", "n": 15}, "coex-venue-guide-2025": {"dir": "venue-guide", "n": 23}, "coex-exbox-logistics-manual": {"dir": "exbox", "n": 26, "skip": [18, 25]}, "sourcing2026-att-md-matching-guide-2026": {"dir": "md-guide", "n": 14}, "sourcing2026-att-brochure-2026-ko": {"dir": "brochure-ko", "n": 12}, "sourcing2026-att-parking-kakaot-guide": {"dir": "parking", "n": 6}, "sourcing2026-att-goodplan-furniture-rental": {"dir": "goodplan", "n": 5}, "sourcing2026-att-emi-performance-service": {"dir": "emi", "n": 4}, "coex-exhibition-hall-users-guide": {"dir": "users-guide", "n": 66, "skip": [60]}, "coex-service-partner-manual": {"dir": "service-partner", "n": 39}, "coex-emergency-manual": {"dir": "emergency", "n": 24}, "coex-facility-operation-rules": {"dir": "facility-rules", "n": 15}, "coex-construction-safety-training": {"dir": "safety-training", "n": 42, "skip": [20]}, "coex-eco-friendly-event-guide": {"dir": "eco-guide", "n": 2}, "coex-media-gate-manual": {"dir": "media-gate", "n": 10}, "seoul-mice-esg-guideline": {"dir": "esg", "n": 94}};
  function libPageImg(docId, pg) { var m = LIB_PAGES[docId]; return m && pg >= 1 && pg <= m.n && (m.skip || []).indexOf(pg) < 0 ? 'img/pages/' + m.dir + '/p' + (pg < 10 ? '0' : '') + pg + '.webp' : ''; }
  function libPageThumb(docId, pg, title) { var u = libPageImg(docId, pg); return u ? '<div style="margin-bottom:14px"><div class="muted" style="font-size:12.5px;font-weight:600;margin-bottom:6px">' + pg + '쪽</div><button type="button" class="img-thumb" data-imgv="' + esc(u) + '" data-alt="' + esc(title + ' ' + pg + '쪽') + '"><img src="' + esc(u) + '" alt="' + esc(title + ' ' + pg + '쪽') + '" loading="lazy"></button></div>' : ''; }
  var LIB_TWIN = null;
  function libTwin(d) { if (!LIB_TWIN) { LIB_TWIN = {}; DOCS.forEach(function (x) { if (x.ds === 'web' || x.ds === 'dwg') LIB_TWIN['aisap-' + x.id] = 1; }); } return !!LIB_TWIN[d.doc_id]; }
  function libHidden(d) { var id = String(d.doc_id || d.id || '').replace(/^aisap-/, ''); return LIB_HIDE_ALL.indexOf(id) >= 0 || (S.role === 'exhibitor' && LIB_HIDE_EX.indexOf(id) >= 0); }
  /* 묶음 안 업체 한 줄 설명: 그 문서 본문의 첫 문장을 그대로 가져온다(지어내지 않음) */
  function libPkgDesc(id) {
    LIB.pkgDesc = LIB.pkgDesc || {};
    if (LIB.pkgDesc[id] === undefined) { LIB.pkgDesc[id] = '';
      EXPO_API.document(id).then(function (r) { var pv = String(((r.chunks || [])[0] || {}).preview || '').split('\n').map(function (l) { return l.trim(); }).filter(function (l) { return l.length >= 12 && /[가-힣]/.test(l) && !/^\[/.test(l) && !/\(로고\)/.test(l) && !/^[|#■]/.test(l); })[0] || '';
        LIB.pkgDesc[id] = pv; if (pv && route() === 'library') render(); }).catch(function () {}); }
    return LIB.pkgDesc[id];
  }
  /* 묶음은 목록 안의 한 줄(다른 문서와 같은 상자 안, 같은 간격). 누르면 오른쪽 창에 작은 항목이 카드로 나뉘어 있고,
     카드를 누르면 그 문서의 원문이 바로 보인다(openSrvDoc의 bodyInline) — 본문 안의 주소·바로가기는 새 탭으로 열린다 */
  function libGroupDocs(G) {
    var by = {}; (EXPO_API.documents || []).forEach(function (d) { by[d.doc_id] = d; });
    var L = G.items.filter(function (g) { return by[g[0]]; }).map(function (g) { return g.map(function (id) { return by[id]; }).filter(Boolean); });
    return G.sort ? L.sort(function (a, b) { return libTitle(a[0].title).localeCompare(libTitle(b[0].title), 'ko'); }) : L;
  }
  function libGroupTitle(d) { return libTitle(d.title).replace(/^공식 홈페이지 · /, '').replace(/\s*-\s*소싱인마켓 2026$/, '').replace(d.event_id !== EXPO_API.event && d.event_id !== 'coex' && d.event_id !== 'foodweek2026' ? /\s*공식 FAQ$/ : /$^/, ''); }
  /* shown: 지금 목록에 있는 문서들 → 그 문서가 든 묶음만 한 줄씩 */
  function libGroupRows(shown, card) {
    var has = {}; shown.forEach(function (d) { if (LIB_PKG_SET[d.doc_id]) has[LIB_PKG_SET[d.doc_id]] = 1; });
    return LIB_GROUPS.filter(function (G) { return has[G.id]; }).map(function (G) {
      var n = libGroupDocs(G).length; if (!n) return '';
      return card ? '<button class="doc" data-lgrp="' + G.id + '"><span class="kind">묶음 · ' + esc(ex().short) + '</span><b>' + esc(G.title) + '</b><p>' + esc(G.note) + '</p><span class="row"><span class="pill acc">문서 ' + n + '개</span></span></button>'
        : '<button type="button" class="lrow" data-lgrp="' + G.id + '"><span class="lrow-k f">묶음</span><span class="lrow-t"><b>' + esc(G.title) + '</b><small>' + esc(G.note) + '</small></span><span class="lrow-m">문서 ' + n + '개</span><span class="lrow-m">' + esc(ex().short) + '</span><span class="lrow-o">' + ic('chev', ' width="14" height="14"') + '</span></button>';
    }).join('');
  }
  function openGroup(id) {
    var G = libAllGroups().filter(function (x) { return x.id === id; })[0]; if (!G) return;
    var L = libGroupDocs(G), idx = G.index ? (EXPO_API.documents || []).filter(function (x) { return x.doc_id === G.index; })[0] : null;
    var h = '<div class="drawer-h"><div><div class="row"><span class="pill acc">' + esc(G.scope || ex().short + ' 공식 자료') + '</span><span class="pill">' + esc(G.note.split(' · ')[0]) + '</span></div><h2 style="font-size:17px;margin-top:8px">' + esc(G.title) + '</h2></div><button class="icon-btn" data-act="close" aria-label="닫기">' + ic('x') + '</button></div><div class="drawer-b dv-doc">'
      + '<section><div class="dv-h">문서 ' + L.length + '개 <span class="muted" style="font-weight:500">· 누르면 그 문서의 원문이 열려요</span></div><div style="display:flex;flex-direction:column;gap:6px">'
      + L.map(function (g, i) { var d = g[0], ds = libPkgDesc(d.doc_id); return '<button class="src-card" style="text-align:left" data-srvdoc="' + esc(d.doc_id) + '"><div class="h">' + (G.num ? '<span class="tnum muted" style="margin-right:6px">' + (i + 1) + '</span>' : '') + esc(libGroupTitle(d)) + (g.length > 1 ? ' <span class="pill">첨부 ' + esc((g[1].original_ext || '').toUpperCase()) + '</span>' : '') + '</div>' + (ds ? '<div class="q">' + esc(ds) + '</div>' : '') + '</button>'; }).join('')
      + '</div></section>'
      + (idx && /^https?:/.test(idx.source_url || '') ? '<section><div class="dv-h">원문</div><div class="row" style="gap:8px"><a class="btn sm" href="' + esc(String(idx.source_url).split(/\s/)[0]) + '" target="_blank" rel="noopener">출처 페이지 ↗</a></div></section>' : '') + '</div>';
    $('#drawer').innerHTML = h; $('#drawer').hidden = false; $('#scrim').hidden = false; LIB.grpIn = id;
    if (L.some(function (g) { return LIB.pkgDesc && LIB.pkgDesc[g[0].doc_id] === ''; })) setTimeout(function () { if (LIB.grpIn === id && !$('#drawer').hidden && (($('#drawer h2') || {}).textContent || '') === G.title) { var sc = $('#drawer .drawer-b'), y = sc ? sc.scrollTop : 0; openGroup(id); sc = $('#drawer .drawer-b'); if (sc) sc.scrollTop = y; } }, 1100);
  }
  /* 2026-11-16: 목록 보기 방식 — 리스트(기본) / 카드 */
  function libCard(d, sub) {
    var ext = (d.original_ext || '').toUpperCase(), vs = d.validation_status || '', vcls = /2025|지난/.test(vs) ? 'n' : vStatusOk(vs) ? 'ok' : 'warn';
    var u = d.original ? EXPO_API.base + '/api/documents/' + encodeURIComponent(d.doc_id) + '/file' : '';
    var src = d.event_id === 'coex' ? '코엑스 공통' : d.event_id === EXPO_API.event ? ex().short : d.event_id === 'foodweek2026' ? '푸드위크 2026' : '다른 전시회';
    return '<button class="doc" data-srvdoc="' + esc(d.doc_id) + '"><span class="kind">' + esc([ext, d.category, src].filter(Boolean).join(' · ')) + '</span><b>' + esc(libTitle(d.title)) + '</b><p>' + esc(String(sub || '').replace(/\|(\s*-{3,}\s*\|)+/g, ' ').replace(/\s*\|\s*/g, ' · ')) + '</p><span class="row">'
      + (u ? '<span class="pill acc" data-orig="' + esc(u) + '" title="원문 파일을 새 탭에서 열기">원문 ' + esc(ext) + ' 열기 ↗</span>' : '') + '</span></button>';
  }
  function libList(docs, subFn, head) {
    if (!docs.length && !head) return '';
    return LIB.view === 'card' ? '<div class="grid g-3">' + (head || '') + docs.map(function (d) { return libCard(d, subFn ? subFn(d) : ''); }).join('') + '</div>' : '<div class="lrows">' + (head || '') + docs.map(function (d) { return libRow(d, subFn ? subFn(d) : ''); }).join('') + '</div>';
  }
  function libViewTg() { var v = LIB.view === 'card' ? 'card' : 'list'; return '<div class="lib-view" role="group" aria-label="보기 방식"><button type="button" data-lview="card" aria-pressed="' + (v === 'card') + '" class="' + (v === 'card' ? 'on' : '') + '">카드별</button><button type="button" data-lview="list" aria-pressed="' + (v === 'list') + '" class="' + (v === 'list' ? 'on' : '') + '">리스트별</button></div>'; }
  /* '기타' 탭: 이 행사·코엑스가 아닌 자료(푸드위크 2026, 다른 전시회 FAQ)를 따로 모아 둔다 */
  function libEtcGroups() {
    var L = (EXPO_API.documents || []).filter(function (d) { return d.event_id !== EXPO_API.event && d.event_id !== 'coex'; });
    var fw = L.filter(function (d) { return d.event_id === 'foodweek2026'; }), ot = L.filter(function (d) { return d.event_id !== 'foodweek2026'; });
    var G = [];
    if (fw.length) G.push({ id: 'etc-fw', title: '푸드위크 2026', note: '다른 행사 자료 · 공식 FAQ와 부대사용 신청 가이드', scope: '기타 자료', items: fw.map(function (d) { return [d.doc_id]; }) });
    if (ot.length) G.push({ id: 'etc-faq', title: '다른 전시회 공식 FAQ', note: '코엑스에서 열리는 다른 전시회 ' + ot.length + '곳', scope: '기타 자료', num: true, sort: true, items: ot.map(function (d) { return [d.doc_id]; }) });
    G.forEach(function (g) { g.items.forEach(function (it) { LIB_PKG_SET[it[0]] = g.id; }); });
    return G;
  }
  function libAllGroups() { return LIB_GROUPS.concat(libEtcGroups()); }
  function libEtcHtml() {
    var G = libEtcGroups();
    if (!G.length) return '<div class="doc"><p>기타 자료가 없어요.</p></div>';
    var card = LIB.view === 'card';
    return '<p class="muted" style="font-size:12.5px;margin:0">소싱인마켓 2026과 코엑스 공통 자료가 아닌 문서를 따로 모아 둔 곳이에요. 묶음을 누르면 안의 문서가 보여요.</p>'
      + (card ? '<div class="grid g-3">' : '<div class="lrows">') + G.map(function (g) { var n = libGroupDocs(g).length;
        return card ? '<button class="doc" data-lgrp="' + g.id + '"><span class="kind">묶음 · 기타</span><b>' + esc(g.title) + '</b><p>' + esc(g.note) + '</p><span class="row"><span class="pill acc">문서 ' + n + '개</span></span></button>'
          : '<button type="button" class="lrow" data-lgrp="' + g.id + '"><span class="lrow-k f">묶음</span><span class="lrow-t"><b>' + esc(g.title) + '</b><small>' + esc(g.note) + '</small></span><span class="lrow-m">문서 ' + n + '개</span><span class="lrow-m">기타</span><span class="lrow-o">' + ic('chev', ' width="14" height="14"') + '</span></button>'; }).join('') + '</div>';
  }
  function libRecs() {
    var L = (EXPO_API.documents || []).filter(function (d) { return d.event_id === EXPO_API.event || d.event_id === 'coex'; }), out = [];
    (LIB_REC[S.role] || []).forEach(function (re) { var d = L.filter(function (x) { return re.test(x.title) && out.indexOf(x) < 0; })[0]; if (d) out.push(d); });
    return out;
  }
  /* [SERVER] 협력업체 리스트: '전체'에서는 한 장 요약, '협력업체 리스트'를 고르면 업종 고르기 + 검색 + 업체 카드(회사명·전화·홈페이지 — 엑셀에 적힌 값 그대로) */
  function partnersHtml(summary) {
    var P = LIB.partners, head = '협력업체 리스트 <span class="muted" style="font-weight:500;font-size:12.5px">' + esc(P.title || '코엑스 전시장 등록업체') + ' · ' + P.categories.length + '개 업종 ' + P.total + '개사</span>';
    if (summary && LIB.view !== 'card') return '<section style="display:flex;flex-direction:column;gap:10px"><h2 style="font-size:15px">' + head + '</h2><div class="lrows"><button type="button" class="lrow" data-lf="partners"><span class="lrow-k f">XLSX</span><span class="lrow-t"><b>' + esc(P.title || '코엑스 전시장 등록업체') + '</b><small>' + esc(P.categories.slice(0, 6).map(function (c) { return c.category; }).join(' · ')) + ' 등 ' + P.categories.length + '개 업종</small></span><span class="lrow-m">' + P.total + '개사</span><span class="lrow-m">코엑스 공통</span><span class="lrow-o">' + ic('chev', ' width="14" height="14"') + '</span></button></div></section>';
    if (summary) return '<section style="display:flex;flex-direction:column;gap:10px"><h2 style="font-size:15px">' + head + '</h2><div class="grid g-3"><div class="doc"><span class="kind">XLSX · 코엑스 공통</span><b>' + esc(P.title || '코엑스 전시장 등록업체') + '</b><p>'
      + esc(P.categories.slice(0, 6).map(function (c) { return c.category; }).join(' · ')) + ' 등 ' + P.categories.length + '개 업종</p><div class="row"><button class="btn sm" data-lf="partners">업체 목록 보기</button></div></div></div></section>';
    var q = (LIB.pq || '').replace(/\s+/g, '').toLowerCase();
    var L = P.items.filter(function (x) { return (!LIB.pcat || x.category === LIB.pcat) && (!q || (x.company + (x.company_en || '') + (x.phone || '') + (x.homepage || '') + (x.alt || '')).replace(/\s+/g, '').toLowerCase().indexOf(q) >= 0); });
    /* 2026-11-16: 업종 순서는 그대로 두고, 같은 업종 안에서는 회사명 가나다순((주)·㈜·주식회사 같은 머리말은 빼고 비교) */
    var pkey = function (x) { return String(x.company || '').replace(/\(주\)|㈜|주식회사|\(유\)|\(사\)|\(재\)/g, '').replace(/^[\s·\-]+/, '').trim(); };
    var pord = {}; P.categories.forEach(function (c, i) { pord[c.category] = i; });
    L = L.slice().sort(function (a, b) { var d = (pord[a.category] || 0) - (pord[b.category] || 0); return d || pkey(a).localeCompare(pkey(b), 'ko'); });
    var CAP = 90, cut = !LIB.pcat && !q && L.length > CAP;
    var h = '<section style="display:flex;flex-direction:column;gap:10px"><h2 style="font-size:15px">' + head + '</h2>'
      + '<div class="row" style="gap:8px"><div class="composer" style="flex:1;min-width:220px"><input id="part-q" type="search" placeholder="회사명·전화 검색 (예: 전기, 02-743)" value="' + esc(LIB.pq || '') + '" style="font:inherit;font-size:13px;padding:7px 10px;border:1px solid var(--line);border-radius:var(--r-sm);width:100%;background:var(--surface);color:var(--text)"></div></div>'
      + '<div class="filters" role="group" aria-label="업종"><button data-pcat="" class="' + (!LIB.pcat ? 'on' : '') + '">전체 업종<em class="tnum">' + P.total + '</em></button>'
      + P.categories.map(function (c) { return '<button data-pcat="' + esc(c.category) + '" class="' + (LIB.pcat === c.category ? 'on' : '') + '">' + esc(c.category) + '<em class="tnum">' + c.count + '</em></button>'; }).join('') + '</div>'
      + '<p class="muted" style="font-size:12.5px">' + L.length + '개사' + (cut ? ' 중 ' + CAP + '개만 보여요 — 업종을 고르거나 검색하면 모두 볼 수 있어요' : '') + ' · 값은 엑셀에 적힌 그대로예요'
      + ((P.sheet_differences || []).length ? ' · 엑셀 안에서 표기가 다른 업체 ' + P.sheet_differences.length + '곳은 카드에 표시했어요' : '') + '</p>';
    if (!L.length) return h + '<div class="doc"><p>맞는 업체가 없어요. 검색어나 업종을 바꿔 보세요.</p></div></section>';
    return h + (LIB.view === 'card' ? '<div class="grid g-3">' + (cut ? L.slice(0, CAP) : L).map(partCard).join('') + '</div>' : '<div class="lrows">' + (cut ? L.slice(0, CAP) : L).map(partRow).join('') + '</div>') + '</section>';
  }
  function partCard(x) {
      var hp = String(x.homepage || '').trim(), ok = /^(https?:\/\/)?[\w.-]+\.[a-z]{2,}(\/[^\s"'<>]*)?$/i.test(hp), href = ok ? (/^https?:/i.test(hp) ? hp : 'http://' + hp) : '';
      return '<div class="doc"><span class="kind">' + esc(x.category) + ' · ' + esc(x.no) + '</span><b>' + esc(x.company) + '</b><p>' + esc(x.company_en && x.company_en !== x.company ? x.company_en : '') + '</p>'
        + (x.alt ? '<p class="muted" style="font-size:12px">엑셀 \'전체\' 시트 표기: ' + esc(x.alt) + '</p>' : '')
        + '<div class="row">' + (x.phone ? '<span class="mono" style="user-select:all;font-size:13px">' + esc(x.phone) + '</span>' : '<span class="muted" style="font-size:12.5px">전화 없음</span>')
        + (href ? '<a class="btn sm" href="' + esc(href) + '" target="_blank" rel="noopener">홈페이지 ↗</a>' : '') + (x.phone ? '<button class="btn sm" data-copy="' + esc(x.phone) + '">복사</button>' : '') + '</div></div>';
  }
  /* 2026-11-16: Library 목록을 카드 대신 한 줄 목록으로 — [종류] 제목 · 설명 · 출처 · 상태 · 원문. 제목 끝의 .pdf 같은 확장자는 떼고 종류 표시로 뺀다 */
  function libTitle(t) { return String(t || '').replace(/^\d{1,2}_\s*/, '').replace(/\s*\(Sourcing in Market 2026\)/, '').replace(/\.(pdf|hwpx?|xlsx?|docx?|pptx?|zip)\s*(\(다른 판본\))?$/i, function (m, e, v) { return v ? ' ' + v : ''; }).trim(); }
  function libRow(d, sub) {
    var ext = (d.original_ext || '').toUpperCase(), web = d.source_url && /^http/.test(d.source_url);
    var vs = d.validation_status || '', vcls = /2025|지난/.test(vs) ? 'n' : vStatusOk(vs) ? 'ok' : 'warn';
    var u = d.original ? EXPO_API.base + '/api/documents/' + encodeURIComponent(d.doc_id) + '/file' : '';
    return '<button class="lrow" data-srvdoc="' + esc(d.doc_id) + '"><span class="lrow-k' + (ext ? ' f' : '') + '">' + esc(ext || (web ? '웹' : '문서')) + '</span>'
      + '<span class="lrow-t"><b>' + esc(libTitle(d.title)) + '</b>' + (sub ? '<small>' + esc(String(sub).replace(/\|(\s*-{3,}\s*\|)+/g, ' ').replace(/\s*\|\s*/g, ' · ').replace(/^(본문:)\s*·\s*/, '$1 ').replace(/(\s*·\s*){2,}/g, ' · ')) + '</small>' : '') + '</span>'
      + '<span class="lrow-m">' + esc(d.category || '') + '</span><span class="lrow-m">' + esc(d.event_id === 'coex' ? '코엑스 공통' : d.event_id === EXPO_API.event ? ex().short : d.event_id === 'foodweek2026' ? '푸드위크 2026' : '다른 전시회') + '</span>'
      + (u ? '<span class="pill acc lrow-o" data-orig="' + esc(u) + '" title="원문 파일을 새 탭에서 열기">원문 ↗</span>' : '<span class="lrow-o"></span>') + '</button>';
  }
  /* 2026-11-16: 리스트별 보기용 줄 — 협력업체·연락처·코엑스 웹 지식·도면 */
  function partRow(x) {
    var hp = String(x.homepage || '').trim(), ok = /^(https?:\/\/)?[\w.-]+\.[a-z]{2,}(\/[^\s"'<>]*)?$/i.test(hp), href = ok ? (/^https?:/i.test(hp) ? hp : 'http://' + hp) : '';
    return '<div class="lrow lrow-c"><span class="lrow-k tnum">' + esc(x.no) + '</span><span class="lrow-t"><b>' + esc(x.company) + '</b>' + (x.company_en && x.company_en !== x.company ? '<small>' + esc(x.company_en) + '</small>' : '') + '</span><span class="lrow-m">' + esc(x.category) + '</span>'
      + (x.phone ? '<span class="mono lrow-v" style="user-select:all">' + esc(x.phone) + '</span>' : '<span class="lrow-m">전화 없음</span>')
      + '<span class="lrow-b">' + (href ? '<a class="btn sm" href="' + esc(href) + '" target="_blank" rel="noopener">홈페이지 ↗</a>' : '') + (x.phone ? '<button class="btn sm" data-copy="' + esc(x.phone) + '">복사</button>' : '') + '</span></div>';
  }
  function telRow(c) {
    var tp = String(c.topic || '').split(' — ');
    return '<div class="lrow lrow-c"><span class="lrow-k">TEL</span><span class="lrow-t"><b>' + esc(tp[1] || tp[0]) + '</b>' + (tp[1] ? '<small>' + esc(tp[0]) + '</small>' : '') + '</span><span class="lrow-m">' + esc(c.event_scope === 'coex' ? '코엑스 공통' : ex().short) + '</span><span class="mono lrow-v" style="user-select:all">' + esc(c.value_raw) + '</span><span class="lrow-b"><button class="btn sm" data-copy="' + esc(c.value_raw) + '">복사</button></span></div>';
  }
  /* 2026-11-18: 연락처를 큰 범주로 묶고(범주·항목 모두 한글 사전 순) 보여 준다. 범주는 화면 정리용 이름일 뿐, 번호·이름은 DB 값 그대로 */
  function telGroup(c) { var t = String(c.topic || '');
    if (/사무국/.test(t)) return '행사 사무국';
    if (/주차|충전소/.test(t)) return '주차·차량';
    if (/가스|비상|안전|응급|정전|테러|화재|범죄/.test(t)) return '비상·안전';
    if (/인터넷|전화 \/|케이터링|연회|폐기물/.test(t)) return '부대 서비스';
    return '전시장 운영·문의'; }
  function telName(c) { var tp = String(c.topic || '').split(' — '); return tp[1] || tp[0]; }
  function telSorted(list) { return list.slice().sort(function (a, b) { return telName(a).localeCompare(telName(b), 'ko') || String(a.value_raw).localeCompare(String(b.value_raw)); }); }
  function telBuckets(list) { var g = {}; list.forEach(function (c) { var k = telGroup(c); (g[k] = g[k] || []).push(c); });
    return Object.keys(g).sort(function (a, b) { return a.localeCompare(b, 'ko'); }).map(function (k) { return [k, telSorted(g[k])]; }); }
  /* 2026-11-18: 공식 문서의 분류 칩과 같은 모양 — 범주 칩(개수)을 누르면 그 범주의 연락처만 아래 목록에 남는다 */
  function telChips(list) { var bk = telBuckets(list); if (LIB.telCat && !bk.some(function (g) { return g[0] === LIB.telCat; })) LIB.telCat = '';
    return '<div class="filters">' + [['', '전체', list.length]].concat(bk.map(function (g) { return [g[0], g[0], g[1].length]; })).map(function (c) { return '<button data-ltel="' + esc(c[0]) + '" class="' + ((LIB.telCat || '') === c[0] ? 'on' : '') + '">' + esc(c[1]) + '<em class="tnum">' + c[2] + '</em></button>'; }).join('') + '</div>'; }
  function telShown(list) { return telBuckets(list).filter(function (g) { return !LIB.telCat || g[0] === LIB.telCat; }).reduce(function (a, g) { return a.concat(g[1]); }, []); }
  function locRow(d, kind, sub, cat, orig) {
    return '<button class="lrow" data-doc="' + esc(d.id) + '"><span class="lrow-k">' + esc(kind) + '</span><span class="lrow-t"><b>' + esc(d.title) + '</b>' + (sub ? '<small>' + esc(sub) + '</small>' : '') + '</span><span class="lrow-m">' + esc(cat || '') + '</span><span class="lrow-m">' + (kind === 'RAW' ? '이 브라우저' : '코엑스 공통') + '</span>'
      + (orig ? '<span class="pill acc lrow-o" data-orig="' + esc(orig) + '" title="원본 도면 파일 열기">원문 ↗</span>' : '<span class="lrow-o"></span>') + '</button>';
  }
  function telCard(c) {
    var tp = String(c.topic || '').split(' — '), src = { srv: { doc_id: c.doc_id, title: c.ref_title, page: c.loc, quote: c.quote } };
    return '<div class="doc"><span class="kind">TEL · ' + esc(c.event_scope === 'coex' ? '코엑스 공통' : ex().short) + '</span><b>' + esc(tp[1] || tp[0]) + '</b><p>' + esc(tp[1] ? tp[0] : '') + '</p><div class="row"><span class="mono" style="user-select:all;font-size:13px">' + esc(c.value_raw) + '</span><button class="btn sm" data-copy="' + esc(c.value_raw) + '">복사</button>' + '</div></div>';   /* 2026-11-16: '문서마다 다름'·'근거' 표시는 뺌 */
  }
  /* 2026-11-16: 맨 위 검색 한 칸으로 문서(제목·본문)·연락처·협력업체·도면을 한꺼번에 찾는다(출처 탭과 상관없이 전부) */
  function libSearchHtml() {
    var q = LIB.gq, n = q.replace(/\s+/g, '').toLowerCase(), has = function (t) { return String(t || '').replace(/\s+/g, '').toLowerCase().indexOf(n) >= 0; };
    var docs = LIB.docs || [], tel = (LIB.contacts || []).filter(function (c) { return has(c.topic) || has(c.value_raw); });
    var P = LIB.partners && LIB.partners.items ? LIB.partners.items.filter(function (x) { return has(x.company) || has(x.company_en) || has(x.phone) || has(x.category); }) : [];
    var loc = DOCS.filter(function (d) { return (d.ds === 'web' || d.ds === 'dwg') && (has(d.title) || has(d.type) || has(d.facility)); });
    var sec = function (t, c, body) { return '<section style="display:flex;flex-direction:column;gap:10px"><h2 style="font-size:15px">' + t + ' <span class="muted" style="font-weight:500;font-size:12.5px">' + c + '</span></h2>' + body + '</section>'; };
    var h = '<p class="lib-res">‘' + esc(q) + '’ 검색 결과 — 문서 ' + (LIB.busy ? '…' : docs.length) + ' · 연락처 ' + tel.length + ' · 협력업체 ' + P.length + ' · 도면·웹 ' + loc.length + '</p>';
    if (LIB.busy && !docs.length) h += '<p class="muted" style="font-size:12.5px">문서를 찾는 중…</p>';
    if (docs.length) h += sec('문서', docs.length + '건 · 제목이 맞는 문서가 먼저 나와요', '<div class="lrows">' + docs.map(function (d) { return libRow(d, d.match || ''); }).join('') + '</div>');
    if (tel.length) h += sec('연락처', tel.length + '건', (LIB.view === 'card' ? '<div class="grid g-3">' + telSorted(tel).map(telCard).join('') + '</div>' : '<div class="lrows">' + telSorted(tel).map(telRow).join('') + '</div>'));
    if (P.length) h += sec('협력업체', P.length + '개사' + (P.length > 30 ? ' 중 30개만 보여요 — 검색어를 더 적으면 좁혀져요' : ''), (LIB.view === 'card' ? '<div class="grid g-3">' + P.slice(0, 30).map(partCard).join('') + '</div>' : '<div class="lrows">' + P.slice(0, 30).map(partRow).join('') + '</div>'));
    if (loc.length) h += sec('도면·코엑스 웹 지식', loc.length + '건', '<div class="lrows">' + loc.map(function (d) { return '<button class="lrow" data-doc="' + esc(d.id) + '"><span class="lrow-k">' + (d.ds === 'dwg' ? '도면' : '웹') + '</span><span class="lrow-t"><b>' + esc(d.title) + '</b><small>' + esc(d.ds === 'dwg' ? d.facility + ' · ' + d.year : d.type) + '</small></span><span class="lrow-m"></span><span class="lrow-m">코엑스 공통</span><span class="lrow-o"></span></button>'; }).join('') + '</div>');
    if (!LIB.busy && !docs.length && !tel.length && !P.length && !loc.length) h += '<div class="doc"><p>맞는 자료가 없어요. 검색어를 바꿔 보세요.</p></div>';
    return h;
  }
  function viewLibrary() {
    var srvOn = !!(window.EXPO_API && EXPO_API.on);
    if (!libSrc) libSrc = S.role === 'operator' ? 'coex' : 'event';
    var inSrc = function (evId) { return libSrc === 'all' || (libSrc === 'coex' ? evId === 'coex' : evId !== 'coex'); };
    var coexOn = libSrc !== 'event';
    var kb = coexOn ? DOCS.filter(function (d) { return d.ds === 'web' && !libHidden(d); }) : [], dw = coexOn ? DOCS.filter(function (d) { return d.ds === 'dwg' && !libHidden(d); }) : [], rw = libSrc === 'all' ? DOCS.filter(function (d) { return d.ds === 'raw'; }) : [];
    var dbN = srvOn ? (EXPO_API.documents || []).filter(function (d) { return (d.event_id === EXPO_API.event || d.event_id === 'coex') && inSrc(d.event_id) && !libHidden(d) && !libTwin(d); }).length : 0; /* [SERVER] */
    var contacts = coexOn ? D.contacts : [];
    /* [SERVER] 원문 파일(PDF·HWP·DOCX…)이 연결된 문서 — 데모 '안내서·규정' 카드 대신 맨 위에 보여준다. 카드의 「원문 열기 ↗」가 바로 파일을 연다 */
    var og = srvOn ? (EXPO_API.documents || []).filter(function (d) { return d.original && (d.event_id === EXPO_API.event || d.event_id === 'coex') && inSrc(d.event_id) && !libHidden(d) && !LIB_PKG_SET[d.doc_id] && !libTwin(d); }) : [];
    og.sort(function (a, b) { return (a.event_id === 'coex') - (b.event_id === 'coex') || /도면/.test(a.category || '') - /도면/.test(b.category || '') || (a.original_ext !== 'pdf') - (b.original_ext !== 'pdf') || String(a.title).localeCompare(String(b.title), 'ko'); });
    if (srvOn && libFilter === 'guide') libFilter = 'orig';
    var nGuide = srvOn ? 0 : D.guides.length;
    var srvC = srvOn && LIB.contacts && LIB.contacts.length ? LIB.contacts.filter(function (c) { return inSrc(c.event_scope); }) : null, nTel = srvC ? srvC.length : contacts.length;
    var tabs = [['all', '전체', nGuide + kb.length + dw.length + nTel + rw.length + dbN]].concat(og.length ? [['orig', '원문 파일', og.length]] : []).concat(dbN ? [['db', '공식 문서', dbN]] : []).concat(srvOn ? [] : [['guide', '안내서·규정', D.guides.length]]).concat(kb.length ? [['web', 'COEX 웹 지식', kb.length]] : []).concat(dw.length ? [['dwg', '도면', dw.length]] : []).concat(nTel ? [['tel', '연락처', nTel]] : []).concat(rw.length ? [['raw', 'RAW 삽입', rw.length]] : []);
    /* [SERVER] 2026-11-16: 협력업체 리스트(2026년 코엑스 전시장 등록업체, 15개 업종) — 참가사·주최사 화면의 카테고리. 서버(/api/partners)에서 받는다 */
    var showPartners = srvOn && (S.role === 'exhibitor' || S.role === 'organizer');
    if (showPartners && LIB.partners === null) { LIB.partners = false; EXPO_API.partners().then(function (r) { LIB.partners = r; if (route() === 'library') render(); }).catch(function () { LIB.partners = { total: 0, categories: [], items: [], sheet_differences: [] }; }); }
    if (showPartners) tabs.push(['partners', '협력업체 리스트', LIB.partners ? LIB.partners.total : '…']);
    if (!tabs.some(function (t) { return t[0] === libFilter; })) libFilter = 'all';
    /* 2026-11-16: 윗부분 정리(2차) — 출처는 제목 아래 밑줄 탭, 그 아래 종류 칩 한 줄, 자주 쓰는 자료는 오른쪽에 붙인 작은 바로가기 */
    var recs = srvOn ? libRecs() : [];
    var h = '<div class="page-h lib-head"><div><h1>Library</h1><p>AI 답변의 근거가 되는 공식 자료예요. 줄을 누르면 요약·본문·원문을 볼 수 있어요.</p></div></div>';
    if (srvOn) {   /* 2026-11-16: 모든 항목을 한 번에 찾는 검색창을 맨 위로 */
      if (LIB.contacts === null) { LIB.contacts = []; EXPO_API.contacts().then(function (rows) { LIB.contacts = rows; if (route() === 'library') render(); }).catch(function () {}); }
      h += '<div class="lib-search">' + ic('search', ' width="16" height="16"') + '<input id="lib-gq" type="search" placeholder="문서·연락처·협력업체·도면 전체 검색 (예: 급배수, 출입증, 전기, 02-6000)" value="' + esc(LIB.gq || '') + '" aria-label="Library 전체 검색">' + (LIB.gq ? '<button type="button" class="lib-search-x" data-lgclear="1" aria-label="검색 지우기">' + ic('x', ' width="14" height="14"') + '</button>' : '') + '</div>';
      if (LIB.gq) return h + libSearchHtml();
    }
    h += '<div class="lib-top"><div class="utabs lib-tabs" role="tablist" aria-label="출처">'
      + /* 2026-11-16: 탭 순서 전체 → 코엑스 규정·안내 → 행사 */ [['all', '전체', '두 출처 모두'], ['coex', '코엑스 규정·안내', '이용안내서·시설 규정·도면·연락처'], ['event', ex().short, '주최사 매뉴얼·공지·FAQ']].concat(srvOn ? [['etc', '기타', '푸드위크 2026 · 다른 전시회 자료']] : []).map(function (s) { return '<button role="tab" data-lsrc="' + s[0] + '" aria-selected="' + (libSrc === s[0]) + '" class="' + (libSrc === s[0] ? 'on' : '') + '" title="' + s[2] + '">' + esc(s[1]) + '</button>'; }).join('') + '</div>'
      + '<div class="lib-kindrow">' + (libSrc === 'etc' ? '<span></span>' : '<div class="filters lib-kinds">' + tabs.map(function (t) { return '<button data-lf="' + t[0] + '" class="' + (libFilter === t[0] ? 'on' : '') + '">' + t[1] + '<em class="tnum">' + t[2] + '</em></button>'; }).join('') + '</div>') + libViewTg() + '</div>'
      + (recs.length && libSrc !== 'etc' ? '<div class="lib-quick"><span class="lib-quick-l">' + ic('spark', ' width="14" height="14"') + '자주 쓰는 자료</span>' + recs.map(function (d) { return '<button class="lib-qcard" data-srvdoc="' + esc(d.doc_id) + '"><span>' + esc(libTitle(d.title)) + '</span>' + ic('chev', ' width="13" height="13"') + '</button>'; }).join('') + '</div>' : '')
      + '</div>';
    if (libSrc === 'etc') return h + libEtcHtml();
    function grid(title, items, rows, top) { return '<section style="display:flex;flex-direction:column;gap:10px"><h2 style="font-size:15px">' + title + '</h2>' + (top || '') + (rows !== undefined && LIB.view !== 'card' ? '<div class="lrows">' + rows + '</div>' : '<div class="grid g-3">' + items + '</div>') + '</section>'; }   /* 2026-11-16: 리스트별 보기면 줄 목록으로 */
    if (og.length && (libFilter === 'all' || libFilter === 'orig')) h += '<section style="display:flex;flex-direction:column;gap:10px"><h2 style="font-size:15px">원문 파일 <span class="muted" style="font-weight:500;font-size:12.5px">공식 자료 원본 ' + og.length + '건 · 「원문 ↗」를 누르면 새 탭에서 열려요</span></h2>' + libList(og, function (d) { return d.original_name && libTitle(d.original_name) !== libTitle(d.title) ? d.original_name : ''; }) + '</section>';
    if (!srvOn && (libFilter === 'all' || libFilter === 'guide')) h += grid('안내서·규정', D.guides.map(function (g) { return '<button class="doc" data-act="pdf"><span class="kind">' + g.kind + (g.pages ? ' · ' + g.pages + '쪽' : '') + '</span><b>' + esc(g.title) + '</b><p>' + esc(g.desc) + '</p><span class="row">' + (g.demo ? '<span class="pill demo">데모</span>' : '<span class="pill">원문 PDF 연동 예정</span>') + '</span></button>'; }).join(''));
    if (rw.length && (libFilter === 'all' || libFilter === 'raw')) h += grid('RAW 삽입 데이터 <span class="muted" style="font-weight:500;font-size:12.5px">개발자 모드 · 이 브라우저에만 저장</span>', rw.map(function (d) { return '<button class="doc" data-doc="' + esc(d.id) + '"><span class="kind">RAW · ' + esc(String(d.cat).split('.')[0]) + ' · 청크 ' + d.chunks + '</span><b>' + esc(d.title) + '</b><p>' + esc(d.type) + (d.operator ? ' · ' + esc(d.operator) : '') + '</p><span class="row">' + valPill(d.status) + (d.date ? '<span class="muted tnum" style="font-size:12px">' + esc(d.date) + '</span>' : '') + '</span></button>'; }).join(''), rw.map(function (d) { return locRow(d, 'RAW', String(d.cat).split('.')[0] + ' · 청크 ' + d.chunks, d.type || ''); }).join(''));
    if (kb.length && (libFilter === 'all' || libFilter === 'web')) h += grid('COEX 웹 지식 <span class="muted" style="font-weight:500;font-size:12.5px">business.coex.co.kr · 2026-11-02 수집</span>', kb.map(function (d) { return '<button class="doc" data-doc="' + d.id + '"><span class="kind">WEB · ' + esc(d.cat.split('.')[0]) + ' · 청크 ' + d.chunks + '</span><b>' + esc(d.title) + '</b><p>' + esc(d.type) + '</p><span class="row">' + valPill(d.status) + '</span></button>'; }).join(''), kb.map(function (d) { return locRow(d, '웹', d.type, d.cat.split('.')[0]); }).join(''));
    if (dw.length && (libFilter === 'all' || libFilter === 'dwg')) h += grid('도면 <span class="muted" style="font-weight:500;font-size:12.5px">CAD PDF·이미지 판독 · 2026-11-05 정제</span>', dw.map(function (d) { return '<button class="doc" data-doc="' + d.id + '"><span class="kind">DWG · ' + esc(d.facility) + (d.year ? ' · ' + d.year : '') + '</span><b>' + esc(d.title) + '</b><p class="mono" style="font-size:11px">' + esc(d.url || '코엑스 홈페이지 도면 자료') + '</p><span class="row">' + (d.extra ? '<span class="pill">원본 그림</span>' : valPill('vision_extracted_needs_review')) + (d.year && d.year < '2024' ? '<span class="pill">구버전 참고</span>' : '') + (srvOrigUrl('aisap-' + d.id) ? '<span class="pill acc" data-orig="' + esc(srvOrigUrl('aisap-' + d.id)) + '" title="원본 도면 파일 열기">원문 열기 ↗</span>' : '') + '</span></button>'; }).join(''), dw.map(function (d) { return locRow(d, '도면', d.facility + (d.year ? ' · ' + d.year : '') + (d.year && d.year < '2024' ? ' · 구버전 참고' : ''), '도면', srvOrigUrl('aisap-' + d.id)); }).join(''));
    if ((libFilter === 'all' || libFilter === 'db') && window.EXPO_API && EXPO_API.on) { /* [SERVER] 팀 DB 공식 자료: 분류 탭 + 검색 */
      if (LIB.docs === null && !LIB.busy) loadLib();
      var cats = {}, vis = (EXPO_API.documents || []).filter(function (d) { return (d.event_id === EXPO_API.event || d.event_id === 'coex') && inSrc(d.event_id) && !libHidden(d) && !libTwin(d); });
      vis.forEach(function (d) { if (d.category) cats[d.category] = (cats[d.category] || 0) + 1; });   /* 2026-11-16: 숨긴 문서를 뺀, 실제로 보이는 개수 */
      var catBtns = [['', '전체', vis.length]].concat(Object.keys(cats).filter(function (c) { return cats[c]; }).map(function (c) { return [c, c, cats[c]]; }));
      h += '<section style="display:flex;flex-direction:column;gap:10px"><h2 style="font-size:15px">공식 문서 <span class="muted" style="font-weight:500;font-size:12.5px">분류·검색 · ' + (libSrc === 'event' ? esc(ex().short) : libSrc === 'coex' ? '코엑스 공통' : esc(ex().short) + ' + 코엑스 공통') + '</span></h2>'
        + '<div class="row" style="gap:8px;flex-wrap:wrap"><div class="filters">' + catBtns.map(function (c) { return '<button data-lcat="' + esc(c[0]) + '" class="' + (LIB.category === c[0] ? 'on' : '') + '">' + esc(c[1]) + '<em class="tnum">' + c[2] + '</em></button>'; }).join('') + '</div>'
        + '</div>'
        + (LIB.busy ? '<p class="muted" style="font-size:12.5px">불러오는 중…</p>' : '')
        + libList((LIB.docs || []).filter(function (d) { return inSrc(d.event_id) && !libHidden(d) && !LIB_PKG_SET[d.doc_id] && !libTwin(d) && !(libFilter === 'all' && d.original); }), function (d) { return d.match || ''; }, libGroupRows((LIB.docs || []).filter(function (d) { return inSrc(d.event_id) && !libHidden(d); }), LIB.view === 'card')) + '<div>' + ((LIB.docs || []).filter(function (d) { return inSrc(d.event_id); }).length ? '' : '<p class="muted" style="font-size:12.5px">맞는 문서가 없어요.</p>') + '</div></section>';
    }
    if (srvOn && LIB.contacts === null) { LIB.contacts = []; EXPO_API.contacts().then(function (rows) { LIB.contacts = rows; if (route() === 'library') render(); }).catch(function () {}); }
    if (srvC) { /* [SERVER] 연락처: 팀 DB 사실값(공식 문서의 부서·업체 대표번호, 근거 문서로 이동). 문서마다 번호가 다른 항목은 값마다 따로 보여준다 */
      if (srvC.length && (libFilter === 'all' || libFilter === 'tel')) h += grid('연락처 <span class="muted" style="font-weight:500;font-size:12.5px">공식 문서에 적힌 부서·업체 대표번호 ' + srvC.length + '건 · 담당자 개인 연락처는 넣지 않아요</span>', telShown(srvC).map(telCard).join(''), telShown(srvC).map(telRow).join(''), telChips(srvC));
    } else
    if (contacts.length && (libFilter === 'all' || libFilter === 'tel')) h += grid('연락처', contacts.map(function (c) { return '<div class="doc"><span class="kind">TEL</span><b>' + esc(c.name) + '</b><p>' + esc(c.what) + '</p><div class="row"><span class="mono" style="user-select:all;font-size:13px">' + esc(c.tel) + '</span><button class="btn sm" data-copy="' + esc(c.tel) + '">복사</button></div></div>'; }).join(''), contacts.map(function (c) { return '<div class="lrow lrow-c"><span class="lrow-k">TEL</span><span class="lrow-t"><b>' + esc(c.name) + '</b><small>' + esc(c.what) + '</small></span><span class="lrow-m"></span><span class="mono lrow-v" style="user-select:all">' + esc(c.tel) + '</span><span class="lrow-b"><button class="btn sm" data-copy="' + esc(c.tel) + '">복사</button></span></div>'; }).join(''));
    if (showPartners && LIB.partners && LIB.partners.total && (libFilter === 'all' || libFilter === 'partners')) h += partnersHtml(libFilter === 'all');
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
  var MS = { mode: '2d', filter: 'all', sel: null, dest: null, angle: -28, zoom: 1, q: '' };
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
  function mapStart(M) {
    var mine = M.booths.filter(function (b) { return b.st === 'mine'; });
    if (S.role === 'exhibitor' && mine.length) { var a = mine[0], z = mine[mine.length - 1]; return { label: '내 부스 ' + a.id + '~' + z.id.split('-')[1], pt: [(a.x + z.x + 3) / 2, a.y + 1.5] }; }
    var g = M.hall.gates[0]; return { label: g.n, pt: [g.x, M.hall.h - .5] };
  }
  function mapDestObj(M) {
    if (!MS.dest) return null;
    if (MS.dest.indexOf('booth:') === 0) { var id = MS.dest.slice(6), b = M.booths.filter(function (x) { return x.id === id; })[0]; return b ? { booth: true, x: b.x + 1.5, y: b.y + 1.5, n: b.id + (b.co ? ' · ' + b.co : '') } : null; }
    return HallMap.poiList(M).filter(function (p) { return p.id === MS.dest; })[0] || null;
  }
  function mapBlock(key, opt) {
    opt = opt || {};
    var M = hmModel(key), H = M.hall, start = mapStart(M), dest = mapDestObj(M);
    var rt = dest ? HallMap.route(M, start.pt, dest) : null;
    var booked = M.booths.filter(function (b) { return b.st === 'booked'; }).length, vac = M.booths.filter(function (b) { return b.st === 'vacant'; }).length;
    var sel = MS.sel && M.booths.filter(function (b) { return b.id === MS.sel; })[0];
    var nameN = {}; HallMap.poiList(M).forEach(function (p) { nameN[p.n] = (nameN[p.n] || 0) + 1; });
    var poiName = function (p) { var z = (H.zones.filter(function (z) { return p.x >= z.x && p.x < z.x + z.w; })[0] || {}).n; return p.n.replace('화물출입구 ', '화물 ') + (nameN[p.n] > 1 && z ? ' · ' + z : ''); };
    var pois = HallMap.poiList(M), groups = [['화물출입구', pois.filter(function (p) { return p.t === 'door'; })], ['주출입구', pois.filter(function (p) { return p.t === 'gate'; })], ['편의·부대시설', pois.filter(function (p) { return p.t !== 'door' && p.t !== 'gate'; })]];
    var h = '<section class="map-shell"><div class="card map-card"><div class="map-tools"><div class="seg" role="group" aria-label="보기 방식" style="width:150px"><button data-mm="2d" class="' + (MS.mode === '2d' ? 'on' : '') + '">2D 평면</button><button data-mm="3d" class="' + (MS.mode === '3d' ? 'on' : '') + '">3D 입체</button></div>'
      + '<div class="filters"><button data-mf="all" class="' + (MS.filter === 'all' ? 'on' : '') + '">전체 부스</button><button data-mf="vacant" class="' + (MS.filter === 'vacant' ? 'on' : '') + '">공실만</button></div>'
      + '<div class="legend-row" style="margin-left:auto">' + (H.mine.length && S.role === 'exhibitor' ? '<span><i style="background:var(--accent)"></i>내 부스</span>' : '') + '<span><i style="background:var(--map-booked)"></i>입실 ' + booked + '</span><span><i style="background:var(--map-vacant);border:1.5px dashed var(--map-vacant-line)"></i>공실 ' + vac + '</span><span><i style="background:var(--map-door)"></i>화물출입구</span><span><i style="background:var(--map-gate)"></i>주출입구</span></div></div>'
      + '<div class="map-stage">' + (MS.mode === '2d' ? '<div class="map-scroll">' + HallMap.svg2D(M, { sel: MS.sel, dest: MS.dest, route: rt, filter: MS.filter, mine: S.role === 'exhibitor', hi: opt.hi }) + '</div>'
        : '<canvas id="hm3d" aria-label="' + H.name + ' 3D 입체 보기"></canvas><div class="map-3d-ctl"><button data-rot="-15" aria-label="왼쪽으로 회전">⟲</button><button data-rot="15" aria-label="오른쪽으로 회전">⟳</button><button data-zm="1.15" aria-label="확대">＋</button><button data-zm="0.87" aria-label="축소">－</button></div><div class="map-hint">드래그해서 돌려 보세요</div>')
      + '</div><div class="row" style="padding:10px 14px;border-top:1px solid var(--line);justify-content:space-between"><span class="muted" style="font-size:12px">홀 외곽·구역·화물출입구 규격은 2024 CAD 기준 · 부스 배치·번호·예약 현황·편의시설 위치는 데모 개략값</span><button class="btn sm" data-cad="' + key + '">' + ic('doc') + '원본 CAD 도면</button></div></div>';
    h += '<div class="map-side">';
    if (opt.side) h += opt.side(M, sel);
    h += '<div class="card"><div class="card-h"><h2>길찾기</h2>' + (rt ? '<button class="link-row" data-mclear="1">지우기</button>' : '') + '</div><div class="card-b" style="display:flex;flex-direction:column;gap:12px">'
      + '<div class="verdict"><span class="ck ok" style="background:var(--accent);color:var(--on-accent)">●</span><div><div class="t-desc">출발</div><b>' + esc(start.label) + '</b></div></div>'
      + '<form class="row" id="booth-find" style="flex-wrap:nowrap"><label class="sr" for="booth-q">부스 번호</label><input id="booth-q" placeholder="부스 번호 예) ' + H.letter + '-112" value="' + esc(MS.q) + '" style="flex:1;min-width:0;border:1px solid var(--line-2);border-radius:var(--r-sm);padding:7px 10px;background:var(--surface)"><button class="btn sm" type="submit">찾기</button></form>'
      + groups.map(function (g) { return '<div><div class="t-desc" style="margin-bottom:6px">' + g[0] + '</div><div class="poi-list">' + g[1].map(function (p) { return '<button data-dest="' + p.id + '" class="' + (MS.dest === p.id ? 'on' : '') + '">' + esc(poiName(p)) + '</button>'; }).join('') + '</div></div>'; }).join('')
      + (rt ? '<div style="border-top:1px solid var(--line);padding-top:12px"><div class="t-desc">도착 · ' + esc(dest.booth ? dest.n : poiName(dest)) + (dest.spec ? ' · ' + dest.spec : '') + '</div><div class="big-metric"><b>' + Math.round(rt.len) + 'm</b><span class="muted">도보 약 ' + Math.max(1, Math.round(rt.len / 70)) + '분</span></div><div class="nav-steps" style="margin-top:6px">' + rt.steps.map(function (s) { return '<div>' + esc(s.dir) + '으로 ' + s.d + 'm</div>'; }).join('') + '<div>도착</div></div></div>' : dest ? '<div class="verdict">경로를 찾지 못했어요.</div>' : '<p class="muted" style="font-size:12.5px;margin:0">가고 싶은 곳을 누르거나 지도의 부스를 눌러 보세요. 통로만 따라 가장 짧은 길을 계산해요.</p>')
      + '</div></div>';
    if (sel) h += '<div class="card"><div class="card-h"><h2>' + sel.id + '</h2>' + (sel.st === 'vacant' ? '<span class="pill ok">공실</span>' : sel.st === 'mine' ? '<span class="pill acc">내 부스</span>' : '<span class="pill">입실</span>') + '</div><div class="card-b" style="display:flex;flex-direction:column;gap:8px"><dl class="meta-grid"><dt>참가사</dt><dd>' + esc(sel.co || '—') + '</dd><dt>규격</dt><dd>3 × 3m (9㎡)</dd><dt>구역</dt><dd>' + esc((H.zones.filter(function (z) { return sel.x >= z.x && sel.x < z.x + z.w; })[0] || {}).n || '') + '</dd></dl>'
      + '<div class="row"><button class="btn sm primary" data-dest="booth:' + sel.id + '">여기로 길찾기</button>' + (opt.selAct ? opt.selAct(sel) : '') + '</div></div></div>';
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
    mapRedraw = function () { HallMap.draw3D(cv, M, { angle: MS.angle, zoom: MS.zoom, route: rt, dest: MS.dest, mine: S.role === 'exhibitor' }); };
    mapRedraw();
    var drag = null;
    cv.addEventListener('pointerdown', function (e) { drag = e.clientX; cv.setPointerCapture(e.pointerId); });
    cv.addEventListener('pointermove', function (e) { if (drag == null) return; MS.angle += (e.clientX - drag) * 0.4; drag = e.clientX; mapRedraw(); });
    cv.addEventListener('pointerup', function () { drag = null; });
  }
  window.addEventListener('resize', function () { if (mapRedraw && $('#hm3d')) mapRedraw(); });
  /* AI 어시스턴트 높이 = 창 높이 − 위쪽 머리 영역(배너·헤더가 줄바꿈돼도 맞게 실제 위치로 계산). 대화는 .thread 안에서만 스크롤 */
  function fitAsst() { var a = document.querySelector('.asst'); if (!a) return; window.scrollTo(0, 0); a.style.height = Math.max(360, window.innerHeight - a.getBoundingClientRect().top) + 'px'; a.style.minHeight = '0'; }
  window.addEventListener('resize', fitAsst);

  function viewHalls() {
    if (!hallSel) hallSel = ex().hallKey;
    var H = HALLS[hallSel];
    var h = '<div class="page-h"><div><h1>홀 맵·도면</h1><p>' + (S.role === 'exhibitor' && hallSel === ex().hallKey && !isPre() ? '보라색이 우리 부스예요. 가고 싶은 곳을 고르면 통로를 따라 길을 안내해요.' : '부스 입실·공실 현황과 길찾기를 볼 수 있어요.') + '</p></div><div class="hall-tabs" role="tablist">'
      + Object.keys(HALLS).map(function (k) { return '<button role="tab" aria-selected="' + (k === hallSel) + '" data-hall="' + k + '" class="' + (k === hallSel ? 'on' : '') + '">' + HALLS[k].name + (k === ex().hallKey && S.role === 'exhibitor' ? ' ·우리' : '') + '</button>'; }).join('') + '</div></div>';
    h += '<div class="spec"><div><small>위치</small><b>' + H.floor + '</b></div><div><small>면적</small><b>' + H.area + '</b></div><div><small>수용</small><b>' + H.booths + '</b></div><div><small>바닥 하중</small><b>' + H.load + '</b></div>'
      + '<div><small>천장고</small><b>' + H.ceil + '</b><small>' + H.ceilNote + '</small></div><div><small>화물출입구</small><b style="font-size:15px">' + H.door + '</b></div><div><small>천장 리깅</small><b style="font-size:15px">' + H.rig + '</b></div><div><small>근거</small><span class="row" style="margin-top:4px">' + cite({ chunk: H.web + '#02-spec-detail' }, '웹') + '</span></div></div>';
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
      body = '<div class="ph-card" style="font-size:13px">현장 AI는 웹 어시스턴트와 같은 근거를 써요.</div><div class="follow">' + ['전시 기간 중 급배수 점검은?', '의무실이랑 물품보관소 어디야?', '홀매니저실 연락처'].map(function (q) { return '<button data-q="' + q + '">' + q + '</button>'; }).join('') + '</div>';
    }
    var tabs = [['today', 'home', '오늘'], ['leads', 'users', '리드'], ['scan', 'scan', '스캔'], ['req', 'alert', '요청'], ['ai', 'spark', 'AI']];
    return '<div class="page-h"><div><h1>부스 App</h1><p>전시 기간에 부스 스태프가 휴대폰으로 쓰는 화면이에요.</p></div><a class="btn" href="#home">← 웹 대시보드로</a></div><div class="phone-wrap"><div class="phone"><div class="ph-status"><span class="tnum">10:52</span><span>LTE ▮▮▮</span></div>'
      + '<div class="ph-head"><div class="row" style="justify-content:space-between"><b style="font-size:16px">C-228 한빛로보틱스</b><span class="pill ok">● 운영 중</span></div><div class="t-desc">전시 2일차 · 12.10 (목) · Hall C</div></div><div class="ph-body">' + body + '</div>'
      + '<div class="ph-tabs">' + tabs.map(function (t) { return '<button data-bt="' + t[0] + '" class="' + (boothTab === t[0] ? 'on' : '') + '">' + ic(t[1]) + t[2] + '</button>'; }).join('') + '</div></div></div>';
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
      steps: [['COEX 주차안내를 확인했어요', '화물차 무료주차 대상·적용과정'], ['우리 일정과 맞춰 봤어요', '준비 12.07–08 · 철거 12.11']],
      html: '<p>준비·철거 기간에만 <b>작업용 화물차</b>에 무료주차가 적용돼요.[1]</p><ul><li>대상: 1톤 이상 화물차(트럭)와 승합차(번호 앞자리 7·8·9)</li><li>시간: 코엑스 진입 후 <b>1일 1회 3시간</b>, 차량 수 제한 없음</li><li>출차할 때 경비원에게 작업차량 QR 등록을 안내받아요.[2]</li></ul><p>승용·SUV는 해당되지 않고, 전시 기간(12.09–11)에는 무료주차가 없어요.[3]</p>',
      cites: [C('coex-parking-information#03-truck-free-parking'), C('coex-parking-information#04-truck-free-parking'), C('coex-parking-information#02-parking-by-period')], follow: ['전시기간 주차권 사전구매는?', '3층 로딩독 어떻게 들어가?'] }; } },
    { re: /주차권|사전\s?구매|카카오/, run: function () { return {
      steps: [['COEX 주차안내를 확인했어요', '주차권 사전구매']],
      html: '<p>참가업체는 <b>카카오 T 주차 For Manager</b> 계정을 만들고 운영업체 승인을 받은 뒤 온라인으로 할인권·주차권을 살 수 있어요.[1]</p><ul><li>가입할 때 입주사명은 "전시회명 + 회사명"으로 적어요. 예) 2026 서울 스마트제조 엑스포 한빛로보틱스</li><li>3일 이상 연속된 일자만 살 수 있고, 등록 후 차량 변경·환불이 안 돼요.</li><li>승인 문의: 코엑스 주차관리실 02-6002-7130</li></ul>',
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
  var NAV_FOLLOW = { '대시보드 열기': 'home', 'Library 열기': 'library', 'AI 어시스턴트 열기': 'assistant', 'AI 사전 점검 열기': 'check', '조건별 필수 판정 열기': 'check', 'Hall A 도면 보기': 'halls:a', 'Hall B 도면 보기': 'halls:b', 'Hall C 도면 보기': 'halls:c', '세부 일정표 열기': 'schedule', '부스 App 열기': 'booth', 'Library 연락처 전체 보기': 'library:tel', '서약서 양식 받기': 'toast', '시공업체는 어떻게 찾아?': 'toast', '참가사 현황 열기': 'org-exhibitors', '문의 관리 열기': 'org-inbox', '콜드메일 열기': 'mail', '통합 승인함 열기': 'op-approvals' };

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
  /* 2026-11-23 챗봇 답의 그림: 질문이 도면·그림·사진을 찾을 때만, 근거 문서의 도면 그림(Library 도면 탭 그림)을 최대 2장. PDF 쪽 그림은 안 씀.
     그림은 Library에 이미 있는 것만 쓴다(새로 만들지 않음). 숫자·내용은 아래 답 글(문서 판독 글)로 답한다. */
  var FIG_FLOOR = { 'Hall A': '1', 'Hall B': '1', '1층': '1', 'The PLATZ': '2', 'Hall C': '3', 'Hall D': '3', '3층': '3' };
  var FIG_Q = /도면|평면도|배치도|위치도|천장도|단면도|그림|사진|이미지|지도|동선도|안내도|레이아웃/;
  function ansFigs(res) {
    if (!res || !res.srv || !res.q || !FIG_Q.test(res.q) || !res.cites) return [];
    var out = [], seen = {}, hallOf = function (q) { var m = String(q).match(/hall\s?([a-d])|([a-d])\s?홀|홀\s?([a-d])/i); return m ? 'Hall ' + (m[1] || m[2] || m[3]).toUpperCase() : /플라츠|platz/i.test(q) ? 'The PLATZ' : ''; }, hq = hallOf(res.q);
    var fq = !hq && (res.q.match(/([1-4])\s?층/) || [])[1];
    var add = function (src, t, n, rank) { if (src && !seen[src]) { seen[src] = 1; out.push({ src: src, t: t, n: n, r: rank }); } };
    {   /* 질문 글과 도면 이름이 두 글자 묶음으로 2곳 이상 겹치면 그 도면을 맨 앞에(가장 많이 겹친 것, 동점 2개까지) */
      var bg = {}, qs = res.q.replace(FIG_Q, ' ').replace(/보여\s?줘|알려\s?줘|주세요|있어\?|어디/g, ' ');
      qs.split(/\s+/).forEach(function (w) { if (/^[A-Za-z]{3,}$/.test(w) && !/^hall$/i.test(w)) bg[w.toUpperCase()] = 1; for (var k = 0; k + 1 < w.length; k++) if (/^[가-힣0-9]{2}$/.test(w.slice(k, k + 2))) bg[w.slice(k, k + 2)] = 1; });
      var sc = DOCS.filter(function (x) { return x.ds === 'dwg' && x.img && (!hq || x.facility === hq) && (!fq || FIG_FLOOR[x.facility] === fq); }).map(function (x) { var h = 0; Object.keys(bg).forEach(function (b) { if (x.title.toUpperCase().indexOf(b) >= 0) h += /^[A-Z]+$/.test(b) ? 2 : 1; }); return { x: x, h: h }; }).sort(function (a, b) { return b.h - a.h; });
      var top = sc.filter(function (y) { return sc[0] && y.h === sc[0].h && y.h >= 2; });
      if (top.length && top.length <= 2) top.forEach(function (y) { add(y.x.img, y.x.title, 0, -1); });   /* 같은 점수가 3개 이상이면 고르지 않음 */
    }
    res.cites.forEach(function (c, i) {
      var v = c.srv || {}, id = String(v.doc_id || '').replace(/^aisap-/, ''), n = i + 1;
      var dw = DOCS.filter(function (x) { return x.id === id && x.img; })[0];
      if (dw) { if ((!hq || dw.facility === hq) && (!fq || FIG_FLOOR[dw.facility] === fq)) add(dw.img, dw.title, n, /평면도/.test(dw.title) ? 0 : 1); return; }   /* 홀·층을 물었으면 그 홀·층 도면만 */
      var f = HALL_DWG[id];
      if (f) { var hd = hallPlan(f[0]); if (hd && (!hq || hd.facility === hq) && (!fq || FIG_FLOOR[hd.facility] === fq)) add(hd.img, hd.title, n, 1); return; }
      /* 2026-11-23 사용자 요청: 안내서 등 PDF 원문 쪽 그림은 답에 넣지 않는다 — 도면 그림만 */
    });
    if (!out.length && hq) { var hp = hallPlan(hq); if (hp) add(hp.img, hp.title, 0, 1); }   /* 근거에 그림이 없어도 홀을 물었으면 그 홀 평면도 */
    if (!out.length && fq) { var fp = hallPlan(fq + '층'); if (fp) add(fp.img, fp.title, 0, 1); }   /* 층을 물었으면 그 층 전체평면도 */
    return out.sort(function (a, b) { return a.r - b.r; }).slice(0, 2);
  }
  function hallPlan(fac) {   /* 그 홀의 대표 도면: 평면도(천장 제외) → 아무 도면 */
    var g = DOCS.filter(function (x) { return x.ds === 'dwg' && x.img && x.facility === fac; });
    return g.filter(function (x) { return /평면도/.test(x.title) && !/천장\s?평면도|천장도/.test(x.title); })[0] || g.filter(function (x) { return !/천장|조명|배너/.test(x.title); })[0] || g[0] || null;
  }
  function ansHtml(res, mi) {
    var h = '<div class="msg-a">';
    if (res.steps) h += '<button class="steps" aria-expanded="false" data-steps="' + mi + '">' + ic('chev') + res.steps.length + '가지 업무를 진행했어요</button><div class="step-list" id="st-' + mi + '" hidden>' + res.steps.map(function (s) { return '<div>✓ ' + esc(s[0]) + ' <em>· ' + esc(s[1]) + '</em></div>'; }).join('') + '</div>';
    if (res.ask) return h + '<div class="ask"><b>' + esc(res.ask) + '</b><span class="muted" style="font-size:12px">하나 선택</span><div class="opts">' + res.opts.map(function (o, i) { return '<button data-q="' + esc(o) + '"><i>' + (i + 1) + '</i>' + esc(o) + '</button>'; }).join('') + '</div></div></div>';
    var body = (res.html || '').replace(/\[(\d)\]/g, function (m, n) { return '<sup class="n" data-ci="' + mi + ':' + (n - 1) + '" title="근거 ' + n + '">' + n + '</sup>'; });
    var holdBox = res.hold ? '<div class="hold' + (res.holdKind === 'conflict' ? ' hold-conflict' : '') + (res.holdAfter ? ' hold-after' : '') + '">' + ic('alert', ' width="16" height="16" style="flex:none;margin-top:2px"') + '<span><b>' + (res.holdAfter ? '함께 확인' : res.holdKind === 'conflict' ? '사무국 확인 필요' : '확정 보류') + '</b> · ' + esc(res.hold) + '</span></div>' : '';
    if (res.holdAfter) { var ci = body.indexOf('<div class="conf">'); body = ci >= 0 ? body.slice(0, ci) + holdBox + body.slice(ci) : body + holdBox; holdBox = ''; } /* [SERVER] 답이 나온 경우 안내는 답 아래(출처별 값 표 바로 위)에 */
    var figs = ansFigs(res);   /* 2026-11-23: '도면·그림 보여줘' 질문이면 근거 문서의 그림을 답 위에 */
    if (figs.length) body = body.replace('질문에 딱 맞는 문장은 찾지 못했어요. 가장 가까운 공식 문서 내용은 아래와 같습니다.', '요청하신 그림이에요. 그림에 적힌 주요 내용은 아래와 같아요.')
      .replace('질문에 딱 맞는 문장은 찾지 못했어요. 가장 가까운 공식 문서 내용은 아래와 같아요.', '요청하신 그림이에요. 그림에 적힌 주요 내용은 아래와 같아요.');
    if (figs.length && /ln-url/.test(body)) {   /* 도면 답: 파일 주소 줄(PDF·CAD·JPG·배치도 링크)은 '도면 파일·링크' 접힘 상자로 — 답이 길어지지 않게 */
      var tmp = document.createElement('div'); tmp.innerHTML = body;
      var U = Array.prototype.slice.call(tmp.querySelectorAll('.ln-url'));
      var items = U.map(function (e) { var x = e.innerHTML; e.parentNode.removeChild(e); return '<li>' + x + '</li>'; });
      Array.prototype.slice.call(tmp.querySelectorAll('ul')).forEach(function (u) { if (!u.children.length) u.parentNode.removeChild(u); });
      Array.prototype.slice.call(tmp.querySelectorAll('.ans-more')).forEach(function (m) { if (!m.querySelector('li,p')) m.parentNode.removeChild(m); });
      body = tmp.innerHTML + '<details class="ans-more ans-links"><summary class="ans-more-h">도면 파일·링크 ' + items.length + '개 <span class="muted" style="font-weight:500">· 눌러서 보기</span></summary><ul>' + items.join('') + '</ul></details>';
    }
    h += '<div class="ans">' + holdBox + (figs.length ? '<div class="ans-figs' + (figs.length > 1 ? ' two' : '') + '">' + figs.map(function (f) { return '<figure><button type="button" class="ans-fig-b" data-imgv="' + esc(f.src) + '" data-alt="' + esc(f.t) + '"><img src="' + esc(f.src) + '" alt="' + esc(f.t) + '" loading="lazy"></button><figcaption>' + esc(f.t) + (f.n ? ' <sup class="n" data-ci="' + mi + ':' + (f.n - 1) + '" title="근거 ' + f.n + '">' + f.n + '</sup>' : '') + ' <span class="muted">· 누르면 크게</span></figcaption></figure>'; }).join('') + '</div>' : '') + body;
    if (res.srv) h += '<div class="row" style="margin-top:8px;gap:6px"><span class="pill acc" title="' + esc(res.mode || '') + '">' + (res.kind === 'chat' ? '안내' : res.holdKind === 'none' ? (res.reason ? '답 보류 · ' + esc(res.reason) : '답 보류 · 문서에서 찾지 못함') : res.mode === 'llm' ? 'AI 정리 · 근거 검사 통과' : res.kind === 'related' ? '관련 문서 · 원문 발췌' : /LLM 답변 폐기/.test(res.mode || '') ? '원문 발췌 · AI 답 검사 탈락' : '원문 발췌') + (res.tone && res.kind !== 'chat' && res.holdKind !== 'none' ? ' · 말투만 다듬음' : '') + '</span>' + (res.kind === 'chat' ? '' : res.applied && res.applied.length ? '<span class="muted" style="font-size:12px">적용 조건: ' + esc(res.applied.join(' · ')) + '</span>' : '<span class="muted" style="font-size:12px">조건 없이 답함</span>') + (res.log_id ? (res.fb ? '<span class="muted" style="font-size:12px">평가 기록됨</span>' : '<button class="btn sm ghost" data-fb="ok" data-log="' + res.log_id + '" data-mi="' + mi + '">맞아요</button><button class="btn sm ghost" data-fb="wrong" data-log="' + res.log_id + '" data-mi="' + mi + '">틀렸어요</button>') : '') + '</div>'; /* [SERVER] */
    if (res.cites && res.cites.length) h += '<div class="row" style="margin-top:10px">' + res.cites.map(function (c, i) { return cite(c, String(i + 1)); }).join('') + '</div>';
    h += '</div>';
    if ((res.follow && res.follow.length) || (res.hold && S.role === 'exhibitor')) h += '<div class="follow">' + (res.hold && S.role === 'exhibitor' ? '<button data-act="inquiry">주최사에 문의 보내기</button>' : '') + (res.follow || []).filter(function (f) { var n = NAV_FOLLOW[f]; return !n || n === 'toast' || !liteOff(n === 'mail' ? 'org-mail' : n); }).map(function (f) { return '<button data-q="' + esc(f) + '">' + esc(f) + '</button>'; }).join('') + '</div>';
    return h + '</div>';
  }
  function activeChat() { for (var i = 0; i < S.chats.length; i++) if (S.chats[i].id === S.active) return S.chats[i]; return null; }
  var NAV_Q = [[/대시보드|홈\s?화면|메인\s?화면|첫\s?화면/, 'home', '대시보드'], [/일정표|체크\s?리스트|할\s?일\s?(목록|전체)/, 'schedule', '세부 일정표'], [/사전\s?점검|필수\s?(서류)?\s?판정/, 'check', 'AI 사전 점검'], [/라이브러리|library|자료실|문서\s?(목록|모음)/i, 'library', 'Library']];
  function navIntent(q) {
    var short = q.replace(/\s/g, '').length <= 8, verb = /(열어|열기|이동|가자|가줘|가 줘|보여\s?줘|켜\s?줘|띄워|화면|페이지|으로|로 가)/.test(q);
    if (!short && !verb) return null;
    for (var i = 0; i < NAV_Q.length; i++) { var n = NAV_Q[i]; if (n[0].test(q)) { var k = n[1] === 'home' ? homeKey() : n[1]; if (!routesFor()[k] || liteOff(k)) return null; return { k: k, t: n[2] }; } }
    return null;
  }
  function withNav(q, res) {
    if (!res || res.ask) return res;
    var f = (res.follow || []).slice(), has = f.some(function (x) { return NAV_FOLLOW[x] && NAV_FOLLOW[x] !== 'toast'; });
    if (!has) {
      var n = /마감|일정|할\s?일|이번\s?주|체크/.test(q) && S.role === 'exhibitor' ? '세부 일정표 열기' : /서류|필수|신청서|도면|반려/.test(q) && S.role === 'exhibitor' ? 'AI 사전 점검 열기' : (res.cites && res.cites.length ? 'Library 열기' : '대시보드 열기');
      f.push(n);
    }
    res.follow = f; return res;
  }
  function ask(q, opts) {
    q = (q || '').trim(); if (!q) return;
    var ni = !EMBED && !NAV_FOLLOW[q] && navIntent(q);   /* [EMBED] 끼워 넣기 모드에는 옮겨 갈 다른 화면이 없다 */
    if (ni) {
      var ch0 = activeChat();
      if (!ch0 || (opts && opts.fresh)) { ch0 = { id: 'c' + Date.now(), title: q.slice(0, 22), at: '오늘', msgs: [], owner: meName(), role: S.role }; S.chats.unshift(ch0); S.active = ch0.id; }
      ch0.msgs.push({ r: 'u', t: q }); ch0.msgs.push({ r: 'a', res: { html: '<p><b>' + esc(ni.t) + '</b> 화면으로 이동했어요. 이 대화는 오른쪽 아래 AI 어시스턴트에서 이어서 볼 수 있어요.</p>' } }); save();
      miniOpen = false; go(ni.k); return;
    }
    var nav = NAV_FOLLOW[q];
    if (nav) { if (nav === 'toast') { toast('데모에서는 양식 파일 연결 대신 안내만 보여줘요.'); return; } var p = nav.split(':'); if (p[0] === 'home') p[0] = homeKey(); if (p[0] === 'mail') p[0] = S.role === 'operator' ? 'op-mail' : 'org-mail'; if (p[0] === 'halls') hallSel = p[1]; if (p[0] === 'library') libFilter = p[1]; miniOpen = false; go(p[0]); return; }
    var chat = activeChat();
    if (!chat || (opts && opts.fresh)) { chat = { id: 'c' + Date.now(), title: q.slice(0, 22), at: '오늘', msgs: [], owner: meName(), role: S.role }; S.chats.unshift(chat); S.active = chat.id; }
    chat.msgs.push({ r: 'u', t: q }); chat.pending = true; save();
    paintThreads();
    if (window.EXPO_API && EXPO_API.on) { /* [SERVER] 실제 서버에 묻는다. 실패하면 사유만 알린다(데모 답변으로 바꾸지 않는다) */
      EXPO_API.role = S.role;   /* 운영사면 서버가 코엑스 공통 문서를 앞세워 답한다 */
      EXPO_API.ask(q, S.srvCond, chat.lastQ).then(function (r) { chat.pending = false; if (r && r.mode !== 'chat') chat.lastQ = r.interpreted || q; /* 다음 질문이 "그럼 …는요?"일 때 이어받을 앞 질문 */ var mres = EXPO_API.mapAnswer(r); mres.q = q; chat.msgs.push({ r: 'a', res: withNav(q, mres) }); save(); paintThreads(); })
        .catch(function (e) { /* 서버에 연결된 화면에서는 실패해도 데모 답변(가상 시나리오)으로 바꿔 보여 주지 않는다 — 진짜 답처럼 보인다. 사유만 알린다. */
          chat.pending = false; var busy = e && e.status === 429;
          chat.msgs.push({ r: 'a', res: { steps: [[busy ? '요청이 많아 잠시 막혔어요' : '서버 응답 실패', (e && e.message) || '']],
            html: '<p>' + esc(busy ? '질문이 짧은 시간에 너무 많이 들어와 잠시 막혔어요. 1분쯤 뒤에 다시 물어 주세요.' : '서버가 이 질문에 답하지 못했어요. 잠시 뒤 다시 물어 주세요.') + '</p>' } });
          save(); paintThreads(); });
      return;
    }
    setTimeout(function () { chat.pending = false; chat.msgs.push({ r: 'a', res: withNav(q, answer(q)) }); save(); paintThreads(); }, 650);
  }
  function threadHtml() {
    var chat = activeChat();
    if (!chat) return '<div class="msg-a"><div class="ans"><p>안녕하세요. 전시 준비 중 궁금한 점을 물어보세요. <b>이 전시회 매뉴얼</b>과 <b>COEX 시설·규정 데이터</b>를 근거로 답하고, 근거가 부족하거나 자료끼리 다르면 확정하지 않고 알려드려요.</p></div><div class="follow">' + ((window.EXPO_API && EXPO_API.on) ? suggestFor().slice(0, 5) /* [SERVER] 서버가 있으면 역할별 소싱인마켓 2026 질문(2026-11-16) */ : ['커피머신 급배수 신청', '도면 반려 사유 고치려면?', 'Hall A 분할 사용 가능해?', '주차', 'Hall C 천장 배너 하중 얼마까지야?']).map(function (q) { return '<button data-q="' + q + '">' + q + '</button>'; }).join('') + '</div><div class="follow navchips"><span class="muted" style="font-size:12px;align-self:center">바로 가기</span>' + (S.role === 'exhibitor' ? ['대시보드 열기', '세부 일정표 열기', 'AI 사전 점검 열기', 'Library 열기'] : ['대시보드 열기', 'Library 열기']).map(function (q) { return '<button data-q="' + q + '">' + ic('chev', ' width="12" height="12" style="transform:rotate(-90deg)"') + q.replace(' 열기', '') + '</button>'; }).join('') + '</div></div>';
    var h = '';
    chat.msgs.forEach(function (m, i) { h += m.r === 'u' ? '<div class="msg-u">' + esc(m.t) + '</div>' : ansHtml(m.res, i); });
    if (chat.pending) h += '<div class="msg-a"><span class="steps">' + ic('spark') + '근거 문서를 찾는 중</span><span class="typing"><i></i><i></i><i></i></span></div>';
    return h;
  }
  function ctxHtml() {
    var chat = activeChat(), cites = [], steps = [];
    if (chat) chat.msgs.forEach(function (m) { if (m.r === 'u') steps.push({ q: m.t, s: [] }); else if (m.res) { if (steps.length) steps[steps.length - 1].s = m.res.steps || []; (m.res.cites || []).forEach(function (c) { var k = JSON.stringify(c); if (!cites.some(function (x) { return JSON.stringify(x) === k; })) cites.push(c); }); } });
    var h = '<h3>대화 맥락 <span class="muted" style="font-weight:500">' + esc(ex().short) + '</span></h3><div class="row"><span class="chip on"># 이 전시회 매뉴얼</span><span class="chip on"># COEX 규정·시설</span><span class="chip on">@ ' + esc(ex().hall) + '</span></div>'
      + ((window.EXPO_API && EXPO_API.on && S.role === 'exhibitor') ? '<h3>현재 조건 <span class="muted" style="font-weight:500">점검에서 답한 값</span></h3><div class="row">' + condChips() + '</div>' : ''); /* [SERVER] */
    h += '<h3>진행 상황</h3><div class="tl">' + (steps.length ? steps.map(function (st) { return '<div><i>✓</i><div><b style="font-size:12.5px">' + esc(st.q) + '</b>' + st.s.map(function (s) { return '<div class="muted" style="font-size:12px">' + esc(s[0]) + '</div>'; }).join('') + '</div></div>'; }).join('') : '<span class="muted">질문하면 AI가 한 일이 여기에 쌓여요.</span>') + '</div>';
    h += '<h3>근거 문서 <span class="muted tnum">' + cites.length + '건</span></h3>' + (cites.length ? cites.map(function (c, i) {
      var ch = c.chunk && chunk(c.chunk);
      if (c.srv) return '<div class="src-card" data-src="' + esc(JSON.stringify(c)) + '"><div class="h"><sup class="n">' + (i + 1) + '</sup>' + esc(shortLabel(c)) + '</div><div class="q">' + esc(c.srv.quote || '') + '</div><span class="pill acc">팀 DB</span></div>'; /* [SERVER] */
      return '<div class="src-card" data-src="' + esc(JSON.stringify(c)) + '"><div class="h"><sup class="n">' + (i + 1) + '</sup>' + esc(shortLabel(c)) + '</div><div class="q">' + esc(ch ? ch.text : '원문 PDF 연동 예정 (데모)') + '</div>' + (ch ? valPill(ch.status) : '<span class="pill">외부 문서</span>') + '</div>';
    }).join('') : '<div class="muted" style="font-size:12.5px">아직 근거가 없어요.</div>');
    return h;
  }
  function paintThreads() {
    ['#thread', '#mini-thread'].forEach(function (s) {
      var el = $(s); if (!el) return;
      el.innerHTML = threadHtml();
      /* 새 답이 길면 맨 아래가 아니라 방금 한 질문이 위에 오도록(답의 첫 줄부터 읽게) */
      var us = el.querySelectorAll('.msg-u'), lu = us[us.length - 1];
      var top = lu ? lu.getBoundingClientRect().top - el.getBoundingClientRect().top + el.scrollTop - 12 : 0;
      el.style.scrollBehavior = 'auto';
      el.scrollTop = (lu && el.scrollHeight - top > el.clientHeight) ? top : el.scrollHeight;
      el.style.scrollBehavior = '';
    });
    var ctx = $('#ctx'); if (ctx) ctx.innerHTML = ctxHtml();
    var list = $('#conv-list'); if (list) list.innerHTML = convList();
  }
  var renId = null, delId = null;   /* delId: 삭제를 한 번 더 확인 중인 대화('all' = 전체) — 2026-11-16 대화 기록 삭제 */
  function meName() { return S.role === 'exhibitor' ? D.user.name : D.roles[S.role].name; }
  function teamList() {
    if (S.role === 'exhibitor') return D.company.staff.map(function (m) { return { name: m.name, role: m.role, phone: m.phone, email: m.name === D.user.name ? D.user.email : '' }; });
    var r = D.roles[S.role];
    return [{ name: r.name, role: r.label + ' 담당 · ' + r.org, phone: '010-0000-' + (S.role === 'organizer' ? '2101' : '3101'), email: '' }, { name: S.role === 'organizer' ? '한지민' : '오세훈', role: r.label + ' 운영 · ' + r.org + ' (데모)', phone: '010-0000-' + (S.role === 'organizer' ? '2102' : '3102'), email: '' }];
  }
  function ownerOf(c) { return c.owner || meName(); }
  function convList() {
    var head = '<div class="h conv-h"><span>대화 기록</span>' + (S.chats.length ? (delId === 'all'
      ? '<span class="conv-cf"><button class="conv-del-yes" data-delyes="all">전체 삭제</button><button class="conv-del-no" data-delno="1">취소</button></span>'
      : '<button class="conv-clear" data-del="all" title="대화 기록을 모두 지워요">전체 삭제</button>') : '') + '</div>';
    return head + (S.chats.length ? S.chats.map(function (c) {
      if (c.id === delId) return '<div class="conv-row on del"><span class="conv" title="' + esc(c.title) + '">' + esc(c.title) + '</span><button class="conv-del-yes" data-delyes="' + c.id + '">삭제</button><button class="conv-del-no" data-delno="1">취소</button></div>';
      if (c.id === renId) return '<div class="conv-row on"><label class="sr" for="ren-in">대화 이름</label><input id="ren-in" class="conv-in" value="' + esc(c.title) + '" maxlength="40" data-renin="' + c.id + '"></div>';
      return '<div class="conv-row' + (c.id === S.active ? ' on' : '') + '"><button class="conv" data-conv="' + c.id + '" title="' + esc(c.title) + '">' + esc(c.title) + '</button>'
        + '<button class="conv-own" data-own="' + c.id + '" title="담당자 · ' + esc(ownerOf(c)) + '">' + esc(ownerOf(c)) + '</button>'
        + '<button class="conv-ed" data-ren="' + c.id + '" aria-label="대화 이름 바꾸기" title="이름 바꾸기">' + ic('pencil', ' width="13" height="13"') + '</button>'
        + '<button class="conv-ed" data-del="' + c.id + '" aria-label="대화 삭제" title="대화 삭제">' + ic('x', ' width="13" height="13"') + '</button></div>';
    }).join('') : '<span class="muted" style="font-size:12px;padding:0 8px">아직 대화가 없어요</span>');
  }
  function chatById(id) { return S.chats.filter(function (c) { return c.id === id; })[0]; }
  function renSave(commit) { var el = $('#ren-in'); if (!el || !renId) return; var c = chatById(renId); if (commit && c && el.value.trim()) c.title = el.value.trim(); renId = null; save(); var l = $('#conv-list'); if (l) l.innerHTML = convList(); }
  function ownerModal(id) {
    var c = chatById(id); if (!c) return; var cur = ownerOf(c), T = teamList();
    openModal('<div class="modal-h"><div><span class="muted" style="font-size:12px">대화 담당자</span><h2 style="font-size:17px;margin-top:4px">' + esc(c.title) + '</h2></div><button class="icon-btn" data-act="mclose" aria-label="닫기">' + ic('x') + '</button></div>'
      + '<div class="modal-b"><p class="muted" style="margin:0 0 10px;font-size:13px">이 대화를 맡을 사람을 고르세요. 연락처는 눌러서 복사할 수 있어요.</p><div class="own-list" role="radiogroup" aria-label="담당자">'
      + T.map(function (m) { var on = m.name === cur; return '<label class="own' + (on ? ' on' : '') + '"><input type="radio" name="own" value="' + esc(m.name) + '"' + (on ? ' checked' : '') + '><span class="avatar">' + esc(m.name.charAt(0)) + '</span><span class="own-tx"><b>' + esc(m.name) + (m.name === meName() ? ' <span class="pill">나</span>' : '') + '</b><span>' + esc(m.role) + '</span></span><button type="button" class="mono own-tel" data-copy="' + esc(m.phone) + '">' + esc(m.phone) + '</button></label>'; }).join('')
      + '</div></div><div class="modal-f"><button class="btn" data-act="mclose">취소</button><button class="btn primary" data-ownsave="' + c.id + '">담당자 저장</button></div>', 'own-modal');
  }
  /* [SERVER] 2026-11-16: 입력란 위에 늘 보이는 '자주 묻는 질문' — 서버가 있을 때만. 실제 사용 기록에서 뽑은 것이 아니라, 참가기업이 물을 법한 주제(일정·서류·비용·규정·주차) 가운데
     배포본에서 답을 문서와 대조해 둔 질문(docs/QUESTION_LIST_20261116.md)에서 골랐다. 사용 기록이 쌓이면 /api/ask_log 통계로 바꾼다. */
  /* 2026-11-16(2차): 역할마다 다른 질문 — 참가사(내 부스 준비), 주최사(참가사 문의 응대 · 문서마다 다른 값 확인), 운영사(코엑스 시설·시공·안전 규정).
     모두 작업 환경 서버에서 보류 없이 답하는 것을 확인한 질문이다. 맨 앞 5개는 챗봇 첫 화면의 추천 질문으로도 쓴다. */
  var SUGGEST_SRV = {
    exhibitor: ['출입증은 언제 어디서 받아요?', '독립부스는 뭘 내야 해요?', '전기는 얼마예요?', '철거는 몇 시부터 해요?', '타카 써도 돼요?',
      '잔금은 언제까지 내요?', '랜선 하나 깔면 얼마예요?', '화물차량 주차 할인은 어떻게 받나요?', '부스에서 공유기를 써도 되나요?', '참가비 낸 거 세금계산서는 언제 끊어 줘요?'],
    organizer: ['일반 참가신청 마감일은 언제인가요?', '부대시설 사용 신청서는 필수인가요?', '조립부스 높이는 얼마인가요?', '철거는 몇 시부터 해요?', '참관객 명단(DB)을 받을 수 있나요?',
      '계약금은 언제까지 내요?', '관람객 사전등록 기간은 언제인가요?', '현장 입장료는 얼마인가요?', '소싱피칭 신청 기간이 언제예요?', '위험물을 반입하려면 어떻게 하나요?'],
    operator: ['급배수 공사는 아무 업체나 해도 되나요?', '준비 기간에 20시 이후 야간작업을 하려면 어떻게 하나요?', '전시장 안에서 톱질이나 용접해도 돼요?', '전시장 바닥 하중은 얼마인가요?', '전시장에서 화재가 나면 어디로 신고하나요?',
      '복층 부스 구조계산서는 언제까지 제출하나요?', '부스 최대 높이는 얼마인가요?', '전시장 화물출입구 규격은 얼마인가요?', '천장에 배너를 달아도 되나요?', '비상 시 코엑스 안전상황실 전화번호는?']
  };
  function suggestFor() { return SUGGEST_SRV[S.role] || SUGGEST_SRV.exhibitor; }
  function suggestHtml() {
    if (!(window.EXPO_API && EXPO_API.on)) return '';
    return '<div class="sugg" role="group" aria-label="자주 묻는 질문"><span class="muted">자주 묻는 질문</span>' + suggestFor().map(function (q) { return '<button data-q="' + esc(q) + '">' + esc(q) + '</button>'; }).join('') + '</div>';
  }
  function viewAssistant() {
    return '<div class="asst"><aside class="asst-list"><button class="btn primary" data-act="newchat" style="justify-content:center">+ 새 대화</button><div id="conv-list">' + convList() + '</div></aside>'
      + '<section class="asst-main">' + (EMBED_MINI ? '<div class="mini-h"><b>AI 어시스턴트 <span class="tag">BETA</span></b><span class="row" style="gap:4px"><button class="btn sm" data-act="newchat">새 대화</button><button class="btn sm" data-act="expand">크게 보기 →</button></span></div>' : '') + '<div class="thread" id="thread" aria-live="polite"></div><div class="asst-input">' + suggestHtml() + composerHtml('asst-q', '진행할 업무를 문장으로 적어 주세요') + '</div></section><aside class="ctx" id="ctx"></aside></div>';
  }

  /* ---------- 플로팅 AI ---------- */
  var miniOpen = false;
  function renderFab(cur) {
    var f = $('#fab');
    if (cur === 'assistant') { f.innerHTML = ''; miniOpen = false; $('#mini').hidden = true; return; }  /* 2026-11-10 팀 피드백: '크게 보기'로 들어가면 미니창을 닫는다 */
    f.innerHTML = ''   /* 2026-11-10 팀 피드백: 별 아이콘만, 이름은 마우스를 올리면 */
      + '<button class="fab-btn icon-only" data-act="mini" title="' + (miniOpen ? 'AI 어시스턴트 닫기' : 'AI 어시스턴트') + '" aria-label="' + (miniOpen ? 'AI 어시스턴트 닫기' : 'AI 어시스턴트 열기') + '" aria-expanded="' + miniOpen + '">' + ic(miniOpen ? 'x' : 'spark') + '</button>';
    var m = $('#mini');
    m.hidden = !miniOpen;
    if (miniOpen) { m.innerHTML = '<div class="mini-h"><b>AI 어시스턴트 <span class="tag">BETA</span></b><a class="link-row" href="#assistant">크게 보기 →</a></div><div class="thread" id="mini-thread"></div><div class="asst-input">' + composerHtml('mini-q', '무엇이든 물어보세요') + '</div>'; paintThreads(); }
  }

  /* ---------- 근거 드로어 ---------- */
  function openSrc(src) {
    if (src.srv) { openSrvSrc(src.srv); return; } /* [SERVER] */
    var h, c = src.chunk && chunk(src.chunk);
    if (c) {
      var d = docOf(c.doc);
      h = '<div class="drawer-h"><div><div class="row">' + (c.ds === 'dwg' ? '<span class="pill info">도면</span>' : c.ds === 'raw' ? '<span class="pill warn">RAW 삽입</span>' : '<span class="pill acc">COEX 웹</span>') + valPill(c.status) + '</div><h2 style="font-size:17px;margin-top:8px">' + esc(d ? d.title : c.doc) + '</h2><div class="muted" style="font-size:13px">' + esc(c.sec) + '</div></div><button class="icon-btn" data-act="close" aria-label="닫기">' + ic('x') + '</button></div>'
        + '<div class="drawer-b"><div class="quote">' + hl(c.text) + '</div>' + (c.img ? '<button type="button" class="img-thumb" data-imgv="' + esc(c.img) + '" data-alt="도면 원본"><img src="' + c.img + '" alt="도면 원본"></button>' : '')
        + '<dl class="meta-grid"><dt>청크 ID</dt><dd class="mono">' + esc(c.id) + '</dd><dt>시설</dt><dd>' + esc(c.facility || '—') + '</dd><dt>출처</dt><dd>' + (c.url ? '<a href="' + esc(c.url) + '" target="_blank" rel="noopener">' + esc(c.url) + '</a>' : esc(c.file) + (c.page ? ' p.' + c.page : '')) + '</dd>' + (c.year ? '<dt>도면 연도</dt><dd>' + c.year + '</dd>' : '') + '<dt>검증 단계</dt><dd>' + esc(c.status) + '</dd></dl>'
        + (false ? '<a class="btn" href="#halls" data-hallgo="' + (c.facility || '').replace('Hall ', '').toLowerCase().replace('the platz', 'p') + '">홀·도면에서 보기 →</a>' : '') + '</div>';
    } else {
      h = '<div class="drawer-h"><div><span class="pill">외부 문서</span><h2 style="font-size:17px;margin-top:8px">' + esc(src.label) + '</h2></div><button class="icon-btn" data-act="close" aria-label="닫기">' + ic('x') + '</button></div><div class="drawer-b"><div class="quote">이 근거는 코엑스 이용안내서·주최사 매뉴얼 원문 PDF의 해당 쪽을 가리켜요. 데모에서는 원문 PDF를 연결하지 않았어요. 실제 서비스에서는 이 버튼을 누르면 해당 쪽이 바로 열려요.</div><p class="muted" style="font-size:12.5px;margin:0">파란 태그는 AISAP이 정제한 COEX 데이터셋 원문으로 바로 열려요.</p></div>';
    }
    $('#drawer').innerHTML = h; $('#drawer').hidden = false; $('#scrim').hidden = false;
  }
  /* [SERVER] 서버 근거 열기: /api/chunk 로 원문 청크를 가져와 보여준다 */
  /* [SERVER] 근거 원문을 읽기 좋게: 표는 표로, 글머리표는 목록으로, 답에 쓴 문장은 형광 표시. marks = 답에 쓴 원문 문장들 */
  /* 2026-11-23: 200자가 넘는 한 줄 글을 화면에서만 나눈다(글자·숫자는 그대로, 줄바꿈만 넣는다).
     ① '지역 | 지원처 | 사업명 | 마감' 행이 한 줄로 눌린 지원사업 표 → 표 줄로 되살린다
     ② 한국어 본문은 문장 끝('다. ' '요. ' 등)·번호(1. 2. / ① ②)·표시 기호(☞ ※) 앞에서 줄을 나눈다
     ③ 'HOME LIVING 인테리어 …'처럼 영문 대문자 분류명이 이어지면 분류마다 한 줄(분류명은 굵게) */
  var RX_REGION = /^(.*\S)\s+((?:서울|인천|경기|강원|충청|충북|충남|전라|전북|전남|경상|경북|경남|부산|대구|광주|대전|울산|세종|제주|기관|전국)[가-힣]{0,6})$/;
  function pipeTable(t) {                                                 /* 한 줄(들)로 눌린 'a | b | c' 표 → 표 줄. 안 되면 null */
    var cells = t.split(' | '); if (cells.length < 7) return null;
    var rows = [[]], pre = '';
    cells.forEach(function (x, k) { var cur = rows[rows.length - 1], m;
      if (rows.length === 1 && (m = x.match(/^(마감일|지원 사업명|사업명)\s+(\S.*)$/)) && cur.length >= 2) { cur.push(m[1]); rows.push([m[2]]); return; }
      if ((m = x.match(/^(~\S+)\s+(\S.*)$/)) && cur.length >= 2) { cur.push(m[1]); rows.push([m[2]]); return; }   /* '~예산소진시 충청도' = 마감 + 다음 줄 시작 */
      if ((m = x.match(RX_REGION)) && cur.length >= 2) { cur.push(m[1]); rows.push([m[2]]); return; }
      cur.push(x); });
    var hm = rows[0][0].match(/^(.*?)(구분)$/); if (hm) { pre = hm[1].replace(/[​﻿]/g, '').trim(); rows[0][0] = hm[2]; }
    var head = /^구분$/.test(rows[0][0]) ? rows.shift() : null, cnt = {};
    rows.forEach(function (r) { cnt[r.length] = (cnt[r.length] || 0) + 1; });
    var n = head ? head.length : +Object.keys(cnt).sort(function (a, b) { return cnt[b] - cnt[a]; })[0];
    if (n < 3 || rows.filter(function (r) { return r.length === n || r.length === n - 1; }).length < rows.length * 0.8) return null;
    var out = pre ? [pre] : [];
    if (head) out.push('| ' + head.join(' | ') + ' |', '|' + ' --- |'.repeat(n));
    rows.forEach(function (r) { if (r.length === n - 1) r.unshift(''); while (r.length < n) r.push(''); out.push('| ' + r.join(' | ') + ' |'); });
    return out; }
  function reflowLong(l) {
    var t = l.trim();
    var hang = (t.match(/[가-힣]/g) || []).length;
    if (hang < t.length * 0.25) return [l];                                   /* 영문 본문(해외 FAQ 등)은 그대로 */
    var caps = t.match(/(?:^|\s)[A-Z]{3,}(?:\s[A-Z]{3,})?\s(?=[가-힣])/g);
    if (caps && caps.length >= 3) t = t.replace(/(^|\s)([A-Z]{3,}(?:\s[A-Z]{3,})?)\s(?=[가-힣])/g, function (m, a, c) { return '\n**' + c + '** '; });
    t = t.replace(/(?<!(?:^|\s)\d{1,2})([^\s.][.?])\s+(?=[가-힣(「‘'"①-⑩※☞])/g, '$1\n')
         .replace(/\s+(?=[①②③④⑤⑥⑦⑧⑨⑩☞※])/g, '\n')
         .replace(/\s+(?=(?:[2-9]|1[0-9])\.\s(?=[가-힣A-Z(「‘'"]))/g, '\n');
    var out = t.split('\n').map(function (x) { return x.trim(); }).filter(Boolean);
    return out.length > 1 ? out : [l]; }
  function fmtChunk(text, marks) {
    var lines = String(text || '').replace(/^\s*\[[^\]\n]{3,240}\]\s*/, '').split('\n');   /* 맨 앞 '[문서 · 절]' 맥락은 머리말과 겹친다 */
    if (lines.length === 1 && lines[0].length > 200) lines = lines[0].replace(/\s([•◦■▶●])\s/g, '\n$1 ').replace(/(\|)\s+(?=\|)/g, '$1\n').split('\n'); /* 한 줄로 눌린 본문 */
    lines = lines.filter(function (l) { return l.trim() !== '✅'; });   /* 원본 페이지의 꾸밈 표시만 있는 줄은 뺀다 */
    (function () { var res = [], run = [];                                /* 2026-11-23: 'a | b | c'로 눌린 줄이 이어지면 모아서 표로 */
      var isPipe = function (l) { var x = l.trim(); return x.charAt(0) !== '|' && x.split(' | ').length >= 3; };
      var flushRun = function () { if (!run.length) return; var tb = pipeTable(run.map(function (x) { return x.trim(); }).join(' ')); res = res.concat(tb || run); run = []; };
      lines.forEach(function (l) { if (isPipe(l)) run.push(l); else { flushRun(); res.push(l); } }); flushRun(); lines = res; })();
    lines = lines.reduce(function (a, l) { return a.concat(l.length > 200 && l.trim().charAt(0) !== '|' ? reflowLong(l) : [l]); }, []);   /* 2026-11-23: 긴 줄글 나누기 */
    marks = (marks || []).map(function (m) { return String(m || '').replace(/^…\s*|\s*…$/g, ''); }).filter(function (m) { return m.length > 3; });
    var nz = function (t) { return String(t).replace(/\s+/g, ''); };
    var bold = function (h) { return h.replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>'); };   /* 2026-11-18: **굵게** */
    function mk(t) {
      var h = bold(esc(t)), n = nz(t);
      for (var i = 0; i < marks.length; i++) { var m = marks[i]; if (m.indexOf(' | ') >= 0) continue; if (n.indexOf(nz(m)) >= 0 || (n.length > 12 && nz(m).indexOf(n) >= 0)) return '<mark>' + h + '</mark>'; }
      return h;
    }
    function rowHit(cells) {
      var cs = cells.filter(function (c) { return c; }).map(nz); if (!cs.length) return false;
      return marks.some(function (m) { if (m.indexOf(' | ') < 0) return false; var ps = m.split(' | ').map(nz); return cs.every(function (c) { return ps.indexOf(c) >= 0; }); });
    }
    var out = '', i = 0, li = [];
    function flush() { if (li.length) { out += '<ul>' + li.join('') + '</ul>'; li = []; } }
    while (i < lines.length) {
      var ln = lines[i].trim();
      if (!ln) { i++; continue; }
      if (ln.charAt(0) === '|') {                                   /* 표 */
        flush(); var rows = [], head = null;
        while (i < lines.length && lines[i].trim().charAt(0) === '|') {
          var r = lines[i].trim();
          if (/^\|[\s\-:|]+\|?$/.test(r)) { if (rows.length && !head) head = rows.pop(); }
          else rows.push(r.replace(/^\||\|$/g, '').split('|').map(function (c) { return c.trim(); }));
          i++;
        }
        out += '<div class="dv-tw"><table class="dv-t">' + (head ? '<thead><tr>' + head.map(function (c) { return '<th>' + esc(c) + '</th>'; }).join('') + '</tr></thead>' : '') + '<tbody>'
          + rows.map(function (cs) { return '<tr' + (rowHit(cs) ? ' class="hit"' : '') + '>' + cs.map(function (c) { return '<td>' + bold(esc(c)).replace(/\s([•◦])\s/g, '<br>$1 ').replace(/^· /, '• ').replace(/ · (?=[^·]{6,})/g, function (m0, off, str) { return /^(· |• )/.test(str) ? '<br>• ' : m0; }) + '</td>'; }).join('') + '</tr>'; }).join('') + '</tbody></table></div>';
        continue;
      }
      if (/^```/.test(ln)) { i++; continue; }
      if (/^[•●▶\-\*]\s/.test(ln)) li.push('<li>' + mk(ln.replace(/^[•●▶\-\*]\s+/, '')) + '</li>');
      else if (/^◦\s/.test(ln)) li.push('<li class="sub">' + mk(ln.replace(/^◦\s+/, '')) + '</li>');
      else if (/^(#{1,4}\s|■)/.test(ln) || /^\*\*[^*]+\*\*$/.test(ln) || (ln.length <= 22 && !/[.다요]$/.test(ln) && !/^\*\*/.test(ln))) {   /* 굵은 글씨로 시작해도 뒤에 글이 이어지면 제목이 아니라 본문 */ flush(); out += '<h4>' + esc(ln.replace(/^#{1,4}\s+|^■\s*|\*\*/g, '')) + '</h4>'; }
      else { flush(); out += '<p>' + mk(ln) + '</p>'; }
      i++;
    }
    flush(); return out.replace(/\[([^\]<>\n]{1,140})\]\((https?:\/\/[^)\s<>"]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1 ↗</a>').replace(/(^|[\s>(])(https?:\/\/[^\s<>"')]+)/g, '$1<a href="$2" target="_blank" rel="noopener" style="word-break:break-all">$2</a>');   /* 2026-11-16: [글자](주소) → 새 탭 링크 */
  }
  function reviewPills(rv) {
    var ps = String(rv || '').split(' / ').map(function (x) { return x.trim(); }).filter(Boolean), diff = ps.filter(function (x) { return /문서 간 차이/.test(x); }), rest = ps.filter(function (x) { return !/문서 간 차이/.test(x); });
    return { pills: rest.slice(0, 2).map(function (x) { return '<span class="pill ' + (/대조 완료|대조 일치|확인 완료/.test(x) ? 'ok' : '') + '">' + esc(x.length > 26 ? x.slice(0, 26) + '…' : x) + '</span>'; }).join('') + (diff.length ? '<span class="pill warn">문서 간 차이 ' + diff.length + '건</span>' : ''),
             diff: diff.map(function (x) { return x.replace(/^문서 간 차이\(/, '').replace(/\)\s*·.*$/, ''); }) };
  }
  function openSrvSrc(sv) {
    var used = (sv.used || []).filter(function (u) { return u && u.t; });
    var rp = reviewPills(sv.review);
    var sub = [sv.heading && sv.heading !== sv.title ? sv.heading : '', sv.page ? sv.page + '쪽' : ''].filter(Boolean).join(' · ');
    var head = function (extra, rp2) {
      return '<div class="drawer-h"><div style="min-width:0"><div class="row" style="flex-wrap:wrap;gap:6px"><span class="pill acc">팀 DB</span>' + (sv.human ? '<span class="pill warn">사람 전사</span>' : '') + (rp2 || rp).pills + '</div><h2 style="font-size:17px;margin-top:8px">' + esc(sv.title || sv.doc_id) + '</h2>' + (sub ? '<div class="muted" style="font-size:13px">' + esc(sub) + '</div>' : '') + '</div><button class="icon-btn" data-act="close" aria-label="닫기">' + ic('x') + '</button></div><div class="drawer-b">' + extra + '</div>';
    };
    var usedBox = used.length ? '<section class="dv-used"><div class="dv-h">답에 쓰인 부분</div>' + used.map(function (u) { return '<blockquote>' + esc(String(u.t).replace(/ \| /g, ' · ')) + '</blockquote>'; }).join('') + '</section>'
      : (sv.quote && !sv.chunk_id ? '<section class="dv-used"><div class="dv-h">근거 문장</div><blockquote>' + esc(sv.quote) + '</blockquote></section>' : '');
    var links = function (c) {
      var o = srvOrigUrl(sv.doc_id, sv.page), u = c && c.source_url && /^http/.test(c.source_url) ? String(c.source_url).split(/\s/)[0] : (sv.url && /^http/.test(sv.url) ? String(sv.url).split(/\s/)[0] : null);
      return '<div class="row" style="gap:8px;flex-wrap:wrap">' + (o ? '<a class="btn sm" href="' + esc(o) + '" target="_blank" rel="noopener">원문 PDF' + (sv.page ? ' ' + sv.page + '쪽' : '') + ' 열기 ↗</a>' : '') + (u ? '<a class="btn sm ghost" href="' + esc(u) + '" target="_blank" rel="noopener">출처 페이지 ↗</a>' : '') + (sv.doc_id ? '<button class="btn sm ghost" data-srvdoc="' + esc(sv.doc_id) + '">이 문서 목차</button>' : '') + '</div>';
    };
    $('#drawer').innerHTML = head(usedBox + links(null) + (sv.chunk_id ? '<p class="muted" style="font-size:12.5px">원문을 불러오는 중…</p>' : '')); $('#drawer').hidden = false; $('#scrim').hidden = false;
    if (!sv.chunk_id) return;
    EXPO_API.chunk(sv.chunk_id).then(function (c) {
      var rp2 = reviewPills(c.review_status || sv.review || c.doc_validation);
      if (c.display_title) sub = [c.display_title, sv.page ? sv.page + '쪽' : ''].filter(Boolean).join(' · ');   /* 2026-11-18: 쪽 번호 대신 내용에 맞는 소제목 */
      var pimg = ''; for (var pp = c.page_from || 0; pp && pp <= (c.page_to || c.page_from); pp++) pimg += libPageThumb(c.doc_id, pp, c.title || '');
      if (pimg) pimg = '<section><div class="dv-h">원문 쪽 그림</div>' + pimg + '</section>';
      var body = fmtChunk(c.content || '', used.map(function (u) { return u.s || u.t; }));
      var long = (c.content || '').length > 350;
      var full = used.length && long
        ? '<details class="dv-full"><summary>이 절 원문 전체 보기 <span class="muted">' + (c.char_count || (c.content || '').length) + '자 · 답에 쓰인 곳은 노란색</span></summary><div class="dv">' + body + '</div></details>'
        : '<section><div class="dv-h">' + (used.length ? '이 절 원문' : '원문') + '</div><div class="dv">' + body + '</div></section>';
      var meta = '<dl class="meta-grid dv-meta">' + (rp2.diff.length ? '<dt>문서 간 차이</dt><dd>' + rp2.diff.map(esc).join('<br>') + '<div class="muted" style="font-size:12px">이 절의 값이 다른 공식 문서와 달라요 — 사무국 확인 필요</div></dd>' : '')
        + (c.content_type && c.content_type !== '본문' ? '<dt>내용 종류</dt><dd>' + esc(c.content_type) + '</dd>' : '')
        + '<dt>청크 ID</dt><dd class="mono muted">' + esc(c.chunk_id) + '</dd></dl>';
      $('#drawer').innerHTML = head(usedBox + links(c) + full + pimg + meta, rp2);
    }).catch(function (e) { $('#drawer').innerHTML = head(usedBox + links(null) + '<p class="muted">원문을 불러오지 못했어요: ' + esc(e.message) + '</p>'); });
  }
  /* 2026-11-23 Library 쪽 묶음: 시작 쪽(page_from)이 같은 절을 한 묶음으로. 쪽 번호가 있는 문서면 모두(묶음이 2개 이상일 때).
     검색·챗봇 조각(chunks)은 그대로 두고 Library 화면에서만 묶어 보여 준다. */
  function libPageGroups(d, ch) {
    if (!ch.length || !ch.some(function (c) { return c.page_from; })) return null;
    var G = [], hold = [];
    ch.forEach(function (c) {
      var g = G[G.length - 1];
      if (!c.page_from && !g) { hold.push(c); return; }   /* 쪽 번호 없는 조각: 앞 묶음에 붙이고, 맨 앞이면 첫 묶음에 */
      if (c.page_from && (!g || g.p !== c.page_from)) { g = { p: c.page_from, pt: c.page_from, ids: [], heads: [], full: [], preview: (hold[0] || c).preview }; G.push(g); hold.splice(0).forEach(function (x) { libPgAdd(g, x); }); }
      libPgAdd(g, c);
    });
    if (G.length < 2) return null;
    G.forEach(function (g, i) { var pv = i ? G[i - 1].full : []; g.heads = g.heads.map(function (h, k) { return pv.indexOf(g.full[k]) >= 0 ? h + ' (이어서)' : h; }); });   /* 같은 절(전체 제목 경로가 같음)이 앞 쪽에서 이어짐 */   /* 앞 쪽에서 이어지는 절 */
    LIB.pg = { doc: d, groups: G };
    return G;
  }
  function libPgAdd(g, c) {
    var h = String(c.display_title || c.heading_path || '').replace(/^\[.*?\]\s*/, '');
    g.ids.push({ id: c.chunk_id, h: h });
    if (c.page_from) g.pt = Math.max(g.pt, c.page_to || c.page_from);
    var hd = h.split(/\s*>\s*/).pop().replace(/^\d{1,3}쪽\s+/, '');   /* '1쪽 표지' → '표지'(쪽 번호는 묶음 이름에 이미 있음) */
    if (hd && !/^절 ?\d+$/.test(hd) && g.full.indexOf(h) < 0) { g.heads.push(hd); g.full.push(h); }
  }
  function libPgLabel(g) { return g.pt > g.p ? g.p + '–' + g.pt + '쪽' : g.p + '쪽'; }
  function openLibPage(i) {
    var P = LIB.pg; if (!P || !P.groups[i]) return;
    var d = P.doc, g = P.groups[i], n = P.groups.length, title = String(d.title || '').replace(/^\d{1,2}_\s*/, '');
    var o = srvOrigUrl(d.doc_id, g.p), last = '', pimg = '';
    for (var pp = g.p; pp <= g.pt; pp++) pimg += libPageThumb(d.doc_id, pp, libTitle(d.title));
    var nav = '<div class="row" style="gap:8px;flex-wrap:wrap">'
      + (i > 0 ? '<button class="btn sm ghost" data-lpg="' + (i - 1) + '">← ' + esc(libPgLabel(P.groups[i - 1])) + '</button>' : '')
      + (i < n - 1 ? '<button class="btn sm ghost" data-lpg="' + (i + 1) + '">' + esc(libPgLabel(P.groups[i + 1])) + ' →</button>' : '')
      + (o ? '<a class="btn sm" href="' + esc(o) + '" target="_blank" rel="noopener">원문 PDF ' + g.p + '쪽 열기 ↗</a>' : '')
      + '<button class="btn sm ghost" data-srvdoc="' + esc(d.doc_id) + '">이 문서 목차</button></div>';
    var body = g.ids.map(function (x) {
      var hd = x.h && !/^절 ?\d+$/.test(x.h) && x.h !== last ? '<div class="dv-h" style="margin-top:14px;font-size:13.5px">' + esc(x.h.split(/\s*>\s*/).pop()) + '</div>' : '';
      last = x.h || last;
      return hd + '<div class="dv" data-pgc="' + esc(x.id) + '"><p class="muted" style="font-size:12.5px">불러오는 중…</p></div>';
    }).join('');
    $('#drawer').innerHTML = '<div class="drawer-h"><div style="min-width:0"><div class="row" style="flex-wrap:wrap;gap:6px"><span class="pill acc">' + esc(d.event_scope === 'coex' ? '코엑스 규정·안내' : ex().short + ' 공식 자료') + '</span><span class="pill">' + (i + 1) + ' / ' + n + '</span></div><h2 style="font-size:17px;margin-top:8px">' + esc(title) + '</h2><div class="muted" style="font-size:13px">' + esc(libPgLabel(g) + (g.heads.length ? ' · ' + g.heads.join(' · ') : '')) + '</div></div><button class="icon-btn" data-act="close" aria-label="닫기">' + ic('x') + '</button></div>'
      + '<div class="drawer-b">' + nav + '<section>' + body + '</section>' + (pimg ? '<section><div class="dv-h">원문 쪽 그림</div>' + pimg + '</section>' : '') + nav + '</div>';
    $('#drawer').hidden = false; $('#scrim').hidden = false;
    var db = $('#drawer .drawer-b'); if (db) db.scrollTop = 0;
    $('#drawer').querySelectorAll('[data-pgc]').forEach(function (el) {
      EXPO_API.chunk(el.dataset.pgc).then(function (cr) { el.innerHTML = fmtChunk(String(cr.content || (cr.chunk || {}).content || '').replace(/^\[.*?\]\n?/, ''), []); }).catch(function () { el.innerHTML = '<p class="muted" style="font-size:12.5px">이 부분을 불러오지 못했어요.</p>'; });
    });
  }
  /* [SERVER] 원문 파일 링크(data/originals, 서버가 /api/documents/<id>/file 로 보냄). PDF는 #page=N 으로 쪽 이동 */
  function srvOrigUrl(docId, page) {
    if (!(window.EXPO_API && EXPO_API.on && docId)) return null;
    var d = (EXPO_API.documents || []).filter(function (x) { return x.doc_id === docId; })[0];
    if (!d || !d.original) return null;
    return EXPO_API.base + '/api/documents/' + encodeURIComponent(docId) + '/file' + (page ? '#page=' + page : '');
  }
  function srvOrigLink(docId, page, label) { var u = srvOrigUrl(docId, page); return u ? '<a class="btn sm ghost" href="' + esc(u) + '" target="_blank" rel="noopener">' + esc(label || ('원문' + (page ? ' p.' + page : '') + ' ↗')) + '</a>' : ''; }
  /* 목차 미리보기: 마크다운 표는 머리줄·구분줄을 빼고 칸을 ' · '로 이어 읽기 쉽게 */
  function tocPreview(t) {
    var L = String(t || '').split('\n'), out = [];
    for (var i = 0; i < L.length; i++) {
      var ln = L[i].trim();
      if (/^\|?\s*:?-{3,}/.test(ln)) continue;
      if (/^\|/.test(ln)) {   // 미리보기가 240자에서 잘려 끝 '|'가 없는 줄도 표 줄로 본다
        if (L[i + 1] && /^\|?\s*:?-{3,}/.test(L[i + 1].trim())) continue;   // 머리줄
        ln = ln.replace(/^\||\|$/g, '').split('|').map(function (x) { return x.trim(); }).filter(Boolean).join(' · ');
      }
      if (ln) out.push(ln);
    }
    return out.join(' / ').slice(0, 120);
  }
  /* 검증 배지: '대조 완료'여도 사람 검수 전·확인 필요·표 교정 같은 단서가 붙으면 노란색(초록은 단서 없는 대조 완료만) */
  function vStatusOk(vs) { vs = vs || ''; return /대조 완료|대조 일치|검수 완료/.test(vs) && !/필요|검수 전|확인 전|대조 전|검토 전|교정/.test(vs); }
  /* [SERVER] Library 문서 열람: 머리말 + 절 목차, 절을 누르면 원문 청크 */
  function openSrvDoc(id) {
    $('#drawer').innerHTML = '<div class="drawer-h"><div><span class="pill acc">공식 자료</span><h2 style="font-size:17px;margin-top:8px">불러오는 중…</h2></div><button class="icon-btn" data-act="close" aria-label="닫기">' + ic('x') + '</button></div>'; $('#drawer').hidden = false; $('#scrim').hidden = false;
    EXPO_API.document(id).then(function (r) {
      /* 2026-11-10 팀 결정(Q13-a): 한 줄 요약 → 본문(FAQ는 질문을 누르면 답이 펼쳐짐) → 그림 → 원문 열기 → 출처 정보 */
      var d = r.doc, ext = d.source_url && /^http/.test(d.source_url), isFaq = d.doc_type === 'FAQ' || /FAQ/.test(d.title || '');
      var clean = function (p) { return String(p || '').replace(/^\[.*?\]\n?/, ''); };
      var aud = (d.audience || []).join('·'), tp = (d.topics || []).filter(function (x) { return x && x !== d.doc_type; }).slice(0, 3).join(', ');
      var tocCh = r.chunks.filter(function (c, i) { return !(i === 0 && r.chunks.length > 1 && /^#\s+[^\n]{1,80}$/.test(String(c.preview || '').trim())); }), tocN = r.n_chunks - (r.chunks.length - tocCh.length);   /* 2026-11-18: 제목뿐인 첫 조각은 목차에서 뺌(화면만) */
      var summary = [d.doc_type || d.category, aud ? aud + ' 대상' : '', isFaq ? r.n_chunks + '개 문항' : tocN + '개 절', tp ? '주제 ' + tp : ''].filter(Boolean).join(' · ');
      var vOk = vStatusOk(d.validation_status);
      /* 2026-11-16: 한글(HWP)·엑셀 서식은 본문 조각(본문/미리보기 텍스트)을 펼쳐 보이지 않는다 — 요약과 원문 내려받기만 둔다.
         빈 서식의 칸 이름만 나열돼 읽을 내용이 없고, 원문 파일을 받아 쓰는 문서이기 때문. 챗봇의 근거 보기는 그대로 조각을 연다. */
      var srcU = ext ? String(d.source_url).split(/\s/)[0] : '', srcExt = ((srcU.match(/\.([a-z0-9]{3,4})(?:[?#].*)?$/i) || [])[1] || '').toLowerCase();
      var oext = String(d.original_ext || (d.original_name || '').replace(/^.*\./, '') || srcExt || ((d.source_file || d.title || '').match(/\.([a-z0-9]{3,4})$/i) || [])[1] || '').toLowerCase();
      var isSheet = /^(hwp|hwpx|xls|xlsx)$/.test(oext), isWord = /^(doc|docx)$/.test(oext);
      /* 내려받을 주소: 저장소에 있는 원문 파일, 없으면 출처가 파일 주소(…/리스트.xlsx)일 때 그 주소 */
      var dlUrl = d.original_url ? EXPO_API.base + d.original_url : (isSheet && srcExt === oext ? srcU : ''), fileOnly = isSheet && !!dlUrl;
      /* 워드(DOCX): 읽을 내용이 있는 문서 → 조각 목록 대신 본문 전체를 바로 펼쳐 보여 준다(조각이 많지 않을 때) */
      var grp = libAllGroups().filter(function (x) { return x.id === LIB_PKG_SET[d.doc_id]; })[0];
      var pkgDoc = !!grp && !d.original_url && !isFaq && r.n_chunks <= 12;   /* 마케팅 지원 패키지 업체 문서: 요약·목차 없이 본문을 바로 */
      var dwgList = d.doc_id === 'coex-table-floor-plans';   /* 도면 목록: 가진 도면은 그림으로 바로 보여 주고, 나머지는 이름을 누르면 공식 파일이 열리는 표로 */
      var bodyInline = (isWord && !isFaq && r.n_chunks <= 12) || pkgDoc || dwgList;
      if (fileOnly) summary = [d.doc_type || d.category, aud ? aud + ' 대상' : '', oext.toUpperCase() + ' 서식 파일', tp ? '주제 ' + tp : ''].filter(Boolean).join(' · ');
      var h = '<div class="drawer-h"><div><div class="row"><span class="pill acc">' + esc(d.event_scope === 'coex' ? '코엑스 규정·안내' : ex().short + ' 공식 자료') + '</span>' + (d.category ? '<span class="pill">' + esc(d.category) + '</span>' : '') + '</div><h2 style="font-size:17px;margin-top:8px">' + esc(String(d.title || '').replace(/^\d{1,2}_\s*/, '')) + '</h2></div><button class="icon-btn" data-act="close" aria-label="닫기">' + ic('x') + '</button></div><div class="drawer-b dv-doc">'
        + (grp ? '<div><button type="button" class="link-row" data-lgrp="' + grp.id + '">← ' + esc(grp.title) + '</button></div>' : '') + (pkgDoc ? '<section class="dv-sum" hidden>' : '<section class="dv-sum">') + '<div class="dv-h">' + (d.overview ? '요약' : '한 줄 요약') + (d.overview && d.overview.basis ? ' <span class="muted" style="font-weight:500;font-size:12px">· ' + esc(d.overview.basis) + '</span>' : '') + '</div>'
        + (d.overview ? '<p>' + esc(d.overview.text) + '</p><p class="muted" style="font-size:12.5px;margin-top:2px">' + esc(summary) + '</p>' : '<p>' + esc(summary) + '</p>')
        + '<span class="pill ' + (vOk ? 'ok' : 'warn') + '">' + esc(d.validation_status || '검증 상태 미확인') + '</span></section>';
      if (fileOnly) {
        h += '<section><div class="dv-h">원문 파일</div><p class="muted" style="font-size:13px;margin-bottom:8px">한글·엑셀 파일이라 화면에 본문을 풀어 쓰지 않아요. 원문 파일을 내려받아 확인하세요.</p><div class="row" style="gap:8px">'
          + '<a class="btn primary sm" href="' + esc(dlUrl) + '" target="_blank" rel="noopener">원문 ' + esc(oext.toUpperCase()) + ' 내려받기 ↓</a>'
          + (ext && srcU !== dlUrl ? '<a class="btn sm ghost" href="' + esc(String(d.source_url).split(/\s/)[0]) + '" target="_blank" rel="noopener">출처 페이지 ↗</a>' : '') + '</div></section>';
      } else if (bodyInline) {
        var att = pkgDoc ? (grp.items.filter(function (g) { return g[0] === d.doc_id; })[0] || []).slice(1).map(function (id) { return (EXPO_API.documents || []).filter(function (x) { return x.doc_id === id; })[0]; }).filter(Boolean) : [];
        if (dwgList) { var gal = DOCS.filter(function (x) { return x.ds === 'dwg' && x.img; });
          if (gal.length) h += '<section><div class="dv-h">도면 그림 ' + gal.length + '장 <span class="muted" style="font-weight:500">· 오른쪽 위 − / + 로 확대·축소</span></div>' + gal.map(function (x) { return '<div style="margin-bottom:14px"><div style="font-weight:600;font-size:13.5px;margin-bottom:6px">' + esc(x.title) + ' <span class="muted" style="font-weight:500">' + esc(x.facility + (x.year ? ' · ' + x.year : '')) + '</span></div><button type="button" class="img-thumb" data-imgv="' + esc(x.img) + '" data-alt="' + esc(x.title) + '"><img src="' + esc(x.img) + '" alt="' + esc(x.title) + '" loading="lazy"></button></div>'; }).join('') + '</section>'; }
        h += (dwgList ? '<section hidden>' : '<section>') + (pkgDoc ? '' : '<div class="dv-h">본문</div>') + (att.length ? '<div class="row" style="gap:8px;margin-bottom:10px">' + att.map(function (a) { return '<a class="btn sm" href="' + esc(EXPO_API.base + '/api/documents/' + encodeURIComponent(a.doc_id) + '/file') + '" target="_blank" rel="noopener">첨부 ' + esc((a.original_ext || '').toUpperCase()) + ' · ' + esc(libTitle(a.title)) + ' ↗</a>'; }).join('') + '</div>' : '') + r.chunks.map(function (c) {
          var hd = (c.display_title || c.heading_path || '').replace(/^\[.*?\]\s*/, '');
          return (hd && !pkgDoc && !/^절 ?\d+$/.test(hd) ? '<div class="dv-h" style="margin-top:14px;font-size:13.5px">' + esc(hd) + '</div>' : '') + '<div class="dv" data-inl="' + esc(c.chunk_id) + '"><p class="muted" style="font-size:12.5px">불러오는 중…</p></div>';
        }).join('') + '</section>';
      } else if (isFaq) {
        h += '<section><div class="dv-h">질문 '  + r.n_chunks + '개 <span class="muted" style="font-weight:500">· 질문을 누르면 답이 펼쳐져요</span></div><div class="faq">' + r.chunks.map(function (c) {
          var body = clean(c.preview), q = (body.match(/^Q\.\s*(.+)$/m) || [])[1] || (c.heading_path || '').replace(/^\[.*?\]\s*/, ''), ans = body.replace(/^Q\..*$/m, '').replace(/^\s*A\.\s*/m, '').trim();
          return '<details class="faq-i" data-faq="' + esc(c.chunk_id) + '"><summary><span class="faq-q">Q</span><span>' + esc(q) + '</span>' + ic('chev', ' width="14" height="14"') + '</summary><div class="faq-a" id="fa-' + esc(c.chunk_id.replace(/[^\w-]/g, '_')) + '">' + esc(ans).replace(/\n/g, '<br>') + '</div>' + (c.review_status && /사무국 확인/.test(c.review_status) ? '<div class="faq-warn">' + ic('alert', ' width="13" height="13"') + '문서마다 값이 달라요 · 사무국 확인 필요</div>' : '') + '</details>';
        }).join('') + '</div></section>';
      } else {
        var pgG = libPageGroups(d, tocCh);   /* 2026-11-23: 쪽 번호가 있는 PDF는 목차를 쪽 단위로 묶어 한 쪽의 절을 함께 연다(화면만, 챗봇 조각은 그대로) */
        if (pgG) h += '<section><div class="dv-h">본문 목차 <span class="muted" style="font-weight:500">' + pgG.length + '묶음 · 원문 쪽 기준 · 누르면 그 쪽의 내용이 함께 열려요</span></div><div style="display:flex;flex-direction:column;gap:6px">'
          + pgG.map(function (g, gi) { return '<button class="src-card" style="text-align:left" data-lpg="' + gi + '"><div class="h"><span class="tnum">' + esc(libPgLabel(g)) + '</span>' + (g.heads.length ? ' <span class="muted" style="font-weight:500">· ' + esc(g.heads.join(' · ')) + '</span>' : '') + '</div><div class="q">' + esc(tocPreview(clean(g.preview).replace(/^#+\s*/gm, '').replace(/\*\*/g, ''))) + '</div></button>'; }).join('') + '</div></section>';
        else h += '<section><div class="dv-h">본문 목차 <span class="muted" style="font-weight:500">' + tocN + '절 · 누르면 그 절의 원문이 열려요</span></div><div style="display:flex;flex-direction:column;gap:6px">'
          + tocCh.map(function (c) { return '<button class="src-card" style="text-align:left" data-src="' + esc(JSON.stringify({ srv: { chunk_id: c.chunk_id, doc_id: d.doc_id, title: d.title, page: c.page_from, heading: c.display_title || c.heading_path, quote: c.preview } })) + '"><div class="h">' + esc((c.display_title || c.heading_path || ('절 ' + c.seq)).replace(/^\[.*?\]\s*/, '')) + (c.page_from ? ' <span class="muted">p.' + c.page_from + (c.page_to && c.page_to !== c.page_from ? '–' + c.page_to : '') + '</span>' : '') + (c.page_from && d.original_inline ? ' <span class="pill acc" data-orig="' + esc(EXPO_API.base + d.original_url + '#page=' + c.page_from) + '" title="원문 PDF ' + c.page_from + '쪽 열기">원문 ↗</span>' : '') + (c.content_type !== '본문' ? ' <span class="pill n">' + esc(c.content_type) + '</span>' : '') + (!c.searchable ? ' <span class="pill n">검색 제외</span>' : '') + '</div><div class="q">' + esc(tocPreview(clean(c.preview))) + '</div></button>'; }).join('')
          + '</div></section>';
      }
      var seen = {}, imgs = r.chunks.map(function (c) { return c.loc; }).filter(function (l) { return l && /^img\/[\w.-]+\.(png|jpg)$/.test(l) && !seen[l] && (seen[l] = 1); });
      if (imgs.length) h += '<section><div class="dv-h">그림 ' + imgs.length + '장</div>' + imgs.map(function (l) { return '<button type="button" class="img-thumb" data-imgv="' + esc(l) + '" data-alt="' + esc(d.title) + ' 도면"><img src="' + esc(l) + '" alt="' + esc(d.title) + ' 도면" loading="lazy"></button>'; }).join('') + '<div class="muted" style="font-size:12px;margin-top:4px">처음엔 전체가 보여요. 오른쪽 위 − / + 로 확대·축소할 수 있어요. 본문 글은 이 도면을 읽어 적은 판독문이에요.</div></section>';
      if (LIB_PAGES[d.doc_id]) { var pgs = []; for (var pi = 1; pi <= LIB_PAGES[d.doc_id].n; pi++) pgs.push(libPageThumb(d.doc_id, pi, libTitle(d.title)));
        pgs = pgs.filter(Boolean);
        h += '<section><div class="dv-h">원문 쪽 그림 ' + pgs.length + '장 <span class="muted" style="font-weight:500">· 오른쪽 위 − / + 로 확대·축소</span></div>' + pgs.join('') + '</section>'; }
      h += (fileOnly ? '<section hidden>' : '<section>') + '<div class="dv-h">원문</div><div class="row" style="gap:8px">'
        + (d.original_url ? '<a class="btn primary sm" href="' + esc(EXPO_API.base + d.original_url) + '" target="_blank" rel="noopener">원문 ' + esc((d.original_name || '').replace(/^.*\./, '').toUpperCase() || '파일') + ' 열기 ↗</a>' : '')
        + (ext ? '<a class="btn sm' + (d.original_url ? ' ghost' : '') + '" href="' + esc(String(d.source_url).split(/\s/)[0]) + '" target="_blank" rel="noopener">출처 페이지 ↗</a>' : '')
        + (!d.original_url && !ext ? '<span class="muted" style="font-size:12.5px">원문 링크 없음' + (d.source_file ? ' · 파일: ' + esc(d.source_file) : '') + '</span>' : '') + '</div></section>'
        + '<section><div class="dv-h">출처 정보</div><dl class="meta-grid">' + (d.source_owner ? '<dt>발행</dt><dd>' + esc(d.source_owner) + '</dd>' : '') + (d.source_version && d.source_version !== '미확인' ? '<dt>버전</dt><dd>' + esc(d.source_version) + '</dd>' : '') + (d.collected_at ? '<dt>수집일</dt><dd class="tnum">' + esc(d.collected_at) + '</dd>' : '') + '<dt>검증</dt><dd>' + esc(d.validation_status || '—') + '</dd>' + (d.note ? '<dt>메모</dt><dd>' + esc(d.note) + '</dd>' : '') + '</dl></section></div>';
      $('#drawer').innerHTML = h;
      /* 워드 문서: 조각 본문을 차례로 불러와 그 자리에 채운다 */
      $('#drawer').querySelectorAll('[data-inl]').forEach(function (el) {
        EXPO_API.chunk(el.dataset.inl).then(function (cr) { el.innerHTML = fmtChunk(clean(cr.content || (cr.chunk || {}).content || ''), []); }).catch(function () { el.innerHTML = '<p class="muted" style="font-size:12.5px">이 부분을 불러오지 못했어요.</p>'; });
      });
      /* FAQ: 펼칠 때 답 전체를 불러온다(목록에는 앞부분만 있음) */
      $('#drawer').querySelectorAll('details.faq-i').forEach(function (el) {
        el.addEventListener('toggle', function () {
          if (!el.open || el.dataset.full) return; el.dataset.full = '1';
          EXPO_API.chunk(el.dataset.faq).then(function (cr) { var tx = clean(cr.content || (cr.chunk || {}).content || ''); if (!tx) return; var ans = tx.replace(/^Q\..*$/m, '').replace(/^\s*A\.\s*/m, '').trim(); var box = el.querySelector('.faq-a'); if (box && ans) box.innerHTML = esc(ans).replace(/\n/g, '<br>'); }).catch(function () {});
        });
      });
    }).catch(function (e) { $('#drawer').querySelector('h2').textContent = '불러오지 못했어요: ' + e.message; });
  }
  function openDoc(id) {
    var d = docOf(id), cs = CH.filter(function (c) { return c.doc === id; });
    $('#drawer').innerHTML = '<div class="drawer-h"><div><div class="row">' + (d.ds === 'dwg' ? '<span class="pill info">도면</span>' : d.ds === 'raw' ? '<span class="pill warn">RAW 삽입</span>' : '<span class="pill acc">COEX 웹</span>') + (d.extra ? '<span class="pill">원본 그림</span>' : valPill(d.ds === 'dwg' ? 'vision_extracted_needs_review' : d.status)) + '</div><h2 style="font-size:17px;margin-top:8px">' + esc(d.title) + '</h2><div class="muted" style="font-size:12.5px">' + esc(d.type) + (d.extra ? ' · 코엑스 홈페이지 도면 자료 · 그림만 있음' : ' · 수집 ' + d.date + ' · 청크 ' + cs.length) + '</div></div><button class="icon-btn" data-act="close" aria-label="닫기">' + ic('x') + '</button></div>'
      + '<div class="drawer-b">' + (srvOrigUrl('aisap-' + id) ? '<div>' + srvOrigLink('aisap-' + id, null, '원본 도면 파일 열기 ↗') + '</div>' : '') + (d.img ? '<button type="button" class="img-thumb" data-imgv="' + esc(d.img) + '" data-alt="' + esc(d.title) + '"><img src="' + d.img + '" alt="' + esc(d.title) + '"></button><div class="muted" style="font-size:12px;margin-top:4px">처음엔 전체가 보여요. 오른쪽 위 − / + 로 확대·축소할 수 있어요.</div>' : '') + hallDwgHtml(id) + cs.map(function (c) { return '<div class="chunk"><div class="row"><b style="font-size:13px">' + esc(c.sec) + '</b><span class="mono muted" style="font-size:10.5px">' + esc(c.id.split('#')[1]) + '</span></div>' + (d.ds === 'web' ? kbFmt(c) : d.ds === 'dwg' ? kbFmt(c, true) : '<p>' + hl(c.text) + '</p>') + '</div>'; }).join('')
      + (d.url ? '<p class="muted" style="font-size:12px;margin:0;word-break:break-all">출처 · ' + (d.url.indexOf('http') === 0 ? '<a href="' + esc(d.url) + '" target="_blank" rel="noopener">' + esc(d.url) + '</a>' : esc(d.url)) + '</p>' : '') + '</div>';
    $('#drawer').hidden = false; $('#scrim').hidden = false;
  }
  /* 2026-11-10 팀 피드백: 도면 그림 보기 — 처음엔 창 크기에 맞추고, + / − 로 확대·축소(마우스 휠·드래그로 이동) */
  var IV = { z: 1 };
  function openImg(src, alt) {
    var v = $('#imgview');
    if (!v) { v = document.createElement('div'); v.id = 'imgview'; v.className = 'imgview'; v.setAttribute('role', 'dialog'); v.setAttribute('aria-modal', 'true'); document.body.appendChild(v); }
    IV.z = 1;
    v.innerHTML = '<div class="iv-bar"><b class="iv-t">' + esc(alt || '그림') + '</b><div class="iv-tools"><button class="icon-btn" data-iz="out" aria-label="축소" title="축소">−</button><span class="iv-pct tnum" id="iv-pct">맞춤</span><button class="icon-btn" data-iz="in" aria-label="확대" title="확대">+</button><button class="btn sm ghost" data-iz="fit">창에 맞춤</button><a class="btn sm ghost" href="' + esc(src) + '" target="_blank" rel="noopener">새 탭 ↗</a><button class="icon-btn" data-iz="close" aria-label="닫기" title="닫기">' + ic('x') + '</button></div></div>'
      + '<div class="iv-body" id="iv-body"><img id="iv-img" src="' + esc(src) + '" alt="' + esc(alt || '') + '"></div>';
    v.hidden = false; ivApply();
    var b = $('#iv-body'), drag = null;
    b.addEventListener('wheel', function (e) { if (!e.ctrlKey && !e.metaKey) return; e.preventDefault(); ivZoom(e.deltaY < 0 ? 1.25 : 0.8); }, { passive: false });
    b.addEventListener('pointerdown', function (e) { if (IV.z <= 1) return; drag = { x: e.clientX, y: e.clientY, l: b.scrollLeft, t: b.scrollTop }; b.setPointerCapture(e.pointerId); b.classList.add('drag'); });
    b.addEventListener('pointermove', function (e) { if (!drag) return; b.scrollLeft = drag.l - (e.clientX - drag.x); b.scrollTop = drag.t - (e.clientY - drag.y); });
    b.addEventListener('pointerup', function () { drag = null; b.classList.remove('drag'); });
  }
  function ivZoom(f) { IV.z = f === 0 ? 1 : Math.max(1, Math.min(6, IV.z * f)); ivApply(); }
  function ivApply() { var i = $('#iv-img'), p = $('#iv-pct'), b = $('#iv-body'); if (!i) return; i.style.width = IV.z === 1 ? '' : (IV.z * 100) + '%'; i.classList.toggle('fit', IV.z === 1); b.classList.toggle('zoomed', IV.z > 1); if (p) p.textContent = IV.z === 1 ? '맞춤' : Math.round(IV.z * 100) + '%'; }
  function closeImg() { var v = $('#imgview'); if (v) { v.hidden = true; v.innerHTML = ''; } }
  document.addEventListener('keydown', function (e) { var v = $('#imgview'); if (!v || v.hidden) return; if (e.key === 'Escape') { e.stopImmediatePropagation(); closeImg(); } else if (e.key === '+' || e.key === '=') ivZoom(1.25); else if (e.key === '-') ivZoom(0.8); }, true);
  function closeDrawer() { $('#drawer').hidden = true; $('#scrim').hidden = true; var m = $('#modal'); if (m) m.hidden = true; }

  /* ================= 주최사 · 운영사 콘솔 ================= */
  function allInq() { return D.inquiries.concat(S.sent || []); }
  var inqSel = null, opTab = 'op', opSel = {};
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
    return '<div class="card"><div class="card-h"><h2>AI 브리핑</h2><span class="tag">AI</span></div><div class="card-b" style="display:flex;flex-direction:column;gap:10px">'
      + items.map(function (x) { return '<div class="verdict' + (x.need ? ' need' : '') + '">' + ic(x.i || 'alert', ' width="18" height="18" style="color:' + (x.need ? 'var(--bad)' : 'var(--accent)') + ';flex:none;margin-top:2px"') + '<div style="flex:1;min-width:0"><b>' + x.t + '</b><div class="t-desc">' + x.d + '</div>' + (x.src ? '<div style="margin-top:6px">' + cite(x.src) + '</div>' : '') + (x.go ? '<div style="margin-top:8px"><a class="btn sm" href="#' + x.go + '">' + x.btn + '</a></div>' : '') + '</div></div>'; }).join('') + '</div></div>';
  }
  function reqCard(r, actor) {
    var st = reqState(r), canAct = (actor === 'org' && st.stage === 'org') || (actor === 'op' && (st.stage === 'op' || st.stage === 'org'));
    return '<div class="card rq' + (opSel[r.id] && actor === 'op' ? ' sel' : '') + '"><div class="card-b" style="display:flex;flex-direction:column;gap:10px"><div class="row" style="justify-content:space-between;align-items:flex-start;flex-wrap:nowrap"><div style="min-width:0">'
      + '<div class="row">' + (actor === 'op' && canAct ? '<input type="checkbox" data-rqsel="' + r.id + '" aria-label="선택"' + (opSel[r.id] ? ' checked' : '') + '>' : '') + '<span class="pill">' + esc(r.type) + '</span><span class="role-pill ' + (r.from === 'org' ? 'org' : 'ex') + '" style="font-size:11px;padding:1px 8px">' + (r.from === 'org' ? '주최사' : '참가사') + '</span>' + stagePill(st) + (r.flag ? '<span class="pill bad">AI · ' + esc(r.flag) + '</span>' : '') + '</div>'
      + '<div class="t-title" style="margin-top:6px">' + esc(r.title) + '</div><div class="t-desc">' + esc(r.co) + ' · 부스 ' + esc(r.booth) + ' · ' + esc(r.file) + ' · 제출 ' + r.at + '</div></div>'
      + '<div style="text-align:right;flex:none"><div class="tnum" style="font-size:12px">마감 ' + md(r.due) + '</div>' + ddayHtml(r.due, st.stage === 'approved') + '</div></div>'
      + '<div class="row" style="justify-content:space-between">' + chainHtml(st) + '<span>' + cite(r.src) + '</span></div>'
      + (st.stage === 'rejected' && st.reason ? '<div class="reject"><b>반려 사유 · ' + (st.by === 'op' ? '운영사' : '주최사') + '</b> ' + esc(st.reason) + '</div>' : '')
      + (canAct ? '<div class="row" style="justify-content:flex-end"><button class="btn sm" data-rqno="' + r.id + '">반려</button><button class="btn sm primary" data-rqok="' + r.id + '">' + (actor === 'org' ? '검토 통과 · 운영사로' : st.stage !== 'op' ? '직권 승인' : '승인') + '</button></div>' : '')
      + '</div></div>';
  }
  function decide(id, ok, reason) {
    var r = reqAll().filter(function (x) { return x.id === id; })[0], st = reqState(r), me = S.role === 'organizer' ? 'org' : 'op';
    if (ok) S.req[id] = { stage: me === 'org' ? 'op' : 'approved', by: me };
    else S.req[id] = { stage: 'rejected', by: me, reason: reason };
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
  function viewOrgHome() {
    var e = D.exhibitions.approved, L = D.exhibitorsList, late = L.filter(function (x) { return x.late; });
    var newInq = allInq().filter(function (q) { return inqSt(q) === 'new'; }).length, mine = reqAll().filter(function (r) { return r.from === 'org'; });
    var h = ''; // 2026-11-10: 인사·AI 입력창 구역 삭제 (사용자 요청)
    h += '<section class="grid g-4">' + kpi('#org-exhibitors', '참가사', L.length, '곳', '독려 필요 ' + late.length + '곳', null)
      + kpi('#org-review', '서류 1차 검토', reqCount('org'), '건 대기', 'AI 의심 표시 1건', null, true)
      + kpi('#org-inbox', '새 문의', newInq, '건', 'AI 답변 초안 준비됨', null, true)
      + kpi('#org-relay', '운영사 승인 대기', mine.filter(function (r) { return reqState(r).stage === 'op'; }).length, '/ ' + mine.length + '건', '주최사가 올린 신청', null) + '</section>';
    h += '<section class="grid g-main"><div class="card"><div class="card-h"><h2>전시 준비 단계별 현황</h2><span class="muted" style="font-size:12px">참가사 ' + L.length + '곳 기준</span></div><div class="card-b stage-bars">'
      + D.orgStages.map(function (s) { var p = s.done / s.total; return '<div class="sb"><span style="min-width:0">' + esc(s.n) + '<br><span class="muted tnum" style="font-size:11.5px">마감 ' + s.due + '</span></span><div class="bar-track"><div class="bar-fill" style="width:' + Math.round(p * 100) + '%;' + (p < .5 ? 'background:var(--warn)' : '') + '"></div></div><span class="tnum" style="text-align:right">' + s.done + '/' + s.total + '</span></div>'; }).join('') + '</div></div>'
      + briefing([
        { need: true, t: '천장 배너 신청 1건이 기준 하중을 넘어요', d: '케이드라이브 로고 배너 2개 · 각 180kg. Hall C 1Point 적정 인양하중은 150kg이에요.', src: { chunk: 'coex-dwg-hall-c-ceiling-2024#01-rigging' }, go: 'org-review', btn: '검토하러 가기' },
        { t: '도면 마감(11.06)까지 6곳이 미제출이에요', d: '그린팩토리·도담테크는 서류 진행률이 30% 아래예요. 독려 알림을 보내 보세요.', i: 'bell', go: 'org-exhibitors', btn: '참가사 현황' },
        { t: '새 문의 ' + newInq + '건 중 3건은 근거 문서로 바로 답할 수 있어요', d: '화물출입구 크기, 천장 배너 하중, 커피머신 급배수', i: 'chat', go: 'org-inbox', btn: '문의 관리' }
      ]) + '</section>';
    return h;
  }
  var exSel = {}, exQ = '', revTab = 'org', inboxTab = 'all', issQ = '';
  var EXST = { late: ['bad', '지연'], fix: ['warn', '보완 중'], prog: ['n', '진행 중'], done: ['ok', '완료'] };
  function exStatus(e) { var d = exDocs(e), rj = exRejected(e); return e.late ? 'late' : rj ? 'fix' : d[0] === d[1] ? 'done' : 'prog'; }
  function viewOrgExhibitors() {
    var all = D.exhibitorsList, cnt = { late: 0, fix: 0, prog: 0, done: 0 }; all.forEach(function (e) { cnt[exStatus(e)]++; });
    var L = all.filter(function (e) { return fpass('ex', 'st', exStatus(e)) && fpass('ex', 'inq', e.inq ? 'y' : 'n') && (!exQ || (e.co + e.mgr + e.booth).indexOf(exQ) >= 0); });
    var nsel = Object.keys(exSel).filter(function (k) { return exSel[k]; }).length, allOn = L.length && L.every(function (e) { return exSel[e.co]; });
    var h = '<div class="page-h"><div><h1>참가사 현황</h1><p>참가사별 서류 진행률과 반려·문의를 한눈에 봐요.</p></div><button class="btn" data-act="nudgeall">' + ic('bell') + '지연 참가사 일괄 독려</button></div>';
    h += kstrip([{ l: '참가사', v: all.length, u: '곳' }, { l: '지연', v: cnt.late, u: '곳', c: 'bad' }, { l: '보완 중', v: cnt.fix, u: '곳', c: 'warn' }, { l: '진행 중', v: cnt.prog, u: '곳', c: 'n' }, { l: '완료', v: cnt.done, u: '곳', c: 'ok' }], '<span class="muted" style="font-size:12px">도면 마감 11.06 · 기술지원 11.16</span>');
    h += '<div class="toolbar">' + fchip('ex', 'st', '상태', Object.keys(EXST).map(function (k) { return [k, EXST[k][1], EXST[k][0], cnt[k]]; })) + fchip('ex', 'inq', '문의', [['y', '문의 있음'], ['n', '문의 없음']])
      + '<label class="search grow-s">' + ic('search', ' width="14" height="14"') + '<span class="sr">참가사 검색</span><input id="ex-q" placeholder="참가사·담당자·부스 검색" value="' + esc(exQ) + '"></label>'
      + '<div class="row" style="margin-left:auto"><button class="btn sm" data-act="exnudge"' + (nsel ? '' : ' disabled') + '>' + ic('bell') + '선택 ' + nsel + '곳 독려</button></div></div>';
    h += fsum(L.length, all.length, '곳', 'ex');
    if (!L.length) return h + '<div class="card">' + emptyState('search', '조건에 맞는 참가사가 없어요', '필터를 바꾸거나 초기화해 보세요.', ['<button class="btn sm" data-freset="ex">필터 초기화</button>']) + '</div>';
    h += '<div class="card"><div class="table-wrap tall freeze"><table class="stack hov"><thead><tr><th class="cbx"><input type="checkbox" data-exall="1" aria-label="전체 선택"' + (allOn ? ' checked' : '') + '></th><th>참가사</th><th>부스</th><th>담당</th><th>필수 서류</th><th>반려</th><th>문의</th><th>상태</th><th></th></tr></thead><tbody>'
      + L.map(function (e) {
        var d = exDocs(e), rj = exRejected(e), k = exStatus(e), on = !!exSel[e.co];
        return '<tr class="' + (on ? 'sel' : '') + '"><td class="cbx"><input type="checkbox" data-exsel="' + esc(e.co) + '" aria-label="' + esc(e.co) + ' 선택"' + (on ? ' checked' : '') + '></td><td><div class="t-title">' + esc(e.co) + (e.live ? ' <span class="pill acc">실시간</span>' : '') + '</div></td><td data-l="부스" class="tnum">' + esc(e.booth) + ' · ' + e.size + '㎡</td><td data-l="담당">' + esc(e.mgr) + '</td><td data-l="서류" style="min-width:140px">' + pctBar(d[0], d[1]) + '</td><td data-l="반려" class="tnum">' + (rj || '—') + '</td><td data-l="문의" class="tnum">' + (e.inq || '—') + '</td><td data-l="상태"><span class="pill ' + (EXST[k][0] === 'n' ? '' : EXST[k][0]) + '">' + EXST[k][1] + '</span></td><td><button class="rowmenu" data-rowmenu="ex|' + esc(e.co) + '" aria-label="' + esc(e.co) + ' 더 보기">' + ic('more') + '</button></td></tr>';
      }).join('') + '</tbody></table></div></div>'
      + '<p class="muted" style="font-size:12.5px;margin:0">㈜한빛로보틱스는 참가사 화면의 실제 상태가 반영돼요.</p>';
    return h;
  }
  function viewOrgReview() {
    var ex = reqAll().filter(function (r) { return r.from === 'ex'; }), stg = function (r) { var s = reqState(r).stage; return s === 'op' || s === 'approved' ? 'pass' : s; };
    var cnt = { org: 0, pass: 0, rejected: 0 }; ex.forEach(function (r) { cnt[stg(r)]++; });
    var L = ex.filter(function (r) { return stg(r) === revTab; });
    var h = '<div class="page-h"><div><h1>서류 1차 검토</h1><p>참가사 서류를 근거 문서와 대조해 운영사로 넘기거나 반려해요. 반려 사유는 AI가 근거와 함께 초안을 써 둬요.</p></div></div>';
    h += kstrip([{ l: '검토 대기', v: cnt.org, u: '건', c: 'info' }, { l: '통과', v: cnt.pass, u: '건', c: 'ok' }, { l: '반려', v: cnt.rejected, u: '건', c: 'bad' }, { l: 'AI 의심 표시', v: ex.filter(function (r) { return r.flag && stg(r) === 'org'; }).length, u: '건', c: 'warn' }]);
    h += utabs([['org', '검토 대기', cnt.org], ['pass', '통과', cnt.pass], ['rejected', '반려', cnt.rejected]], revTab, 'rvtab');
    var es = { org: ['검토할 서류가 없어요', '참가사가 서류를 내면 여기로 들어와요.'], pass: ['통과시킨 서류가 없어요', ''], rejected: ['반려한 서류가 없어요', ''] }[revTab];
    return h + (L.length ? L.map(function (r) { return reqCard(r, 'org'); }).join('') : '<div class="card">' + emptyState('check', es[0], es[1], ['<a class="btn sm" href="#org-exhibitors">참가사 현황 보기</a>']) + '</div>');
  }
  function viewOrgInbox() {
    var A = allInq(), ic2 = { all: A.length, new: 0, answered: 0, escalated: 0 }; A.forEach(function (q) { ic2[inqSt(q)]++; });
    var L = A.filter(function (q) { return inboxTab === 'all' || inqSt(q) === inboxTab; }).sort(function (a, b) { return (inqSt(a) === 'new' ? 0 : 1) - (inqSt(b) === 'new' ? 0 : 1); });
    var tabs = utabs([['all', '전체', ic2.all], ['new', '새 문의', ic2.new], ['answered', '답변 완료', ic2.answered], ['escalated', '운영사 이관', ic2.escalated]], inboxTab, 'ibtab');
    if (!L.length) return '<div class="page-h"><div><h1>문의 관리</h1><p>참가사 문의에 AI가 근거 문서로 답변 초안을 써 둬요.</p></div></div>' + tabs + '<div class="card">' + emptyState('chat', inboxTab === 'new' ? '새 문의를 모두 처리했어요' : '이 탭에 문의가 없어요', '새 문의가 오면 알림으로 알려 드려요.', ['<button class="btn sm" data-ibtab="all">전체 보기</button>']) + '</div>';
    if (!inqSel || !L.filter(function (q) { return q.id === inqSel; }).length) inqSel = L[0].id;
    var q = L.filter(function (x) { return x.id === inqSel; })[0], st = inqSt(q);
    var stp = function (s) { return { new: '<span class="pill bad">새 문의</span>', answered: '<span class="pill ok">답변 완료</span>', escalated: '<span class="pill warn">운영사 이관</span>' }[s]; };
    var res = answer(q.ask), draft = (S.inq[q.id] || {}).reply || q.draft || (res.html || '').replace(/<[^>]+>/g, '').replace(/\[\d\]/g, '').replace(/\s+/g, ' ').trim();
    var h = '<div class="page-h"><div><h1>문의 관리</h1><p>참가사 문의에 AI가 근거 문서로 답변 초안을 써 둬요. 확인하고 보내거나, 시설 문제는 운영사로 넘겨요.</p></div></div>' + tabs;
    h += '<div class="inbox"><div class="card" style="overflow:hidden;align-self:start">' + L.map(function (x) { return '<button class="inq' + (x.id === inqSel ? ' on' : '') + '" data-inq="' + x.id + '"><span class="top"><span>' + esc(x.co) + ' · ' + esc(x.who) + '</span><span class="tnum">' + x.at + '</span></span><span style="font-size:13.5px;font-weight:' + (inqSt(x) === 'new' ? 700 : 400) + '">' + esc(x.q) + '</span><span>' + stp(inqSt(x)) + '</span></button>'; }).join('') + '</div>';
    h += '<div class="card"><div class="card-h"><h2>' + esc(q.co) + ' · ' + esc(q.who) + '</h2>' + stp(st) + '</div><div class="card-b" style="display:flex;flex-direction:column;gap:14px"><div class="msg-u" style="align-self:flex-start;max-width:100%">' + esc(q.q) + '</div>'
      + '<div class="msg-a" style="max-width:100%">' + (res.steps ? '<div class="muted" style="font-size:12px">AI가 ' + res.steps.length + '가지 업무를 진행했어요 · ' + esc(res.steps.map(function (s) { return s[0]; }).join(' → ')) + '</div>' : '') + (res.hold ? '<div class="hold">' + ic('alert', ' width="16" height="16" style="flex:none;margin-top:2px"') + '<span><b>확정 보류</b> · ' + esc(res.hold) + ' 운영사 이관을 권해요.</span></div>' : '') + '</div>'
      + '<div class="field"><label for="inq-reply">답변 <span class="tag">AI 초안</span></label><textarea id="inq-reply" rows="6"' + (st !== 'new' ? ' readonly' : '') + '>' + esc(draft) + '</textarea></div>'
      + (res.cites && res.cites.length ? '<div class="row"><span class="muted" style="font-size:12px">함께 보낼 근거</span>' + res.cites.map(function (c, i) { return cite(c, String(i + 1)); }).join('') + '</div>' : '')
      + (st === 'new' ? '<div class="row" style="justify-content:flex-end"><button class="btn" data-inqesc="' + q.id + '">운영사로 이관</button><button class="btn primary" data-inqok="' + q.id + '">' + ic('send') + '답변 보내기</button></div>' : '<p class="muted" style="margin:0;font-size:12.5px">' + (st === 'answered' ? '참가사에게 답변을 보냈어요.' : '운영사 현장 이슈로 넘겼어요. 운영사 화면에서 처리돼요.') + '</p>')
      + '</div></div></div>';
    return h;
  }
  function viewOrgMap() {
    var h = '<div class="page-h"><div><h1>부스 배정 맵</h1><p>Hall C 입실·공실 현황이에요. 공실을 누르면 참가사를 배정할 수 있어요.</p></div></div>';
    return h + '<div data-hallkey="c">' + mapBlock('c', { selAct: function (b) { return b.st === 'vacant' ? '<button class="btn sm" data-assign="' + b.id + '">참가사 배정</button>' : b.assigned ? '<button class="btn sm" data-unassign="' + b.id + '">배정 취소</button>' : ''; } }) + '</div>';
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
    D.venueSchedule.forEach(function (row) {
      h += '<div class="gl">' + row.hall + '</div><div class="gr">' + row.items.map(function (it) {
        var sd = new Date(new Date(it.s + 'T00:00:00') - it.setup * 864e5), sIso = sd.getFullYear() + '-' + String(sd.getMonth() + 1).padStart(2, '0') + '-' + String(sd.getDate()).padStart(2, '0');
        var a = pos(sIso), b = pos(it.s), c = pos(it.e) + 100 / N;
        return '<div class="bar setup" style="left:' + a + '%;width:' + (b - a) + '%" title="설치 ' + it.setup + '일"></div><div class="bar' + (it.ours ? ' ours' : '') + '" style="left:' + b + '%;width:' + (c - b) + '%" title="' + esc(it.n) + ' ' + md(it.s) + '~' + md(it.e) + '">' + (compact ? '' : esc(it.n)) + '</div>';
      }).join('') + '<div class="today-line" style="left:' + pos(D.today) + '%" title="오늘 11.05"></div></div>';
    });
    return h + '</div><div class="legend-row" style="margin-top:8px"><span><i style="background:var(--warn-weak)"></i>설치</span><span><i style="background:var(--accent-weak)"></i>전시</span><span><i style="background:var(--accent)"></i>스마트제조 엑스포</span><span><i style="background:var(--bad)"></i>오늘</span></div>';
  }
  function viewOpHome() {
    var iss = D.issues.filter(function (i) { return issueSt(i) !== 'done'; }), esc2 = allInq().filter(function (q) { return inqSt(q) === 'escalated'; }).length;
    var h = ''; // 2026-11-10: 인사·AI 입력창 구역 삭제 (사용자 요청)
    h += '<section class="grid g-4">' + kpi('#op-approvals', '운영사 승인 대기', reqCount('op'), '건', '참가사·주최사 신청', null)
      + kpi('#op-approvals', '주최사 검토 중', reqCount('org'), '건', '직권 처리 가능', null)
      + kpi('#op-issues', '현장 이슈', iss.length, '건 진행', '긴급 ' + iss.filter(function (i) { return i.lvl === 'high'; }).length + ' · 이관 문의 ' + esc2, null)
      + kpi('#op-schedule', '11~12월 행사', D.venueSchedule.reduce(function (n, r) { return n + r.items.length; }, 0), '건', '5개 홀 · 오늘 기준', null) + '</section>';
    h += '<section class="card"><div class="card-h"><h2>전시장 일정</h2><a class="link-row" href="#op-schedule">크게 보기 →</a></div><div class="card-b">' + gantt(true) + '</div></section>';
    h += '<section class="grid g-main">' + briefing([
      { need: true, t: '위험물(LPG) 반입 허가 1건이 승인 대기예요', d: '알파모션 · C-118 시연용. 코엑스 승인 물품 여부와 안전관리 계획 확인이 필요해요.', src: { label: '이용안내서 p.57' }, go: 'op-approvals', btn: '승인함 열기' },
      { need: true, t: 'Hall B 급배수 누수 · 담당 미배정', d: '푸드테크 쇼(데모) B-214 · 10:40 접수', i: 'alert', go: 'op-issues', btn: '이슈 배정' },
      { t: '주최사 검토 단계에 하중 초과 의심 신청이 있어요', d: '케이드라이브 천장 배너 180kg > 1Point 150kg. 운영사가 직권으로 반려할 수 있어요.', src: { chunk: 'coex-dwg-hall-c-ceiling-2024#01-rigging' } }
    ]) + '<div class="card"><div class="card-h"><h2>최근 처리 이력</h2><a class="link-row" href="#op-log">전체 →</a></div><div class="card-b tl">' + logRows().slice(0, 6).map(function (l) { return '<div><i>✓</i><span><b class="tnum">' + l.at + '</b> · ' + esc(l.who) + ' · ' + esc(l.text) + '</span></div>'; }).join('') + '</div></div></section>';
    return h;
  }
  function viewOpApprovals() {
    var all = reqAll(), grp = function (r) { var s = reqState(r).stage; return s === 'approved' || s === 'rejected' ? 'done' : s; };
    var cnt = { op: 0, org: 0, done: 0 }; all.forEach(function (r) { cnt[grp(r)]++; });
    var L = all.filter(function (r) { return grp(r) === opTab && fpass('ap', 'from', r.from) && fpass('ap', 'type', r.type); });
    var nsel = Object.keys(opSel).filter(function (k) { return opSel[k]; }).length, allOn = opTab !== 'done' && L.length && L.every(function (r) { return opSel[r.id]; });
    var types = {}; all.forEach(function (r) { types[r.type] = 1; });
    var h = '<div class="page-h"><div><h1>통합 승인함</h1><p>참가사와 주최사가 올린 모든 신청을 최종 승인하거나 반려해요. 주최사 검토 중인 건도 직권으로 처리할 수 있어요.</p></div></div>';
    h += kstrip([{ l: '승인 대기', v: cnt.op, u: '건', c: 'warn' }, { l: '주최사 검토 중', v: cnt.org, u: '건', c: 'info' }, { l: '처리 완료', v: cnt.done, u: '건', c: 'ok' }, { l: '안전 관련', v: all.filter(function (r) { return grp(r) !== 'done' && (r.type === '위험물' || r.flag); }).length, u: '건', c: 'bad' }]);
    h += utabs([['op', '승인 대기', cnt.op], ['org', '주최사 검토 중', cnt.org], ['done', '처리 완료', cnt.done]], opTab, 'optab');
    h += '<div class="toolbar">' + fchip('ap', 'from', '올린 곳', [['ex', '참가사', 'acc'], ['org', '주최사', 'info']]) + fchip('ap', 'type', '구분', Object.keys(types).map(function (t) { return [t, t]; }))
      + (opTab !== 'done' ? '<label class="row" style="gap:6px;font-size:12.5px;color:var(--text-2)"><input type="checkbox" data-selall="1"' + (allOn ? ' checked' : '') + '>이 탭 전체 선택</label>' : '') + '</div>';
    h += fsum(L.length, cnt[opTab], '건', 'ap');
    if (opTab !== 'done') h += '<div class="bulkbar' + (nsel ? ' on' : '') + '"><span><b class="tnum">' + nsel + '건</b> 선택' + (nsel ? '' : ' · 카드의 체크박스를 눌러 고르세요') + '</span><div class="row"><button class="btn sm" data-act="selnone"' + (nsel ? '' : ' disabled') + '>선택 해제</button><button class="btn sm primary" data-act="batchok"' + (nsel ? '' : ' disabled') + '>' + ic('check') + nsel + '건 일괄 승인</button></div></div>';
    return h + (L.length ? L.map(function (r) { return reqCard(r, opTab === 'done' ? 'view' : 'op'); }).join('') : '<div class="card">' + emptyState('check', opTab === 'op' ? '승인할 신청이 없어요' : '해당하는 신청이 없어요', factive('ap') ? '필터 때문에 안 보일 수 있어요.' : '새 신청이 오면 알림으로 알려 드려요.', factive('ap') ? ['<button class="btn sm" data-freset="ap">필터 초기화</button>'] : []) + '</div>');
  }
  function viewOpSchedule() {
    return '<div class="page-h"><div><h1>전시장 일정</h1><p>2026년 11~12월 홀별 행사와 설치 기간이에요. 행사명은 스마트제조 엑스포를 빼고 모두 가상이에요.</p></div></div><div class="card"><div class="card-b table-wrap">' + gantt(false) + '</div></div>';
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
    var I = D.issues, cs = { new: 0, assigned: 0, done: 0 }; I.forEach(function (i) { cs[issueSt(i)]++; });
    h += kstrip([{ l: '긴급', v: I.filter(function (i) { return i.lvl === 'high' && issueSt(i) !== 'done'; }).length, u: '건', c: 'bad' }, { l: '미배정', v: cs.new, u: '건', c: 'warn' }, { l: '처리 중', v: cs.assigned, u: '건', c: 'info' }, { l: '완료', v: cs.done, u: '건', c: 'ok' }]);
    var halls = {}; I.forEach(function (i) { halls[i.hall] = (halls[i.hall] || 0) + 1; });
    h += '<div class="toolbar">' + fchip('iss', 'hall', '홀', Object.keys(halls).map(function (k) { return [k, k, null, halls[k]]; })) + fchip('iss', 'lvl', '등급', [['high', '긴급', 'bad'], ['mid', '보통', 'warn'], ['low', '낮음', 'n']]) + fchip('iss', 'st', '상태', [['new', '미배정', 'bad'], ['assigned', '처리 중', 'info'], ['done', '완료', 'ok']]) + '</div>';
    var IL = I.filter(function (i) { return fpass('iss', 'hall', i.hall) && fpass('iss', 'lvl', i.lvl) && fpass('iss', 'st', issueSt(i)); });
    h += fsum(IL.length, I.length, '건', 'iss');
    h += '<div class="card">' + (IL.length ? '' : emptyState('search', '조건에 맞는 이슈가 없어요', '', ['<button class="btn sm" data-freset="iss">필터 초기화</button>'])) + '<div class="table-wrap"' + (IL.length ? '' : ' hidden') + '><table class="stack hov"><thead><tr><th>이슈</th><th>홀</th><th>등급</th><th>담당</th><th>상태</th><th></th></tr></thead><tbody>'
      + IL.map(function (i) { var st = issueSt(i), team = (S.iss[i.id] || {}).team || i.team; return '<tr><td><div class="t-title">' + esc(i.title) + '</div><div class="t-desc">' + esc(i.ex) + ' · ' + i.at + '</div></td><td data-l="홀">' + i.hall + '</td><td data-l="등급">' + lv[i.lvl] + '</td><td data-l="담당"><label class="sr" for="tm-' + i.id + '">담당 팀</label><select id="tm-' + i.id + '" data-issteam="' + i.id + '"' + (st === 'done' ? ' disabled' : '') + '><option value="">선택</option>' + TEAMS.concat(team && TEAMS.indexOf(team) < 0 ? [team] : []).map(function (t) { return '<option' + (t === team ? ' selected' : '') + '>' + t + '</option>'; }).join('') + '</select></td><td data-l="상태">' + sp[st] + '</td><td>' + (st !== 'done' ? '<button class="btn sm" data-issdone="' + i.id + '">완료 처리</button>' : '') + '</td></tr>'; }).join('') + '</tbody></table></div></div>';
    var esq = allInq().filter(function (q) { return inqSt(q) === 'escalated'; });
    h += '<div class="card"><div class="card-h"><h2>주최사가 넘긴 문의</h2><span class="muted" style="font-size:12px">' + esq.length + '건</span></div><div class="card-b" style="display:flex;flex-direction:column;gap:10px">'
      + (esq.length ? esq.map(function (q) { var res = answer(q.ask); return '<div class="verdict"><span class="ck warn">!</span><div style="flex:1;min-width:0"><b>' + esc(q.q) + '</b><div class="t-desc">' + esc(q.co) + ' · ' + q.at + '</div>' + (res.cites && res.cites.length ? '<div class="row" style="margin-top:6px">' + res.cites.map(function (c, k) { return cite(c, String(k + 1)); }).join('') + '</div>' : '<div class="t-desc" style="margin-top:4px">근거 문서 없음 · 운영사 판단 필요</div>') + '</div><button class="btn sm" data-inqdone="' + q.id + '">답변 완료</button></div>'; }).join('') : emptyState('chat', '넘어온 문의가 없어요', '주최사가 시설 문의를 이관하면 여기로 와요.')) + '</div></div>';
    return h;
  }
  var LOG_SEED = [{ at: '11.04 17:40', who: '운영사', text: '승인 · ㈜한빛로보틱스 · 참가업체 디렉토리 정보' }, { at: '11.04 16:05', who: '주최사', text: '반려 · ㈜한빛로보틱스 · 부스 디자인 도면 (Lay-out)' }, { at: '11.04 11:20', who: '운영사', text: '배정 · Hall A 화물출입구 2 반입 지연 → 홀매니저실' }];
  function logRows() { return (S.log || []).concat(LOG_SEED); }
  function viewOpLog() {
    var A = logRows(), L = A.filter(function (l) { return fpass('log', 'who', l.who); }), wc = {}; A.forEach(function (l) { wc[l.who] = (wc[l.who] || 0) + 1; });
    return '<div class="page-h"><div><h1>처리 이력</h1><p>세 역할이 승인·반려·배정한 기록이에요. 이 브라우저 안에서만 남아요.</p></div></div><div class="toolbar">' + fchip('log', 'who', '처리자', ['운영사', '주최사', '참가사'].map(function (k) { return [k, k, { 운영사: 'warn', 주최사: 'info', 참가사: 'acc' }[k], wc[k] || 0]; })) + '</div>' + fsum(L.length, A.length, '건', 'log') + '<div class="card"><div class="table-wrap tall"><table class="stack"><thead><tr><th>시각</th><th>처리자</th><th>내용</th></tr></thead><tbody>'
      + L.map(function (l) { return '<tr><td data-l="시각" class="tnum">' + l.at + '</td><td data-l="처리자"><span class="role-pill ' + (l.who === '운영사' ? 'op' : l.who === '주최사' ? 'org' : 'ex') + '">' + esc(l.who) + '</span></td><td data-l="내용">' + esc(l.text) + '</td></tr>'; }).join('') + '</tbody></table></div></div>';
  }

  /* ================= v3 · 피처링에서 가져온 공통 부품 ================= */
  /* 상태 탭(밑줄) + 건수 */
  function utabs(list, cur, attr) {
    return '<div class="utabs" role="tablist">' + list.map(function (t) { return '<button role="tab" aria-selected="' + (t[0] === cur) + '" data-' + attr + '="' + t[0] + '" class="' + (t[0] === cur ? 'on' : '') + '">' + t[1] + (t[2] != null ? '<em class="tnum">' + t[2] + '</em>' : '') + '</button>'; }).join('') + '</div>';
  }
  /* KPI 상태 스트립: 색 점 + 건수 한 줄 */
  function kstrip(items, extra) {
    return '<div class="kstrip">' + items.map(function (x) { return '<div class="ks"><span class="ks-l">' + (x.c ? '<i class="sdot ' + x.c + '"></i>' : '') + x.l + '</span><b class="tnum">' + x.v + (x.u ? '<small>' + x.u + '</small>' : '') + '</b></div>'; }).join('') + (extra ? '<div class="ks-x">' + extra + '</div>' : '') + '</div>';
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
  function fsum(shown, total, unit, pg) {
    return '<div class="fsum"><span>현재 조건 기준 <b class="tnum">' + shown + unit + '</b> / 전체 ' + total + unit + ' · 기준일 11.05</span>' + (pg && factive(pg) ? '<button class="link-row" data-freset="' + pg + '">' + ic('reset', ' width="13" height="13"') + ' 필터 초기화</button>' : '') + '</div>';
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
    var r = popAnchor.getBoundingClientRect(), w = p.offsetWidth, h = p.offsetHeight;
    var left = Math.min(Math.max(8, r.left), innerWidth - w - 8), top = r.bottom + 6;
    if (top + h > innerHeight - 8 && r.top - h - 6 > 8) top = r.top - h - 6;
    p.style.left = left + 'px'; p.style.top = Math.max(8, top) + 'px';
  }
  function closePop() { var p = $('#pop'); if (p) p.hidden = true; if (popAnchor) popAnchor.setAttribute('aria-expanded', 'false'); popAnchor = null; }
  function refreshPop(html) { var p = $('#pop'); if (p && !p.hidden) { p.innerHTML = html; placePop(); } }

  /* ---------- 알림 팝오버: 전체 / 읽지 않음 / 읽음 ---------- */
  var NOTI_SEED = {
    exhibitor: [{ id: 'ne1', from: '주최사', at: '11.03 16:05', t: '부스 디자인 도면이 반려됐어요', d: '통로 너비·벽면 이격거리 표기 누락 · 마감 11.06', go: 'submissions' }, { id: 'ne2', from: '운영사', at: '11.04 17:40', t: '참가업체 디렉토리 정보가 승인됐어요', go: 'submissions' }, { id: 'ne3', from: '주최사', at: '11.02 09:00', t: '기술지원 신청 취합 마감은 11.16이에요', go: 'schedule' }],
    organizer: [{ id: 'no1', from: '참가사', at: '11.05 09:12', t: '미래오토텍이 화물출입구 크기를 물어봤어요', go: 'org-inbox' }, { id: 'no2', from: 'AI', at: '11.05 08:50', t: '케이드라이브 천장 배너가 하중 기준을 넘는 것 같아요', d: '180kg > 1Point 150kg', go: 'org-review' }, { id: 'no3', from: '콜드메일', at: '11.04 18:20', t: '한결로봇·그리드AMR이 참가 제안에 회신했어요', go: 'org-mail' }],
    operator: [{ id: 'np1', from: '현장', at: '11.05 10:40', t: 'Hall B 급배수 누수가 접수됐어요', d: 'B-214 · 담당 미배정', go: 'op-issues' }, { id: 'np2', from: '주최사', at: '11.05 09:30', t: '기술지원 취합본 1차가 올라왔어요', go: 'op-approvals' }, { id: 'np3', from: '참가사', at: '11.03 11:00', t: '알파모션 위험물 반입 허가 신청이 들어왔어요', go: 'op-approvals' }]
  };
  var notiTab = 'all';
  function notis() {
    if (window.EXPO_API && EXPO_API.on && SRV.notices) /* [SERVER] 사무국 공지(서버)만 — 데모 공지는 섞지 않는다 */
      return SRV.notices.map(function (n) { return { id: 'srv' + n.id, from: n.author || '사무국', at: (n.created_at || '').slice(5, 10).replace('-', '.'), t: n.title, d: (n.body || '').slice(0, 120), src: null, isNew: true }; });
    return D.notices.map(function (n, i) { return { id: 'nt' + i + '-' + n.date, from: n.from, at: n.date, t: n.title, src: n.src, isNew: n.isNew }; });
  }
  function notisOld() {
    var me = D.roles[S.role].label;
    var L = (S.log || []).filter(function (l) { if (l.who === me) return false; return S.role === 'exhibitor' ? /한빛로보틱스/.test(l.text) : true; }).map(function (l) {
      var go = S.role === 'exhibitor' ? 'submissions' : S.role === 'organizer' ? (/문의/.test(l.text) ? 'org-inbox' : 'org-review') : (/문의|이슈/.test(l.text) ? 'op-issues' : 'op-approvals');
      return { id: 'l' + l.at + l.text, from: l.who, at: l.at, t: l.text, go: go };
    });
    return L.concat(NOTI_SEED[S.role] || []);
  }
  function unreadN() { return notis().filter(function (n) { return !S.notiRead[n.id]; }).length; }
  function notiHtml() {
    var L = notis(), un = L.filter(function (n) { return !S.notiRead[n.id]; }), rd = L.length - un.length;
    var shown = notiTab === 'unread' ? un : notiTab === 'read' ? L.filter(function (n) { return S.notiRead[n.id]; }) : L;
    return '<div class="pop-h"><b>공지 · 변경사항</b><div class="row" style="gap:10px"><button class="link-row" data-act="notiall"' + (un.length ? '' : ' disabled') + '>모두 읽기</button></div></div>'
      + utabs([['all', '전체', L.length], ['unread', '읽지 않음', un.length], ['read', '읽음', rd]], notiTab, 'ntab')
      + '<div class="noti-list">' + (shown.length ? shown.map(function (n) { return '<button class="noti' + (S.notiRead[n.id] ? '' : ' new') + '" data-noti="' + esc(n.id) + '" data-nsrc="' + (n.src ? esc(JSON.stringify(n.src)) : '') + '"><span class="nfrom">' + esc(n.from) + '</span><span class="nt">' + esc(n.t) + '</span>' + (n.d ? '<span class="nd">' + esc(n.d) + '</span>' : '') + '<span class="nat tnum">' + n.at + '</span></button>'; }).join('')
        : emptyState('bell', notiTab === 'unread' ? '읽지 않은 알림이 없어요' : '아직 알림이 없어요', '주최사·코엑스 공지와 변경사항이 여기로 모여요.')) + '</div>';
  }
  function paintBell() { var d = $('.topbar .dot'); if (d) d.hidden = !S.role || !unreadN(); var b = $('[data-act=noti]'); if (b) { var n = S.role ? unreadN() : 0; b.title = '공지 · 변경사항' + (n ? ' (새 ' + n + '건)' : ''); b.setAttribute('aria-label', b.title); } }

  /* ---------- "?" 화면 안내 팝오버 ---------- */
  var HELP = {
    home: { q: '대시보드에서 무엇을 보나요?', know: ['개막까지 남은 날과 준비 단계', '필수 서류·기술지원 신청 진행률', 'AI가 먼저 찾은 위험(반려 사유, 반입 규격)'], parts: ['전시 개막 D-day · 준비 단계', 'KPI 4개', '미완료 할 일 · AI가 찾은 것', '11월 달력'], warn: '공지·변경사항은 오른쪽 위 종 아이콘에 있어요.' },
    apply: { q: '신청 전에 무엇을 하나요?', know: ['신청 서류 체크리스트', '신청 마감 캘린더', '희망 홀의 도면 값'], parts: ['AI 입력창', '체크리스트', '마감 캘린더'] },
    schedule: { q: '세부 일정표는 어떻게 쓰나요?', know: ['담당자별 할 일과 마감', '항목을 누르면 세부 내용과 근거'], parts: ['체크리스트'], warn: '체크하면 대시보드 진행률에 바로 반영돼요. 달력은 대시보드에 있어요.' },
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
    'op-mail': { q: '협력업체 메일', know: ['전기·급배수·통신 등 협력업체에 일괄 안내·요청'], parts: ['이용 현황', '상태 탭', '3단계 편집기'], warn: '데모라 실제 메일은 나가지 않아요.' }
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
    else if (c.firstElementChild && !c.firstElementChild.classList.contains('card')) c.insertAdjacentHTML('afterbegin', '<div class="help-row">' + chip + '</div>');
    else if (c.firstElementChild && c.firstElementChild.classList.contains('card')) { c.firstElementChild.style.position = 'relative'; c.firstElementChild.insertAdjacentHTML('afterbegin', '<div class="hero-help">' + chip + '</div>'); }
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
    'op-mail': [['협력업체 회신 현황을 알려 드릴까요?', { q: '협력업체 회신 현황 알려줘' }]]
  };
  function nudgeHtml(cur) {
    var L = NUDGES[cur]; if (!L || S.nudgeOff[cur] || miniOpen) return '';
    var i = window.scrollY > 280 && L[1] ? 1 : 0;
    return '<div class="nudge" id="nudge" data-i="' + i + '" data-r="' + cur + '">' + ic('spark', ' width="15" height="15" style="flex:none"') + '<button class="nudge-t" data-nudgego="1">' + esc(L[i][0]) + '</button><button data-act="nudge-x" aria-label="이 화면에서 닫기">' + ic('x', ' width="14" height="14"') + '</button></div>';
  }
  function nudgeGo() {
    var n = $('#nudge'); if (!n) return; var a = NUDGES[n.dataset.r][+n.dataset.i][1];
    if (a.q) { S.active = null; go('assistant'); setTimeout(function () { ask(a.q, { fresh: true }); }, 30); }
    else if (a.go) go(a.go);
    else if (a.act === 'nudgeall') $('[data-act=nudgeall]') && $('[data-act=nudgeall]').click();
    else if (a.act === 'vacant') { MS.filter = 'vacant'; soft(); }
  }

  /* ---------- 행 ··· 메뉴 ---------- */
  function rowMenuPop(kind, id) {
    if (kind === 'ex') return '<div class="menu"><button data-nudge="' + esc(id) + '">' + ic('bell') + '독려 알림 보내기</button><button data-exmap="' + esc(id) + '">' + ic('map') + '부스 위치 보기</button><button data-go="org-review">' + ic('check') + '서류 검토로 가기</button></div>';
    if (kind === 'mail') return '<div class="menu"><button data-mopen="' + id + '">' + ic('doc') + '열기</button><button class="danger" data-mdel="' + id + '">' + ic('x') + '삭제</button></div>';
    return '';
  }

  /* ================= 콜드메일 일괄 발송 ================= */
  var MC = D.mailContacts, MT = D.mailTemplates, mailTab = 'all', mailEd = null;
  var MST = { new: ['', '미접촉'], sent: ['info', '발송함'], opened: ['acc', '열람'], replied: ['ok', '회신'], optout: ['bad', '수신 거부'] };
  function mailOwner() { return S.role === 'operator' ? 'operator' : 'organizer'; }
  function mailsAll() {
    var mine = (S.mails || []), ids = {}; mine.forEach(function (m) { ids[m.id] = 1; });
    return mine.concat(D.mailSeed.filter(function (m) { return !ids[m.id]; })).filter(function (m) { return m.owner === mailOwner() && !S.mailDel[m.id]; });
  }
  function contactOf(id) { return MC.prospect.concat(MC.partner).filter(function (c) { return c.id === id; })[0]; }
  function cst(c) { return S.cst[c.id] || c.st; }
  function merge(s, c) { return String(s || '').replace(/\{회사명\}/g, c.co).replace(/\{담당자\}/g, c.who).replace(/\{분야\}/g, c.cat).replace(/\{부스위치\}/g, 'Hall C 공실 구역'); }
  function mailCounts(L) { return { all: L.length, draft: L.filter(function (m) { return m.st === 'draft'; }).length, sent: L.filter(function (m) { return m.st === 'sent'; }).length }; }
  function monthUsed() { return mailsAll().filter(function (m) { return m.st !== 'draft'; }).reduce(function (n, m) { return n + m.to.length; }, 0) + 41; }
  function viewMail() {
    if (mailEd) return viewMailEditor();
    var op = S.role === 'operator', L = mailsAll(), cnt = mailCounts(L), sent = L.filter(function (m) { return m.st === 'sent'; });
    var nTo = sent.reduce(function (n, m) { return n + m.to.length; }, 0), nOpen = sent.reduce(function (n, m) { return n + m.open; }, 0), nRep = sent.reduce(function (n, m) { return n + m.reply; }, 0);
    var optout = (op ? MC.partner : MC.prospect.concat(MC.partner)).filter(function (c) { return cst(c) === 'optout'; }).length;
    var shown = L.filter(function (m) { return mailTab === 'all' || m.st === mailTab; });
    var h = '<div class="page-h"><div><h1>' + (op ? '협력업체 메일' : '콜드메일 발송') + '</h1><p>' + (op ? '전기·급배수·통신 협력업체에' : '협력업체와 개별섭외업체에') + ' 근거 문서 값이 들어간 메일을 한 번에 보내요.</p></div><div class="row"><button class="btn" data-help="' + route() + '">' + ic('book') + '발송 가이드</button><button class="btn primary" data-mx="new">+ 새 ' + (op ? '메일' : '콜드메일') + '</button></div></div>';
    h += infoBanner('send', '받는 사람 고르기 → AI 초안 → 확인·발송, 3단계예요', '받는 사람마다 {회사명}·{담당자}가 채워지고, 수신 거부한 곳은 자동으로 빠져요. 데모라 실제 메일은 나가지 않아요.', '<button class="btn sm" data-help="' + route() + '">사용 방법 보기</button>');
    h += kstrip([{ l: '보낸 메일', v: sent.length, u: '건' }, { l: '받은 곳', v: nTo, u: '곳' }, { l: '열람률', v: nTo ? Math.round(nOpen / nTo * 100) : 0, u: '%', c: 'acc' }, { l: '회신', v: nRep, u: '곳', c: 'ok' }, { l: '수신 거부', v: optout, u: '곳', c: 'bad' }], quota(monthUsed(), 500, '이번 달 발송'));
    h += utabs([['all', '전체', cnt.all], ['draft', '작성 중', cnt.draft], ['sent', '발송 완료', cnt.sent]], mailTab, 'mtab');
    if (!shown.length) return h + '<div class="card">' + emptyState('send', mailTab === 'draft' ? '작성 중인 메일이 없어요' : '아직 보낸 메일이 없어요', '받는 사람을 고르면 AI가 근거가 들어간 초안을 써 줘요.', ['<button class="btn primary sm" data-mx="new">+ 새 메일 쓰기</button>']) + '</div>';
    var stp = { draft: '<span class="pill warn">작성 중</span>', sent: '<span class="pill ok">발송 완료</span>' };
    h += '<div class="card"><div class="table-wrap"><table class="stack hov"><thead><tr><th>메일</th><th>받는 곳</th><th>열람</th><th>회신</th><th>상태</th><th>날짜</th><th></th></tr></thead><tbody>'
      + shown.map(function (m) {
        return '<tr class="clickrow" data-mopen="' + m.id + '"><td><div class="t-title trunc" data-tip="' + esc(m.title) + '">' + esc(m.title) + '</div><div class="t-desc"><span class="pill ' + (m.kind === 'partner' ? 'info' : 'acc') + '" style="font-size:10.5px">' + (m.kind === 'partner' ? '협력업체' : '개별섭외') + '</span> ' + esc(MT[m.tpl].n.split(' (')[0]) + '</div></td>'
          + '<td data-l="받는 곳" class="tnum">' + m.to.length + '곳</td><td data-l="열람" class="tnum">' + (m.st === 'sent' ? m.open + ' <span class="muted">(' + Math.round(m.open / m.to.length * 100) + '%)</span>' : '—') + '</td><td data-l="회신" class="tnum">' + (m.st === 'sent' ? m.reply : '—') + '</td><td data-l="상태">' + stp[m.st] + '</td><td data-l="날짜" class="tnum">' + esc(m.at) + '</td>'
          + '<td><button class="rowmenu" data-rowmenu="mail|' + m.id + '" aria-label="더 보기">' + ic('more') + '</button></td></tr>';
      }).join('') + '</tbody></table></div></div>';
    return h;
  }
  /* 편집기 */
  function newMail(kind, to) {
    kind = S.role === 'operator' ? 'partner' : (kind || 'prospect');
    mailEd = { id: 'mx' + Date.now(), step: 1, kind: kind, to: {}, tpl: kind === 'prospect' ? 'recruit' : 'quote', title: '', ad: kind === 'prospect', saved: nowStr().slice(6), pv: 0, q: '', excl: true };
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
  function edSubject(c) { return (mailEd.kind === 'prospect' && mailEd.ad ? '(광고) ' : '') + merge(mailEd.subject, c); }
  function viewMailEditor() {
    var E = mailEd, n = edTo().length, steps = ['받는 사람', '메일 작성', '확인·발송'];
    var h = '<div class="ed-head"><div class="row" style="min-width:0;flex:1"><span class="stepb">STEP ' + E.step + '</span><label class="sr" for="ed-title">메일 이름</label><input class="ed-title" id="ed-title" value="' + esc(E.title) + '">' + ic('pencil', ' width="15" height="15" style="color:var(--text-3)"') + '<span class="saved" id="ed-saved">자동 저장됨 ' + E.saved + '</span></div>'
      + '<div class="row"><button class="btn" data-mx="exit">나가기</button>' + (E.step > 1 ? '<button class="btn" data-mx="prev">이전</button>' : '') + (E.step < 3 ? '<button class="btn primary" data-mx="next"' + (edValid() ? '' : ' disabled') + '>다음</button>' : '<button class="btn primary" data-mx="send">' + ic('send') + n + '곳에 보내기</button>') + '</div></div>';
    h += '<ol class="stepper">' + steps.map(function (s, i) { return '<li class="' + (i + 1 < E.step ? 'done' : i + 1 === E.step ? 'on' : '') + '"><i>' + (i + 1 < E.step ? '✓' : i + 1) + '</i>' + s + '</li>'; }).join('') + '</ol>';
    if (E.step === 1) h += edStep1(); else if (E.step === 2) h += edStep2(); else h += edStep3();
    return h;
  }
  function edStep1() {
    var E = mailEd, pool = MC[E.kind], L = edPool(), n = edTo().length, op = S.role === 'operator';
    var pg = L, cats = {}; pool.forEach(function (c) { cats[c.cat] = (cats[c.cat] || 0) + 1; });
    var selectable = function (c) { var s = cst(c); return s !== 'optout' && !(E.excl && s === 'replied'); };
    var pgSel = pg.filter(selectable), allOn = pgSel.length && pgSel.every(function (c) { return E.to[c.id]; });
    var h = (op ? '' : '<div class="seg" role="group" aria-label="받는 사람 종류" style="max-width:420px"><button data-mkind="prospect" class="' + (E.kind === 'prospect' ? 'on' : '') + '">개별섭외업체 <span class="muted tnum">' + MC.prospect.length + '</span></button><button data-mkind="partner" class="' + (E.kind === 'partner' ? 'on' : '') + '">협력업체 <span class="muted tnum">' + MC.partner.length + '</span></button></div>');
    h += '<div class="toolbar">' + fchip('mr', 'cat', '분야', Object.keys(cats).map(function (k) { return [k, k, null, cats[k]]; }))
      + fchip('mr', 'st', '상태', Object.keys(MST).map(function (k) { return [k, MST[k][1], MST[k][0] || 'n', pool.filter(function (c) { return cst(c) === k; }).length]; }))
      + fchip('mr', 'past', E.kind === 'prospect' ? '참가 이력' : '코엑스 등록', (E.kind === 'prospect' ? ['2025 참가', '2024 참가', '미참가'] : ['코엑스 등록', '미등록']).map(function (k) { return [k, k]; }))
      + '<label class="search grow-s">' + ic('search', ' width="14" height="14"') + '<span class="sr">회사 검색</span><input id="mr-q" placeholder="회사·담당자·이메일 검색" value="' + esc(E.q) + '"></label>'
      + '<label class="row" style="gap:6px;font-size:12.5px;color:var(--text-2)"><input type="checkbox" data-mexcl="1"' + (E.excl ? ' checked' : '') + '>이미 회신한 곳 빼기</label></div>';
    h += fsum(L.length, pool.length, '곳', 'mr');
    if (!L.length) return h + '<div class="card">' + emptyState('search', '조건에 맞는 곳이 없어요', '필터를 바꾸거나 초기화해 보세요.', ['<button class="btn sm" data-freset="mr">필터 초기화</button>']) + '</div>' + edBar();
    h += '<div class="card"><div class="table-wrap tall freeze"><table class="hov"><thead><tr><th class="cbx"><input type="checkbox" data-mall="1" aria-label="보이는 곳 전체 선택"' + (allOn ? ' checked' : '') + '></th><th>회사</th><th>분야</th><th>담당</th><th>이메일</th><th>' + (E.kind === 'prospect' ? '참가 이력' : '코엑스 등록') + '</th><th>상태</th></tr></thead><tbody>'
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
    var h = '<div class="ed2"><div class="card"><div class="card-b" style="display:flex;flex-direction:column;gap:12px">'
      + '<div class="field"><label for="ed-tpl">템플릿</label><select id="ed-tpl" data-mtpl="1">' + tpls.map(function (k) { return '<option value="' + k + '"' + (k === E.tpl ? ' selected' : '') + '>' + esc(MT[k].n) + '</option>'; }).join('') + '</select></div>'
      + '<div class="field"><label for="ed-subj">제목 <span class="req">*</span></label><input id="ed-subj" value="' + esc(E.subject) + '">'
      + (E.kind === 'prospect' ? '<label class="row hint" style="gap:6px"><input type="checkbox" data-mad="1"' + (E.ad ? ' checked' : '') + '>제목 앞에 (광고) 붙이고 끝에 수신 거부 안내 넣기 <span class="pill warn" style="font-size:10.5px">권장</span></label>' : '') + '</div>'
      + '<div class="field"><label for="ed-body">본문 <span class="req">*</span></label><div class="row" style="gap:6px">' + ['{회사명}', '{담당자}', '{분야}', '{부스위치}'].map(function (t) { return '<button class="chip" data-mtag="' + t + '">' + t + '</button>'; }).join('') + '</div><textarea id="ed-body" rows="12">' + esc(E.body) + '</textarea><p class="hint"><span class="tnum" id="ed-len">' + E.body.length + '</span>자 · {중괄호} 자리는 받는 곳마다 바뀌어요</p></div>'
      + '<div><div class="t-desc" style="margin-bottom:6px">초안에 들어간 근거 · 원문 값으로 확인했어요</div><div class="row">' + MT[E.tpl].cites.map(function (s, i) { return cite(s, String(i + 1)); }).join('') + '</div></div>'
      + '<div class="row"><span class="t-desc">첨부</span><span class="chip">' + ic('clip', ' width="12" height="12"') + (E.kind === 'prospect' ? '참가 안내서(데모).pdf' : '설치 일정표(데모).xlsx') + '</span><span class="chip">' + ic('map', ' width="12" height="12"') + 'Hall C 부스 배치도(데모).png</span></div>'
      + '</div></div><div class="card pv"><div class="card-h"><h2>미리보기</h2><div class="row" style="gap:4px"><button class="icon-btn" style="width:28px;height:28px" data-mpv="-1" aria-label="이전 받는 곳">‹</button><span class="tnum muted" style="font-size:12px" id="pv-n">' + ((E.pv % to.length) + 1) + ' / ' + to.length + '</span><button class="icon-btn" style="width:28px;height:28px" data-mpv="1" aria-label="다음 받는 곳">›</button></div></div><div class="card-b" id="pv">' + pvHtml(c) + '</div></div></div>';
    return h;
  }
  function pvHtml(c) {
    var E = mailEd;
    return '<dl class="meta-grid"><dt>받는 사람</dt><dd>' + esc(c.who) + ' · ' + esc(c.co) + '<br><span class="mono muted">' + esc(c.email) + '</span></dd><dt>제목</dt><dd><b>' + esc(edSubject(c)) + '</b></dd></dl><div class="mail-body">' + esc(merge(E.body, c)).replace(/\n/g, '<br>') + (E.kind === 'prospect' && E.ad ? '<div class="optout">이 메일은 전시 참가 제안을 위해 보냈어요. 더 받지 않으려면 회신으로 "수신 거부"라고 보내 주세요.</div>' : '') + '</div>';
  }
  function paintPv() { var to = edTo().map(contactOf), c = to[mailEd.pv % to.length]; var p = $('#pv'); if (p && c) p.innerHTML = pvHtml(c); var n = $('#pv-n'); if (n) n.textContent = ((mailEd.pv % to.length) + 1) + ' / ' + to.length; var l = $('#ed-len'); if (l) l.textContent = mailEd.body.length; var nx = $('[data-mx=next]'); if (nx) nx.disabled = !edValid(); }
  function edStep3() {
    var E = mailEd, to = edTo().map(contactOf), pool = MC[E.kind];
    var excluded = pool.filter(function (c) { var s = cst(c); return s === 'optout' || (E.excl && s === 'replied'); }).length;
    var unknown = (E.subject + E.body).match(/\{[^}]+\}/g) || [], bad = unknown.filter(function (t) { return ['{회사명}', '{담당자}', '{분야}', '{부스위치}'].indexOf(t) < 0; });
    var checks = [[true, '받는 곳 ' + to.length + '곳 모두 {회사명}·{담당자}가 채워져요'], [!bad.length, bad.length ? '알 수 없는 자리표시 ' + bad.join(', ') + ' 가 있어요' : '알 수 없는 자리표시가 없어요'], [true, '수신 거부·' + (E.excl ? '이미 회신한 곳 ' : '') + excluded + '곳은 자동으로 뺐어요'], [true, '근거 값 ' + MT[E.tpl].cites.length + '개는 원문과 대조했어요']];
    if (E.kind === 'prospect') checks.push([E.ad, E.ad ? '제목에 (광고) 표기와 수신 거부 안내가 들어가요' : '(광고) 표기가 꺼져 있어요. 영리 목적 제안 메일이면 켜 두세요']);
    return '<div class="grid g-2"><div class="card"><div class="card-h"><h2>보내기 전 확인</h2></div><div class="card-b"><dl class="meta-grid"><dt>메일 이름</dt><dd>' + esc(E.title) + '</dd><dt>받는 곳</dt><dd>' + to.length + '곳 · ' + (E.kind === 'prospect' ? '개별섭외업체' : '협력업체') + '<div class="t-desc">' + esc(to.slice(0, 4).map(function (c) { return c.co; }).join(', ')) + (to.length > 4 ? ' 외 ' + (to.length - 4) + '곳' : '') + '</div></dd><dt>제목</dt><dd>' + esc(edSubject(to[0])) + '</dd><dt>템플릿</dt><dd>' + esc(MT[E.tpl].n) + '</dd></dl>'
      + '<div style="margin-top:14px">' + checks.map(function (x) { return '<div class="check-item"><span class="ck ' + (x[0] ? 'ok' : 'warn') + '">' + (x[0] ? '✓' : '!') + '</span><div style="font-size:13px">' + esc(x[1]) + '</div></div>'; }).join('') + '</div></div></div>'
      + '<div class="card"><div class="card-h"><h2>보내기 전에</h2></div><div class="card-b" style="display:flex;flex-direction:column;gap:12px"><p class="muted" style="font-size:13px;margin:0">받는 곳마다 따로 한 통씩 나가요. 다른 받는 사람의 주소는 보이지 않아요.</p><div class="verdict">' + ic('alert', ' width="16" height="16" style="flex:none;margin-top:2px;color:var(--warn)"') + '<div class="t-desc" style="margin:0">보낸 메일은 되돌릴 수 없어요. 데모라 실제로는 나가지 않고 상태만 바뀌어요.</div></div></div></div></div>';
  }
  function edSaveDraft() {
    var E = mailEd, m = { id: E.id, title: E.title || '제목 없는 메일', kind: E.kind, tpl: E.tpl, to: edTo(), at: nowStr(), st: 'draft', open: 0, reply: 0, owner: mailOwner(), subject: E.subject, body: E.body, ad: E.ad };
    S.mails = (S.mails || []).filter(function (x) { return x.id !== E.id; }); S.mails.unshift(m); save();
  }
  function openDraft(m) {
    mailEd = { id: m.id, step: 1, kind: m.kind, to: {}, tpl: m.tpl, title: m.title, subject: m.subject || MT[m.tpl].subject, body: m.body || MT[m.tpl].body, ad: m.ad !== false && m.kind === 'prospect', saved: nowStr().slice(6), pv: 0, q: '', excl: true };
    m.to.forEach(function (id) { mailEd.to[id] = true; });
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
    var c0 = contactOf(m.to[0]), subj = (m.kind === 'prospect' && m.ad !== false ? '(광고) ' : '') + merge(m.subject || MT[m.tpl].subject, c0);
    $('#drawer').innerHTML = '<div class="drawer-h"><div><div class="row"><span class="pill ' + (m.kind === 'partner' ? 'info' : 'acc') + '">' + (m.kind === 'partner' ? '협력업체' : '개별섭외') + '</span><span class="pill ' + lbl[m.st === 'sent' ? 'replied' : m.st][0] + '">' + (m.st === 'sent' ? '발송 완료' : '작성 중') + '</span></div><h2 style="font-size:17px;margin-top:8px">' + esc(m.title) + '</h2><div class="muted" style="font-size:12.5px">' + m.at + ' · ' + m.to.length + '곳</div></div><button class="icon-btn" data-act="close" aria-label="닫기">' + ic('x') + '</button></div>'
      + '<div class="drawer-b">' + (m.st === 'sent' ? kstrip([{ l: '받은 곳', v: m.to.length, u: '곳' }, { l: '열람', v: m.open, u: '곳', c: 'acc' }, { l: '회신', v: m.reply, u: '곳', c: 'ok' }]) : '')
      + '<div><div class="t-desc" style="margin-bottom:6px">받는 곳별 상태</div><div class="rcp">' + rs.map(function (r) { return '<div><span style="min-width:0"><b>' + esc(r.c.co) + '</b> <span class="muted">' + esc(r.c.who) + '</span></span><span class="pill ' + lbl[r.s][0] + '">' + lbl[r.s][1] + '</span></div>'; }).join('') + '</div></div>'
      + '<div><div class="t-desc" style="margin-bottom:6px">보낸 내용 · ' + esc(c0.co) + ' 기준</div><div class="quote"><b>' + esc(subj) + '</b><br><br>' + esc(merge(m.body || MT[m.tpl].body, c0)).replace(/\n/g, '<br>') + '</div><div class="row" style="margin-top:8px">' + MT[m.tpl].cites.map(function (s, i) { return cite(s, String(i + 1)); }).join('') + '</div></div>'
      + (m.reply ? '<div class="verdict"><span class="ck ok">↩</span><div><b>' + esc(contactOf(m.to[0]).co) + ' 회신</b><div class="t-desc">"' + (m.kind === 'prospect' ? '부스 3곳 정도 검토 중입니다. 안내서와 Hall C 잔여 위치를 보내 주세요.' : '설치기간 2일 모두 인원 배치 가능합니다. 견적서 첨부드립니다.') + '" (데모)</div></div></div>' : '')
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
    if (x === 'send') { var n = edTo().length; confirmModal(n + '곳에 메일을 보낼까요?', '받는 곳마다 {회사명}·{담당자}가 채워진 메일이 한 통씩 나가요. 보낸 메일은 되돌릴 수 없어요.<br><span class="muted" style="font-size:12.5px">데모라 실제로는 나가지 않아요.</span>', 'data-mx="sendgo"', n + '곳에 보내기'); return; }
    if (x === 'sendgo') { closeDrawer(); var k = sendMail(); render(); toast(k + '곳에 보냈어요. 데모라 실제 발송은 없어요.'); }
  }
  function refocus(id) { var el = $('#' + id); if (el) { el.focus(); var v = el.value; try { el.setSelectionRange(v.length, v.length); } catch (e) {} } }
  var qT;

  /* ---------- 이벤트 ---------- */
  document.addEventListener('click', function (ev) {
    var t = ev.target.closest('[data-orig],button,a,[data-src],sup.n,[data-booth],[data-poi],[data-mopen],.cday'); if (!t) return;
    var ds = t.dataset;
    if (t.closest('#pop .menu')) setTimeout(closePop, 0);
    if (ds.help) { ev.preventDefault(); openPop(t, helpPop(ds.help), 'help-pop'); return; }
    if (ds.fchip) { openPop(t, fchipPop(ds.fchip), 'fpop'); return; }
    if (ds.fclear) { var fp = ds.fclear.split('|'); (FL[fp[0]] = FL[fp[0]] || {})[fp[1]] = {}; soft(); return; }
    if (ds.freset) { FL[ds.freset] = {}; if (ds.freset === 'ex') exQ = ''; if (ds.freset === 'mr' && mailEd) mailEd.q = ''; soft(); return; }
    if (ds.rowmenu) { var rm = ds.rowmenu.split('|'); openPop(t, rowMenuPop(rm[0], rm.slice(1).join('|')), 'menu-pop'); return; }
    if (ds.ntab) { notiTab = ds.ntab; refreshPop(notiHtml()); return; }
    if (ds.noti) { S.notiRead[ds.noti] = true; save(); closePop(); paintBell(); if (ds.nsrc) openSrc(JSON.parse(ds.nsrc)); else toast('공지 원문 연결은 데모에서 안내만 보여줘요.'); return; }
    if (ds.nudgego) { nudgeGo(); return; }
    if (ds.rvtab) { revTab = ds.rvtab; render(); return; }
    if (ds.ibtab) { inboxTab = ds.ibtab; inqSel = null; render(); return; }
    if (ds.mtab) { mailTab = ds.mtab; render(); return; }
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
    if (ds.mode) { S.mode = ds.mode; hallSel = null; save(); location.hash = ds.mode === 'pre' ? 'apply' : 'home'; render(); return; }
    if (ds.flow) { homeFlow = +ds.flow; render(); return; }
    if (ds.go) { ev.preventDefault(); go(ds.go); return; }
    if (ds.q) { ev.preventDefault(); var r = route(); if (r !== 'assistant' && !miniOpen && !NAV_FOLLOW[ds.q]) { S.active = null; go('assistant'); setTimeout(function () { ask(ds.q, { fresh: true }); }, 30); } else ask(ds.q); return; }
    if (ds.send) { var ta = $('#' + ds.send), v = ta.value; ta.value = ''; if (!v.trim()) return; if (ds.send === 'home-q') { S.active = null; go('assistant'); setTimeout(function () { ask(v, { fresh: true }); }, 30); } else ask(v); return; }
    if (ds.steps) { var el = $('#st-' + ds.steps, t.parentNode.parentNode) || t.nextElementSibling; var open = t.getAttribute('aria-expanded') === 'true'; t.setAttribute('aria-expanded', String(!open)); t.nextElementSibling.hidden = open; return; }
    if (ds.rawk) { rawKind = ds.rawk; rawLast = null; $('#dev-b').innerHTML = devBody(); return; }
    if (ds.conv) { S.active = ds.conv; save(); paintThreads(); return; }
    /* 대화 기록 삭제: 누르면 그 줄에서 한 번 더 확인(삭제 / 취소). 이 브라우저에 저장된 기록만 지운다(되돌릴 수 없음) */
    if (ds.del) { delId = ds.del; renId = null; var l0 = $('#conv-list'); if (l0) l0.innerHTML = convList(); return; }
    if (ds.delno) { delId = null; var l1 = $('#conv-list'); if (l1) l1.innerHTML = convList(); return; }
    if (ds.delyes) {
      var n0 = S.chats.length;
      if (ds.delyes === 'all') { S.chats = []; S.active = null; }
      else { S.chats = S.chats.filter(function (c) { return c.id !== ds.delyes; }); if (S.active === ds.delyes) S.active = null; }
      delId = null; save(); var l2 = $('#conv-list'); if (l2) l2.innerHTML = convList(); paintThreads();
      toast(ds.delyes === 'all' ? '대화 기록 ' + n0 + '개를 지웠어요.' : '대화를 지웠어요.');
      return;
    }
    if (ds.ren) { renId = ds.ren; var l = $('#conv-list'); if (l) l.innerHTML = convList(); var ri = $('#ren-in'); if (ri) { ri.focus(); ri.select(); } return; }
    if (ds.own) { ownerModal(ds.own); return; }
    if (ds.ownsave) { var sel = document.querySelector('input[name=own]:checked'), oc = chatById(ds.ownsave); if (sel && oc) { oc.owner = sel.value; save(); } closeDrawer(); paintThreads(); toast('담당자를 ' + (sel ? sel.value : '') + '님으로 바꿨어요.'); return; }
    if (ds.xp) { var bx = t.closest('.xpbox'); if (bx) { var op = !bx.classList.contains('open'); bx.classList.toggle('open', op); t.setAttribute('aria-expanded', String(op)); } return; }
    if (ds.sf) { schedFilter = ds.sf; render(); return; }
    if (ds.stg != null) { schStage = ds.stg && ds.stg !== schStage ? ds.stg : null; render(); var pn = ds.stg && document.getElementById('stg-panel'); if (pn && pn.getBoundingClientRect().top > innerHeight - 120) pn.scrollIntoView({ behavior: 'smooth', block: 'start' }); else if (!schStage) { var c = document.querySelector('[data-stg="' + ds.stg + '"]') || document.querySelector('.stg-cards'); if (c && c.getBoundingClientRect().top < 0) c.scrollIntoView({ block: 'start' }); } return; }
    if (ds.subf) { subFilter = ds.subf; render(); return; }
    if (ds.lgrp) { openGroup(ds.lgrp); return; }
    if (ds.ltel != null) { LIB.telCat = ds.ltel; render(); return; }
    if (ds.lview) { LIB.view = ds.lview; render(); return; }
    if (ds.lgclear) { LIB.gq = ''; LIB.q = ''; LIB.docs = null; loadLib(); render(); return; }
    if (ds.lf) { libFilter = ds.lf; render(); return; }
    if (ds.pcat !== undefined) { LIB.pcat = ds.pcat; render(); return; }   /* 협력업체 리스트: 업종 고르기 */
    if (ds.lsrc) { libSrc = ds.lsrc; libFilter = 'all'; render(); return; }
    if (ds.chk) { checkSel = ds.chk; render(); return; }
    if (ds.precheck) { checkSel = ds.precheck; go('check'); return; }
    if (ds.cond) { S.cond[ds.cond] = ds.v === '1'; save(); render(); return; }
    if (ds.scond != null && ev.target.tagName === 'BUTTON') { S.srvCond[ds.scond] = ds.v === '' ? null : ds.v === '1'; save(); render(); return; } /* [SERVER] */
    if (ds.lcat != null) { LIB.category = ds.lcat; loadLib(); render(); return; } /* [SERVER] */
    if (ds.orig) { ev.stopPropagation(); window.open(ds.orig, '_blank', 'noopener'); return; } /* [SERVER] 원문 PDF 쪽 열기 */
    if (ds.lpg != null) { openLibPage(+ds.lpg); return; }   /* Library 쪽 묶음 */
    if (ds.srvdoc) { openSrvDoc(ds.srvdoc); return; } /* [SERVER] */
    if (ds.fb) { var fbm = activeChat(); EXPO_API.feedback(ds.log, ds.fb).then(function () { if (fbm && fbm.msgs[ds.mi]) { fbm.msgs[ds.mi].res.fb = ds.fb; save(); paintThreads(); } toast('평가를 기록했어요. 고마워요.'); }).catch(function () { toast('평가 기록에 실패했어요.'); }); return; } /* [SERVER] */
    if (ds.hall) { hallSel = ds.hall; MS.sel = MS.dest = null; MS.q = ''; soft(); return; }
    if (ds.lrole) { loginRole = ds.lrole; render(); return; }
    if (ds.lmode) { S.mode = ds.lmode; save(); render(); return; }
    if (ds.mm) { MS.mode = ds.mm; soft(); return; }
    if (ds.mf) { MS.filter = ds.mf; soft(); return; }
    if (ds.rot) { MS.angle += +ds.rot; if (mapRedraw) mapRedraw(); return; }
    if (ds.zm) { MS.zoom = Math.max(.6, Math.min(2.5, MS.zoom * +ds.zm)); if (mapRedraw) mapRedraw(); return; }
    if (ds.dest) { MS.dest = ds.dest; soft(); return; }
    if (ds.mclear) { MS.dest = null; soft(); return; }
    if (ds.booth) { MS.sel = ds.booth; soft(); return; }
    if (ds.poi) { MS.dest = ds.poi; soft(); return; }
    if (ds.cad) { openCad(ds.cad); return; }
    if (ds.assign) { assignModal(ds.assign); return; }
    if (ds.asgo) { var co = $('#as-co').value; S.assign[ds.asgo] = co; logPush('부스 배정 · ' + ds.asgo + ' → ' + co); save(); closeDrawer(); soft(); toast(ds.asgo + ' 부스를 ' + co + '에 배정했어요.'); return; }
    if (ds.unassign) { delete S.assign[ds.unassign]; logPush('배정 취소 · ' + ds.unassign); save(); soft(); return; }
    if (ds.rqok) { decide(ds.rqok, true); soft(); toast(S.role === 'organizer' ? '운영사 승인함으로 넘겼어요.' : '승인했어요. 참가사·주최사 화면에 바로 반영돼요.'); return; }
    if (ds.rqno) { rejectModal(ds.rqno); return; }
    if (ds.rjgo) { decide(ds.rjgo, false, $('#rj-text').value.trim() || '보완이 필요합니다.'); closeDrawer(); soft(); toast('반려 사유와 근거를 보냈어요.'); return; }
    if (ds.optab) { opTab = ds.optab; opSel = {}; render(); return; }
    if (ds.inq) { inqSel = ds.inq; soft(); return; }
    if (ds.inqok) { S.inq[ds.inqok] = { st: 'answered', reply: $('#inq-reply').value }; logPush('문의 답변 · ' + (allInq().filter(function (q) { return q.id === ds.inqok; })[0] || {}).co); save(); soft(); toast('참가사에게 답변을 보냈어요.'); return; }
    if (ds.inqesc) { S.inq[ds.inqesc] = { st: 'escalated' }; logPush('문의 이관 → 운영사 · ' + (allInq().filter(function (q) { return q.id === ds.inqesc; })[0] || {}).co); save(); soft(); toast('운영사 현장 이슈로 넘겼어요.'); return; }
    if (ds.inqdone) { S.inq[ds.inqdone] = { st: 'answered' }; logPush('이관 문의 답변 완료'); save(); soft(); return; }
    if (ds.issdone) { S.iss[ds.issdone] = Object.assign({}, S.iss[ds.issdone], { st: 'done' }); logPush('이슈 완료 · ' + D.issues.filter(function (i) { return i.id === ds.issdone; })[0].title); save(); soft(); return; }
    if (ds.nudge) { logPush('독려 알림 · ' + ds.nudge); save(); toast(ds.nudge + '에 서류 제출 독려 알림을 보냈어요. (데모)'); return; }
    if (ds.hallgo) { hallSel = ds.hallgo || hallSel; closeDrawer(); }
    if (ds.dw) { dwSel[hallSel] = ds.dw; render(); return; }
    if (ds.doc) { openDoc(ds.doc); return; }
    if (ds.bt) { if (ds.bt === 'scan') { toast('데모: 카메라 대신 명함 사진 업로드로 연결될 예정이에요.'); return; } boothTab = ds.bt; render(); return; }
    if (ds.upload) {
      var sid = ds.upload, sb = D.submissions.filter(function (x) { return x.id === sid; })[0], has = reqAll().filter(function (x) { return x.id === sid; }).length;
      if (!has && sb) S.extraReq.push({ id: sid, from: 'ex', co: '㈜한빛로보틱스', booth: 'C-228', type: sb.title.split(/[ (]/)[0], title: sb.title, file: sb.file || (sb.title + '.pdf'), at: '11.05', due: sb.due, stage: 'org', src: sb.src });
      S.req[sid] = { stage: 'org' }; S.sub[sid] = 'submitted'; save(); soft(); toast('제출했어요. 주최사 1차 검토 → 운영사 승인 순서로 진행돼요.'); return;
    }
    if (ds.mydel) { ev.stopPropagation(); var dk = ds.day; delMyTask(ds.mydel).then(function () { if (route() === 'home') { var keepA = popAnchor; render(); var cell = document.querySelector('.cday[data-day="' + dk + '"]'); if (cell) openPop(cell, dayPopHtml(dk), 'day-pop'); } toast('내 일정을 지웠어요.'); }, function (e) { toast('지우지 못했어요: ' + e.message); }); return; }
    if (ds.day && t.classList.contains('cday')) { openPop(t, dayPopHtml(ds.day), 'day-pop'); var mt = $('#my-title'); if (mt) mt.focus(); return; }
    if (ds.cstep) { checkStep = ds.cstep; render(); window.scrollTo(0, 0); return; }
    if (ds.imgv) { openImg(ds.imgv, ds.alt); return; }
    if (ds.iz) { if (ds.iz === 'close') closeImg(); else ivZoom(ds.iz === 'in' ? 1.25 : ds.iz === 'out' ? 0.8 : 0); return; }
    if (ds.copy) { var txt = ds.copy; try { navigator.clipboard.writeText(txt).then(function () { toast('복사했어요: ' + txt); }, function () { toast('번호를 길게 눌러 복사하세요: ' + txt); }); } catch (e) { toast('번호를 길게 눌러 복사하세요: ' + txt); } return; }
    var a = ds.act;
    if (!a) return;
    if (a === 'close') closeDrawer();
    else if (a === 'mini') { miniOpen = !miniOpen; renderFab(route()); }
    else if (a === 'judge') { runJudge(); } /* [SERVER] */
    else if (a === 'todopop') openPop(t, todoPopHtml(), 'todo-pop');
    else if (a === 'mytaskadd') { openPop(t, '<div class="pop-h"><b>내 일정 추가</b><button class="icon-btn" data-act="popclose" aria-label="닫기">' + ic('x') + '</button></div>' + myTaskForm(D.today), 'day-pop'); var mt2 = $('#my-title'); if (mt2) mt2.focus(); }
    else if (a === 'nudge-x') { S.nudgeOff[route()] = true; save(); renderFab(route()); }
    else if (a === 'noti') openPop(t, notiHtml(), 'noti-pop');
    else if (a === 'notiall') { notis().forEach(function (n) { S.notiRead[n.id] = true; }); save(); refreshPop(notiHtml()); paintBell(); }
    else if (a === 'notiset') toast('데모: 알림 설정은 연결 전이에요.');
    else if (a === 'popclose') closePop();
    else if (a === 'devmode') devModal();
    else if (a === 'rawsample') { $('#raw-text').value = RAW_SAMPLE[rawKind].map(function (o) { return JSON.stringify(o); }).join('\n'); rawLast = rawParse($('#raw-text').value, rawKind); $('#raw-res').innerHTML = rawResHtml(rawLast); }
    else if (a === 'rawcheck') { rawLast = rawParse($('#raw-text').value, rawKind); $('#raw-res').innerHTML = rawResHtml(rawLast); }
    else if (a === 'rawinsert') {
      var rr = rawParse($('#raw-text').value, rawKind); rawLast = rr;
      if (!rr.ok.length) { $('#raw-res').innerHTML = rawResHtml(rr) || '<p class="muted" style="margin:0;font-size:13px">넣을 데이터를 붙여넣거나 파일을 골라 주세요.</p>'; return; }
      t.disabled = true;
      RawStore.put(rr.ok).then(function () { rawRecs = rawRecs.concat(rr.ok); rawApply(rr.ok); rawLast = null; closeDrawer(); render(); toast(rr.ok.length + '건을 DB에 저장했어요.' + (rr.err.length ? ' 오류 ' + rr.err.length + '줄은 건너뛰었어요.' : '')); }, function () { t.disabled = false; toast('DB에 저장하지 못했어요. 다시 시도해 주세요.'); });
    }
    else if (a === 'rawclear') { RawStore.clear().then(function () { location.reload(); }); }
    else if (a === 'selnone') { opSel = {}; soft(); }
    else if (a === 'exnudge') { var cs2 = Object.keys(exSel).filter(function (k) { return exSel[k]; }); logPush('선택 독려 · ' + cs2.join(', ')); exSel = {}; save(); soft(); toast(cs2.length + '곳에 서류 제출 독려 알림을 보냈어요. (데모)'); }
    else if (a === 'newchat') { S.active = null; save(); paintThreads(); }
    else if (a === 'expand') { save(); try { window.parent.postMessage({ type: 'expo-lite-expand' }, location.origin); } catch (e) {} }
    else if (a === 'menu') { $('#side').classList.toggle('open'); }
    else if (a === 'sidetg') { S.sideMini = !S.sideMini; save(); $('.app').classList.toggle('side-mini', S.sideMini); t.setAttribute('aria-label', S.sideMini ? '사이드바 펴기' : '사이드바 접기'); t.title = t.getAttribute('aria-label'); t.setAttribute('aria-expanded', String(!S.sideMini)); }
    else if (a === 'theme') { S.theme = S.theme === 'dark' ? 'light' : 'dark'; save(); applyTheme(); if (mapRedraw) mapRedraw(); }
    else if (a === 'logout') { libSrc = null; schStage = null; S.role = null; save(); history.replaceState(null, '', location.pathname); render(); }
    else if (a === 'mclose') closeDrawer();
    else if (a === 'inquiry') inquiryModal();
    else if (a === 'iqsend') { var v = $('#iq-text').value.trim(); if (!v) { $('#iq-text').focus(); return; } S.sent.push({ id: 's' + Date.now(), co: '㈜한빛로보틱스', who: '김서윤', at: nowStr(), q: v, ask: v, st: 'new' }); logPush('문의 등록 · ㈜한빛로보틱스'); save(); closeDrawer(); toast('주최사 문의함에 보냈어요. 주최사로 로그인하면 확인할 수 있어요.'); }
    else if (a === 'relay') relayModal();
    else if (a === 'rlsend') { var ty = $('#rl-type').value, ti = $('#rl-title').value.trim() || ty; S.extraReq.push({ id: 'x' + Date.now(), from: 'org', co: '㈜스마트제조산업전람', booth: '전체', type: ty, title: ti, file: '(데모 첨부)', at: '11.05', due: '2026-11-23', stage: 'op', src: { label: '이용안내서 p.26' } }); logPush('운영사 신청 · ' + ti); save(); closeDrawer(); soft(); toast('운영사 통합 승인함에 올렸어요.'); }
    else if (a === 'batchok') { var ids = Object.keys(opSel).filter(function (k) { return opSel[k]; }); ids.forEach(function (id) { decide(id, true); }); opSel = {}; soft(); toast(ids.length + '건을 승인했어요.'); }
    else if (a === 'nudgeall') { var late = D.exhibitorsList.filter(function (e) { return e.late; }).map(function (e) { return e.co; }); logPush('일괄 독려 · ' + late.join(', ')); save(); toast(late.join(', ') + '에 독려 알림을 보냈어요. (데모)'); }
    else if (t.id === 'reset' || a === 'reset') {}
    else toast({ attach: '데모: 파일 첨부는 알림으로만 보여줘요.', forms: '데모: 양식 일괄 다운로드는 연결 전이에요.', view: '데모: 원본 파일 열기는 연결 전이에요.', reupload: '데모: 점검할 파일은 고정 예시를 써요.', report: '데모: 점검 요약 공유는 다음 단계에서 연결해요.', invite: '데모: 담당자 초대는 연결 전이에요.', pdf: '데모: 원문 PDF 열기는 연결 전이에요.', scan: '데모: 명함 스캔은 사진 업로드로 연결될 예정이에요.', req: '데모: 현장 요청을 접수한 것처럼 보여줘요.' }[a] || '데모 동작이에요.');
  });
  document.addEventListener('click', function (ev) {
    if (ev.target.closest('#reset')) { var keepR = S.role, keepT = S.theme; S = fresh(); S.role = keepR; S.theme = keepT; save(); hallSel = null; miniOpen = false; MS.sel = MS.dest = null; location.hash = keepR === 'organizer' ? 'org-home' : keepR === 'operator' ? 'op-home' : 'home'; render(); toast('데모 데이터를 처음 상태로 돌렸어요.'); }
    if (ev.target.closest('#apply-submit') && !ev.target.closest('#apply-submit').disabled) toast('데모: 신청서를 제출한 것으로 표시했어요. 실제 제출은 주최사 시스템에서 해요.');
    if (ev.target.closest('#drawing')) $('#drawing').classList.toggle('zoom');
    if (ev.target.id === 'scrim') closeDrawer();
    var pp = $('#pop'); if (pp && !pp.hidden) { if (popJust) popJust = false; else if (document.contains(ev.target) && !ev.target.closest('#pop')) closePop(); }
  });
  document.addEventListener('submit', function (ev) {
    if (ev.target.id !== 'my-form') return;
    ev.preventDefault();
    var dt = $('#my-date').value, ti = $('#my-title').value.trim();
    if (!ti) { $('#my-title').focus(); return; }
    if (!/^\d{4}-\d{2}-\d{2}$/.test(dt)) { $('#my-date').focus(); return; }
    var btn = ev.target.querySelector('button[type=submit]'); btn.disabled = true;
    addMyTask(dt, ti).then(function () { closePop(); if (route() === 'home') render(); toast(md(dt) + '에 내 일정을 넣었어요.'); }, function (e) { btn.disabled = false; toast('저장하지 못했어요: ' + e.message); });
  });
  document.addEventListener('keydown', function (ev) { if ((ev.key === 'Enter' || ev.key === ' ') && ev.target.classList && ev.target.classList.contains('cday')) { ev.preventDefault(); ev.target.click(); } });
  document.addEventListener('focusout', function (ev) { if (ev.target.id === 'ren-in') renSave(true); });
  document.addEventListener('change', function (ev) {
    var t = ev.target;
    if (t.name === 'own') { document.querySelectorAll('.own').forEach(function (l) { l.classList.toggle('on', l.contains(t)); }); }
    if (t.id === 'raw-file' && t.files && t.files[0]) { var fr = new FileReader(); fr.onload = function () { $('#raw-text').value = String(fr.result || ''); rawLast = rawParse(fr.result, rawKind); $('#raw-res').innerHTML = rawResHtml(rawLast); }; fr.readAsText(t.files[0]); }
    if (t.dataset.task) {
      S.done[t.dataset.task] = t.checked; save(); render();
      if (window.EXPO_API && EXPO_API.on && t.dataset.task.indexOf('srv-') === 0) { /* [SERVER] 완료 표시를 서버에 저장(세션별). EMS 상태 아님 */
        EXPO_API.setTodo(t.dataset.task.slice(4), t.checked).catch(function () { toast('완료 표시를 서버에 저장하지 못했어요(브라우저에는 남아요).'); });
      }
    }
    if (t.dataset.pre) { S.pre[t.dataset.pre] = t.checked; save(); render(); }
    if (t.dataset.rqsel) { opSel[t.dataset.rqsel] = t.checked; soft(); }
    if (t.dataset.selall) { document.querySelectorAll('[data-rqsel]').forEach(function (c) { opSel[c.dataset.rqsel] = t.checked; }); soft(); }
    if (t.dataset.fopt) { var fa = t.dataset.fopt.split('|'), fk = fa[0] + '|' + fa[1]; FL[fa[0]] = FL[fa[0]] || {}; FL[fa[0]][fa[1]] = FL[fa[0]][fa[1]] || {}; FL[fa[0]][fa[1]][fa.slice(2).join('|')] = t.checked; soft(); var na = $('[data-fchip="' + fk + '"]'); if (na) { openPop(na, fchipPop(fk), 'fpop'); popJust = false; } }
    if (t.dataset.exsel) { exSel[t.dataset.exsel] = t.checked; soft(); }
    if (t.dataset.exall) { document.querySelectorAll('[data-exsel]').forEach(function (c) { exSel[c.dataset.exsel] = t.checked; }); soft(); }
    if (t.dataset.mto) { mailEd.to[t.dataset.mto] = t.checked; soft(); }
    if (t.dataset.mall) { document.querySelectorAll('[data-mto]:not(:disabled)').forEach(function (c) { mailEd.to[c.dataset.mto] = t.checked; }); soft(); }
    if (t.dataset.mexcl) { mailEd.excl = t.checked; if (t.checked) edTo().forEach(function (id) { if (cst(contactOf(id)) === 'replied') delete mailEd.to[id]; }); soft(); }
    if (t.dataset.mtpl) { mailEd.tpl = t.value; mailEd.title = ''; applyTpl(); edSaved(); soft(); }
    if (t.dataset.mad) { mailEd.ad = t.checked; paintPv(); edSaved(); }
    if (t.dataset.issteam) { var iid = t.dataset.issteam; S.iss[iid] = { st: t.value ? 'assigned' : 'new', team: t.value }; if (t.value) logPush('이슈 배정 · ' + D.issues.filter(function (i) { return i.id === iid; })[0].title + ' → ' + t.value); save(); soft(); }
  });
  document.addEventListener('submit', function (ev) {
    var f = ev.target; ev.preventDefault();
    if (f.id === 'login-form') { S.role = loginRole; save(); var home = loginRole === 'organizer' ? 'org-home' : loginRole === 'operator' ? 'op-home' : (isPre() ? 'apply' : 'home'); if (location.hash === '#' + home) render(); else location.hash = home; render(); return; }
    if (f.id === 'booth-find') {
      var v = $('#booth-q').value.trim().toUpperCase().replace(/\s/g, ''), key = (f.closest('[data-hallkey]') || {}).dataset ? f.closest('[data-hallkey]').dataset.hallkey : 'c';
      if (/^\d+$/.test(v)) v = key.toUpperCase() + '-' + v;
      MS.q = v; var b = hmModel(key).booths.filter(function (x) { return x.id === v; })[0];
      if (b) { MS.sel = b.id; MS.dest = 'booth:' + b.id; soft(); } else toast(v + ' 부스를 찾지 못했어요. 예) ' + key.toUpperCase() + '-112');
    }
  });
  document.addEventListener('keydown', function (ev) {
    if (ev.target.id === 'ren-in') { if (ev.key === 'Enter' && !(ev.isComposing || ev.keyCode === 229)) { ev.preventDefault(); renSave(true); return; } if (ev.key === 'Escape') { renSave(false); return; } }
    if (ev.key === 'Escape') { if ($('#pop') && !$('#pop').hidden) closePop(); else closeDrawer(); }
    /* 2026-11-29: 한글 입력 중(조합 중) 엔터를 무시한다 — 안 그러면 보낸 뒤 마지막 글자('안내'의 '내')가 한 번 더 질문으로 나간다 */
    if (ev.key === 'Enter' && !(ev.isComposing || ev.keyCode === 229) && !ev.shiftKey && ev.target.tagName === 'TEXTAREA') { ev.preventDefault(); var b = ev.target.closest('.composer').querySelector('[data-send]'); if (b) b.click(); }
  });
  var libT;
  document.addEventListener('input', function (ev) { /* [SERVER] Library 검색 */
    if (ev.target.id === 'part-q') { var pv = ev.target.value; clearTimeout(libT); libT = setTimeout(function () { LIB.pq = pv.trim(); render(); var el = $('#part-q'); if (el) { el.focus(); el.setSelectionRange(el.value.length, el.value.length); } }, 250); }   /* 협력업체 리스트: 검색 */
    if (ev.target.id === 'lib-gq') { var gv = ev.target.value; clearTimeout(libT); libT = setTimeout(function () { LIB.gq = gv.trim(); LIB.q = LIB.gq; LIB.category = ''; if (LIB.gq && LIB.partners === null && EXPO_API.partners) { LIB.partners = false; EXPO_API.partners().then(function (r) { LIB.partners = r; if (route() === 'library') render(); }).catch(function () {}); } LIB.docs = LIB.gq ? [] : null; loadLib(); render(); var el = $('#lib-gq'); if (el) { el.focus(); el.setSelectionRange(el.value.length, el.value.length); } }, 350); return; }
    if (ev.target.id === 'lib-q') { var v = ev.target.value; clearTimeout(libT); libT = setTimeout(function () { LIB.q = v.trim(); loadLib(); }, 350); }
  });
  document.addEventListener('change', function (ev) { /* [SERVER] 조건 select·숫자 */
    var k = ev.target.dataset && ev.target.dataset.scond; if (k == null || ev.target.tagName === 'BUTTON') return;
    var v = ev.target.value; S.srvCond[k] = v === '' ? null : (ev.target.type === 'number' ? Number(v) : v); save();
  });
  document.addEventListener('input', function (ev) {
    var id = ev.target.id;
    if (id === 'ex-q' || id === 'mr-q') { var v = ev.target.value; clearTimeout(qT); qT = setTimeout(function () { if (id === 'ex-q') exQ = v.trim(); else if (mailEd) mailEd.q = v.trim(); soft(); refocus(id); }, 250); }
    if (id === 'ed-title' && mailEd) { mailEd.title = ev.target.value; edSaved(); }
    if (id === 'ed-subj' && mailEd) { mailEd.subject = ev.target.value; paintPv(); edSaved(); }
    if (id === 'ed-body' && mailEd) { mailEd.body = ev.target.value; paintPv(); edSaved(); }
  });
  document.addEventListener('keydown', function (ev) {
    if (ev.target.id === 'side-search' && ev.key === 'Enter' && !(ev.isComposing || ev.keyCode === 229) && ev.target.value.trim()) { var v = ev.target.value; ev.target.value = ''; S.active = null; go('assistant'); setTimeout(function () { ask(v, { fresh: true }); }, 30); }
  });

  var VIEWS = { home: function () { return VIEWS_home(); }, apply: viewApply, schedule: viewSchedule, submissions: viewSubmissions, check: viewCheck, assistant: viewAssistant, library: viewLibrary, halls: viewHalls, company: viewCompany, booth: viewBooth,
    'org-home': viewOrgHome, 'org-exhibitors': viewOrgExhibitors, 'org-review': viewOrgReview, 'org-inbox': viewOrgInbox, 'org-map': viewOrgMap, 'org-relay': viewOrgRelay,
    'op-home': viewOpHome, 'op-approvals': viewOpApprovals, 'op-schedule': viewOpSchedule, 'op-map': viewOpMap, 'op-issues': viewOpIssues, 'op-log': viewOpLog, 'org-mail': viewMail, 'op-mail': viewMail };
  var AFTER = { assistant: paintThreads, halls: mapAfter, 'org-map': mapAfter, 'op-map': mapAfter };
  window.addEventListener('hashchange', render);
  window.addEventListener('scroll', function () {
    var n = $('#nudge'); if (n) { var L = NUDGES[n.dataset.r], i = window.scrollY > 280 && L[1] ? 1 : 0; if (+n.dataset.i !== i) { n.dataset.i = i; var tx = n.querySelector('.nudge-t'); tx.textContent = L[i][0]; tx.classList.remove('swap'); void tx.offsetWidth; tx.classList.add('swap'); } }
    placePop();
  }, { passive: true });
  window.addEventListener('resize', placePop);
  /* [SERVER] 서버가 있으면 할 일을 팀 DB 점검 결과로 바꾸고 배너를 갱신한 뒤 그린다 */
  function bootstrap() {
    var b = document.querySelector('.banner span');
    if (window.EXPO_API && EXPO_API.on) {
      if (b) b.innerHTML = '<b>ED:ITION</b> · <b style="color:var(--accent)">서버 연결됨</b> · ' + esc(ex().name) + ' · 근거 expo.db(문서 ' + ((EXPO_API.health.knowledge_db || {}).documents || '?') + ') · LLM ' + esc(EXPO_API.health.llm || '') + ' · 회사·담당자는 가상 · 기준일 ' + D.today.replace(/-/g, '.');
      var hasLocal = Object.keys(S.srvCond).some(function (k) { return S.srvCond[k] != null && S.srvCond[k] !== ''; });
      (hasLocal ? Promise.resolve(null) : EXPO_API.profile().catch(function () { return null; })).then(function (p) {
        if (p && p.conditions && Object.keys(p.conditions).length) { S.srvCond = p.conditions; save(); }   // 서버에 저장된 조건 복원
        EXPO_API.notices().then(function (n) { SRV.notices = n; paintBell(); if (route() === 'home') render(); }).catch(function () {});
        EXPO_API.myTasks().then(function (m) { SRV.my = m.items || []; if (route() === 'home') render(); }).catch(function () {});   /* 2026-11-10: 달력의 내 일정 */
        return Promise.all([EXPO_API.checklist(S.srvCond, D.today), EXPO_API.todos().catch(function () { return { items: {} }; })]);
      }).then(function (r) {
        SRV.check = r[0]; D.tasks = EXPO_API.mapTasks(r[0].items);
        Object.keys(r[1].items || {}).forEach(function (k) { S.done['srv-' + k] = !!r[1].items[k].done; });  // 서버에 저장된 완료 상태 복원
        save(); render();
      }).catch(function () { render(); });
    } else {
      if (b) b.innerHTML = '<b>ED:ITION Lite</b> · 서버 없음 → 준비된 데모 답변 · 회사·전시회·계정은 가상 · 기준일 ' + D.today.replace(/-/g, '.');
      render();
    }
  }
  /* [EMBED] 작은 창과 큰 화면이 같은 대화 저장소를 쓴다: 한쪽이 저장하면 다른 쪽이 다시 읽는다 */
  if (EMBED) window.addEventListener('storage', function (ev) {
    if (ev.key !== KEY || !ev.newValue) return;
    try { var p2 = JSON.parse(ev.newValue); S.chats = p2.chats || []; S.active = p2.active || null; } catch (e) { return; }
    var cl = $('#conv-list'); if (cl) cl.innerHTML = convList(); paintThreads();
  });
  /* [EMBED] 바깥 화면(/desk/)이 보내는 테마·화면 전환·질문 */
  if (EMBED) window.addEventListener('message', function (ev) {
    if (ev.origin !== location.origin || ev.source !== window.parent) return;
    var d = ev.data || {};
    if (d.type === 'expo-desk-theme') { var th = d.theme === 'dark' ? 'dark' : 'light'; if (S.theme !== th) { S.theme = th; save(); applyTheme(); } }
    else if (d.type === 'expo-desk-route') { if (EMBED_ON[d.route] && route() !== d.route) go(d.route); }
    else if (d.type === 'expo-desk-ask') { var q = String(d.q || '').trim(); if (!q) return; S.active = null; if (route() !== 'assistant') go('assistant'); setTimeout(function () { ask(q, { fresh: true }); }, 60); }
  });
  if (window.EXPO_API) EXPO_API.init().then(bootstrap, bootstrap); else render();
  RawStore.all().then(function (L) { rawRecs = L || []; if (rawRecs.length) { rawApply(rawRecs); render(); } else if (!S.role) render(); }, function () {});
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
