-- relay-market-api demo D1 schema
CREATE TABLE IF NOT EXISTS accounts (
  id TEXT PRIMARY KEY,
  balance INTEGER NOT NULL DEFAULT 0,
  created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS listings (
  id TEXT PRIMARY KEY,
  seller_id TEXT NOT NULL,
  title TEXT NOT NULL,
  region TEXT NOT NULL DEFAULT 'TW',
  price INTEGER NOT NULL,
  unit TEXT NOT NULL DEFAULT '次媒合',
  descr TEXT NOT NULL DEFAULT '',
  rating REAL NOT NULL DEFAULT 5.0,
  online INTEGER NOT NULL DEFAULT 1,
  created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS orders (
  id TEXT PRIMARY KEY,
  listing_id TEXT NOT NULL,
  title TEXT NOT NULL,
  buyer_id TEXT NOT NULL,
  seller_id TEXT NOT NULL,
  price INTEGER NOT NULL,
  state TEXT NOT NULL,
  step TEXT NOT NULL,
  attempt INTEGER NOT NULL DEFAULT 1,
  seller_online INTEGER NOT NULL DEFAULT 1,
  attempt_started_at INTEGER NOT NULL,
  settled_at INTEGER,
  refunded_at INTEGER,
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_orders_buyer ON orders(buyer_id, created_at DESC);
CREATE TABLE IF NOT EXISTS escrow_ledger (
  id TEXT PRIMARY KEY,
  order_id TEXT,
  account_id TEXT NOT NULL,
  kind TEXT NOT NULL,
  amount INTEGER NOT NULL,
  created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ledger_order ON escrow_ledger(order_id);
INSERT OR IGNORE INTO accounts(id,balance,created_at) VALUES
  ('platform',0,0),('seller-8f2',0,0),('seller-3a1',0,0),('seller-9c7',0,0);
INSERT OR IGNORE INTO listings(id,seller_id,title,region,price,unit,descr,rating,online,created_at) VALUES
  ('svc-tw-01','seller-8f2','台灣節點加工服務','TW',100,'次媒合','請求加工與回應加工，單次媒合、持續 session、多筆交易。',4.9,1,0),
  ('svc-jp-01','seller-3a1','日本節點加工服務','JP',150,'次媒合','低延遲加工服務，適合即時查詢類請求。',4.8,1,0),
  ('svc-sg-01','seller-9c7','新加坡節點加工服務','SG',120,'次媒合','東南亞節點，賣家目前離線（演示逾時退款用）。',4.6,0,0);

CREATE TABLE IF NOT EXISTS pairings (
  code TEXT PRIMARY KEY,
  order_id TEXT NOT NULL,
  role TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'waiting',
  device TEXT NOT NULL DEFAULT '',
  detail TEXT NOT NULL DEFAULT '',
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL,
  expires_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_pairings_order ON pairings(order_id);
