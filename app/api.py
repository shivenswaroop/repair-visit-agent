from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.config import ROOT
from app.db.mongo import MongoStore
from app.db.postgres import PostgresStore
from app.runner import reset_system, run_test_cases, run_visit

WEB = ROOT / "web"
app = FastAPI(title="HomeFix Care Visit Agent", version="1.0.0")
app.mount("/static", StaticFiles(directory=WEB), name="static")


class SimulateRequest(BaseModel):
    visit_id: str
    turns: list[dict[str, str]] = Field(default_factory=list)


@app.on_event("startup")
def startup() -> None:
    pg = PostgresStore()
    if not pg.fetch_one("SELECT id FROM technicians LIMIT 1"):
        reset_system()


@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB / "index.html")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/reset")
def reset() -> dict[str, str]:
    reset_system()
    return {"status": "reset"}


@app.get("/api/dashboard")
def dashboard() -> dict:
    pg = PostgresStore()
    mongo = MongoStore()
    data = pg.dashboard()
    data["human_cases"] = mongo.human_cases()
    data["sample_mongo_document"] = mongo.sample_document()
    return data


@app.post("/api/simulate")
def simulate(body: SimulateRequest) -> dict:
    if not PostgresStore().get_visit(body.visit_id):
        raise HTTPException(status_code=404, detail="Unknown visit")
    return run_visit(body.visit_id, body.turns)


@app.post("/api/run-tests")
def run_tests() -> dict:
    return run_test_cases()


@app.get("/api/schedule")
def schedule() -> dict:
    return {"rows": PostgresStore().tomorrow_schedule()}


@app.get("/api/human-cases")
def human_cases() -> dict:
    return {"rows": MongoStore().human_cases()}


@app.get("/docs-flow")
def flow_page() -> FileResponse:
    return FileResponse(ROOT / "docs" / "flow.html")


@app.get("/docs-integration")
def integration_page() -> FileResponse:
    return FileResponse(ROOT / "docs" / "integration.html")
