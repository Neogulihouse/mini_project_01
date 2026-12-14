# apply 후 화면에 출력되는 값. 이후 스크립트와 CI 설정에 이 값을 옮겨 쓴다.

output "cluster_name" {
  value = aws_eks_cluster.main.name
}

output "cluster_endpoint" {
  value = aws_eks_cluster.main.endpoint
}

output "ecr_repository_urls" {
  value = { for k, r in aws_ecr_repository.app : k => r.repository_url }
}

output "rds_endpoint" {
  value = aws_db_instance.mysql.address
}

output "rds_secret_name" {
  value = aws_secretsmanager_secret.rds.name
}

output "gha_role_arn" {
  description = "GitHub Actions secrets 'AWS_ROLE_ARN'에 넣을 값"
  value       = aws_iam_role.gha_ecr_push.arn
}

output "aws_account_id" {
  value = data.aws_caller_identity.current.account_id
}
