# Proposal

## Why

The secured VPS still lacks the runtimes and orchestration layer needed to execute coding work. A headless Orca server with a supported OpenCode 2 worker, isolated container builds, and repository-scoped Git access is needed before remote job ingestion can be implemented without expanding the host or cluster privilege boundaries.

## What Changes

- Install checksum-verified Orca server and OpenCode 2 releases, Node.js LTS, core development utilities, and headless Chromium/Playwright tooling.
- Install and verify rootless Podman for `agent`, without Docker Engine, sudo access, or Docker-group membership.
- Create protected runtime directories and a root-controlled environment file with no secret values in this phase.
- Run Orca as a lingering `agent` user service bound only to loopback, with supervised restart, bounded terminal memory, manual agent permissions, and on-demand pairing rather than pairing credentials in service logs.
- Enable desktop/IDE and mobile access through SSH forwarding, with outbound Orca Relay only as an explicitly selected alternative; do not expose a public Orca port or change UFW.
- Create the public `gortizfigueroa/gortiz-lab` application sandbox and authorize a dedicated SSH deploy key only for that repository, then verify GitHub authentication without granting write access to `cluster-platform`.
- Add operator procedures and verification evidence for installation, pairing, rootless builds, credential handling, rollback, and public-repository hygiene.
- Leave OpenRouter authentication, Telegram ingestion, autonomous job dispatch, application manifests, image publication workflows, and cluster onboarding to later phases.

## Capabilities

### New Capabilities

- `agent-orchestration-runtime`: Secure self-hosted Orca orchestration, supported coding-worker execution, rootless builds, remote client access, and repository-scoped source-control identity on the agent VPS.

### Modified Capabilities

None.

## Impact

- Adds system packages and pinned tools under `/opt`, runtime state under `/srv/agent`, protected environment configuration under `/etc/agent`, and a per-user Orca service for `agent`.
- Uses the existing unprivileged `agent` account and its existing UID/GID mappings; enables user lingering but does not add sudo rules, change SSH server settings, or open inbound firewall ports.
- Creates one public GitHub repository, `gortizfigueroa/gortiz-lab`, and one repository-scoped SSH deploy key during implementation. Public code, logs, issues, and artifacts must never contain secrets or private context.
- Adds platform documentation and OpenSpec artifacts but does not register `gortiz-lab` as a cluster application or change the protected release path.
- Does not install or use archived Roo Code or the removed Zoo Code CLI; the supported worker is OpenCode 2.
