import { badRequest, conflict, notFound } from '../http/errors.js';
import { mqttPublish } from './mqttPublish.js';
// 初代全流程橋接（簡化版，標明）：訂單產生雙配對碼，手機以碼領取媒合資料。
// init 與 broker real 皆用公開 EMQX（不同 topic 命名空間），不下發任何 Cloud 憑證；
// 正式版改 gateway dispatch + sealed 媒合訊息 + 客戶 broker real 憑證（SPEC §18.6）。
const ALPHABET = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789';
const code = () => {
  const part = () => Array.from(crypto.getRandomValues(new Uint8Array(4)))
    .map((b) => ALPHABET[b % ALPHABET.length]).join('');
  return `${part()}-${part()}`;
};
export const normalizeCode = (s) => String(s || '').toUpperCase().replace(/[^A-Z0-9]/g, '')
  .replace(/^(.{4})(.{4})$/, '$1-$2');
const TTL_MS = 30 * 60 * 1000;
export class PairingService {
  constructor({ pairings, orders, ledgerService, env }) {
    Object.assign(this, { pairings, orders, ledgerService, env: env || {} });
  }
  async createForOrder(order) {
    const now = Date.now();
    const out = {};
    for (const role of ['client', 'server']) {
      let c = code();
      while (await this.pairings.get(c)) c = code();
      await this.pairings.create({ code: c, order_id: order.id, role, status: 'waiting',
        device: '', detail: '', created_at: now, updated_at: now, expires_at: now + TTL_MS });
      out[role] = c;
    }
    return out;
  }
  async codesFor(orderId) {
    const rows = await this.pairings.listByOrder(orderId);
    if (!rows.length) return null;
    const out = { expires_at: Math.min(...rows.map((r) => r.expires_at)) };
    for (const r of rows) out[r.role] = { code: r.code, status: r.status, detail: r.detail || '' };
    return out;
  }
  async _lookup(raw) {
    const p = await this.pairings.get(normalizeCode(raw));
    if (!p) throw notFound('配對碼不存在');
    if (Date.now() > p.expires_at) throw conflict('配對碼已過期，請重新下單');
    return p;
  }
  matchPayload(order, role, token) {
    const topicBase = `relay/gen1/${order.id}/${order.attempt}`;
    return {
      kind: 'match', order_id: order.id, title: order.title, price: order.price,
      role, attempt: order.attempt, token,
      buyer_id: order.buyer_id, seller_id: order.seller_id,
      init: { host: 'broker.emqx.io', port: 8883, tls: true, topic: `${topicBase}/init` },
      real: { host: 'broker.emqx.io', port: 8883, tls: true, topic: `${topicBase}/real` },
      secret: order.id,
      report_url: '/api/marketplace/pairing/report',
      api_base: this.env.PUBLIC_API_BASE || 'https://relay-market-api-demo.sitdev002.workers.dev',
    };
  }
  // 主入口：商城購買後 gateway dispatch 媒合通知到 init 等待 topic。
  // 手機 SDK 內建 init broker、已訂閱 relay/gen1/wait/{identity}，收到自動 ack/交握。
  async dispatch(order) {
    let rows = await this.pairings.listByOrder(order.id);
    if (!rows.length) { await this.createForOrder(order); rows = await this.pairings.listByOrder(order.id); }
    const targets = { client: order.buyer_id, server: order.seller_id };
    const sent = [];
    for (const row of rows) {
      const topic = `relay/gen1/wait/${targets[row.role]}`;
      const payload = JSON.stringify(this.matchPayload(order, row.role, row.code));
      if (this.env.DISPATCH_TRANSPORT !== 'none') await mqttPublish(topic, payload);
      sent.push(topic);
    }
    order.step = '媒合通知已發送，等待雙手機 SDK ack';
    await this.orders.update(order);
    return sent;
  }
  // 輔入口：手機領取媒合資料：碼即憑證（30 分鐘、單訂單、角色綁定）。
  async claim(rawCode, body) {
    const p = await this._lookup(rawCode);
    const order = await this.orders.get(p.order_id);
    if (!order || ['closed', 'refunded'].includes(order.state)) throw conflict('訂單已結束');
    if (p.status === 'waiting') {
      p.status = 'claimed'; p.device = String(body?.device || '').slice(0, 64);
      await this.pairings.update(p);
      order.step = p.role === 'client' ? '買方手機已領取，等待賣方手機' : '賣方手機已領取，等待買方手機';
      const rows = await this.pairings.listByOrder(order.id);
      if (rows.every((r) => r.status !== 'waiting')) { order.state = 'active'; order.step = '雙手機已領取，交握與 demo 進行中'; }
      await this.orders.update(order);
    }
    return { ...this.matchPayload(order, p.role, p.code), expires_at: p.expires_at };
  }
  // 手機回報：handshaked / completed / failed。雙 completed 才結算。
  async report(rawCode, body) {
    const p = await this._lookup(rawCode);
    const status = String(body?.status || '');
    if (!['handshaked', 'completed', 'failed'].includes(status)) throw badRequest('status 不合法');
    const order = await this.orders.get(p.order_id);
    if (!order) throw notFound('訂單不存在');
    if (p.status !== 'completed') {
      p.status = status; p.detail = String(body?.detail || '').slice(0, 200);
      await this.pairings.update(p);
    }
    const rows = await this.pairings.listByOrder(order.id);
    if (rows.every((r) => r.status === 'completed') && order.state !== 'closed') {
      if (!order.settled_at) { order.settled_at = Date.now(); await this.ledgerService.settle(order); }
      order.state = 'closed'; order.step = '雙手機 demo 完成，已結算：賣家 90% / 平台 10%';
    } else if (status === 'failed') {
      order.step = `${p.role === 'client' ? '買方' : '賣方'}手機回報失敗：${p.detail}`;
    } else {
      order.state = 'active';
      order.step = rows.map((r) => `${r.role === 'client' ? '買方' : '賣方'}:${r.status}`).join(' / ');
    }
    await this.orders.update(order);
    return { ok: true, order_state: order.state, step: order.step };
  }
}
