// Mock 媒合狀態推進（demo）：依 attempt 經過時間推進；正式版由 init-gateway 事件驅動。
// 在線：媒合中→身分確認→交握→active→結算。離線：逾時 timeout，寬限後自動退款。
export class MatchingService {
  constructor(env, orders, ledgerService, pairings = null) {
    this.stepMs = Number(env.MATCH_STEP_MS || 1200);
    this.orders = orders; this.ledger = ledgerService; this.pairings = pairings;
  }
  async advance(order, now = Date.now()) {
    if (['closed', 'refunded'].includes(order.state)) return order;
    // 配對碼訂單（全流程橋接）：狀態由手機 claim/report 驅動，不自動推進；
    // 30 分鐘未雙完成則作廢退款（§18.8 限時作廢）。
    if (this.pairings && (await this.pairings.listByOrder(order.id)).length) {
      if (now - order.created_at >= 30 * 60 * 1000 && !order.settled_at) {
        if (!order.refunded_at) { order.refunded_at = now; await this.ledger.refund(order); }
        order.state = 'refunded'; order.step = '配對逾時作廢，退款回帳戶餘額';
        return this.orders.update(order);
      }
      return order;
    }
    const elapsed = now - order.attempt_started_at;
    const s = this.stepMs;
    if (order.seller_online) {
      if (elapsed >= s * 6) {
        if (!order.settled_at) { order.settled_at = now; await this.ledger.settle(order); }
        order.state = 'closed'; order.step = '已結算：賣家 90% / 平台 10%';
      } else if (elapsed >= s * 3) { order.state = 'active'; order.step = '媒合完成，session 進行中'; }
      else if (elapsed >= s * 2) { order.state = 'escrow'; order.step = '連線交握中'; }
      else if (elapsed >= s) { order.state = 'escrow'; order.step = '雙方確認身分'; }
      else { order.state = 'escrow'; order.step = '媒合中'; }
    } else if (elapsed >= s * 10) {
      if (!order.refunded_at) { order.refunded_at = now; await this.ledger.refund(order); }
      order.state = 'refunded'; order.step = '已退款至帳戶餘額，下次購買優先扣抵';
    } else if (elapsed >= s * 3) {
      order.state = 'timeout'; order.step = '限時未完成交握，可按「重送」或等待自動退款';
    } else { order.state = 'escrow'; order.step = '媒合中（等待賣家回應）'; }
    return this.orders.update(order);
  }
}
