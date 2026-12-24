import { SEED_LISTINGS } from './memory.js';
// Durable Object 單例持久化 store（D1 權限未補前使用；正式切 D1 後移除）。
// 通用 record 存取：collections = accounts/listings/orders/ledger。
export class MarketStore {
  constructor(state) { this.storage = state.storage; this.seeded = false; }
  async _seed() {
    if (this.seeded) return;
    this.seeded = true;
    for (const id of ['platform', 'seller-8f2', 'seller-3a1', 'seller-9c7'])
      if (!(await this.storage.get(`accounts:${id}`)))
        await this.storage.put(`accounts:${id}`, { id, balance: 0, created_at: 0 });
    for (const l of SEED_LISTINGS)
      if (!(await this.storage.get(`listings:${l.id}`))) await this.storage.put(`listings:${l.id}`, { ...l });
  }
  async getRecord(coll, id) { await this._seed(); return (await this.storage.get(`${coll}:${id}`)) || null; }
  async putRecord(coll, row) { await this._seed(); await this.storage.put(`${coll}:${row.id}`, row); return row; }
  async createRecord(coll, row) {
    await this._seed();
    const existing = await this.storage.get(`${coll}:${row.id}`);
    if (!existing) await this.storage.put(`${coll}:${row.id}`, row);
    return existing || row;
  }
  async listRecords(coll) {
    await this._seed();
    const map = await this.storage.list({ prefix: `${coll}:` });
    return [...map.values()];
  }
  async adjustAccount(id, delta) {
    await this._seed();
    const acct = (await this.storage.get(`accounts:${id}`)) || { id, balance: 0, created_at: Date.now() };
    acct.balance += delta;
    await this.storage.put(`accounts:${id}`, acct);
    return acct;
  }
}
export function storeStub(env) {
  if (!env.MARKET_STORE) return null;
  const stub = env.MARKET_STORE.get(env.MARKET_STORE.idFromName('global'));
  const call = (method) => async (...args) => {
    const res = await stub.fetch('https://store/', {
      method: 'POST', body: JSON.stringify({ method, args }),
    });
    if (!res.ok) throw new Error('store ' + res.status);
    return res.json();
  };
  return {
    getRecord: call('getRecord'), putRecord: call('putRecord'),
    createRecord: call('createRecord'), listRecords: call('listRecords'),
    adjustAccount: call('adjustAccount'),
  };
}

// Classic DO fetch 介面（不需 cloudflare:workers import，本機 node 測試可載入）。
MarketStore.prototype.fetch = async function (request) {
  const { method, args } = await request.json();
  const result = await this[method](...args);
  return new Response(JSON.stringify(result ?? null), { headers: { 'Content-Type': 'application/json' } });
};
