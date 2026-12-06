variable "aws_region" {
  type    = string
  default = "ap-south-1"
}

variable "project_name" {
  type    = string
  default = "supermarket-inventory"
}

variable "environment" {
  type    = string
  default = "production"
}

variable "ec2_instance_type" {
  type    = string
  default = "t3.medium"
}

variable "ec2_ami_id" {
  type        = string
  description = "Amazon Linux 2023 or Ubuntu 24.04 AMI ID in target region"
}

variable "rds_instance_class" {
  type    = string
  default = "db.t4g.medium"
}
