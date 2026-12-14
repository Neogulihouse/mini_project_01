# ───────────────────────────
# RDS 보안그룹: EKS 클러스터(노드·Pod)에서 오는 MySQL 3306만 허용
# ───────────────────────────
resource "aws_security_group" "rds" {
  vpc_id      = aws_vpc.main.id
  name        = "${local.cluster_name}-rds-sg"
  description = "only eks cluster access"
  tags = {
    Name = "${local.cluster_name}-rds-SG"
  }
  ingress {
    description = "MySQL from EKS cluster security group"
    protocol    = "tcp"
    from_port   = 3306
    to_port     = 3306
    # EKS가 자동으로 만든 클러스터 보안그룹 (Auto Mode 노드가 사용)
    security_groups = [aws_eks_cluster.main.vpc_config[0].cluster_security_group_id]
  }
  egress {
    protocol    = "-1"
    from_port   = 0
    to_port     = 0
    cidr_blocks = ["0.0.0.0/0"]
  }
}
