import { mem } from '../db/memory.js';
// 配對碼資料存取（初代全流程橋接）：一筆訂單兩組碼，client(買方手機)/server(賣方手機)。
const COLS = 'code,order_id,role,status,device,detail,created_at,updated_at,expires_at';
export class PairingRepository {
  constructor(env) { this.db = env.DB || null; }
  async create(row) {
    if (this.db) await this.db.prepare(`INSERT INTO pairings(${COLS}) VALUES(?,?,?,?,?,?,?,?,?)`)
      .bind(row.code, row.order_id, row.role, row.status, row.device, row.detail, row.created_at, row.updated_at, row.expires_at).run();
    else mem.pairings.set(row.code, row);
    return this.get(row.code);
  }
  async get(code) {
    if (this.db) return this.db.prepare('SELECT * FROM pairings WHERE code=?').bind(code).first();
    return mem.pairings.get(code) || null;
  }
  async listByOrder(orderId) {
    if (this.db) return (await this.db.prepare('SELECT * FROM pairings WHERE order_id=?').bind(orderId).all()).results;
    return [...mem.pairings.values()].filter((p) => p.order_id === orderId);
  }
  async update(row) {
    row.updated_at = Date.now();
    if (this.db) await this.db.prepare('UPDATE pairings SET status=?,device=?,detail=?,updated_at=? WHERE code=?')
      .bind(row.status, row.device, row.detail, row.updated_at, row.code).run();
    else mem.pairings.set(row.code, row);
    return this.get(row.code);
  }
}
