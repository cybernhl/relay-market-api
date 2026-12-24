import { json } from '../http/responses.js';
export const health = (ctx) => json({
  ok: true, service: 'relay-market-api-demo',
  store: ctx.env.DB ? 'd1' : (ctx.env.MARKET_STORE ? 'durable-object' : 'memory-demo'),
  endpoints: ['GET /api/marketplace/listings', 'POST /api/marketplace/listings',
    'GET /api/marketplace/account', 'GET /api/marketplace/orders',
    'POST /api/marketplace/orders', 'GET /api/marketplace/orders/:id',
    'POST /api/marketplace/orders/:id/resend'],
});
