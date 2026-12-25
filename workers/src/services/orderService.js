import { badRequest, conflict, notFound } from '../http/errors.js';
import { newId } from './ids.js';
// 訂單邏輯：下單扣款託管、查詢（先推進狀態）、重送（上限 3 次）、逾時立即退款。
export const toOrderView = (o) => ({
  id: o.id, listing_id: o.listing_id, title: o.title, price: o.price,
  state: o.state, step: o.step, attempt: o.attempt,
  created: new Date(o.created_at).toISOString(),
});
export class OrderService {
  constructor({ listings, orders, accountService, ledgerService, matching, pairingService }) {
    Object.assign(this, { listings, orders, accountService, ledgerService, matching, pairingService });
  }
  async buy(buyerId, body) {
    const listing = await this.listings.get(String(body.listing_id || ''));
    if (!listing) throw notFound('商品不存在');
    const buyer = await this.accountService.ensure(buyerId);
    if (buyer.balance < listing.price) throw conflict('餘額不足');
    const now = Date.now();
    const order = await this.orders.create({
      id: newId('ord'), listing_id: listing.id, title: listing.title,
      buyer_id: buyerId, seller_id: listing.seller_id, price: listing.price,
      state: 'escrow', step: '付款託管中', attempt: 1, seller_online: listing.online,
      attempt_started_at: now, settled_at: null, refunded_at: null, created_at: now, updated_at: now,
    });
    await this.ledgerService.hold(order);
    // 全流程橋接：pairing=true 產生雙手機配對碼，狀態改由手機回報驅動。
    if (body.pairing || body.dispatch) {
      order.step = '已付款託管，媒合通知發送中';
      await this.orders.update(order);
      await this.pairingService.createForOrder(order);
      try { await this.pairingService.dispatch(order); }
      catch (e) { order.step = '媒合通知發送失敗，可用配對碼輔助領取：' + String(e.message || e).slice(0, 80); await this.orders.update(order); }
      const pairing = await this.pairingService.codesFor(order.id);
      return { ...toOrderView(order), pairing };
    }
    return toOrderView(await this.matching.advance(order, now));
  }
  async _view(order) {
    const advanced = await this.matching.advance(order);
    const pairing = this.pairingService ? await this.pairingService.codesFor(advanced.id) : null;
    return pairing ? { ...toOrderView(advanced), pairing } : toOrderView(advanced);
  }
  async listMine(buyerId) {
    await this.accountService.ensure(buyerId);
    const rows = await this.orders.listByBuyer(buyerId);
    const views = [];
    for (const o of rows) views.push(await this._view(o));
    return views;
  }
  // 賣家視角：自己商品的訂單（含 server 配對碼，給賣方手機）。
  async listSellerMine(sellerId) {
    await this.accountService.ensure(sellerId);
    const rows = await this.orders.listBySeller(sellerId);
    const views = [];
    for (const o of rows) views.push(await this._view(o));
    return views;
  }
  async getMine(buyerId, orderId) {
    const order = await this.orders.get(orderId);
    if (!order || order.buyer_id !== buyerId) throw notFound('訂單不存在');
    return this._view(order);
  }
  async resend(buyerId, orderId) {
    const raw = await this.orders.get(orderId);
    if (!raw || raw.buyer_id !== buyerId) throw notFound('訂單不存在');
    const order = await this.matching.advance(raw);
    if (order.state !== 'timeout') throw conflict('僅逾時訂單可重送');
    if (order.attempt >= 3) throw conflict('重送已達上限 3 次，將自動退款');
    order.attempt += 1;
    order.seller_online = 1; // demo：重送後賣家上線
    order.attempt_started_at = Date.now();
    order.state = 'escrow'; order.step = `已重送（第 ${order.attempt} 次），重新媒合中`;
    return toOrderView(await this.orders.update(order));
  }
  // 立即退款（僅逾時訂單）：與自動退款共用 ledger，避免重複退款。
  async refund(buyerId, orderId) {
    const raw = await this.orders.get(orderId);
    if (!raw || raw.buyer_id !== buyerId) throw notFound('訂單不存在');
    const order = await this.matching.advance(raw);
    if (order.state === 'refunded') return toOrderView(order);
    if (order.state !== 'timeout') throw conflict('僅逾時訂單可立即退款');
    if (!order.refunded_at) { order.refunded_at = Date.now(); await this.ledgerService.refund(order); }
    order.state = 'refunded';
    order.step = '已退款至帳戶餘額，下次購買優先扣抵';
    return toOrderView(await this.orders.update(order));
  }
}
