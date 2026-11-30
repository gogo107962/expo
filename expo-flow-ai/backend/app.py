"""EXPO FLOW AI — FastAPI 서버 (팀 PC 실행용).

실행:
    pip install -r requirements.txt
    python -m backend.pipeline.build_db          # expo.db 가 없으면 먼저
    uvicorn backend.app:app --reload --port 8000
    → http://127.0.0.1:8000  (API 문서: /docs)

LLM 답변을 쓰려면 ANTHROPIC_API_KEY 환경변수를 설정한다(backend/core/llm.py, docs/DEPLOY.md).
키가 없으면 근거 문장을 그대로 보여주는 추출형 답변으로 동작한다.

오류 응답은 모두 {"error": 메시지, "detail": 부가정보} JSON + HTTP 상태코드(400 입력 오류, 404 없음, 500 서버 오류).
로직·검증은 core/service.py 에 있고 이 파일은 경로 ↔ 메서드 연결만 한다.
"""
import logging
import os
import time
from typing import Optional

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .core.errors import ApiError
from .core.service import ROOT, Service

log = logging.getLogger("expoflow")
logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s %(message)s")

app = FastAPI(title="ED:ITION", version="0.9",
              description="전시 참가기업을 위한 공식 규정 기반 업무지원·사전점검 Assistant API. 모든 답변은 출처를 붙이고, 근거가 없으면 보류한다.")
app.add_middleware(CORSMiddleware, allow_origins=os.environ.get("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173").split(","),
                   allow_methods=["*"], allow_headers=["*"])
svc = Service()
FRONT = os.path.join(ROOT, "frontend")


@app.middleware("http")
async def admin_guard(request: Request, call_next):
    """ADMIN_PASSWORD 가 있으면 관리자 화면·관리 API는 HTTP Basic 인증(비밀번호만 확인). devserver와 같은 규칙을 쓴다."""
    from .devserver import admin_disabled, admin_ok, is_admin_path
    if is_admin_path(request.method, request.url.path) and not admin_ok(request.headers.get("authorization")):
        if admin_disabled():
            return JSONResponse({"error": "이 배포본에서는 관리자 기능이 꺼져 있습니다. 켜려면 환경변수 ADMIN_PASSWORD 를 설정하세요.", "detail": None}, status_code=403)
        return JSONResponse({"error": "관리자 비밀번호가 필요합니다.", "detail": None}, status_code=401,
                            headers={"WWW-Authenticate": 'Basic realm="ED:ITION admin", charset="UTF-8"'})
    return await call_next(request)


# ---------- 오류 → JSON ----------
@app.exception_handler(ApiError)
async def _api_error(_: Request, e: ApiError):
    return JSONResponse(status_code=e.status, content=e.body())


@app.exception_handler(Exception)
async def _unexpected(req: Request, e: Exception):
    log.exception("unhandled error on %s %s", req.method, req.url.path)
    return JSONResponse(status_code=500, content={"error": "서버 오류가 발생했습니다. 로그를 확인하세요.", "detail": type(e).__name__})


@app.middleware("http")
async def _access_log(req: Request, call_next):
    t0 = time.time()
    resp = await call_next(req)
    if req.url.path.startswith("/api/"):
        log.info("%s %s → %s (%.0f ms)", req.method, req.url.path, resp.status_code, (time.time() - t0) * 1000)
    return resp


# ---------- 요청 본문 ----------
class AskIn(BaseModel):
    question: str = Field(..., description="자연어 질문(500자 이하)")
    event_id: str
    include_archive: bool = Field(False, description="지난 회차·검색 제외 문서까지 포함")
    session: str | None = Field(None, description="화면이 만든 세션 식별자(실험 참가자 구분용, 개인정보 아님)")
    conditions: dict | None = Field(None, description="참가 조건({조건키: 값}). 주면 부스 유형을 검색에 반영하고 관련 항목의 판정을 함께 돌려준다")
    today: str | None = Field(None, description="기준일(YYYY-MM-DD). 마감 답에 '이미 지난 날짜' 표시를 붙일 때 쓴다. 없으면 서버의 오늘")
    role: str | None = Field(None, description="화면 역할(exhibitor·organizer·operator). operator면 코엑스 공통 문서를 앞세워 찾는다")
    prev: str | None = Field(None, description="같은 대화의 바로 앞 질문. 주면 '그럼 독립부스는요?' 같은 이어 묻는 질문을 앞 질문과 합쳐 이해하고, 합친 문장을 응답의 interpreted로 돌려준다")


class PrecheckIn(BaseModel):
    event_id: str = "sourcing2026"
    type: str = Field(..., description="서류 종류 id (/api/precheck/types 참고)")
    filename: str = ""
    content_b64: str | None = Field(None, description="파일 내용(base64). PDF·DOCX·TXT, 5MB까지")
    text: str | None = Field(None, description="파일 대신 글을 바로 줄 때")


class TodoIn(BaseModel):
    session: str = Field(..., description="화면이 만든 세션 식별자")
    event_id: str
    item_id: str
    done: bool
    note: str | None = None


class ProfileIn(BaseModel):
    session: str
    event_id: str
    conditions: dict = Field(default_factory=dict)


class FeedbackIn(BaseModel):
    feedback: str = Field(..., description="ok / wrong / partial")
    note: str | None = None


class MyTaskIn(BaseModel):
    session: str = Field(..., description="화면이 만든 세션 식별자")
    event_id: str
    date: str = Field(..., description="YYYY-MM-DD")
    title: str = Field(..., description="80자 이하")


class JudgeIn(BaseModel):
    event_id: str
    conditions: dict | None = Field(None, description="{조건키: 값}. 값 형식은 GET /api/conditions 참고. 모르는 값은 null")
    plan_text: str | None = Field(None, description="자연어 계획 문장. 키워드로 조건을 뽑아 conditions에 없는 키만 채운다")
    today: str | None = Field(None, description="YYYY-MM-DD. 비우면 서버 날짜")


class ChecklistIn(BaseModel):
    event_id: str
    profile: dict = Field(default_factory=dict, description="judge의 conditions와 같은 형식")
    today: str | None = None


class NoticeIn(BaseModel):
    event_id: str
    title: str
    body: str
    author: str = "사무국"


class ApproveIn(BaseModel):
    answer: str
    answered_by: str = "사무국"


# ---------- 공통·지식 ----------
@app.get("/api/health", tags=["공통"])
def health():
    return svc.health()


@app.get("/api/events", tags=["공통"])
def events():
    return svc.events()


@app.get("/api/event_info", tags=["공통"])
def event_info(event_id: str):
    return svc.event_info(event_id)


@app.get("/api/documents", tags=["지식"])
def documents(event_id: str | None = None, q: str | None = None, category: str | None = None, include_hidden: bool = False):
    return svc.documents(event_id, q, category, include_hidden)


@app.get("/api/documents/{doc_id}/file", tags=["지식"])
def document_file(doc_id: str):
    """원문 파일(data/originals, scripts/link_originals.py 로 연결). PDF·이미지는 inline → URL 뒤 #page=N 으로 쪽 이동."""
    o = svc.original(doc_id)
    from urllib.parse import quote
    return FileResponse(o["path"], media_type=o["mime"],
                        headers={"Content-Disposition": ("inline" if o["inline"] else "attachment") + "; filename*=UTF-8''" + quote(o["name"])})


@app.get("/api/documents/{doc_id}", tags=["지식"])
def document(doc_id: str):
    return svc.document(doc_id)


@app.get("/api/library", tags=["지식"])
def library(event_id: str):
    return svc.library_summary(event_id)


@app.get("/api/chunk", tags=["지식"])
def chunk(chunk_id: str):
    return svc.chunk(chunk_id)


@app.get("/api/page", tags=["지식"])
def page(doc_id: str, page: int):
    return svc.page(doc_id, page)


@app.get("/api/conflicts", tags=["지식"])
def conflicts(event_id: str):
    return svc.conflicts(event_id)


@app.get("/api/forms", tags=["지식"])
def forms(event_id: str | None = None, item_id: str | None = None):
    return svc.forms(event_id, item_id)


@app.get("/api/stats", tags=["공통"])
def stats():
    return svc.stats()


@app.get("/api/eval/answers", tags=["공통"])
def eval_answers(run: bool = False, force: bool = False):
    """답 정확도 평가를 이 서버에서 직접 돌린다(배포본 수치용). run=true로 시작, 같은 주소를 다시 부르면 결과."""
    return svc.answer_eval(run=run, force=force)


@app.get("/api/eval", tags=["공통"])
def eval_summary():
    return svc.eval_summary()


@app.get("/api/partners", tags=["지식"])
def partners(q: Optional[str] = None, category: Optional[str] = None):
    """협력업체 리스트(2026년 코엑스 전시장 등록업체, 15개 업종). q: 회사명·전화 등에 든 글자, category: 업종"""
    return svc.partners(q, category)


@app.get("/api/facts", tags=["지식"])
def facts(event_id: Optional[str] = None, q: Optional[str] = None, kind: Optional[str] = None, origin: Optional[str] = None, limit: int = 300):
    """사실값 목록(단가·마감·규격). origin: rules / team_v13 / structured / rental_table"""
    return svc.facts(event_id, q, kind, origin, limit)


# ---------- 참가기업 ----------
@app.post("/api/ask", tags=["참가기업"])
def ask(body: AskIn):
    return svc.ask(body.question, body.event_id, include_archive=body.include_archive, session=body.session, conditions=body.conditions, today=body.today, prev=body.prev, role=body.role)


@app.post("/api/ask_log/{log_id}/feedback", tags=["참가기업"])
def ask_feedback(log_id: int, body: FeedbackIn):
    return svc.feedback(log_id, body.feedback, body.note)


@app.get("/api/ask_log", tags=["사무국"])
def ask_log(event_id: str | None = None, limit: int = 200):
    return svc.ask_log(event_id, limit)


@app.get("/api/items", tags=["참가기업"])
def items(event_id: str):
    return svc.items(event_id)


@app.get("/api/conditions", tags=["참가기업"])
def conditions(event_id: str):
    return svc.conditions(event_id)


@app.post("/api/judge", tags=["참가기업"])
def judge(body: JudgeIn):
    return svc.judge(body.event_id, body.conditions, body.plan_text, body.today)


@app.get("/api/profile", tags=["참가기업"])
def profile(session: str, event_id: str):
    return svc.profile(session, event_id)


@app.put("/api/profile", tags=["참가기업"])
def set_profile(body: ProfileIn):
    return svc.set_profile(body.session, body.event_id, body.conditions)


@app.get("/api/my_tasks", tags=["참가기업"])
def my_tasks(session: str, event_id: str):
    """사용자가 달력에 직접 넣은 일(세션별). 공식 마감·제출 상태와 별개."""
    return svc.my_tasks(session, event_id)


@app.post("/api/my_tasks", tags=["참가기업"])
def add_my_task(body: MyTaskIn):
    return svc.add_my_task(body.session, body.event_id, body.date, body.title)


@app.delete("/api/my_tasks/{task_id}", tags=["참가기업"])
def delete_my_task(task_id: int, session: str, event_id: str):
    return svc.delete_my_task(session, event_id, task_id)


@app.get("/api/todo", tags=["참가기업"])
def todos(session: str, event_id: str):
    return svc.todos(session, event_id)


@app.put("/api/todo", tags=["참가기업"])
def set_todo(body: TodoIn):
    return svc.set_todo(body.session, body.event_id, body.item_id, body.done, body.note)


@app.post("/api/checklist", tags=["참가기업"])
def checklist(body: ChecklistIn):
    return svc.checklist(body.event_id, body.profile, body.today)


# ---------- 사무국 ----------
@app.get("/api/questions", tags=["사무국"])
def questions(status: str | None = None):
    return svc.questions(status)


@app.get("/api/questions/{qid}/draft", tags=["사무국"])
def draft(qid: int):
    return svc.draft_answer(qid)


@app.post("/api/questions/{qid}/approve", tags=["사무국"])
def approve(qid: int, body: ApproveIn):
    return svc.approve(qid, body.answer, body.answered_by)


@app.get("/api/notices", tags=["사무국"])
def notices(event_id: str | None = None):
    return svc.notices(event_id)


@app.post("/api/notices", tags=["사무국"])
def add_notice(body: NoticeIn):
    return svc.add_notice(body.event_id, body.title, body.body, body.author)


@app.get("/api/schedule", tags=["행사"])
def schedule(event_id: str = "sourcing2026"):
    """공식 일정(매뉴얼에 적힌 날짜·시간과 인용문). 문서마다 다른 값은 함께 돌려준다."""
    return svc.schedule(event_id)


@app.get("/api/precheck/types", tags=["제출 전 점검"])
def precheck_types(event_id: str = "sourcing2026"):
    """제출 전 점검을 할 수 있는 서류 종류와 점검 기준(공식 문서 근거 / 임의 기준 구분)."""
    return svc.precheck_types(event_id)


class PrecheckShareIn(BaseModel):
    log_id: int
    company: str | None = None
    booth: str | None = None


@app.get("/api/precheck/stats", tags=["제출 전 점검"])
def precheck_stats(event_id: str = "sourcing2026"):
    """주최사용: 제출 전 점검 횟수, 자주 걸린 기준(익명 집계), 참가사가 공유한 결과."""
    return svc.precheck_stats(event_id)


@app.post("/api/precheck/share", tags=["제출 전 점검"])
def precheck_share(body: PrecheckShareIn):
    """참가사가 점검 결과를 주최사에 공유한다(파일이 아니라 결과만)."""
    return svc.precheck_share(body.log_id, body.company, body.booth)


class MailDraftIn(BaseModel):
    event_id: str = "sourcing2026"
    kind: str = Field(..., description="buyer · prospect · partner")
    instruction: str = Field("", description="요청(예: 더 짧게, 상담 예약을 부르게, 영어로)")
    subject: str
    body: str
    sender: str = ""
    cats: list[str] = Field(default_factory=list, description="받는 곳들의 분야(이름·이메일은 보내지 않는다)")


@app.post("/api/mail/draft", tags=["메일"])
def mail_draft(body: MailDraftIn):
    """메일 초안을 LLM이 요청에 맞게 다시 쓴다. 근거에 없는 숫자·링크·자리 표시가 나오면 초안을 버린다."""
    return svc.mail_draft(body.event_id, body.kind, body.instruction, body.subject, body.body, body.sender, body.cats)


class PrecheckAiIn(BaseModel):
    log_id: int = Field(..., description="/api/precheck 결과의 log_id")


@app.post("/api/precheck/ai", tags=["제출 전 점검"])
def precheck_ai(body: PrecheckAiIn):
    """규칙 점검 결과를 LLM이 읽고 종합 의견·수정 방법·예시 값·다시 볼 칸·문의 초안을 쓴다. 판정은 바꾸지 않는다."""
    return svc.precheck_ai(body.log_id)


@app.post("/api/precheck", tags=["제출 전 점검"])
def precheck(body: PrecheckIn):
    """올린 서류(데모 양식)를 읽어 기준별로 확인한다. 공식 접수·승인이 아니다."""
    return svc.precheck(body.event_id, body.type, body.filename, body.content_b64, body.text)


@app.post("/api/documents/upload", tags=["사무국"])
async def upload(file: UploadFile = File(...), title: str = Form(...), event_id: str = Form(...),
                 event: str = Form(""), doc_type: str = Form("참가업체 매뉴얼"), source_url: str = Form("")):
    return svc.upload_pdf(file.filename, await file.read(), title, event_id, event or event_id, doc_type, source_url or None)


@app.get("/api/documents/uploads", tags=["사무국"])
def uploads():
    return svc.uploads()


@app.delete("/api/documents/uploads/{doc_id}", tags=["사무국"])
def remove_upload(doc_id: str):
    return svc.remove_upload(doc_id)


# ---------- 프런트 ----------
@app.get("/", include_in_schema=False)
def index():
    """첫 화면은 ED:ITION(옛 EXPO DESK) 전체 데모 v3(2026-11-16~). 서버 연결판은 /lite/, 초기 프로토타입(v0.x)은 /legacy/."""
    return RedirectResponse("/desk/")


@app.get("/legacy", include_in_schema=False)
@app.get("/legacy/", include_in_schema=False)
def legacy():
    return FileResponse(os.path.join(FRONT, "legacy", "index.html"))


@app.get("/admin", include_in_schema=False)
@app.get("/admin/", include_in_schema=False)
def admin():
    return FileResponse(os.path.join(FRONT, "admin", "index.html"))


@app.get("/desk", include_in_schema=False)
@app.get("/desk/", include_in_schema=False)
def desk():
    return FileResponse(os.path.join(FRONT, "desk", "index.html"))


@app.get("/lite", include_in_schema=False)
@app.get("/lite/", include_in_schema=False)
def lite():
    """서버 연결판(Lite v2 기반, 2026-11-16 전까지 /desk/)."""
    return FileResponse(os.path.join(FRONT, "lite", "index.html"))


app.mount("/", StaticFiles(directory=FRONT), name="front")
