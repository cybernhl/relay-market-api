import { test } from 'node:test';
import assert from 'node:assert';
import worker from '../src/index.js';
const env = { ALLOWED_ORIGINS: 'https://relay-market-demo.pages.dev', MATCH_STEP_MS: '50' };
const call = (path, opts = {}) => worker.fetch(new Request('http://x' + path, opts), env);
const auth = { Authorization: 'Bearer demo-buyer-1', 'Content-Type': 'application/json' };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

test('health + listings seed', async () => {
  const h = await (await call('/health')).json();
  assert.equal(h.ok, true); assert.equal(h.store, 'memory-demo');
  const l = await (await call('/api/marketplace/listings')).json();
  assert.equal(l.length, 3); assert.equal(l[0].online, true); assert.equal(l[2].online, false);
});
test('buy online -> settle 90/10', async () => {
  const o = await (await call('/api/marketplace/orders', { method: 'POST', headers: auth, body: JSON.stringify({ listing_id: 'svc-tw-01' }) })).json();
  assert.equal(o.state, 'escrow');
  await sleep(400);
  const done = await (await call('/api/marketplace/orders/' + o.id, { headers: auth })).json();
  assert.equal(done.state, 'closed');
  const acct = await (await call('/api/marketplace/account', { headers: auth })).json();
  assert.equal(acct.balance, 900); assert.equal(acct.escrow, 0);
});
test('offline -> timeout -> resend -> settle', async () => {
  const o = await (await call('/api/marketplace/orders', { method: 'POST', headers: auth, body: JSON.stringify({ listing_id: 'svc-sg-01' }) })).json();
  await sleep(200);
  const t = await (await call('/api/marketplace/orders/' + o.id, { headers: auth })).json();
  assert.equal(t.state, 'timeout');
  const r = await (await call(`/api/marketplace/orders/${o.id}/resend`, { method: 'POST', headers: auth })).json();
  assert.equal(r.attempt, 2);
  await sleep(400);
  const done = await (await call('/api/marketplace/orders/' + o.id, { headers: auth })).json();
  assert.equal(done.state, 'closed');
});
test('create listing + auth + cors', async () => {
  const no = await call('/api/marketplace/account');
  assert.equal(no.status, 401);
  const c = await call('/api/marketplace/listings', { method: 'POST', headers: { Authorization: 'Bearer demo-seller-1', 'Content-Type': 'application/json' }, body: JSON.stringify({ title: '測試服務', price: 80 }) });
  assert.equal(c.status, 201);
  const pre = await call('/api/marketplace/orders', { method: 'OPTIONS', headers: { Origin: 'https://relay-market-demo.pages.dev' } });
  assert.equal(pre.status, 204);
  assert.equal(pre.headers.get('Access-Control-Allow-Origin'), 'https://relay-market-demo.pages.dev');
  const bad = await call('/api/marketplace/orders', { method: 'OPTIONS', headers: { Origin: 'https://evil.example' } });
  assert.equal(bad.status, 403);
});
