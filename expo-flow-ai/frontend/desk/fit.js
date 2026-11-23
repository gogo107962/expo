/* 2026-11-19 팀 요청: 접속 기기(맥·윈도우·태블릿·휴대폰)와 해상도가 달라도 화면 구성이 똑같이 꽉 차게.
   · 넓은 화면(가로 1200px 이상): 기준 화면(가로 1440px) 그대로 비율만 키우거나 줄인다.
     예) 1280×720 노트북 → 0.89배, 1920×1080 모니터 → 1.33배, 2560×1440 → 1.78배. 모두 같은 구성으로 보인다.
   · 태블릿·휴대폰(1200px 미만): 비율은 그대로 두고 기기에 맞춘 반응형 화면을 쓴다.
   · 비율을 바꾸면 '화면 높이(vh)'가 어긋나므로 --vh / --vw 를 다시 계산해 CSS 에서 쓴다.
   · --fitzi(배율의 역수): 부스 App 휴대폰처럼 '실제 크기'로 고정할 것에 zoom 으로 건다(2026-11-23).
   · window.__fitZ 에 현재 배율을 둔다(팝업 위치처럼 마우스 좌표를 쓰는 곳에서 나눠 쓴다). */
(function () {
  var BASE = 1440, MIN = 0.85, MAX = 2.4, MOBILE = 1200;
  var root = document.documentElement, supported = 'zoom' in root.style;
  function fit() {
    var w = window.innerWidth, h = window.innerHeight;
    var z = supported && w >= MOBILE ? Math.min(MAX, Math.max(MIN, w / BASE)) : 1;
    z = Math.round(z * 1000) / 1000;
    if (window.__fitZ !== z) { root.style.zoom = z === 1 ? '' : String(z); window.__fitZ = z; root.dataset.fit = z === 1 ? 'native' : 'scaled'; }
    root.style.setProperty('--vh', (h / z / 100) + 'px');
    root.style.setProperty('--vw', (w / z / 100) + 'px');
    root.style.setProperty('--fitzi', String(Math.round(1 / z * 10000) / 10000));   /* 2026-11-23: 배율을 되돌리는 값 — 부스 App 휴대폰은 어느 화면에서도 실제 폰 크기 */
  }
  window.__fitZ = 1;
  window.__fit = fit;
  fit();
  window.addEventListener('resize', fit);
  window.addEventListener('orientationchange', function () { setTimeout(fit, 120); });
})();
