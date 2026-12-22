# agent-orchestration-runtime Specification

## Purpose

Provides secure, remotely accessible agent orchestration with a supported coding worker, unprivileged build tooling, and narrowly scoped source-control access on the VPS.

## Requirements

### Requirement: Verified supported runtime installation
The runtime installation SHALL use explicitly selected supported releases and verify published checksums before executing or linking downloaded binaries.

#### Scenario: Runtime versions are verified
- **WHEN** the Phase 2 installation completes
- **THEN** Orca, OpenCode 2, Node.js LTS, Git, Python virtual environments, and Playwright report their expected versions and executable paths

#### Scenario: A downloaded artifact does not match
- **WHEN** a downloaded runtime archive or checksum is missing, malformed, or different from the selected release
- **THEN** installation stops before the binary is executed or linked and reports the mismatch

#### Scenario: Unsupported worker is requested
- **WHEN** archived Roo Code or the removed Zoo Code CLI is considered for installation
- **THEN** it is not substituted for the supported OpenCode 2 worker

### Requirement: Rootless container builds
The `agent` account SHALL build and run containers through rootless Podman without sudo, a system Docker daemon, or membership in a root-equivalent group.

#### Scenario: Rootless smoke test
- **WHEN** `agent` runs the selected test container through Podman
- **THEN** the container completes successfully while `agent` remains without sudo or Docker-group access

#### Scenario: Root-owned runtime binaries are inspected
- **WHEN** Orca, OpenCode, and Node.js installation directories are checked
- **THEN** `agent` cannot replace their root-owned binaries or version links

### Requirement: Protected runtime state and environment
Runtime workspaces, context, credentials, logs, and service data SHALL have restricted ownership and permissions, and secret values SHALL remain outside repository content and public logs.

#### Scenario: Runtime layout is inspected
- **WHEN** `/srv/agent` and `/etc/agent` permissions are checked
- **THEN** only `agent` and authorized administrators can access private runtime state, and the environment file is readable but not writable by `agent`

#### Scenario: Phase 2 environment file is reviewed
- **WHEN** the initial environment configuration is inspected before later credential enrollment
- **THEN** it contains only variable declarations or placeholders and no API keys, bot tokens, pairing codes, or private key material

### Requirement: Persistent headless orchestration service
Orca SHALL run as a supervised per-user service for `agent`, remain available across logout through lingering, and keep terminal state under its control without running as root.

#### Scenario: Service state is verified
- **WHEN** the Orca service and `agent` account are inspected after installation
- **THEN** the service is active, lingering is enabled, its processes belong to `agent`, and its supervisor reports readiness

#### Scenario: Service is restarted
- **WHEN** the per-user Orca service is stopped and started through its supported service interface
- **THEN** it returns to a ready state without a second competing Orca server for the same profile

### Requirement: Loopback-only server exposure
The Orca runtime SHALL listen only on loopback, refuse public clients, and leave the existing inbound firewall and SSH configuration unchanged.

#### Scenario: Listening sockets are inspected
- **WHEN** the Orca runtime is active
- **THEN** its fixed runtime port is bound only to `127.0.0.1` and no new public Orca listener exists

#### Scenario: Remote client connects
- **WHEN** an authorized desktop, IDE, or mobile client uses the documented SSH-forwarded path or an explicitly approved outbound Relay path
- **THEN** it reaches the authenticated Orca runtime without a new inbound firewall allowance

### Requirement: Client SSH access is tunnel-only
Client-only SSH access SHALL use dedicated keys that are separate from administrative credentials and restricted to forwarding the loopback Orca port without shell, PTY, agent forwarding, or other network access.

#### Scenario: Tunnel-only authorization is inspected
- **WHEN** a client's authorized-key entry is checked on the VPS
- **THEN** it permits only the Orca loopback destination and contains no administrative private key or unrestricted shell access

#### Scenario: Client attempts a shell or another forward
- **WHEN** a client using the tunnel-only key requests a shell, PTY, agent forwarding, or a different forwarding destination
- **THEN** SSH denies that request while the approved Orca tunnel remains available

### Requirement: Pairing credentials are controlled and revocable
Pairing offers SHALL be created only on demand by the host user, kept out of repository content and service logs, and support device revocation without changing host credentials.

#### Scenario: Service logs are reviewed
- **WHEN** the supervised Orca service is running normally
- **THEN** it emits no pairing offers because pairing is performed only through the explicit pairing command or UI

#### Scenario: A client is paired and revoked
- **WHEN** an authorized client pairs through the private path and the operator subsequently revokes its device grant
- **THEN** the client loses access while other authorized clients and the server identity remain intact

### Requirement: Supported worker with manual approval default
The Orca server SHALL detect OpenCode 2 on the VPS and keep worker launches in manual approval mode until a later phase defines an autonomous execution policy.

#### Scenario: Worker discovery is verified
- **WHEN** Orca lists installed agents on the VPS
- **THEN** OpenCode 2 appears with its supported agent identifier and the server-side CLI version is verified

#### Scenario: Worker permission defaults are reviewed
- **WHEN** a new worker launch is configured during Phase 2
- **THEN** no permission-bypass or automatic-approval mode is enabled and no autonomous coding job is started

### Requirement: Bounded terminal resources
Each Orca terminal SHALL have an enforced memory limit suitable for the 2 GiB host so that one workload cannot consume all system memory.

#### Scenario: Terminal resource controls are inspected
- **WHEN** an Orca terminal is created after service configuration
- **THEN** its systemd user scope has the configured memory and swap limits and the Orca host remains responsive

### Requirement: Repository-scoped source-control identity
The worker SHALL authenticate to GitHub with a dedicated SSH key authorized only for the public `gortizfigueroa/gortiz-lab` repository, with no write authorization for `cluster-platform`.

#### Scenario: GitHub authentication succeeds
- **WHEN** `agent` authenticates to GitHub using the new key and pinned GitHub host keys
- **THEN** GitHub identifies the expected repository-scoped credential and `gortiz-lab` is accessible without exposing the private key

#### Scenario: Write access is denied elsewhere
- **WHEN** `agent` attempts a dry-run push to public `cluster-platform`
- **THEN** GitHub denies write access while public read access may remain available

#### Scenario: Public repository hygiene is reviewed
- **WHEN** the new repository, its initial content, and operator instructions are inspected
- **THEN** they contain no secrets, private documents, pairing codes, cluster credentials, or application deployment credentials

### Requirement: Headless browser inspection
The `agent` account SHALL be able to inspect a public URL through Chromium and Playwright without starting a graphical session or opening an inbound service.

#### Scenario: Public page smoke test
- **WHEN** `agent` loads the selected test page through Playwright
- **THEN** the page's expected content is returned successfully and no new listening browser service is exposed

### Requirement: Runtime acceptance evidence and cluster isolation
Phase 2 SHALL report every verification as PASS or FAIL with exact errors and SHALL NOT grant cluster credentials or change Kubernetes, DNS, application registration, or the protected release path.

#### Scenario: Phase 2 acceptance is reviewed
- **WHEN** installation and smoke tests finish
- **THEN** evidence includes runtime versions, rootless containers, service readiness, worker discovery, filesystem permissions, GitHub authentication, browser inspection, and network exposure

#### Scenario: A required verification remains failed
- **WHEN** a required runtime check fails and its documented recovery does not succeed
- **THEN** execution stops before Telegram ingestion or autonomous jobs and no cluster or application deployment action is attempted
