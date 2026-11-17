"""답 정확도 평가(답에 '꼭 들어가야 할 말'이 들어 있는가)를 서버 안에서도 돌릴 수 있게 한 모듈.

- scripts/answer_eval.py(명령줄)와 GET /api/eval/answers(배포본에서 직접 재기)가 같이 쓴다.
- 배포 서버는 CPU가 달라 임베딩 값이 로컬과 조금 다르므로(docs/EMBEDDING.md "배포본 실측"), 발표 수치는 배포본에서 잰 값을 써야 한다.
  예전에는 브라우저에서 110문항을 하나씩 보내 쟀는데(질문 기록이 쌓임), 이 모듈은 record=False로 물어 기록을 남기지 않는다.
- 질문·정답 문구(must)는 Claude 초안이다(사람 검토 전).
"""
import json
import os
import re
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FILES = [("기존 평가", "data/eval/sourcing2026_questions.json"), ("기존 평가", "data/eval/sourcing2026_holdout.json"),
         ("말 바꾼 질문", "data/eval/paraphrase/paraphrase_20261110.json"), ("구어 홀드아웃", "data/eval/paraphrase/holdout_20261111.json")]


def load():
    out = []
    for label, fn in FILES:
        with open(os.path.join(ROOT, fn), encoding="utf-8") as f:
            d = json.load(f)
        for s in d.get("sets") or [d]:
            if s["event_id"] != "sourcing2026":
                continue
            for it in s["items"]:
                out.append({"set": label, "event": s["event_id"], "q": it["q"], "expect": "abstain" if it.get("expect") == "abstain" else "answer",
                            "must": it.get("must"), "gold": it.get("gold") or []})
    return out


_LEAD = re.compile(r"^(질문을 ‘[^’]*’\(으\)로 이해하고 찾았어요\.?\s*)?(문서와 표현이 달라 확정 답은 아니에요[^\n]*)?\n?")


def has_all(must, text):
    # 답 맨 위의 안내 줄("질문을 ‘전대’(으)로 이해하고 찾았어요 …")은 빼고 센다 — 이 줄에는 사전이 이어 준 문서 용어가 그대로 적혀 있어서,
    # 답 본문에 그 말이 없어도 정답 문구가 걸렸다(2026-11-12 전수 대조에서 찾은 거짓 양성).
    t = re.sub(r"[ \t]+", " ", _LEAD.sub("", text or "", count=1))
    return all(re.search(p, t, re.I) for p in must)


def head_of(answer):
    """맨 위 덩어리: 직접 답. '함께 확인할 내용'·'문서에서 찾은 관련 내용'·'덧붙임'·경고문 앞까지."""
    return re.split(r"\n\n(?:함께 확인할 내용|문서에서 찾은 관련 내용|덧붙임|⚠)", answer or "")[0]


def judge(it, r):
    """한 문항의 판정 꼬리표: 정답 / 뒤쪽 / 오답 / 관련○ / 관련✗ / 보류 / 보류OK / 뚫림. must가 없는 답 요구 문항은 None."""
    ok = r["status"] != "확인 필요"
    if it["expect"] == "abstain":
        return "뚫림" if ok else "보류OK"
    if not it["must"]:
        return None
    if not ok:
        return "보류"
    if r.get("tier") == "relaxed":
        return "관련○" if has_all(it["must"], r["answer"]) else "관련✗"
    if has_all(it["must"], head_of(r["answer"])):
        return "정답"
    return "뒤쪽" if has_all(it["must"], r["answer"]) else "오답"


def evaluate(svc):
    """서비스(svc.ask, 기록 없이)로 전체 문항을 물어 집계한다."""
    t0 = time.time()
    sets, rows, every = {}, [], []
    blank = lambda: dict(n=0, direct=0, head=0, full=0, related=0, related_ok=0, held=0, n_abs=0, abs_held=0)
    for no, it in enumerate(load(), 1):
        r = svc.ask(it["q"], it["event"], record=False)
        tag = judge(it, r)
        # 사람 판정용: 문항마다 답 전문을 남긴다(번호는 load() 순서 — 사람 판정표의 번호와 같다). GET /api/eval/answers.csv 로 내려받는다.
        every.append({"no": no, "set": it["set"], "expect": "보류해야 함" if it["expect"] == "abstain" else "답해야 함", "q": it["q"],
                      "must": " · ".join(it["must"] or []), "tag": tag or "", "status": r.get("status") or "", "mode": (r.get("mode") or "")[:60],
                      "answer": r.get("answer") or "", "sources": " / ".join(dict.fromkeys(str(c.get("title") or c.get("doc_id") or "") for c in (r.get("citations") or [])[:5]))})
        if tag is None:
            continue
        a = sets.setdefault(it["set"], blank())
        if tag in ("뚫림", "보류OK"):
            a["n_abs"] += 1
            a["abs_held"] += tag == "보류OK"
        else:
            a["n"] += 1
            a["held"] += tag == "보류"
            a["related"] += tag in ("관련○", "관련✗")
            a["related_ok"] += tag == "관련○"
            a["direct"] += tag in ("정답", "뒤쪽", "오답")
            a["head"] += tag == "정답"
            a["full"] += tag in ("정답", "뒤쪽")
        if tag not in ("정답", "관련○", "보류OK"):
            rows.append({"tag": tag, "set": it["set"], "q": it["q"], "first": (r.get("answer") or "").split("\n")[0][:90]})
    total = blank()
    for a in sets.values():
        for k in total:
            total[k] += a[k]
    return {"sets": sets, "total": total,
            "contains_answer": total["full"] + total["related_ok"], "answerable": total["n"],
            "not_correct": rows, "elapsed_s": round(time.time() - t0, 1), "_every": every,
            "note": "질문·정답 문구는 Claude 초안(사람 검토 전). contains_answer = 직접 답 전체 정답 + 관련 문서 내용 안의 정답."}


# ---- 서버에서 뒤로 돌리기(요청 하나가 수십 초 걸리지 않게) ----
_state = {"state": "idle", "started_at": None, "finished_at": None, "result": None, "error": None}
_lock = threading.Lock()
FRESH_S = 600      # 끝난 지 10분 안이면 다시 돌리지 않고 그 결과를 준다


def run_in_background(svc, force=False):
    with _lock:
        if _state["state"] == "running":
            return status()
        if _state["state"] == "done" and not force and _state["finished_at"] and time.time() - _state["finished_at"] < FRESH_S:
            return status()
        _state.update(state="running", started_at=time.time(), finished_at=None, error=None)

    def work():
        try:
            res = evaluate(svc)
            _state["answers"] = res.pop("_every", [])
            _state.update(state="done", result=res, finished_at=time.time())
        except Exception as e:  # noqa: BLE001
            _state.update(state="error", error=f"{type(e).__name__}: {str(e)[:200]}", finished_at=time.time())

    threading.Thread(target=work, daemon=True).start()
    return status()


def status():
    fmt = lambda t: time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(t)) + " UTC" if t else None
    return {"state": _state["state"], "started_at": fmt(_state["started_at"]), "finished_at": fmt(_state["finished_at"]),
            "error": _state["error"], **(_state["result"] or {})}


CSV_COLS = [("no", "번호"), ("q", "질문"), ("answer", "챗봇 답"), ("tag", "자동 판정"), ("status", "상태"), ("must", "꼭 들어가야 할 말"),
            ("expect", "기대"), ("set", "세트"), ("sources", "답에 붙은 출처"), ("mode", "답 만든 방식")]


def answers_csv():
    """마지막으로 돌린 평가의 문항별 답 전문을 CSV(UTF-8 BOM)로. 아직 돌린 적이 없으면 None.
    스프레드시트가 수식으로 읽지 않게 = + - @ 로 시작하는 칸은 앞에 작은따옴표를 붙인다."""
    import csv
    import io
    rows = _state.get("answers")
    if not rows:
        return None
    safe = lambda v: ("'" + v) if isinstance(v, str) and v[:1] in "=+-@" else v
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow([label for _, label in CSV_COLS])
    for r in rows:
        w.writerow([safe(r.get(k, "")) for k, _ in CSV_COLS])
    fin = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(_state["finished_at"])) if _state.get("finished_at") else ""
    return ("\ufeff" + buf.getvalue()).encode("utf-8"), fin

