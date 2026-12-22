# Tasks

## 1. Preflight and runbook foundation

- [x] 1.1 Re-run the read-only VPS preflight, including host resources, existing runtimes, `agent` privileges and UID/GID mappings, UFW, SSH settings and `AllowTcpForwarding`, current `/opt` entries, and `/srv/agent` or `/etc/agent` conflicts; verify the approved Phase 1 baseline is intact and record exact errors for unexpected drift.
- [x] 1.2 Create `docs/agent-orchestration.md` with the selected releases and published digests, security boundaries, installation/rollback procedures, operator-only steps, and PASS/FAIL evidence sections; link it from `docs/agent-vps.md` and verify neither file contains private keys, tokens, pairing codes, or private context.
- [x] 1.3 Refresh Ubuntu APT metadata and confirm candidates for Python virtual environments, rootless Podman, UID mapping, networking, and browser dependencies; verify the signed package sources work without adding a PPA and document any exact package-resolution error instead of substituting unreviewed sources.

## 2. Protected layout and verified runtimes

- [x] 2.1 Create the `/srv/agent`, `/etc/agent`, and `/home/agent/.ssh` layout from the design with the initial comment-only environment file; verify owners/modes, `agent` read-only access to `agent.env`, no agent write access to `authorized_keys`, and no secret values in any created file.
- [x] 2.2 Install the approved core APT packages and verify Git, curl, tmux, jq, Python virtual-environment creation, Podman, UID mapping, and required browser libraries report working versions without adding `agent` to sudo or Docker-equivalent groups.
- [x] 2.3 Download and checksum-verify Orca `1.4.319`, OpenCode `2.6.7`, and Node.js `26.15.1` in a private temporary directory before installing them under root-owned versioned `/opt` paths and links; verify exact versions, root ownership, no agent write access, and temporary-file cleanup on success and failure.
- [x] 2.4 Install Playwright `1.66.1` with an exact lockfile and Chromium for `agent`, then load the selected public test page; verify expected content, the Playwright/browser version and path, no graphical session or new listener, and document any dependency error without opening firewall rules.
- [x] 2.5 Record runtime paths, versions, checksums, filesystem evidence, and browser results in `docs/agent-orchestration.md`; verify the documented checks reproduce successfully and the runbook contains no downloaded private artifacts or credentials.

## 3. Rootless container builds

- [x] 3.1 Configure and exercise rootless Podman as `agent`, including a minimal local image build and container run using a reviewed public base-image digest; verify successful output, rootless storage, existing UID/GID mappings, and the continued absence of sudo, Docker daemon, and Docker-group access.
- [x] 3.2 Remove only smoke-test containers/images and record the rootless build/run procedure and evidence in `docs/agent-orchestration.md`; verify no smoke workload remains running and `agent` still cannot modify root-owned runtime binaries or links.

## 4. Orca service and worker discovery

- [x] 4.1 Enable lingering for `agent`, inspect `orca-ide serve service install --dry-run` with the selected command, port, loopback bind/pairing address, and `--refuse-public`, then install the service and apply the runtime environment drop-in; verify the generated service uses `--supervise --no-pairing`, the correct profile, and no unexpected public binding.
- [x] 4.2 Start and restart Orca through its supported service interface and run `orca-ide agent installed --json`; verify readiness after restart, one profile server, processes owned by `agent`, OpenCode 2 detected as `opencode`, exact Orca/OpenCode versions, and no model-backed or autonomous job launch.
- [x] 4.3 Create one synthetic Orca workspace and terminal without a coding prompt, inspect its systemd user scope, and verify the configured `1G` memory and `512M` swap limits are enforced while Orca remains responsive; close the terminal and remove only the synthetic workspace afterward.
- [x] 4.4 Inspect listening sockets, effective UFW rules, service status, and normal service logs; verify Orca listens only on `127.0.0.1:6768`, UFW and SSH settings are unchanged, no new public listener or pairing offer exists, and record the results in `docs/agent-orchestration.md`.

## 5. Public application repository and deploy key

- [x] 5.1 Obtain explicit owner confirmation immediately before creating the empty public `gortizfigueroa/gortiz-lab` repository, create it with authenticated operator tooling, and verify its name, public visibility, empty initial content, and absence of secrets, private context, cluster configuration, or deployment credentials.
- [x] 5.2 Generate the dedicated ED25519 key under `/srv/agent/credentials/github/`, pin GitHub host public keys from official metadata into the root-controlled known-hosts file, and have the operator authorize only the public key as a write deploy key on `gortiz-lab`; verify file modes, public fingerprint, parsed `ssh -T` success text, successful `gortiz-lab` `ls-remote`, and expected `cluster-platform` write denial through `git push --dry-run` without printing private key material or pushing a branch.
- [x] 5.3 Record repository scope, public-key fingerprint, host-key verification, allowed/denied repository checks, and public-repository hygiene rules in `docs/agent-orchestration.md`; verify no private key, account-wide credential, or platform write grant was created.

## 6. Tunnel-only clients, pairing, and permissions

- [x] 6.1 Request the first client's public SSH key without accepting private key material, install it in the root-controlled `agent` authorized-keys file with only `restrict,port-forwarding,permitopen="127.0.0.1:6768",command="/bin/false"`, and verify from the client that the Orca forward succeeds while shell/PTY, agent forwarding, and every other destination fail without changing global SSH configuration.
- [x] 6.2 Have the operator create an on-demand Orca pairing offer through the forwarded address and pair the initial desktop/IDE client; verify the runtime and device grant appear without recording the offer, then revoke the test grant, confirm access is removed, and re-pair the intended client if it should remain authorized.
- [x] 6.3 Set Orca agent permissions to **Manual** before any worker launch and pair the mobile client through its SSH forward, or through outbound Relay only after explicit owner approval and Orca sign-in; verify mobile/desktop access, no permission-bypass mode, no autonomous job, no desktop-control grant, and no new inbound firewall rule.
- [x] 6.4 Document client public-key enrollment, tunnel setup, pairing/revocation, Relay limitations, and Manual permission evidence in `docs/agent-orchestration.md`; verify the document and captured logs contain no pairing offers, client private keys, administrative private keys, or device credentials.

## 7. Phase acceptance

- [x] 7.1 Run the complete Phase 2 acceptance suite for versions/checksums, filesystem permissions, rootless builds, service readiness and restart, worker discovery, terminal limits, network exposure, GitHub scope, browser inspection, client tunnel restrictions, pairing/revocation, and Manual permissions; record every result as PASS or FAIL with exact stderr and verify no Kubernetes, DNS, application registration, or protected release action occurred.
- [x] 7.2 Run `python3 -m unittest discover -s tests -v`, `python3 scripts/validate_repository.py`, and `openspec validate establish-agent-orchestration-runtime --type change --strict`; verify all checks pass and the final repository changes are limited to this change, `docs/agent-orchestration.md`, and its link from `docs/agent-vps.md`, leaving unrelated `.opencode/skills/` files untouched.

## Workflow follow-up

- Archive the change only after Phase 2 acceptance and the project's review requirements are satisfied.
- After the next routine VPS reboot, verify lingering starts Orca, the runtime remains loopback-only, existing clients reconnect, rootless Podman works, and terminal memory limits remain enforced; do not reboot solely for this check.
