# agent-vps-baseline Specification

## Purpose

Provides a secure, recoverable host foundation for the remote automation agent while limiting the privileges exposed to externally triggered workloads.

## Requirements

### Requirement: Approved host baseline
The agent VPS SHALL use an explicitly approved Ubuntu LTS release, and its OS, kernel, CPU, memory, disk, and existing network exposure SHALL be recorded before agent installation.

#### Scenario: Existing VPS is accepted
- **WHEN** the preflight identifies the current VPS as Ubuntu 26.04 LTS and records its resources and listening services
- **THEN** that release is accepted without reinstalling or replacing the VPS

#### Scenario: Baseline differs from the approved release
- **WHEN** a later preflight identifies a different OS release
- **THEN** the difference is reported and requires owner approval before it becomes the supported baseline

### Requirement: Dedicated unprivileged runtime identity
The runtime SHALL use a dedicated `agent` account separate from the administrative account, with no sudo privileges or membership in root-equivalent groups.

#### Scenario: Runtime privileges are inspected
- **WHEN** the `agent` account's group memberships and sudo authorization are checked after provisioning
- **THEN** it is a regular account with no sudo access and no membership in root-equivalent groups such as `docker`

#### Scenario: Administration is required
- **WHEN** an operator installs packages, changes firewall rules, or manages system services
- **THEN** those actions are performed through the separate administrative account rather than by granting runtime workloads elevated privileges

### Requirement: Public-key-only administrative SSH
Administrative SSH SHALL authenticate with public keys, disable password and keyboard-interactive authentication, and keep administrative private keys off the VPS and out of repository content and logs.

#### Scenario: Effective SSH configuration is inspected
- **WHEN** the SSH server's effective authentication settings are checked
- **THEN** public-key authentication is enabled and password and keyboard-interactive authentication are disabled

#### Scenario: Runtime account access is configured
- **WHEN** direct SSH access to `agent` is enabled or administrative impersonation is used
- **THEN** only authorized public keys are installed as needed and the resulting session remains unprivileged

### Requirement: Default-deny inbound host policy
The host firewall SHALL deny inbound traffic by default, allow outbound agent traffic, and explicitly permit only approved administrative SSH connections over IPv4 and IPv6.

#### Scenario: Agent services use outbound connections
- **WHEN** the runtime polls Telegram or connects to GitHub and OpenRouter over outbound connections
- **THEN** no new inbound application port is exposed by the baseline firewall policy

#### Scenario: Unapproved inbound connection is attempted
- **WHEN** a client connects to an inbound port other than the approved SSH port
- **THEN** the host firewall does not allow that connection through the baseline policy

### Requirement: Firewall activation preserves SSH recovery
Firewall activation SHALL NOT be considered complete until the approved SSH port is allowed and a fresh public-key SSH connection succeeds with the pinned host key.

#### Scenario: Fresh SSH verification succeeds
- **WHEN** the firewall becomes active on the remote VPS
- **THEN** an independent SSH connection authenticates successfully and the effective firewall rules show the approved SSH allowance

#### Scenario: Fresh SSH verification fails
- **WHEN** an independent SSH connection cannot authenticate after firewall activation
- **THEN** the baseline is marked failed, the prior reachable firewall state is restored using the retained administrative path, and the exact error is reported

### Requirement: Persistent protected swap
The VPS SHALL provide 4 GiB of active swap, restrict the backing file to root access, and reactivate swap automatically after reboot.

#### Scenario: Swap is verified during setup
- **WHEN** swap and file permissions are inspected after provisioning
- **THEN** 4 GiB of swap is active and only root can read or write the backing file

#### Scenario: VPS reboots
- **WHEN** the VPS completes a later reboot
- **THEN** the same swap capacity becomes active automatically without manual intervention

### Requirement: Bounded baseline execution and evidence
Baseline execution SHALL report every required verification as PASS or FAIL with exact errors, stop on an unrecovered failure, and leave Kubernetes, GitHub, DNS, and application release configuration unchanged.

#### Scenario: Baseline verification completes
- **WHEN** the operator reviews the phase results
- **THEN** the results include OS, runtime identity and privileges, firewall, swap, memory, and fresh SSH connectivity with PASS or FAIL status and any exact stderr

#### Scenario: A verification remains failed
- **WHEN** a required check fails and its recovery procedure does not succeed
- **THEN** execution stops before later agent phases and no cluster or application deployment action is attempted
