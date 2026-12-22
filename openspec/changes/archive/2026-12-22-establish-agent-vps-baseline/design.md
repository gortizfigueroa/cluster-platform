# Design

## Context

See `proposal.md` for motivation and `specs/agent-vps-baseline/spec.md` for the behavior contract.

The read-only preflight found Ubuntu 26.04 LTS, 2 vCPUs, 1.9 GiB RAM, 36 GiB free disk, no swap, inactive UFW, and no `agent` account. SSH already allows public-key authentication and disables password and keyboard-interactive authentication. The `ubuntu` account has passwordless sudo for setup. Only SSH listens publicly. Administrative SSH uses a private key stored outside this checkout and a host public key pinned outside the repository after explicit TOFU approval.

## Goals / Non-Goals

**Goals:**

- Make host setup repeatable through a documented, idempotent operator procedure.
- Separate root-capable administration from the future externally triggered runtime.
- Preserve verified SSH recovery while introducing a default-deny host firewall.
- Add memory headroom before Docker, builds, and browser tooling are installed.

**Non-Goals:**

- Reinstalling or replacing the VPS, changing its provider firewall, or reducing the existing `ubuntu` account's privileges.
- Installing agent runtimes, Docker, Telegram integration, credentials, or GitHub access.
- Adding configuration-management infrastructure for a single initial host.
- Changing Kubernetes, GitHub workflows, application configuration, DNS, or cluster credentials.

## Decisions

### Keep the installed Ubuntu release

Use Ubuntu 26.04 LTS and validate each later runtime against it. Reinstalling Ubuntu 24.04 would destroy the current host merely to match an older planning assumption, without a demonstrated compatibility need.

### Use an unprivileged runtime with no direct SSH initially

Create `agent` as a regular user with a home directory, a locked password, no sudo rule, and no supplementary administrative or root-equivalent groups. Perform administration through `ubuntu`, using `sudo -iu agent` when an operator needs a runtime-user shell. Do not create `agent` SSH authorized keys in this phase.

Copying the existing administrative public key to `agent` would provide convenient direct login but adds an unnecessary access path before a need exists. It can be added later without changing the privilege boundary. Granting full sudo or Docker-group membership was rejected because either would undermine the runtime isolation decision.

### Preserve SSH rather than rewriting it

Do not edit or restart the SSH service when its effective configuration already satisfies public-key-only authentication. Verify the effective settings instead. Continue using strict host-key checking, the pinned host key, `BatchMode`, and the explicitly selected local identity file. Record only public fingerprints and key paths in operational notes, never private key contents.

### Enable UFW only after other baseline changes

Use UFW with outbound traffic allowed, inbound traffic denied by default, and TCP port 22 explicitly allowed for both IPv4 and IPv6. Leave Infomaniak's provider firewall untouched. Activate UFW after creating the runtime account and swap so the riskiest operation is isolated and last.

Retain a root-capable administrative SSH session during activation. Before enabling UFW, inspect its IPv6 setting and existing rules, stage the SSH allowance, and confirm the active SSH port from `sshd -T`. After activation, test independent fresh connections over both configured address families where available. If verification fails, use the retained session to restore the prior inactive firewall state and report the exact error.

Using only the provider firewall was rejected because it would leave the host without defense in depth and would move all recovery control into the cloud control plane.

### Add a dedicated persistent swapfile

Create a new 4 GiB root-owned swapfile with mode `0600`, enable it, and add one persistent swap entry to `/etc/fstab`. First verify that no swap or conflicting backing file already exists; never overwrite an existing file. Back up `/etc/fstab` before editing and make the operation idempotent.

A swapfile avoids repartitioning a provider-managed root disk. It is a backstop for short memory peaks, not a replacement for monitoring or a future RAM upgrade. Validate persistence through the mount configuration now and through actual swap activation after the next routine reboot; an unplanned reboot is not part of this phase.

### Use an operator runbook for this single-host bootstrap

Document the procedure and verification evidence in `docs/agent-vps.md` during implementation. Do not introduce Ansible or another configuration-management dependency for one initial VPS. Reassess if more agent hosts need repeatable management.

## Risks / Trade-offs

- **Initial host-key trust was established by TOFU rather than provider verification** → Pin the accepted public host key outside the repository, require strict checking, and investigate any future host-key change before reconnecting.
- **A firewall mistake could lock out SSH** → Stage port 22 first, preserve the administrative session, activate UFW last, verify a fresh connection, and restore the prior state immediately on failure.
- **The 2 GiB host can still exhaust memory during concurrent builds** → Add swap before installing workloads, then enforce job concurrency and timeout limits in later phases.
- **Swap can increase latency and disk writes** → Treat it as emergency headroom and monitor sustained swapping rather than sizing workloads around it.
- **Passwordless sudo on `ubuntu` remains a high-value administrative path** → Keep its private key outside the VPS and repository, restrict its use to administration, and consider separate administrative hardening later.
- **Future Docker access can silently defeat the unprivileged boundary** → Do not add `agent` to the `docker` group; select and review rootless build isolation in the runtime phase.
- **An incomplete rollback could remove later agent data** → Roll back only resources created by this phase, and never remove the `agent` account automatically after later phases have stored workspaces or credentials in it.

## Migration Plan

1. Re-run and record the read-only preflight; stop if the approved OS, SSH port, user, or resource assumptions have changed unexpectedly.
2. Back up the persistent files that will be edited and record current firewall and swap state without collecting private keys or credentials.
3. Create and verify the unprivileged `agent` identity; leave SSH server configuration unchanged.
4. Create, enable, and verify the protected persistent swapfile.
5. Stage and verify UFW rules, obtain explicit confirmation for live firewall activation, then enable UFW while retaining the administrative session.
6. Verify fresh SSH connectivity and all phase checks. Report PASS or FAIL with exact stderr and stop before later phases on any unrecovered failure.
7. If activation fails, disable UFW from the retained session and restore the prior state. If swap setup fails, remove only the new swap entry and backing file after disabling that swapfile. Do not roll back unrelated host state.
