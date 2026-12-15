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
