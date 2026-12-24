import { json } from '../http/responses.js';
export const health = (ctx) => json({
  ok: true, service: 'relay-market-api-demo',
  store: ctx.env.DB ? 'd1' : 'memory-demo',
  endpoints: ['GET /api/marketplace/listings', 'POST /api/marketplace/listings',
    'GET /api/marketplace/account', 'GET /api/marketplace/orders',
    'POST /api/marketplace/orders', 'GET /api/marketplace/orders/:id',
    'POST /api/marketplace/orders/:id/resend',
    'POST /api/marketplace/orders/:id/refund',
    'POST /api/marketplace/listings/validate-config',
    'POST /api/marketplace/listings/test-connection'],
});
