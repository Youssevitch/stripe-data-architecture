```mermaid
erDiagram
  dim_date ||--o{ fact_payment : "date_sk"
  dim_currency ||--o{ fact_payment : "currency_sk"
  dim_merchant ||--o{ fact_payment : "merchant_sk"
  dim_customer ||--o{ fact_payment : "customer_sk"
  dim_payment_method ||--o{ fact_payment : "payment_method_sk"

  dim_date ||--o{ fact_invoice : "date_sk"
  dim_currency ||--o{ fact_invoice : "currency_sk"
  dim_merchant ||--o{ fact_invoice : "merchant_sk"
  dim_customer ||--o{ fact_invoice : "customer_sk"

  dim_date ||--o{ fact_balance_transaction : "date_sk"
  dim_currency ||--o{ fact_balance_transaction : "currency_sk"
  dim_merchant ||--o{ fact_balance_transaction : "merchant_sk"
