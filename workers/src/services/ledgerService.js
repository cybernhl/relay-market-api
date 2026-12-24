import { newId } from './ids.js';
// Escrow 金流：扣款託管、結算分潤（賣家 90% / 平台 10%）、退款回餘額。每筆寫帳本。
export class LedgerService {
  constructor(accounts, ledger) { this.accounts = accounts; this.ledger = ledger; }
  async _entry(orderId, accountId, kind, amount) {
    await this.accounts.adjust(accountId, amount);
    await this.ledger.append({ id: newId('led'), order_id: orderId, account_id: accountId, kind, amount, created_at: Date.now() });
  }
  async hold(order) { await this._entry(order.id, order.buyer_id, 'escrow_hold', -order.price); }
  async settle(order) {
    const sellerShare = Math.floor(order.price * 0.9);
    await this._entry(order.id, order.seller_id, 'payout', sellerShare);
    await this._entry(order.id, 'platform', 'commission', order.price - sellerShare);
  }
  async refund(order) { await this._entry(order.id, order.buyer_id, 'refund', order.price); }
}
