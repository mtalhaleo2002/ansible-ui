#!/usr/bin/env python3
"""Ansible dynamic inventory: hosts UI wali hi tfstate se aate hain.
Role tag se group banta hai, jaise Role=web -> role_web."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import tfstate  # noqa: E402


def build(hosts: list[dict]) -> dict:
    inv = {"_meta": {"hostvars": {}}}
    for h in hosts:
        if not h["private_ip"]:
            continue
        inv["_meta"]["hostvars"][h["name"]] = {
            "ansible_host": h["private_ip"], "ansible_user": "ubuntu"}
        inv.setdefault(tfstate.group_of(h), {"hosts": []})["hosts"].append(h["name"])
    return inv


if __name__ == "__main__":
    if "--host" in sys.argv:
        print("{}")
    else:
        print(json.dumps(build(tfstate.parse_hosts(tfstate.load_state(tfstate.settings())))))
