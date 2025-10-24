#!/usr/bin/env python3
import argparse, sqlite3, json, time, pathlib, sys, yaml

def connect(db_path):
    con = sqlite3.connect(db_path, timeout=3, isolation_level=None)
    con.execute("PRAGMA foreign_keys = ON;")
    return con

def load_config(path):
    with open(path, "r") as f:
        return yaml.safe_load(f)

def resolve_paths(cfg, base_dir):
    def p(s): return (base_dir / s).resolve().as_posix()
    cfg["oltp_db"] = p(cfg.get("oltp_db", "../data/oltp.db"))
    cfg["olap_db"] = p(cfg.get("olap_db", "../data/olap.db"))
    return cfg

# --- Batch rebuild (facts + pre-aggregations) ---
def full_refresh_facts_and_aggs(olap, oltp):
    # attach oltp to olap session for easy selects
    olap.execute(f"ATTACH DATABASE '{oltp}' AS oltp;")

    # Facts
    olap.executescript("""
    DELETE FROM fact_payment;
    INSERT OR REPLACE INTO fact_payment(
      payment_id, merchant_sk, customer_sk, payment_method_sk, currency_sk, date_sk,
      amount_cents, status, is_fraud_suspected, fraud_score
    )
    SELECT
      p.payment_id,
      dm.merchant_sk,
      dc.customer_sk,
      dpm.payment_method_sk,
      dcur.currency_sk,
      dd.date_sk,
      p.amount_cents,
      p.status,
      p.is_fraud_suspected,
      p.fraud_score
    FROM dim_merchant dm
    JOIN oltp.payment p ON p.merchant_id = dm.merchant_id AND dm.is_current=1
    LEFT JOIN dim_customer dc ON dc.customer_id = p.customer_id
    LEFT JOIN dim_payment_method dpm ON dpm.payment_method_id = p.payment_method_id
    LEFT JOIN dim_currency dcur ON dcur.currency_code = p.currency_code
    LEFT JOIN dim_date dd ON dd.date_iso = substr(p.created_at,1,10);

    DELETE FROM fact_invoice;
    INSERT OR REPLACE INTO fact_invoice(
      invoice_id, merchant_sk, customer_sk, subscription_id, currency_sk, date_sk,
      amount_due_cents, status
    )
    SELECT
      i.invoice_id,
      dm.merchant_sk,
      dc.customer_sk,
      i.subscription_id,
      dcur.currency_sk,
      dd.date_sk,
      i.amount_due_cents,
      i.status
    FROM dim_merchant dm
    JOIN oltp.invoice i ON i.merchant_id = dm.merchant_id AND dm.is_current=1
    LEFT JOIN dim_customer dc ON dc.customer_id = i.customer_id
    LEFT JOIN dim_currency dcur ON dcur.currency_code = i.currency_code
    LEFT JOIN dim_date dd ON dd.date_iso = substr(i.issued_at,1,10);

    DELETE FROM fact_balance_transaction;
    INSERT OR REPLACE INTO fact_balance_transaction(
      balance_txn_id, merchant_sk, currency_sk, date_sk, type, amount_cents, source_type, source_id
    )
    SELECT
      bt.balance_txn_id,
      dm.merchant_sk,
      dcur.currency_sk,
      dd.date_sk,
      bt.type,
      bt.amount_cents,
      bt.source_type,
      bt.source_id
    FROM dim_merchant dm
    JOIN oltp.balance_transaction bt ON bt.merchant_id = dm.merchant_id AND dm.is_current=1
    LEFT JOIN dim_currency dcur ON dcur.currency_code = bt.currency_code
    LEFT JOIN dim_date dd ON dd.date_iso = substr(bt.created_at,1,10);
    """)

    # Pre-aggregations
    olap.executescript("""
    DROP TABLE IF EXISTS agg_daily_merchant_payment;
    CREATE TABLE agg_daily_merchant_payment AS
    SELECT
      merchant_sk, date_sk,
      SUM(CASE WHEN status='succeeded' THEN amount_cents ELSE 0 END) AS succeeded_amount_cents,
      SUM(CASE WHEN status IN ('refunded','partial_refund') THEN amount_cents ELSE 0 END) AS refunded_amount_cents,
      SUM(CASE WHEN status='chargebacked' THEN amount_cents ELSE 0 END) AS chargebacked_amount_cents,
      COUNT(*) AS payment_cnt
    FROM fact_payment
    GROUP BY merchant_sk, date_sk;

    DROP TABLE IF EXISTS agg_daily_merchant_invoice;
    CREATE TABLE agg_daily_merchant_invoice AS
    SELECT merchant_sk, date_sk,
           SUM(amount_due_cents) AS invoiced_amount_cents,
           COUNT(*) AS invoice_cnt
    FROM fact_invoice
    GROUP BY merchant_sk, date_sk;

    DROP TABLE IF EXISTS agg_daily_merchant_balance;
    CREATE TABLE agg_daily_merchant_balance AS
    SELECT merchant_sk, date_sk,
           SUM(amount_cents) AS net_amount_cents,
           SUM(CASE WHEN type='charge' THEN amount_cents ELSE 0 END) AS charges_cents,
           SUM(CASE WHEN type='refund' THEN amount_cents ELSE 0 END) AS refunds_cents,
           SUM(CASE WHEN type='chargeback' THEN amount_cents ELSE 0 END) AS chargebacks_cents,
           SUM(CASE WHEN type='payout' THEN amount_cents ELSE 0 END) AS payouts_cents
    FROM fact_balance_transaction
    GROUP BY merchant_sk, date_sk;

    CREATE INDEX IF NOT EXISTS idx_agg_pay_merchant_date ON agg_daily_merchant_payment(merchant_sk, date_sk);
    CREATE INDEX IF NOT EXISTS idx_agg_inv_merchant_date ON agg_daily_merchant_invoice(merchant_sk, date_sk);
    CREATE INDEX IF NOT EXISTS idx_agg_bal_merchant_date ON agg_daily_merchant_balance(merchant_sk, date_sk);
    """)

    print("✅ Batch refresh done.")

# --- Streaming consumer (CDC via topic table) ---
def get_offset(oltp):
    row = oltp.execute("SELECT last_id FROM _meta_offsets WHERE topic='payment';").fetchone()
    if not row:
        oltp.execute("INSERT INTO _meta_offsets(topic,last_id) VALUES('payment',0);")
        return 0
    return row[0]

def set_offset(oltp, last_id:int):
    oltp.execute("UPDATE _meta_offsets SET last_id=?, updated_at=datetime('now') WHERE topic='payment';", (last_id,))

def resolve_keys(olap, p):
    def one(sql, *args):
        r = olap.execute(sql, args).fetchone()
        return r[0] if r else None
    m_sk = one("SELECT merchant_sk FROM dim_merchant WHERE merchant_id=? AND is_current=1;", p.get("merchant_id"))
    c_sk = one("SELECT customer_sk FROM dim_customer WHERE customer_id=?;", p.get("customer_id"))
    pm_sk = one("SELECT payment_method_sk FROM dim_payment_method WHERE payment_method_id=?;", p.get("payment_method_id"))
    cur_sk = one("SELECT currency_sk FROM dim_currency WHERE currency_code=?;", p.get("currency_code"))
    date_sk = one("SELECT date_sk FROM dim_date WHERE date_iso=?;", p.get("created_at","")[:10])
    return m_sk, c_sk, pm_sk, cur_sk, date_sk

def upsert_fact_payment(olap, p):
    m_sk, c_sk, pm_sk, cur_sk, d_sk = resolve_keys(olap, p)
    olap.execute("""
    INSERT INTO fact_payment(payment_id, merchant_sk, customer_sk, payment_method_sk, currency_sk, date_sk,
                             amount_cents, status, is_fraud_suspected, fraud_score)
    VALUES(?,?,?,?,?,?,?,?,?,?)
    ON CONFLICT(payment_id) DO UPDATE SET
      merchant_sk=excluded.merchant_sk,
      customer_sk=excluded.customer_sk,
      payment_method_sk=excluded.payment_method_sk,
      currency_sk=excluded.currency_sk,
      date_sk=excluded.date_sk,
      amount_cents=excluded.amount_cents,
      status=excluded.status,
      is_fraud_suspected=excluded.is_fraud_suspected,
      fraud_score=excluded.fraud_score;
    """, (
        p.get("payment_id"), m_sk, c_sk, pm_sk, cur_sk, d_sk,
        p.get("amount_cents"), p.get("status"), p.get("is_fraud_suspected",0), p.get("fraud_score")
    ))
    return m_sk, d_sk

def refresh_daily_payment_agg(olap, merchant_sk, date_sk):
    row = olap.execute("""
      SELECT
        SUM(CASE WHEN status='succeeded' THEN amount_cents ELSE 0 END),
        SUM(CASE WHEN status IN ('refunded','partial_refund') THEN amount_cents ELSE 0 END),
        SUM(CASE WHEN status='chargebacked' THEN amount_cents ELSE 0 END),
        COUNT(*)
      FROM fact_payment
      WHERE merchant_sk=? AND date_sk=?;
    """, (merchant_sk, date_sk)).fetchone()
    succ, refd, chb, cnt = row if row else (0,0,0,0)

    olap.execute("""
      INSERT INTO agg_daily_merchant_payment(merchant_sk, date_sk, succeeded_amount_cents, refunded_amount_cents, chargebacked_amount_cents, payment_cnt)
      VALUES(?,?,?,?,?,?)
      ON CONFLICT(merchant_sk, date_sk) DO UPDATE SET
        succeeded_amount_cents=excluded.succeeded_amount_cents,
        refunded_amount_cents=excluded.refunded_amount_cents,
        chargebacked_amount_cents=excluded.chargebacked_amount_cents,
        payment_cnt=excluded.payment_cnt;
    """, (merchant_sk, date_sk, succ, refd, chb, cnt))

def stream_once(oltp_con, olap_con, topic, max_batch):
    last = get_offset(oltp_con)
    rows = oltp_con.execute(f"SELECT id, op, payment_id, payload FROM {topic} WHERE id>? ORDER BY id LIMIT ?;", (last, max_batch)).fetchall()
    if not rows:
        return 0
    changed = set()
    for (eid, op, pid, payload) in rows:
        p = json.loads(payload) if payload else {}
        if op in ("insert","update"):
            m_sk, d_sk = upsert_fact_payment(olap_con, p)
            if m_sk and d_sk:
                changed.add((m_sk, d_sk))
        elif op == "delete":
            olap_con.execute("DELETE FROM fact_payment WHERE payment_id=?;", (pid,))
        last = eid
    for (m_sk, d_sk) in changed:
        refresh_daily_payment_agg(olap_con, m_sk, d_sk)
    set_offset(oltp_con, last)
    return len(rows)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["batch","stream"], required=True)
    ap.add_argument("--config", default=str(pathlib.Path(__file__).parent / "etl_config.yaml"))
    args = ap.parse_args()

    cfg = resolve_paths(load_config(args.config), pathlib.Path(__file__).parent)
    oltp_db, olap_db = cfg["oltp_db"], cfg["olap_db"]
    topic = cfg["stream"]["topic"]
    max_batch = int(cfg["stream"]["max_batch"])
    loops = int(cfg["stream"]["loops"])
    sleep_seconds = float(cfg["stream"]["sleep_seconds"])

    # Open connections
    olap = connect(olap_db)
    oltp = connect(oltp_db)

    if args.mode == "batch":
        print("Running batch full refresh…")
        full_refresh_facts_and_aggs(olap, oltp_db)
        print("Done.")
        return

    if args.mode == "stream":
        print(f"Starting stream consumer on topic '{topic}' …")
        total = 0
        for i in range(loops):
            n = stream_once(oltp, olap, topic, max_batch)
            total += n
            print(f"[loop {i+1}] processed {n} event(s); sleeping {sleep_seconds}s")
            time.sleep(sleep_seconds)
        print(f"Stream finished. Total processed: {total}")
        return

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("ERROR:", e)
        sys.exit(1)
