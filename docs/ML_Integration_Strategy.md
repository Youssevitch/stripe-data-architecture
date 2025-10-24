# ML Integration Strategy (Fraud)

## Objectives
- Real-time fraud assessment at payment authorization time.
- Explainable, auditable decisions with minimal PII.
- Continuous monitoring and easy rollback.

## Data Flow
1. **Features**: `ml_feature_store` provides latest snapshot per entity (`payment`, `customer`) via `v_ml_feature_latest`.
2. **Model**: logistic regression (or rules) on features: `amount_cents`, device flags, `txns_24h`, `card_velocity`, `ip_risk_high`.
3. **Serving**: function `score_payment_id()` assembles features, scores, and writes to `model_inference_log`.
4. **Decisions**: policy thresholds (`decline`, `review`, `approve`) configurable per region/merchant.
5. **Monitoring**: drift check (feature means), outcome correlation (scores vs. `status`), and alerting hooks.

## Online/Offline Parity
- Training uses the same feature definitions as online (source-of-truth: `v_ml_feature_latest`).
- Robust scaling applied consistently (persist scalers in prod).

## Governance & Audit
- `model_inference_log` keeps: timestamp, model name/version, input features (JSON), output (score), decision.
- Version bumps recorded; rollback by pinning previous version.

## Rollout Plan
- Shadow mode → Review-only → Gradual % traffic with thresholds.
- Merchant-specific thresholds and allow lists.
- Human-in-the-loop queue for `review`.

## Future Enhancements
- Proper feature store (Feast/Redis), real Kafka topics, Spark/Flink for streaming transforms.
- Better labels (chargeback windows), AUC/PR curves in a separate evaluation notebook.
- Differential privacy for training exports; explainability with SHAP.
