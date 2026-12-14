# EKS 클러스터 (Auto Mode). 노드 관리·로드밸런서·스토리지를 AWS가 자동으로 맡는다.
# 근거: eks-auto-architecture-02, 03. HPA가 동작하려면 Metrics Server가 필요하다 (argocd 단계에서 설치).

resource "aws_eks_cluster" "main" {
  name     = "${local.name}-eks"
  version  = var.eks_version
  role_arn = aws_iam_role.eks_cluster.arn

  access_config {
    authentication_mode                         = "API"
    bootstrap_cluster_creator_admin_permissions = true
  }

  vpc_config {
    subnet_ids              = aws_subnet.app[*].id
    endpoint_public_access  = true
    endpoint_private_access = true
    public_access_cidrs     = var.admin_cidrs
  }

  compute_config {
    enabled       = true
    node_pools    = ["general-purpose", "system"]
    node_role_arn = aws_iam_role.eks_node.arn
  }

  kubernetes_network_config {
    elastic_load_balancing {
      enabled = true
    }
  }

  storage_config {
    block_storage {
      enabled = true
    }
  }

  bootstrap_self_managed_addons = false

  enabled_cluster_log_types = ["api", "audit", "authenticator"]

  depends_on = [
    aws_iam_role_policy_attachment.eks_cluster,
    aws_cloudwatch_log_group.eks,
  ]
}

# 추가 관리자 (02_variables의 additional_admin_principal_arns). 만든 사람은 위 bootstrap 설정으로 자동 관리자.
resource "aws_eks_access_entry" "admin" {
  for_each      = var.additional_admin_principal_arns
  cluster_name  = aws_eks_cluster.main.name
  principal_arn = each.value
  type          = "STANDARD"
}

resource "aws_eks_access_policy_association" "admin" {
  for_each      = var.additional_admin_principal_arns
  cluster_name  = aws_eks_cluster.main.name
  principal_arn = each.value
  policy_arn    = "arn:aws:eks::aws:cluster-access-policy/AmazonEKSClusterAdminPolicy"

  access_scope {
    type = "cluster"
  }

  depends_on = [aws_eks_access_entry.admin]
}
