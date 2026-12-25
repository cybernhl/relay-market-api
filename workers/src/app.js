// 組裝層（composition root）：repositories -> services -> routes，單一職責分離。
import { AccountRepository } from './repositories/accounts.js';
import { ListingRepository } from './repositories/listings.js';
import { OrderRepository } from './repositories/orders.js';
import { LedgerRepository } from './repositories/ledger.js';
import { PairingRepository } from './repositories/pairings.js';
import { AccountService } from './services/accountService.js';
import { LedgerService } from './services/ledgerService.js';
import { ListingService } from './services/listingService.js';
import { MatchingService } from './services/matchingService.js';
import { OrderService } from './services/orderService.js';
import { NodeConfigService } from './services/nodeConfigService.js';
import { PairingService } from './services/pairingService.js';

export function buildContext(request, env) {
  const accounts = new AccountRepository(env);
  const listings = new ListingRepository(env);
  const orders = new OrderRepository(env);
  const ledger = new LedgerRepository(env);
  const accountService = new AccountService(accounts, orders);
  const ledgerService = new LedgerService(accounts, ledger);
  const pairings = new PairingRepository(env);
  const pairingService = new PairingService({ pairings, orders, ledgerService, env });
  const matching = new MatchingService(env, orders, ledgerService, pairings);
  return {
    request, env, params: {},
    accountService,
    listingService: new ListingService(listings, accountService),
    nodeConfigService: new NodeConfigService(),
    pairingService,
    orderService: new OrderService({ listings, orders, accountService, ledgerService, matching, pairingService }),
  };
}
