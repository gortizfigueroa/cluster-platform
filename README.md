# cluster-platform

Platform repository for the `pck-cputeag` shared cluster infrastructure and governed application deployments.

The default branch is `main`. Application releases use the `production` environment; shared infrastructure reconciliation uses the approval-protected `infrastructure` environment.

Branch protection requires pull-request review for non-administrators. Repository administrators are exempt from that review requirement so the owner can manage the initial platform setup; linear history is required, and force pushes and branch deletion remain disabled.

## Operations

- Application releases: `.github/workflows/release-application.yml`
- Protected server-side dry-run: `.github/workflows/dry-run-application.yml` (requires `infrastructure` approval)
- Shared infrastructure reconciliation: `.github/workflows/reconcile-infrastructure.yml`
- Runbooks: [deployment](docs/deployment.md), [public gateway](docs/public-gateway.md), and [credential rotation](docs/rotation.md)
