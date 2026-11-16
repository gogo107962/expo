"""서버 없이 공유할 수 있는 정적 데모(dist-demo/)를 만든다 — EXPO DESK + 브라우저 안 Pyodide 백엔드.

    python scripts/build_static_demo.py            # → dist-demo/ (index.html, app.js, api.js, inproc.js, bundle.zip, img/, data/)

bundle.zip 에는 backend/*.py, data/db/expo.db, data/rules/*.json, data/glossary/*.json, data/config/*.json, data/uploaded/*.json(있으면)만 들어간다(원본 PDF·정제본은 제외).
dist-demo/ 는 빌드 산출물이라 저장소에 넣지 않는다(.gitignore). 공유는 Artifact·GitHub Pages·아무 정적 호스팅이면 된다.
"""
import os
import shutil
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "dist-demo")
DESK = os.path.join(ROOT, "frontend", "lite")   # 서버 연결판(2026-11-16 desk → lite 로 옮김)


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    for name in ("app.js", "app.css", "api.js", "inproc.js"):
        shutil.copy(os.path.join(DESK, name), OUT)
    shutil.copytree(os.path.join(DESK, "data"), os.path.join(OUT, "data"))
    shutil.copytree(os.path.join(DESK, "img"), os.path.join(OUT, "img"))
    html = open(os.path.join(DESK, "index.html"), encoding="utf-8").read()
    html = html.replace('<script src="api.js"></script>',
                        '<script>window.EXPO_INPROC = { bundle: "bundle.zip" };</script>\n<script src="bundle.js"></script>\n<script src="inproc.js"></script>\n<script src="api.js"></script>')
    html = html.replace("<b>EXPO DESK Lite v2</b> · 필수 기능만 동작", "<b>EXPO DESK · 정적 데모</b> · 백엔드가 브라우저 안에서 동작(Pyodide) · 기록은 새로고침하면 사라짐").replace("<b>EXPO DESK Lite</b> · 필수 기능만 동작", "<b>EXPO DESK · 정적 데모</b> · 백엔드가 브라우저 안에서 동작(Pyodide) · 기록은 새로고침하면 사라짐")
    with open(os.path.join(OUT, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)
    n = 0
    with zipfile.ZipFile(os.path.join(OUT, "bundle.zip"), "w", zipfile.ZIP_DEFLATED) as z:
        for d, _, files in os.walk(os.path.join(ROOT, "backend")):
            if "__pycache__" in d:
                continue
            for fn in files:
                if fn.endswith(".py"):
                    z.write(os.path.join(d, fn), os.path.relpath(os.path.join(d, fn), ROOT)); n += 1
        z.write(os.path.join(ROOT, "data", "db", "expo.db"), "data/db/expo.db"); n += 1
        for fn in os.listdir(os.path.join(ROOT, "data", "rules")):
            if fn.endswith(".json"):
                z.write(os.path.join(ROOT, "data", "rules", fn), "data/rules/" + fn); n += 1
        gl = os.path.join(ROOT, "data", "glossary")      # 구어 사전: 없으면 정적 데모에서 구어체 질문 처리가 빠진다(11/11 밤까지 빠져 있었다)
        if os.path.isdir(gl):
            for fn in os.listdir(gl):
                if fn.endswith(".json"):
                    z.write(os.path.join(gl, fn), "data/glossary/" + fn); n += 1
        cf = os.path.join(ROOT, "data", "config")        # 다루지 않는 주제·문서에 없는 주제 목록(실행 중에 읽는다): 없으면 정적 데모만 답이 달라진다(11/12까지 빠져 있었다)
        if os.path.isdir(cf):
            for fn in os.listdir(cf):
                if fn.endswith(".json"):
                    z.write(os.path.join(cf, fn), "data/config/" + fn); n += 1
        up = os.path.join(ROOT, "data", "uploaded")
        if os.path.isdir(up):
            for fn in os.listdir(up):
                if fn.endswith(".json"):
                    z.write(os.path.join(up, fn), "data/uploaded/" + fn); n += 1
    size = os.path.getsize(os.path.join(OUT, "bundle.zip")) / 1e6
    import base64
    with open(os.path.join(OUT, "bundle.zip"), "rb") as f, open(os.path.join(OUT, "bundle.js"), "w") as g:
        g.write('window.EXPO_BUNDLE_B64="' + base64.b64encode(f.read()).decode() + '";\n')   # zip을 못 올리는 호스팅용(base64, 약 1.33배)
    print(f"{OUT}: bundle.zip {size:.1f}MB ({n} files) + bundle.js(base64)")


if __name__ == "__main__":
    main()
