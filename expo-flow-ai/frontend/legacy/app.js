// ED:ITION(옛 EXPO FLOW AI) — 화면 로직.
// 흐름: 비로그인(행사 안내 + AI Assistant) → 로그인(역할 선택) → 참가기업 / 전시 주최·사무국 화면.
// AI Assistant는 모든 화면 오른쪽에 붙어 있는 플랫폼의 중심 기능이다.
// 서버(/api)가 있으면 서버를 쓰고, 없으면 demo-data.js(미리 계산한 결과 + 간이 검색)로 동작한다.
const $ = (s, el = document) => el.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
let MODE = "server", EVENT = "foodweek2026", DOCS = {}, ROLE = "guest", PAGE = "home";

const SUGG = {
  guest: ["푸드위크 행사 기간과 장소는?", "출입증은 몇 장까지 신청할 수 있나요?", "냉장고를 쓰려면 어떤 전기를 신청하나요?", "소싱인마켓 부스 참가비는 얼마인가요?"],
  exhibitor: ["독립부스는 전기 신청이 필수인가요?", "냉장고를 쓰려면 어떤 전기를 신청하나요?", "경품 협찬 신청 마감은 언제인가요?",
    "급배수 Y자 라인을 직접 시공해도 되나요?", "전시장에 위험물을 반입하려면 코엑스 승인이 필요한가요?", "참가업체 설명회는 언제 열리나요?"],
  organizer: ["경품 협찬 신청 마감은 언제인가요?", "국내 상담회 회원가입 기한은 언제인가요?", "참가업체 설명회는 언제 열리나요?", "해외 참가업체 비자 초청장은 어떻게 받나요?"],
};
const NAV = {
  exhibitor: [["ex-check", "내 준비 체크리스트"], ["ex-notice", "사무국 공지"]],
  organizer: [["org-inbox", "질문함"], ["org-notice", "공지사항 관리"], ["org-docs", "문서·충돌 관리"]],
};
const ROLE_NAME = { exhibitor: "참가기업 · (시연) 데모식품", organizer: "전시 주최 · (시연) 푸드위크 사무국" };
const SCOPE = { guest: "공개 공식 문서 근거로만 답합니다", exhibitor: "매뉴얼·전시장 규정·공지·승인 FAQ 근거", organizer: "참가기업이 받는 답을 그대로 미리 봅니다" };

// ---------------- API 어댑터 ----------------
const api = {
  async get(path) { const r = await fetch(path); if (!r.ok) throw new Error(r.status); return r.json(); },
  async post(path, body) {
    const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    if (!r.ok) throw new Error(r.status); return r.json();
  },
  events: () => MODE === "server" ? api.get("/api/events") : DEMO.events,
  info: ev => MODE === "server" ? api.get(`/api/event_info?event_id=${ev}`) : demoInfo(ev),
  documents: () => MODE === "server" ? api.get("/api/documents") : DEMO.documents,
  stats: () => MODE === "server" ? api.get("/api/stats") : DEMO.stats,
  conflicts: ev => MODE === "server" ? api.get(`/api/conflicts?event_id=${ev}`) : (DEMO.conflicts[ev] || []),
  page: (d, p) => MODE === "server" ? api.get(`/api/page?doc_id=${encodeURIComponent(d)}&page=${p}`) : demoPage(d, p),
  ask: (q, ev) => MODE === "server" ? api.post("/api/ask", { question: q, event_id: ev }) : demoAsk(q, ev),
  checklist: (ev, profile, today) => MODE === "server" ? api.post("/api/checklist", { event_id: ev, profile, today }) : demoChecklist(ev, profile, today),
  questions: () => MODE === "server" ? api.get("/api/questions") : DEMO_INBOX,
  draft: id => MODE === "server" ? api.get(`/api/questions/${id}/draft`) : demoDraft(id),
  approve: (id, answer) => MODE === "server" ? api.post(`/api/questions/${id}/approve`, { answer }) : demoApprove(id, answer),
  notices: ev => MODE === "server" ? api.get(`/api/notices?event_id=${ev}`) : DEMO_NOTICES.filter(n => n.event_id === ev),
  addNotice: (ev, title, body) => MODE === "server" ? api.post("/api/notices", { event_id: ev, title, body }) : demoAddNotice(ev, title, body),
};

// ---------------- 공통 ----------------
const isPost = id => /^(notice|faq)-/.test(id || "");
function srcChip(c, quote) {
  const name = DOCS[c.doc_id]?.short || c.title || c.doc_id;
  const label = isPost(c.doc_id) ? `${name} #${c.page}` : `${name} ${c.page}쪽`;
  return `<button type="button" class="src" data-doc="${esc(c.doc_id)}" data-page="${c.page}" data-quote="${esc(quote || "")}">📄 ${esc(label)}</button>`;
}
document.addEventListener("click", async e => {
  const b = e.target.closest(".src"); if (!b) return;
  const d = await api.page(b.dataset.doc, +b.dataset.page);
  $("#pgTitle").textContent = `${d.title || d.doc_id} · ${isPost(b.dataset.doc) ? "#" + d.page : d.page + "쪽"}`;
  let html = esc(d.text || "(이 쪽은 텍스트가 없습니다)");
  const q = b.dataset.quote;
  if (q) { const key = esc(q.slice(0, 40)); html = html.replace(key, `<mark>${key}</mark>`); }
  $("#pgText").innerHTML = html;
  $("#pageDlg").showModal();
});
function statusPill(s) {
  const cls = s === "근거 있음" ? "ok" : s === "확인 필요" ? "bad" : "warn";
  return `<span class="pill ${cls}">${esc(s)}</span>`;
}

// ---------------- AI Assistant ----------------
async function ask(q) {
  openAI();
  const t = $("#thread");
  t.insertAdjacentHTML("beforeend", `<div class="qbubble">${esc(q)}</div>`);
  const box = document.createElement("div"); box.className = "abox"; box.textContent = "근거를 찾는 중…"; t.appendChild(box);
  t.scrollTop = t.scrollHeight;
  const r = await api.ask(q, EVENT);
  let html = `<div class="ahead">${statusPill(r.status)}<span class="mode">${r.mode === "llm" ? "LLM 답변" : r.mode === "none" ? "답변 보류" : "근거 문장 추출"}</span></div>`;
  if (r.evidence?.length) {
    html += `<div class="atext">${r.mode === "llm" ? esc(r.answer) : "공식 문서에서 찾은 내용입니다."}</div><ul class="ev">` +
      r.evidence.map(e => `<li>${esc(e.sentence)}<br>${srcChip(e, e.sentence)}</li>`).join("") + `</ul>`;
  } else {
    html += `<div class="atext">${esc(r.answer)}</div><p class="muted">사무국 질문함에 넘겼습니다. 사무국이 답을 승인하면 다음부터 그 답을 근거로 답합니다.</p>`;
  }
  if (r.conflicts?.length) {
    html += r.conflicts.map(c => `<div class="conf"><b>⚠ ${esc(c.topic)}: 문서마다 날짜가 다릅니다 (${c.values.map(esc).join(" / ")})</b>
      <table>${c.sources.map(s => `<tr><td>${esc(s.value)}</td><td>${srcChip(s, s.quote)}</td></tr>`).join("")}</table>
      <div>어느 쪽이 맞는지 임의로 고르지 않습니다. 사무국 확인이 필요합니다.</div></div>`).join("");
  }
  box.innerHTML = html;
  t.scrollTop = t.scrollHeight;
  if (r.status === "확인 필요") refreshInboxCount();
}
$("#askForm").addEventListener("submit", e => { e.preventDefault(); const q = $("#q").value.trim(); if (q) { $("#q").value = ""; ask(q); } });
$("#sugg").addEventListener("click", e => { if (e.target.tagName === "BUTTON") ask(e.target.textContent); });
function openAI() { $("#assistant").classList.add("open"); }
$("#aiClose").addEventListener("click", () => $("#assistant").classList.remove("open"));
document.querySelectorAll("[data-open-ai]").forEach(b => b.addEventListener("click", () => { openAI(); $("#q").focus(); }));

// ---------------- 로그인·역할·화면 전환 ----------------
function setRole(role) {
  ROLE = role;
  try { localStorage.setItem("ef-role", role); } catch {}
  $("#who").innerHTML = role === "guest" ? `<button type="button" class="primary" data-login>로그인</button>`
    : `<span class="badge">${esc(ROLE_NAME[role])}</span><button type="button" id="logout">로그아웃</button>`;
  $(".shell").classList.toggle("guest", role === "guest");
  $("#nav").hidden = role === "guest";
  $("#nav").innerHTML = role === "guest" ? "" : `<div class="nh">${role === "exhibitor" ? "참가기업" : "전시 주최·사무국"}</div>` +
    NAV[role].map(([id, l]) => `<button type="button" data-go="${id}">${esc(l)}${id === "org-inbox" ? ` <span class="cnt" id="inboxCnt">0</span>` : ""}</button>`).join("") +
    `<button type="button" class="ai" data-open-ai>AI Assistant →</button><button type="button" data-go="home">행사 안내</button>`;
  $("#nav [data-open-ai]")?.addEventListener("click", () => { openAI(); $("#q").focus(); });
  $("#sugg").innerHTML = SUGG[role].map(s => `<button type="button">${esc(s)}</button>`).join("");
  $("#aiScope").textContent = SCOPE[role];
  go(role === "guest" ? "home" : NAV[role][0][0]);
  refreshInboxCount();
}
function go(page) {
  PAGE = page;
  document.querySelectorAll(".page").forEach(p => p.hidden = p.dataset.page !== page);
  document.querySelectorAll("#nav [data-go]").forEach(b => b.classList.toggle("on", b.dataset.go === page));
  ({ home: loadHome, "ex-check": renderChecklist, "ex-notice": () => renderNotices("#exNotices"), "org-inbox": loadInbox,
     "org-notice": () => renderNotices("#orgNotices"), "org-docs": loadDocs })[page]?.();
  window.scrollTo(0, 0);
}
document.addEventListener("click", e => {
  const g = e.target.closest("[data-go]"); if (g) { go(ROLE === "guest" && g.dataset.go !== "home" ? "home" : g.dataset.go); return; }
  if (e.target.closest("[data-login]")) { $("#loginDlg").showModal(); return; }
  if (e.target.closest("#logout")) setRole("guest");
});
document.querySelectorAll(".accts button").forEach(b => b.addEventListener("click", () => { $("#loginDlg").close(); setRole(b.dataset.role); }));
$("#event").addEventListener("change", e => { EVENT = e.target.value; go(PAGE); });

// ---------------- 비로그인: 행사 안내 ----------------
async function loadHome() {
  const info = await api.info(EVENT);
  $("#evName").textContent = info.event || EVENT;
  $("#evPeriod").innerHTML = info.period ? `${esc(info.period)} ${info.period_page ? srcChip({ doc_id: info.source_doc, page: info.period_page }) : ""}` : esc(info.error || "");
  $("#evEms").textContent = info.ems?.name || "행사 공식 시스템";
  renderNotices("#homeNotices", 3);
  const docs = await api.documents();
  $("#homeDocs").innerHTML = `<table class="tbl"><tr><th>문서</th><th>범위</th><th>쪽·건</th></tr>${docs.filter(d => d.event_id === EVENT || d.event_id === "coex")
    .map(d => `<tr><td>${esc(d.title)}<div class="muted">${esc(d.doc_type)}</div></td><td>${d.event_id === "coex" ? "전시장 공통" : "이 행사"}</td><td>${d.pages}</td></tr>`).join("")}</table>`;
}

// ---------------- 공지 ----------------
async function renderNotices(sel, limit) {
  let ns = await api.notices(EVENT);
  if (limit) ns = ns.slice(0, limit);
  $(sel).innerHTML = ns.length ? `<div class="nlist">${ns.map(n => `<div class="notice"><b>${esc(n.title)}</b><p>${esc(n.body)}</p>
    <div class="meta">${esc(n.author)} · ${esc(String(n.created_at).replace("T", " "))} · AI 근거로 색인됨 ${srcChip({ doc_id: `notice-${EVENT}`, title: "사무국 공지", page: n.id })}</div></div>`).join("")}</div>`
    : `<p class="empty">아직 공지가 없습니다.${ROLE === "organizer" ? "" : " 사무국이 공지를 쓰면 여기와 AI 답변에 함께 나타납니다."}</p>`;
}
$("#noticeSample").addEventListener("click", () => {
  const f = $("#noticeForm");
  f.title.value = "[시연] 참가업체 설명회 안내";
  f.body.value = "(시연용 예시 문구, 실제 일정 아님) 참가업체 설명회는 온라인으로 진행하며, 참석 링크는 담당자 이메일로 개별 안내합니다.";
});
$("#noticeForm").addEventListener("submit", async e => {
  e.preventDefault(); const f = e.target;
  const r = await api.addNotice(EVENT, f.title.value.trim(), f.body.value.trim());
  f.reset();
  if (MODE === "server") (await api.documents()).forEach(d => DOCS[d.doc_id] = d);
  $("#noticeMsg").textContent = `게시 완료 · 공지 #${r.id}가 AI 지식에 반영되었습니다. 오른쪽 AI Assistant에 관련 질문을 해 보세요.`;
  renderNotices("#orgNotices");
});

// ---------------- 참가기업: 체크리스트 ----------------
function readProfile() {
  const f = $("#profile"), p = { booth: f.booth.value, power_kw: +f.power_kw.value || 0 };
  ["refrigeration", "water", "lan", "air", "hazardous", "heavy", "bonded", "business", "sponsor", "showcase", "event"].forEach(k => p[k] = f[k].checked);
  return p;
}
async function renderChecklist() {
  const out = $("#checkOut");
  const r = await api.checklist(EVENT, readProfile(), $("#today").value || null);
  if (r.error) { out.innerHTML = `<p class="empty">${esc(r.error)}</p>`; return; }
  const lvl = l => l === "필수" ? "req" : l === "조건부 필수" ? "cond" : "opt";
  out.innerHTML = `<div class="sum"><div><b>${r.summary.required}</b><span>필수·조건부 필수</span></div>
      <div><b>${r.summary.optional}</b><span>선택</span></div><div><b>${r.summary.flags}</b><span>확인 필요 표시</span></div></div>
    <p class="muted">${esc(r.event)} · ${esc(r.period)} · 기준일 ${esc(r.today)}. 제출은 <b>${esc(r.ems.name)}</b>에서 합니다. 이 화면은 제출 상태를 알지 못하므로 모든 항목을 '제출 여부 확인 필요'로 둡니다.</p>
    <div class="items">${r.items.map(i => {
      const late = i.days_left !== null && i.days_left < 0, near = i.days_left !== null && i.days_left >= 0 && i.days_left <= 14;
      return `<div class="item"><div><span class="pill ${lvl(i.level)}">${esc(i.level)}</span> <span class="nm">${esc(i.name)}</span></div>
        <div class="dd ${late ? "late" : near ? "near" : ""}">${i.deadline ? esc(i.deadline) + " · " : ""}${esc(i.dday)}</div>
        <div class="meta">${esc(i.where)} — ${esc(i.note || "")}<br>${i.sources.map(s => srcChip(s)).join("")}</div>
        ${i.flag ? `<div class="flag">⚠ ${esc(i.flag)}</div>` : ""}</div>`;
    }).join("")}</div>
    ${r.estimate.lines.length ? `<div class="est"><b>부대시설 예상 비용 (${esc(r.estimate.vat)})</b><table>${r.estimate.lines.map(l => `<tr><td>${esc(l.name)}</td><td>${l.amount.toLocaleString()}원</td></tr>`).join("")}
      <tr><td><b>합계</b></td><td><b>${r.estimate.total.toLocaleString()}원</b></td></tr></table>
      <div class="muted">${esc(r.estimate.note)} 근거: 푸드위크 가이드 ${r.estimate.pages.join("·")}쪽</div></div>` : ""}`;
}
$("#profile").addEventListener("input", renderChecklist);
$("#demoDate").addEventListener("click", () => { $("#today").value = "2026-08-14"; renderChecklist(); });

// ---------------- 전시 주최·사무국 ----------------
async function loadInbox() {
  const qs = await api.questions(), el = $("#inbox");
  setCnt(qs);
  if (!qs.length) { el.innerHTML = `<p class="empty">아직 질문이 없습니다. AI Assistant에 문서에 없는 질문(예: 참가업체 주차 지원이 있나요?)을 해 보세요.</p>`; return; }
  el.innerHTML = qs.map(q => `<div class="q"><div class="qt">${esc(q.question)}</div>
    <div class="qm">${esc(q.asked_at)} · ${q.count}회 · ${q.status === "open" ? "<span class='pill warn'>답변 대기</span>" : "<span class='pill ok'>승인됨 · FAQ 반영</span>"}</div>
    ${q.status === "open" ? `<details data-id="${q.id}"><summary>답변 작성</summary><div class="draft">관련 근거를 불러오는 중…</div>
      <form class="approve" data-id="${q.id}"><textarea required placeholder="참가기업에게 줄 공식 답변"></textarea><button>승인하고 FAQ에 반영</button></form></details>`
      : `<div class="rel">${esc(q.answer)}</div>`}</div>`).join("");
}
$("#inbox").addEventListener("toggle", async e => {
  const d = e.target; if (d.tagName !== "DETAILS" || !d.open) return;
  const r = await api.draft(+d.dataset.id);
  $(".draft", d).innerHTML = `<div class="muted">가까운 문서 내용(정답이 아닐 수 있음):</div>` +
    (r.related.length ? r.related.map(x => `<div class="rel">${esc(x.text)}… ${srcChip({ doc_id: x.doc_id || "", title: x.title, page: x.page })}</div>`).join("") : `<p class="empty">관련 문서 없음</p>`);
}, true);
$("#inbox").addEventListener("submit", async e => {
  e.preventDefault(); const f = e.target;
  await api.approve(+f.dataset.id, $("textarea", f).value.trim());
  loadInbox();
  if (MODE === "server") (await api.documents()).forEach(d => DOCS[d.doc_id] = d);
});


function setCnt(qs) { const c = $("#inboxCnt"); if (c) c.textContent = qs.filter(q => q.status === "open").length; }
async function refreshInboxCount() { if (ROLE === "organizer") { setCnt(await api.questions()); if (PAGE === "org-inbox") loadInbox(); } }

async function loadDocs() {
  const cs = await api.conflicts(EVENT);
  $("#conflicts").innerHTML = cs.length ? cs.map(c => `<div class="cfl"><b>${esc(c.topic)}</b> — ${c.values.map(esc).join(" / ")} · <span class="pill warn">${esc(c.status)}</span>
    <div>${c.sources.map(s => `${esc(s.value)}: ${srcChip(s, s.quote)}`).join(" ")}</div></div>`).join("") : `<p class="empty">감지된 충돌이 없습니다.</p>`;
  const docs = await api.documents();
  docs.forEach(d => DOCS[d.doc_id] = d);
  $("#docs").innerHTML = `<table class="tbl"><tr><th>문서</th><th>구분</th><th>범위</th><th>쪽·건</th></tr>${docs.map(d => `<tr><td>${esc(d.title)}</td><td>${esc(d.doc_type)}</td><td>${d.event_id === "coex" ? "전시장 공통" : esc(d.event_id)}</td><td>${d.pages}</td></tr>`).join("")}</table>`;
}
$("#upload").addEventListener("submit", async e => {
  e.preventDefault();
  if (MODE !== "server") { $("#upMsg").textContent = "정적 데모에서는 PDF 등록을 할 수 없습니다. 서버 버전(python -m backend.devserver)에서 실행하세요."; return; }
  const fd = new FormData(e.target); fd.append("event_id", EVENT); fd.append("event", $("#event").selectedOptions[0].textContent);
  $("#upMsg").textContent = "텍스트 추출과 색인 중…";
  const r = await (await fetch("/api/documents/upload", { method: "POST", body: fd })).json();
  $("#upMsg").textContent = r.error ? r.error : `등록 완료: ${r.pages_indexed}쪽 색인${r.pages_skipped.length ? `, 텍스트 없는 ${r.pages_skipped.length}쪽 제외` : ""}`;
  loadDocs();
});

// ---------------- 시작 ----------------
(async function init() {
  try { await api.get("/api/stats"); } catch { MODE = "demo"; }
  if (MODE === "demo" && !window.DEMO) { document.body.innerHTML = "<p style='padding:24px'>서버에 연결할 수 없고 데모 데이터도 없습니다.</p>"; return; }
  if (MODE === "demo") { const b = $("#modeBanner"); b.hidden = false; b.textContent = "정적 데모: 서버 없이 미리 색인한 문서로 동작합니다. 자유 질문은 간이 검색이라 서버 버전과 결과가 다를 수 있고, 공지·승인은 이 브라우저 탭에서만 유지됩니다."; }
  const evs = (await api.events()).filter(e => e.event_id !== "coex");
  $("#event").innerHTML = evs.map(e => `<option value="${esc(e.event_id)}">${esc(e.event)}</option>`).join("");
  EVENT = evs[0]?.event_id || EVENT;
  (await api.documents()).forEach(d => DOCS[d.doc_id] = d);
  const st = await api.stats();
  $("#llmMode").textContent = `문서 ${st.documents}건 · 청크 ${st.chunks}개 · LLM ${st.llm}`;
  $("#today").value = new Date().toISOString().slice(0, 10);
  let saved = "guest"; try { saved = localStorage.getItem("ef-role") || "guest"; } catch {}
  setRole(NAV[saved] ? saved : "guest");
})();

// ---------------- 정적 데모용 간이 엔진 ----------------
let DEMO_INBOX = [], DEMO_NOTICES = [];
function demoInfo(ev) {
  const R = DEMO.rules[ev]; if (!R) return { event_id: ev, error: "행사 개요가 아직 등록되지 않았습니다." };
  return { event_id: ev, event: R.event, period: R.period, source_doc: R.source_doc, period_page: R.period_source_page, ems: R.ems };
}
function demoAddDoc(doc_id, title, short, ev, page, text) {
  // 공지·승인 FAQ를 브라우저 간이 색인에 추가
  const toks = bigrams(title + " " + text), c = { doc_id, title, event_id: ev, page, text, toks, boost: 1.25 };
  DEMO.chunks.push(c); new Set(toks).forEach(t => DEMO.df[t] = (DEMO.df[t] || 0) + 1);
  (DEMO.pages[doc_id] ||= { title, pages: {} }).pages[page] = text;
  if (!DOCS[doc_id]) DOCS[doc_id] = { doc_id, title, short, event_id: ev, doc_type: short.includes("공지") ? "공지" : "FAQ", pages: 0 };
  DOCS[doc_id].pages++;
}
function demoAddNotice(ev, title, body) {
  const id = DEMO_NOTICES.length + 1, now = new Date(), at = new Date(now - now.getTimezoneOffset() * 6e4).toISOString().slice(0, 19);
  DEMO_NOTICES.unshift({ id, event_id: ev, title, body, author: "사무국", created_at: at });
  demoAddDoc(`notice-${ev}`, "사무국 공지사항", "사무국 공지", ev, id, `[공지 ${at.slice(0, 10)}] ${title} — ${body}`);
  return { ok: true, id, indexed: true };
}

function demoPage(d, p) { const doc = DEMO.pages[d] || {}; return { doc_id: d, page: p, title: doc.title, text: (doc.pages || {})[p] || "" }; }
function bigrams(s) {
  const out = []; (s.toLowerCase().match(/[가-힣]+|[a-z]+|\d+/g) || []).forEach(w => { out.push(w); for (let i = 0; i < w.length - 1; i++) out.push(w.slice(i, i + 2)); }); return out;
}
function demoSearch(q, ev) {
  const qt = bigrams(q), N = DEMO.chunks.length, df = DEMO.df;
  return DEMO.chunks.map(c => {
    if (c.event_id !== ev && c.event_id !== "coex") return [0, c];
    const tf = {}; c.toks.forEach(t => tf[t] = (tf[t] || 0) + 1);
    let s = 0; qt.forEach(t => { if (tf[t]) { const idf = Math.log(1 + (N - (df[t] || 0) + .5) / ((df[t] || 0) + .5)); s += idf * tf[t] * 2.2 / (tf[t] + 1.2 * (.25 + .75 * c.toks.length / DEMO.avg)); } });
    return [s * (c.boost || 1), c];
  }).filter(x => x[0] > 0).sort((a, b) => b[0] - a[0]).slice(0, 3);
}
function demoInboxAdd(q) {
  const ex = DEMO_INBOX.find(x => x.question === q && x.status === "open");
  if (ex) ex.count++; else DEMO_INBOX.unshift({ id: Date.now(), question: q, asked_at: new Date().toLocaleString(), count: 1, status: "open" });
}
function demoAsk(q, ev) {
  q = q.trim();
  const scored = demoSearch(q, ev), pre = DEMO.answers[q];
  // 새 공지·승인 FAQ가 가장 잘 맞으면 그것으로 답하고, 아니면 서버 엔진이 미리 계산한 답을 쓴다
  const fresh = scored.length && scored[0][1].boost && scored[0][0] >= 12;
  if (pre && !fresh) { if (pre.status === "확인 필요") demoInboxAdd(q); return pre; }
  if (!scored.length || scored[0][0] < 12) {
    demoInboxAdd(q);
    return { status: "확인 필요", mode: "none", answer: "등록된 공식 문서에서 이 질문의 근거를 찾지 못했습니다. 추측해서 답하지 않고 사무국 질문함에 전달합니다.", evidence: [], conflicts: [] };
  }
  const qs = new Set(bigrams(q));
  const sents = scored.flatMap(([, c], rank) => c.text.split(/(?<=[.다])\s+/).map(s => [bigrams(s).filter(t => qs.has(t)).length / (1 + Math.sqrt(s.length)) + (rank === 0 ? .3 : 0), s, c]))
    .filter(x => x[0] > 0).sort((a, b) => b[0] - a[0]).filter((x, i, arr) => i === 0 || x[0] >= arr[0][0] * .45).slice(0, 3);
  return { status: "근거 있음", mode: "extractive", answer: "", evidence: sents.map(([, s, c]) => ({ sentence: s, doc_id: c.doc_id, title: c.title, page: c.page })), conflicts: [] };
}
function demoDraft(id) { const q = DEMO_INBOX.find(x => x.id === id); return { question: q, related: [] }; }
function demoApprove(id, answer) {
  const q = DEMO_INBOX.find(x => x.id === id); if (!q) return { ok: false };
  q.status = "approved"; q.answer = answer;
  const n = DEMO_INBOX.filter(x => x.status === "approved").length, text = `[사무국 답변] ${q.question.replace(/[?？\s]+$/, "")} — ${answer}`;
  demoAddDoc(`faq-${EVENT}`, "사무국 승인 FAQ", "사무국 승인 FAQ", EVENT, n, text);
  DEMO.answers[q.question] = { status: "근거 있음", mode: "extractive", answer, evidence: [{ sentence: text, doc_id: `faq-${EVENT}`, title: "사무국 승인 FAQ", page: n }], conflicts: [] };
  return { ok: true };
}
function demoChecklist(ev, p, today) {
  const R = DEMO.rules[ev]; if (!R) return { error: "이 행사는 아직 체크리스트 규칙이 등록되지 않았습니다." };
  const td = today ? new Date(today) : new Date(), booth = p.booth;
  const ok = w => ({ always: true, always_optional: true, "booth == '독립'": booth === "독립", "power_kw > 0": p.power_kw > 0 })[w] ?? !!p[w];
  const order = { "필수": 0, "조건부 필수": 1, "선택": 2 };
  const items = R.items.filter(i => ok(i.when)).map(i => {
    let note = i.note, flag = null;
    if (i.note_by_booth) note = i.note_by_booth[booth] || i.note_by_booth.default;
    if (i.conflict_unless && booth !== i.conflict_unless) flag = "문서 간 표기 차이 · 사무국 확인 필요";
    if (["sponsor", "mdmeeting"].includes(i.id)) flag = "문서 내 날짜 차이 · 사무국 확인 필요";
    let d = null, dday = "마감일 표기 없음 · 확인 필요";
    if (i.deadline) { d = Math.round((new Date(i.deadline) - new Date(td.toISOString().slice(0, 10))) / 864e5); dday = d > 0 ? `D-${d}` : d === 0 ? "D-day" : `마감 ${-d}일 지남`; }
    return { ...i, note, flag, days_left: d, dday, sources: i.pages.map(pg => ({ doc_id: R.source_doc, page: pg })).concat(i.platform_ref ? [i.platform_ref] : []) };
  }).sort((a, b) => order[a.level] - order[b.level] || (a.days_left ?? 9999) - (b.days_left ?? 9999));
  const pr = R.prices, lines = [];
  if (p.power_kw) lines.push({ name: `전기 ${p.power_kw}kW (${p.refrigeration ? "24시간" : "주간"})`, amount: (p.refrigeration ? pr.power_24h_per_kw : pr.power_day_per_kw) * p.power_kw });
  [["lan", "유선 LAN 1회선"], ["water", "급배수 1개소"], ["air", "압축공기 1개소"]].forEach(([k, l]) => p[k] && lines.push({ name: l, amount: pr[k] }));
  return { event: R.event, period: R.period, today: td.toISOString().slice(0, 10), items, ems: R.ems,
    estimate: { lines, total: lines.reduce((a, b) => a + b.amount, 0), vat: pr.vat, pages: pr.source_pages, note: "매뉴얼 단가로 계산한 참고값. 실제 청구액은 사무국 인보이스 기준." },
    summary: { required: items.filter(i => i.level !== "선택").length, optional: items.filter(i => i.level === "선택").length, flags: items.filter(i => i.flag).length } };
}
