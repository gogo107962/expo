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
      try { API.session = localStorage.getItem('expo-desk-session') || ('s' + Date.now().toString(36)); localStorage.setItem('expo-desk-session', API.session); } catch (e) { API.session = 's0'; }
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

    ask: function (q, conditions) {
      var cond = {}; Object.keys(conditions || {}).forEach(function (k) { if (conditions[k] != null && conditions[k] !== '') cond[k] = conditions[k]; });
      return API.post('/api/ask', { question: q, event_id: API.event, session: API.session, conditions: Object.keys(cond).length ? cond : null });
    },
    condLabel: function (a) { var v = a.value === true ? '예' : a.value === false ? '아니오' : a.value; return a.label + ' ' + v + (a.key === 'power_kw' ? 'kW' : ''); },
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
    chunk: function (id) { return API.get('/api/chunk?chunk_id=' + encodeURIComponent(id)); },
    feedback: function (logId, fb) { return API.post('/api/ask_log/' + logId + '/feedback', { feedback: fb }); },

    /* 서버 답변 → 데모 대화 형식 {steps, hold, html, cites:[{srv}], follow, log_id}
       status: 근거 있음 / 사무국 확인 필요(문서끼리 다름) / 확인 필요(근거 없음·범위 밖) */
    mapAnswer: function (r) {
      var cites = (r.citations || []).map(function (c) {
        return { srv: { chunk_id: c.chunk_id, doc_id: c.doc_id, title: c.title, page: c.page, loc: c.loc, url: c.source_url, heading: c.heading_path,
                        quote: (c.quote || c.text || '').slice(0, 300), review: c.review_status, human: c.human_transcribed } };
      });
      var steps = [['이 행사 공식 자료와 코엑스 규정을 검색했어요', '근거 ' + cites.length + '건 · ' + (r.elapsed_ms || 0) + 'ms']];
      var hold = null, holdKind = null;
      if (r.status === '사무국 확인 필요') { hold = '공식 문서마다 값이 달라 확정하지 않았어요. 출처별 값을 보고 사무국에 확인하세요.'; holdKind = 'conflict'; steps.push(['등록된 출처별 값 차이를 붙였어요', (r.conflicts || []).length + '건']); }
      else if (r.status !== '근거 있음') { hold = (r.answer || '').split('\n')[0]; holdKind = 'none'; steps.push(['답을 확정하지 않았어요', r.question_id ? '사무국 질문함 #' + r.question_id + '에 전달' : '보류']); }
      var answerText = r.answer || '';
      if (holdKind === 'none') answerText = answerText.split('\n').slice(1).join('\n').trim() || '행사별 규정이면 주최사 사무국에, 시설·현장 문의는 코엑스 홀매니저실에 확인해 주세요. 이 질문은 사무국 질문함에 전달됐어요.';
      answerText = answerText.split('\n').map(function (ln) { return /^[•\-] /.test(ln) && ln.indexOf(' | ') > 0 ? ln.replace(/ \| /g, ' · ') : ln; }).join('\n'); /* 표 행 근거는 칸 구분을 ·로 */
      var body = API.esc(answerText).replace(/\[(\d+)\]/g, function (m, n) { return '[' + n + ']'; }).replace(/\n{2,}/g, '</p><p>').replace(/\n/g, '<br>');
      var html = '<p>' + body + '</p>';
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
      var follow = holdKind === 'none' ? ['AI 사전 점검 열기'] : ['AI 사전 점검 열기', '관련 서식은 뭐가 있어?'];
      return { steps: steps, hold: hold, holdKind: holdKind, html: html, cites: cites, follow: follow, log_id: r.log_id, status: r.status, mode: r.mode, srv: true, applied: applied };
    },

    /* 서버 점검 결과(items) → 데모 할 일 형식. 마감이 충돌이면 due를 비우고 badge로 표시한다(날짜를 고르지 않는다). */
    mapTasks: function (items) {
      return (items || []).filter(function (i) { return i.judgement !== '해당 없음'; }).map(function (i) {
        var dl = i.deadline || {}, conflict = !!dl.candidates;
        return { id: 'srv-' + i.id, title: i.name, desc: (i.judgement === '추가 질문' ? '조건을 답하면 필수 여부가 정해져요 · ' : '') + (i.note || '').slice(0, 90),
                 owner: i.role || '참가기업', due: conflict ? null : (dl.date || null), dueRaw: conflict ? ('마감 ' + dl.candidates.join(' / ') + ' · 사무국 확인') : (dl.raw || null),
                 badge: conflict ? 'conflict' : i.judgement === '추가 질문' ? 'ask' : i.judgement === '필수 여부 확인 필요' ? 'level' : null,
                 judgement: i.judgement, level: i.level, where: i.where, status: i.status, srv: true,
                 src: i.evidence && i.evidence[0] ? { srv: { doc_id: i.evidence[0].doc_id, title: i.evidence[0].title, page: i.evidence[0].loc, quote: i.evidence[0].quote } } : null };
      });
    },
    esc: function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  };
  window.EXPO_API = API;
})();
