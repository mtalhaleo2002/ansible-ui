"""Playbook ko chune hue servers par chalana, log aur history rakhna.
Aik waqt mein aik job: control server chhota hai (1 GB RAM)."""
import json
import os
import re
import secrets
import subprocess
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TIMEOUT = 30 * 60
LOG_LIMIT = 200_000
_lock = threading.Lock()
RECAP = re.compile(
    r"^(\S+)\s+: ok=(\d+)\s+changed=(\d+)\s+unreachable=(\d+)\s+failed=(\d+)", re.M)


class Busy(Exception):
    pass


def folder() -> Path:
    d = Path(os.environ.get("JOBS_DIR") or ROOT / "data" / "jobs")
    d.mkdir(parents=True, exist_ok=True)
    return d


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def save(job: dict) -> None:
    tmp = folder() / f"{job['id']}.tmp"
    tmp.write_text(json.dumps(job))
    tmp.replace(folder() / f"{job['id']}.json")


def list_jobs(limit: int = 50) -> list[dict]:
    # id waqt se shuru hoti hai, is liye naam ki tarteeb hi waqt ki tarteeb hai
    files = sorted(folder().glob("*.json"), reverse=True)[:limit]
    return [json.loads(f.read_text()) for f in files]


def get_job(job_id: str) -> dict | None:
    if not re.fullmatch(r"\d{14}-[0-9a-f]{6}", job_id):
        return None
    path = folder() / f"{job_id}.json"
    if not path.exists():
        return None
    log = folder() / f"{job_id}.log"
    text = log.read_text(errors="replace")[-LOG_LIMIT:] if log.exists() else ""
    return {**json.loads(path.read_text()), "log": text}


def mark_interrupted() -> None:
    """Service band ho kar dobara chali: adhoori jobs ko running na dikhayein."""
    for f in folder().glob("*.json"):
        job = json.loads(f.read_text())
        if job["status"] == "running":
            save({**job, "status": "interrupted", "finished_at": now()})


def results(log: str) -> dict:
    return {h: {"ok": int(ok), "changed": int(ch), "unreachable": int(un), "failed": int(fa)}
            for h, ok, ch, un, fa in RECAP.findall(log)}


def start(playbook: dict, hosts: list[str]) -> dict:
    if not _lock.acquire(blocking=False):
        raise Busy
    try:
        job = {
            "id": f"{datetime.now(timezone.utc):%Y%m%d%H%M%S}-{secrets.token_hex(3)}",
            "playbook": playbook["file"], "name": playbook["name"], "hosts": hosts,
            "status": "running", "started_at": now(), "finished_at": None, "results": {},
        }
        save(job)
        threading.Thread(target=_run, args=(job,), daemon=True,
                         name=f"job-{job['id']}").start()
        return job
    except BaseException:
        _lock.release()
        raise


def command(job: dict) -> list[str]:
    # List hai, shell nahi: naam mein likha koi command chal nahi sakta
    return [str(Path(sys.executable).parent / "ansible-playbook"),
            f"playbooks/{job['playbook']}", "--limit", ",".join(job["hosts"])]


def _run(job: dict) -> None:
    status = "failed"
    path = folder() / f"{job['id']}.log"
    try:
        env = {k: v for k, v in os.environ.items() if k != "UI_PASSWORD"}
        env["PATH"] = f"{Path(sys.executable).parent}:{env.get('PATH', '')}"
        env.update(ANSIBLE_NOCOLOR="1", PYTHONWARNINGS="ignore", LC_ALL="C.UTF-8")
        with path.open("w") as out:
            try:
                done = subprocess.run(command(job), cwd=ROOT, env=env, stdout=out,
                                      stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                      timeout=TIMEOUT)
                status = "success" if done.returncode == 0 else "failed"
            except subprocess.TimeoutExpired:
                out.write("\nStopped: the job took longer than 30 minutes.\n")
            except OSError as e:
                out.write(f"\nCould not start ansible-playbook: {e.strerror}\n")
    finally:
        # Pehle lock kholein: "mukammal" dikhte hi agla job chal sake
        _lock.release()
        log = path.read_text(errors="replace") if path.exists() else ""
        save({**job, "status": status, "finished_at": now(), "results": results(log)})
