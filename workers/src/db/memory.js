// In-memory demo store（未綁 D1 時）：isolate 生命週期內有效，重啟重置。
export const mem = {
  accounts: new Map(), listings: new Map(), orders: new Map(), ledger: [], pairings: new Map(),
  seeded: false,
};
export const SEED_LISTINGS = [
  { id: 'svc-tw-01', seller_id: 'seller-8f2', title: '台灣節點加工服務', region: 'TW', price: 100, unit: '次媒合', descr: '請求加工與回應加工，單次媒合、持續 session、多筆交易。', rating: 4.9, online: 1, created_at: 0 },
  { id: 'svc-jp-01', seller_id: 'seller-3a1', title: '日本節點加工服務', region: 'JP', price: 150, unit: '次媒合', descr: '低延遲加工服務，適合即時查詢類請求。', rating: 4.8, online: 1, created_at: 0 },
  { id: 'svc-sg-01', seller_id: 'seller-9c7', title: '新加坡節點加工服務', region: 'SG', price: 120, unit: '次媒合', descr: '東南亞節點，賣家目前離線（演示逾時退款用）。', rating: 4.6, online: 0, created_at: 0 },
];
export function seedMemory() {
  if (mem.seeded) return;
  mem.seeded = true;
  for (const id of ['platform', 'seller-8f2', 'seller-3a1', 'seller-9c7'])
    mem.accounts.set(id, { id, balance: 0, created_at: 0 });
  for (const l of SEED_LISTINGS) mem.listings.set(l.id, { ...l });
}
