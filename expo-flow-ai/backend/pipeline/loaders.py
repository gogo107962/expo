"""소스 종류별 로더. 모든 로더는 같은 모양의 문서(dict)를 돌려준다.

문서 = {doc_id, title, short, event_id, owner, category, audience, unit, source_url, published,
        collected_at, publisher, note, pages: [{page, text, label, ...}]}
- owner   : 코엑스 / 주최사 / 사무국 작성        (보드의 데이터 ①②)
- category: 매뉴얼 / 신청서 양식 / 협력업체 / 전시홀 정보 / 배치도 / 부스 정보 / 전시회 정보 / FAQ / 공지
- unit    : 인용 단위(쪽 / 문항 / 항목) → 답변 출처 표기에 사용
"""
import glob
import json
import os
import re
import subprocess

from ..core.text import normalize


def _abs(root, pattern):
    return sorted(glob.glob(os.path.join(root, pattern)))


def load_pages_json(src, root, registry):
    """이미 쪽 단위로 정리된 JSON(텍스트 추출본·수기 전사본)."""
    out = []
    for path in _abs(root, src["path"]):
        d = json.load(open(path, encoding="utf-8"))
        out.append({
            "doc_id": d["doc_id"], "title": d["title"], "short": d.get("short", d["title"]),
            "event_id": src.get("event_id", d.get("event_id")), "owner": src["owner"], "category": src["category"],
            "audience": src.get("audience", "공통"), "unit": src.get("unit", "쪽"),
            "source_url": src.get("source_url"), "published": src.get("published"),
            "collected_at": src.get("collected_at"), "publisher": d.get("publisher"), "note": d.get("note"),
            "pages": [{"page": p["page"], "text": normalize(p["text"]), "label": f"{p['page']}쪽"} for p in d["pages"]],
        })
    return out


def load_faq_json(src, root, registry):
    """행사별 공식 FAQ(질문·답변). 1문항 = 1페이지. 질문 끝의 '?'에서 문장이 끊기지 않게 '—'로 잇는다."""
    out = []
    for path in _abs(root, src["path"]):
        d = json.load(open(path, encoding="utf-8"))
        ev = registry.get(d["event_id"], {})
        pages, auds, urls = [], set(), []
        for it in d["items"]:
            q, a = it["question"].strip(), it["answer"].strip()
            pages.append({"page": it["n"], "label": f"FAQ #{it['n']}", "q": q, "a": a,
                          "audience": it.get("audience", "공통"), "topic": it.get("category"),
                          "source_url": it.get("source_url"),
                          "text": normalize(f"{q.rstrip('?？ ')} — {a}")})
            auds.add(it.get("audience", "공통"))
            if it.get("source_url") and it["source_url"] not in urls:
                urls.append(it["source_url"])
        out.append({
            "doc_id": f"pubfaq-{d['event_id']}", "title": f"{d['event']} 공식 FAQ", "short": "공식 FAQ",
            "event_id": d["event_id"], "owner": src["owner"], "category": "FAQ",
            "audience": "공통" if len(auds) > 1 else next(iter(auds), "공통"), "unit": "문항",
            "source_url": urls[0] if urls else None, "source_urls": urls, "published": None,
            "collected_at": d.get("collected_at", src.get("collected_at")),
            "publisher": ev.get("organizer") or "행사 사무국", "note": ev.get("note"), "pages": pages,
        })
    return out


def load_records_json(src, root, registry):
    """표 형태 자료(협력업체 목록, 부스 정보 등). 1행 = 1항목."""
    out = []
    for path in _abs(root, src["path"]):
        d = json.load(open(path, encoding="utf-8"))
        fields = d.get("fields") or list(d["records"][0].keys())
        pages = []
        for i, r in enumerate(d["records"], 1):
            text = " · ".join(f"{k}: {r[k]}" for k in fields if r.get(k) not in (None, ""))
            pages.append({"page": i, "label": f"항목 {i}", "record": r, "text": normalize(text)})
        out.append({
            "doc_id": d["doc_id"], "title": d["title"], "short": d.get("short", d["title"]),
            "event_id": d.get("event_id", "coex"), "owner": d["owner"], "category": d["category"],
            "audience": d.get("audience", "참가기업"), "unit": "항목", "source_url": d.get("source_url"),
            "published": d.get("published"), "collected_at": d.get("collected_at"),
            "publisher": d.get("publisher"), "note": d.get("note"), "fields": fields, "pages": pages,
        })
    return out


def pdf_pages(path):
    """pdftotext로 쪽별 텍스트. 텍스트가 거의 없는 쪽(도면·이미지)은 건너뛰고 번호를 돌려준다."""
    info = subprocess.run(["pdfinfo", path], capture_output=True, text=True).stdout
    n = int(re.search(r"Pages:\s+(\d+)", info).group(1))
    pages, skipped = [], []
    for p in range(1, n + 1):
        t = subprocess.run(["pdftotext", "-f", str(p), "-l", str(p), "-layout", path, "-"],
                           capture_output=True, text=True, timeout=60).stdout
        t = re.sub(r"\s+", " ", t).strip()
        (pages.append({"page": p, "text": t, "label": f"{p}쪽"}) if len(t.replace(" ", "")) > 40 else skipped.append(p))
    return pages, skipped


def load_pdf(src, root, registry):
    out = []
    for path in _abs(root, src["path"]):
        meta_path = path[:-4] + ".meta.json"
        if not os.path.exists(meta_path):
            raise ValueError(f"메타데이터 파일이 없습니다: {meta_path}")
        m = json.load(open(meta_path, encoding="utf-8"))
        pages, skipped = pdf_pages(path)
        out.append({**{k: m.get(k) for k in ("doc_id", "title", "short", "event_id", "owner", "category", "audience",
                                               "source_url", "published", "collected_at", "publisher")},
                    "unit": "쪽", "note": (m.get("note") or "") + (f" 텍스트 없는 쪽 제외: {skipped}" if skipped else ""),
                    "pages": pages})
    return out


LOADERS = {"pages_json": load_pages_json, "faq_json": load_faq_json,
           "records_json": load_records_json, "pdf": load_pdf}
