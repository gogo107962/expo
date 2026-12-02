/* ED:ITION 홀 맵 3D (2026-11-19) — Three.js로 다시 그린 입체 보기.
   - HallMap.draw3D(canvas, M, o)를 같은 모양으로 바꿔 끼운다. app.js 쪽 호출·드래그·버튼은 그대로.
   - 조명·부드러운 그림자·부스 간판·내 부스 강조·흐르는 길찾기 선·마우스 올리면 부스 정보.
   - WebGL이 안 되거나 three.js를 못 불러오면 예전 캔버스 방식(HallMap.draw3DCanvas)으로 돌아간다.
   홀 외곽·구역·화물출입구 규격은 2024 CAD 정제 데이터, 부스 배치·편의시설 위치는 데모 개략값(hallmap.js와 같음). */
(function () {
  'use strict';
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }      /* 2026-11-23: 배정된 회사 이름은 다른 사람이 서버에 올린 값이다 */
  var HM = window.HallMap; if (!HM) return;
  HM.draw3DCanvas = HM.draw3D;
  var T = window.THREE;
  var RM = !window.__motionOn && window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  function webglOK() { try { var c = document.createElement('canvas'); return !!(window.WebGLRenderingContext && (c.getContext('webgl2') || c.getContext('webgl'))); } catch (e) { return false; } }
  if (!T || !webglOK()) return;

  function css(n, fb) { var v = getComputedStyle(document.documentElement).getPropertyValue(n).trim(); return v || fb; }
  function col(v, fb) { try { var c = new T.Color(); c.setStyle(v || fb); return c; } catch (e) { return new T.Color(fb); } }
  function hash(s) { var h = 0; for (var i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) | 0; return Math.abs(h); }
  function dark() { return document.documentElement.getAttribute('data-theme') === 'dark' || (!document.documentElement.getAttribute('data-theme') && window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) || col(css('--surface', '#fff')).getHSL({}).l < .3; }

  /* 글자 스프라이트 (캔버스 텍스처) */
  function label(text, o) {
    o = o || {};
    var fs = o.fs || 44, pad = o.pad == null ? 18 : o.pad, cv = document.createElement('canvas'), g = cv.getContext('2d');
    var font = (o.weight || 700) + ' ' + fs + 'px ' + css('--font', 'system-ui, sans-serif');
    g.font = font; var w = Math.ceil(g.measureText(text).width) + pad * 2, h = fs + pad * 1.4;
    cv.width = w; cv.height = h; g.font = font; g.textBaseline = 'middle'; g.textAlign = 'center';
    if (o.bg) { g.fillStyle = o.bg; var r = h / 2; g.beginPath(); g.moveTo(r, 0); g.lineTo(w - r, 0); g.arc(w - r, r, r, -Math.PI / 2, Math.PI / 2); g.lineTo(r, h); g.arc(r, r, r, Math.PI / 2, Math.PI * 1.5); g.fill(); }
    g.fillStyle = o.color || '#222'; g.fillText(text, w / 2, h / 2 + 1);
    var tx = new T.CanvasTexture(cv); tx.colorSpace = T.SRGBColorSpace; tx.anisotropy = 4;
    var sp = new T.Sprite(new T.SpriteMaterial({ map: tx, transparent: true, depthTest: o.depthTest !== false, depthWrite: false }));
    var k = (o.size || 2.4) / h; sp.scale.set(w * k, h * k, 1); sp.renderOrder = o.top ? 10 : 2;
    return sp;
  }
  /* 바닥에 눕힌 글자 (구역 이름) */
  function floorText(text, size, color) {
    var cv = document.createElement('canvas'), g = cv.getContext('2d'), fs = 160; g.font = '800 ' + fs + 'px ' + css('--font', 'system-ui');
    var w = Math.ceil(g.measureText(text).width) + 40; cv.width = w; cv.height = fs + 40; g.font = '800 ' + fs + 'px ' + css('--font', 'system-ui'); g.fillStyle = color; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(text, w / 2, cv.height / 2);
    var tx = new T.CanvasTexture(cv); tx.colorSpace = T.SRGBColorSpace;
    var m = new T.Mesh(new T.PlaneGeometry(size * w / cv.height, size), new T.MeshBasicMaterial({ map: tx, transparent: true, depthWrite: false }));
    m.rotation.x = -Math.PI / 2; return m;
  }

  function build(st, M, o) {
    var H = M.hall, S = new T.Scene(), dk = dark();
    var C = {
      bg: col(css('--surface', '#fff')), floor: col(css('--map-floor', '#F7F7FB')), booked: col(dk ? '#3A4260' : '#FFFFFF'), side: col(css('--map-booked', '#DCDDE8')),
      accent: col(css('--accent', '#5B4DF6')), vacant: col(css('--map-vacant-line', '#12A06E')), door: col(css('--map-door', '#F2B24F')), gate: col(css('--map-gate', '#5CC3E8')),
      warn: col(css('--warn', '#A85A00')), wall: col(dk ? '#2B3350' : '#E9E8F4'), text: css('--text', '#1b1b2b'), part: col(css('--map-part', '#B9B9CC'))
    };
    /* 2026-11-19 길찾기 집중: 경로 근처만 색, 나머지는 회색 */
    var near = o.route && HallMap.nearRoute ? HallMap.nearRoute(M, o.route) : null;
    C.gray = col(dk ? '#2A2E3C' : '#E4E4EA'); C.graySign = col(dk ? '#363A4A' : '#CFCFD8');
    function on3(id) { return o.dest === id || o.from === id; }
    function fade(c, id) { return near && !on3(id) ? c.clone().lerp(C.gray, .75) : c; }
    S.background = C.bg.clone();
    S.fog = new T.Fog(C.bg.clone(), 180, 420);
    /* 조명 */
    S.add(new T.HemisphereLight(0xffffff, dk ? 0x1a1f33 : 0xd9d6f0, dk ? .9 : 1.15));
    var sun = new T.DirectionalLight(0xffffff, dk ? 1.1 : 1.6); sun.position.set(H.w * .25, 90, H.h * 1.2); sun.target.position.set(H.w / 2, 0, H.h / 2);
    sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048); sun.shadow.bias = -.0006; sun.shadow.radius = 4;
    var sc = sun.shadow.camera; sc.left = -H.w * .75; sc.right = H.w * .75; sc.top = H.h * 1.1; sc.bottom = -H.h * 1.1; sc.near = 10; sc.far = 260;
    S.add(sun, sun.target);
    /* 바닥 + 3m 격자 */
    var fl = new T.Mesh(new T.PlaneGeometry(H.w, H.h), new T.MeshStandardMaterial({ color: C.floor, roughness: .92, metalness: 0 }));
    fl.rotation.x = -Math.PI / 2; fl.position.set(H.w / 2, 0, H.h / 2); fl.receiveShadow = true; S.add(fl);
    var apron = new T.Mesh(new T.PlaneGeometry(H.w + 40, H.h + 40), new T.MeshStandardMaterial({ color: C.bg.clone().lerp(C.floor, .5), roughness: 1 }));
    apron.rotation.x = -Math.PI / 2; apron.position.set(H.w / 2, -.05, H.h / 2); apron.receiveShadow = true; S.add(apron);
    var gp = []; for (var gx = 3; gx < H.w; gx += 3) gp.push(gx, .01, 0, gx, .01, H.h); for (var gz = 3; gz < H.h; gz += 3) gp.push(0, .01, gz, H.w, .01, gz);
    var gg = new T.BufferGeometry(); gg.setAttribute('position', new T.Float32BufferAttribute(gp, 3));
    S.add(new T.LineSegments(gg, new T.LineBasicMaterial({ color: C.part, transparent: true, opacity: dk ? .16 : .22 })));
    /* 구역 경계(점선) + 이름 */
    H.zones.forEach(function (z, i) {
      if (i) { var lg = new T.BufferGeometry().setFromPoints([new T.Vector3(z.x, .03, 0), new T.Vector3(z.x, .03, H.h)]); var ln = new T.Line(lg, new T.LineDashedMaterial({ color: C.accent, dashSize: 1.2, gapSize: 1, transparent: true, opacity: .45 })); ln.computeLineDistances(); S.add(ln); }
      var ft = floorText(z.n, 9, dk ? 'rgba(160,150,255,.16)' : 'rgba(91,77,246,.10)'); ft.position.set(z.x + z.w / 2, .02, H.h / 2); S.add(ft);
    });
    /* 벽 (반투명 유리 느낌, 천장고 7.5m 기준을 낮춰 보여 줌) */
    var wallH = 5.5, wm = new T.MeshStandardMaterial({ color: C.wall, transparent: true, opacity: dk ? .55 : .7, roughness: .6, side: T.DoubleSide });
    function wall(x1, z1, x2, z2, h) { var L = Math.hypot(x2 - x1, z2 - z1), m = new T.Mesh(new T.BoxGeometry(L, h, .35), wm); m.position.set((x1 + x2) / 2, h / 2, (z1 + z2) / 2); m.rotation.y = -Math.atan2(z2 - z1, x2 - x1); m.receiveShadow = true; S.add(m); }
    function cut(z, gaps, h) { var x0 = 0; gaps.slice().sort(function (a, b) { return a.x - b.x; }).forEach(function (g) { if (g.x - g.w / 2 > x0) wall(x0, z, g.x - g.w / 2, z, h); x0 = g.x + g.w / 2; }); if (x0 < H.w) wall(x0, z, H.w, z, h); }
    cut(0, H.doors, wallH); cut(H.h, H.gates, 1.2); wall(0, 0, 0, H.h, wallH); wall(H.w, 0, H.w, H.h, 1.2);
    /* 화물출입구 (북쪽 벽, 셔터 + 바닥 띠) */
    H.doors.forEach(function (d) {
      var on = on3(d.id), m = new T.Mesh(new T.BoxGeometry(d.w, 4.6, .5), new T.MeshStandardMaterial({ color: on ? C.accent : fade(C.door, d.id), emissive: on ? C.accent : fade(C.door, d.id), emissiveIntensity: on ? .45 : .18, roughness: .4 }));
      m.position.set(d.x, 2.3, -.1); S.add(m);
      var strip = new T.Mesh(new T.PlaneGeometry(d.w, 4), new T.MeshBasicMaterial({ color: C.door, transparent: true, opacity: .22 })); strip.rotation.x = -Math.PI / 2; strip.position.set(d.x, .02, 2); S.add(strip);
      var lb = label(d.n.replace('화물출입구 ', '화물 '), { size: 3.2, color: '#fff', bg: on ? '#' + C.accent.getHexString() : 'rgba(30,30,46,.82)' }); lb.position.set(d.x, 6.6, -.2); S.add(lb);
    });
    /* 주출입구 (남쪽, 아치) */
    H.gates.forEach(function (g) {
      var on = on3(g.id), mat = new T.MeshStandardMaterial({ color: on ? C.accent : fade(C.gate, g.id), emissive: on ? C.accent : fade(C.gate, g.id), emissiveIntensity: on ? .5 : .2, roughness: .35 });
      [-1, 1].forEach(function (s) { var p = new T.Mesh(new T.BoxGeometry(.5, 3.6, .5), mat); p.position.set(g.x + s * g.w / 2, 1.8, H.h); p.castShadow = true; S.add(p); });
      var top = new T.Mesh(new T.BoxGeometry(g.w + .5, .5, .6), mat); top.position.set(g.x, 3.6, H.h); top.castShadow = true; S.add(top);
      var lb = label(g.n, { size: 3.1, color: '#fff', bg: on ? '#' + C.accent.getHexString() : 'rgba(30,30,46,.82)' }); lb.position.set(g.x, 5.6, H.h + .2); S.add(lb);
    });
    /* 편의시설 (벽을 따라 낮은 방) */
    var FC = { wc: col(css('--info', '#0F7FA8')), office: C.accent, room: col(dk ? '#59607a' : '#B8BACB') };
    H.fac.forEach(function (f) {
      var on = on3(f.id), z = f.side === 'n' ? 2.1 : H.h - 2.1, c = on ? C.accent : fade(FC[f.t] || FC.room, f.id);
      var m = new T.Mesh(new T.BoxGeometry(f.w, 2.8, 3), new T.MeshStandardMaterial({ color: c.clone().lerp(new T.Color(0xffffff), dk ? .1 : .55), roughness: .7 }));
      m.position.set(f.x, 1.4, z); m.castShadow = m.receiveShadow = true; S.add(m);
      var lb = label(f.n, { size: 2.2, color: dk ? '#E8E9F5' : '#2a2b3a', weight: 600, pad: 10 }); lb.position.set(f.x, 3.8, z); S.add(lb);
    });
    /* 부스: 입실(흰 부스 + 회사별 간판 색) · 공실(바닥 타일 + 초록 점선) · 내 부스(보라, 높게) */
    var booths = M.booths.filter(function (b) { return !(o.filter === 'vacant' && b.st !== 'vacant'); });
    var occ = booths.filter(function (b) { return b.st !== 'vacant' && b.st !== 'mine'; }), vac = booths.filter(function (b) { return b.st === 'vacant'; }), mine = booths.filter(function (b) { return b.st === 'mine'; });
    var dummy = new T.Object3D(), bh = 2.5;
    var bodyM = new T.MeshStandardMaterial({ color: 0xffffff, roughness: .55, metalness: .02 });
    var body = new T.InstancedMesh(new T.BoxGeometry(1, 1, 1), bodyM, Math.max(1, occ.length)); body.castShadow = body.receiveShadow = true;
    var sign = new T.InstancedMesh(new T.BoxGeometry(1, 1, 1), new T.MeshStandardMaterial({ color: 0xffffff, roughness: .35, emissive: 0x000000 }), Math.max(1, occ.length));
    var HUES = ['#7C6CF6', '#3BA7D9', '#2FB58A', '#F2A541', '#EF6F6C', '#A26CF0', '#4F7CF7', '#F28AB2'];
    occ.forEach(function (b, i) {
      var hi = o.hi && o.hi.indexOf(b.id) >= 0;
      dummy.position.set(b.x + b.w / 2, bh / 2, b.y + b.h / 2); dummy.scale.set(b.w - .35, bh, b.h - .35); dummy.updateMatrix(); body.setMatrixAt(i, dummy.matrix);
      var gr = near && !near[b.id];
      body.setColorAt(i, gr ? C.gray : hi ? C.warn : (b.assigned ? C.accent.clone().lerp(C.booked, .75) : C.booked));
      var front = b.side === 'u' ? -1 : 1;   /* 간판은 통로 쪽 */
      dummy.position.set(b.x + b.w / 2, bh + .28, b.y + b.h / 2 + front * (b.h / 2 - .3)); dummy.scale.set(b.w - .35, .5, .12); dummy.updateMatrix(); sign.setMatrixAt(i, dummy.matrix);
      sign.setColorAt(i, gr ? C.graySign : col(HUES[hash(b.co || b.id) % HUES.length]));
    });
    body.count = occ.length; sign.count = occ.length; if (occ.length) { S.add(body, sign); }
    if (vac.length) {
      var tile = new T.InstancedMesh(new T.BoxGeometry(1, 1, 1), new T.MeshStandardMaterial({ color: near ? C.gray : C.vacant, transparent: true, opacity: dk ? .22 : .14, roughness: .9 }), vac.length);
      var ep = [];
      vac.forEach(function (b, i) {
        dummy.position.set(b.x + b.w / 2, .05, b.y + b.h / 2); dummy.scale.set(b.w - .35, .1, b.h - .35); dummy.updateMatrix(); tile.setMatrixAt(i, dummy.matrix);
        var x0 = b.x + .2, x1 = b.x + b.w - .2, z0 = b.y + .2, z1 = b.y + b.h - .2, y = .12; ep.push(x0, y, z0, x1, y, z0, x1, y, z0, x1, y, z1, x1, y, z1, x0, y, z1, x0, y, z1, x0, y, z0);
      });
      tile.receiveShadow = true; S.add(tile);
      var eg = new T.BufferGeometry(); eg.setAttribute('position', new T.Float32BufferAttribute(ep, 3));
      var el = new T.LineSegments(eg, new T.LineDashedMaterial({ color: near ? C.graySign : C.vacant, dashSize: .45, gapSize: .3 })); el.computeLineDistances(); S.add(el);
    }
    if (mine.length) {
      var x0 = Math.min.apply(null, mine.map(function (b) { return b.x; })), x1 = Math.max.apply(null, mine.map(function (b) { return b.x + b.w; }));
      var z0 = Math.min.apply(null, mine.map(function (b) { return b.y; })), z1 = Math.max.apply(null, mine.map(function (b) { return b.y + b.h; }));
      var mg = new T.Group(), mh = 3.6, mGray = near && !mine.some(function (b) { return near[b.id]; });
      var mb = new T.Mesh(new T.BoxGeometry(x1 - x0 - .3, mh, z1 - z0 - .3), new T.MeshStandardMaterial({ color: mGray ? C.accent.clone().lerp(C.gray, .7) : C.accent, emissive: C.accent, emissiveIntensity: mGray ? .05 : .25, roughness: .3, metalness: .1 }));
      mb.position.set((x0 + x1) / 2, mh / 2, (z0 + z1) / 2); mb.castShadow = mb.receiveShadow = true; mg.add(mb);
      var halo = new T.Mesh(new T.PlaneGeometry(x1 - x0 + 3, z1 - z0 + 3), new T.MeshBasicMaterial({ color: C.accent, transparent: true, opacity: .18, depthWrite: false }));
      halo.rotation.x = -Math.PI / 2; halo.position.set((x0 + x1) / 2, .03, (z0 + z1) / 2); mg.add(halo);
      if (o.mine) { var ml = label('내 부스', { size: 3.6, color: '#fff', bg: '#' + C.accent.getHexString(), top: true }); ml.position.set((x0 + x1) / 2, mh + 6, (z0 + z1) / 2); mg.add(ml); st.pinY = ml; }
      S.add(mg); st.mine = mg;
    }
    /* 길찾기: 바닥에 붙은 선 + 흐르는 빛 점 + 출발·도착 핀 */
    st.flow = []; st.walker = null; st.path = null;
    /* 2026-11-21: 길이 0인 구간(같은 점이 연달아 옴 — 출입구·시설을 출발점 바로 옆으로 고를 때)이 있으면 three.js getPointAt이 null을 돌려 화면 오류가 났다 → 겹친 점을 빼고 그린다 */
    var rpts = o.route ? o.route.pts.filter(function (p, i, a) { return !i || Math.hypot(p[0] - a[i - 1][0], p[1] - a[i - 1][1]) > 1e-6; }) : [];
    if (rpts.length > 1) {
      var pts = rpts.map(function (p) { return new T.Vector3(p[0], .25, p[1]); });
      var path = new T.CurvePath(); for (var i = 1; i < pts.length; i++) path.add(new T.LineCurve3(pts[i - 1], pts[i]));
      var tube = new T.Mesh(new T.TubeGeometry(path, Math.max(32, pts.length * 24), .32, 8, false), new T.MeshStandardMaterial({ color: C.accent, emissive: C.accent, emissiveIntensity: .6, roughness: .3 }));
      S.add(tube);
      var glow = new T.Mesh(new T.TubeGeometry(path, Math.max(32, pts.length * 24), .9, 8, false), new T.MeshBasicMaterial({ color: C.accent, transparent: true, opacity: .14, depthWrite: false })); S.add(glow);
      for (var k = 0; k < 6; k++) { var dot = new T.Mesh(new T.SphereGeometry(.42, 16, 12), new T.MeshBasicMaterial({ color: 0xffffff })); S.add(dot); st.flow.push({ m: dot, off: k / 6 }); }
      st.path = path;
      /* 걷는 사람: 머리·몸통 + 발밑 고리, 출발→도착 걷고 잠깐 멈춤 */
      var wk = new T.Group(), wm = new T.MeshStandardMaterial({ color: C.accent, emissive: C.accent, emissiveIntensity: .35, roughness: .35 });
      var torso = new T.Mesh(new T.CapsuleGeometry(.75, 1.7, 6, 14), wm); torso.position.y = 1.6; torso.castShadow = true; wk.add(torso);
      var head = new T.Mesh(new T.SphereGeometry(.62, 18, 14), new T.MeshStandardMaterial({ color: 0xffffff, roughness: .4 })); head.position.y = 3.55; head.castShadow = true; wk.add(head);
      var ring = new T.Mesh(new T.RingGeometry(1.1, 1.6, 40), new T.MeshBasicMaterial({ color: C.accent, transparent: true, opacity: .45, depthWrite: false, side: T.DoubleSide })); ring.rotation.x = -Math.PI / 2; ring.position.y = .06; wk.add(ring);
      wk.scale.setScalar(1.6); wk.position.copy(pts[0]); wk.position.y = 0; S.add(wk);
      st.walker = { g: wk, ring: ring, dur: Math.max(3.5, Math.min(11, (o.route.len || 60) / 14)) };
      [[pts[0], '출발', '#' + C.accent.getHexString()], [pts[pts.length - 1], '도착', dk ? '#E8E9F5' : '#1E1E2A']].forEach(function (pp, j) {
        var pin = new T.Mesh(new T.CylinderGeometry(.12, .12, 6, 8), new T.MeshBasicMaterial({ color: pp[2] })); pin.position.set(pp[0].x, 3, pp[0].z); S.add(pin);
        var lb = label(pp[1], { size: 3.2, color: j ? (dk ? '#1E1E2A' : '#fff') : '#fff', bg: pp[2], top: true }); lb.position.set(pp[0].x, 7.2, pp[0].z); S.add(lb);
      });
    }
    st.pick = { body: body, occ: occ, vac: vac, mine: mine };
    return S;
  }

  function camPlace(st, H, o) {
    var az = (o.angle == null ? -28 : o.angle) * Math.PI / 180, z = (o.zoom || 1) * (st.zoom || 1);
    var half = Math.hypot(H.w, H.h) / 2, tn = Math.tan(st.cam.fov * Math.PI / 360), dist = half / (tn * Math.min(st.cam.aspect, 1.7)) * 1.02 / z, pol = st.pol || 0.95;
    var cx = H.w / 2, cz = H.h / 2;
    st.cam.position.set(cx + Math.sin(az) * Math.sin(pol) * dist, Math.cos(pol) * dist, cz + Math.cos(az) * Math.sin(pol) * dist);
    st.cam.lookAt(cx, 0, cz);
  }

  var tip;
  function showTip(st, e) {
    if (!tip) { tip = document.createElement('div'); tip.className = 'hm3d-tip'; document.body.appendChild(tip); }
    var r = st.canvas.getBoundingClientRect(), mx = ((e.clientX - r.left) / r.width) * 2 - 1, my = -((e.clientY - r.top) / r.height) * 2 + 1;
    st.ray.setFromCamera(new T.Vector2(mx, my), st.cam);
    var hit = st.pick.body && st.pick.occ.length ? st.ray.intersectObject(st.pick.body)[0] : null, b = null;
    if (hit && hit.instanceId != null) b = st.pick.occ[hit.instanceId];
    if (!b) {
      var p = new T.Vector3(); if (st.ray.ray.intersectPlane(new T.Plane(new T.Vector3(0, 1, 0), 0), p)) {
        b = st.pick.vac.concat(st.pick.mine).filter(function (x) { return p.x >= x.x && p.x < x.x + x.w && p.z >= x.y && p.z < x.y + x.h; })[0] || null;
      }
    }
    if (!b) { tip.hidden = true; st.canvas.style.cursor = ''; return; }
    tip.hidden = false; st.canvas.style.cursor = 'pointer';
    tip.innerHTML = '<b>' + esc(b.id) + '</b><span>' + (b.st === 'vacant' ? '공실 · 3×3m' : (b.st === 'mine' ? '내 부스 · ' : '') + esc(b.co || '')) + '</span>';
    var Z = window.__fitZ || 1; tip.style.left = (e.clientX / Z + 14) + 'px'; tip.style.top = (e.clientY / Z + 14) + 'px';
  }

  function loop(st) {
    if (st.raf) return;
    var t0 = performance.now();
    (function f(now) {
      if (!document.body.contains(st.canvas)) { st.raf = 0; try { st.renderer.dispose(); } catch (e) {} if (tip) tip.hidden = true; return; }
      var t = (now - t0) / 1000;
      if (st.walker && st.path && !RM) {
        var W = st.walker, cyc = W.dur + 1.6, ph = t % cyc, u = Math.max(0, Math.min(1, (ph - .5) / W.dur)), q = st.path.getPointAt(u), q2 = st.path.getPointAt(Math.min(1, u + .01));
        if (q && q2) {
        W.g.position.set(q.x, Math.abs(Math.sin(t * 9)) * (u > 0 && u < 1 ? .18 : 0), q.z);
        if (u < 1) W.g.rotation.y = Math.atan2(q2.x - q.x, q2.z - q.z);
        var rs = 1 + (t * 1.2 % 1) * .8; W.ring.scale.set(rs, rs, rs); W.ring.material.opacity = .5 * (1 - t * 1.2 % 1);
        }
      }
      if (st.path && !RM) st.flow.forEach(function (d) { var u = (t * .12 + d.off) % 1; var pp = st.path.getPointAt(u); if (pp) { d.m.position.copy(pp); d.m.position.y = .35; } });   /* 2026-11-21: 점을 못 구하면(null) 건너뜀 — 화면 오류 방지 */
      if (st.pinY && !RM) st.pinY.position.y = 9.6 + Math.sin(t * 2.2) * .35;
      st.renderer.render(st.scene, st.cam);
      st.raf = requestAnimationFrame(f);
    })(t0);
  }

  function draw3D(canvas, M, o) {
    var st = canvas.__hm3d;
    if (!st) {
      var renderer;
      try { renderer = new T.WebGLRenderer({ canvas: canvas, antialias: true, alpha: false, powerPreference: 'high-performance' }); } catch (e) { renderer = null; }
      if (!renderer) { HM.draw3D = HM.draw3DCanvas; return HM.draw3DCanvas(canvas, M, o); }
      renderer.shadowMap.enabled = true; renderer.shadowMap.type = T.PCFSoftShadowMap;
      renderer.outputColorSpace = T.SRGBColorSpace; renderer.toneMapping = T.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.05;
      st = canvas.__hm3d = { canvas: canvas, renderer: renderer, cam: new T.PerspectiveCamera(34, 1, .5, 900), ray: new T.Raycaster(), zoom: 1, pol: .95 };
      /* 휠 확대·축소, 위아래 드래그로 기울기 (좌우 회전은 app.js가 처리) */
      canvas.addEventListener('wheel', function (e) { e.preventDefault(); st.zoom = Math.max(.6, Math.min(2.6, st.zoom * (e.deltaY < 0 ? 1.08 : .93))); camPlace(st, st.M.hall, st.o); }, { passive: false });
      var py = null;
      canvas.addEventListener('pointerdown', function (e) { py = e.clientY; });
      canvas.addEventListener('pointerup', function () { py = null; });
      canvas.addEventListener('pointerleave', function () { if (tip) tip.hidden = true; });
      canvas.addEventListener('pointermove', function (e) {
        if (py != null && e.buttons) { st.pol = Math.max(.35, Math.min(1.3, st.pol + (e.clientY - py) * .004)); py = e.clientY; camPlace(st, st.M.hall, st.o); if (tip) tip.hidden = true; return; }
        showTip(st, e);
      });
    }
    var cw = canvas.clientWidth || 600, ch = canvas.clientHeight || 400;
    st.renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1)); st.renderer.setSize(cw, ch, false);
    st.cam.aspect = cw / ch; st.cam.updateProjectionMatrix();
    var sig = [M.hall.key, o.route ? o.route.pts.length + ':' + Math.round(o.route.len) : '', o.dest || '', o.from || '', o.filter || '', (o.hi || []).join(','), o.mine ? 1 : 0, M.booths.length, document.documentElement.getAttribute('data-theme') || ''].join('|');
    if (st.sig !== sig) { st.sig = sig; st.scene = build(st, M, o); }
    st.M = M; st.o = o;
    camPlace(st, M.hall, o);
    loop(st);
  }
  HM.draw3D = draw3D;
})();
