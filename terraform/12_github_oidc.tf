# ───────────────────────────
# GitHub Actions → AWS: 키 없이 OIDC 임시 자격 증명으로 ECR push
#   GitHub가 발급한 토큰(JWT) → AWS STS가 신뢰 → CI Role을 잠깐 빌려 씀
#   이 Role은 ECR push만 가능, 지정한 저장소·브랜치에서만 사용 가능
# ───────────────────────────
data "aws_caller_identity" "current" {}
data "aws_partition" "current" {}

locals {
  github_actions_oidc_provider_arn = "arn:${data.aws_partition.current.partition}:iam::${data.aws_caller_identity.current.account_id}:oidc-provider/token.actions.githubusercontent.com"

  # 토큰의 sub 값. 기본 형식(repo:소유자/저장소:ref:...)과
  # 숫자 ID가 들어간 형식(repo:소유자@ID/저장소@ID:ref:...) 둘 다 허용한다 (저장소 설정에 따라 다름)
  # 허용 브랜치 = github_branch + github_extra_branches (예: 팀 main에 합치기 전 작업 브랜치)
  github_actions_ci_branches = distinct(concat([var.github_branch], var.github_extra_branches))
  github_actions_ci_subjects = compact(flatten([
    for b in local.github_actions_ci_branches : [
      "repo:${var.github_owner}/${var.github_repository}:ref:refs/heads/${b}",
      var.github_owner_id != "" && var.github_repository_id != "" ? "repo:${var.github_owner}@${var.github_owner_id}/${var.github_repository}@${var.github_repository_id}:ref:refs/heads/${b}" : "",
    ]
  ]))
}

# OIDC provider는 AWS 계정에 1개만 있을 수 있다. 이미 있으면 create_github_oidc_provider = false
resource "aws_iam_openid_connect_provider" "github_actions" {
  count          = var.enable_github_actions_ci && var.create_github_oidc_provider ? 1 : 0
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
  tags = {
    Name = "${local.cluster_name}-github-actions-oidc"
  }
}

data "aws_iam_policy_document" "github_actions_ci_assume" {
  count = var.enable_github_actions_ci ? 1 : 0
  statement {
    sid     = "GitHubActionsAssumeRole"
    effect  = "Allow"
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [local.github_actions_oidc_provider_arn]
    }
    # 다른 용도로 발급된 토큰 거부
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }
    # 다른 저장소·브랜치 거부
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = local.github_actions_ci_subjects
    }
  }
}

resource "aws_iam_role" "github_actions_ci" {
  count                = var.enable_github_actions_ci ? 1 : 0
  name                 = "${local.cluster_name}-github-actions-ci-role"
  assume_role_policy   = data.aws_iam_policy_document.github_actions_ci_assume[0].json
  max_session_duration = 3600
  depends_on           = [aws_iam_openid_connect_provider.github_actions]
}

data "aws_iam_policy_document" "github_actions_ci" {
  count = var.enable_github_actions_ci ? 1 : 0
  statement {
    sid       = "ECRLogin"
    effect    = "Allow"
    actions   = ["ecr:GetAuthorizationToken"]
    resources = ["*"]
  }
  statement {
    sid    = "PushApplicationImages"
    effect = "Allow"
    actions = [
      "ecr:BatchCheckLayerAvailability",
      "ecr:BatchGetImage",
      "ecr:CompleteLayerUpload",
      "ecr:DescribeImages",
      "ecr:GetDownloadUrlForLayer",
      "ecr:InitiateLayerUpload",
      "ecr:PutImage",
      "ecr:UploadLayerPart"
    ]
    # 이 프로젝트의 ECR 저장소 3개에만
    resources = [for repo in aws_ecr_repository.app : repo.arn]
  }
}

resource "aws_iam_role_policy" "github_actions_ci" {
  count  = var.enable_github_actions_ci ? 1 : 0
  name   = "${local.cluster_name}-ecr-push-policy"
  role   = aws_iam_role.github_actions_ci[0].id
  policy = data.aws_iam_policy_document.github_actions_ci[0].json
}
