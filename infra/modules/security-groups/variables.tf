variable "name" { type = string }
variable "vpc_id" { type = string }
variable "tags" { type = map(string) }

variable "my_ip" {
  description = "Sirf is IP se control server khulega"
  type        = string
}
