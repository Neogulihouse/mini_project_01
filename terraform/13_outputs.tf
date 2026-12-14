# ───────────────────────────
# 스크립트(ci/scripts/infra.py, cd/scripts/cd.py)와 GitHub 변수 등록에 쓰는 값
# ───────────────────────────
output "aws_region" {
  value = var.aws_region
}
output "aws_account_id" {
  value = data.aws_caller_identity.current.account_id
}
output "cluster_name" {
  value = aws_eks_cluster.main.name
}
output "cluster_endpoint" {
  value = aws_eks_cluster.main.endpoint
}
output "kubeconfig_command" {
  value = "aws eks update-kubeconfig --region ${var.aws_region} --name ${aws_eks_cluster.main.name}"
}

# ECR: 이름(GitHub 변수용)과 전체 주소(매니페스트용)
output "ecr_repository_names" {
  value = { for app, repo in aws_ecr_repository.app : app => repo.name }
}
output "ecr_repository_urls" {
  value = { for app, repo in aws_ecr_repository.app : app => repo.repository_url }
}

# RDS
output "rds_endpoint" {
  value = aws_db_instance.mysql.address
}
output "rds_port" {
  value = aws_db_instance.mysql.port
}
output "rds_db_name" {
  value = var.db_name
}
# 비밀번호가 든 Secrets Manager의 ARN (값 자체는 아님)
output "rds_master_secret_arn" {
  value     = aws_db_instance.mysql.master_user_secret[0].secret_arn
  sensitive = true
}

# GitHub Actions
output "github_actions_ci_role_arn" {
  value = try(aws_iam_role.github_actions_ci[0].arn, null)
}
output "github_actions_ci_subjects" {
  value = local.github_actions_ci_subjects
}
