# Stripe Data Architecture — OLTP + OLAP + NoSQL + Pipelines + ML

End-to-end, runnable demo of a Stripe-like data platform that integrates:
- **OLTP** (ACID, normalized) for payments, billing, payouts  
- **OLAP** (star schema + pre-aggregations) for analytics  
- **NoSQL** (documents, features, inference logs, FTS)  
- **Pipelines** (batch ELT + streaming/CDC simulation)  
- **ML** (toy fraud model, online scoring, logging, monitoring)  

This repo is organized for **VS Code + Jupyter notebooks** and aligns with the bootcamp deliverables (slides, code, and a short screen recording).

---

## Folder Structure

```
stripe-data-architecture/
├── notebooks/
│   ├── 01_OLTP_Modeling.ipynb
│   ├── 02_OLAP_Modeling.ipynb
│   ├── 03_NoSQL_Modeling.ipynb
│   ├── 04_Data_Pipeline.ipynb
│   └── 05_ML_Integration.ipynb
├── pipelines/
│   ├── main_pipeline.py
│   ├── streaming_pipeline.py
│   └── etl_config.example.yaml
├── docs/
│   ├── NoSQL_Data_Model.md
│   ├── Data_Pipeline_Architecture.md
│   ├── Security_Compliance_Plan.md
│   └── ML_Integration_Strategy.md
├── diagrams/
│   ├── ERD_OLTP.png
│   ├── ERD_OLAP.png
│   ├── data_architecture.png
│   ├── streaming_pipeline.png
│   ├── ERD_OLTP.md
│   ├── ERD_OLAP.md
│   ├── data_architecture.md
│   └── streaming_pipeline.md
├── data/                                        
│   ├── oltp.db
│   ├── olap.db
│   └── nosql.db
└── README.md
```

---

## Quick Start

### 1) Create & select your Python environment
In VS Code terminal (project root):

```bash
# macOS/Linux
python -m venv .venv
source .venv/bin/activate

# Windows PowerShell
# python -m venv .venv
# .\.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
python -m pip install ipykernel jupyter pandas numpy pyyaml scikit-learn
python -m ipykernel install --user --name stripe-venv --display-name "Python (.venv - stripe)"
```

VS Code:
- Command Palette → **Python: Select Interpreter** → choose your `.venv`.
- Command Palette → **Jupyter: Select Kernel** → **Python (.venv - stripe)**.
- Trust the notebooks if prompted; restart kernel once.

### 2) Config file
Copy the safe example config and edit locally if needed:
```bash
cp pipelines/etl_config.example.yaml pipelines/etl_config.yaml
```

### 3) Run notebooks in order (top → bottom)
1. `notebooks/01_OLTP_Modeling.ipynb`  
   - Creates **OLTP** schema & seeds sample data.
2. `notebooks/02_OLAP_Modeling.ipynb`  
   - Builds **OLAP star** (dims/facts) + **pre-aggregations** (agg tables).
3. `notebooks/03_NoSQL_Modeling.ipynb`  
   - Creates **NoSQL** docs (JSON), feature store, inference logs, FTS.
4. `notebooks/04_Data_Pipeline.ipynb`  
   - Sets up **CDC simulation** (triggers → topic table) and **streaming consumer** (OLTP → OLAP facts + incremental daily agg). Includes a **batch full refresh**.
5. `notebooks/05_ML_Integration.ipynb`  
   - Assembles features, trains tiny logistic model (sklearn/NumPy), **scores** payments in real time, writes to `model_inference_log`, basic drift/perf checks.

> Output DBs are created under `data/`:
> - `oltp.db`, `olap.db`, `nosql.db`.

---

## Pipelines (CLI)

Minimal scripts mirror the notebook logic so you can run a “pipeline” outside notebooks.

Install deps (if not already):  
```bash
python -m pip install pandas numpy pyyaml
```

Run:
```bash
# Batch: rebuild OLAP facts + pre-aggregations
python pipelines/main_pipeline.py --mode batch

# Streaming: consume CDC events from topic_payment_events and update OLAP incrementally
python pipelines/main_pipeline.py --mode stream

# or thin wrapper with defaults
python pipelines/streaming_pipeline.py
```

Config template (`pipelines/etl_config.example.yaml`):
```yaml
data_dir: "../data"
oltp_db: "../data/oltp.db"
olap_db: "../data/olap.db"

stream:
  topic: "topic_payment_events"
  max_batch: 100
  loops: 5
  sleep_seconds: 0.3

ml_thresholds:
  decline: 0.90
  review: 0.70
```

---

## What’s Implemented (by layer)

### OLTP (Step 1)
- 3NF schema with **payments**, **refunds**, **chargebacks**, **invoices**, **subscriptions**, **payouts**, **balance transactions**, **fraud_signal** (key/value), plus **country/currency**.
- Indexes for hot queries (e.g., `(merchant_id, created_at)`).
- Pseudonymous IDs; sensitive fields hashed/tokens only.

### OLAP (Step 2)
- **Star schema**: `dim_date`, `dim_currency`, `dim_merchant` (SCD-ready), `dim_customer`, `dim_payment_method`, `dim_product`; facts: `fact_payment`, `fact_invoice`, `fact_balance_transaction`.
- **Pre-aggregations**: daily per-merchant dashboards (payments/invoices/balance net).
- Time series & window queries (rolling 7d, rates).

### NoSQL (Step 3)
- **doc_event** (JSON logs) with **generated columns** for indexed paths.
- **ml_feature_store** + `v_ml_feature_latest` (append-only with latest view).
- **model_inference_log** (inputs/outputs/scores/decision).
- **feedback_fts** (FTS5) or fallback table with LIKE.

### Pipelines (Step 4)
- **CDC simulation**: SQLite triggers on `payment` → `topic_payment_events`.
- **Streaming consumer**: applies upserts to `fact_payment` and **incrementally** refreshes affected `(merchant, day)` rows in `agg_daily_merchant_payment`.
- **Batch**: full refresh of facts and pre-aggs.

### Security & Compliance (Step 5)
- `docs/Security_Compliance_Plan.md`: encryption in transit/at rest, RBAC/ABAC, masking, retention/erasure workflows, SIEM, PCI/GDPR/CCPA mapping, IR/BCP/DR, ML governance.

### ML Integration (Step 6)
- Feature assembly from OLTP + `v_ml_feature_latest`.
- Toy **logistic regression** (sklearn fallback to NumPy).
- **Online scoring** function `score_payment_id(payment_id)`, writes to `model_inference_log`.
- Simple **drift** & **performance proxy** checks.

---

## Deliverables Checklist

### A) Notebooks
- [ ] 01 OLTP Modeling — schema + seed + sanity queries  
- [ ] 02 OLAP Modeling — star + pre-aggs + example analytics  
- [ ] 03 NoSQL Modeling — docs, features, inferences, FTS, joins  
- [ ] 04 Data Pipeline — CDC triggers + stream consumer + batch  
- [ ] 05 ML Integration — train/score/log/monitor

### B) Docs
- [ ] `docs/NoSQL_Data_Model.md`  
- [ ] `docs/Data_Pipeline_Architecture.md`  
- [ ] `docs/Security_Compliance_Plan.md`  
- [ ] `docs/ML_Integration_Strategy.md`

### C) Slides
- [ ] Architecture overview (OLTP/OLAP/NoSQL)  
- [ ] ERD + star schema + pre-aggs  
- [ ] Pipeline (batch + streaming/CDC)  
- [ ] Security/Compliance bullets  
- [ ] ML (serving + monitoring)

### D) Pipelines
- [ ] `pipelines/main_pipeline.py`, `streaming_pipeline.py`, `etl_config.example.yaml`  
- [ ] README usage instructions (above)

### E) Video (60–90s)
- [ ] Show `04_Data_Pipeline.ipynb`: insert/update a payment (events created), run streaming consumer, show OLAP fact & agg updated  
- [ ] Optionally show `05_ML_Integration.ipynb`: score `pay_3` vs `pay_1`, show `model_inference_log`

---

## Troubleshooting

- **Notebook cell “never finishes”**  
  Kernel not attached: install `ipykernel` in your venv and select **Python (.venv - stripe)** as the Jupyter kernel. Restart kernel.

- **`oltp.db` not found**  
  Run Step 1 notebook first; confirm `data/oltp.db` exists.

- **Permission/lock errors**  
  Close other tools using the DB; VS Code → “Restart Kernel”; retry.

- **FTS not available**  
  The notebook falls back to a regular table with `LIKE` queries.

---

## Design Choices & Scalability

- **Sharding**: OLTP shard by `merchant_id`.  
- **OLAP**: columnar warehouse (Snowflake/BigQuery/Redshift) with partition on date, cluster by merchant.  
- **Streaming**: replace topic table with **Kafka** (Debezium CDC) + a small Python consumer or Flink/Spark.  
- **Features**: move to **Feast/Redis/DynamoDB** for online serving.  
- **Security**: enforce RBAC, KMS, masking, SIEM in cloud; implement DSR workflows.

---

## License & Credits
- Educational project for a data engineering/DS bootcamp.  
- Replace this section with your chosen license if needed.

---

### Maintainer Notes
- Keep notebooks **deterministic**; avoid relying on external services.  
- Prefer **idempotent** loads (upserts) and **append-only** logs for auditability.  
