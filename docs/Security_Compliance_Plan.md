# Security & Compliance Plan
Scope: Stripe-like data platform integrating OLTP (payments), OLAP (analytics), and NoSQL (logs/features). This plan covers control objectives, specific controls, and operational procedures mapped to PCI-DSS, GDPR, and CCPA.

---

## 1) Data Classification & Scope
**Levels**
- P0 – **PAN, full card data** (never stored here; use network tokenization/PSP vault)
- P1 – **Sensitive personal data:** names, addresses, phone, email (tokenized/hashed here)
- P2 – **Operational identifiers:** customer_id, payment_id, merchant_id (pseudonymous)
- P3 – **Telemetry/logs/features:** event JSON, model inferences (sanitized), aggregated analytics

**Scope**
- **OLTP**: P1/P2 (no PAN). Only tokens/hashes (e.g., `email_hash`, device fingerprint).
- **OLAP**: P2/P3; aggregated & masked data only.
- **NoSQL**: P2/P3; logs/features/inferences without raw PII.
- **Secrets/KMS**: outside DBs (cloud KMS/HSM).

---

## 2) Encryption & Key Management
- **In transit**: TLS 1.2+ everywhere (client↔DB, service↔broker, broker↔consumer).
- **At rest**: 
  - OLTP/OLAP/NoSQL volumes encrypted (AES-256). 
  - Object storage (backups, exports) with bucket/server-side encryption + bucket policies.
- **Keys**: Cloud **KMS** (CMK), automatic rotation (≤ 365 days), dual control for key admin, per-env keys (dev/stage/prod).
- **Secrets**: Manager/Vault (env-scoped), short-lived tokens (OIDC), no secrets in code or notebooks.

---

## 3) Access Control (RBAC/ABAC)
- **Principle of least privilege**; deny-by-default network policies.
- **Roles**
  - `oltp_writer`: write to OLTP hot path (payments), no read to other schemas.
  - `oltp_reader`: read-only OLTP (limited columns).
  - `olap_loader`: write facts/aggregates; read only dims.
  - `olap_analyst`: read facts/aggregates; cannot read raw NoSQL docs.
  - `nosql_writer` (events/features), `nosql_reader` (support tooling).
  - `sec_auditor`: read audit logs/offsets, not business data.
- **Column/row security**
  - Mask/hash columns like `email_hash`, never store raw email.
  - Row-level security by `merchant_id` for client-facing analytics.
- **Example (Postgres)**:
  ```sql
  -- Analysts see masked email only
  CREATE ROLE olap_analyst;
  GRANT SELECT ON ALL TABLES IN SCHEMA analytics TO olap_analyst;

  -- Masking via view
  CREATE VIEW payment_masked AS
  SELECT payment_id, merchant_id, customer_id, amount_cents, currency_code, status,
         NULL::text AS location_ip,            -- drop IP
         device_type,
         email_hash                             -- hash only
  FROM payment;
  GRANT SELECT ON payment_masked TO olap_analyst;
  REVOKE ALL ON TABLE payment FROM olap_analyst;

## 4) Logging, Auditing, Monitoring
- **Audit trails** (immutable/append-only):
  - DDL and privileged actions (e.g., CloudTrail/AzureActivity).
  - Data pipeline runs, offsets, failures, retries (orchestrator logs).
  - **Model inference logs** (inputs, outputs, scores, decisions) for explainability and review.
- **SIEM**: Centralize DB/auth/broker logs; alert on:
  - Unusual IPs/geos, role escalation, mass export, full-table scans.
  - Fraud score spikes, drift in model predictions.
- **Time sync:** NTP/chrony; timestamps in UTC ISO 8601.
- **Integrity:** object storage with versioning + **WORM** for critical logs.

---

## 5) Data Minimization, Retention, Erasure
- **Minimize:** store only tokens/hashes; **no PAN**; IPs truncated or hashed.
- **Retention:**
  - OLTP: transactional records per finance/audit policy (e.g., 7–10 years).
  - NoSQL telemetry/logs: 90 days (ops) and **13 months** (inference audit).
  - OLAP aggregates: retained; anonymized data.
- **Right to Access/Erasure (GDPR):**
  - Locate all records by `customer_id` (pseudonymous key).
  - Delete/anonymize in OLTP and NoSQL; preserve non-identifying aggregates.
  - Keep an **erasure job log** with timestamps, object counts.

**Erasure checklist**
1. Verify identity & scope.  
2. Search `customer_id` across OLTP (`customer`, `payment`, `invoice`, …), NoSQL (`doc_event`, `ml_feature_store`, `model_inference_log`, `feedback_*`).  
3. Soft-delete where legally required to keep accounting; otherwise hard-delete/pseudonymize.  
4. Rebuild OLAP aggregates if required.  
5. Record evidence in erasure runbook.

---

## 6) Network & Environment Segmentation
- Separate **prod/stage/dev** accounts and VPCs.
- Private subnets for DBs (no public IP); bastion or SSM Session Manager for admin.
- Ingress via API Gateway + WAF (OWASP Top 10 protections); rate limiting/bot protection.
- Egress controls on ETL workers; allow only OLTP/OLAP/NoSQL and KMS endpoints.

---

## 7) PCI-DSS, GDPR, CCPA Mappings (selected)
- **PCI-DSS**: no PAN storage; network segmentation; strong cryptography; unique IDs; MFA; logging; quarterly scans; change control.
- **GDPR**: lawfulness (contract), minimization, purpose limitation, storage limitation, integrity/confidentiality, DPIA for fraud models, DSRs (access/erasure).
- **CCPA/CPRA**: notice, opt-out of sale/sharing, access/deletion rights, sensitive data limitations.

---

## 8) Model Risk Management (ML)
- **Governance:** model registry (name/version/owner), approval workflow and change log.
- **Monitoring:** performance, drift (feature/population), fairness metrics and thresholds.
- **Controllability:** human-in-the-loop for high-risk decisions (e.g., auto-decline threshold).
- **Reproducibility:** snapshot of features, code version, and parameters in `model_inference_log`.
- **Rollback:** ability to pin previous model version instantly.

---

## 9) Incident Response (IR) & BCP/DR
- **IR:** triage (sev1/2/3), containment, forensics, comms, post-mortem with tracked actions.
- **RTO/RPO:** OLTP RTO ≤ 15m; RPO ≤ 5m (async replicas, PITR).
- **Backups:** daily full + WAL/redo; quarterly restore tests; cross-region replication.

---

## 10) Compliance Automation (evidence)
- **Policies-as-code:** Terraform policy sets / OPA guardrails (enforce encryption, block public buckets).
- **Controls-as-queries (scheduled):**
  - Users with admin but no MFA
  - Buckets without server-side encryption
  - DBs with public endpoints
- **Attestations:** changelog of control checks; exportable reports for audits.

---

## 11) Developer Hygiene
- Pre-commit hooks (secret scan); SAST/DAST in CI.
- Data contracts (schema ownership & change review).
- Redaction in logs and downstream datasets.
- **Sample hashing helper:**
  ```python
  import hashlib
  def hash_email(email: str) -> str:
      return hashlib.sha256(email.strip().lower().encode()).hexdigest()
