import json
import sys
import threading
import time

import pytest
from fastapi.testclient import TestClient

from app import jobs, tfstate
from app.main import app

client = TestClient(app)
AUTH = ("admin", "pw")
HEAD = {"X-Ansible-UI": "1"}
RUN = {"playbook": "nginx.yml", "hosts": ["web-1"]}
FAKE = """import sys
print('TASK [demo]')
print('web-1                      : ok=4    changed=2    unreachable=0    failed=0    skipped=0')
sys.exit(int(sys.argv[1]))"""


@pytest.fixture(autouse=True)
def setup(monkeypatch, tmp_path):
    monkeypatch.setenv("JOBS_DIR", str(tmp_path))
    monkeypatch.setenv("UI_PASSWORD", "pw")
    monkeypatch.setenv("TFSTATE_BUCKET", "b")
    monkeypatch.setattr(tfstate, "load_state",
                        lambda cfg: json.loads(tfstate.SAMPLE_STATE.read_text()))
    monkeypatch.setattr(jobs, "command", lambda job: [sys.executable, "-c", FAKE, "0"])
    yield
    # Agla test tab shuru ho jab is test ki job likhi ja chuki ho
    for t in threading.enumerate():
        if t is not threading.main_thread() and t.name.startswith("job-"):
            t.join(5)


def post(body=RUN, **kw):
    return client.post("/api/jobs", json=body, **{"auth": AUTH, "headers": HEAD, **kw})


def finish(job_id):
    for _ in range(100):
        job = client.get(f"/api/jobs/{job_id}", auth=AUTH).json()
        if job["status"] != "running":
            return job
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_run_saves_log_and_result():
    job = finish(post().json()["id"])
    assert job["status"] == "success" and "TASK [demo]" in job["log"]
    assert job["results"]["web-1"] == {"ok": 4, "changed": 2, "unreachable": 0, "failed": 0}
    assert client.get("/api/jobs", auth=AUTH).json()["jobs"][0]["id"] == job["id"]


def test_failed_run(monkeypatch):
    monkeypatch.setattr(jobs, "command", lambda job: [sys.executable, "-c", FAKE, "2"])
    assert finish(post().json()["id"])["status"] == "failed"


def test_missing_ansible_is_a_failed_job_and_frees_the_lock(monkeypatch):
    monkeypatch.setattr(jobs, "command", lambda job: ["/no/such/file"])
    assert finish(post().json()["id"])["status"] == "failed"
    monkeypatch.setattr(jobs, "command", lambda job: [sys.executable, "-c", FAKE, "0"])
    assert post().status_code == 201


def test_second_job_is_refused(monkeypatch):
    monkeypatch.setattr(jobs, "command",
                        lambda job: [sys.executable, "-c", "import time; time.sleep(1)"])
    first = post()
    assert post().status_code == 409
    finish(first.json()["id"])


@pytest.mark.parametrize("path", ["/", "/api/hosts", "/api/playbooks", "/api/jobs"])
def test_password_needed(path):
    assert client.get(path).status_code == 401
    assert client.get(path, auth=("admin", "wrong")).status_code == 401


def test_run_refusals(monkeypatch):
    assert post(auth=None).status_code == 401
    assert post(headers={}).status_code == 403
    assert post({"playbook": "../x.yml", "hosts": ["web-1"]}).status_code == 404
    assert post({"playbook": "nginx.yml", "hosts": ["control-server"]}).status_code == 400
    assert post({"playbook": "nginx.yml", "hosts": ["all"]}).status_code == 400
    assert post({"playbook": "nginx.yml", "hosts": []}).status_code == 422
    monkeypatch.setenv("UI_PASSWORD", "")
    assert post(auth=None).status_code == 403


def test_interrupted_after_restart():
    jobs.save({"id": "20260101000000-abcdef", "status": "running"})
    jobs.mark_interrupted()
    assert jobs.get_job("20260101000000-abcdef")["status"] == "interrupted"
    assert jobs.get_job("../../etc/passwd") is None


def test_password_is_not_given_to_ansible(monkeypatch):
    monkeypatch.setattr(jobs, "command", lambda job: [
        sys.executable, "-c", "import os; print('UI_PASSWORD' in os.environ)"])
    assert finish(post().json()["id"])["log"].strip() == "False"
