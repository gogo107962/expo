# -*- coding: utf-8 -*-
import json, os, sys, re, hashlib
sys.path.insert(0, os.path.dirname(__file__))
from halls import HALLS, PLATZ, U, YT
from guides import PARKING, AMENITIES, LEASE, RENTAL, FACILITIES

OUT = sys.argv[1]
DOCS = os.path.join(OUT, "documents")
os.makedirs(DOCS, exist_ok=True)
OPERATOR = "COEX(코엑스)"
COLLECTED = "2026-11-02"
VERSION = "v1.0"
SRC_TYPE = "web_page"
METHOD = "사용자 Chrome 확장(Claude in Chrome)으로 페이지 DOM 추출. 클라우드 작업공간은 coex.co.kr 접속 차단(프록시 403)."

def raw_path(did): return f"raw/{did}.raw.md"

def chunk_rec(doc, n, section, title, content, imgs=None, vstatus="source_verified"):
    return {"chunk_id": f"{doc['id']}#{n:02d}-{section}", "document_id": doc["id"], "operator": OPERATOR,
            "category": doc["category"], "subcategory": doc["subcategory"], "document_type": doc["document_type"],
            "facility": doc.get("facility"), "section": section, "section_title": title, "content": content,
            "source_url": doc["url"], "collected_at": COLLECTED, "page_title": doc["title"], "source_type": SRC_TYPE,
            "validation_status": vstatus, "related_documents": doc.get("related", []),
            "image_reference": imgs or [], "version": VERSION}

def meta_block(doc, status, vstatus):
    rows = [("document_id",doc["id"]),("category",doc["category"]),("subcategory",doc["subcategory"]),
            ("document_type",doc["document_type"]),("operator",OPERATOR),("facility",doc.get("facility") or ""),
            ("page_title",doc["title"]),("source_url",doc["url"]),("collected_at",COLLECTED),("version",VERSION),
            ("collection_status",status),("validation_status",vstatus),("raw_data",raw_path(doc["id"]))]
    return "---\n" + "\n".join(f"{k}: {v}" for k,v in rows) + "\n---\n"

def write(path, text):
    with open(path, "w", encoding="utf-8") as f: f.write(text)

# ---------------- hall rendering ----------------
def hall_doc(h, is_platz=False):
    d = dict(h); d.update(category="A. 전시홀 시설·규격", subcategory="전시홀 상세", document_type="전시홀 상세 (시설 규격)")
    d["related"] = ["coex-facilities-information","coex-lease-procedure","coex-rental-inquiry","coex-parking-information","coex-amenities"]
    d["related"] += [x["id"] for x in HALLS+[PLATZ] if x["id"]!=h["id"]]
    did = h["id"]; fac = h["facility"]
    imgs = [(f"img-{did}-01","floor_plan",f"{fac} 평면 배치도 (레이아웃 탭 '기본'). 이미지 내용 미분석.",h["plan"]),
            (f"img-{did}-02","location_map",f"전시장 전체에서 {fac} 위치 (레이아웃 탭 '상세 위치', data-link). 이미지 내용 미분석.",h["loc"])]
    for i,s in enumerate(h["slides"]):
        imgs.append((f"img-{did}-{i+3:02d}","promo_photo",f"상단 슬라이드 사진 {i+1} ({s}) — 홍보 사진, 지식 가치 낮음(RAG 제외 권장)",None if False else s))
    d["images"] = imgs
    d["attachments"] = [(f"att-{did}-{i+1:02d}",lab,fn,url,ft) for i,(lab,fn,url,ft) in enumerate(h["downloads"])]
    d["links"] = [("Coex VR 보기",h["vr"],"외부 VR, 수집 제외 (sid 파라미터는 세션성 값일 수 있음)")]
    if h.get("rent"): d["links"].append(("임대료 알아보기",h["rent"],"추가 발견, 미수집"))
    d["links"].append(("홍보 영상(YouTube)",f"{YT}&t={h['video'][0]}s",f"임베드 구간 start={h['video'][0]} end={h['video'][1]}초, 링크만 기록"))
    d["links"].append(("목록보기 / 전체 시설보기","https://business.coex.co.kr/exhibition-hall/facilities-information/","수집 대상(coex-facilities-information)"))
    # sections md
    det = "| 항목 | 내용 |\n| --- | --- |\n" + "\n".join(f"| {k} | " + " / ".join(f"• {v}" for v in vals) + " |" for k,vals in h["detail"])
    spec = "| " + " | ".join(h["spec_head"]) + " |\n|" + " --- |"*len(h["spec_head"]) + "\n" + "\n".join("| "+" | ".join(r)+" |" for r in h["spec"])
    notes = "\n".join(f"\n• {n}" if not n.startswith("*") else f"\n{n}" for n in h["notes"])
    d["md_sections"] = [("개요 (원문 그대로)","\n\n".join(h["overview"])),
                        ("시설 규격 — 상세정보", det + "\n\n> 원문은 2열×2쌍(항목·내용 ×2) 표. '항목 | 내용' 한 줄씩으로 펼침. 글자는 그대로."),
                        ("시설 규격 — 세부규격", spec + "\n" + notes + ("\n\n> 원문 머리글은 2단(면적/규모/높이 아래 m²·Ft², m·Ft). 정제본에서 1단으로 합침." if not is_platz else "\n\n> 원문 표 구조 오류(머리글 열 수 ≠ 데이터 열 수)를 6열로 정리. raw 파일에 원 구조 보존."))]
    # chunks
    det_txt = "; ".join(f"{k}: " + ", ".join(vals) for k,vals in h["detail"])
    ch = []
    ch.append(("overview","개요", f"코엑스 {fac} 개요 (위치 {h['floor_src']}). " + " ".join(h["overview"]), [f"img-{did}-02"]))
    ch.append(("spec-detail","시설 규격 > 상세정보", f"코엑스 {fac} 시설 규격 > 상세정보. {det_txt}.", []))
    rows = []
    for r in h["spec"]:
        rows.append(", ".join(f"{hd} {v}" for hd,v in zip(h["spec_head"],r)))
    st = "needs_review" if any(i.startswith(("세부규격","C1","전체(C","부속룸")) for i in h["issues"]) else "source_verified"
    ch.append(("spec-table","시설 규격 > 세부규격", f"코엑스 {fac} 시설 규격 > 세부규격 표. " + " / ".join(rows) + ". " + " ".join(h["notes"]) +
               (" [검증 메모] " + " ".join(i for i in h["issues"] if i.startswith(("세부규격","C1","전체(C","부속룸","높이"))) if st=="needs_review" else ""), [], st))
    att_txt = "; ".join(f"{lab}: {fn} ({url})" for (_,lab,fn,url,_) in d["attachments"])
    ch.append(("drawings","도면·레이아웃·첨부", f"코엑스 {fac} 도면 및 레이아웃. 도면 다운로드 — {att_txt}. 레이아웃 탭 '기본' 평면 배치도: {h['plan']} / '상세 위치'(전시장 내 위치도): {h['loc']}. Coex VR 보기: {h['vr']}." + (f" 임대료 알아보기: {h['rent']}." if h.get('rent') else " (임대료 알아보기 링크 없음)"), [f"img-{did}-01",f"img-{did}-02"]))
    d["chunks"] = ch
    # structured
    def fld(t):
        o = {"source_value": t[0], "normalized_value": t[1]}
        o["validation_status"] = t[2] if len(t)>2 else ("source_verified" if t[1] is not None else "not_normalized")
        if len(t)>3: o["validation_note"] = t[3]
        return o
    d["structured"] = {"attributes": {k: fld(v) for k,v in h["attrs"].items()},
                       "detail_table_source": {k: vals for k,vals in h["detail"]},
                       "spec_units": [{k: (fld(v) if isinstance(v,tuple) else v) for k,v in u.items()} for u in h["units"]],
                       "spec_notes": h["notes"]}
    if is_platz: d["structured"]["main_facilities_source"] = dict(h["detail"])["주요시설"]
    return d

def facilities_doc():
    d = dict(FACILITIES); halls = HALLS[:2]+[PLATZ]+HALLS[2:]
    summ = {"coex-hall-a":("1F","10,368m²","전시부스 520부스 (3m×3m/부스)","전문전시회"),
            "coex-hall-b":("1F","8,010m² (S/S포함)","전시부스 360부스 (3m×3m/부스)","전문전시회"),
            "coex-hall-the-platz":("2F","2,224m²","최대 114부스 (3m × 2m x 2.5m)","팝업ㆍ상설 전시 이벤트, 제품 런칭쇼 / VIP행사, 프라이빗 파티,데모데이 행사 등"),
            "coex-hall-c":("3F","10,348m²","전시부스 520부스 (3m×3m/부스)","전문전시회"),
            "coex-hall-d":("3F","7,281m² (S/S포함)","전시부스 360부스 (3m×3m/부스)","전문전시회, 대규모 국제 회의및 연회 패션쇼, 시상식 ,각종 이벤트 등")}
    intro = {"coex-hall-a":"1층에 위치한 A홀은 10,368㎡의 면적으로 최대 520개의 부스 설치가 가능하며 접근이 용이한 최적의 전시공간입니다. 친환경 전시시설을 자랑하는 코엑스는 전시장의 조명을 LED로 교체하여 에너지 절감에 앞장서고 있으며, 콘크리트 바닥은 파이텍스 없이도 전시가 가능하게 하여 전시 폐기물을 최소화시키고 있습니다.",
             "coex-hall-b":"1층에 위치한 Hall B는 7,290㎡ 규모의 전시홀과 스윙스페이스로 구성되어 있으며 2개실로 분할하여 사용할 수 있습니다. 또 기둥이 적고, 간격이 넓어 공간활용이 자유로우며, 약 360여개의 전시부스를 설치할 수 있습니다.",
             "coex-hall-the-platz":"전시면적 2,224㎡의 최대 114개의 부스 설치가 가능하며 A홀로부터 접근이 용이한 코엑스의 신규 이벤트홀",
             "coex-hall-c":"3층에 위치한 Hall C는 10,348㎡의 규모로, 무주공간을 포함하고 있어 대규모 행사나 연회, 전문전시회등의 복합행사에 매우 유리합니다.",
             "coex-hall-d":"3층에 위치한 Hall D는 7,000여명을 동시에 수용할 수 있는 초대형 다목적홀로 대규모 국제회의, 개-폐회식, 전당대회, 초대형 이벤트, 각종 총회, 패션쇼, 콘서트 등의 장소로 매우 유용합니다."}
    photos = {"coex-hall-a":"2023/11/A%ED%99%80-1.jpg","coex-hall-b":"2023/11/B%ED%99%80.jpg","coex-hall-the-platz":"2023/12/theplatz-12-scaled.jpg",
              "coex-hall-c":"2023/11/%EB%8C%80%EA%B0%81%EC%84%A0-%EC%A0%84%EA%B2%BD.jpg","coex-hall-d":"2023/11/%EA%B3%B5%EC%8B%A4-%EC%A0%84%EA%B2%BD.jpg"}
    tbl = "| 층 | 시설 | 규모 | 수용능력 | 주요용도 | 상세 페이지 |\n| --- | --- | --- | --- | --- | --- |\n"
    tbl += "\n".join(f"| {summ[h['id']][0]} | {h['facility'].split('(')[0] if h['id']=='coex-hall-the-platz' else h['facility']} | {summ[h['id']][1]} | {summ[h['id']][2]} | {summ[h['id']][3]} | {h['url']} |" for h in halls)
    secs = [("전시홀 요약표 (원문 규모·수용능력·주요용도)", tbl)]
    for h in halls:
        secs.append((f"{summ[h['id']][0]} {h['facility'].split('(')[0] if h['id']=='coex-hall-the-platz' else h['facility']} 소개문 (원문 그대로)", intro[h['id']] + ("\n\n*임대문의는 임대절차 및 상담(https://business.coex.co.kr/meeting-room/lease-procedure/) 을 이용해주시길 바랍니다." if h['id']=='coex-hall-the-platz' else "")))
    d["md_sections"] = secs
    d["chunks"] = [("hall-list","전시홀 목록 요약", "코엑스 전시장 시설안내 > 전시홀 목록(층별). " + " / ".join(f"{summ[h['id']][0]} {h['facility']}: 규모 {summ[h['id']][1]}, 수용능력 {summ[h['id']][2]}, 주요용도 {summ[h['id']][3]}" for h in halls) + ". 각 홀 상세 규격은 개별 페이지 참조.", [])]
    for h in halls:
        nm = "THE PLATZ" if h['id']=='coex-hall-the-platz' else h['facility']
        extra = " THE PLATZ 임대문의는 임대절차 및 상담(https://business.coex.co.kr/meeting-room/lease-procedure/)을 이용." if h['id']=='coex-hall-the-platz' else ""
        d["chunks"].append((f"summary-{h['id'].replace('coex-','')}", f"{nm} 요약", f"코엑스 전시장 시설안내 > {summ[h['id']][0]} {nm} 요약. {intro[h['id']]} 규모: {summ[h['id']][1]}. 수용능력: {summ[h['id']][2]}. 주요용도: {summ[h['id']][3]}.{extra} 상세: {h['url']}", []))
    d["images"] = [(f"img-coex-facilities-information-{i+1:02d}","promo_photo",f"{h['facility']} 대표 사진 ({summ[h['id']][0]} 라벨) — 홍보 사진, 지식 가치 낮음", U+photos[h['id']]) for i,h in enumerate(halls)]
    d["structured"] = {"halls":[{"document_id":h["id"],"floor_label":summ[h['id']][0],"facility":h["facility"],
        "area":{"source_value":summ[h['id']][1]},"capacity":{"source_value":summ[h['id']][2]},"main_use":{"source_value":summ[h['id']][3]},
        "detail_url":h["url"],"cross_check_with_detail_page":"일치(면적·부스 수)"} for h in halls]}
    return d

def guide_doc(g):
    d = dict(g)
    d["md_sections"] = [(t, body) for (_,t,body,_,_) in g["sections"]]
    ch = [(s, t, c, im) for (s,t,_,c,im) in g["sections"] if c]
    for (s,t,c,im) in g.get("extra_chunks", []): ch.append((s,t,c,im))
    order = [s for (s,_,_,_,_) in g["sections"]]
    ch.sort(key=lambda x: order.index(x[0]))
    d["chunks"] = ch
    return d

def fix_img(d):
    out = []
    for (iid, typ, desc, src) in d.get("images", []):
        if src and not src.startswith("http"):
            # hall slide file names: resolve folder from raw (2023/11 or 2023/12)
            src = SLIDE_URL.get(src, f"(파일명만 확인: {src})")
        out.append({"image_id":iid,"document_id":d["id"],"image_type":typ,"image_description":desc,"source_url":src,
                    "storage_path":None,"analysis_status":"미분석 (OCR/Vision 미실시)" if typ not in ("promo_photo","qr_code") else ("제외 권장(홍보 사진)" if typ=="promo_photo" else "링크로 대체(동일 URL이 페이지에 텍스트로 존재)"),
                    "rag_use": typ not in ("promo_photo",)})
    d["images_json"] = out

SLIDE_URL = {}
for fn,folder in [("A홀-1.jpg","2023/11"),("hall-a.jpg","2023/11"),("부스이미지1-1.jpg","2023/11"),("부스이미지2.jpg","2023/11"),
                  ("B홀.jpg","2023/11"),("hall-b-scaled.jpg","2023/11"),("부스전경.jpg","2023/12"),("부스전경2.jpg","2023/12"),
                  ("theplatz-12-scaled.jpg","2023/12"),("입구.jpg","2023/11"),("theplatz-8-scaled.jpg","2023/12"),("로비.jpg","2023/11"),
                  ("KakaoTalk_20240104_194344004_01.jpg","2023/11"),("theplatz-14-scaled.jpg","2023/11"),("theplatz-4-scaled.jpg","2023/12"),
                  ("theplatz-5-scaled.jpg","2023/12"),("theplatz-17-scaled.jpg","2023/12"),("theplatz-15-scaled.jpg","2023/12"),
                  ("대각선-전경.jpg","2023/11"),("정면-전경.jpg","2023/11"),("공실-전경.jpg","2023/11"),("공실-전경2.jpg","2023/11"),
                  ("부스-전경.jpg","2023/11"),("부스-전경-2.jpg","2023/11")]:
    SLIDE_URL[fn] = U + folder + "/" + fn
# Hall C slides 부스전경2/부스전경 are in 2023/11 (differs from Hall B's 2023/12)
HALL_C_SLIDES = {"부스전경2.jpg": U+"2023/11/부스전경2.jpg", "부스전경.jpg": U+"2023/11/부스전경.jpg"}

docs = []
for h in HALLS[:2]: docs.append(hall_doc(h))
docs.append(hall_doc(PLATZ, True))
for h in HALLS[2:]: docs.append(hall_doc(h))
docs.append(facilities_doc())
for g in (LEASE, RENTAL, PARKING, AMENITIES): docs.append(guide_doc(g))

manifest_docs = []; all_chunks = []
for d in docs:
    if d["id"] == "coex-hall-c":
        SLIDE_URL_C = dict(SLIDE_URL); SLIDE_URL_C.update(HALL_C_SLIDES)
        saved = dict(SLIDE_URL); SLIDE_URL.clear(); SLIDE_URL.update(SLIDE_URL_C); fix_img(d); SLIDE_URL.clear(); SLIDE_URL.update(saved)
    else:
        fix_img(d)
    issues = d.get("issues", [])
    vstatus = "needs_review" if any(("확인 필요" in i) or ("의심" in i) or ("검증 필요" in i) for i in issues) else "source_verified"
    status = "수집 완료"  # 본문·표·링크·이미지 주소 전부 추출, 이미지 내용 분석은 미실시 (collection_scope_note 참조)
    scope_note = "본문·표·목록·링크·이미지/첨부 주소 추출 완료. 이미지·도면 내용(OCR/Vision) 분석 미실시. 첨부파일 미다운로드(사용자 기확보 기록 기준)."
    # chunks
    recs = []
    for n,c in enumerate(d["chunks"], 1):
        s,t,content,im = c[0],c[1],c[2],c[3]
        vs = c[4] if len(c)>4 else "source_verified"
        recs.append(chunk_rec(d, n, s, t, content, im, vs))
    with open(os.path.join(DOCS, d["id"]+".jsonl"), "w", encoding="utf-8") as f:
        for r in recs: f.write(json.dumps(r, ensure_ascii=False)+"\n")
    all_chunks += recs
    atts = [{"attachment_id":a[0],"label_on_page":a[1],"file_name":a[2],"source_url":a[3],"file_format":a[4],
             "download_status":"미다운로드 — 사용자 기확보(인수인계 기록 기준), 연결 정보만 기록","storage_path":None} for a in d.get("attachments",[])]
    meta = {"document_id":d["id"],"category":d["category"],"subcategory":d["subcategory"],"document_type":d["document_type"],
            "operator":OPERATOR,"facility":d.get("facility"),"page_title":d["title"],"source_url":d["url"],"source_type":SRC_TYPE,
            "collected_at":COLLECTED,"collection_method":METHOD,"version":VERSION,"collection_status":status,"collection_scope_note":scope_note,
            "validation_status":vstatus,"raw_data":raw_path(d["id"]),"related_documents":d.get("related",[])}
    js = {"metadata":meta, "structured_data":d.get("structured",{}), "images":d["images_json"], "attachments":atts,
          "links":[{"text":a,"url":b,"note":c} for a,b,c in d.get("links",[])],
          "validation_issues":[{"issue_id":f"{d['id']}-v{i+1:02d}","note":x,"type":"enriched (분석·검증 결과, 원문 아님)"} for i,x in enumerate(issues)],
          "chunks":{"file":f"{d['id']}.jsonl","count":len(recs),"chunk_ids":[r["chunk_id"] for r in recs]}}
    write(os.path.join(DOCS, d["id"]+".json"), json.dumps(js, ensure_ascii=False, indent=2))
    # markdown
    md = meta_block(d, status, vstatus)
    md += f"\n# {d['title'].split(' | ')[0]}\n\n"
    md += "## 1. 원문 페이지 정보\n\n| 항목 | 값 |\n| --- | --- |\n"
    md += f"| 원문 URL | {d['url']} |\n| 페이지 제목 | {d['title'].replace('|','｜')} |\n| 운영사 | {OPERATOR} |\n| 수집일 | {COLLECTED} |\n| 수집 방법 | {METHOD} |\n| 원천 데이터(Raw) | `{raw_path(d['id'])}` |\n| 수집 상태 | {status} — {scope_note} |\n\n"
    md += "## 2. 문서 개요\n\n" + (d.get("overview") if isinstance(d.get("overview"),str) else f"{d.get('facility')} 상세 페이지. 아래 3-1에 원문 개요를 그대로 수록.") + "\n\n"
    md += "## 3. 섹션별 상세 내용\n\n"
    for i,(t,body) in enumerate(d["md_sections"],1):
        md += f"### 3-{i}. {t}\n\n{body}\n\n"
    md += "## 4. 이미지 및 첨부파일\n\n### 4-1. 이미지·도면\n\n"
    if d["images_json"]:
        md += "| image_id | 유형 | 설명 | 원본 주소 | 분석 상태 |\n| --- | --- | --- | --- | --- |\n"
        md += "\n".join(f"| {x['image_id']} | {x['image_type']} | {x['image_description']} | {x['source_url']} | {x['analysis_status']} |" for x in d["images_json"]) + "\n\n"
    else: md += "원문에 지식성 이미지 없음 (UI 아이콘만 존재).\n\n"
    md += "### 4-2. 첨부파일\n\n"
    if atts:
        md += "| attachment_id | 페이지 라벨 | 파일명 | 형식 | 원본 주소 | 상태 |\n| --- | --- | --- | --- | --- | --- |\n"
        md += "\n".join(f"| {a['attachment_id']} | {a['label_on_page']} | {a['file_name']} | {a['file_format']} | {a['source_url']} | {a['download_status']} |" for a in atts) + "\n\n"
    else: md += "원문에 다운로드 첨부파일 없음.\n\n"
    if d.get("links"):
        md += "### 4-3. 페이지 내 링크\n\n| 링크 텍스트 | URL | 비고 |\n| --- | --- | --- |\n" + "\n".join(f"| {a} | {b} | {c} |" for a,b,c in d["links"]) + "\n\n"
    md += "## 5. 주의사항 및 원문 오류 (Enriched — 분석·검증 결과이며 원문 아님)\n\n" + ("\n".join(f"- ⚠ {x}" for x in issues) if issues else "- 특이사항 없음") + "\n\n"
    md += "## 6. 관련 문서\n\n" + "\n".join(f"- `{r}`" for r in d.get("related",[])) + "\n\n"
    md += f"## 7. RAG 청킹 참조\n\n파일: `{d['id']}.jsonl` ({len(recs)}개 청크)\n\n| chunk_id | 섹션 | validation_status |\n| --- | --- | --- |\n"
    md += "\n".join(f"| {r['chunk_id']} | {r['section_title']} | {r['validation_status']} |" for r in recs) + "\n"
    write(os.path.join(DOCS, d["id"]+".md"), md)
    manifest_docs.append({**meta, "files":{"md":f"documents/{d['id']}.md","jsonl":f"documents/{d['id']}.jsonl","json":f"documents/{d['id']}.json","raw":raw_path(d['id'])},
                          "chunk_count":len(recs),"image_count":len(d["images_json"]),"attachment_count":len(atts),"issue_count":len(issues)})

with open(os.path.join(OUT, "all_chunks.jsonl"), "w", encoding="utf-8") as f:
    for r in all_chunks: f.write(json.dumps(r, ensure_ascii=False)+"\n")

discovered = [
 ("https://business.coex.co.kr/exhibition-hall/rental-cost/","임대 비용 (Hall A~D 상세의 '임대료 알아보기' #hall-a~d)","coex-hall-a/b/c/d"),
 ("https://business.coex.co.kr/exhibition-hall/rental-cost/rent/","임대비용(임대비 & 관리비)","coex-lease-procedure"),
 ("https://business.coex.co.kr/exhibition-hall/coex-lease-info/notice/","임대관련자료(도면, 기술지원신청서 등) / 공지사항","coex-lease-procedure"),
 ("https://business.coex.co.kr/exhibition-hall/facilities-information-floor/","시설안내 도면보기","coex-facilities-information"),
 ("https://business.coex.co.kr/meeting-room/lease-procedure/","회의실 임대절차 및 상담 (THE PLATZ 임대문의 경로)","coex-facilities-information"),
 ("https://www.coexstore.co.kr/exh-rnt/exh-rnt-info?exhRntId=23","대관신청 사이트(코엑스스토어)","coex-lease-procedure"),
 ("https://business.coex.co.kr/guide/conference-room-parking-information/","회의실 주차안내 (사이트 메뉴)","coex-amenities(메뉴)"),
 ("https://business.coex.co.kr/exhibition-hall/coex-lease-info/guide/","임대관련자료 > 안내자료 (사이트 메뉴)","사이트 메뉴"),
 ("https://business.coex.co.kr/exhibition-hall/coex-lease-info/form/","임대관련자료 > 신청서 및 신고서 (사이트 메뉴)","사이트 메뉴"),
 ("https://business.coex.co.kr/online-work-report/","온라인 작업신고 (사이트 메뉴)","사이트 메뉴"),
]
manifest = {"dataset":"AX Assistant AI — COEX 업무지식 데이터셋 (1차: 전시장 시설·임대·현장이용 10개 페이지)",
            "operator":OPERATOR,"version":VERSION,"generated_at":"2026-11-02","collection_method":METHOD,
            "taxonomy":{"A. 전시홀 시설·규격":["전시홀 목록","전시홀 상세"],"B. 임대·대관 절차":["임대 절차","대관 문의"],"C. 현장 이용 안내":["주차 운영 정책","편의시설 안내"]},
            "files":{"all_chunks":"all_chunks.jsonl","report":"collection_report.md","raw_dir":"raw/","documents_dir":"documents/"},
            "totals":{"documents":len(manifest_docs),"chunks":len(all_chunks),"images":sum(m["image_count"] for m in manifest_docs),
                      "attachments":sum(m["attachment_count"] for m in manifest_docs),"issues":sum(m["issue_count"] for m in manifest_docs)},
            "documents":manifest_docs,
            "discovered_out_of_scope":[{"url":u,"title":t,"found_in":w,"collection_status":"미수집 (최초 수집 범위 밖)"} for u,t,w in discovered],
            "prior_work":{"source":"expoready_handoff.zip > research_notes/COEX_데이터수집/샘플_HallA.md","reuse":"document_id(coex-hall-a), 분류 체계(A/B/C), 원문 오류 표시 방식 재사용. 이번 재수집 값과 샘플 값 대조 결과 일치."}}
write(os.path.join(OUT, "master_manifest.json"), json.dumps(manifest, ensure_ascii=False, indent=2))
print(json.dumps(manifest["totals"], ensure_ascii=False))
