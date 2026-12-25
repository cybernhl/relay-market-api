import { json, readJson } from '../http/responses.js';
// 配對碼端點：手機無帳號，以碼領取/回報（碼即憑證，見 pairingService）。
export const claimPairing = async (ctx) => {
  const body = await readJson(ctx.request);
  return json(await ctx.pairingService.claim(body.code, body));
};
export const reportPairing = async (ctx) => {
  const body = await readJson(ctx.request);
  return json(await ctx.pairingService.report(body.code, body));
};
