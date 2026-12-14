# ───────────────────────────
# 공통
# ───────────────────────────
variable "aws_region" {
  default     = "ap-southeast-2"
  description = "인프라를 만들 AWS 리전 (시드니)"
  type        = string
}
variable "environment" {
  default     = "dev"
  description = "구동 환경"
  type        = string
}
variable "project_name" {
  default     = "ai-cp2-07-eks-auto"
  description = "리소스 이름 앞부분 (클러스터 이름 = project_name-environment-ct)"
  type        = string
}

# ───────────────────────────
# VPC: AZ 2개, public / app / db 서브넷 각 2개
# ───────────────────────────
variable "vpc_cidr" {
  default     = "10.0.0.0/16"
  description = "VPC CIDR"
  type        = string
}
variable "availability_zones" {
  default     = ["ap-southeast-2a", "ap-southeast-2c"]
  description = "Multi AZ에 쓸 가용 영역 2개 (a, c 순서)"
  type        = list(string)
}
variable "public_subnet_cidrs" {
  default     = ["10.0.1.0/24", "10.0.2.0/24"]
  description = "public 서브넷 (ALB, NAT)"
  type        = list(string)
}
variable "app_subnet_cidrs" {
  default     = ["10.0.11.0/24", "10.0.12.0/24"]
  description = "private app 서브넷 (EKS 노드·Pod)"
  type        = list(string)
}
variable "db_subnet_cidrs" {
  default     = ["10.0.21.0/24", "10.0.22.0/24"]
  description = "private db 서브넷 (RDS 전용, 인터넷 경로 없음)"
  type        = list(string)
}

# ───────────────────────────
# EKS
# ───────────────────────────
variable "kubernetes_version" {
  default     = "1.35"
  description = "EKS 쿠버네티스 버전"
  type        = string
}
variable "cluster_endpoint_public_access_cidrs" {
  default     = ["0.0.0.0/0"]
  description = "EKS public API에 접근할 수 있는 CIDR (실습은 전체 허용, 운영은 관리자 IP로 제한)"
  type        = list(string)
}
variable "additional_admin_principal_arns" {
  default     = []
  description = "클러스터 관리자로 추가할 IAM 사용자/Role ARN 목록 (만든 사람은 자동으로 관리자)"
  type        = set(string)
}

# ───────────────────────────
# RDS
# ───────────────────────────
variable "db_instance_class" {
  default     = "db.t3.micro"
  description = "RDS 인스턴스 클래스"
  type        = string
}
variable "db_name" {
  default     = "coin_alert"
  description = "처음 만들 DB 이름 (앱의 DB_NAME과 같아야 함)"
  type        = string
}
variable "db_username" {
  default     = "admin"
  description = "RDS 관리자 이름 (비밀번호는 Secrets Manager가 만들고 관리)"
  type        = string
}

# ───────────────────────────
# GitHub Actions OIDC (키 없이 ECR push)
# ───────────────────────────
variable "github_owner" {
  default     = "Neogulihouse"
  description = "GitHub 저장소 소유자 (조직 또는 사용자)"
  type        = string
}
variable "github_repository" {
  default     = "mini_project_01"
  description = "CI를 돌리는 GitHub 저장소 이름"
  type        = string
}
variable "github_branch" {
  default     = "main"
  description = "ECR push를 허용할 브랜치"
  type        = string
}
variable "github_extra_branches" {
  default     = []
  description = "github_branch 외에 ECR push를 허용할 브랜치 목록 (예: [\"seokjin\"])"
  type        = list(string)
}
variable "github_owner_id" {
  default     = ""
  description = "GitHub 소유자 숫자 ID (gh api orgs/OWNER --jq .id). 비우면 이름 기반 subject만 허용"
  type        = string
}
variable "github_repository_id" {
  default     = ""
  description = "GitHub 저장소 숫자 ID (gh api repos/OWNER/REPO --jq .id). 비우면 이름 기반 subject만 허용"
  type        = string
}
variable "create_github_oidc_provider" {
  default     = true
  description = "AWS 계정에 GitHub OIDC provider를 새로 만들지 여부. 계정에 이미 있으면 false"
  type        = bool
}
variable "enable_github_actions_ci" {
  default     = true
  description = "GitHub Actions용 ECR push Role을 만들지 여부"
  type        = bool
}
