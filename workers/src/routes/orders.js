import { requireAccount } from '../auth/demoAuth.js';
import { json, readJson } from '../http/responses.js';
export const listOrders = async (ctx) =>
  json(await ctx.orderService.listMine(requireAccount(ctx.request)));
export const createOrder = async (ctx) =>
  json(await ctx.orderService.buy(requireAccount(ctx.request), await readJson(ctx.request)), 201);
export const getOrder = async (ctx) =>
  json(await ctx.orderService.getMine(requireAccount(ctx.request), ctx.params.id));
export const resendOrder = async (ctx) =>
  json(await ctx.orderService.resend(requireAccount(ctx.request), ctx.params.id));

export const refundOrder = async (ctx) =>
  json(await ctx.orderService.refund(requireAccount(ctx.request), ctx.params.id));
export const listSellerOrders = async (ctx) =>
  json(await ctx.orderService.listSellerMine(requireAccount(ctx.request)));
