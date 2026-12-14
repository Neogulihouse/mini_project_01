# ───────────────────────────
# RDS MySQL 8.0 (Single-AZ, 실습용 저비용)
# 서브넷 그룹은 db 서브넷 2개(a, c)지만 인스턴스는 한 AZ에만 뜬다
# ───────────────────────────
resource "aws_db_subnet_group" "mysql" {
  name       = "${lower(local.cluster_name)}-db-subnet-group"
  subnet_ids = values(aws_subnet.db)[*].id
  tags = {
    Name = "${local.cluster_name}-DB-SUBNET-GROUP"
  }
}

# 한글(utf8mb4)과 KST 기본값. 앱도 연결할 때마다 time_zone '+09:00'을 설정한다
resource "aws_db_parameter_group" "mysql" {
  name   = "${lower(local.cluster_name)}-mysql8"
  family = "mysql8.0"
  parameter {
    name  = "character_set_server"
    value = "utf8mb4"
  }
  parameter {
    name  = "collation_server"
    value = "utf8mb4_unicode_ci"
  }
  parameter {
    name  = "time_zone"
    value = "Asia/Seoul"
  }
  tags = {
    Name = "${local.cluster_name}-mysql8-params"
  }
}

resource "aws_db_instance" "mysql" {
  identifier     = "${lower(local.cluster_name)}-mysql"
  engine         = "mysql"
  engine_version = "8.0"
  instance_class = var.db_instance_class

  allocated_storage     = 20
  max_allocated_storage = 100
  storage_type          = "gp3"
  storage_encrypted     = true

  db_name  = var.db_name
  username = var.db_username
  # 비밀번호는 AWS Secrets Manager가 만들고 보관 → 스크립트가 읽어 k8s Secret(rds-secret)으로 만든다
  manage_master_user_password = true

  multi_az               = false
  publicly_accessible    = false
  db_subnet_group_name   = aws_db_subnet_group.mysql.name
  vpc_security_group_ids = [aws_security_group.rds.id]
  parameter_group_name   = aws_db_parameter_group.mysql.name

  # 실습: 백업·삭제 보호·최종 스냅샷 없음 (terraform destroy로 바로 지워지게)
  backup_retention_period  = 0
  backup_window            = "18:00-19:00"
  maintenance_window       = "sun:19:00-sun:20:00"
  deletion_protection      = false
  skip_final_snapshot      = true
  apply_immediately        = true
  delete_automated_backups = true

  tags = {
    Name = "${local.cluster_name}-rds-mysql"
  }
}
