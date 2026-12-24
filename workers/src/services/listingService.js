import { badRequest } from '../http/errors.js';
import { newId } from './ids.js';
import { NodeConfigService } from './nodeConfigService.js';
// 上架邏輯與對外形狀（與 relay-market plugin ApiAdapter 對齊）。
export const toListingView = (l) => ({
  id: l.id, title: l.title, region: l.region, price: l.price, unit: l.unit,
  desc: l.descr, seller: l.seller_id, rating: l.rating, online: !!l.online,
});
export class ListingService {
  constructor(listings, accountService) { this.listings = listings; this.accountService = accountService; }
  async list() { return (await this.listings.list()).map(toListingView); }
  async create(sellerId, body) {
    const title = String(body.title || '').trim();
    const price = Number(body.price);
    if (!title) throw badRequest('title 必填');
    if (!Number.isInteger(price) || price <= 0) throw badRequest('price 須為正整數');
    if (body.config) {
      const checked = new NodeConfigService().testConnection(body.config);
      if (!checked.ok) throw badRequest(checked.message);
    }
    await this.accountService.ensure(sellerId);
    const row = await this.listings.create({
      id: newId('svc'), seller_id: sellerId, title,
      region: String(body.region || 'TW').slice(0, 8), price,
      unit: String(body.unit || '次媒合').slice(0, 16),
      descr: String(body.desc || body.descr || '').slice(0, 500),
      rating: 5.0, online: body.online === false ? 0 : 1, created_at: Date.now(),
    });
    return toListingView(row);
  }
}
