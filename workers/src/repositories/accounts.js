import { mem, seedMemory } from '../db/memory.js';
import { storeStub } from '../db/durableStore.js';
// 帳號資料存取（D1 或 in-memory，介面相同）。
export class AccountRepository {
  constructor(env) { this.db = env.DB || null; this.remote = this.db ? null : storeStub(env); if (!this.db && !this.remote) seedMemory(); }
  async get(id) {
    if (this.db) return this.db.prepare('SELECT * FROM accounts WHERE id=?').bind(id).first();
    if (this.remote) return this.remote.getRecord('accounts', id);
    return mem.accounts.get(id) || null;
  }
  async create(id, balance, now) {
    const row = { id, balance, created_at: now };
    if (this.db) await this.db.prepare('INSERT OR IGNORE INTO accounts(id,balance,created_at) VALUES(?,?,?)').bind(id, balance, now).run();
    else if (this.remote) return this.remote.createRecord('accounts', row);
    else if (!mem.accounts.has(id)) mem.accounts.set(id, row);
    return this.get(id);
  }
  async adjust(id, delta) {
    if (this.db) await this.db.prepare('UPDATE accounts SET balance=balance+? WHERE id=?').bind(delta, id).run();
    else if (this.remote) return this.remote.adjustAccount(id, delta);
    else { const a = mem.accounts.get(id); if (a) a.balance += delta; }
    return this.get(id);
  }
}
