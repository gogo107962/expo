/* EXPO DESK ↔ EXPO FLOW AI 서버 어댑터.
   - 서버(backend/devserver.py 또는 backend/app.py)가 같은 주소에서 돌고 있으면 켜지고(EXPO_API.on = true),
     없으면 꺼져서 app.js의 준비 답변·데모 판정이 그대로 동작한다(GitHub Pages 공유 링크 유지).
   - 부르는 API는 5개 + 기록 2개: /api/ask, /api/judge, /api/checklist, /api/conditions, /api/documents, /api/chunk, /api/ask_log 피드백.
   - 서버 응답 → 데모 화면 형식 변환(mapAnswer, mapTasks)은 여기서만 한다. app.js는 [SERVER] 표시한 곳에서 이 객체만 부른다.
   - window.EXPO_FETCH 가 있으면(inproc.js: 브라우저 안 Pyodide 백엔드) fetch 대신 그것을 쓴다 — 정적 데모 링크용. */
(function () {
  var API = {
    base: (window.EXPO_API_BASE || ''),   // 다른 주소의 서버를 쓰려면 index.html에서 window.EXPO_API_BASE = 'http://127.0.0.1:8000'
    on: false, event: 'sourcing2026', health: null, conditions: null, documents: null, session: null,
    init: function () {
      /* 2026-11-17 점검: 세션 값이 접속 시각('s'+시각)이라 짐작할 수 있었다 → 무작위 값으로(다른 사람의 조건·할 일을 세션 값을 맞혀 읽지 못하게) */
      function newSession() { try { var a = new Uint8Array(12); (window.crypto || window.msCrypto).getRandomValues(a); return 's' + Array.prototype.map.call(a, function (x) { return ('0' + x.toString(16)).slice(-2); }).join(''); } catch (e) { return 's' + Date.now().toString(36) + Math.random().toString(36).slice(2, 10); } }
      try { API.session = localStorage.getItem('expo-desk-session') || newSession(); localStorage.setItem('expo-desk-session', API.session); } catch (e) { API.session = 's0'; }
      return API.get('/api/health').then(function (h) {
        API.on = !!(h && h.ok); API.health = h;
        if (!API.on) return API;
        return Promise.all([API.get('/api/conditions?event_id=' + API.event).catch(function () { return []; }),
                            API.get('/api/documents').catch(function () { return []; })]).then(function (r) {
          var order = { enum: 0, number: 1, bool: 2 };
          API.conditions = (r[0] || []).slice().sort(function (a, b) { return (order[a.type] || 9) - (order[b.type] || 9); });  // 부스 유형 → 전기 kW → 예/아니오
          API.documents = r[1]; return API; });
      }).catch(function () { API.on = false; return API; });
    },
    get: function (p) { return (window.EXPO_FETCH || fetch)(API.base + p, { headers: { Accept: 'application/json' } }).then(API._res); },
    post: function (p, body) { return (window.EXPO_FETCH || fetch)(API.base + p, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) }).then(API._res); },
    _res: function (r) { return r.json().then(function (j) { if (!r.ok) { var e = new Error(j.error || ('HTTP ' + r.status)); e.detail = j.detail; e.status = r.status; throw e; } return j; }); },

    /* prev = 같은 대화의 바로 앞 질문(서버가 이해한 문장). 주면 "그럼 독립부스는요?" 같은 이어 묻는 질문을 서버가 앞 질문과 합쳐 이해한다 */
    ask: function (q, conditions, prev) {
      var cond = {}; Object.keys(conditions || {}).forEach(function (k) { if (conditions[k] != null && conditions[k] !== '') cond[k] = conditions[k]; });
      return API.post('/api/ask', { question: q, event_id: API.event, session: API.session + (API.role ? ':' + API.role : ''), conditions: Object.keys(cond).length ? cond : null, today: API.realToday(), prev: prev || null, role: API.role || null });   /* role: 운영사면 서버가 코엑스 공통 문서를 앞세워 찾는다 · 2026-11-19: 질문 기록(ask_log)의 세션도 역할별(세션:역할)로 나눈다 */
    },
    condLabel: function (a) { var v = a.value === true ? '예' : a.value === false ? '아니오' : a.value; return a.label + ' ' + v + (a.key === 'power_kw' ? 'kW' : ''); },
    /* 챗봇 답의 기준일은 데모 날짜(11.05)가 아니라 실제 오늘(이 컴퓨터 날짜)이다 — "지금 신청할 수 있어요?" 같은 물음에 지난 날짜를 지난 것으로 답하게 */
    /* 2026-11-23: desk 안에 끼워 열 때(?embed=1&day=YYYY-MM-DD)는 desk의 시연 기준일을 그대로 쓴다. 혼자 열면 예전처럼 실제 오늘 */
    realToday: function () { try { var q = new URLSearchParams(location.search); if (q.get('embed') && /^\d{4}-\d{2}-\d{2}$/.test(q.get('day') || '')) return q.get('day'); } catch (e) {} var d = new Date(), p = function (n) { return (n < 10 ? '0' : '') + n; }; return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()); },
    judge: function (conditions, today) { return API.post('/api/judge', { event_id: API.event, conditions: conditions || {}, today: today || null }); },
    checklist: function (profile, today) { return API.post('/api/checklist', { event_id: API.event, profile: profile || {}, today: today || null }); },
    put: function (p, body) { return (window.EXPO_FETCH || fetch)(API.base + p, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) }).then(API._res); },
    document: function (id) { return API.get('/api/documents/' + encodeURIComponent(id)); },
    notices: function () { return API.get('/api/notices?event_id=' + API.event); },
    library: function () { return API.get('/api/library?event_id=' + API.event); },
    docs: function (opts) { var p = '/api/documents?event_id=' + API.event + (opts.category ? '&category=' + encodeURIComponent(opts.category) : '') + (opts.q ? '&q=' + encodeURIComponent(opts.q) : ''); return API.get(p).then(function (a) { return opts.category || opts.q ? a : a; }); },
    docsCoex: function (opts) { var p = '/api/documents?event_id=coex' + (opts.category ? '&category=' + encodeURIComponent(opts.category) : '') + (opts.q ? '&q=' + encodeURIComponent(opts.q) : ''); return API.get(p); },
    profile: function () { return API.get('/api/profile?session=' + encodeURIComponent(API.session) + '&event_id=' + API.event); },
    setProfile: function (cond) { var c = {}; Object.keys(cond || {}).forEach(function (k) { if (cond[k] != null && cond[k] !== '') c[k] = cond[k]; }); return API.put('/api/profile', { session: API.session, event_id: API.event, conditions: c }); },
    todos: function () { return API.get('/api/todo?session=' + encodeURIComponent(API.session) + '&event_id=' + API.event); },
    setTodo: function (itemId, done) { return API.put('/api/todo', { session: API.session, event_id: API.event, item_id: itemId, done: !!done }); },
    myTasks: function () { return API.get('/api/my_tasks?session=' + encodeURIComponent(API.session) + '&event_id=' + API.event); },
    addMyTask: function (date, title) { return API.post('/api/my_tasks', { session: API.session, event_id: API.event, date: date, title: title }); },
    delMyTask: function (id) { return (window.EXPO_FETCH || fetch)(API.base + '/api/my_tasks/' + encodeURIComponent(id) + '?session=' + encodeURIComponent(API.session) + '&event_id=' + API.event, { method: 'DELETE', headers: { Accept: 'application/json' } }).then(API._res); },
    chunk: function (id) { return API.get('/api/chunk?chunk_id=' + encodeURIComponent(id)); },
    partners: function () { return API.get('/api/partners'); },   /* 2026-11-16: 협력업체 리스트(코엑스 전시장 등록업체) */
    contacts: function () { return API.get('/api/facts?event_id=' + API.event + '&kind=' + encodeURIComponent('연락처')).then(function (r) { return r.rows || []; }); },
    feedback: function (logId, fb) { return API.post('/api/ask_log/' + logId + '/feedback', { feedback: fb }); },

    /* 서버 답변 → 데모 대화 형식 {steps, hold, html, cites:[{srv}], follow, log_id}
       status: 근거 있음 / 사무국 확인 필요(문서끼리 다름) / 확인 필요(근거 없음·범위 밖) */
    mapAnswer: function (r) {
      /* 근거 카드에는 '답에 실제로 쓴 문장'을 함께 넘긴다(used) — 근거 서랍이 문서 전체 대신 그 부분을 먼저 보여준다 */
      var usedBy = {};
      (r.evidence || []).forEach(function (e) { if (e.chunk_id) (usedBy[e.chunk_id] = usedBy[e.chunk_id] || []).push({ t: e.display || e.sentence, s: e.sentence }); });
      var cites = (r.citations || []).map(function (c) {
        var u = (c.chunk_id && usedBy[c.chunk_id]) || [];
        return { srv: { chunk_id: c.chunk_id, doc_id: c.doc_id, title: c.title, page: c.page, loc: c.loc, url: c.source_url, heading: c.heading_path,
                        quote: (u.length ? u[0].t : (c.quote || c.text || '')).replace(/ \| /g, ' · ').slice(0, 300), review: c.review_status, human: c.human_transcribed, used: u.slice(0, 4) } };
      });
      /* 답을 보류한 경우: 서버가 뜻이 가까운 문서(near — 임베딩 검색일 때만)를 주면 근거가 아니라 '참고로 볼 문서'로만 보여준다 */
      var near = (r.status !== '근거 있음' && r.status !== '사무국 확인 필요' && !cites.length) ? (r.near || []).slice(0, 3) : [];
      if (near.length) cites = near.map(function (c) {
        return { srv: { chunk_id: c.chunk_id, doc_id: c.doc_id, title: c.title, page: c.page, loc: c.loc, url: c.source_url, heading: c.heading_path,
                        quote: (c.quote || '').replace(/ \| /g, ' · ').slice(0, 300), review: c.review_status, human: c.human_transcribed, used: [] } };
      });
      var steps = [['이 행사 공식 자료와 코엑스 규정을 검색했어요', (near.length ? '가까운 문서 ' : '근거 ') + cites.length + '건 · ' + (r.elapsed_ms || 0) + 'ms']];
      var hold = null, holdKind = null;
      if (r.status === '사무국 확인 필요') { hold = '공식 문서마다 값이 달라 확정하지 않았어요. 출처별 값을 보고 사무국에 확인하세요.'; holdKind = 'conflict'; steps.push(['등록된 출처별 값 차이를 붙였어요', (r.conflicts || []).length + '건']); }
      else if (r.mode === 'chat') { steps = null; }   /* 인사·사용법 안내: 검색하지 않았으므로 진행 단계·보류 표시 없이 말만 */
      else if (r.status !== '근거 있음') { hold = (r.answer || '').split('\n')[0]; holdKind = 'none'; steps.push(['답을 확정하지 않았어요', r.question_id ? '사무국 질문함 #' + r.question_id + '에 전달' : '보류']); }
      var answerText = r.answer || '';
      if (holdKind === 'none') answerText = answerText.split('\n').slice(1).join('\n').trim() || '행사별 규정이면 주최사 사무국에, 시설·현장 문의는 코엑스 홀매니저실에 확인해 주세요. 이 질문은 사무국 질문함에 전달됐어요.';
      /* 답 먼저: 첫 덩어리(직접 답)는 크게, '함께 확인할 내용'은 작게, '문서에서 찾은 관련 내용'은 접어서. [n]은 아래 근거 카드 번호 */
      var headConflict = r.direct_kind === 'conflict' || /문서마다 다르게/.test((answerText.split('\n\n')[0] || ''));
      /* 이어 묻는 질문을 앞 질문과 합쳐 이해했으면 그 문장을 답 위에 작게 보여준다(어떻게 이해했는지 숨기지 않는다) */
      var html = r.interpreted ? '<p class="muted" style="font-size:12.5px">' + (r.interpreted === '사무국 연락처 알려줘' ? '' : '앞 질문에 이어서 ') + '「' + API.esc(r.interpreted) + '」(으)로 이해했어요.</p>' : '', first = true;
      /* 오타를 고쳐서 찾았으면 무엇을 무엇으로 고쳤는지 보여준다 */
      if (r.corrected && r.corrected.length) html += '<p class="muted" style="font-size:12.5px">' + r.corrected.map(function (c) { return '‘' + API.esc(c.from) + '’을(를) ‘' + API.esc(c.to) + '’(으)로'; }).join(', ') + ' 고쳐서 찾았어요.</p>';
      function lines2html(ls) {
        var out = '', li = [];
        function flush() { if (li.length) { out += '<ul>' + li.map(function (x) { return (/https?:\/\//.test(x) ? '<li class="ln-url">' : '<li>') + x + '</li>'; }).join('') + '</ul>'; li = []; } }   /* ln-url: 주소가 든 줄(도면 질문이면 app.js가 '파일·링크'로 접음) */
        ls.forEach(function (ln) {
          var t = API.link(API.esc(ln.replace(/ \| /g, ' · ')));   /* 2026-11-23: 긴 주소는 파일 이름만 보이는 링크로 */
          if (/^[•\-] /.test(ln)) li.push(t.replace(/^[•\-] /, ''));
          else if (/^※/.test(ln)) { flush(); out += '<p class="muted" style="font-size:12.5px">' + t + '</p>'; }
          else if (/^[①②③] /.test(ln)) { flush(); out += '<p class="ans-part-q">' + t + '</p>'; }   /* 한 번에 여러 가지를 물은 말: 물음 조각마다 소제목 */
          else { flush(); out += (/https?:\/\//.test(ln) ? '<p class="ln-url">' : '<p>') + t + '</p>'; }
        });
        flush(); return out;
      }
      answerText.split(/\n{2,}/).forEach(function (blk) {
        var ls = blk.split('\n').filter(function (x) { return x.trim(); });
        if (!ls.length) return;
        if (/^⚠/.test(ls[0])) { if (!hold) html += '<p class="muted" style="font-size:12.5px">' + API.esc(ls.join(' ')) + '</p>'; return; }
        if (ls[0] === '덧붙임') { html += '<div class="ans-more"><div class="ans-more-h">덧붙임 <span class="tag">AI 정리</span></div>' + lines2html(ls.slice(1)) + '</div>'; return; }
        if (ls[0] === '함께 확인할 내용') { html += '<div class="ans-more"><div class="ans-more-h">함께 확인할 내용</div>' + lines2html(ls.slice(1)) + '</div>'; return; }
        if (ls[0] === '문서에서 찾은 관련 내용') { html += '<details class="ans-more"><summary class="ans-more-h">문서에서 찾은 관련 내용 ' + (ls.length - 1) + '건</summary>' + lines2html(ls.slice(1)) + '</details>'; return; }
        /* 구어체 질문 구제(서버 direct_kind = related): 답이라고 확정하지 않은 '관련 문서 내용' — 안내문은 작게, 내용은 목록으로 */
        if (first && r.direct_kind === 'related') { html += '<p class="muted" style="font-size:12.5px">' + API.esc(ls[0]) + '</p><div class="ans-more"><div class="ans-more-h">관련 문서 내용 <span class="tag n">답 확정 아님</span></div>' + lines2html(ls.slice(1)) + '</div>'; first = false; return; }
        if (first && holdKind !== 'none' && r.mode !== 'chat' && r.direct_kind !== 'multi') { html += '<div class="ans-direct">' + lines2html(ls) + '</div>'; first = false; return; }
        html += lines2html(ls); first = false;
      });
      if (!html) html = '<p></p>';
      if (near.length) html += '<div class="ans-more"><div class="ans-more-h">참고로 볼 만한 문서 <span class="tag">답은 아니에요</span></div><p class="muted" style="font-size:12.5px">질문과 가장 가까운 공식 문서 ' + near.length + '건이에요. 여기에 답이 있다고 확인한 것은 아니니, 아래 카드를 눌러 직접 읽어 보세요.</p></div>';
      var holdAfter = holdKind === 'conflict' && !headConflict;   /* 답은 나왔고, 인용 문서에 '문서마다 다른 값'이 섞여 있는 경우 → 안내는 답 아래에 */
      if (holdAfter) hold = '이 답과 관련된 항목 중 공식 문서마다 값이 다른 것이 있어요. 아래 표를 보고 사무국에 확인하세요.';
      if (r.conflicts && r.conflicts.length) {
        html += r.conflicts.map(function (c) {
          return '<div class="conf"><b>' + API.esc(c.topic || '') + '</b> · <span class="muted">' + API.esc(c.status || '사무국 확인 필요') + '</span><table class="conf-t"><thead><tr><th>값</th><th>출처</th><th>원문</th></tr></thead><tbody>'
            + (c.sources || []).map(function (s) { return '<tr><td><b>' + API.esc(s.value || '') + '</b></td><td>' + API.esc(s.title || s.doc_id || '') + (s.loc ? ' · ' + API.esc(String(s.loc)) : '') + '</td><td class="muted">' + API.esc((s.quote || '').slice(0, 80)) + '</td></tr>'; }).join('')
            + '</tbody></table>' + (c.note ? '<div class="muted" style="font-size:12px">' + API.esc(c.note) + '</div>' : '')
            + (c.team_confirms ? '<div class="muted" style="font-size:12px">팀 수집본에서도 같은 값 ' + c.team_confirms + '건 확인(교차검증)</div>' : '') + '</div>';
        }).join('');
      }
      if (r.related_items && r.related_items.length) {
        html += '<div class="conf"><b>우리 조건으로 본 관련 항목</b><table class="conf-t"><tbody>' + r.related_items.map(function (i) {
          var dl = i.deadline || {};
          return '<tr><td><b>' + API.esc(i.name) + '</b><div class="muted" style="font-size:12px">' + API.esc(i.where || '') + '</div></td><td>' + API.esc(i.judgement) + '</td><td class="muted">' + API.esc(dl.candidates ? '마감 ' + dl.candidates.join(' / ') + ' · 사무국 확인' : (i.dday || '')) + '</td></tr>';
        }).join('') + '</tbody></table></div>';
      }
      var applied = (r.applied_conditions || []).map(API.condLabel);
      var follow = r.mode === 'chat' ? (r.suggestions || []) : holdKind === 'none' ? ['AI 사전 점검 열기'] : ['AI 사전 점검 열기', 'Library 열기'];   /* 안내 답에는 예시 질문을 버튼으로 */
      return { steps: steps, hold: hold, holdKind: holdKind, holdAfter: holdAfter, html: html, cites: cites, follow: follow, log_id: r.log_id, status: r.status, mode: r.mode, kind: r.direct_kind, interpreted: r.interpreted || null, srv: true, applied: applied, tone: !!r.style, reason: (r.debug || {}).reason || null };
    },

    /* 서버 점검 결과(items) → 데모 할 일 형식. 마감이 충돌이면 due를 비우고 badge로 표시한다(날짜를 고르지 않는다). */
    mapTasks: function (items) {
      return (items || []).filter(function (i) { return i.judgement !== '해당 없음'; }).map(function (i) {
        var dl = i.deadline || {}, conflict = !!dl.candidates;
        return { id: 'srv-' + i.id, title: i.name, desc: (i.judgement === '추가 질문' ? '조건을 답하면 필수 여부가 정해져요 · ' : '') + (i.note || '').slice(0, 90),
                 owner: i.role || '참가기업', due: conflict ? null : (dl.date || null), dueRaw: conflict ? ('마감 ' + dl.candidates.join(' / ') + ' · 사무국 확인') : (dl.raw || dl.rule || (dl.by_booth ? i.dday : null)),
                 badge: conflict ? 'conflict' : i.judgement === '추가 질문' ? 'ask' : i.judgement === '필수 여부 확인 필요' ? 'level' : null,
                 judgement: i.judgement, level: i.level, where: i.where, status: i.status, srv: true,
                 src: i.evidence && i.evidence[0] ? { srv: { doc_id: i.evidence[0].doc_id, title: i.evidence[0].title, page: i.evidence[0].loc, quote: i.evidence[0].quote } } : null };
      });
    },
    /* 이미 이스케이프한 글 속 http(s) 주소 → <a>. 보이는 글은 파일 이름(예: Hall_A-cad-2024년.pdf), 파일이 아니면 사이트 이름 */
    link: function (t) {
      return String(t).replace(/https?:\/\/[A-Za-z0-9\-._~:\/?#@!$&*+,;=%]+/g, function (u) {
        var tail = (u.match(/(?:[.,;:]|&#39|&quot)+;?$/) || [''])[0]; u = u.slice(0, u.length - tail.length);
        return API._a(u) + tail;
      });
    },
    _a: function (u) {
      {
        var raw = u.replace(/&amp;/g, '&'), seg = raw.split(/[?#]/)[0].split('/').filter(Boolean), last = seg[seg.length - 1] || '', name;
        try { name = decodeURIComponent(last); } catch (e) { name = last; }
        if (!/\.[a-z0-9]{2,5}$/i.test(name)) name = (seg[1] || raw).replace(/^www\./, '');
        return '<a href="' + API.esc(raw) + '" target="_blank" rel="noopener">' + API.esc(name) + ' ↗</a>';
      }
    },
    esc: function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  };
  window.EXPO_API = API;
})();
