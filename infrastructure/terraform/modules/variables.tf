variable "project_name" {
  type    = string
  default = "weather-intelligence"
}

variable "environment" {
  type = string
}

variable "account_suffix" {
  type = string
}

variable "db_instance_class" {
  type    = string
  default = "db.t4g.micro"
}

variable "db_allocated_storage_gb" {
  type    = number
  default = 20
}

variable "enable_schedule" {
  type    = bool
  default = false
}

variable "aws_region" {
  type    = string
  default = "ap-south-1"
}

variable "vpc_cidr" {
  type    = string
  default = "10.20.0.0/16"
}

variable "availability_zones" {
  type    = list(string)
  default = ["ap-south-1a", "ap-south-1b"]
}

variable "private_subnet_cidrs" {
  type    = list(string)
  default = ["10.20.10.0/24", "10.20.11.0/24"]
}

variable "container_image" {
  type    = string
  default = "ghcr.io/dhinak0210-pixel/weather-intelligence-platform:latest"
}

variable "ecs_cpu" {
  type    = string
  default = "512"
}

variable "ecs_memory" {
  type    = string
  default = "1024"
}

variable "api_desired_count" {
  type    = number
  default = 1
}
