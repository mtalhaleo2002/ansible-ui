#!/bin/bash
# Control server ko private subnet ke liye NAT banata hai. Reboot ke baad bhi chalta hai.
set -eu
echo 'net.ipv4.ip_forward=1' > /etc/sysctl.d/99-nat.conf
sysctl --system
cat > /etc/systemd/system/ansible-ui-nat.service <<'UNIT'
[Unit]
Description=NAT for the private subnet
Wants=network-online.target
After=network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/bin/sh -c 'IF=$(ip -4 route show default | cut -d" " -f5 | head -1); iptables -t nat -C POSTROUTING -s 10.0.0.0/16 ! -d 10.0.0.0/16 -o $IF -j MASQUERADE || iptables -t nat -A POSTROUTING -s 10.0.0.0/16 ! -d 10.0.0.0/16 -o $IF -j MASQUERADE'

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now ansible-ui-nat.service
