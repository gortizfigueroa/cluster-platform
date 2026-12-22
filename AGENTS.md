# AGENTS.md

Platform repository for the live `pck-cputeag` Kubernetes cluster (Infomaniak KaaS). It owns the shared infrastructure and the deployment configuration of every registered application. It was extracted from `gortizfigueroa/gortiz-portfolio`, which now only builds its image and requests a release here.

Changes here can take down production websites. When unsure whether an action reaches the cluster, stop and ask.

## Layout

- `registry/applications.yaml`: the trusted binding of each application to its source repository, ref, image repository, manifests, and public checks
- `clusters/pck-cputeag/apps/<app>/`: per-application manifests, applied by application releases
- `clusters/pck-cputeag/{bootstrap,infrastructure,networking}/`: shared Cilium, cert-manager, and Gateway configuration
- `scripts/`: release validation, deployment, reconciliation, and kubeconfig handling
- `docs/`: operator runbooks
- `openspec/specs/`: normative requirements

## Validation

These are the same checks CI runs (Python 3.12). They are local and safe to run:

```bash
python3 -m pip install -r requirements.txt
python3 -m unittest discover -s tests -v
python3 scripts/validate_repository.py
```

`validate_repository.py` checks syntax only, not Kubernetes schemas. Passing does not mean the cluster will accept a manifest.

## Do not run without explicit instruction

- `scripts/deploy_application.py`, `scripts/reconcile-infrastructure.sh`, and `scripts/kaas-ip-filter.py`. Even with `DRY_RUN=true`, the first two change the KaaS IP allowlist and fetch cluster-admin credentials.
- `scripts/{fetch,install,store}-kubeconfig.sh`
- `gh workflow run` for any release, dry-run, or reconcile workflow
- Mutating `kubectl`, `helm`, or `openstack` commands, and any DNS change

Commands in `docs/` are operator procedures, and some are kept only as historical evidence. Do not execute them just because they are documented.

## How changes reach the cluster

- Merging to `main` deploys nothing by itself, but every workflow checks out `main`, so merged manifests go live with the next release or reconciliation.
- `release-application.yml` applies one application's namespace, Service, Deployment, and routes. It must never touch shared infrastructure.
- `reconcile-infrastructure.yml` applies the Cilium ConfigMap, ClusterIssuers, shared namespaces, and Gateway. It defaults to dry-run; a live run also restarts Cilium.
- `cilium-gateway-rbac.yaml`, `cilium-gatewayclass.yaml`, and the cert-manager `values.yaml` are not applied by any workflow. See `docs/public-gateway.md`.

## Rules

- Never commit, print, or pass as command arguments any kubeconfig, token, or private key. Barbican secret references are not secret.
- Temporary credentials live outside the checkout and must be removed on success and failure. Preserve the cleanup paths when editing scripts.
- Deploy images by `sha256` digest only. The all-zero digest in `deployment.yaml` is an intentional placeholder; do not replace it.
- Releases use only platform-owned configuration. Never check out application code or accept application-supplied scripts or manifests.
- Application Services stay `ClusterIP`. Public traffic goes through the one shared Gateway, with no NodePorts, extra load balancers, or catch-all routes.
- Never delete or recreate the `public-web` Gateway or its generated LoadBalancer Service: the public IP can be lost.
- Keep the `portfolio-gateway` field manager for shared resources, despite its name. Renaming it breaks server-side apply ownership.
- Keep the Cilium ConfigMap a narrow patch. KaaS owns the rest; do not run an upstream Cilium Helm upgrade.

## Making changes

- **Release inputs:** application repositories dispatch `release-application.yml` directly, so renaming the file or its inputs breaks them. Keep the inputs of `dry-run-application.yml` in sync.
- **Registry fields:** update `validate_release.py`, `deploy_application.py`, and the tests together.
- **Deployments:** the release renderer replaces only the first `image:` line. Multi-container Deployments need a change to `deploy_application.py`.
- **Hostnames:** these span the registry, the application's HTTPRoutes and redirects, the Gateway listeners and certificates, and DNS. Reconcile shared infrastructure before releasing the application.
- **Behaviour:** check the relevant spec in `openspec/specs/` first. Propose changes to requirements through `openspec/changes/`, and update the affected runbook in the same change.
