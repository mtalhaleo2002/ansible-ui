"""tfstate parhna (sirf read) aur us se EC2 hosts nikalna."""
import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SAMPLE_STATE = ROOT / "sample" / "sample.tfstate"
SAMPLE_STATUS = ROOT / "sample" / "sample_status.json"


def settings() -> dict:
    bucket = os.environ.get("TFSTATE_BUCKET", "").strip()
    return {
        "mode": "s3" if bucket else "sample",
        "bucket": bucket,
        "key": os.environ.get("TFSTATE_KEY", "dev/terraform.tfstate"),
        "region": os.environ.get("AWS_REGION", "ap-south-1"),
    }


def load_state(cfg: dict) -> dict:
    if cfg["mode"] == "sample":
        return json.loads(SAMPLE_STATE.read_text())
    import boto3

    s3 = boto3.client("s3", region_name=cfg["region"])
    return json.loads(s3.get_object(Bucket=cfg["bucket"], Key=cfg["key"])["Body"].read())


def parse_hosts(state: dict) -> list[dict]:
    """Sirf chune hue fields lete hain. tfstate mein secrets ho sakte hain,
    is liye poore attributes kabhi aage nahi bhejne."""
    hosts = []
    for res in state.get("resources", []):
        if res.get("mode") != "managed" or res.get("type") != "aws_instance":
            continue
        for inst in res.get("instances", []):
            a = inst.get("attributes") or {}
            if not a.get("id"):
                continue
            tags = a.get("tags_all") or a.get("tags") or {}
            hosts.append({
                "id": a["id"],
                "name": tags.get("Name") or res.get("name") or a["id"],
                "private_ip": a.get("private_ip") or None,
                "public_ip": a.get("public_ip") or None,
                "type": a.get("instance_type"),
                "tags": tags,
            })
    return sorted(hosts, key=lambda h: h["name"])


def live_details(cfg: dict, ids: list[str]) -> dict[str, dict]:
    """Instance id -> live status aur IPs. Jo id AWS mein nahi mili woh shamil nahi hoti."""
    if not ids:
        return {}
    if cfg["mode"] == "sample":
        return {k: {"status": v} for k, v in json.loads(SAMPLE_STATUS.read_text()).items()}
    import boto3

    ec2 = boto3.client("ec2", region_name=cfg["region"])
    found = {}
    # Filter use kiya hai, InstanceIds nahi: aik delete shuda id par poori call fail ho jati.
    for i in range(0, len(ids), 200):
        pages = ec2.get_paginator("describe_instances").paginate(
            Filters=[{"Name": "instance-id", "Values": ids[i:i + 200]}])
        for page in pages:
            for r in page["Reservations"]:
                for x in r["Instances"]:
                    found[x["InstanceId"]] = {
                        "status": x["State"]["Name"],
                        "private_ip": x.get("PrivateIpAddress"),
                        "public_ip": x.get("PublicIpAddress"),
                    }
    return found


def group_of(host: dict) -> str:
    """Role tag se Ansible group: Role=web -> role_web"""
    return "role_" + re.sub(r"\W", "_", host["tags"].get("Role", "none"))


def targets(pattern: str | None, hosts: list[dict]) -> list[str]:
    """Playbook ki `hosts:` line kin servers par lagti hai."""
    wanted = {p.strip() for p in re.split(r"[,:]", pattern or "")}
    return [h["name"] for h in hosts
            if re.fullmatch(r"\w[\w.-]*", h["name"])
            and wanted & {"all", group_of(h), h["name"]}]
