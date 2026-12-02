/* ED:ITION 모션 레이어 (2026-11-19) — Claude Motion Pack 01·04·06·07·10·11·13·14·15를 업무 화면용으로.
   app.js는 건드리지 않고, 화면이 다시 그려질 때(MutationObserver) 장식만 더한다.
   화면 전환(#main data-route 변경) 때만 등장 애니메이션을 틀고, 같은 화면 안 갱신에는 다시 틀지 않는다. */
(function () {
  'use strict';
  var RM = !window.__motionOn && window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;   /* ?motion=on 이면 무시 */
  if (RM) return;   /* 움직임 줄이기 설정이면 아무것도 하지 않는다 */
  function $$(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }
  function words(text, cls, delayOf) {
    var f = document.createDocumentFragment();
    text.split(/(\s+)/).forEach(function (w) {
      if (!w) return;
      if (/^\s+$/.test(w)) { f.appendChild(document.createTextNode(w)); return; }
      var s = document.createElement('span'); s.className = cls; s.textContent = w; s.style.animationDelay = delayOf() + 'ms'; f.appendChild(s);
    });
    return f;
  }

  /* 14 블러 인 + 01 단어 교체 · 로그인 */
  var swapT;
  function login() {
    var lb = document.querySelector('#login:not([hidden]) .login-brand'); if (!lb || lb.dataset.mx) return; lb.dataset.mx = '1';
    var h1 = lb.querySelector('h1'), n = 0;
    if (!h1) return;
    Array.prototype.slice.call(h1.childNodes).forEach(function (nd) {
      if (nd.nodeType !== 3) return;
      h1.replaceChild(words(nd.textContent, 'mx-bw', function () { return n++ * 110; }), nd);
    });
    var sw = document.createElement('p'); sw.className = 'mx-swap mx-after'; sw.style.animationDelay = (n * 110 + 100) + 'ms';
    sw.innerHTML = '<span class="mx-pill"><span>참가사</span></span><span>모두 같은 근거 문서로 일합니다</span>';
    var after = lb.querySelector('.brand-tag') || h1;   /* 2026-11-30: 영문 카피(.brand-tag)가 있으면 그 아래에 */
    after.parentNode.insertBefore(sw, after.nextSibling);
    var W = ['참가사', '주최사', '운영사'], k = 0; clearInterval(swapT);
    swapT = setInterval(function () {
      var p = sw.querySelector('.mx-pill'); if (!document.body.contains(p)) { clearInterval(swapT); return; }
      k = (k + 1) % W.length; p.innerHTML = '<span>' + W[k] + '</span>';
    }, 1500);
    $$('h1 ~ p:not(.mx-swap), .flowline, section > p', lb).forEach(function (el, i) { el.classList.add('mx-after'); el.style.animationDelay = (n * 110 + 250 + i * 90) + 'ms'; });
  }
  /* 10 스포트라이트: 마우스 위치를 카드에 넘김 */
  document.addEventListener('pointermove', function (e) {
    var b = e.target.closest && e.target.closest('.role-cards button'); if (!b) return;
    var r = b.getBoundingClientRect(); var Z = window.__fitZ || 1; b.style.setProperty('--mx-x', (e.clientX - r.left) / Z + 'px'); b.style.setProperty('--mx-y', (e.clientY - r.top) / Z + 'px');
  }, { passive: true });

  /* 04 숫자 롤 */
  function roll(el) {
    var t = el.firstChild; if (!t || t.nodeType !== 3) return;
    var raw = t.textContent.trim(); if (!/^[\d.,]+$/.test(raw)) return;
    var end = parseFloat(raw.replace(/,/g, '')); if (!isFinite(end) || end === 0) return;
    var dec = (raw.split('.')[1] || '').length, t0 = performance.now(), dur = 700;
    (function step(now) { var p = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - p, 3); t.textContent = (end * e).toFixed(dec); if (p < 1) requestAnimationFrame(step); else t.textContent = raw; })(t0);
  }
  /* 11·13 화면 전환 등장 — 화면이 바뀐 직후 0.5초 안에 다시 그려진 것까지 포함(로그인 직후 두 번 그려짐) */
  var lastRoute = null, routeT = 0;
  function fresh(el) { if (el.dataset.mxe) return false; el.dataset.mxe = '1'; return true; }
  function enter(main) {
    var r = main.dataset.route; if (!r) return;
    if (r !== lastRoute) { lastRoute = r; routeT = Date.now(); }
    if (Date.now() - routeT > 500) return;
    var blocks = $$('.page-h, .kstrip, .banner, .card, .stepper, .ed-head', main).filter(function (el) { return !el.parentElement.closest('.card'); }).filter(fresh);
    blocks.slice(0, 14).forEach(function (el, i) { el.style.setProperty('--mx-i', i); el.classList.add('mx-in'); });
    $$('tbody tr', main).filter(fresh).slice(0, 18).forEach(function (tr, i) { tr.style.setProperty('--mx-i', i); tr.classList.add('mx-tr'); });
    $$('.ks b.tnum', main).filter(fresh).forEach(roll);
  }
  /* 07 AI 답변: 처음 화면을 연 뒤 새로 생긴 답만 단어별로 */
  var done = {}, primed = false;
  function answers(main) {
    $$('.msg-a .ans', main).forEach(function (a) {
      if (a.dataset.mxk) return; a.dataset.mxk = '1';
      var key = a.textContent.slice(0, 160); if (!primed || done[key]) { done[key] = 1; return; } done[key] = 1;
      var i = 0, tw = document.createTreeWalker(a, NodeFilter.SHOW_TEXT, null), nodes = [];
      while (tw.nextNode()) { if (!tw.currentNode.parentElement.closest('button, a, .cite')) nodes.push(tw.currentNode); }
      nodes.forEach(function (nd) { nd.parentNode.replaceChild(words(nd.textContent, 'mx-w', function () { return Math.min(i++ * 28, 1400); }), nd); });
    });
    primed = true;
  }
  /* 15 완료 축하: 메일 발송 확정 버튼(확인 창의 '보내기') */
  var COLORS = ['#6E56CF', '#9E8CFC', '#0E7A55', '#F2B24F', '#5CC3E8'];
  document.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('[data-mx="sendgo"]'); if (!b) return;
    var r = b.getBoundingClientRect(), cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    for (var i = 0; i < 18; i++) {
      var c = document.createElement('i'), ang = Math.random() * Math.PI * 2, d = 50 + Math.random() * 70;
      c.className = 'mx-burst'; c.style.left = cx + 'px'; c.style.top = cy + 'px'; c.style.background = COLORS[i % COLORS.length];
      c.style.setProperty('--dx', Math.cos(ang) * d + 'px'); c.style.setProperty('--dy', Math.sin(ang) * d + 40 + 'px'); c.style.setProperty('--rot', (Math.random() * 540 - 270) + 'deg');
      document.body.appendChild(c);
      c.addEventListener('animationend', function () { this.parentNode && this.parentNode.removeChild(this); });
    }
  }, true);

  function tick() { login(); var m = document.getElementById('main'); if (m) { enter(m); answers(m); } }
  var q = false;
  new MutationObserver(function () { if (q) return; q = true; requestAnimationFrame(function () { q = false; tick(); }); })
    .observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['data-route', 'hidden'] });
  tick();
})();
