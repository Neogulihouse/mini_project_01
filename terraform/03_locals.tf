# 여러 파일에서 같이 쓰는 값을 한 곳에 모은다.
locals {
  name = "${var.name_prefix}-coin-alert"

  # 가용영역(AZ) 2개를 팀 결정대로 고정: ap-southeast-2a, 2c
  azs = ["ap-southeast-2a", "ap-southeast-2c"]

  # 서브넷 대역: 공개(ALB·NAT), 앱(EKS 노드·Pod), DB(RDS)를 AZ마다 하나씩 나눈다
  public_subnets = ["10.0.1.0/24", "10.0.2.0/24"]
  app_subnets    = ["10.0.11.0/24", "10.0.12.0/24"]
  db_subnets     = ["10.0.21.0/24", "10.0.22.0/24"]

  ecr_repos = ["collector", "detector", "dashboard"]
}
