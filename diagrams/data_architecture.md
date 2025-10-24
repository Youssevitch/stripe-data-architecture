```mermaid
flowchart LR
  subgraph OLTP
    P[(payment)]
    I[(invoice)]
    BT[(balance_txn)]
  end
  subgraph CDC/Stream
    T[(topic_payment_events)] --> C[Consumer]
  end
  subgraph OLAP
    FP[(fact_payment)]
    AP[(agg_daily_merchant_payment)]
  end
  subgraph NoSQL
    E[doc_event]
    FS[ml_feature_store]
    IL[model_inference_log]
  end
  P -- triggers --> T
  C --> FP --> AP
  FS --> IL