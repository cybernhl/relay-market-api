import { unauthorized } from '../http/errors.js';
// Demo auth：宿主 token 直接映射假名帳號（正式版換宿主簽章驗證/JWT）。
// Authorization: Bearer demo-buyer-1 -> account id "demo-buyer-1"
export function requireAccount(request) {
  const h = request.headers.get('Authorization') || '';
  const m = h.match(/^Bearer\s+(.+)$/i);
  if (!m) throw unauthorized();
  const id = m[1].trim().replace(/[^A-Za-z0-9_-]/g, '-').slice(0, 48);
  if (!id) throw unauthorized();
  return id;
}
