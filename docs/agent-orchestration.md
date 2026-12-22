# Agent orchestration runtime

## Scope and security boundaries

This runbook covers Phase 2 on the VPS at `200.234.83.86` / `2001:1600:18:211::cf`: self-hosted Orca, OpenCode 2, rootless Podman, Playwright, protected runtime state, and repository-scoped GitHub access.

It does not cover Telegram, OpenRouter enrollment, autonomous jobs, application manifests, Kubernetes, DNS, or cluster credentials. Do not register `gortiz-lab` or any other application with the cluster during this phase.

The following boundaries are mandatory:

- `agent` remains unprivileged: no sudo, no Docker daemon, and no Docker-group membership.
- Root-owned versioned runtimes live under `/opt`; `agent` can execute them but cannot replace them.
- Orca runs as a per-user service bound to `127.0.0.1:6768` with `--refuse-public` and `--no-pairing`.
- UFW and global SSH server configuration remain unchanged.
- The `ubuntu` administrative private key is never copied to a phone, IDE, repository, or chat.
- Client keys permit only forwarding to `127.0.0.1:6768`; they do not grant a shell or other forwarding.
- Pairing offers and private keys are never written to this runbook, Git repositories, issues, Actions logs, or chat.
- OpenRouter and Telegram credentials are deferred to their later phases.

## Administrative SSH

Use the variables and strict host-key checks from [Agent VPS baseline](agent-vps.md#secure-ssh-access). Keep the administrative private key outside this repository. The VPS public host-key fingerprint remains:

```text
SHA256:LHtL+nYsSzRK3D0htLK6Xuga4yLVmqyXqA1gepEXLfs
```

Set up the local Bash `SSH` array as documented there, then use:

```bash
"${SSH[@]}" "$VPS_USER@$VPS_HOST" 'bash -s' <<'REMOTE'
set -e
uname -a
id agent
id -nG agent
sudo -n ufw status verbose
sudo -n sshd -T | grep -E '^(port|passwordauthentication|kbdinteractiveauthentication|pubkeyauthentication|allowtcpforwarding|allowagentforwarding|disableforwarding) '
swapon --show
free -h
sudo ss -tulpen
REMOTE
```

Stop on unexpected drift. Preserve exact stderr from failed checks.

## Selected releases and verification

The initial x64 installation uses these exact artifacts. Do not replace them with `latest` downloads during this phase.

| Component | Release | Artifact | Published SHA-256 |
|---|---|---|---|
| Orca server | `1.4.319` | `orca-server-linux-x64.tar.gz` | `07645edac39da6b5b540725179ee800519db872c5cbee2037e6fba35819d7cea` |
| OpenCode | `2.6.7` | `opencode-linux-x64.tar.gz` | `528ca8f31e1260ac12e3a1898227637fec5254fd0286f0b56dbe740b8ba87217` |
| Node.js LTS | `26.15.1` (`Lithium`) | `node-v26.15.1-linux-x64.tar.xz` | `382e7f8a496c242fcfa2063d23d7904cb5b0629a6cb059e26548f047511e41ae` |
| Playwright | `1.66.1` | npm package and lockfile | Record exact npm integrity before installation |

Orca's official source is `stablyai/orca`; OpenCode's source is `anomalyco/opencode`; Node.js publishes its checksum file at `https://nodejs.org/dist/`; Playwright is pinned through npm metadata and a lockfile.

Download archives only into a private temporary directory on the VPS. Verify the selected published digest before extraction or execution. Remove that directory on success and failure. If a digest is missing or different, stop; do not accept a newly computed value as proof.

## Preflight and package metadata

Refresh APT metadata and inspect candidates before installing packages:

```bash
"${SSH[@]}" "$VPS_USER@$VPS_HOST" 'sudo apt-get update && apt-cache policy podman uidmap slirp4netns fuse-overlayfs python3-venv python3.14-venv chromium libnss3 libatk-bridge2.0-0'
```

Use only the configured signed Ubuntu repositories. Do not add a PPA. If a required candidate is unavailable, stop and record the exact error rather than installing an unverified substitute.

Observed on 2026-12-22: `podman`, `uidmap`, `slirp4netns`, `fuse-overlayfs`, `python3-venv`, and the current `t64` browser libraries have candidates. The older `chromium` and `libatk-bridge2.0-0` names are absent; `chromium-browser` is only a transition to Snap, so Chromium must be installed through Playwright rather than by installing that transition package.

## Protected runtime layout

Create the initial layout without secret values:

```bash
"${SSH[@]}" "$VPS_USER@$VPS_HOST" 'sudo bash -s' <<'REMOTE'
set -euo pipefail

install -d -o root -g agent -m 0750 /srv/agent /etc/agent /home/agent/.ssh
install -d -o agent -g agent -m 0700 /srv/agent/context /srv/agent/workspaces /srv/agent/logs /srv/agent/orca-data /srv/agent/credentials/github
install -o root -g agent -m 0640 /dev/null /etc/agent/agent.env
install -o root -g agent -m 0640 /dev/null /etc/agent/github_known_hosts
install -o root -g agent -m 0640 /dev/null /home/agent/.ssh/authorized_keys
cat > /etc/agent/agent.env <<'ENV'
# Non-secret runtime settings only. Credentials are enrolled separately.
ORCA_USER_DATA_PATH=/srv/agent/orca-data
ORCA_INSTANCE_ID=agent-vps-gortiz-lab-01
ORCA_TERMINAL_MEMORY_MAX=1G
ORCA_TERMINAL_MEMORY_SWAP_MAX=512M
PATH=/usr/local/bin:/usr/bin:/bin
ENV
stat -c '%a %U:%G %n' /srv/agent /etc/agent /home/agent/.ssh /etc/agent/agent.env /home/agent/.ssh/authorized_keys
REMOTE
```

Verify `agent` can read but cannot write `agent.env`, and cannot write `authorized_keys`. Later credential enrollment is an administrative operation.

## Pinned runtime installation

Install Orca, OpenCode, and Node.js from the selected archives after verifying their published checksums. Use root-owned versioned directories such as `/opt/orca-server-1.4.319`, `/opt/opencode-2.6.7`, and `/opt/node-26.15.1`, with stable links under `/usr/local/bin`. Keep a known-good installation for rollback; do not overwrite an existing installation without reviewing it.

After installation, run as `ubuntu`:

```bash
"${SSH[@]}" "$VPS_USER@$VPS_HOST" '
  set -e
  /opt/orca-server-1.4.319/bin/orca-ide --version
  /opt/opencode-2.6.7/opencode --version
  /opt/node-26.15.1/bin/node --version
  /opt/node-26.15.1/bin/npm --version
  stat -c "%a %U:%G %n" /opt/orca-server-1.4.319 /opt/opencode-2.6.7 /opt/node-26.15.1 /usr/local/bin/orca-ide /usr/local/bin/opencode /usr/local/bin/node
'
```

The installed executable paths are `/opt/orca-server-1.4.319/bin/orca-ide`, `/opt/opencode-2.6.7/opencode`, and `/opt/node-26.15.1/bin/node`. Do not execute a binary before its digest has been verified.

Install Playwright `1.66.1` under `/opt/playwright` with an exact package lockfile, then install Chromium for `agent` using Playwright's own installer. Use `https://example.com` and require HTTP 200, title `Example Domain`, and body text containing `documentation examples`. No display server or inbound browser service is required.

Observed on 2026-12-22:

```text
Orca 1.4.319
opencode v2.6.7
Node v26.15.1
npm 11.21.3
Playwright 1.66.1
Chromium 161.0.8219.4
status=200 title=Example Domain
```

Runtime directories are root-owned and not writable by `agent`; temporary installation directories were removed. The Playwright lockfile records the exact npm tarball and integrity hash. Browser files are under `/srv/agent/playwright-browsers` with mode `0700`.

## Rootless Podman smoke test

Enable lingering for `agent` and install `passt` before building; these are required for systemd cgroups and rootless networking. As `agent`, use the reviewed official Alpine multi-architecture index digest, not a mutable tag:

```bash
"${SSH[@]}" "$VPS_USER@$VPS_HOST" 'sudo -iu agent -- bash -s' <<'REMOTE'
set -euo pipefail
podman --version
podman info --format '{{.Host.Security.Rootless}}'
podman pull docker.io/library/alpine@sha256:49340b346798875b5592e5d420241f2f9cfba5f47e62ebb1446a1b34734e898f
work=/tmp/agent-podman-smoke
mkdir -m 0700 "$work"
trap 'rm -rf "$work"' EXIT
cat > "$work/Containerfile" <<'EOF'
FROM docker.io/library/alpine@sha256:49340b346798875b5592e5d420241f2f9cfba5f47e62ebb1446a1b34734e898f
RUN echo rootless-smoke-build-ok
CMD ["echo", "rootless-smoke-run-ok"]
EOF
podman build --pull=never -t agent-smoke:phase2 "$work"
podman run --rm agent-smoke:phase2
podman rmi agent-smoke:phase2
REMOTE
```

The reviewed amd64 manifest is `sha256:9db2934886712d877c932e07249c75a59e6ca27adfbccc05261987a17bef2d63`. Remove any additional smoke images pulled by digest, including untagged entries, and verify `podman images` and `podman ps -a` are empty afterward. Verify rootless storage and that `agent` still has no sudo or Docker-group access.

Observed on 2026-12-22:

```text
rootless=true
rootless-smoke-build-ok
rootless-smoke-run-ok
All smoke images and containers removed.
```

## Orca per-user service

Enable lingering and inspect the generated unit before installation:

```bash
"${SSH[@]}" "$VPS_USER@$VPS_HOST" 'sudo loginctl enable-linger agent'
"${SSH[@]}" "$VPS_USER@$VPS_HOST" 'sudo -iu agent -- env ORCA_USER_DATA_PATH=/srv/agent/orca-data /opt/orca-server-1.4.319/bin/orca-ide serve service install --command /opt/orca-server-1.4.319/bin/orca-ide --port 6768 --bind 127.0.0.1 --pairing-address 127.0.0.1 --refuse-public --dry-run'
```

Review that the unit uses `--supervise --no-pairing`, the correct profile, and no public binding. Install only after reviewing that output. Record the actual unit name emitted by Orca before creating a drop-in; do not guess it.

The drop-in must load `/etc/agent/agent.env` and preserve these settings:

```text
ORCA_USER_DATA_PATH=/srv/agent/orca-data
ORCA_INSTANCE_ID=agent-vps-gortiz-lab-01
ORCA_TERMINAL_MEMORY_MAX=1G
ORCA_TERMINAL_MEMORY_SWAP_MAX=512M
PATH=/usr/local/bin:/usr/bin:/bin
```

Use Orca's supported service commands for status, restart, and uninstall. Verify one profile server, `agent` process ownership, readiness after restart, and no competing desktop server.

## Orca service and network evidence

Observed on 2026-12-22:

- Unit `orca-serve-68a7aa84.service` is enabled and active under `agent`, using `--supervise --no-pairing`, port `6768`, loopback bind/pairing address, and `--refuse-public`.
- Orca reports `ready` and `reachable: true`; its fixed listener is `127.0.0.1:6768`. An auxiliary Orca listener at `127.0.0.1:36991` is also loopback-only. No public Orca listener was added.
- UFW remains active with only `22/tcp` and `22/tcp (v6)` allowed. Effective SSH settings remain public-key-only with forwarding enabled globally; client restrictions are per key.
- A synthetic terminal scope reported `MemoryMax=1073741824` and `MemorySwapMax=536870912` (1 GiB and 512 MiB). The terminal and synthetic workspace were removed afterward.
- Normal service logs contain no pairing offer.

## Operator-only repository authorization

The owner must confirm creation of the empty public `gortizfigueroa/gortiz-lab` repository before it is created. Keep it free of runtime code, secrets, private context, cluster configuration, and deployment credentials.

Generate a separate ED25519 key under `/srv/agent/credentials/github/` with mode `0600`. Pin GitHub host public keys from official metadata into `/etc/agent/github_known_hosts`. Show only the new public key and fingerprint to the operator.

The operator must explicitly authorize that public key as a **write deploy key only on `gortiz-lab`**. Do not authorize it on `cluster-platform` or as an account-wide key. Verify `ssh -T` by parsing its success text, verify `git ls-remote` succeeds for `gortiz-lab`, and verify a dry-run push to public `cluster-platform` is denied. Public reads may succeed and are not a scope test. Do not push a branch in Phase 2.

## Repository scope evidence

Observed on 2026-12-22:

- Repository: `https://github.com/gortizfigueroa/gortiz-lab`, visibility `PUBLIC`, `isEmpty: true`, with no workflows or initial files.
- Deploy key title: `agent-gortiz-lab-deploy`; public fingerprint: `SHA256:Y+M1aRivFD3uJ4It71+HJpdI7DlsRjLCDiK6rNH4FlM gortiz-lab-deploy`.
- Private key mode: `0600`, owner `agent:agent`; public key mode: `0644`. GitHub host keys were pinned from `gh api meta` into `/etc/agent/github_known_hosts` with the `github.com` hostname prefix.
- `ssh -T` returned: `Hi gortizfigueroa/gortiz-lab! You've successfully authenticated, but GitHub does not provide shell access.`
- `git ls-remote` for `gortiz-lab` returned exit `0` with no refs because the repository is empty.
- A dry-run push to public `cluster-platform` was denied: `ERROR: Permission to gortizfigueroa/cluster-platform.git denied to deploy key`. Public reads may succeed and are not treated as a write-scope test.
- No matching key was found on `cluster-platform`, and no account-wide credential was created.

## Operator-only client and pairing steps

Never paste a client private key or the `ubuntu` private key into chat or a repository. Each client supplies only its public key. Install it in `/home/agent/.ssh/authorized_keys` with restrictions equivalent to:

```text
restrict,port-forwarding,permitopen="127.0.0.1:6768",command="/bin/false"
```

Use a client-side forward such as:

```bash
ssh -N -L 16768:127.0.0.1:6768 agent@200.234.83.86 -i /path/to/client_private_key
```

Verify the approved forward succeeds, while shell/PTY, agent forwarding, and every other destination fail. Do not change global SSH settings.

Create pairing offers only on demand as `agent` through the forwarded address. Pairing output stays in the operator's secure local session and is never captured in this runbook, repositories, automation logs, or chat. Verify device revocation and restore only the intended client's access.

Set Orca agent permissions to **Manual** before any worker launch. Do not enable permission-bypass flags or start a coding job. If outbound Orca Relay is needed instead of a persistent SSH forward, require explicit owner approval and Orca sign-in; it is not configured automatically.

## Rollback

Stop and uninstall the Orca per-user service while preserving `/srv/agent` data by default. Remove only version links, binaries, smoke-test resources, and temporary downloads created by this phase. Disable lingering only when no other `agent` services require it. Do not use broad APT autoremove operations.

Revoke the GitHub deploy key to disable source access; repository deletion requires a separate destructive-owner decision. Revoke client device grants through Orca. UFW and global SSH server configuration were not changed, so there is no firewall rollback.

## Client and pairing evidence

Observed on 2026-12-22:

- The first client public key was installed with fingerprint `SHA256:51+21O32udhTruSk9BmkRZoo22QMxOleAQ+XmuZiBx0` and only the options `restrict,port-forwarding,permitopen="127.0.0.1:6768",command="/bin/false"`. No administrative or client private key was copied into the repository or chat.
- The approved SSH forward returned an HTTP response from Orca. A request to another destination returned no data and logged `administratively prohibited`. Shell and PTY requests were denied; agent forwarding is disabled by the `restrict` option.
- The test device grant was revoked and the device list became empty. The intended runtime client was then re-paired. No pairing offer was recorded in this runbook or service logs.
- Outbound Relay sign-in returned exit `0`. Mobile devices paired through Relay, while the runtime desktop remained paired. No desktop-control grant was requested.
- Stored agent permissions are `agentPermissionDefault=ask` with empty overrides and no OpenCode bypass arguments. This is approval-required Manual behavior, not Yolo/full-access. No autonomous worker or model-backed job was launched.
- UFW still allows only TCP/22 for IPv4 and IPv6. Orca listens only on loopback; Relay adds no inbound firewall rule.

## Phase 2 evidence

Replace placeholders with observed output or exact stderr. Do not paste secrets or private context into this table.

| Check | Result | Evidence / exact error |
|---|---|---|
| Preflight and signed package metadata | PASS | Phase 1 baseline intact; signed Ubuntu candidates available; current `t64` browser libraries used |
| Protected filesystem layout | PASS | `/srv/agent`, `/etc/agent`, and `/home/agent/.ssh` have intended owners/modes; `agent` cannot write configuration or client grants |
| Orca, OpenCode, Node.js, and Playwright versions | PASS | Orca `1.4.319`; OpenCode `2.6.7`; Node `26.15.1`; npm `11.21.3`; Playwright `1.66.1`; Chromium `161.0.8219.4` |
| Checksum verification and temporary cleanup | PASS | All three published SHA-256 digests matched; temporary installation directories removed |
| Rootless Podman build and run | PASS | Digest-pinned Alpine build and run returned `rootless-smoke-build-ok` and `rootless-smoke-run-ok`; smoke images/containers removed |
| Playwright public-page inspection | PASS | `https://example.com` returned HTTP 200, title `Example Domain`, and expected body content |
| Orca service readiness and restart | PASS | Native service restarted; `ready` and `reachable: true`; one profile server under `agent`; OpenCode detected as `opencode` |
| OpenCode 2 discovery and Manual permissions | PASS | `opencode v2.6.7`; `agentPermissionDefault=ask`, empty overrides, no OpenCode bypass arguments |
| Terminal memory limits | PASS | Synthetic terminal scope reported `MemoryMax=1073741824` and `MemorySwapMax=536870912`; test workspace removed |
| Loopback-only exposure and unchanged UFW/SSH | PASS | Orca listens on `127.0.0.1:6768` and an auxiliary loopback port; UFW and global SSH settings unchanged; no pairing offer in logs |
| Public repository and deploy-key scope | PASS | Empty public `gortiz-lab`; deploy key only there; `gortiz-lab` read succeeds; dry-run push to `cluster-platform` denied |
| Client tunnel restrictions | PASS | Approved Orca forward returned HTTP response; other destination returned no data and was administratively prohibited; shell/PTY denied |
| Pairing and revocation | PASS | Test grant revoked and device list emptied; intended runtime and Relay mobile clients paired; no pairing offers recorded |
| Repository unit tests and validation | PASS | 11 unit tests passed; `python3 scripts/validate_repository.py` passed; strict OpenSpec validation passed. Final changes are limited to this change, `docs/agent-orchestration.md`, and its link from `docs/agent-vps.md`; unrelated `.opencode/skills/` files remain untouched |

## Final acceptance run

The complete Phase 2 host, runtime, build, browser, repository, service, network, and client checks passed on 2026-12-23. Expected negative-check diagnostics were:

```text
sudo: I'm sorry agent. I'm afraid I can't do that
channel 2: open failed: administratively prohibited: open failed
ERROR: Permission to gortizfigueroa/cluster-platform.git denied to deploy key
```

The approved Orca tunnel returned HTTP, the non-Orca destination returned no data, shell/PTY were denied, and the dry-run push to `cluster-platform` was denied. No Kubernetes, DNS, application registration, protected release, or deployment action was performed. The pre-existing out-of-scope PEM file was removed after explicit approval; captured Phase 2 logs contain no pairing offers or private credentials.

After the next routine VPS reboot, verify lingering starts Orca, the runtime remains loopback-only, existing clients reconnect, rootless Podman works, and terminal memory limits remain enforced. Do not reboot solely for this check.
