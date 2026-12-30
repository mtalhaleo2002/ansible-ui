output "control_public_ip" { value = module.control.public_ip }
output "web_private_ips" { value = { for k, v in module.web : k => v.private_ip } }
output "allowed_from" { value = module.sg.public_ingress_cidrs }
