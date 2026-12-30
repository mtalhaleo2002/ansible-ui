"""Ansible UI: hosts, live status, playbooks aur jobs."""
import logging
import os
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.security import HTTPBasic
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import jobs, playbooks, tfstate

log = logging.getLogger("uvicorn.error")
STATIC = Path(__file__).parent / "static"
basic = HTTPBasic(realm="Ansible UI", auto_error=False)


def password() -> str:
    return os.environ.get("UI_PASSWORD", "")


async def login(request: Request):
    """UI_PASSWORD set ho to har page aur API par password lagta hai (user: admin)."""
    if not password():
        return
    given = await basic(request)
    ok = given and secrets.compare_digest(given.password.encode(), password().encode())
    if not (ok and secrets.compare_digest(given.username.encode(), b"admin")):
        raise HTTPException(401, "Sign in", {"WWW-Authenticate": 'Basic realm="Ansible UI"'})


@asynccontextmanager
async def lifespan(_):
    jobs.mark_interrupted()
    yield


app = FastAPI(title="Ansible UI", dependencies=[Depends(login)], lifespan=lifespan,
              docs_url=None, redoc_url=None, openapi_url=None)


def state_hosts(cfg: dict) -> list[dict]:
    try:
        return tfstate.parse_hosts(tfstate.load_state(cfg))
    except Exception:
        log.exception("tfstate read failed")
        raise HTTPException(502, "Could not read the tfstate file. Check the server log.")


@app.get("/api/hosts")
def hosts():
    cfg = tfstate.settings()
    items = state_hosts(cfg)
    warning = None
    try:
        live = tfstate.live_details(cfg, [h["id"] for h in items])
        for h in items:
            info = live.get(h["id"])
            if info is None:
                h["status"] = "not found"
            else:
                h.update(info)
    except Exception:
        log.exception("EC2 status failed")
        warning = "Live status is unavailable. Hosts are from tfstate only."
        for h in items:
            h["status"] = "unknown"

    return {
        "mode": cfg["mode"],
        "can_run": cfg["mode"] == "s3" and bool(password()),
        "warning": warning,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "summary": {
            "total": len(items),
            "running": sum(h["status"] == "running" for h in items),
            "stopped": sum(h["status"] == "stopped" for h in items),
        },
        "hosts": items,
    }


@app.get("/api/playbooks")
def get_playbooks():
    items = state_hosts(tfstate.settings())
    return {"playbooks": [{**p, "targets": tfstate.targets(p["hosts"], items)}
                          for p in playbooks.list_playbooks()]}


@app.get("/api/jobs")
def get_jobs():
    return {"jobs": jobs.list_jobs()}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    job = jobs.get_job(job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    return job


class RunRequest(BaseModel):
    playbook: str
    hosts: list[str] = Field(min_length=1, max_length=200)


@app.post("/api/jobs", status_code=201)
def run_job(req: RunRequest, x_ansible_ui: str | None = Header(None)):
    # Doosri website aap ke browser se yeh header nahi bhej sakti (CSRF se bachao)
    if x_ansible_ui != "1":
        raise HTTPException(403, "Missing request header")
    cfg = tfstate.settings()
    if cfg["mode"] != "s3":
        raise HTTPException(403, "Playbooks cannot run on sample data")
    if not password():
        raise HTTPException(403, "Set UI_PASSWORD on the server to run playbooks")

    book = next((p for p in playbooks.list_playbooks()
                 if p["file"] == req.playbook and not p["error"]), None)
    if book is None:
        raise HTTPException(404, "Playbook not found")
    names = sorted(set(req.hosts))
    allowed = tfstate.targets(book["hosts"], state_hosts(cfg))
    if not set(names) <= set(allowed):
        raise HTTPException(400, "This playbook does not run on one of the chosen hosts")
    try:
        return jobs.start(book, names)
    except jobs.Busy:
        raise HTTPException(409, "Another job is running. Try again when it finishes.")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
