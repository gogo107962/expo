"""수집한 공식 FAQ(faq_merged_*.json) → 파이프라인 소스 파일로 변환.

- data/sources/faq/<event_id>.json : 행사별 FAQ 원문(질문·답변·대상·분류·출처 URL)
- data/sources/events.json        : 행사 레지스트리(FAQ가 없는 행사도 포함, 수집 상태 기록)
실행: python scripts/import_faq.py data/sources/faq_merged_2026-11-02.json
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "data", "sources")

# 수집 파일의 행사명 → (event_id, series). series는 같은 전시회의 연도별 회차를 묶는 키(시계열).
IDS = {
    "AIoT 국제전시회": ("aiot2026", "aiot"),
    "2026 푸드위크 코리아": ("foodweek2026", "foodweek"),
    "제25회 서울카페쇼": ("cafeshow2026", "cafeshow"),
    "대한미용성형레이저의학회": ("asls2026", "asls"),
    "제435회 웨덱스": ("weddex435", "weddex"),
    "AI 콘텐츠 페스티벌": ("aicontent2026", "aicontent"),
    "코엑스 글로벌 베이비페어": ("globalbaby2026", "globalbaby"),
    "제58회 서울국제유아교육전": ("kidsfair58", "kidsfair"),
    "2026 트래블 쇼": ("travelshow2026", "travelshow"),
    "소싱인마켓 2026": ("sourcing2026", "sourcing"),
    "제55회 필리핀유학박람회": ("phuhak55", "phuhak"),
    "제46회 iBN 호주유학": ("ibn46", "ibn"),
    "디자인코리아 2026": ("designkorea2026", "designkorea"),
    "2026 서울디자인페스티벌": ("sdf2026", "sdf"),
    "2026 대한민국 발명특허대전": ("kinpex2026", "kinpex"),
    "2026 상표·디자인권展": ("trademark2026", "trademark"),
    "2026 서울국제발명전시회": ("siif2026", "siif"),
    "2026 월드 웹툰 페스티벌": ("webtoon2026", "webtoon"),
    "제11회 대한민국 소프트웨어대전": ("softwave2026", "softwave"),
    "KIMES 2027": ("kimes2027", "kimes"),
    "2026 서울국제도서전": ("sibf2026", "sibf"),
    "KES 2026": ("kes2026", "kes"),
    "프랜차이즈 창업박람회 COEX": ("franchise86", "franchisecoex"),
    "KHF 국제병원": ("khf", "khf"),
    "Frieze Seoul 2026": ("frieze2026", "frieze"),
    "올댓트래블 2026": ("alltt2026", "alltt"),
    "in-cosmetics Korea": ("incos", "incos"),
    "2026 서울커피엑스포": ("coffeexpo2026", "coffeexpo"),
    "인터배터리": ("interbattery", "interbattery"),
    "2026 서울 일러스트코리아": ("illust2026", "illustkorea"),
}


def ident(name):
    for k, v in IDS.items():
        if name.startswith(k):
            return v
    raise KeyError(f"event_id 매핑 없음: {name}")


def main(path):
    data = json.load(open(path, encoding="utf-8"))
    os.makedirs(os.path.join(SRC, "faq"), exist_ok=True)
    events = []
    for e in data["events"]:
        eid, series = ident(e["event"])
        start, _, end = (e.get("dates") or "").partition("~")
        events.append({
            "event_id": eid, "name": e["event"], "series": series,
            "start": start.strip() or None, "end": (end.strip() or start.strip()) or None,
            "venue": "코엑스", "hall": e.get("hall") or None, "organizer": e.get("organizer") or None,
            "homepage": e.get("homepage") or None, "faq_status": e["status"],
            "faq_urls": e.get("faq_urls", []), "note": e.get("note") or None,
        })
        if e["faqs"]:
            out = {"event_id": eid, "event": e["event"], "collected_at": "2026-11-02",
                   "items": [{"n": i + 1, **q} for i, q in enumerate(e["faqs"])]}
            with open(os.path.join(SRC, "faq", f"{eid}.json"), "w", encoding="utf-8") as f:
                json.dump(out, f, ensure_ascii=False, indent=1)
    # 플랫폼 공통(코엑스) 항목을 맨 앞에
    events.insert(0, {"event_id": "coex", "name": "코엑스 전시장 공통", "series": "coex", "start": None, "end": None,
                      "venue": "코엑스", "hall": None, "organizer": "(주)코엑스", "homepage": "https://business.coex.co.kr/",
                      "faq_status": "-", "faq_urls": [], "note": "모든 코엑스 행사에 적용되는 전시장 공통 규정"})
    with open(os.path.join(SRC, "events.json"), "w", encoding="utf-8") as f:
        json.dump({"updated": "2026-11-02", "events": events}, f, ensure_ascii=False, indent=1)
    print(f"행사 {len(events)}개, FAQ 파일 {sum(1 for e in data['events'] if e['faqs'])}개 작성")


if __name__ == "__main__":
    main(sys.argv[1])
