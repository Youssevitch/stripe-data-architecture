# NoSQL Data Model (Stripe – Logs, Features, Feedback, Inference)

## Purpose
Handle semi/unstructured data (logs, clickstream, feedback, ML features/inferences) with flexible schema and fast lookups on hot paths; keep natural keys to join with OLTP/OLAP.

## Stores & Schemas
### 1) `doc_event` (document store)
- **Use case:** access/error/session/click logs
- **Key fields:** `_id (PK)`, `ts`, `type`, `doc (JSON)`
- **Generated columns (indexed):** `merchant_id`, `customer_id`, `payment_id`, `ip`, `device_type`
- **Why:** flexible JSON; generated columns give indexable fields without rigid schema.

### 2) `ml_feature_store` (feature history)
- **Use case:** append-only feature snapshots for `customer`, `payment`, `merchant`
- **Fields:** `entity_type`, `entity_id`, `namespace`, `features (JSON)`, `ts`, `version`
- **View:** `v_ml_feature_latest` shows latest snapshot per entity+namespace
- **Why:** online scoring needs fast latest features but also historical audits.

### 3) `model_inference_log` (online decisions)
- **Use case:** fraud decisions for payments
- **Fields:** `ts`, `model_name`, `model_version`, `entity_type`, `entity_id`, `input_features (JSON)`, `output (JSON)`, `score`, `decision`
- **Why:** auditability, drift monitoring, compliance.

### 4) `feedback_fts` (or `feedback`)
- **Use case:** customer feedback search
- **Fields:** `merchant_id`, `customer_id`, `channel`, `content`, `rating`, `ts`
- **Why:** full-text search to find topics like “refund” or “chargeback”.

## Indexing Strategy
- **Time filters:** index `ts` on all time-series tables.
- **Hot paths:** indexes on `merchant_id`, `customer_id`, `payment_id`.
- **Text search:** FTS5 (fallback to `LIKE` if not supported).
- **Feature access:** composite index on `(entity_type, entity_id, namespace, ts)`.

## Embedding vs Referencing
- **Embed** volatile, event-specific attributes in `doc` (e.g., headers, UA).
- **Reference** stable cross-entity keys: `payment_id`, `customer_id`, `merchant_id` for joins.
- **Rationale:** preserves flexibility while keeping relational links for analytics.

## Integration with OLTP/OLAP
- **Keys:** natural keys reused across systems.
- **CDC/Streaming:** logs and inferences append-only; features upsert by new timestamp.
- **Joins:** NoSQL → OLTP (`payment`) to enrich events; OLAP consumes summarized views.

## Security & Compliance
- **Minimize PII in docs**; store hashes/tokens of emails/ips when possible.
- **Encryption at rest + in transit** (KMS-managed keys in production).
- **RBAC:** separate roles for read logs vs. write inferences vs. admin.
- **Retention:** logs 90 days (ops), inferences 13 months (audit), features per policy.
- **Right-to-erasure:** locate by `customer_id` token; purge events/features; keep anonymized aggregates.
- **Audit:** inference logs are the source of truth for automated decisions.

## Example Queries (already in notebook)
- High-risk events by time window
- Latest features per entity
- Join inferences ↔ features
- Full-text search feedback
- Cross-join events ↔ OLTP payments

## Production Mapping (suggested)
- **Documents/Features:** MongoDB or DynamoDB
- **Search:** OpenSearch/Elasticsearch
- **Online Features:** Redis + Feast/DynamoDB
- **Streaming:** Kafka topics per domain (`events.access`, `ml.features`, `ml.inferences`)
