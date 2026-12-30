"""playbooks/ folder se playbooks ki list."""
from pathlib import Path

import yaml

PLAYBOOK_DIR = Path(__file__).resolve().parent.parent / "playbooks"


def list_playbooks(folder: Path = PLAYBOOK_DIR) -> list[dict]:
    out = []
    for path in sorted([*folder.glob("*.yml"), *folder.glob("*.yaml")]):
        item = {"file": path.name, "name": path.stem, "hosts": None, "tasks": 0, "error": None}
        try:
            plays = yaml.safe_load(path.read_text())
            if not isinstance(plays, list) or not all(isinstance(p, dict) for p in plays):
                raise ValueError("not a list of plays")
            item["name"] = next((p["name"] for p in plays if p.get("name")), path.stem)
            item["hosts"] = ", ".join(str(p["hosts"]) for p in plays if "hosts" in p)
            item["tasks"] = sum(len(p.get("tasks") or []) for p in plays)
        except (yaml.YAMLError, ValueError, OSError):
            item["error"] = "This file could not be read as a playbook"
        out.append(item)
    return out
