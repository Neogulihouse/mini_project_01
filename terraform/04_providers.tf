# AWS에 접속하는 설정. 모든 리소스에 공통 태그를 붙인다.
provider "aws" {
  region = var.region

  default_tags {
    tags = {
      Project   = "coin-alert"
      Team      = "우상향-가즈아"
      ManagedBy = "terraform"
    }
  }
}

data "aws_caller_identity" "current" {}

data "aws_availability_zones" "available" {
  state = "available"
}
