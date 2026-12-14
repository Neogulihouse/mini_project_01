# ───────────────────────────
# 반복·조합 값
# ───────────────────────────
locals {
  # EKS 클러스터 이름: ai-cp2-07-eks-auto-dev-ct
  cluster_name = "${var.project_name}-${var.environment}-ct"

  # AZ 키 (a, c) → 서브넷을 for_each로 만든다
  az_keys = ["a", "c"]

  public_subnets = {
    for index, key in local.az_keys : key => {
      az   = var.availability_zones[index]
      cidr = var.public_subnet_cidrs[index]
    }
  }
  app_subnets = {
    for index, key in local.az_keys : key => {
      az   = var.availability_zones[index]
      cidr = var.app_subnet_cidrs[index]
    }
  }
  db_subnets = {
    for index, key in local.az_keys : key => {
      az   = var.availability_zones[index]
      cidr = var.db_subnet_cidrs[index]
    }
  }

  common_tags = {
    Project     = var.project_name
    Environment = var.environment
    ManageBy    = "Terraform"
    Service     = "coin-alert"
  }
}

# EKS 클러스터 Role에 붙일 관리형 정책 (Auto Mode: 컴퓨팅·스토리지·LB·네트워크)
locals {
  eks_cluster_policies = {
    cluster        = "arn:aws:iam::aws:policy/AmazonEKSClusterPolicy"
    compute        = "arn:aws:iam::aws:policy/AmazonEKSComputePolicy"
    block_storage  = "arn:aws:iam::aws:policy/AmazonEKSBlockStoragePolicyV2"
    load_balancing = "arn:aws:iam::aws:policy/AmazonEKSLoadBalancingPolicy"
    networking     = "arn:aws:iam::aws:policy/AmazonEKSNetworkingPolicy"
  }
}

# Auto Mode 노드(EC2) Role: 클러스터 참여 + ECR 이미지 pull
locals {
  eks_auto_mode_policies = {
    worker = "arn:aws:iam::aws:policy/AmazonEKSWorkerNodeMinimalPolicy"
    ecr    = "arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryPullOnly"
  }
}

# ECR 저장소 3개 (앱 폴더 이름과 같게)
#   dashboard = 화면 (nginx)            → 쿠버네티스 web Deployment
#   detector  = API·차단 판정 (FastAPI)  → 쿠버네티스 was Deployment
#   collector = 빗썸 시세 수집 (1초 loop) → 쿠버네티스 collector Deployment
locals {
  ecr_apps = toset(["dashboard", "detector", "collector"])
}
