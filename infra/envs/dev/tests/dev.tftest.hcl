# Farzi AWS par chalta hai: koi account ya kharcha nahi
mock_provider "aws" {}

variables {
  account_id = "123456789012"
  my_ip      = "203.0.113.4/32"
}

run "layout" {
  assert {
    condition     = join(",", output.allowed_from) == "203.0.113.4/32"
    error_message = "Internet se sirf my_ip aana chahiye"
  }
  assert {
    condition     = aws_route.private_nat.network_interface_id == module.control.network_interface_id
    error_message = "Private subnet ka rasta control server se hona chahiye"
  }
  assert {
    condition     = length(module.web) == 2
    error_message = "Do web servers hone chahiye"
  }
}

run "open_ip_is_refused" {
  command = plan
  variables { my_ip = "0.0.0.0/0" }
  expect_failures = [var.my_ip]
}

run "subnets" {
  assert {
    condition     = length(module.vpc.public_subnet_ids) == 3 && length(module.vpc.private_subnet_ids) == 3
    error_message = "3 public aur 3 private subnets hone chahiye"
  }
}
