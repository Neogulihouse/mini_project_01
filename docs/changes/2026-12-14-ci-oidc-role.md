# CI OIDC 역할 인증 실패 수정 (2026-12-14)

커밋: 아직 없음 (전체 변경은 `git diff terraform/`)

## 요청
| 요청 원문 | 이해한 내용 |
|---|---|
| "git action에서 Error: Could not assume role with OIDC: Not authorized to perform sts:AssumeRoleWithWebIdentity 이런 에러가 나오는데" | seokjin 브랜치 push 때 CI가 AWS 역할을 못 빌리는 원인을 찾아 고친다 |
| (선택지에서) "01로 맞추고 main·seokjin 둘 다 허용" | 실제로 있는 01 역할을 쓰고, main과 seokjin 두 브랜치를 모두 허용한다 |

## 한눈에 보기
원인이 세 가지 겹쳐 있었다.
1. GitHub 변수 `AWS_ROLE_ARN`·`ECR_*_REPOSITORY`가 AWS에 없는 **07** 역할·저장소를 가리킴 (지금 있는 건 01)
2. 01 역할은 **main 브랜치만** 허용 → seokjin push는 거절
3. 이 저장소는 GitHub 설정상 토큰 `sub`에 **숫자 ID가 들어간 형식**을 씀 → 이름만 있는 형식으로는 안 맞음

## 바꾼 내용

### 1. 허용 브랜치를 여러 개 받기 (`terraform/12_github_oidc.tf`)
원래 코드 — 브랜치 1개(`github_branch`)만 허용
```hcl
github_actions_ci_subjects = compact([
  "repo:${var.github_owner}/${var.github_repository}:ref:refs/heads/${var.github_branch}",
  var.github_owner_id != "" && var.github_repository_id != "" ? "repo:${var.github_owner}@${var.github_owner_id}/${var.github_repository}@${var.github_repository_id}:ref:refs/heads/${var.github_branch}" : "",
])
```
바꾼 코드 — `github_branch` + `github_extra_branches` 각각에 대해 두 형식을 만든다
```hcl
github_actions_ci_branches = distinct(concat([var.github_branch], var.github_extra_branches))
github_actions_ci_subjects = compact(flatten([
  for b in local.github_actions_ci_branches : [
    "repo:${var.github_owner}/${var.github_repository}:ref:refs/heads/${b}",
    var.github_owner_id != "" && var.github_repository_id != "" ? "repo:${var.github_owner}@${var.github_owner_id}/${var.github_repository}@${var.github_repository_id}:ref:refs/heads/${b}" : "",
  ]
]))
```
이유: `github_branch`를 seokjin으로 바꾸면 main이 막히고, main에 합친 뒤 되돌리는 걸 잊기 쉽다. 추가 브랜치를 목록으로 따로 두면 main은 그대로 두고 seokjin만 나중에 지우면 된다.

### 2. 새 변수 (`terraform/02_variables.tf`)
```hcl
variable "github_extra_branches" {
  default     = []
  type        = list(string)
}
```
기본값이 빈 목록이라 다른 팀원 환경은 그대로 main만 허용된다.

### 3. 값 설정 (`terraform/terraform.tfvars`, git에 안 올라감)
원래 코드
```hcl
github_owner_id      = ""
github_repository_id = ""
```
바꾼 코드
```hcl
github_extra_branches = ["seokjin"]   # main에 합친 뒤 지울 것
github_owner_id      = "138646323"
github_repository_id = "1489453583"
```
이유: `gh api repos/Neogulihouse/mini_project_01/actions/oidc/customization/sub` 결과가 `use_immutable_subject: true`, `sub_claim_prefix: repo:Neogulihouse@138646323/mini_project_01@1489453583`였다. 숫자 ID를 비워 두면 이 형식이 허용 목록에 안 들어간다.

### 4. AWS·GitHub 설정 (코드 밖)
- `terraform apply -target='aws_iam_role.github_actions_ci[0]'`: CI 역할 허용 조건만 적용. plan에 나온 라우트 테이블 2개 변경(같은 NAT를 `nat_gateway_id` ↔ `gateway_id`로 표기만 다름)은 이번 일과 무관해서 적용하지 않았다.
- GitHub 변수 4개를 01로 변경: `AWS_ROLE_ARN`, `ECR_DASHBOARD/DETECTOR/COLLECTOR_REPOSITORY`. `scripts/infra.py github-vars`는 PAT 입력과 CD 변수까지 건드려서 쓰지 않고 `gh variable set`으로 4개만 바꿨다.

## 구현
Opus가 직접 수정 (작은 Terraform 변경 + 설정).

## Opus 검증
| 확인한 것 | 방법 | 결과 | 판단 |
|---|---|---|---|
| 실패한 실행의 브랜치 | `gh run list` | 모두 seokjin push | 브랜치 조건 의심 |
| GitHub 변수의 역할이 있는지 | `aws iam get-role` (07) | NoSuchEntity | 원인 1 확정 |
| 01 역할 허용 조건 | `aws iam get-role` (01) | main만 | 원인 2 확정 |
| 1·2 고친 뒤 재실행 | `gh run rerun` | **같은 에러** | 조건이 아직 안 맞음 → sub 형식 확인 |
| 저장소 sub 형식 | `gh api .../oidc/customization/sub` | 숫자 ID 형식 사용 | 원인 3 확정 |
| 적용 후 역할 조건 | `aws iam get-role` | main·seokjin × 두 형식 = 4개 | 의도대로 |
| 재실행 | `gh run rerun` | 이미지 빌드·push 3개 성공 | OIDC 해결 |

## 확인하지 못한 것 / 남은 문제
- CI 마지막 단계 "CD 레포 이미지 태그 갱신"이 실패: 저장소 Secret `CD_REPO_TOKEN`이 없음. OIDC와는 별개이고, CD 레포에 쓰기 권한이 있는 PAT가 필요하다.
- 라우트 테이블 표기 차이(plan에만 보임)는 그대로 둠.

## 아직 정하지 않은 것
- main에 합친 뒤 `github_extra_branches`에서 seokjin 제거 (그때 apply 1번).
