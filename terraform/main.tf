terraform {
  required_version = ">= 1.6.0"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 5.24"
    }
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

resource "google_storage_bucket" "data_lake" {
  name                        = var.gcs_bucket_name
  location                    = var.region
  uniform_bucket_level_access = true
  force_destroy               = false
}

resource "google_bigquery_dataset" "bronze" {
  dataset_id = var.bq_dataset_bronze
  location   = var.bq_location
}

resource "google_bigquery_dataset" "silver" {
  dataset_id = var.bq_dataset_silver
  location   = var.bq_location
}

resource "google_bigquery_dataset" "gold" {
  dataset_id = var.bq_dataset_gold
  location   = var.bq_location
}
