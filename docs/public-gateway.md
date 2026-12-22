# Public Gateway

This runbook covers the shared Cilium Gateway, the `guillermo-ortiz.com` public test, and the completed `guillermoortiz.es` cutover. The live `.es` website is served by Kubernetes through the shared Gateway; Azure Static Web Apps is retained only as a time-limited rollback destination while its bindings and certificates remain valid. Registrar settings and mail-service configuration remain outside scope; their DNS records must be preserved.

> **Current ownership boundary:** Ordinary application route changes are made only by the platform `release-application.yml` workflow. The `portfolio-gateway` server-side field manager is reserved for shared infrastructure. The historical commands below are retained as audit evidence; do not use them for ordinary application route changes. Route, listener, certificate, and DNS changes require a separately reviewed platform change.

## Cilium ownership model

Cilium is managed by KaaS, but its public API exposes no Cilium settings. The owner explicitly chose an IaC-owned ConfigMap patch instead of waiting for a provider-supported configuration path.

`clusters/pck-cputeag/bootstrap/cilium-gateway-configmap.yaml` manages only the fields required by Cilium's Gateway/Envoy configuration:

```yaml
data:
  enable-gateway-api: "true"
  enable-envoy-config: "true"
  bpf-lb-algorithm-annotation: "true"
  bpf-lb-sock-hostns-only: "true"
```

Apply it with the dedicated `portfolio-gateway` server-side field manager. If an existing Helm-owned field must change value, first verify the exact diff and then add `--force-conflicts` to take ownership only of the fields in this narrow patch. Do not replace the full ConfigMap and do not run an upstream Cilium Helm upgrade. KaaS reconciliation or upgrades may overwrite these fields; detect and reapply the patch if that happens. If this becomes a maintenance burden, evaluate the provider-supported alternative.

## Cilium activation

Directly enabling the ConfigMap field does not render the Helm chart's companion resources. The repository therefore also contains:

- `clusters/pck-cputeag/bootstrap/cilium-gateway-rbac.yaml`: additive operator permissions and binding, leaving the KaaS-managed ClusterRole untouched.
- `clusters/pck-cputeag/bootstrap/cilium-gatewayclass.yaml`: the `cilium` GatewayClass using `io.cilium/gateway-controller`.
- The Cilium `v1.20.5` `CiliumEnvoyConfig` CRD, installed from `pkg/k8s/apis/cilium.io/client/crds/v2/ciliumenvoyconfigs.yaml` in the upstream Cilium repository.

Apply the ConfigMap patch and companion resources with the same `portfolio-gateway` field manager, then perform controlled restarts:

```bash
kubectl --context "$KUBE_CONTEXT" apply --server-side \
  --field-manager=portfolio-gateway \
  -f clusters/pck-cputeag/bootstrap/cilium-gateway-configmap.yaml
kubectl --context "$KUBE_CONTEXT" apply --server-side \
  --field-manager=portfolio-gateway \
  -f clusters/pck-cputeag/bootstrap/cilium-gateway-rbac.yaml
kubectl --context "$KUBE_CONTEXT" apply --server-side \
  --field-manager=portfolio-gateway \
  -f clusters/pck-cputeag/bootstrap/cilium-gatewayclass.yaml
kubectl --context "$KUBE_CONTEXT" apply --server-side \
  --field-manager=portfolio-gateway \
  -f https://raw.githubusercontent.com/cilium/cilium/v1.20.5/pkg/k8s/apis/cilium.io/client/crds/v2/ciliumenvoyconfigs.yaml

kubectl --context "$KUBE_CONTEXT" -n kube-system rollout restart deployment/cilium-operator
kubectl --context "$KUBE_CONTEXT" -n kube-system rollout status deployment/cilium-operator --timeout=240s
kubectl --context "$KUBE_CONTEXT" -n kube-system rollout restart daemonset/cilium
kubectl --context "$KUBE_CONTEXT" -n kube-system rollout status daemonset/cilium --timeout=360s
```

The expected result is `enable-gateway-api=true`, healthy Cilium/Envoy workloads, `cilium` GatewayClass `Accepted=True`, no operator `level=error` entries, and no change to the portfolio ClusterIP Service.

## Gateway API CRDs

Install the Standard `v1.6.3` resources required by Cilium 1.20 before starting cert-manager. Do not substitute a newer unverified bundle.

```bash
version=v1.6.3
base="https://raw.githubusercontent.com/kubernetes-sigs/gateway-api/${version}/config/crd/standard"
resources=(gatewayclasses gateways httproutes referencegrants grpcroutes backendtlspolicies tlsroutes)

for resource in "${resources[@]}"; do
  kubectl --context "$KUBE_CONTEXT" apply \
    --server-side \
    --field-manager=portfolio-gateway \
    -f "${base}/gateway.networking.k8s.io_${resource}.yaml"
  kubectl --context "$KUBE_CONTEXT" wait \
    --for=condition=Established \
    "crd/${resource}.gateway.networking.k8s.io" \
    --timeout=120s
done
```

The CRDs were installed successfully on 2026-12-21, including `gatewayclasses`, `gateways`, `httproutes`, and `referencegrants`.

## Observed baseline

- Kubernetes: `v1.37.2`
- Cilium: `v1.20.5`
- `kube-proxy-replacement=true`
- `enable-l7-proxy=true`
- `enable-gateway-api` was unset before the patch
- The portfolio Service is `portfolio/portfolio` of type `ClusterIP`
- No Gateway API CRDs or public application LoadBalancer Services existed initially

The effective pre-change ConfigMap was saved outside the repository at:

```text
/tmp/opencode/gortiz-portfolio/cilium-config-pre-gateway-20261221T160251Z.yaml
```

Keep this backup until the change and rollback review are complete. It is provider state, not an IaC source file.

## Patch validation and application

Use the administrator context explicitly:

```bash
export KUBE_CONTEXT=pck-cputeag-admin@pck-cputeag

kubectl --context "$KUBE_CONTEXT" apply \
  --server-side \
  --field-manager=portfolio-gateway \
  --dry-run=server \
  -f clusters/pck-cputeag/bootstrap/cilium-gateway-configmap.yaml
```

The dry-run must preserve every existing data field and add only the required Gateway/Envoy settings above. After review, task 2.1 applies the same manifest without `--dry-run=server` and performs controlled restarts.

To detect later drift:

```bash
kubectl --context "$KUBE_CONTEXT" -n kube-system \
  get configmap cilium-config \
  -o jsonpath='{.data.enable-gateway-api}{"\n"}'
```

The expected value is `true`. An empty or different value means the patch is absent and must be investigated before public routing is trusted. After reviewing the diff, reapply the repository patch with `--force-conflicts` to reclaim only the fields managed here, then verify Cilium/Envoy health again.

## cert-manager installation

The pinned installation is cert-manager `v1.22.0`, which supports and is tested against Kubernetes 1.37. Its values are versioned in `clusters/pck-cputeag/infrastructure/cert-manager/values.yaml` and enable CRDs plus `config.gatewayAPI.enabled=true`; Prometheus is disabled to keep the worker lightweight.

```bash
helm upgrade --install cert-manager \
  oci://quay.io/jetstack/charts/cert-manager \
  --version v1.22.0 \
  --namespace cert-manager \
  --create-namespace \
  --kube-context "$KUBE_CONTEXT" \
  --values clusters/pck-cputeag/infrastructure/cert-manager/values.yaml \
  --wait \
  --timeout 5m
```

The startup API check creates a temporary Job and removes it after success. Successful installation is confirmed by `STATUS: deployed`, Ready controller/webhook/CA-injector workloads, a `Job completed` event for `cert-manager-startupapicheck`, and this controller log:

```text
enabling the sig-network Gateway API certificate-shim and HTTP-01 solver
```

The clean installation completed on 2026-12-21 with all three workloads Ready, the startup Job completed, and Gateway integration initialized. Memory PSI on the replacement worker was zero at verification time.

## ACME ClusterIssuers

`clusters/pck-cputeag/infrastructure/cert-manager/cluster-issuers.yaml` defines two account-specific issuers, both using the `gatewayHTTPRoute` HTTP-01 solver:

| Name | ACME directory | Account Secret |
|---|---|---|
| `letsencrypt-staging` | `https://acme-staging-v02.api.letsencrypt.org/directory` | `letsencrypt-staging-account` |
| `letsencrypt-production` | `https://acme-v02.api.letsencrypt.org/directory` | `letsencrypt-production-account` |

```bash
kubectl --context "$KUBE_CONTEXT" apply \
  --server-side --field-manager=portfolio-gateway \
  -f clusters/pck-cputeag/infrastructure/cert-manager/cluster-issuers.yaml
kubectl --context "$KUBE_CONTEXT" wait --for=condition=Ready \
  clusterissuer/letsencrypt-staging --timeout=180s
kubectl --context "$KUBE_CONTEXT" wait --for=condition=Ready \
  clusterissuer/letsencrypt-production --timeout=180s
```

Both issuers registered successfully and reported `Ready=True` on 2026-12-21. Account private keys remain in the named Kubernetes Secrets and are never printed by this runbook.

## Shared Gateway and address

`clusters/pck-cputeag/networking/namespaces.yaml` creates/labels `networking` and `cert-manager` with `gateway.networking/access: public-web`. `clusters/pck-cputeag/apps/portfolio/namespace.yaml` owns the equivalent label on `portfolio` and is reconciled by application releases. `clusters/pck-cputeag/networking/gateway.yaml` declares the shared HTTP Gateway; only explicitly labelled namespaces can attach routes.

```bash
kubectl --context "$KUBE_CONTEXT" apply \
  --server-side --field-manager=portfolio-gateway \
  -f clusters/pck-cputeag/networking/namespaces.yaml
kubectl --context "$KUBE_CONTEXT" apply \
  --server-side --field-manager=portfolio-gateway \
  -f clusters/pck-cputeag/networking/gateway.yaml
kubectl --context "$KUBE_CONTEXT" -n networking get gateway public-web
kubectl --context "$KUBE_CONTEXT" -n networking get service cilium-gateway-public-web
```

The shared Gateway is `Accepted=True` and `Programmed=True`. Its single public address is:

```text
195.15.193.131
```

The generated Service is `networking/cilium-gateway-public-web` of type `LoadBalancer`. The portfolio Service remains `portfolio/portfolio` of type `ClusterIP`; there is no application-owned public load balancer.

## Portfolio HTTPRoute and direct-IP verification

`clusters/pck-cputeag/apps/portfolio/portfolio-httproute.yaml` attaches `guillermo-ortiz.com` and `www.guillermo-ortiz.com` to the shared Gateway and forwards `/` to the existing ClusterIP Service.

```bash
kubectl --context "$KUBE_CONTEXT" apply \
  --server-side --field-manager=portfolio-gateway \
  -f clusters/pck-cputeag/apps/portfolio/portfolio-httproute.yaml

ip=195.15.193.131
curl --fail -H 'Host: guillermo-ortiz.com' "http://$ip/"
curl --fail -H 'Host: www.guillermo-ortiz.com' "http://$ip/"
curl -o /dev/null -w '%{http_code}\n' -H 'Host: unknown.example' "http://$ip/"
```

Both named hosts return HTTP 200 and the portfolio HTML. An unknown host returns HTTP 404 rather than reaching the portfolio. The HTTPRoute reports `Accepted=True` and `ResolvedRefs=True`, and the portfolio Service remains ClusterIP.

## `.com` web DNS records

In Infomaniak Manager, open **Domains → guillermo-ortiz.com → DNS Zone** and add only these records through **Simple Mode**:

| Type | Source | Target/value | TTL |
|---|---|---|---|
| `A` | Leave blank for the apex | `195.15.193.131` | `3600` |
| `CNAME` | `www` | `guillermo-ortiz.com.` | `3600` |

Do not add AAAA and do not modify MX, SPF, DKIM, `autoconfig`, or `autodiscover`. Do not change any `.es` record. After saving, both Infomaniak authoritative servers must return the new web records before ACME HTTP-01 can succeed.

The records were saved and verified on 2026-12-21: both nameservers return `195.15.193.131` for the apex and `guillermo-ortiz.com.` for `www`, no AAAA exists, and every mail record remains byte-for-byte equivalent to the export. Both `.es` URLs returned HTTP 200 with valid TLS after the change.

## Staged certificate validation

The shared Gateway in `clusters/pck-cputeag/networking/gateway.yaml` currently annotates `cert-manager.io/cluster-issuer` and defines two HTTPS listeners, one for each `.com` hostname. Both listeners reference the same staging Secret so cert-manager creates one SAN certificate.

```bash
kubectl --context "$KUBE_CONTEXT" apply \
  --server-side --field-manager=portfolio-gateway \
  -f clusters/pck-cputeag/networking/gateway.yaml
kubectl --context "$KUBE_CONTEXT" -n networking get certificate guillermo-ortiz-com-staging-tls
```

Staging validation succeeded: temporary ACME solver HTTPRoutes attached, `guillermo-ortiz-com-staging-tls` became `Ready=True` with both DNS names, both HTTPS listeners reported `ResolvedRefs=True`, and both HTTPS URLs returned the portfolio with the staging certificate. Browser trust is validated separately with the production certificate.

## Production certificate and redirects

The Gateway now uses `letsencrypt-production` and the production Secret `guillermo-ortiz-com-tls`. `clusters/pck-cputeag/apps/portfolio/portfolio-httproute.yaml` attaches application traffic only to the two HTTPS listeners, while `clusters/pck-cputeag/apps/portfolio/portfolio-http-redirect.yaml` attaches the HTTP listener and redirects normal requests to the same hostname over HTTPS. More-specific ACME challenge routes take precedence during issuance and renewal.

```bash
kubectl --context "$KUBE_CONTEXT" apply \
  --server-side --field-manager=portfolio-gateway \
  -f clusters/pck-cputeag/networking/gateway.yaml
kubectl --context "$KUBE_CONTEXT" apply \
  --server-side --field-manager=portfolio-gateway \
  -f clusters/pck-cputeag/apps/portfolio/portfolio-httproute.yaml
kubectl --context "$KUBE_CONTEXT" apply \
  --server-side --field-manager=portfolio-gateway \
  -f clusters/pck-cputeag/apps/portfolio/portfolio-http-redirect.yaml
```

Production validation succeeded: `guillermo-ortiz-com-tls` is `Ready=True` with both SANs, both HTTPS hostnames return the portfolio with trusted certificates, both HTTP hostnames return a same-host `302` HTTPS redirect, and `/og-image.png` plus the CV PDF return HTTP 200.

## Staging cleanup and secret audit

After production issuance, remove only the temporary staging Certificate and Secret. Keep `letsencrypt-staging` available for future validation and keep the production Secret untouched.

```bash
kubectl --context "$KUBE_CONTEXT" -n networking \
  delete certificate guillermo-ortiz-com-staging-tls --ignore-not-found
kubectl --context "$KUBE_CONTEXT" -n networking \
  delete secret guillermo-ortiz-com-staging-tls --ignore-not-found
kubectl --context "$KUBE_CONTEXT" -n networking get secret guillermo-ortiz-com-tls
```

The staging cleanup completed successfully. `guillermo-ortiz-com-tls` remains a `kubernetes.io/tls` Secret in `networking`, both production HTTPS URLs still return 200, and no certificate, ACME, or OpenSSH private-key material was found in the repository or operational output files.

## `.es` production cutover (active)

The `.es` site is now served by Kubernetes through the shared Gateway. This section records the reviewed preflight and cutover procedure plus the actual implementation evidence. Do not repeat the DNS destination steps during ordinary deployments; use them only for a deliberate recovery or migration.

### Preflight evidence and scope

Operational evidence is stored outside the repository at:

```bash
export KUBE_CONTEXT=pck-cputeag-admin@pck-cputeag
export EVIDENCE=/tmp/opencode/gortiz-portfolio/point-es-domain-to-kubernetes
```

The fresh Infomaniak Manager exports are `$EVIDENCE/guillermoortiz.es.infomaniak-zone.txt` and `$EVIDENCE/guillermo-ortiz.com.infomaniak-zone.txt`. The older Azure DNS exports are not rollback inputs. Direct authoritative answers for the known comparison set, Kubernetes state, Azure bindings, certificate expiry, HTTP results, capacity review, and the owner's explicit go/no-go are recorded in the same directory.

Both Azure custom-domain bindings were `Ready` during preflight. The presented certificates expire on 2027-05-03 for `www.guillermoortiz.es` and 2027-06-06 for `guillermoortiz.es`. Azure managed-certificate renewal requires the domain to resolve to Azure, so this is an immediate, time-limited rollback destination, not an indefinite guarantee.

The two `.es` web records were lowered from TTL 3600 to 300 without changing their values. `$EVIDENCE/ttl-wait.json` records the conservative waiting gate. Verify it before starting:

```bash
python3 - <<'PY'
import json, os
from datetime import datetime, timezone
with open(os.environ['EVIDENCE'] + '/ttl-wait.json') as f:
    gate = json.load(f)
not_before = datetime.fromisoformat(gate['doNotCutOverBeforeUTC'].replace('Z', '+00:00'))
now = datetime.now(timezone.utc)
print(f'now={now.isoformat()} doNotCutOverBefore={not_before.isoformat()}')
if now < not_before:
    raise SystemExit('Old-TTL waiting period is still active; do not change web destinations')
PY
```

Only these values may change in Infomaniak Manager:

| Record | Fresh-export rollback value (observed assertions) | Cutover value |
|---|---|---|
| apex `A` | `20.101.2.157` | `195.15.193.131` |
| `www` `CNAME` | `green-stone-00367b903.3.azurestaticapps.net.` | `guillermoortiz.es.` |

The observed rollback values are assertions only. If a fresh export differs, stop. Actual rollback always uses the fresh export. Preserve MX, SPF, DKIM, the `_bf3wivu9esaeu64f2xotol9ftyncgbu` verification TXT, `autoconfig`, and `autodiscover`; do not add AAAA or CAA. Compare both authoritative servers (`ns11.infomaniak.ch` and `ns12.infomaniak.ch`) and the fresh exports after every edit.

### Health budget and execution

The owner accepted the single-worker risk and a **15-minute health-attempt budget**, not a guaranteed 15-minute total outage. Clients resolving to the cluster can lose ordinary HTTP and HTTPS until routing and production TLS are ready. After an abort, cached cluster responses can extend unavailability by up to the applicable TTL (300 seconds after this reduction) plus operational delay. The only exception is an explicit owner decision to decline rollback and continue cluster diagnosis; record that decision, root cause, and actual elapsed recovery time without claiming the budget was met.

1. Immediately before the first DNS edit, record UTC time in `$EVIDENCE/cutover-started.txt`. Change only the two records in the table, then verify both authoritative servers and non-web parity. Any blocking mismatch triggers the abort path below.
2. Create the isolated staging Certificate. Keep the Gateway annotation at `letsencrypt-production` so the `.com` Certificate is not rewritten:

   ```bash
   kubectl --context "$KUBE_CONTEXT" apply -f - <<'YAML'
   apiVersion: cert-manager.io/v1
   kind: Certificate
   metadata:
     name: guillermoortiz-es-staging-tls
     namespace: networking
     annotations:
       acme.cert-manager.io/http01-parentrefkind: Gateway
       acme.cert-manager.io/http01-parentrefname: public-web
   spec:
     secretName: guillermoortiz-es-staging-tls
     issuerRef:
       name: letsencrypt-staging
       kind: ClusterIssuer
       group: cert-manager.io
     dnsNames:
       - guillermoortiz.es
       - www.guillermoortiz.es
   YAML
   ```

   Within at most five minutes or the remaining overall budget, verify the solver HTTPRoute attaches and staging is Ready with both DNS names. Do not delete staging yet.
3. Apply the production listeners and wait at most five minutes for the production Certificate, then at most two minutes for listener health, always within the remaining overall budget:

   ```bash
   kubectl --context "$KUBE_CONTEXT" apply \
     --server-side --field-manager=portfolio-gateway \
     -f clusters/pck-cputeag/networking/gateway.yaml
   kubectl --context "$KUBE_CONTEXT" -n networking \
     get certificate guillermoortiz-es-tls
   kubectl --context "$KUBE_CONTEXT" -n networking \
     wait --for=condition=Ready certificate/guillermoortiz-es-tls --timeout=5m
   kubectl --context "$KUBE_CONTEXT" -n networking get gateway public-web -o yaml
   ```

4. Apply the `.es` routes and complete the health gate before the original 15-minute deadline:

   ```bash
   kubectl --context "$KUBE_CONTEXT" apply \
     --server-side --field-manager=portfolio-gateway \
     -f clusters/pck-cputeag/apps/portfolio/portfolio-es-httproute.yaml
   kubectl --context "$KUBE_CONTEXT" apply \
     --server-side --field-manager=portfolio-gateway \
     -f clusters/pck-cputeag/apps/portfolio/portfolio-es-http-redirect.yaml

   for host in guillermoortiz.es www.guillermoortiz.es guillermo-ortiz.com www.guillermo-ortiz.com; do
     curl -fsS "https://$host/" | grep -q 'Guillermo Ortiz Portfolio - Head of Engineering'
     curl -fsS -o /dev/null "https://$host/og-image.png"
     curl -fsS -o /dev/null "https://$host/Guillermo%20Ortiz%20-%20CV%202025_eng.pdf"
   done
   for host in guillermoortiz.es www.guillermoortiz.es; do
     curl -sS -o /dev/null -w '%{http_code} %{redirect_url}\n' "http://$host/"
   done
   ```

   Both redirect results must be `302` to HTTPS on the same hostname. Also verify trusted certificate SANs, listener/Route conditions, unknown-host rejection, and unchanged `.com` health.
5. Only after all production checks pass, remove staging and audit output for private-key material:

   ```bash
   kubectl --context "$KUBE_CONTEXT" -n networking \
     delete certificate guillermoortiz-es-staging-tls
   kubectl --context "$KUBE_CONTEXT" -n networking \
     delete secret guillermoortiz-es-staging-tls
   kubectl --context "$KUBE_CONTEXT" -n networking \
     get certificate guillermoortiz-es-tls guillermo-ortiz-com-tls
   ```

### Abort path during initial cutover

On a blocking error, any bounded wait expiry, or the 15-minute deadline, skip all remaining success steps. Do not troubleshoot while the failed cluster is the public destination.

1. Immediately initiate reconciliation shutdown, without collecting diagnostics or waiting for descendants. Delete the standalone staging Certificate if present. If production listeners were applied, remove only those listeners; removing them prevents certificate-shim from recreating the production Certificate:

   ```bash
   kubectl --context "$KUBE_CONTEXT" -n networking \
     delete certificate guillermoortiz-es-staging-tls --ignore-not-found

   listeners="$(kubectl --context "$KUBE_CONTEXT" -n networking get gateway public-web \
     -o jsonpath='{.spec.listeners[3].name}/{.spec.listeners[4].name}')"
   if [[ "$listeners" == 'https-es-apex/https-es-www' ]]; then
     kubectl --context "$KUBE_CONTEXT" -n networking patch gateway public-web --type=json \
       -p='[{"op":"remove","path":"/spec/listeners/4"},{"op":"remove","path":"/spec/listeners/3"}]'
   elif [[ "$listeners" == *https-es* ]]; then
     printf 'Unexpected listener order; remove only .es listeners with a reviewed patch\n' >&2
     exit 1
   fi
   ```

2. Immediately restore the two `.es` records from the fresh export in Infomaniak Manager. Do not wait for Kubernetes cleanup first. Verify both authoritative servers, account for cached cluster TTLs, and confirm both `.es` URLs serve Azure within the recorded binding/certificate validity window. Do not declare recovery before applicable cached responses expire.
3. With DNS restoration underway, collect remaining non-secret diagnostics from cert-manager logs/events and aborted resources. Verify both `.es` listeners are absent and both `.es` Certificate objects are `NotFound`. If the production Certificate remains after listener removal, delete it manually. Observe another Gateway reconciliation and confirm it is not recreated; then verify its ACME/solver descendants are gone. Keep `.es` TLS Secrets secured and every `.com` resource unchanged. Cleanup and diagnostics must never delay DNS restoration.

### Actual recovery and rollback evidence

The first aborted attempt restored the fresh-export Azure values with TTL 300, verified both authoritative servers and non-web parity, waited the 300-second cache tail, and confirmed both `.es` URLs served Azure with valid certificates while `.com` remained healthy. This actual TTL-safe recovery is the rollback exercise; the owner explicitly declined another DNS flip, so no redundant drill was performed. Azure bindings still report `Ready`, and the recorded certificate expiry dates remain 2027-05-03 (`www`) and 2027-06-06 (apex).

A later watcher incorrectly waited for a new solver HTTPRoute even though staging became Ready in two seconds by reusing a valid ACME order. The owner explicitly directed continued cluster diagnosis without rollback. Recovery reused the already valid production Let's Encrypt SAN certificate, applied the production listeners and `.es` routes, and verified all four HTTPS hosts, required assets, same-host redirects, and unknown-host rejection. Final public health was established at approximately `2026-12-22T12:01:32Z`, outside the 15-minute budget under that recorded owner exception. Staging Certificate/Secret cleanup completed after production verification, and no private-key material was found.

Trusted deployment [51053428453](https://github.com/gortizfigueroa/gortiz-portfolio/actions/runs/51053428453) subsequently passed the localhost port-forward check and trusted HTTPS/HTML/asset checks through all four hostnames. Final verification left DNS on Kubernetes and did not change or reissue the production Certificate or Secret. Operational evidence is in `$EVIDENCE/staging-diagnosis-and-recovery.md`, `$EVIDENCE/abort-recovery-summary.md`, and `$EVIDENCE/trusted-deploy-verification-summary.txt`.

For a future rollback during the recorded Azure validity window, restore only the fresh-export values and use the authoritative/TTL/client verification sequence above. After that window, treat Azure recovery as a separate custom-domain revalidation/reissuance operation.

## LoadBalancer cost and IP lifecycle

Cilium creates a LoadBalancer Service for the shared Gateway. Infomaniak bills the resulting public load balancer and public IP. Keep one shared Gateway/LoadBalancer for all application routes.

Do not delete the generated Service during ordinary application rollback: deleting it also deletes the billable load balancer/public IP, and a replacement may receive a different address. Removing a test HTTPRoute does not release the shared address.

## Routine operations

Use these read-only checks after deployments and after any Cilium or KaaS upgrade:

```bash
kubectl --context "$KUBE_CONTEXT" -n networking get gateway public-web
kubectl --context "$KUBE_CONTEXT" -n networking get service cilium-gateway-public-web
kubectl --context "$KUBE_CONTEXT" -n networking get certificate guillermo-ortiz-com-tls guillermoortiz-es-tls
kubectl --context "$KUBE_CONTEXT" -n portfolio get httproute
curl -f https://guillermo-ortiz.com/
curl -f https://www.guillermo-ortiz.com/
curl -f https://guillermoortiz.es/
curl -f https://www.guillermoortiz.es/
```

The expected state is one Gateway address, `Accepted=True`, `Programmed=True`, valid listener references, production Certificates with both SANs per domain, and HTTP 200 from all four hostnames. Platform application releases reconcile the four `.com`/`.es` application and redirect HTTPRoutes; they do not reinstall shared controllers.

## Cilium drift reapplication

If the drift check shows that KaaS reset a required value, first compare the effective ConfigMap with the repository backup and `clusters/pck-cputeag/bootstrap/cilium-gateway-configmap.yaml`. Reapply only the reviewed fields:

```bash
kubectl --context "$KUBE_CONTEXT" apply \
  --server-side --field-manager=portfolio-gateway --force-conflicts \
  -f clusters/pck-cputeag/bootstrap/cilium-gateway-configmap.yaml
kubectl --context "$KUBE_CONTEXT" -n kube-system rollout restart deployment/cilium-operator
kubectl --context "$KUBE_CONTEXT" -n kube-system rollout status deployment/cilium-operator --timeout=240s
kubectl --context "$KUBE_CONTEXT" -n kube-system rollout restart daemonset/cilium
kubectl --context "$KUBE_CONTEXT" -n kube-system rollout status daemonset/cilium --timeout=360s
```

Recheck `enable-gateway-api`, `enable-envoy-config`, the GatewayClass, and public HTTPS before treating the entry point as healthy.

## Troubleshooting

| Symptom | Investigation |
|---|---|
| Gateway has no address | Check the `cilium` GatewayClass, `networking/cilium-gateway-public-web`, Cilium operator logs, and OpenStack cloud-controller logs. |
| Empty reply or connection reset | Verify `enable-envoy-config=true`, required socket-LB settings, `networking/cilium-gateway-public-web` CiliumEnvoyConfig, and Cilium/Envoy health. |
| `404` instead of portfolio | Check both hostnames, HTTPRoute parent conditions, the `gateway.networking/access=public-web` namespace label, and listener attachment. |
| Certificate does not become Ready | Check apex/www DNS on both Infomaniak servers, public port 80, solver HTTPRoutes, `kubectl describe certificate`, Orders, and Challenges. |
| HTTPS works only after a Secret change | Wait for Envoy to receive the new configuration and confirm listener `ResolvedRefs=True` before retrying. |
| Public behavior changes after KaaS reconciliation | Run the Cilium drift check and reapply only the repository-owned fields as documented above. |

## `.com` routing rollback

Withdraw only the portfolio application route, leaving the shared Gateway/IP, production certificate, mail DNS, and `.es` untouched:

```bash
kubectl --context "$KUBE_CONTEXT" -n portfolio delete httproute portfolio-com
ip=195.15.193.131
curl --insecure -o /dev/null -w '%{http_code}\n' "https://guillermo-ortiz.com/"
```

The expected result is `404`. The independent HTTP redirect route may still return `302`; that does not expose the application. Restore the application route and verify HTTPS 200:

```bash
kubectl --context "$KUBE_CONTEXT" apply -f clusters/pck-cputeag/apps/portfolio/portfolio-httproute.yaml
curl --fail "https://guillermo-ortiz.com/"
```

Do not delete `networking/cilium-gateway-public-web` during rollback. If the entire test is being decommissioned, remove only the apex A and `www` CNAME records after removing the route; never remove MX, SPF, DKIM, `autoconfig`, or `autodiscover`.

## Safety boundaries

- Do not add NodePort or host-network exposure.
- Do not change `guillermoortiz.es` DNS outside the reviewed cutover procedure, and do not delete its Azure Static Web App rollback resource.
- Do not change `.com` MX, SPF, DKIM, `autoconfig`, or `autodiscover`.
- Keep certificate and ACME private keys only in Kubernetes Secrets, never in this repository or deployment logs.

## Acceptance results (2026-12-22)

The final `.com`/`.es` integrated acceptance suite passed with Kubernetes as the active `.es` provider:

| Check | Result |
|---|---|
| `.es` HTTPS and assets | `guillermoortiz.es` and `www.guillermoortiz.es` return trusted HTTP 200 with expected portfolio HTML, `/og-image.png`, and the CV PDF from `195.15.193.131` |
| `.com` HTTPS and assets | `guillermo-ortiz.com` and `www.guillermo-ortiz.com` retain trusted HTTP 200 with expected portfolio HTML and both representative assets |
| HTTP-to-HTTPS redirects | All four hostnames return same-host `302` HTTPS redirects; Envoy includes the default `:443` port in the Location URL |
| Unknown host | `unknown.example` returns HTTP 404 and is not routed to the portfolio |
| Final DNS | Both authoritative servers return `.es` apex `A 195.15.193.131` and `www CNAME guillermoortiz.es.` with TTL restored to 3600; `.com` destinations are unchanged |
| Mail and verification DNS | Compared MX, SPF, DKIM, verification TXT, `autoconfig`, `autodiscover`, NS, and other known non-web values match the fresh baselines on both authoritative servers; no AAAA or CAA was introduced |
| Gateway and listeners | Gateway is `Accepted=True` and `Programmed=True` at one address; all four HTTPS listeners are `ResolvedRefs=True` |
| Certificates | Production `guillermoortiz-es-tls` and `guillermo-ortiz-com-tls` are `Ready=True` with the correct Let's Encrypt issuer and both SANs per domain |
| Application routes | All four `.com`/`.es` application and redirect HTTPRoutes are `Accepted=True` and `ResolvedRefs=True` |
| Shared exposure | Exactly one `LoadBalancer`, `networking/cilium-gateway-public-web`, at `195.15.193.131`; no NodePort Services; portfolio remains `ClusterIP` |
| Staging and secret audit | Staging Certificate/Secret and ACME solver resources are absent; no private-key PEM material was found in the repository or operational output |
| Azure rollback evidence | The actual first abort restored fresh-export values, passed authoritative/non-web checks, and returned both `.es` URLs to trusted Azure HTTPS after the 300-second TTL; bindings remain `Ready` and rollback is time-limited by binding/certificate validity |
| Trusted CI deployment | Run `51053428453` passed localhost port-forward plus trusted HTTPS, expected HTML, `/og-image.png`, and CV checks through all four public hostnames |
| Final certificate stability | Final verification caused no production `.es` Certificate or Secret change and left no `.es` Orders or Challenges |
| Historical `.com` route rollback | Deleting only `portfolio-com` produced HTTPS 404 on both `.com` names; restoring it returned both to HTTP 200 while the shared IP, mail DNS, and `.es` site remained healthy |

Machine-readable and command-output evidence is saved in `$EVIDENCE/final-acceptance.txt`, `dns-final-acceptance.json`, `ttl-restoration-verification.json`, and the final Gateway/Certificate/Route/Service JSON files.
