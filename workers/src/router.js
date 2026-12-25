import { notFound } from './http/errors.js';
import { health } from './routes/health.js';
import { listListings, createListing, validateListingConfig, testListingConnection } from './routes/listings.js';
import { getAccount } from './routes/account.js';
import { listOrders, createOrder, getOrder, resendOrder, refundOrder, listSellerOrders } from './routes/orders.js';
import { claimPairing, reportPairing } from './routes/pairing.js';

const ROUTES = [
  ['GET', /^\/$/, health],
  ['GET', /^\/health$/, health],
  ['GET', /^\/api\/marketplace\/listings$/, listListings],
  ['POST', /^\/api\/marketplace\/listings$/, createListing],
  ['POST', /^\/api\/marketplace\/listings\/validate-config$/, validateListingConfig],
  ['POST', /^\/api\/marketplace\/listings\/test-connection$/, testListingConnection],
  ['GET', /^\/api\/marketplace\/account$/, getAccount],
  ['GET', /^\/api\/marketplace\/orders$/, listOrders],
  ['POST', /^\/api\/marketplace\/orders$/, createOrder],
  ['GET', /^\/api\/marketplace\/orders\/(?<id>[^/]+)$/, getOrder],
  ['POST', /^\/api\/marketplace\/orders\/(?<id>[^/]+)\/resend$/, resendOrder],
  ['POST', /^\/api\/marketplace\/orders\/(?<id>[^/]+)\/refund$/, refundOrder],
  ['GET', /^\/api\/marketplace\/seller\/orders$/, listSellerOrders],
  ['POST', /^\/api\/marketplace\/pairing\/claim$/, claimPairing],
  ['POST', /^\/api\/marketplace\/pairing\/report$/, reportPairing],
];
export async function route(ctx) {
  const { pathname } = new URL(ctx.request.url);
  for (const [method, pattern, handler] of ROUTES) {
    if (ctx.request.method !== method) continue;
    const m = pathname.match(pattern);
    if (m) { ctx.params = m.groups || {}; return handler(ctx); }
  }
  throw notFound('路徑不存在');
}
