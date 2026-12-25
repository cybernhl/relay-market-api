import { test } from 'node:test';
import assert from 'node:assert';
import worker from '../src/index.js';
const env = { ALLOWED_ORIGINS: 'https://relay-market-demo.pages.dev,https://relay-market-demo-*.edgeone.dev', MATCH_STEP_MS: '50', DISPATCH_TRANSPORT: 'none' };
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
  // EdgeOne 第二部署點（部署網域含 hash，pattern 只放行本專案前綴）
  const eo = await call('/api/marketplace/orders', { method: 'OPTIONS', headers: { Origin: 'https://relay-market-demo-dpfcqmbeg8ez.edgeone.dev' } });
  assert.equal(eo.status, 204);
  assert.equal(eo.headers.get('Access-Control-Allow-Origin'), 'https://relay-market-demo-dpfcqmbeg8ez.edgeone.dev');
  const eoBad = await call('/api/marketplace/orders', { method: 'OPTIONS', headers: { Origin: 'https://other-project.edgeone.dev' } });
  assert.equal(eoBad.status, 403);
});
test('node config validate/test + timeout immediate refund', async () => {
  const seller = { Authorization: 'Bearer seller-' + '8f2', 'Content-Type': 'application/json' };
  const cfg = { provider: 'emqx', host: 'node.example.com', port: 8883, tls: true, username: 'u', password: 'password123' };
  const v = await (await call('/api/marketplace/listings/validate-config', { method: 'POST', headers: seller, body: JSON.stringify({ config: cfg }) })).json();
  assert.equal(v.ok, true); assert.equal(v.preview.password, '••••••••');
  const t = await (await call('/api/marketplace/listings/test-connection', { method: 'POST', headers: seller, body: JSON.stringify({ config: cfg }) })).json();
  assert.equal(t.ok, true);
  const bad = await (await call('/api/marketplace/listings/test-connection', { method: 'POST', headers: seller, body: JSON.stringify({ config: { ...cfg, host: 'fail.example.com' } }) })).json();
  assert.equal(bad.ok, false);

  const buyer = { Authorization: 'Bearer ' + 'pairing-buyer', 'Content-Type': 'application/json' };
  const o = await (await call('/api/marketplace/orders', { method: 'POST', headers: buyer, body: JSON.stringify({ listing_id: 'svc-sg-01' }) })).json();
  await sleep(200);
  const timeout = await (await call('/api/marketplace/orders/' + o.id, { headers: buyer })).json();
  assert.equal(timeout.state, 'timeout');
  const refunded = await (await call(`/api/marketplace/orders/${o.id}/refund`, { method: 'POST', headers: buyer })).json();
  assert.equal(refunded.state, 'refunded');
  const acct = await (await call('/api/marketplace/account', { headers: buyer })).json();
  assert.equal(acct.balance, 1000); assert.equal(acct.escrow, 0);
});
test('pairing full flow: buy -> claim both -> report completed -> settle', async () => {
  const buyer = { Authorization: 'Bearer ' + 'pairing-buyer', 'Content-Type': 'application/json' };
  const o = await (await call('/api/marketplace/orders', { method: 'POST', headers: buyer, body: JSON.stringify({ listing_id: 'svc-tw-01', pairing: true }) })).json();
  assert.ok(o.pairing.client.code && o.pairing.server.code);
  assert.notEqual(o.pairing.client.code, o.pairing.server.code);
  const claim = async (code) => (await call('/api/marketplace/pairing/claim', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ code, device: 'phone' }) })).json();
  const c = await claim(o.pairing.client.code.toLowerCase().replace('-', ''));
  assert.equal(c.role, 'client'); assert.equal(c.init.host, 'broker.emqx.io'); assert.ok(c.real.topic.includes('/real'));
  const s = await claim(o.pairing.server.code);
  assert.equal(s.role, 'server');
  const bad = await call('/api/marketplace/pairing/claim', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ code: 'ZZZZ-ZZZZ' }) });
  assert.equal(bad.status, 404);
  const report = async (code, status) => (await call('/api/marketplace/pairing/report', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ code, status, detail: '55/55 PASS' }) })).json();
  await report(o.pairing.client.code, 'handshaked');
  const mid = await report(o.pairing.client.code, 'completed');
  assert.equal(mid.order_state, 'active');
  const done = await report(o.pairing.server.code, 'completed');
  assert.equal(done.order_state, 'closed');
  const acct = await (await call('/api/marketplace/account', { headers: buyer })).json();
  assert.equal(acct.balance, 900); assert.equal(acct.escrow, 0);
  const sellerOrders = await (await call('/api/marketplace/seller/orders', { headers: { Authorization: 'Bearer ' + 'seller-8f2' } })).json();
  assert.ok(sellerOrders.some((x) => x.id === o.id && x.pairing.server.code === o.pairing.server.code));
});
