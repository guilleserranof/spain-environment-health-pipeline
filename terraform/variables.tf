variable "project_id" {
  type = string
}

variable "region" {
  type    = string
  default = "europe-west1"
}

variable "gcs_bucket_name" {
  type = string
}

variable "bq_location" {
  type    = string
  default = "EU"
}

variable "bq_dataset_bronze" {
  type    = string
  default = "environment_health_bronze"
}

variable "bq_dataset_silver" {
  type    = string
  default = "environment_health_silver"
}

variable "bq_dataset_gold" {
  type    = string
  default = "environment_health_gold"
}
