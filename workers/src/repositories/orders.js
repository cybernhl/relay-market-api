import { mem, seedMemory } from '../db/memory.js';
import { storeStub } from '../db/durableStore.js';
// 訂單資料存取。
const COLS = 'id,listing_id,title,buyer_id,seller_id,price,state,step,attempt,seller_online,attempt_started_at,settled_at,refunded_at,created_at,updated_at';
export class OrderRepository {
  constructor(env) { this.db = env.DB || null; this.remote = this.db ? null : storeStub(env); if (!this.db && !this.remote) seedMemory(); }
  async create(row) {
    if (this.db) await this.db.prepare(`INSERT INTO orders(${COLS}) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)`)
      .bind(row.id, row.listing_id, row.title, row.buyer_id, row.seller_id, row.price, row.state, row.step,
        row.attempt, row.seller_online, row.attempt_started_at, row.settled_at, row.refunded_at, row.created_at, row.updated_at).run();
    else if (this.remote) return this.remote.putRecord('orders', row);
    else mem.orders.set(row.id, row);
    return this.get(row.id);
  }
  async get(id) {
    if (this.db) return this.db.prepare('SELECT * FROM orders WHERE id=?').bind(id).first();
    if (this.remote) return this.remote.getRecord('orders', id);
    return mem.orders.get(id) || null;
  }
  async listByBuyer(buyerId) {
    if (this.db) return (await this.db.prepare('SELECT * FROM orders WHERE buyer_id=? ORDER BY created_at DESC').bind(buyerId).all()).results;
    if (this.remote) return (await this.remote.listRecords('orders')).filter((o)=>o.buyer_id===buyerId).sort((a,b)=>b.created_at-a.created_at);
    return [...mem.orders.values()].filter((o) => o.buyer_id === buyerId).sort((a, b) => b.created_at - a.created_at);
  }
  async update(row) {
    row.updated_at = Date.now();
    if (this.db) await this.db.prepare(
      'UPDATE orders SET state=?,step=?,attempt=?,seller_online=?,attempt_started_at=?,settled_at=?,refunded_at=?,updated_at=? WHERE id=?')
      .bind(row.state, row.step, row.attempt, row.seller_online, row.attempt_started_at, row.settled_at, row.refunded_at, row.updated_at, row.id).run();
    else if (this.remote) return this.remote.putRecord('orders', row);
    else mem.orders.set(row.id, row);
    return this.get(row.id);
  }
}
