output "control_sg_id" { value = aws_security_group.control.id }
output "web_sg_id" { value = aws_security_group.web.id }

output "public_ingress_cidrs" {
  description = "Jin IPs se andar aana mumkin hai"
  value       = distinct([for r in aws_vpc_security_group_ingress_rule.control_from_my_ip : r.cidr_ipv4])
}
