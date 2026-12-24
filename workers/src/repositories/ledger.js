import { mem, seedMemory } from '../db/memory.js';
// Escrow 帳本（append-only）。
export class LedgerRepository {
  constructor(env) { this.db = env.DB || null; if (!this.db) seedMemory(); }
  async append(entry) {
    if (this.db) await this.db.prepare('INSERT INTO escrow_ledger(id,order_id,account_id,kind,amount,created_at) VALUES(?,?,?,?,?,?)')
      .bind(entry.id, entry.order_id, entry.account_id, entry.kind, entry.amount, entry.created_at).run();
    else mem.ledger.push(entry);
    return entry;
  }
  async listByOrder(orderId) {
    if (this.db) return (await this.db.prepare('SELECT * FROM escrow_ledger WHERE order_id=? ORDER BY created_at').bind(orderId).all()).results;
    return mem.ledger.filter((e) => e.order_id === orderId);
  }
}
