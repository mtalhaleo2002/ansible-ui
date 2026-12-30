variable "account_id" {
  description = "Kisi aur account ki key ho to Terraform ruk jata hai"
  type        = string
}

variable "my_ip" {
  description = "Aap ka public IP, /32 ke sath"
  type        = string

  validation {
    condition     = can(cidrhost(var.my_ip, 0)) && endswith(var.my_ip, "/32")
    error_message = "Sirf aik IP dein, /32 ke sath, jaise 203.0.113.4/32."
  }
}

variable "instance_type" {
  type    = string
  default = "t3.micro"
}

variable "web_servers" {
  type    = set(string)
  default = ["web-1", "web-2"]
}

variable "control_public_key_path" {
  type    = string
  default = "~/.ssh/ansible-ui-control.pub"
}

variable "web_public_key_path" {
  type    = string
  default = "~/.ssh/ansible-ui-target.pub"
}
