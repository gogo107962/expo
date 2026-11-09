"""EXPO FLOW AI — FastAPI 서버 (팀 PC 실행용).

실행:
    pip install -r requirements.txt
    uvicorn backend.app:app --reload --port 8000
    → http://127.0.0.1:8000

LLM 답변을 쓰려면 ANTHROPIC_API_KEY 또는 OPENAI_API_KEY 환경변수를 설정한다.
키가 없으면 근거 문장을 그대로 보여주는 추출형 답변으로 동작한다.
"""
import os

from fastapi import FastAPI, File, Form, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .core.service import ROOT, Service

app = FastAPI(title="EXPO FLOW AI", version="0.2-db")
svc = Service()
FRONT = os.path.join(ROOT, "frontend")


class AskIn(BaseModel):
    question: str
    event_id: str
    include_archive: bool = False


class JudgeIn(BaseModel):
    event_id: str
    conditions: dict | None = None
    plan_text: str | None = None
    today: str | None = None


class ChecklistIn(BaseModel):
    event_id: str
    profile: dict
    today: str | None = None


class NoticeIn(BaseModel):
    event_id: str
    title: str
    body: str
    author: str = "사무국"


class ApproveIn(BaseModel):
    answer: str
    answered_by: str = "사무국"


@app.get("/api/events")
def events():
    return svc.events()


@app.get("/api/documents")
def documents(event_id: str | None = None):
    return svc.documents(event_id)


@app.get("/api/chunk")
def chunk(chunk_id: str):
    return svc.chunk(chunk_id)


@app.get("/api/forms")
def forms(event_id: str | None = None, item_id: str | None = None):
    return svc.forms(event_id, item_id)


@app.post("/api/judge")
def judge(body: JudgeIn):
    return svc.judge(body.event_id, body.conditions, body.plan_text, body.today)


@app.get("/api/stats")
def stats():
    return svc.stats()


@app.get("/api/conflicts")
def conflicts(event_id: str):
    return svc.conflicts(event_id)


@app.get("/api/page")
def page(doc_id: str, page: int):
    return svc.page(doc_id, page)


@app.post("/api/ask")
def ask(body: AskIn):
    return svc.ask(body.question, body.event_id, include_archive=body.include_archive)


@app.post("/api/checklist")
def checklist(body: ChecklistIn):
    return svc.checklist(body.event_id, body.profile, body.today)


@app.get("/api/questions")
def questions(status: str | None = None):
    return svc.questions(status)


@app.get("/api/questions/{qid}/draft")
def draft(qid: int):
    return svc.draft_answer(qid)


@app.post("/api/questions/{qid}/approve")
def approve(qid: int, body: ApproveIn):
    return svc.approve(qid, body.answer, body.answered_by)


@app.get("/api/event_info")
def event_info(event_id: str):
    return svc.event_info(event_id)


@app.get("/api/notices")
def notices(event_id: str | None = None):
    return svc.notices(event_id)


@app.post("/api/notices")
def add_notice(body: NoticeIn):
    return svc.add_notice(body.event_id, body.title, body.body, body.author)


@app.post("/api/documents/upload")
async def upload(file: UploadFile = File(...), title: str = Form(...), event_id: str = Form(...),
                 event: str = Form(""), doc_type: str = Form("참가업체 매뉴얼")):
    return svc.upload_pdf(file.filename, await file.read(), title, event_id, event or event_id, doc_type)


@app.get("/")
def index():
    return FileResponse(os.path.join(FRONT, "index.html"))


app.mount("/", StaticFiles(directory=FRONT), name="front")
