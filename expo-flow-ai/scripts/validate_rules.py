"""행사 규칙 파일 검사기 — 규칙의 모든 근거 인용이 수집한 원문에 실제로 있는지 확인한다.

검사 내용
  1. refs의 파일이 있는지
  2. 모든 quote가 해당 원문(쪽/문항 지정 시 그 쪽)에 있는지 (공백 무시 비교)
  3. items: 필수 필드, level 값, 날짜 형식, 근거가 하나 이상 있는지
  4. deadline과 deadline_candidates를 동시에 쓰지 않았는지(충돌이면 하나를 고르지 않는다)
실행: python scripts/validate_rules.py [data/rules/sourcing2026.json ...]
"""
import glob
import json
import os
import re
import sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "data", "sources")
LEVELS = {"필수", "조건부 필수", "선택"}
WS = re.compile(r"\s+")


def squash(s):
    return WS.sub("", s or "")


def load_texts(path):
    """원문 파일 → {loc: text}. loc=None은 전체."""
    j = json.load(open(path, encoding="utf-8"))
    out = {}
    if "items" in j and isinstance(j["items"], list):  # FAQ
        for q in j["items"]:
            out[q["n"]] = f"{q['question']} — {q['answer']}"
    elif isinstance(j.get("pages"), list):  # 첨부(쪽)
        for i, p in enumerate(j["pages"], 1):
            out[p.get("page", i)] = p.get("text", "")
    else:  # 웹페이지 한 장
        out[None] = j.get("text", "")
        if j.get("notion_properties"):
            out["notion_properties"] = json.dumps(j["notion_properties"], ensure_ascii=False)
    out.setdefault(None, "\n".join(v for k, v in out.items() if k is not None))
    return out


def check(path):
    rules = json.load(open(path, encoding="utf-8"))
    errs, n_quotes = [], 0
    cache = {}

    def text_of(ref, loc=None, field=None):
        r = rules["refs"].get(ref)
        if not r:
            raise KeyError(f"정의되지 않은 ref '{ref}'")
        if ref not in cache:
            cache[ref] = load_texts(os.path.join(SRC, r["file"]))
        t = cache[ref]
        key = field or loc
        if key is not None and key not in t:
            raise KeyError(f"{ref}에 '{key}' 위치 없음")
        return t[key] if key is not None else t[None]

    def verify(src, where):
        nonlocal n_quotes
        if not src.get("quote"):
            errs.append(f"{where}: quote 없음")
            return
        try:
            body = text_of(src["ref"], src.get("loc"), src.get("field"))
        except (KeyError, FileNotFoundError) as e:
            errs.append(f"{where}: {e}")
            return
        n_quotes += 1
        if squash(src["quote"]) not in squash(body):
            errs.append(f"{where}: 원문에 없는 인용 → [{src['ref']} {src.get('loc', '')}] \"{src['quote'][:60]}\"")

    for ref, r in rules["refs"].items():
        if not os.path.exists(os.path.join(SRC, r["file"])):
            errs.append(f"refs.{ref}: 파일 없음 {r['file']}")

    for k in ("period_source",):
        if rules.get(k):
            verify(rules[k], k)
    if rules.get("ems", {}).get("source"):
        verify(rules["ems"]["source"], "ems")
    for i, s in enumerate(rules.get("prices", {}).get("sources", [])):
        verify(s, f"prices.sources[{i}]")
    for i, ex in enumerate(rules.get("prices", {}).get("extra", [])):
        verify(ex["source"], f"prices.extra[{i}]")

    ids = set()
    for it in rules["items"]:
        w = f"items.{it.get('id')}"
        for f in ("id", "name", "level", "when", "where"):
            if not it.get(f):
                errs.append(f"{w}: '{f}' 없음")
        if it["id"] in ids:
            errs.append(f"{w}: id 중복")
        ids.add(it["id"])
        if it.get("level") not in LEVELS:
            errs.append(f"{w}: level '{it.get('level')}'는 {sorted(LEVELS)} 중 하나여야 함")
        if it.get("deadline") and it.get("deadline_candidates"):
            errs.append(f"{w}: deadline과 deadline_candidates를 함께 쓰지 않는다(충돌이면 고르지 않음)")
        dates = [it.get("deadline")] + [c["date"] for c in it.get("deadline_candidates", [])] \
            + [v["date"] for v in it.get("deadline_by_booth", {}).values()]
        for d in filter(None, dates):
            try:
                date.fromisoformat(d)
            except ValueError:
                errs.append(f"{w}: 날짜 형식 오류 '{d}'")
        srcs = it.get("sources", []) + it.get("deadline_candidates", []) + list(it.get("deadline_by_booth", {}).values())
        if not srcs:
            errs.append(f"{w}: 근거 없음")
        for j, s in enumerate(srcs):
            verify(s, f"{w}.source[{j}]")
        if len({c['date'] for c in it.get('deadline_candidates', [])}) == 1:
            errs.append(f"{w}: 후보 날짜가 하나뿐 → deadline으로 쓰기")

    for c in rules.get("known_conflicts", []):
        w = f"known_conflicts.{c['id']}"
        if c.get("kind") not in ("누락", "오기") and len({s["value"] for s in c["sources"]}) < 2:
            errs.append(f"{w}: 값이 둘 이상이어야 충돌")
        for j, s in enumerate(c["sources"]):
            verify(s, f"{w}[{j}]")

    print(f"{os.path.relpath(path, ROOT)}: 항목 {len(rules['items'])} · 충돌 {len(rules.get('known_conflicts', []))} · 인용 {n_quotes}개 검사")
    for e in errs:
        print("  ✗", e)
    if not errs:
        print("  ✓ 모든 인용이 원문과 일치")
    return not errs


if __name__ == "__main__":
    paths = sys.argv[1:] or [p for p in glob.glob(os.path.join(ROOT, "data", "rules", "*.json")) if json.load(open(p, encoding="utf-8")).get("refs")]
    ok = all([check(p) for p in paths])
    sys.exit(0 if ok else 1)
