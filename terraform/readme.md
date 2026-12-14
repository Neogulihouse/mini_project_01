# terraform/ — AWS 인프라 (CI 레포)

`mini_project_01`은 수업의 `devops_tf_k8s_ci`와 같은 **CI 레포**다. 앱 코드, 그 앱이 올라갈 인프라(이 폴더), CI 워크플로가 있다.
쿠버네티스에 무엇을 띄울지는 옆 폴더의 **CD 레포 `mini_project_01_cd`**에 있다.

```
AI_data_engineer_workspace\
├── mini_project_01\      CI 레포: dashboard·detector·collector, terraform\, scripts\infra.py, .github\workflows\ci.yml
└── mini_project_01_cd\   CD 레포: k8s\, argocd\, monitoring\, scripts\cd.py
```

## 만드는 것 (시드니 ap-southeast-2, 이름 앞부분 ai-cp2-01-eks-auto)
| 파일 | 내용 |
|---|---|
| `05_vpc.tf` | VPC 10.0.0.0/16, AZ a·c, public(ALB·NAT) / app(노드) / db(RDS) 서브넷 각 2개, NAT 1개 |
| `06_iam.tf` | EKS 클러스터 Role, Auto Mode 노드 Role (ECR pull) |
| `07_logging.tf` | EKS 컨트롤 플레인 로그 → CloudWatch 7일 |
| `08_eks.tf` | EKS Auto Mode, metrics-server(HPA용), 팀원 관리자 추가 |
| `09_security.tf` | RDS 보안그룹: EKS 클러스터에서 오는 3306만 |
| `10_ecr.tf` | ECR 3개: dashboard, detector, collector |
| `11_rds.tf` | MySQL 8.0 Single-AZ, DB `coin_alert`, 비밀번호는 Secrets Manager |
| `12_github_oidc.tf` | GitHub Actions가 키 없이 ECR push (이 레포 main 브랜치만) |
| `13_outputs.tf` | 스크립트가 읽는 값 |

## CI 흐름 (`.github/workflows/ci.yml`)
```
push(main) → validate(terraform·Python·이미지 헬스체크)
           → build-and-push(OIDC → ECR, dashboard·detector·collector)
           → update-cd(PAT로 CD 레포 chooiie66/mini_project_01_cd의 k8s/overlays/dev 태그 커밋) → Argo CD 자동 배포
```
워크플로 파일은 `github/`에 있다. GitHub는 `.github/`만 읽으므로 처음 한 번 옮긴다: `xcopy github .github\ /E /I`

## 실행 순서 (mini_project_01 폴더에서)
```
copy terraform\terraform.tfvars.example terraform\terraform.tfvars     (값 확인)
python scripts\infra.py check          AWS 로그인·도구·OIDC provider 확인
python scripts\infra.py apply          약 15~20분
python scripts\infra.py github-vars    GitHub 변수 + CD_REPO_TOKEN(PAT) 등록
```
그다음은 CD 레포 `mini_project_01_cd/readme.md`.

## 지우기 (⚠ 12/16 24:00 전, apply 한 사람이)
```
python scripts\infra.py destroy
gh variable set CI_ENABLED --repo Neogulihouse/mini_project_01 --body false
```

## 알아 둘 점
- `terraform.tfvars`, `*.tfstate`는 git에 안 올린다. 이미 올라가 있던 빈 `terraform.tfvars`는 `git rm --cached terraform/terraform.tfvars` 필요.
- GitHub OIDC provider는 AWS 계정당 1개. 이미 있으면 `create_github_oidc_provider = false`.
- PAT(`CD_REPO_TOKEN`)는 CD 레포(`chooiie66/mini_project_01_cd`)에 Contents 쓰기 권한만 있으면 된다 (fine-grained 토큰 권장).
