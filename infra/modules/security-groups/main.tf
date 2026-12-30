# Internet se andar aane ka sirf aik rasta hai: my_ip se control server ke port 22 aur 8000.
resource "aws_security_group" "control" {
  name        = "${var.name}-control-sg"
  description = "SSH and UI from my IP only"
  vpc_id      = var.vpc_id
  tags        = merge(var.tags, { Name = "${var.name}-control-sg" })
}

resource "aws_security_group" "web" {
  name        = "${var.name}-web-sg"
  description = "Reachable from the control server only"
  vpc_id      = var.vpc_id
  tags        = merge(var.tags, { Name = "${var.name}-web-sg" })
}

resource "aws_vpc_security_group_ingress_rule" "control_from_my_ip" {
  for_each          = toset(["22", "8000"])
  security_group_id = aws_security_group.control.id
  description       = "My IP"
  cidr_ipv4         = var.my_ip
  ip_protocol       = "tcp"
  from_port         = tonumber(each.key)
  to_port           = tonumber(each.key)
}

# Web servers ka package download control server (NAT) se guzarta hai
resource "aws_vpc_security_group_ingress_rule" "control_from_web" {
  for_each                     = toset(["80", "443"])
  security_group_id            = aws_security_group.control.id
  description                  = "NAT for web servers"
  referenced_security_group_id = aws_security_group.web.id
  ip_protocol                  = "tcp"
  from_port                    = tonumber(each.key)
  to_port                      = tonumber(each.key)
}

resource "aws_vpc_security_group_ingress_rule" "web_from_control" {
  for_each                     = toset(["22", "80", "9100"])
  security_group_id            = aws_security_group.web.id
  description                  = "Control server"
  referenced_security_group_id = aws_security_group.control.id
  ip_protocol                  = "tcp"
  from_port                    = tonumber(each.key)
  to_port                      = tonumber(each.key)
}

# Bahar jane wala: sirf HTTP/HTTPS (packages aur AWS API)
resource "aws_vpc_security_group_egress_rule" "out" {
  for_each = {
    control-80  = { sg = aws_security_group.control.id, port = 80 }
    control-443 = { sg = aws_security_group.control.id, port = 443 }
    web-80      = { sg = aws_security_group.web.id, port = 80 }
    web-443     = { sg = aws_security_group.web.id, port = 443 }
  }
  security_group_id = each.value.sg
  description       = "Packages and AWS API"
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = each.value.port
  to_port           = each.value.port
}

# Port 80 upar wale rule mein aa chuka hai
resource "aws_vpc_security_group_egress_rule" "control_to_web" {
  for_each                     = toset(["22", "9100"])
  security_group_id            = aws_security_group.control.id
  description                  = "Ansible and metrics"
  referenced_security_group_id = aws_security_group.web.id
  ip_protocol                  = "tcp"
  from_port                    = tonumber(each.key)
  to_port                      = tonumber(each.key)
}
