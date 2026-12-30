#!/bin/bash
# Laptop se chalayein: dashboard aur Ansible ko control server par lagata hai.
# Dobara chalana mehfooz hai.
set -euo pipefail
export LC_ALL=C.UTF-8
cd "$(dirname "$0")/.."
export AWS_PROFILE="${AWS_PROFILE:-ansible-ui}"
BUCKET=talha-ansible-ui-h
IP=$(terraform -chdir=infra/envs/dev output -raw control_public_ip)
KEY=~/.ssh/ansible-ui-control
OPTS=(-i "$KEY" -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10)

rsync -az --delete -e "ssh ${OPTS[*]}" --exclude __pycache__ \
  app playbooks inventory sample requirements.txt ansible.cfg "ubuntu@$IP:ansible-ui/"
# Web servers ki SSH key: Ansible isi se connect karta hai
rsync -az --chmod=F600 -e "ssh ${OPTS[*]}" ~/.ssh/ansible-ui-target "ubuntu@$IP:.ssh/"

ssh "${OPTS[@]}" "ubuntu@$IP" BUCKET="$BUCKET" bash -s <<'REMOTE'
set -euo pipefail
export LC_ALL=C.UTF-8
cloud-init status --wait >/dev/null || true
if ! dpkg -s python3-venv >/dev/null 2>&1; then
  sudo apt-get update -q >/dev/null
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -yq python3-venv >/dev/null 2>&1
fi
[ -d ~/venv ] || python3 -m venv ~/venv
~/venv/bin/pip install -q -r ~/ansible-ui/requirements.txt ansible-core
# UI ka password: pehli dafa khud banta hai aur sirf server par rehta hai
if [ ! -s ~/ansible-ui.env ]; then
  (umask 077; echo "UI_PASSWORD=$(openssl rand -hex 10)" > ~/ansible-ui.env)
fi
mkdir -p ~/ansible-ui-jobs
sudo tee /etc/systemd/system/ansible-ui.service >/dev/null <<UNIT
[Unit]
Description=Ansible UI dashboard
After=network-online.target
Wants=network-online.target

[Service]
User=ubuntu
WorkingDirectory=/home/ubuntu/ansible-ui
Environment=TFSTATE_BUCKET=$BUCKET
Environment=AWS_REGION=ap-south-1
Environment=JOBS_DIR=/home/ubuntu/ansible-ui-jobs
EnvironmentFile=/home/ubuntu/ansible-ui.env
ExecStart=/home/ubuntu/venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
Restart=on-failure

[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable -q ansible-ui
sudo systemctl restart ansible-ui
REMOTE
echo "Dashboard: http://$IP:8000"
echo "Username: admin. Password dekhne ke liye:"
echo "  ssh -i $KEY ubuntu@$IP cat ansible-ui.env"
