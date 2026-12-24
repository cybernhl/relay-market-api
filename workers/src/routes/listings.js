import { requireAccount } from '../auth/demoAuth.js';
import { json, readJson } from '../http/responses.js';
export const listListings = async (ctx) => json(await ctx.listingService.list());
export const createListing = async (ctx) =>
  json(await ctx.listingService.create(requireAccount(ctx.request), await readJson(ctx.request)), 201);
