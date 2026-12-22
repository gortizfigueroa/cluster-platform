# Proposal

## Why

The new Infomaniak VPS will host a remote-triggered automation agent that processes external content and performs resource-intensive builds, but it currently has no dedicated runtime user, no host firewall, and no swap. A secure baseline is needed before installing the agent stack so that a compromised worker has limited host privileges and administrative access remains recoverable.

## What Changes

- Accept the existing Ubuntu 26.04 LTS installation as the supported host baseline.
- Create a dedicated, unprivileged `agent` runtime account without sudo or Docker-group access; retain `ubuntu` as the administrative account.
- Preserve public-key-only SSH authentication and define safe administrative access to the runtime account without placing private keys on the VPS.
- Configure UFW to allow established SSH administration and outbound agent traffic while denying other inbound traffic by default, with lockout-prevention checks.
- Add a persistent 4 GiB swapfile to reduce build and headless-browser out-of-memory risk on the 2 GiB host.
- Add an operator runbook and verification procedure for the baseline during implementation.

## Capabilities

### New Capabilities

- `agent-vps-baseline`: Secure host identity, administrative access, inbound network policy, and memory headroom for the remote automation agent VPS.

### Modified Capabilities

None.

## Impact

- Affects the VPS's local user accounts, SSH authorized-key handling, UFW configuration, swapfile, and `/etc/fstab` during implementation.
- Adds platform OpenSpec artifacts and an agent VPS operator runbook; no secrets or private keys will be stored in the repository.
- Does not change Kubernetes resources, application registrations, GitHub workflows, DNS, the shared Gateway, or the protected application release path.
- Enabling the firewall and changing persistent host configuration require live operator execution, fresh-connection verification, and explicit confirmation before any action that could interrupt SSH access.
