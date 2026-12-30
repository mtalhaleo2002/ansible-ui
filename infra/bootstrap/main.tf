# Sirf aik dafa chalta hai: tfstate ke liye alag, private bucket.
terraform {
  required_version = ">= 1.11"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

variable "account_id" {
  description = "Jis account mein banana hai. Ghalat account ki keys hon to Terraform ruk jata hai."
  type        = string
}

variable "region" {
  type    = string
  default = "ap-south-1"
}

variable "bucket" {
  description = "S3 bucket ka naam. Baad mein badla nahi ja sakta."
  type        = string
  default     = "talha-ansible-ui-h"
}

provider "aws" {
  region              = var.region
  allowed_account_ids = [var.account_id]
}

resource "aws_s3_bucket" "state" {
  bucket = var.bucket

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_versioning" "state" {
  bucket = aws_s3_bucket.state.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_public_access_block" "state" {
  bucket                  = aws_s3_bucket.state.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

output "bucket" {
  value = aws_s3_bucket.state.id
}
