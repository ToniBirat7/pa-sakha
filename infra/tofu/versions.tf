terraform {
  required_version = ">= 1.12.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.7"
    }
  }
}

# ADR 0013 puts the data in Mumbai; a different region is a different decision.
provider "aws" {
  region = var.region

  default_tags {
    tags = {
      project     = "pa-sakha"
      environment = var.environment
      managed_by  = "opentofu"
    }
  }
}
