import { notFound } from './http/errors.js';
import { health } from './routes/health.js';
import { listListings, createListing } from './routes/listings.js';
import { getAccount } from './routes/account.js';
import { listOrders, createOrder, getOrder, resendOrder } from './routes/orders.js';

const ROUTES = [
  ['GET', /^\/$/, health],
  ['GET', /^\/health$/, health],
  ['GET', /^\/api\/marketplace\/listings$/, listListings],
  ['POST', /^\/api\/marketplace\/listings$/, createListing],
  ['GET', /^\/api\/marketplace\/account$/, getAccount],
  ['GET', /^\/api\/marketplace\/orders$/, listOrders],
  ['POST', /^\/api\/marketplace\/orders$/, createOrder],
  ['GET', /^\/api\/marketplace\/orders\/(?<id>[^/]+)$/, getOrder],
  ['POST', /^\/api\/marketplace\/orders\/(?<id>[^/]+)\/resend$/, resendOrder],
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
