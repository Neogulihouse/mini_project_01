# RDS MySQL (단일 AZ, 비공개 DB 서브넷). 접속 정보는 Secrets Manager에 저장하고,
# 쿠버네티스 Secret(rds-secret)은 이 값을 읽어 만든다 (argocd 단계 스크립트).
# 근거: 자료 01 (RDS MySQL Single-AZ), 03 (rds-secret → envFrom), 04 (Secrets Manager)

resource "aws_db_subnet_group" "main" {
  name       = "${local.name}-db-subnets"
  subnet_ids = aws_subnet.db[*].id
}

# 비밀번호는 자동으로 만든다 (사람이 적지 않음). 값은 Secrets Manager에만 저장된다.
resource "random_password" "db" {
  length  = 24
  special = false
}

# DB 설정: 한글 깨짐 방지(utf8mb4), 시간대 서울
resource "aws_db_parameter_group" "mysql" {
  name   = "${local.name}-mysql8"
  family = "mysql8.0"

  parameter {
    name  = "character_set_server"
    value = "utf8mb4"
  }

  parameter {
    name  = "character_set_client"
    value = "utf8mb4"
  }

  parameter {
    name  = "time_zone"
    value = "Asia/Seoul"
  }
}

resource "aws_db_instance" "mysql" {
  identifier             = "${local.name}-mysql"
  engine                 = "mysql"
  engine_version         = "8.0"
  instance_class         = var.db_instance_class
  allocated_storage      = 20
  storage_type           = "gp3"
  storage_encrypted      = true
  db_name                = "coin_alert"
  username               = var.db_username
  password               = random_password.db.result
  multi_az               = false
  publicly_accessible    = false
  db_subnet_group_name   = aws_db_subnet_group.main.name
  vpc_security_group_ids = [aws_security_group.rds.id]
  parameter_group_name   = aws_db_parameter_group.mysql.name

  backup_retention_period = 1
  skip_final_snapshot     = true # 발표 후 destroy 시 스냅샷 없이 삭제 (실습 비용 절감)
  deletion_protection     = false
}

resource "aws_secretsmanager_secret" "rds" {
  name                    = "${local.name}/rds"
  recovery_window_in_days = 0
}

resource "aws_secretsmanager_secret_version" "rds" {
  secret_id = aws_secretsmanager_secret.rds.id
  secret_string = jsonencode({
    DB_HOST     = aws_db_instance.mysql.address
    DB_PORT     = "3306"
    DB_USER     = var.db_username
    DB_PASSWORD = random_password.db.result
    DB_NAME     = "coin_alert"
  })
}
