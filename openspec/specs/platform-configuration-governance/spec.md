# platform-configuration-governance Specification

## Purpose

Provides a centrally governed source of truth for cluster infrastructure and application deployments while allowing application repositories to publish containers without receiving cluster control.

## Requirements

### Requirement: Central desired-state ownership
The platform repository SHALL contain the effective Kubernetes configuration for shared cluster services and every registered application. Governed application repositories SHALL NOT be required to store or apply Kubernetes manifests.

#### Scenario: Portfolio configuration is extracted
- **WHEN** the portfolio release configuration is inspected after extraction
- **THEN** its Deployment, Service, namespace, routes, and shared cluster dependencies are defined in the platform repository rather than maintained as deployable manifests in the application repository

#### Scenario: Another application is onboarded
- **WHEN** another application is registered with the platform
- **THEN** all of its cluster-specific configuration is added to its platform-owned application entry without requiring a cluster deployment workflow in its source repository

### Requirement: Single platform deployment writer
Only the protected platform deployment path SHALL reconcile governed cluster resources. Application release automation SHALL NOT directly mutate the cluster, and each application SHALL have only one active reconciliation path.

#### Scenario: Application requests a release
- **WHEN** an application repository publishes an image and requests a release
- **THEN** the request causes no cluster change until the protected platform deployment path accepts and processes it

#### Scenario: Legacy writer is still enabled during cutover
- **WHEN** the platform deployment path is ready but the legacy application deployment writer remains active
- **THEN** cutover SHALL NOT be considered complete and both writers SHALL NOT be allowed to reconcile the same application

### Requirement: Registered application release binding
The platform SHALL bind each application to an allowed source repository, trusted source ref, container repository, and platform configuration entry. A release request SHALL be accepted only when all bindings match and the image is identified by digest.

#### Scenario: Valid portfolio release
- **WHEN** a request names the registered portfolio repository, its trusted main ref, its registered GHCR image, and a valid SHA-256 digest
- **THEN** the platform selects the portfolio configuration and accepts the request for deployment

#### Scenario: Source or image binding mismatch
- **WHEN** a request names a different source repository, ref, container repository, or a mutable image tag instead of a digest
- **THEN** the platform rejects the request without changing cluster state

### Requirement: Owned application release automation
An owned application with a valid registered binding SHALL be releasable automatically after its trusted image publication succeeds, without manual edits to its platform configuration or distribution of deployment credentials.

#### Scenario: Owned main-branch image is published
- **WHEN** the owned portfolio repository publishes a valid image from its trusted main ref and requests a release
- **THEN** the platform deploys that digest through its normal protected deployment path without a manual platform configuration change

### Requirement: Privileged changes require platform approval
Shared-application onboarding and releases, plus every infrastructure, hostname, certificate, or DNS change, SHALL require approval through the platform repository's protected change process.

#### Scenario: Shared application requests onboarding
- **WHEN** an application not controlled solely by the platform owner is proposed for deployment
- **THEN** its registry entry and deployment configuration require platform review before any release can affect the cluster

#### Scenario: Application needs a new public hostname
- **WHEN** an application release would require a new listener, certificate, route hostname, or DNS record
- **THEN** the change requires reviewed platform configuration and is not inferred from an ordinary image release request

### Requirement: Release requests cannot supply executable configuration
The platform release path SHALL use only platform-owned configuration and validated release metadata. It SHALL NOT check out application code, execute application-provided scripts, or apply application-supplied manifests as part of release automation.

#### Scenario: Release request contains additional configuration
- **WHEN** a release request includes or references scripts, manifests, configuration overlays, or other content beyond the registered release metadata
- **THEN** the platform ignores or rejects that content and deploys only the registered platform configuration with the validated image digest
