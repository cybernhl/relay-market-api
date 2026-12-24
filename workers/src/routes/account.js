import { requireAccount } from '../auth/demoAuth.js';
import { json } from '../http/responses.js';
export const getAccount = async (ctx) => {
  const id = requireAccount(ctx.request);
  // 先推進訂單狀態，託管/餘額才正確
  await ctx.orderService.listMine(id);
  return json(await ctx.accountService.view(id));
};
