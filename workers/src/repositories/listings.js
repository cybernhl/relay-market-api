import { mem, seedMemory } from '../db/memory.js';
import { storeStub } from '../db/durableStore.js';
// 上架商品資料存取。
export class ListingRepository {
  constructor(env) { this.db = env.DB || null; this.remote = this.db ? null : storeStub(env); if (!this.db && !this.remote) seedMemory(); }
  async list() {
    if (this.db) return (await this.db.prepare('SELECT * FROM listings ORDER BY created_at,id').all()).results;
    if (this.remote) return (await this.remote.listRecords('listings')).sort((a,b)=>a.created_at-b.created_at || a.id.localeCompare(b.id));
    return [...mem.listings.values()];
  }
  async get(id) {
    if (this.db) return this.db.prepare('SELECT * FROM listings WHERE id=?').bind(id).first();
    if (this.remote) return this.remote.getRecord('listings', id);
    return mem.listings.get(id) || null;
  }
  async create(row) {
    if (this.db) await this.db.prepare(
      'INSERT INTO listings(id,seller_id,title,region,price,unit,descr,rating,online,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)')
      .bind(row.id, row.seller_id, row.title, row.region, row.price, row.unit, row.descr, row.rating, row.online, row.created_at).run();
    else if (this.remote) return this.remote.putRecord('listings', row);
    else mem.listings.set(row.id, row);
    return this.get(row.id);
  }
}
