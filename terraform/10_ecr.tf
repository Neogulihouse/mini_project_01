# ───────────────────────────
# ECR 저장소 3개: web(dashboard), was(detector), collector
# 이름: ai-cp2-07-eks-auto-dev-ct/web 처럼 클러스터 이름 아래에 둔다
# ───────────────────────────
resource "aws_ecr_repository" "app" {
  for_each = local.ecr_apps

  name = "${local.cluster_name}/${each.key}"
  # 실습: 같은 태그(dev-latest)를 다시 push할 수 있게 MUTABLE
  image_tag_mutability = "MUTABLE"
  # terraform destroy 때 이미지가 남아 있어도 저장소 삭제
  force_delete = true
  image_scanning_configuration {
    scan_on_push = true
  }
  tags = {
    Name = "${local.cluster_name}-ecr-${each.key}-repo"
  }
}

# 저장소마다 최신 이미지 10개만 유지
resource "aws_ecr_lifecycle_policy" "app" {
  for_each   = aws_ecr_repository.app
  repository = each.value.name
  policy = jsonencode({
    rules = [
      {
        rulePriority = 1
        description  = "최신 이미지 10개만 유지"
        selection = {
          tagStatus   = "any"
          countType   = "imageCountMoreThan"
          countNumber = 10
        }
        action = {
          type = "expire"
        }
      }
    ]
  })
}
