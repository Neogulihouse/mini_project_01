# 보안 그룹(방화벽 규칙). RDS는 앱 서브넷에서 오는 3306 포트만 허용한다.
# 근거: 자료 01 (RDS는 Private DB subnet, 3306), 06 (권한 경계).

resource "aws_security_group" "rds" {
  name        = "${local.name}-rds-sg"
  description = "MySQL 3306 from EKS app subnets only"
  vpc_id      = aws_vpc.main.id

  ingress {
    description = "MySQL from app subnets"
    from_port   = 3306
    to_port     = 3306
    protocol    = "tcp"
    cidr_blocks = local.app_subnets
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = [var.vpc_cidr]
  }

  tags = { Name = "${local.name}-rds-sg" }
}
