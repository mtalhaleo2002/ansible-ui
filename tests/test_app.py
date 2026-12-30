import json

import pytest
from fastapi.testclient import TestClient

from app import playbooks, tfstate
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def sample_mode(monkeypatch):
    monkeypatch.delenv("TFSTATE_BUCKET", raising=False)
    monkeypatch.delenv("UI_PASSWORD", raising=False)


def test_hosts_and_counts():
    d = client.get("/api/hosts").json()
    assert d["mode"] == "sample"
    assert d["summary"] == {"total": 3, "running": 2, "stopped": 1}
    assert [h["name"] for h in d["hosts"]] == ["control-server", "web-1", "web-2"]


def test_other_state_attributes_do_not_leak():
    assert "SAMPLE_SECRET" in tfstate.SAMPLE_STATE.read_text()
    assert "SAMPLE_SECRET" not in client.get("/api/hosts").text


def test_ec2_failure_keeps_hosts(monkeypatch):
    def boom(*a):
        raise RuntimeError("secret detail")
    monkeypatch.setattr(tfstate, "live_details", boom)
    r = client.get("/api/hosts")
    assert r.status_code == 200 and r.json()["warning"]
    assert {h["status"] for h in r.json()["hosts"]} == {"unknown"}
    assert "secret detail" not in r.text


def test_state_failure_is_an_error(monkeypatch):
    def boom(*a):
        raise RuntimeError("secret detail")
    monkeypatch.setattr(tfstate, "load_state", boom)
    r = client.get("/api/hosts")
    assert r.status_code == 502 and "secret detail" not in r.text


def test_deleted_instance_is_not_found(monkeypatch):
    monkeypatch.setattr(tfstate, "live_details", lambda *a: {})
    assert {h["status"] for h in client.get("/api/hosts").json()["hosts"]} == {"not found"}


def test_empty_state():
    assert tfstate.parse_hosts({"resources": []}) == []


def test_playbooks(tmp_path):
    names = [p["file"] for p in client.get("/api/playbooks").json()["playbooks"]]
    assert names == ["nginx.yml", "node_exporter.yml"]
    (tmp_path / "bad.yml").write_text("a: [")
    assert playbooks.list_playbooks(tmp_path)[0]["error"]
