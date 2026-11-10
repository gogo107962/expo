/* EXPO DESK 정적 데모용 — 서버 없이 브라우저 안에서 백엔드를 돌린다(Pyodide).
   index.html 에서 window.EXPO_INPROC = { bundle: 'bundle.zip' } 로 켜면 api.js 의 fetch 가 이 파일의 EXPO_FETCH 로 바뀌고,
   /api/* 요청은 backend/inproc.py 의 dispatch() 로 들어간다. 지식 DB(expo.db)·규칙·백엔드 코드는 bundle.zip 안에 있다.
   - 처음 한 번 Pyodide(약 10MB)와 번들을 받는다(10~30초). 그동안 화면 위에 진행 띠를 보여준다.
   - 사용자 DB(expoflow.db: To-Do·조건·질문 기록)는 브라우저 메모리 안에만 있다 → 새로고침하면 비워진다(데모 한계).
   - 파일 업로드(관리자 로우데이터)는 지원하지 않는다. */
(function () {
  if (!window.EXPO_INPROC) return;
  var cfg = window.EXPO_INPROC, PY_CDN = 'https://cdn.jsdelivr.net/pyodide/v0.26.4/full/';
  var ready = null, bar = null;

  function status(msg, done) {
    if (!bar) {
      bar = document.createElement('div');
      bar.id = 'inproc-bar';
      bar.style.cssText = 'position:fixed;left:0;right:0;bottom:0;z-index:9999;padding:8px 14px;font:13px/1.4 system-ui,sans-serif;background:#1f2a44;color:#fff;box-shadow:0 -2px 10px rgba(0,0,0,.2)';
      document.body.appendChild(bar);
    }
    bar.textContent = msg;
    if (done) setTimeout(function () { if (bar) { bar.remove(); bar = null; } }, 4000);
  }

  function loadScript(src) {
    return new Promise(function (res, rej) { var s = document.createElement('script'); s.src = src; s.onload = res; s.onerror = function () { rej(new Error('load ' + src)); }; document.head.appendChild(s); });
  }

  function boot() {
    if (ready) return ready;
    ready = (async function () {
      status('브라우저 안에서 EXPO FLOW AI 서버를 준비하는 중… (1/3 Pyodide 내려받기, 처음 한 번만 오래 걸려요)');
      await loadScript(PY_CDN + 'pyodide.js');
      var py = await loadPyodide({ indexURL: PY_CDN });
      status('서버 준비 중… (2/3 지식 DB·백엔드 번들 내려받기)');
      var zip;
      if (window.EXPO_BUNDLE_B64) {   // bundle.js(base64) — zip 파일을 못 올리는 호스팅(Artifact)용
        var bin = atob(window.EXPO_BUNDLE_B64), arr = new Uint8Array(bin.length);
        for (var i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
        zip = arr.buffer; window.EXPO_BUNDLE_B64 = null;
      } else {
        zip = await fetch(cfg.bundle || 'bundle.zip').then(function (r) { if (!r.ok) throw new Error('bundle ' + r.status); return r.arrayBuffer(); });
      }
      py.FS.mkdirTree('/app');
      py.unpackArchive(zip, 'zip', { extractDir: '/app' });
      status('서버 준비 중… (3/3 지식 DB 적재·검색 색인)');
      await py.runPythonAsync("import sys, os\nsys.path.insert(0, '/app')\nos.chdir('/app')\nfrom backend.inproc import dispatch\ndispatch('GET', '/api/health')");
      var fn = py.globals.get('dispatch');
      status('준비 완료 — 브라우저 안에서 백엔드가 돌고 있어요(서버 없음 · 기록은 새로고침하면 사라져요).', true);
      return function (method, url, body) { return fn(method, url, body == null ? null : String(body)); };
    })().catch(function (e) { status('브라우저 내 서버를 띄우지 못했어요: ' + e.message + ' — 데모 모드(준비 답변)로 계속합니다.'); throw e; });
    return ready;
  }

  window.EXPO_FETCH = function (url, opts) {
    opts = opts || {};
    var method = (opts.method || 'GET').toUpperCase();
    var path = String(url).replace(/^https?:\/\/[^/]+/, '');
    if (path.indexOf('/api/') !== 0) return fetch(url, opts);
    return boot().then(function (call) {
      var raw = call(method, path, opts.body || null);
      var r = JSON.parse(raw);
      return { ok: r.status >= 200 && r.status < 300, status: r.status, json: function () { return Promise.resolve(r.body); } };
    }, function () {
      return { ok: false, status: 503, json: function () { return Promise.resolve({ error: '브라우저 내 서버 준비 실패', detail: null }); } };
    });
  };
})();
