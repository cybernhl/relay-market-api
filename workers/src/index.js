// Worker 入口：CORS、schema 確保、路由、錯誤處理。
import { buildContext } from './app.js';
import { route } from './router.js';
import { corsHeaders, preflight } from './http/cors.js';
import { errorResponse } from './http/responses.js';
import { ensureSchema } from './db/schema.js';

export default {
  async fetch(request, env) {
    if (request.method === 'OPTIONS') return preflight(request, env);
    const headers = corsHeaders(request, env);
    try {
      await ensureSchema(env);
      const res = await route(buildContext(request, env));
      for (const [k, v] of Object.entries(headers)) res.headers.set(k, v);
      return res;
    } catch (err) {
      if (!err.status) console.error(err);
      return errorResponse(err, headers);
    }
  },
};
export { MarketStore } from './db/durableStore.js';
