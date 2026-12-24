// CORS 限宿主：ALLOWED_ORIGINS 逗號清單 + localhost 開發來源。
// 清單項可含單一 * 萬用字元（只比對一段 [a-z0-9-]，如 EdgeOne 部署網域
// https://relay-market-demo-*.edgeone.dev），避免放行任意子網域。
function originAllowed(origin, allowed) {
  return allowed.some((entry) => {
    if (!entry.includes('*')) return entry === origin;
    const re = new RegExp('^' + entry.split('*').map((part) =>
      part.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('[a-z0-9-]+') + '$');
    return re.test(origin);
  });
}
export function corsHeaders(request, env) {
  const origin = request.headers.get('Origin') || '';
  const allowed = (env.ALLOWED_ORIGINS || '').split(',').map((s) => s.trim()).filter(Boolean);
  const isLocal = /^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(origin);
  if (!origin || (!originAllowed(origin, allowed) && !isLocal)) return {};
  return {
    'Access-Control-Allow-Origin': origin,
    'Access-Control-Allow-Methods': 'GET,POST,OPTIONS',
    'Access-Control-Allow-Headers': 'Authorization,Content-Type',
    'Access-Control-Max-Age': '86400',
    Vary: 'Origin',
  };
}
export function preflight(request, env) {
  const headers = corsHeaders(request, env);
  if (!headers['Access-Control-Allow-Origin']) return new Response(null, { status: 403 });
  return new Response(null, { status: 204, headers });
}
