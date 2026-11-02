"""브라우저 추출 결과(JSON 문자열 리터럴)를 site/<slug>.json으로 저장. 사용: python save.py <파일>  (파일 안에 리터럴 여러 줄)"""
import json, sys, re, os
for line in open(sys.argv[1], encoding="utf-8").read().split("\n@@@\n"):
    line = line.strip()
    if not line: continue
    obj = json.loads(json.loads(line))
    obj["collected_at"] = "2026-11-02"
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", obj["url"].split("sourcinginmarket.co.kr/")[-1].strip("/") or "home")
    json.dump(obj, open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "sources", "sourcing", "site", f"{slug}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(slug, len(obj["text"]), "chars", len(obj["images"]), "img", len(obj["attachments"]), "files")
