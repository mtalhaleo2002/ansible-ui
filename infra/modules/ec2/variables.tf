variable "name" { type = string }
variable "instance_type" { type = string }
variable "subnet_id" { type = string }
variable "sg_ids" { type = list(string) }
variable "key_name" { type = string }
variable "tags" { type = map(string) }

variable "public_ip" {
  type    = bool
  default = false
}

variable "instance_profile" {
  type    = string
  default = null
}

variable "is_nat" {
  description = "true ho to server doosron ka traffic aage bhej sakta hai"
  type        = bool
  default     = false
}

variable "user_data" {
  type    = string
  default = null
}
