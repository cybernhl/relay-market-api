import { SEED_LISTINGS } from './memory.js';
// D1 綁定存在時確保 schema 與種子資料（冪等，每 isolate 一次）。
let ready = false;
export async function ensureSchema(env) {
  if (!env.DB || ready) return;
  const stmts = [
    `CREATE TABLE IF NOT EXISTS accounts(id TEXT PRIMARY KEY,balance INTEGER NOT NULL DEFAULT 0,created_at INTEGER NOT NULL)`,
    `CREATE TABLE IF NOT EXISTS listings(id TEXT PRIMARY KEY,seller_id TEXT NOT NULL,title TEXT NOT NULL,region TEXT NOT NULL DEFAULT 'TW',price INTEGER NOT NULL,unit TEXT NOT NULL DEFAULT '次媒合',descr TEXT NOT NULL DEFAULT '',rating REAL NOT NULL DEFAULT 5.0,online INTEGER NOT NULL DEFAULT 1,created_at INTEGER NOT NULL)`,
    `CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY,listing_id TEXT NOT NULL,title TEXT NOT NULL,buyer_id TEXT NOT NULL,seller_id TEXT NOT NULL,price INTEGER NOT NULL,state TEXT NOT NULL,step TEXT NOT NULL,attempt INTEGER NOT NULL DEFAULT 1,seller_online INTEGER NOT NULL DEFAULT 1,attempt_started_at INTEGER NOT NULL,settled_at INTEGER,refunded_at INTEGER,created_at INTEGER NOT NULL,updated_at INTEGER NOT NULL)`,
    `CREATE TABLE IF NOT EXISTS escrow_ledger(id TEXT PRIMARY KEY,order_id TEXT,account_id TEXT NOT NULL,kind TEXT NOT NULL,amount INTEGER NOT NULL,created_at INTEGER NOT NULL)`,
  ];
  for (const s of stmts) await env.DB.prepare(s).run();
  for (const id of ['platform', 'seller-8f2', 'seller-3a1', 'seller-9c7'])
    await env.DB.prepare('INSERT OR IGNORE INTO accounts(id,balance,created_at) VALUES(?,0,0)').bind(id).run();
  for (const l of SEED_LISTINGS)
    await env.DB.prepare('INSERT OR IGNORE INTO listings(id,seller_id,title,region,price,unit,descr,rating,online,created_at) VALUES(?,?,?,?,?,?,?,?,?,0)')
      .bind(l.id, l.seller_id, l.title, l.region, l.price, l.unit, l.descr, l.rating, l.online).run();
  ready = true;
}
