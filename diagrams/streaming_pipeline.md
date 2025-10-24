``mermaid
flowchart LR
  P[(payment)] -- trigger --> T[(topic_payment_events)]
  T -- poll --> Cons[Streaming Consumer]
  Cons --> FP[(fact_payment)]
  FP --> AP[(agg_daily_merchant_payment)]