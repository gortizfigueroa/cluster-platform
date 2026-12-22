# Kubernetes deployment and rollback

## Release flow

The portfolio workflow runs secret-free checks for pull requests. A trusted push to its `main` branch builds and publishes `ghcr.io/gortizfigueroa/gortiz-portfolio:<commit-sha>` and requests a platform release. The platform `release-application.yml` workflow validates the registered release metadata, then:

1. Records the previous running image digest.
2. Detects the runner's outbound IP and temporarily adds only that host to the KaaS apiserver IP filter.
3. Fetches the kubeconfig from Barbican into a private temporary directory.
4. Applies the namespace and ClusterIP Service, renders the Deployment with the validated digest, and applies it. It also reconciles the `.com` and `.es` portfolio HTTPRoutes and HTTP redirects, not the shared Gateway or controllers.
5. Waits up to 180 seconds for rollout, verifies HTTP 200 through a localhost port-forward, and requires trusted HTTPS 200, expected portfolio HTML, `/og-image.png`, and the CV PDF through `guillermo-ortiz.com`, `www.guillermo-ortiz.com`, `guillermoortiz.es`, and `www.guillermoortiz.es`.
6. Removes the temporary runner IP filter and credential directory whether the job succeeds or fails. Existing filters are preserved, and a filter-cleanup failure fails the job.

The all-zero digest in `clusters/pck-cputeag/apps/portfolio/deployment.yaml` is a placeholder and is never used by CI.

## Public endpoint

The portfolio Service remains `ClusterIP`. A shared Cilium Gateway in `networking` exposes it through one Infomaniak load balancer at `195.15.193.131`:

- `https://guillermo-ortiz.com`
- `https://www.guillermo-ortiz.com`
- `https://guillermoortiz.es`
- `https://www.guillermoortiz.es`

The `.es` production site is served by Kubernetes. The runbook's **`.es` production cutover (active)** section records the fresh Infomaniak exports, old-TTL waiting gate, single-worker go/no-go, staging and production certificate evidence, actual recovery timeline, and rollback verification. Azure remains only a time-limited rollback destination while its custom-domain bindings and certificates remain valid; it is not the active provider. Gateway bootstrap, Cilium ownership, TLS, DNS, troubleshooting, and route rollback are documented in [the public gateway runbook](public-gateway.md).

## GHCR visibility

The repository being public does not automatically make its GHCR package public. After the first workflow run, configure the package's visibility and verify anonymous access from a logged-out container client:

```bash
docker logout ghcr.io
docker pull ghcr.io/gortizfigueroa/gortiz-portfolio:COMMIT_SHA
```

If anonymous pull is not desired, create a Kubernetes `imagePullSecret` and configure the pod's `imagePullSecrets` instead; do not commit registry credentials.

## Manual verification

```bash
kubectl --context pck-cputeag-admin@pck-cputeag -n portfolio get pods
kubectl --context pck-cputeag-admin@pck-cputeag -n portfolio get svc portfolio
kubectl --context pck-cputeag-admin@pck-cputeag -n portfolio \
  port-forward --address 127.0.0.1 svc/portfolio 18080:80
```

In another terminal:

```bash
curl -f http://127.0.0.1:18080/
curl -f https://guillermo-ortiz.com/
curl -f https://www.guillermo-ortiz.com/
curl -f https://guillermoortiz.es/
curl -f https://www.guillermoortiz.es/
```

Stop port-forward with Ctrl-C. The public checks exercise the same ClusterIP Service through the shared Gateway.

## Rollback the public test route

To withdraw only the `.com` application route without changing mail or the shared load balancer:

```bash
kubectl --context pck-cputeag-admin@pck-cputeag -n portfolio \
  delete httproute portfolio-com
curl --insecure -o /dev/null -w '%{http_code}\n' https://guillermo-ortiz.com/
```

The expected response is `404`. The separate HTTP redirect may still return `302` without exposing the application. Restore it with:

```bash
kubectl --context pck-cputeag-admin@pck-cputeag apply \
  -f clusters/pck-cputeag/apps/portfolio/portfolio-httproute.yaml
curl -f https://guillermo-ortiz.com/
```

Do not delete the shared Gateway or its generated LoadBalancer Service during this rollback: that can release or change the public IP. Mail DNS and the `.es` site are unaffected. Full troubleshooting is in [the public gateway runbook](public-gateway.md).

## Rollback to a previous image digest

Record the currently running image before a manual deployment:

```bash
PREVIOUS_IMAGE="$(kubectl --context pck-cputeag-admin@pck-cputeag \
  -n portfolio get deployment portfolio \
  -o jsonpath='{.spec.template.spec.containers[?(@.name=="portfolio")].image}')"
printf '%s\n' "$PREVIOUS_IMAGE"
```

The value must have the form `ghcr.io/gortizfigueroa/gortiz-portfolio@sha256:...`. To restore it after a failed or unhealthy release:

```bash
kubectl --context pck-cputeag-admin@pck-cputeag -n portfolio \
  set image deployment/portfolio portfolio="$PREVIOUS_IMAGE"
kubectl --context pck-cputeag-admin@pck-cputeag -n portfolio \
  rollout status deployment/portfolio --timeout=180s
```

Then repeat the port-forward and public HTTPS checks. If no previous image was recorded, select a known-good digest from the GHCR package or the workflow logs and assign it to `PREVIOUS_IMAGE` before running the same commands. Rolling back the app does not change the Barbican secret reference or the shared Gateway/IP.
