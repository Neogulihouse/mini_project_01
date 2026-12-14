#!/usr/bin/env bash
# Secrets Manager의 RDS 접속 정보를 읽어 쿠버네티스 Secret(rds-secret)을 만든다 (자료 04).
# 사용: REGION=ap-southeast-2 SECRET_NAME=ai-cp2-11-coin-alert/rds ./scripts/create-rds-secret.sh
set -euo pipefail
REGION="${REGION:-ap-southeast-2}"
SECRET_NAME="${SECRET_NAME:?SECRET_NAME 환경변수를 넣으세요 (terraform output rds_secret_name)}"
NS=ai-cp2-11

json=$(aws secretsmanager get-secret-value --region "$REGION" --secret-id "$SECRET_NAME" --query SecretString --output text)
kubectl create namespace "$NS" --dry-run=client -o yaml | kubectl apply -f -
kubectl -n "$NS" create secret generic rds-secret \
  --from-literal=DB_HOST="$(echo "$json" | python3 -c 'import json,sys;print(json.load(sys.stdin)["DB_HOST"])')" \
  --from-literal=DB_PORT=3306 \
  --from-literal=DB_USER="$(echo "$json" | python3 -c 'import json,sys;print(json.load(sys.stdin)["DB_USER"])')" \
  --from-literal=DB_PASSWORD="$(echo "$json" | python3 -c 'import json,sys;print(json.load(sys.stdin)["DB_PASSWORD"])')" \
  --from-literal=DB_NAME=coin_alert \
  --dry-run=client -o yaml | kubectl apply -f -
echo "rds-secret 생성/갱신 완료"
