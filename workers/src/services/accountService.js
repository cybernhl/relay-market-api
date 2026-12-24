// 帳號邏輯：demo 帳號首次出現自動開戶（餘額 1000），餘額/託管彙總。
export class AccountService {
  constructor(accounts, orders) { this.accounts = accounts; this.orders = orders; }
  async ensure(id) {
    return (await this.accounts.get(id)) || this.accounts.create(id, 1000, Date.now());
  }
  async view(id) {
    const acct = await this.ensure(id);
    const mine = await this.orders.listByBuyer(id);
    const escrow = mine.filter((o) => ['escrow', 'active', 'timeout'].includes(o.state))
      .reduce((s, o) => s + o.price, 0);
    return { account_id: id, balance: acct.balance, escrow };
  }
}
