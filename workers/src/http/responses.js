export function json(data, status = 200, headers = {}) {
  return new Response(JSON.stringify(data), {
    status, headers: { 'Content-Type': 'application/json; charset=utf-8', ...headers },
  });
}
export function errorResponse(err, headers = {}) {
  const status = err.status || 500;
  return json({ error: err.code || 'internal', message: status === 500 ? '內部錯誤' : err.message }, status, headers);
}
export async function readJson(request) {
  try { return await request.json(); } catch { return {}; }
}
