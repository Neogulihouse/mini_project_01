# EKS 컨트롤 플레인 로그를 CloudWatch Logs에 남긴다 (자료 01·04의 CloudWatch Logs).
resource "aws_cloudwatch_log_group" "eks" {
  name              = "/aws/eks/${local.name}/cluster"
  retention_in_days = 14
}
