# Design

## Context

See `proposal.md` for motivation and `specs/agent-orchestration-runtime/spec.md` for the behavior contract.

The Phase 1 host has 2 vCPUs, 1.9 GiB RAM, 4 GiB swap, active default-deny UFW, and only public SSH exposure. `agent` is unprivileged and already has UID/GID mappings. Git, curl, tmux, and jq are installed; OpenCode, Orca, Node.js, Podman, and Chromium are absent. APT sources include the required Ubuntu components, but package metadata must be refreshed before package selection. The new application repository is public because private repositories are unavailable on the owner's account.

Orca's server-only Linux release supports the native `orca-ide` CLI, supervised per-user services, remote desktop and mobile clients, and OpenCode 2. It intentionally excludes desktop browser panes, dictation, and the paired web client. Those exclusions do not block the requested native phone/IDE clients; URL inspection will use Playwright separately.

## Goals / Non-Goals

**Goals:**

- Install reproducible, checksum-verified server and worker runtimes without `curl | bash` installation paths.
- Preserve the unprivileged account boundary for service execution, container builds, remote access, and GitHub identity.
- Keep Orca persistent across logout while preventing public exposure and unbounded terminal memory use.
- Make first client pairing and repository authorization explicit, revocable operator actions.
- Produce a runbook with executable verification and non-destructive rollback guidance.

**Non-Goals:**

- No Telegram service, OpenRouter enrollment, model inference, autonomous worker launch, or permission-bypass mode.
- No Roo Code, Zoo Code CLI, Docker Engine, Tailscale, public Orca listener, or mandatory Orca Relay account.
- No desktop web client, Orca browser panes, dictation, or desktop GUI installation on the server.
- No application template, GitHub Actions deployment, Kubernetes registration, DNS, or cluster credentials.
- No copying of the `ubuntu` administrative private key to client devices.

## Decisions

### Use OpenCode 2 as the only coding worker

Install OpenCode 2 and verify Orca detects its native `opencode` agent identifier. Roo Code is archived, Zoo Code removed its CLI, and neither provides a maintained headless path. Do not start a model-backed job in this phase; installation and Orca discovery are the acceptance boundary until OpenRouter is enrolled later.

Configure Orca's agent permission mode to **Manual** during first desktop pairing. Orca's default launch arguments can bypass agent approvals, so no worker launch is allowed before that setting is verified.

### Pin releases and retain verification evidence

Use these initially selected x64 releases and published digests:

| Component | Release | Verification |
|---|---|---|
| Orca server | `1.4.319` | `orca-server-linux-x64.tar.gz`, SHA-256 `07645edac39da6b5b540725179ee800519db872c5cbee2037e6fba35819d7cea` |
| OpenCode | `2.6.7` | `opencode-linux-x64.tar.gz`, SHA-256 `528ca8f31e1260ac12e3a1898227637fec5254fd0286f0b56dbe740b8ba87217` |
| Node.js LTS | `26.15.1` (`Lithium`) | `node-v26.15.1-linux-x64.tar.xz`, SHA-256 `382e7f8a496c242fcfa2063d23d7904cb5b0629a6cb059e26548f047511e41ae` |
| Playwright | `1.66.1` | Exact npm version and lockfile integrity recorded before installation |

Download archives into a private temporary directory on the VPS, validate the digest before extraction or execution, and remove the directory on success and failure. Do not use mutable `latest` URLs during implementation. Stop on missing or mismatched checksum metadata rather than accepting a newly computed digest as proof.

Install each runtime under a root-owned versioned `/opt` path and create root-owned `/usr/local/bin` links. `agent` may execute but cannot replace these binaries or links. Updates are separate reviewed operations, not automatic mutation of the selected baseline.

Refresh APT metadata and install core utilities, Python virtual-environment support, rootless Podman dependencies, and browser system dependencies through Ubuntu's signed repositories. Do not add a third-party APT repository. Install Playwright's Node package at the exact version under root-owned `/opt/playwright`, retain its lockfile, install Chromium through Playwright for `agent`, and run a public-page smoke test without a display server.

### Separate private runtime state from immutable binaries

Create this layout with least-privilege ownership:

```text
/srv/agent/                 root:agent, 0750
  context/                  agent:agent, 0700
  workspaces/               agent:agent, 0700
  logs/                     agent:agent, 0700
  orca-data/                agent:agent, 0700
  credentials/github/       agent:agent, 0700

/etc/agent/                 root:agent, 0750
  agent.env                 root:agent, 0640
  github_known_hosts        root:agent, 0640

/home/agent/.ssh/            root:agent, 0750
  authorized_keys           root:agent, 0640
```

The environment file initially contains only comments and non-secret runtime settings. `agent` can read it through group membership but cannot change it. Later credential enrollment is an administrative operation; no API key, Telegram token, pairing offer, or private key is written there in this phase.

The root-controlled `authorized_keys` file is reserved for tunnel-only client public keys. The GitHub private key instead lives under `/srv/agent/credentials/github/` with mode `0600`; the runtime cannot add or replace SSH client grants. GitHub host public keys are pinned separately in the root-controlled `github_known_hosts` file using GitHub's published metadata and fingerprints.

### Run Orca through its native per-user service

Enable lingering for `agent` and use `orca-ide serve service install` with:

- command `/opt/orca-server-1.4.319/bin/orca-ide`;
- fixed port `6768`;
- bind and pairing address `127.0.0.1`;
- `--refuse-public`;
- an initial `--dry-run` review of the generated unit.

The native service adds `--supervise --no-pairing`. Verify those flags in the dry-run output so normal service logs never contain pairing offers. Set `ORCA_USER_DATA_PATH=/srv/agent/orca-data` before every profile-specific CLI operation and in the service environment.

Add a service drop-in after installation rather than editing the generated unit. Use the actual unit name emitted by Orca rather than guessing it. The drop-in loads `/etc/agent/agent.env` and sets:

```text
ORCA_USER_DATA_PATH=/srv/agent/orca-data
ORCA_INSTANCE_ID=agent-vps-gortiz-lab-01
ORCA_TERMINAL_MEMORY_MAX=1G
ORCA_TERMINAL_MEMORY_SWAP_MAX=512M
PATH=/usr/local/bin:/usr/bin:/bin
```

The stable instance ID prevents cloned profiles from sharing pairing identity. The 1 GiB memory and 512 MiB swap limits are conservative starting values for this host; later workload evidence can justify a reviewed adjustment. Verify terminal scopes enforce the limits. Service restart and status checks use Orca's supported service interface and must leave only one server for the profile.

### Use dedicated tunnel-only identities for remote clients

Do not copy the administrative key to a phone or use it for routine Orca access. Each client generates its own SSH keypair and supplies only its public key to the administrator. The initial Phase 2 task configures one client-supplied public key; additional clients follow the same procedure.

Authorize that public key on `agent` with restrictions equivalent to:

```text
restrict,port-forwarding,permitopen="127.0.0.1:6768",command="/bin/false"
```

Use `ssh -N -L <client-local-port>:127.0.0.1:6768` from the client. Verify a shell/PTY and every other forwarding destination fail while the Orca forward succeeds. Check `AllowTcpForwarding` in the effective SSH configuration but do not change global SSH settings; per-key restrictions enforce the client boundary.

Generate runtime pairing offers only through `orca-ide pair` as `agent` with the forwarded address. Pairing output remains in the operator's local secure session and is never captured in repository documentation, automation logs, or chat. Native desktop/IDE and mobile clients then authenticate to the forwarded endpoint and can be revoked individually.

If a phone cannot maintain the SSH forward, the only alternative in this design is explicitly approved outbound Orca Relay after `orca auth login`. Relay requires no inbound firewall change but adds an external service dependency; it is not configured silently. Direct public binding, `--allow-public`, and public port forwarding are forbidden.

The server-only package has no paired web client. Use the native Orca desktop/ADE or mobile app rather than adding a browser-access requirement.

### Scope GitHub identity to the application sandbox

After explicit owner confirmation, create the empty public repository `gortizfigueroa/gortiz-lab` through the authenticated operator's GitHub tooling. Do not place agent runtime code, cluster manifests, secrets, private context, or deployment credentials in it.

Generate a separate ED25519 key under `/srv/agent/credentials/github/`. Its private key is non-interactive for automation but mode `0600` and readable only by `agent`; only its public key and fingerprint are shown for authorization. Register that public key as a write deploy key **only** on `gortiz-lab` through an explicit operator action. Do not register it on `cluster-platform` or as an account-wide SSH key.

Verify GitHub authentication with strict pinned host keys and parse the success text rather than treating GitHub's usual non-zero `ssh -T` exit as failure. `git ls-remote` must succeed for `gortiz-lab`; a dry-run push to public `cluster-platform` must be denied because read access is not a valid scope test. Do not push a branch in Phase 2.

### Document operations and non-destructive rollback

Create `docs/agent-orchestration.md` and link it from `docs/agent-vps.md`. Record selected versions and verification evidence but no private artifacts or pairing material. Separate automated checks from operator-only repository authorization and pairing steps.

Rollback stops and uninstalls the Orca user service but preserves runtime data by default. Remove only version links, binaries, smoke-test resources, and temporary downloads created by this phase. Disable lingering only if no other `agent` user services need it. Do not remove APT packages with broad autoremove operations. Revoke the GitHub deploy key to disable source access; repository deletion is destructive and requires a separate owner decision. UFW and SSH server configuration remain unchanged, so there is no firewall rollback.

## Risks / Trade-offs

- **The application repository is public** → Keep it initially empty, prohibit secrets/private context, review initial content, and add branch/workflow protections before autonomous pushes.
- **A paired phone can control agents and access workspaces** → Use manual approvals, a tunnel-only SSH identity, revocable pairing, no desktop-control grant, and no cluster credentials on the VPS.
- **SSH tunnel restrictions can break clients expecting a shell** → Use them only for runtime clients; retain separate administrative SSH for operator shells.
- **Relay improves phone reachability but adds an external dependency** → Configure it only after explicit selection; keep SSH forwarding as the default.
- **Pinned releases age and need security updates** → Record exact versions and require reviewed update procedures rather than silently following `latest`.
- **The 1 GiB terminal memory limit may kill larger builds** → Start conservatively, record failures exactly, and adjust limits only through a reviewed runtime change; job concurrency remains a later-phase control.
- **Rootless containers reduce privilege but are not a complete workload sandbox** → Keep repository and credential scope narrow and do not place cluster credentials or unrelated private context on the VPS.
- **OpenRouter is not configured in this phase** → Verify only CLI and Orca discovery now; defer model-backed validation until the credential phase.
- **Ubuntu 26.04 package compatibility may differ from upstream assumptions** → Refresh signed APT metadata, inspect failures, and stop rather than adding unreviewed PPAs or substitutes.
- **Remote Orca updates can move execution into its data directory** → Keep updates supervised and reviewed, inspect the active version, and preserve the known-good installation for rollback.

## Migration Plan

1. Re-run read-only preflight, refresh APT metadata, and stop on unexpected host drift or unavailable required packages.
2. Create the protected filesystem layout and install core packages and rootless Podman support.
3. Verify and install pinned Orca, OpenCode, Node.js, and Playwright artifacts; run CLI, rootless build/run, and browser smoke tests.
4. Enable lingering, install and inspect the Orca user service, apply runtime limits, and verify readiness and loopback-only exposure.
5. Create the public application repository after confirmation, generate and authorize the repository deploy key, and verify allowed and denied GitHub paths.
6. Configure the first client-supplied tunnel-only public key, verify SSH restrictions, and complete operator-only pairing. Set Manual agent permissions before any worker launch.
7. Run the full acceptance suite, record PASS/FAIL evidence with exact errors, update the runbook, and stop before Phase 3 on any unrecovered failure.
