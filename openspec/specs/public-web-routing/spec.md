# public-web-routing Specification

## Purpose

Provides shared, secure public web access to applications running on the Infomaniak KaaS cluster, with reusable hostname routing, public DNS, and automated certificate management.

## Requirements

### Requirement: Shared public web entry point
The cluster SHALL expose public web applications through one shared load-balancer address while application backend Services remain ClusterIP and are not exposed through NodePort or individual public load balancers.

#### Scenario: Entry point becomes ready
- **WHEN** the shared public routing configuration is reconciled
- **THEN** it reports a ready state and one externally reachable IP address shared by the configured web hostnames

#### Scenario: Backend remains private
- **WHEN** the portfolio routing configuration is applied
- **THEN** the portfolio Service remains ClusterIP with no NodePort and no dedicated public load balancer

### Requirement: Portfolio test hostname routing
The system SHALL route `guillermo-ortiz.com` and `www.guillermo-ortiz.com` to the portfolio backend without enabling a catch-all route for unrelated hostnames.

#### Scenario: Apex serves the portfolio
- **WHEN** a client requests `/` from `https://guillermo-ortiz.com`
- **THEN** the portfolio backend returns its HTML successfully

#### Scenario: WWW serves the portfolio
- **WHEN** a client requests `/` from `https://www.guillermo-ortiz.com`
- **THEN** the same portfolio backend returns its HTML successfully

#### Scenario: Unconfigured hostname is rejected
- **WHEN** a request reaches the shared entry point with an unconfigured HTTP Host or TLS SNI value
- **THEN** it is not routed to the portfolio backend

### Requirement: Automated HTTPS certificates
Public web certificates SHALL be issued and renewed automatically, and certificate private keys SHALL remain in Kubernetes Secrets rather than repository files or deployment logs.

#### Scenario: Certificate covers both test hostnames
- **WHEN** the production certificate becomes ready
- **THEN** it is valid for both `.com` web hostnames and browsers can validate HTTPS for each hostname

#### Scenario: Plain HTTP is upgraded
- **WHEN** a client requests either test hostname over plain HTTP
- **THEN** the entry point redirects the request to HTTPS on the same hostname

#### Scenario: Private key handling is audited
- **WHEN** repository contents and deployment output are reviewed
- **THEN** they contain no certificate private key material

### Requirement: Web DNS preserves mail configuration
The `.com` DNS change SHALL add only the public web records required for the shared entry point and SHALL preserve all existing mail and email-authentication records.

#### Scenario: Web records resolve correctly
- **WHEN** public DNS is queried after the web cutover
- **THEN** the apex resolves to the shared entry-point IP and `www` resolves to the same web destination

#### Scenario: Mail records remain intact
- **WHEN** the `.com` zone is compared with its pre-change export
- **THEN** MX, SPF, DKIM, autoconfig, and autodiscover values are unchanged

#### Scenario: Live production domain is untouched
- **WHEN** the historical `.com` test was completed before the separate `.es` cutover
- **THEN** `guillermoortiz.es` and `www.guillermoortiz.es` retained their previous DNS destinations and continued serving normally at that time

### Requirement: Public routing can be withdrawn safely
The system SHALL allow the `.com` public web test to be removed or rolled back without deleting application mail DNS records or changing the live `.es` website.

#### Scenario: Web test is rolled back
- **WHEN** the `.com` web records or public routes are removed during rollback
- **THEN** mail DNS remains intact and the `.es` website continues serving from its then-current provider

### Requirement: Production `.es` hostname routing
The shared Gateway SHALL route `guillermoortiz.es` and `www.guillermoortiz.es` to the portfolio backend while continuing to serve the `.com` hostnames and without enabling a catch-all route.

#### Scenario: `.es` apex serves the portfolio
- **WHEN** a client requests `/` from `https://guillermoortiz.es`
- **THEN** the portfolio backend returns its HTML successfully through the shared entry point

#### Scenario: `.es` WWW serves the portfolio
- **WHEN** a client requests `/` from `https://www.guillermoortiz.es`
- **THEN** the same portfolio backend returns its HTML successfully through the shared entry point

#### Scenario: Existing `.com` routes remain available
- **WHEN** a client requests `/` from `https://guillermo-ortiz.com` or `https://www.guillermo-ortiz.com`
- **THEN** the portfolio backend continues to return its HTML successfully

#### Scenario: Unconfigured hostname is still rejected
- **WHEN** a request reaches the shared entry point with an unconfigured HTTP Host or TLS SNI value
- **THEN** it is not routed to the portfolio backend

#### Scenario: Backend remains private
- **WHEN** the `.es` routing is configured
- **THEN** the portfolio Service remains ClusterIP with no NodePort and no dedicated public load balancer

### Requirement: Automated HTTPS certificate for `.es`
The system SHALL issue and renew a certificate valid for both `.es` hostnames automatically, validate initial issuance with staging before production, and keep private keys only in Kubernetes Secrets.

#### Scenario: `.es` certificate covers both hostnames
- **WHEN** the production `.es` certificate becomes ready
- **THEN** it is valid for `guillermoortiz.es` and `www.guillermoortiz.es`, and browsers can validate HTTPS for each hostname

#### Scenario: `.es` plain HTTP is upgraded
- **WHEN** a client requests either `.es` hostname over plain HTTP
- **THEN** the entry point redirects the request to HTTPS on the same hostname

#### Scenario: Staging certificate is cleaned up after production validation
- **WHEN** production issuance succeeds and both `.es` HTTPS hostnames return the portfolio with trusted certificates
- **THEN** the temporary staging Certificate and Secret are removed and the production `.es` Secret remains in the `networking` namespace

#### Scenario: Private key handling is audited
- **WHEN** repository contents and deployment output are reviewed
- **THEN** they contain no `.es` certificate private key material

### Requirement: `.es` DNS cutover preserves mail and verification records
The `.es` DNS cutover SHALL change only the apex web `A` record and `www` web `CNAME`, preserving all existing mail, authentication, and domain-verification records.

#### Scenario: `.es` web records resolve to the shared entry point
- **WHEN** public DNS is queried after the cutover through the authoritative Infomaniak servers
- **THEN** the `.es` apex resolves to the shared Gateway IP and `www` resolves to the same web destination

#### Scenario: `.es` mail and verification records remain intact
- **WHEN** the `.es` zone is compared with its fresh pre-cutover export
- **THEN** MX, SPF, DKIM, the domain verification TXT record, `autoconfig`, and `autodiscover` values are unchanged and no AAAA or CAA record is added

#### Scenario: `.com` remains unchanged
- **WHEN** the `.es` cutover is completed
- **THEN** both `.com` hostnames retain their DNS destinations and continue serving the portfolio over HTTPS

### Requirement: Bounded `.es` cutover failure handling
The `.es` cutover SHALL have a 15-minute health-attempt budget and immediate abort sequence unless the owner explicitly directs continued cluster diagnosis instead of rollback; any exception SHALL be recorded with actual recovery time.

#### Scenario: Cutover becomes healthy within budget
- **WHEN** both `.es` hostnames serve trusted HTTPS and expected HTTP redirects within 15 minutes of the first DNS edit
- **THEN** the cutover proceeds to staging cleanup and acceptance activities

#### Scenario: Blocking failure requires immediate abort
- **WHEN** an unrecoverable Gateway, route, DNS, or ACME failure prevents further progress
- **THEN** `.es` Certificate reconciliation shutdown is initiated and fresh pre-cutover web records are restored immediately without waiting for ACME descendant cleanup

#### Scenario: Health budget expires
- **WHEN** 15 minutes elapse before both `.es` hostnames are healthy
- **THEN** the same immediate abort sequence runs without further manual issuance attempts or waiting for pending certificate cleanup before DNS restoration

#### Scenario: Aborted production certificate is not recreated
- **WHEN** production listeners were applied before an abort
- **THEN** both `.es` listeners and both `.es` Certificate objects are absent after cleanup, and the production Certificate remains absent after another Gateway reconciliation

#### Scenario: Client recovery includes the DNS cache tail
- **WHEN** fresh pre-cutover records are restored after an abort
- **THEN** client recovery is verified only after applicable cached cluster responses expire, and the 15-minute health-attempt deadline is not represented as the total outage bound

#### Scenario: Owner explicitly continues cluster diagnosis
- **WHEN** the owner declines rollback and explicitly directs continued cluster diagnosis after an abort or deadline
- **THEN** the decision, root cause, actual recovery time, and resulting health evidence are recorded without claiming the 15-minute budget was met

### Requirement: `.es` cutover has a time-limited provider rollback
The system SHALL allow immediate rollback by restoring only fresh pre-cutover web records while Azure custom-domain bindings and certificates remain valid, without deleting mail DNS or the Azure resource.

#### Scenario: Rollback validity is established
- **WHEN** preflight completes
- **THEN** the fresh rollback records and Azure custom-domain binding/certificate validity are recorded, and documentation does not promise DNS-only rollback beyond that validity

#### Scenario: `.es` web records are restored during the valid rollback window
- **WHEN** the fresh pre-cutover `.es` apex `A` and `www` `CNAME` values are restored while the Azure bindings and certificates remain valid
- **THEN** `guillermoortiz.es` and `www.guillermoortiz.es` serve from the previous Azure Static Web Apps destination again

#### Scenario: Mail DNS remains intact during rollback
- **WHEN** the `.es` rollback completes
- **THEN** MX, SPF, DKIM, the domain verification TXT record, `autoconfig`, and `autodiscover` are unchanged

#### Scenario: Shared infrastructure is preserved
- **WHEN** the `.es` cutover is rolled back
- **THEN** the shared Gateway and its LoadBalancer IP remain available for the `.com` hostnames

### Requirement: Platform ownership of public web configuration
The platform repository SHALL govern the shared public Gateway, controller bootstrap, certificate configuration, DNS procedures, and application HTTPRoutes. Application repositories SHALL NOT maintain an independent public-routing control path.

#### Scenario: Routing configuration is inspected after extraction
- **WHEN** the portfolio and shared public web configuration are inspected
- **THEN** the shared networking resources and portfolio routes have one platform-owned source of truth and the application repository cannot independently reconcile them

#### Scenario: Routing configuration moves to the platform
- **WHEN** the platform adopts the existing routing resources
- **THEN** the shared Gateway and its generated LoadBalancer Service are not intentionally recreated, its public address remains unchanged, and all four existing portfolio hostnames continue serving with trusted HTTPS

### Requirement: Application releases preserve shared public infrastructure
An ordinary application image release SHALL NOT change Cilium, cert-manager, ClusterIssuers, shared Gateway listeners or certificates, DNS records, or the shared public address. It SHALL reconcile only the registered application's platform-owned release resources and routes.

#### Scenario: Portfolio image release completes
- **WHEN** a portfolio release changes only its image digest
- **THEN** shared cluster infrastructure and DNS are unchanged, the same public address is retained, and the release is verified through all existing portfolio hostnames

#### Scenario: Release requests routing-specific change
- **WHEN** an application image release also requires a new or changed hostname, certificate, listener, or DNS destination
- **THEN** the ordinary release path does not make that change and a separately reviewed platform routing change is required
