#!/usr/bin/env python3
"""CI 쪽 인프라 스크립트 (Windows cmd / Mac / Linux 공통).

레포 폴더에서 실행한다.
  python scripts/infra.py check         필요한 프로그램·AWS 로그인·tfvars 확인
  python scripts/infra.py github-ids    terraform.tfvars에 넣을 GitHub 숫자 ID 출력 (gh 필요)
  python scripts/infra.py apply         terraform init → plan → apply (+ kubeconfig 연결)
  python scripts/infra.py output        주요 출력값 보기
  python scripts/infra.py github-vars   GitHub Actions 변수·Secret 등록
                                        (AWS_REGION, AWS_ROLE_ARN, ECR_*, CD_REPOSITORY, CI_ENABLED + CD_REPOSITORY_TOKEN)
  python scripts/infra.py destroy       쿠버네티스 쪽(ALB 등) 먼저 정리 → terraform destroy

⚠ 12/16 24:00 전에 반드시 destroy. ALB는 쿠버네티스가 만든 것이라 terraform이 모르므로,
  Ingress를 먼저 지워 ALB가 사라진 뒤에 terraform destroy를 해야 VPC 삭제가 막히지 않는다.
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]          # 레포 루트
INFRA = ROOT / "terraform"
APP_NAMESPACE = "ai-cp2-07"
ARGO_APPS = ["ai-cp2-07-monitoring", "ai-cp2-07"]


# ─────────────────────────────
# 공통
# ─────────────────────────────
def log(msg: str) -> None:
    print(f"[infra] {msg}", flush=True)


def exe(name: str, required: bool = True) -> str | None:
    path = shutil.which(name)
    if not path and required:
        sys.exit(f"[ERROR] '{name}' 명령을 찾을 수 없어요. 설치하고 PATH에 넣어 주세요.")
    return path


def run(args: list[str], check: bool = True, capture: bool = False, input_text: str | None = None,
        cwd: Path | None = None) -> subprocess.CompletedProcess:
    args = [exe(args[0]) or args[0], *args[1:]]
    return subprocess.run(args, check=check, cwd=cwd, input=input_text, text=True,
                          encoding="utf-8", errors="replace",
                          stdout=subprocess.PIPE if capture else None,
                          stderr=subprocess.PIPE if capture else None)


def tf(*args: str, capture: bool = False, check: bool = True) -> subprocess.CompletedProcess:
    return run(["terraform", f"-chdir={INFRA}", *args], capture=capture, check=check)


def tf_outputs() -> dict:
    r = tf("output", "-json", capture=True, check=False)
    if r.returncode != 0 or not r.stdout.strip():
        return {}
    return {k: v.get("value") for k, v in json.loads(r.stdout).items()}


def need_tfvars() -> None:
    if not (INFRA / "terraform.tfvars").is_file():
        sys.exit("[ERROR] terraform/terraform.tfvars가 없어요.\n"
                 "        terraform/terraform.tfvars.example을 복사해서 terraform.tfvars로 만들고 값을 채우세요.")


def aws_identity() -> dict:
    r = run(["aws", "sts", "get-caller-identity", "--output", "json"], capture=True, check=False)
    if r.returncode != 0:
        sys.exit("[ERROR] AWS 로그인이 안 돼 있어요. aws configure (또는 aws sso login) 후 다시 실행하세요.\n"
                 + (r.stderr or "").strip())
    return json.loads(r.stdout)


def kubeconfig(outputs: dict) -> bool:
    region, cluster = outputs.get("aws_region"), outputs.get("cluster_name")
    if not (region and cluster):
        return False
    r = run(["aws", "eks", "update-kubeconfig", "--region", region, "--name", cluster], capture=True, check=False)
    return r.returncode == 0


# ─────────────────────────────
# 명령
# ─────────────────────────────
def cmd_check(_args) -> None:
    for name in ["terraform", "aws", "kubectl", "python"]:
        log(f"{name:10s} {'OK  ' + exe(name, required=False) if exe(name, required=False) else '없음'}")
    for name in ["gh", "docker"]:
        log(f"{name:10s} {'OK  ' + exe(name, required=False) if exe(name, required=False) else '없음 (선택)'}")
    ident = aws_identity()
    log(f"AWS 계정 {ident['Account']} / {ident['Arn']}")
    need_tfvars()
    log("terraform/terraform.tfvars 있음")
    r = run(["aws", "iam", "list-open-id-connect-providers", "--output", "json"], capture=True, check=False)
    if r.returncode == 0 and "token.actions.githubusercontent.com" in r.stdout:
        log("이 AWS 계정에 GitHub OIDC provider가 이미 있어요 → terraform.tfvars에서 create_github_oidc_provider = false")
    else:
        log("GitHub OIDC provider 없음 → create_github_oidc_provider = true (처음 한 번 생성)")


def cmd_github_ids(args) -> None:
    exe("gh")
    owner, repo = args.owner, args.repo
    owner_type = run(["gh", "api", f"users/{owner}", "--jq", ".type"], capture=True).stdout.strip()
    owner_path = f"orgs/{owner}" if owner_type == "Organization" else f"users/{owner}"
    owner_id = run(["gh", "api", owner_path, "--jq", ".id"], capture=True).stdout.strip()
    repo_id = run(["gh", "api", f"repos/{owner}/{repo}", "--jq", ".id"], capture=True).stdout.strip()
    print(f'github_owner_id      = "{owner_id}"')
    print(f'github_repository_id = "{repo_id}"')


def cmd_apply(args) -> None:
    need_tfvars()
    ident = aws_identity()
    log(f"AWS 계정 {ident['Account']}에 만듭니다 (EKS·RDS·NAT은 켜져 있는 동안 요금이 나와요)")
    tf("init", "-input=false")
    tf("fmt", "-recursive")
    tf("validate")
    plan = str(INFRA / "tfplan")
    tf("plan", "-input=false", f"-out={plan}")
    if not args.yes:
        if input("위 계획대로 만들까요? (yes 입력): ").strip() != "yes":
            sys.exit("[infra] 취소했어요.")
    started = time.time()
    tf("apply", "-input=false", plan)
    Path(plan).unlink(missing_ok=True)
    log(f"apply 완료 ({(time.time() - started) / 60:.1f}분)")
    out = tf_outputs()
    if kubeconfig(out):
        log(f"kubectl 연결 완료: {out['cluster_name']}")
    cmd_output(args)
    log("다음: python scripts/infra.py github-vars  →  CD 레포(옆 폴더 mini_project_01_cd)에서 python scripts/cd.py bootstrap")


def cmd_output(_args) -> None:
    out = tf_outputs()
    if not out:
        sys.exit("[ERROR] terraform 출력이 없어요. 먼저 apply 하세요.")
    for key in ["aws_region", "aws_account_id", "cluster_name", "rds_endpoint", "rds_db_name",
                "github_actions_ci_role_arn", "kubeconfig_command"]:
        print(f"{key:28s} {out.get(key)}")
    for app, url in (out.get("ecr_repository_urls") or {}).items():
        print(f"{'ecr ' + app:28s} {url}")


def cmd_github_vars(args) -> None:
    exe("gh")
    out = tf_outputs()
    role = out.get("github_actions_ci_role_arn")
    if not role:
        sys.exit("[ERROR] CI Role이 없어요. terraform.tfvars의 enable_github_actions_ci = true 확인 후 apply.")
    names = out.get("ecr_repository_names") or {}
    values = {
        "AWS_REGION": out["aws_region"],
        "AWS_ROLE_ARN": role,
        "ECR_WEB_REPOSITORY": names["web"],
        "ECR_WAS_REPOSITORY": names["was"],
        "ECR_COLLECTOR_REPOSITORY": names["collector"],
        # CI가 이미지 태그를 커밋할 CD 레포 (Argo CD가 보는 레포)
        "CD_REPOSITORY": args.cd_repo,
        # 이 값이 true일 때만 GitHub Actions가 이미지를 빌드해서 ECR에 올린다
        "CI_ENABLED": "true",
    }
    repo = args.repo or run(["gh", "repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"],
                            capture=True, cwd=ROOT).stdout.strip()
    for key, value in values.items():
        run(["gh", "variable", "set", key, "--repo", repo, "--body", value])
        log(f"{repo}  {key} = {value}")
    # CD 레포 쓰기용 PAT → CI 레포의 Secret (화면에 안 보이게 입력받음)
    token = os.environ.get("CD_REPOSITORY_TOKEN") or getpass.getpass(
        f"{args.cd_repo}에 쓰기 권한이 있는 GitHub PAT (입력해도 안 보여요, 건너뛰려면 Enter): ")
    if token:
        run(["gh", "secret", "set", "CD_REPOSITORY_TOKEN", "--repo", repo], input_text=token)
        log(f"{repo}  Secret CD_REPOSITORY_TOKEN 등록")
    else:
        log("CD_REPOSITORY_TOKEN을 건너뛰었어요. 나중에: gh secret set CD_REPOSITORY_TOKEN --repo " + repo)
    log("등록 완료. 인프라를 지운 뒤에는 CI_ENABLED를 false로 바꾸세요: "
        f"gh variable set CI_ENABLED --repo {repo} --body false")


def cmd_destroy(args) -> None:
    need_tfvars()
    aws_identity()
    out = tf_outputs()
    if not args.yes:
        print("⚠ EKS·RDS·VPC·ECR(이미지 포함)이 모두 삭제됩니다. DB 데이터도 사라집니다.")
        if input("정말 지울까요? (destroy 입력): ").strip() != "destroy":
            sys.exit("[infra] 취소했어요.")

    # 1) 쿠버네티스가 만든 ALB부터 정리 (terraform이 모르는 리소스라 남아 있으면 VPC 삭제가 막힘)
    if exe("kubectl", required=False) and kubeconfig(out) and \
            run(["kubectl", "cluster-info"], capture=True, check=False).returncode == 0:
        region = out.get("aws_region")
        host = run(["kubectl", "get", "ingress", "public-alb", "-n", APP_NAMESPACE, "-o",
                    "jsonpath={.status.loadBalancer.ingress[0].hostname}"], capture=True, check=False).stdout.strip()
        alb_arn = ""
        if host and region:
            alb_arn = run(["aws", "elbv2", "describe-load-balancers", "--region", region, "--query",
                           f"LoadBalancers[?DNSName=='{host}'].LoadBalancerArn | [0]", "--output", "text"],
                          capture=True, check=False).stdout.strip()
            alb_arn = "" if alb_arn in ("None", "") else alb_arn
        # Argo CD가 다시 만들지 않게 Application부터 지운다
        for app in ARGO_APPS:
            run(["kubectl", "delete", "application", app, "-n", "argocd", "--ignore-not-found",
                 "--wait=true", "--timeout=10m"], check=False)
        run(["kubectl", "delete", "ingress", "public-alb", "-n", APP_NAMESPACE, "--ignore-not-found",
             "--wait=true", "--timeout=10m"], check=False)
        if alb_arn:
            log("ALB 삭제를 기다리는 중...")
            run(["aws", "elbv2", "wait", "load-balancers-deleted", "--region", region,
                 "--load-balancer-arns", alb_arn], check=False)
        for ns in [APP_NAMESPACE, "monitoring", "argocd"]:
            run(["kubectl", "delete", "namespace", ns, "--ignore-not-found", "--wait=true", "--timeout=10m"],
                check=False)
        run(["kubectl", "delete", "ingressclass", "alb", "--ignore-not-found"], check=False)
        run(["kubectl", "delete", "ingressclassparams", "alb", "--ignore-not-found"], check=False)
    else:
        log("클러스터에 연결할 수 없어 쿠버네티스 정리는 건너뜁니다 (이미 지워졌거나 만든 적 없음)")

    # 2) terraform destroy
    tf("init", "-input=false")
    tf("destroy", "-auto-approve", "-input=false")
    log("destroy 완료. AWS 콘솔에서 EKS·RDS·NAT Gateway·ALB·EIP가 남아 있지 않은지 확인하세요.")


def main() -> None:
    ap = argparse.ArgumentParser(description="CI 쪽 인프라 스크립트 (terraform)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check").set_defaults(func=cmd_check)
    p = sub.add_parser("github-ids")
    p.add_argument("--owner", default="Neogulihouse")
    p.add_argument("--repo", default="mini_project_01")
    p.set_defaults(func=cmd_github_ids)
    p = sub.add_parser("apply")
    p.add_argument("--yes", action="store_true", help="확인 질문 없이 진행")
    p.set_defaults(func=cmd_apply)
    sub.add_parser("output").set_defaults(func=cmd_output)
    p = sub.add_parser("github-vars")
    p.add_argument("--repo", help="CI 레포 OWNER/REPO (비우면 지금 폴더의 저장소)")
    p.add_argument("--cd-repo", default="Neogulihouse/mini_project_01_cd", help="CD 레포 OWNER/REPO")
    p.set_defaults(func=cmd_github_vars)
    p = sub.add_parser("destroy")
    p.add_argument("--yes", action="store_true", help="확인 질문 없이 진행")
    p.set_defaults(func=cmd_destroy)
    args = ap.parse_args()
    try:
        args.func(args)
    except subprocess.CalledProcessError as e:
        sys.exit(f"[ERROR] 명령 실패 (코드 {e.returncode}): {' '.join(map(str, e.cmd))}")


if __name__ == "__main__":
    main()
