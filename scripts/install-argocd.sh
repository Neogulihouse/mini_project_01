#!/usr/bin/env bash
# ArgoCD 설치 후 Application 3개를 등록한다 (자료 04·05).
set -euo pipefail
kubectl create namespace argocd --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -n argocd -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml
kubectl -n argocd rollout status deploy/argocd-server --timeout=300s
kubectl apply -f devops_tf_k8s_cd/argocd/application.yaml
kubectl apply -f devops_tf_k8s_cd/argocd/metrics-server-application.yaml
kubectl apply -f devops_tf_k8s_cd/argocd/monitoring-application.yaml
echo "ArgoCD 설치와 Application 등록 완료"
