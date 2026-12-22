# Tasks

## 1. Preflight and operator runbook

- [x] 1.1 Re-run the read-only VPS preflight and record the approved Ubuntu release, resources, effective SSH settings, users, swap, firewall, and public listeners; verify there is no unexpected drift and preserve the exact stderr from any failed check.
- [x] 1.2 Create `docs/agent-vps.md` with secure pinned-host-key SSH access, the approved baseline, identity/swap/firewall procedures, rollback steps, and a PASS/FAIL evidence template; verify the runbook contains no private keys, tokens, passwords, kubeconfigs, or other secret values.

## 2. Unprivileged runtime identity

- [x] 2.1 Create the locked-password, regular `agent` account with a home directory and no direct SSH keys, sudo rules, or root-equivalent groups; verify `id agent`, locked password status, failed sudo authorization, successful `sudo -iu agent` administration from `ubuntu`, and absence of an `agent` SSH authorized-keys file.
- [x] 2.2 Record the identity procedure and verification evidence in `docs/agent-vps.md`; verify the documented commands reproduce the expected privilege boundary without changing SSH server configuration.

## 3. Persistent swap

- [x] 3.1 Back up `/etc/fstab`, create and enable a new root-owned 4 GiB swapfile only after confirming no conflicting swap or backing file exists, add its persistent entry idempotently, and document the results; verify mode `0600`, 4 GiB active swap, `free -h`, `swapon --show`, and mount-configuration validation without rebooting the VPS.

## 4. Host firewall and SSH recovery

- [x] 4.1 While UFW is still inactive, preserve its prior state, configure outbound allow and inbound deny defaults, ensure IPv6 support, and stage TCP port 22 for IPv4 and IPv6; verify `sshd -T` still reports port 22 and inspect the staged rules before activation.
- [x] 4.2 Obtain explicit owner confirmation immediately before live firewall activation, retain a root-capable administrative session, enable UFW, and update the runbook with the outcome; verify active rules plus fresh strict-host-key public-key SSH connections over IPv4 and IPv6, or restore the prior inactive state through the retained session and report exact stderr.
- [x] 4.3 Document the firewall rollback and post-reboot SSH/swap checks in `docs/agent-vps.md`; verify an operator can follow them without credentials embedded in the repository or command arguments.

## 5. Phase acceptance

- [x] 5.1 Run the complete Phase 1 verification set (`uname -a`, runtime identity and sudo checks, `sudo ufw status`, `swapon --show`, `free -h`, effective SSH settings, and fresh SSH connectivity), record every result as PASS or FAIL with exact stderr, and verify no Kubernetes, GitHub, DNS, or application release action occurred.
- [x] 5.2 Run `python3 -m unittest discover -s tests -v`, `python3 scripts/validate_repository.py`, and `openspec validate establish-agent-vps-baseline --type change --strict`; verify all checks pass and the final repository diff is limited to this change and its operator runbook.

## Workflow follow-up

- Archive the change only after Phase 1 acceptance and the project's review requirements are satisfied.
- Verify actual swap persistence and fresh SSH connectivity after the next routine VPS reboot, without triggering a reboot solely for this check.
