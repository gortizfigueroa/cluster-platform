#!/usr/bin/env bash
# Reconcile shared Kubernetes manifests with the existing field manager.
set -euo pipefail
umask 077

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd)"
cd "$REPO_ROOT"

dry_run="${DRY_RUN:-true}"
if [[ "$dry_run" != "true" && "$dry_run" != "false" ]]; then
  printf 'DRY_RUN must be true or false\n' >&2
  exit 2
fi

workdir="$(mktemp -d "${RUNNER_TEMP:-/tmp}/infrastructure-reconcile.XXXXXX")"
runner_ip=""
fetched_dir=""
cleanup() {
  status=$?
  set +e
  if [[ -n "$runner_ip" ]]; then
    if ! scripts/kaas-ip-filter.py remove "$runner_ip"; then
      printf 'Failed to remove temporary runner IP filter: %s\n' "$runner_ip" >&2
      status=1
    fi
  fi
  if [[ -n "$fetched_dir" ]]; then
    rm -rf "$fetched_dir"
  fi
  rm -rf "$workdir"
  exit "$status"
}
trap cleanup EXIT

runner_ip="${KAAS_RUNNER_IP:-}"
if [[ -z "$runner_ip" ]]; then
  runner_ip="$(curl -fsS https://api.ipify.org)"
fi
scripts/kaas-ip-filter.py add "$runner_ip" >/dev/null

fetched="$(scripts/fetch-kubeconfig.sh)"
fetched_dir="$(dirname -- "$fetched")"
export KUBECONFIG="$workdir/kubeconfig"
mv "$fetched" "$KUBECONFIG"
rm -rf "$fetched_dir"
fetched_dir=""
chmod 600 "$KUBECONFIG"

for attempt in {1..24}; do
  if kubectl get --raw=/version --request-timeout=5s >/dev/null 2>&1; then
    break
  fi
  sleep 5
done
kubectl get --raw=/version --request-timeout=10s >/dev/null

dry_run_args=()
if [[ "$dry_run" == "true" ]]; then
  dry_run_args=(--dry-run=server)
fi

apply_shared() {
  kubectl apply --server-side --field-manager=portfolio-gateway \
    "${dry_run_args[@]}" -f "$1"
}

apply_shared clusters/pck-cputeag/bootstrap/cilium-gateway-configmap.yaml
if [[ "$dry_run" == "false" ]]; then
  kubectl -n kube-system rollout restart deployment/cilium-operator
  kubectl -n kube-system rollout status deployment/cilium-operator --timeout=240s
  kubectl -n kube-system rollout restart daemonset/cilium
  kubectl -n kube-system rollout status daemonset/cilium --timeout=360s
fi

apply_shared clusters/pck-cputeag/infrastructure/cert-manager/cluster-issuers.yaml
apply_shared clusters/pck-cputeag/networking/namespaces.yaml
apply_shared clusters/pck-cputeag/networking/gateway.yaml

if [[ "$dry_run" == "false" ]]; then
  kubectl -n networking wait --for=condition=Accepted gateway/public-web --timeout=180s
  kubectl -n networking wait --for=condition=Programmed gateway/public-web --timeout=180s
  kubectl wait --for=condition=Ready clusterissuer/letsencrypt-staging --timeout=180s
  kubectl wait --for=condition=Ready clusterissuer/letsencrypt-production --timeout=180s
fi
