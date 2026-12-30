locals {
  name         = "ansible-ui-dev"
  state_bucket = "talha-ansible-ui-h"
  state_key    = "dev/terraform.tfstate"
  tags = {
    Project = "ansible-ui"
    Env     = "dev"
    Owner   = "talha"
  }
}

module "vpc" {
  source          = "../../modules/vpc"
  name            = local.name
  cidr            = "10.0.0.0/16"
  azs             = ["ap-south-1a", "ap-south-1b", "ap-south-1c"]
  public_subnets  = ["10.0.1.0/24", "10.0.2.0/24", "10.0.3.0/24"]
  private_subnets = ["10.0.7.0/24", "10.0.8.0/24", "10.0.9.0/24"]
  tags            = local.tags
}

module "sg" {
  source = "../../modules/security-groups"
  name   = local.name
  vpc_id = module.vpc.vpc_id
  my_ip  = var.my_ip
  tags   = local.tags
}

module "iam" {
  source       = "../../modules/iam"
  name         = local.name
  state_bucket = local.state_bucket
  state_key    = local.state_key
  tags         = local.tags
}

resource "aws_key_pair" "control" {
  key_name   = "${local.name}-control"
  public_key = file(pathexpand(var.control_public_key_path))
  tags       = local.tags
}

resource "aws_key_pair" "web" {
  key_name   = "${local.name}-web"
  public_key = file(pathexpand(var.web_public_key_path))
  tags       = local.tags
}

module "control" {
  source           = "../../modules/ec2"
  name             = "control-server"
  instance_type    = var.instance_type
  subnet_id        = module.vpc.public_subnet_ids[0]
  sg_ids           = [module.sg.control_sg_id]
  key_name         = aws_key_pair.control.key_name
  public_ip        = true
  instance_profile = module.iam.instance_profile_name
  is_nat           = true
  user_data        = file("${path.module}/nat.sh")
  tags             = merge(local.tags, { Role = "control" })
}

module "web" {
  source        = "../../modules/ec2"
  for_each      = { for i, n in sort(tolist(var.web_servers)) : n => i } # har server alag subnet mein
  name          = each.key
  instance_type = var.instance_type
  subnet_id     = module.vpc.private_subnet_ids[each.value % 3]
  sg_ids        = [module.sg.web_sg_id]
  key_name      = aws_key_pair.web.key_name
  tags          = merge(local.tags, { Role = "web" })
}

# Private subnet packages ke liye control server ke zariye bahar jata hai (NAT)
resource "aws_route" "private_nat" {
  route_table_id         = module.vpc.private_route_table_id
  destination_cidr_block = "0.0.0.0/0"
  network_interface_id   = module.control.network_interface_id
}
