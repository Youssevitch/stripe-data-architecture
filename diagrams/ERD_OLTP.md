```mermaid
erDiagram
  %% Reference Data
  country ||--o{ merchant : lives_in
  country ||--o{ customer : lives_in
  currency ||--o{ payment : uses
  currency ||--o{ plan : uses
  currency ||--o{ invoice : uses
  currency ||--o{ payout : uses
  currency ||--o{ balance_transaction : uses

  %% Core Entities
  merchant ||--o{ payment : processes
  merchant ||--o{ plan : offers
  merchant ||--o{ product : owns
  merchant ||--o{ invoice : issues
  merchant ||--o{ payout : settles
  merchant ||--o{ balance_transaction : records

  customer ||--o{ payment : makes
  customer ||--o{ subscription : subscribes
  customer ||--o{ invoice : billed
  customer ||--o{ payment_method : uses

  %% Billing / Subscription
  plan ||--o{ subscription : includes
  subscription ||--o{ invoice : generates
  invoice ||--o{ invoice_item : contains
  product ||--o{ invoice_item : appears_on

  %% Payments
  payment ||--o{ refund : may_trigger
  payment ||--o{ chargeback : may_result
  payment ||--o{ fraud_signal : flagged_by
