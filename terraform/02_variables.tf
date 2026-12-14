# 값을 바꿀 때는 terraform.tfvars(또는 terraform.tfvars.example을 복사한 파일)에서만 바꾼다.

variable "region" {
  description = "AWS 리전 (시드니)"
  type        = string
  default     = "ap-southeast-2"
}

variable "name_prefix" {
  description = "리소스 이름 앞부분. 팀 규칙 ai-cp2-NN (본인 번호 11)"
  type        = string
  default     = "ai-cp2-11"
}

variable "vpc_cidr" {
  description = "VPC 대역"
  type        = string
  default     = "10.0.0.0/16"
}

variable "eks_version" {
  description = "EKS Kubernetes 버전 (실제 지원 버전은 apply 전에 aws eks describe-cluster-versions로 확인)"
  type        = string
  default     = "1.35"
}

variable "admin_cidrs" {
  description = "EKS API 서버에 접속할 수 있는 IP 대역. 실습은 0.0.0.0/0, 운영은 관리자 IP로 제한"
  type        = list(string)
  default     = ["0.0.0.0/0"]
}

variable "db_username" {
  description = "RDS 관리자 계정 이름"
  type        = string
  default     = "coin_admin"
}

variable "db_instance_class" {
  description = "RDS 인스턴스 크기"
  type        = string
  default     = "db.t4g.micro"
}

variable "github_owner" {
  description = "GitHub 조직/사용자 이름 (OIDC 신뢰 대상)"
  type        = string
  default     = "Neogulihouse"
}

variable "github_ci_repo" {
  description = "이미지를 빌드하는 CI 저장소 (이 팀 저장소)"
  type        = string
  default     = "mini_project_01"
}

variable "additional_admin_principal_arns" {
  description = "EKS 클러스터 관리자로 추가할 IAM 사용자/Role ARN 목록 (만든 사람은 자동으로 관리자)"
  type        = set(string)
  default     = []
}
