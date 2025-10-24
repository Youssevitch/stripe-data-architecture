# Data Pipeline Architecture (Batch + Streaming + CDC Simulation)

## Goals
- Near real-time analytics for payments
- Reliable batch rebuilds for consistency
- Simple, auditable CDC using triggers → topic tables (no external infra)

## Components
- **OLTP**: normalized source of truth (`payment`, `invoice`, …)
- **CDC Triggers**: on `payment` publish to `topic_payment_events`
- **Metadata**: `_meta_offsets`, `_meta_watermark` (bookmarks)
- **Streaming Consumer** (notebook functions): reads topic → upserts `fact_payment` → incrementally updates `agg_daily_merchant_payment`
- **Batch ELT**: full rebuild of facts and pre-aggregations (idempotent)
- **OLAP**: star schema (dim_*, fact_*, agg_*)

## Flow
1. **Write**: OLTP insert/update/delete on `payment` ⇒ trigger emits event.
2. **Publish**: `topic_payment_events` stores event with payload snapshot (post-image).
3. **Consume**: notebook consumer reads new IDs after `_meta_offsets.last_id`.
4. **Transform/Load**: upsert `fact_payment` (resolve SKs) and refresh only affected (merchant, date) rows in `agg_daily_merchant_payment`.
5. **Reconcile**: nightly batch job full-refreshes facts/aggregates for consistency.

## SLAs & Recovery
- **Streaming**: near real-time (seconds). If consumer crashes, offset ensures replay.
- **Batch**: scheduled (e.g., nightly) — rebuilds and validates.
- **Idempotency**: upserts by natural key (`payment_id`), aggregates recomputed per key.

## Observability (simple)
- Topic row count growth
- Events processed per run
- Recompute duration per aggregate
- Spot checks: fact vs agg coherence

## Security
- Minimal PII in payloads; pseudonymized IDs.
- Encrypted at rest/in transit in production.
- RBAC: separate roles for triggers (publish) and consumers (read-only + load to OLAP).
