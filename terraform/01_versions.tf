# Terraform과 AWS 제공자(provider) 버전을 고정한다.
# 버전이 자동으로 올라가면 같은 코드도 다른 결과가 나오므로 고정해 둔다.
terraform {
  required_version = ">= 1.9.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.80"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }
}
