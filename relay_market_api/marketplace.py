"""Anonymous matching marketplace (SPEC 18/18.6): pseudonymous accounts,
hosted listings, escrow orders, seat templates, external broker adapter.

SPEC 18.6: the seller lists a hosted broker real configuration + agreed
passphrase + init entrance (init broker/topic1/passphrase). The hosted
configuration and passphrase are marketplace-private: public listing/order
views expose only spec/region/price/capability/state. The buyer purchases
the init entrance (sealed delivery by the platform), not broker real.

Balances live in the platform credits dict (shared reference) so shop escrow
and session metering reconcile in one ledger. Passwords are only ever read
from environment variables and never logged or returned by the API.
"""
import json, os, secrets, threading, time

from .common import derive_topic1, new_id, passphrase_hash, sha256_hex

EXTERNAL_ENV = {
    "host": "RELAY_EXTERNAL_BROKER_HOST",
    "port": "RELAY_EXTERNAL_BROKER_PORT",
    "username": "RELAY_EXTERNAL_BROKER_USERNAME",
    "password": "RELAY_EXTERNAL_BROKER_PASSWORD",
    "tls": "RELAY_EXTERNAL_BROKER_TLS",
    "seat_id": "RELAY_EXTERNAL_BROKER_SEAT_ID",
    "client_username": "RELAY_EXTERNAL_BROKER_CLIENT_USERNAME",
    "client_password": "RELAY_EXTERNAL_BROKER_CLIENT_PASSWORD",
    "server_username": "RELAY_EXTERNAL_BROKER_SERVER_USERNAME",
    "server_password": "RELAY_EXTERNAL_BROKER_SERVER_PASSWORD",
}
REQUIRED_EXTERNAL = ("host", "port", "username", "password")


def external_broker_config(env=None):
    """Return (config, missing_env_names). Config is None when incomplete."""
    env = os.environ if env is None else env
    missing = [EXTERNAL_ENV[k] for k in REQUIRED_EXTERNAL if not env.get(EXTERNAL_ENV[k])]
    if missing:
        return None, missing
    try:
        port = int(env[EXTERNAL_ENV["port"]])
    except ValueError:
        return None, [EXTERNAL_ENV["port"] + " (not an integer)"]
    tls_raw = str(env.get(EXTERNAL_ENV["tls"], "1")).lower()
    cfg = {
        "host": env[EXTERNAL_ENV["host"]],
        "port": port,
        "username": env[EXTERNAL_ENV["username"]],
        "password": env[EXTERNAL_ENV["password"]],
        "tls": tls_raw not in ("0", "false", "no", "off"),
        "seat_id": env.get(EXTERNAL_ENV["seat_id"]) or "seat-external-1",
        "client_username": env.get(EXTERNAL_ENV["client_username"]),
        "client_password": env.get(EXTERNAL_ENV["client_password"]),
        "server_username": env.get(EXTERNAL_ENV["server_username"]),
        "server_password": env.get(EXTERNAL_ENV["server_password"]),
        "source": "customer_broker_external",
    }
    return cfg, []


def public_external_config(cfg):
    """Safe view: never expose passwords."""
    if not cfg:
        return None
    return {k: cfg[k] for k in ("host", "port", "username", "tls", "seat_id", "source")}


def seat_template_package(seat_id, seller_id=None):
    """Personalized seat template bundle (SPEC 18.3). The template is public;
    the paid seat entitlement is enforced platform-side."""
    prefix = f"relay/{seat_id}"
    aws_policy = {
        "Version": "2012-10-17",
        "Statement": [
            {"Effect": "Allow", "Action": "iot:Connect",
             "Resource": f"arn:aws:iot:REGION:ACCOUNT:client/{seat_id}-*"},
            {"Effect": "Allow", "Action": ["iot:Publish", "iot:Receive"],
             "Resource": f"arn:aws:iot:REGION:ACCOUNT:topic/{prefix}/*"},
            {"Effect": "Allow", "Action": "iot:Subscribe",
             "Resource": f"arn:aws:iot:REGION:ACCOUNT:topicfilter/{prefix}/*"},
        ],
    }
    files = {
        "seat.json": json.dumps({
            "seat_id": seat_id, "seller_id": seller_id,
            "topic_prefix": prefix + "/#",
            "session_topic_pattern": prefix + "/{match_id}/#",
            "requirements": {"mqtt": 5, "tls": True, "qos": 1, "topic_acl": True},
            "note": "Run the template for your broker, then return endpoint + "
                    "credentials to the platform. Seat entitlement is checked "
                    "platform-side; unpaid/expired seats are never matched.",
        }, indent=2, ensure_ascii=False),
        "mosquitto-acl.txt": (
            f"# Mosquitto ACL for seat {seat_id} (customer-owned broker)\n"
            f"user {seat_id}-client\n"
            f"topic readwrite {prefix}/#\n"
            f"user {seat_id}-server\n"
            f"topic readwrite {prefix}/#\n"
            "# deny everything else: allow_anonymous false + default deny\n"),
        "hivemq-acl.txt": (
            f"# HiveMQ / HiveMQ Cloud role permissions for seat {seat_id}\n"
            f"# Create role relay-{seat_id} and assign it to the seat user(s):\n"
            f"publish:   {prefix}/#\n"
            f"subscribe: {prefix}/#\n"
            "# No other topics. Prefer separate client/server users with the\n"
            "# same topic scope; the platform assigns short-lived match ids\n"
            f"# under {prefix}/{{match_id}}/# per session.\n"),
        "aws-iot-policy.json": json.dumps(aws_policy, indent=2),
        "aws-iot-cloudformation.yaml": (
            "# AWS IoT seat provisioning (run in the customer's own account)\n"
            "AWSTemplateFormatVersion: '2010-09-09'\n"
            f"Description: Relay seat {seat_id} - Thing + policy scoped to {prefix}/#\n"
            "Resources:\n"
            "  SeatThing:\n"
            "    Type: AWS::IoT::Thing\n"
            "    Properties:\n"
            f"      ThingName: {seat_id}\n"
            "  SeatPolicy:\n"
            "    Type: AWS::IoT::Policy\n"
            "    Properties:\n"
            f"      PolicyName: relay-{seat_id}\n"
            "      PolicyDocument: !Sub |\n"
            + "\n".join("        " + line for line in
                        json.dumps(aws_policy, indent=2).splitlines())
            + "\n# After deploy: create a certificate from the platform CSR,\n"
              "# attach SeatPolicy + SeatThing, return endpoint + certificate.\n"),
        "README.txt": (
            f"Seat {seat_id} template package\n"
            f"Topic prefix: {prefix}/#  (per-session: {prefix}/{{match_id}}/#)\n"
            "1. Pick the file for your broker (Mosquitto/HiveMQ/AWS IoT).\n"
            "2. Apply it in your own account; broker cost stays with you.\n"
            "3. Return endpoint + seat credentials to the platform.\n"
            "4. Platform pings the seat, then assigns it as broker real\n"
            "   for matched sessions. Payloads are E2E encrypted; you see\n"
            "   connection metadata and traffic volume only.\n"),
    }
    return {"seat_id": seat_id, "seller_id": seller_id,
            "topic_prefix": prefix + "/#", "files": files}


class MarketplaceError(ValueError):
    """Neutral error code only: never leaks counterparty/config detail."""
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def validate_broker_config(cfg, local_host=None, local_port=None, now_ms=None):
    """Hosted broker real config validity (SPEC 18.7). Returns
    (valid, neutral_code). Trial-connect itself is platform-side; this
    checks shape/expiry. Simulated-local descriptors are valid in PoC."""
    cfg = cfg or {}
    now_ms = now_ms or int(time.time() * 1000)
    if cfg.get("expires_at") and int(cfg["expires_at"]) < now_ms:
        return False, "config_invalid"
    if cfg.get("source") == "customer_broker_simulated_local" and not cfg.get("host"):
        return True, None
    host, port = cfg.get("host"), cfg.get("port")
    if not host or not port:
        return False, "config_invalid"
    try:
        port = int(port)
    except (TypeError, ValueError):
        return False, "config_invalid"
    if not (1 <= port <= 65535):
        return False, "config_invalid"
    if (host, port) == (local_host, local_port):
        return True, None   # local broker simulates customer broker in PoC
    if not cfg.get("username") or not cfg.get("password"):
        return False, "config_invalid"
    return True, None


class Marketplace:
    """Listings + escrow shop orders. `balances` is the platform credits dict."""

    def __init__(self, balances, commission_ratio=0.10):
        self.balances = balances
        self.commission_ratio = commission_ratio
        self.accounts = {}    # id -> {id, pseudonym, role, reputation}
        self.listings = {}    # id -> listing
        self.shop_orders = {}  # id -> order
        self.escrow_total = 0
        self.lock = threading.RLock()   # atomic seat deduction (18.7)
        self.idempotency = {}           # (buyer_id, key) -> shop_order_id
        self.custom_backups = {}        # id -> custom backup init broker (18.10)

    # ---------- accounts / listings ----------
    def create_account(self, pseudonym, role, initial_balance=0):
        if role not in ("buyer", "seller"):
            raise MarketplaceError("invalid_role")
        acct_id = new_id("anon-")
        self.accounts[acct_id] = {"id": acct_id, "pseudonym": pseudonym,
                                  "role": role, "reputation": 100,
                                  "account_balance": 0, "balance_ledger": []}
        self.balances.setdefault(acct_id, int(initial_balance))
        return self.accounts[acct_id]

    def ensure_account(self, acct_id, pseudonym, role):
        if acct_id not in self.accounts:
            self.accounts[acct_id] = {"id": acct_id, "pseudonym": pseudonym,
                                      "role": role, "reputation": 100,
                                      "account_balance": 0,
                                      "balance_ledger": []}
            self.balances.setdefault(acct_id, 0)
        return self.accounts[acct_id]

    def _ledger(self, acct_id, entry_type, amount, shop_order_id=None,
                reason=None, destination=None):
        acct = self.accounts[acct_id]
        acct.setdefault("account_balance", 0)
        acct.setdefault("balance_ledger", [])
        acct["balance_ledger"].append({
            "type": entry_type, "amount": int(amount),
            "shop_order_id": shop_order_id, "reason": reason,
            "destination": destination,
            "balance_after": acct["account_balance"],
            "ts": int(time.time() * 1000)})

    def account_balance(self, acct_id):
        return self.accounts.get(acct_id, {}).get("account_balance", 0)

    def create_listing(self, seller_id, name, price, capability=None, seats=1,
                       service="api-processing", broker_spec=None, region=None,
                       available_window=None, broker_real_config=None,
                       passphrase=None):
        # SPEC 18.6 step 1: broker real config + passphrase are hosted by
        # the marketplace and never published; topic1 is generated here so
        # the seller agent can stand by on it before any buyer appears.
        if seller_id not in self.accounts:
            raise MarketplaceError("unknown_seller")
        if int(price) <= 0 or int(seats) <= 0:
            raise MarketplaceError("invalid_listing")
        listing_id = new_id("lst-")
        seat_id = new_id("seat-")
        topic1, _nonce = derive_topic1(secrets.token_bytes(32), listing_id)
        dynamic_passphrase = passphrase or secrets.token_urlsafe(24)
        listing = {
            "listing_id": listing_id, "seller_id": seller_id,
            "seller_pseudonym": self.accounts[seller_id]["pseudonym"],
            "name": name, "price": int(price), "service": service,
            "capability": capability or {},
            "product": "init_entrance_hosted_broker_real",
            "broker_spec": broker_spec or {"mqtt": 5, "tls": True, "qos": 1},
            "region": region, "available_window": available_window,
            "seats_total": int(seats),
            "seats_available": int(seats), "seat_id": seat_id,
            "state": "LISTED", "history": [],
            "entrance_epoch": 1, "invalidated_entrances": 0,
            "seller_online": False, "last_heartbeat_ts": None,
            "config_valid": None, "active_match_order_id": None,
            "created_ts": int(time.time() * 1000),
            # private hosted material: stripped from every public view
            "_broker_real_config": broker_real_config or
                {"source": "customer_broker_simulated_local", "seat_id": seat_id},
            # SPEC 18.9: backend dynamically generates the passphrase and
            # stores only its hash; plaintext is pending only until the
            # sealed standby entrance is delivered to the seller SDK.
            "_passphrase_hash": passphrase_hash(dynamic_passphrase),
            "_pending_passphrase": dynamic_passphrase,
            "_topic1": topic1,
        }
        listing["history"].append(
            {"state": "LISTED", "ts": int(time.time() * 1000)})
        self.listings[listing_id] = listing
        return listing

    def present_listing(self, listing_id, deposit_paid=False,
                        seller_online=True, config_valid=True):
        """SPEC 18.6 step 2 + 18.7: presented only after payment
        confirmation, seller heartbeat online, and hosted config valid."""
        listing = self.listings.get(listing_id)
        if not listing:
            raise MarketplaceError("listing_unavailable")
        if listing["state"] != "LISTED":
            raise MarketplaceError("listing_unavailable")
        if not deposit_paid:
            raise MarketplaceError("deposit_unconfirmed")
        if not seller_online:
            raise MarketplaceError("seller_offline")
        if not config_valid:
            raise MarketplaceError("config_invalid")
        listing["state"] = "PRESENTED"
        listing["history"].append(
            {"state": "PRESENTED", "ts": int(time.time() * 1000)})
        return listing

    def new_attempt_entrance(self, listing_id):
        """SPEC 18.9: every match attempt gets a fresh init topic +
        dynamically generated passphrase; old ones are invalidated
        immediately. Backend stores only the passphrase hash; the
        plaintext is returned once for sealed delivery to both SDKs."""
        listing = self.listings[listing_id]
        topic1, _ = derive_topic1(secrets.token_bytes(32), listing_id)
        passphrase = secrets.token_urlsafe(24)
        listing["_topic1"] = topic1
        listing["_passphrase_hash"] = passphrase_hash(passphrase)
        listing["_pending_passphrase"] = None
        listing["entrance_epoch"] += 1
        listing["invalidated_entrances"] += 1
        return topic1, passphrase

    def rotate_entrance(self, listing_id):
        """Invalidate topic1+passphrase (failure/expiry/completion) and
        issue fresh standby ones. Plaintext pending until sealed standby
        delivery, then cleared by the platform."""
        listing = self.listings[listing_id]
        topic1, passphrase = self.new_attempt_entrance(listing_id)
        listing["_pending_passphrase"] = passphrase
        return listing

    def record_resend(self, shop_order_id, requested_by, cooldown_s,
                      limit, now_ms=None):
        """Resend bookkeeping (SPEC 18.9): cooldown + limit + order log.
        Returns 'ok' or 'limit_exceeded'; raises MarketplaceError with
        neutral code resend_cooldown / resend_unavailable."""
        now_ms = now_ms or int(time.time() * 1000)
        order = self.shop_orders[shop_order_id]
        if order["state"] not in ("PAID_ESCROW", "MATCH_SENT"):
            raise MarketplaceError("resend_unavailable")
        last = order.get("last_resend_ts") or 0
        if last and now_ms - last < cooldown_s * 1000:
            raise MarketplaceError("resend_cooldown")
        if order.get("resend_count", 0) >= limit:
            return "limit_exceeded"
        order["resend_count"] = order.get("resend_count", 0) + 1
        order["attempt"] = order.get("attempt", 1) + 1
        order["last_resend_ts"] = now_ms
        order.setdefault("resend_history", []).append(
            {"attempt": order["attempt"], "requested_by": requested_by,
             "ts": now_ms})
        return "ok"

    @staticmethod
    def public_listing(listing):
        """Public product view: spec/region/price/capability only.
        No broker real config, passphrase or topic1."""
        return {k: v for k, v in listing.items() if not k.startswith("_")}

    @staticmethod
    def public_order(order):
        return {k: v for k, v in order.items() if not k.startswith("_")}

    # ---------- shop orders / escrow ----------
    def _transition(self, order, state):
        order["state"] = state
        order["history"].append({"state": state, "ts": int(time.time() * 1000)})

    def place_order(self, buyer_id, listing_id, qty=1, idempotency_key=None,
                    seller_online=True):
        with self.lock:
            return self._place_order_locked(buyer_id, listing_id, qty,
                                            idempotency_key, seller_online)

    def _place_order_locked(self, buyer_id, listing_id, qty=1,
                            idempotency_key=None, seller_online=True):
        """SPEC 18.6 step 3: buyer pays escrow and purchases the init
        entrance only; broker real config is not delivered here."""
        if buyer_id not in self.accounts:
            raise MarketplaceError("unknown_buyer")
        listing = self.listings.get(listing_id)
        if not listing:
            raise MarketplaceError("listing_unavailable")
        if idempotency_key:
            existing = self.idempotency.get((buyer_id, idempotency_key))
            if existing and existing in self.shop_orders:
                return self.shop_orders[existing]   # no double escrow/seat
        if listing["state"] != "PRESENTED":
            raise MarketplaceError("listing_unavailable")
        if not seller_online:
            raise MarketplaceError("seller_offline")
        qty = int(qty)
        if qty <= 0 or listing["seats_available"] < qty:
            raise MarketplaceError("seat_unavailable")
        total = listing["price"] * qty
        # SPEC 18.8: refund account balance is spent first (offset),
        # remaining amount from prepaid credits.
        buyer_acct = self.accounts[buyer_id]
        balance_used = min(buyer_acct.get("account_balance", 0), total)
        credits_used = total - balance_used
        if self.balances.get(buyer_id, 0) < credits_used:
            raise MarketplaceError("insufficient_balance")
        buyer_acct["account_balance"] = \
            buyer_acct.get("account_balance", 0) - balance_used
        self.balances[buyer_id] -= credits_used
        self.escrow_total += total
        listing["seats_available"] -= qty
        order_id = new_id("shop-")
        order = {
            "shop_order_id": order_id, "buyer_id": buyer_id,
            "buyer_pseudonym": self.accounts[buyer_id]["pseudonym"],
            "seller_id": listing["seller_id"],
            "seller_pseudonym": listing["seller_pseudonym"],
            "listing_id": listing_id, "listing_name": listing["name"],
            "seat_id": listing["seat_id"], "qty": qty, "total": total,
            "escrow": total, "state": "PAID_ESCROW", "history": [],
            "match_id": None, "settled_txns": None,
            "commission": None, "seller_payout": None, "refund": None,
            "payment": {"account_balance_used": balance_used,
                        "credits_used": credits_used},
            "refund_destination": None,
            "init_entrance_delivered": False,
            "broker_real_released": False, "match_acked": False,
            "completion_reports": [], "init_detached": False,
            "invalidated": False,
            "topic1_hash": sha256_hex(listing["_topic1"].encode()),
            "attempt": 1, "resend_count": 0, "resend_history": [],
            "last_resend_ts": None,
            "created_ts": int(time.time() * 1000),
        }
        self.shop_orders[order_id] = order
        if balance_used:
            self._ledger(buyer_id, "purchase_offset", -balance_used,
                         shop_order_id=order_id, reason="balance_offset")
        if idempotency_key:
            self.idempotency[(buyer_id, idempotency_key)] = order_id
            order["idempotency_key"] = idempotency_key
        self._transition(order, "PAID_ESCROW")
        return order

    # SPEC 18.6 state machine marks (platform drives these):
    # PAID_ESCROW -> MATCH_SENT -> ACKED -> HANDSHAKING ->
    # COMPLETED_REPORTED -> MATCH_COMPLETED -> SESSION_ACTIVE ->
    # SETTLING -> CLOSED; branches DISPUTED / REFUNDED / EXPIRED.
    def mark_init_entrance_delivered(self, shop_order_id, match_id):
        order = self.shop_orders[shop_order_id]
        order["match_id"] = match_id
        order["init_entrance_delivered"] = True
        return order

    def mark_match_sent(self, shop_order_id):
        order = self.shop_orders[shop_order_id]
        if order["state"] != "PAID_ESCROW":
            return order
        order["broker_real_released"] = True   # sealed on topic1 only
        listing = self.listings.get(order["listing_id"])
        if listing:
            listing["active_match_order_id"] = shop_order_id
        self._transition(order, "MATCH_SENT")
        return order

    def mark_acked(self, shop_order_id):
        order = self.shop_orders[shop_order_id]
        if order["state"] != "MATCH_SENT":
            return order
        order["match_acked"] = True
        self._transition(order, "ACKED")
        return order

    def mark_handshaking(self, shop_order_id):
        order = self.shop_orders[shop_order_id]
        if order["state"] != "ACKED":
            return order
        self._transition(order, "HANDSHAKING")
        return order

    def record_completion_report(self, shop_order_id, peer_id):
        """Returns True only when BOTH parties reported; a single report
        never completes the match."""
        order = self.shop_orders[shop_order_id]
        if peer_id not in order["completion_reports"]:
            order["completion_reports"].append(peer_id)
        both = len(order["completion_reports"]) >= 2
        if both and order["state"] == "HANDSHAKING":
            self._transition(order, "COMPLETED_REPORTED")
        return both

    def mark_match_completed(self, shop_order_id):
        order = self.shop_orders[shop_order_id]
        if order["state"] != "COMPLETED_REPORTED":
            return order
        order["init_detached"] = True
        self._transition(order, "MATCH_COMPLETED")
        self._transition(order, "SESSION_ACTIVE")
        return order

    def attach_match(self, shop_order_id, match_id):
        order = self.shop_orders[shop_order_id]
        order["match_id"] = match_id
        return order

    def mark_active(self, shop_order_id):
        order = self.shop_orders[shop_order_id]
        if order["state"] == "MATCH_COMPLETED":
            self._transition(order, "SESSION_ACTIVE")
        return order

    def release_escrow(self, shop_order_id, settled_txns=0):
        """Delivery confirmed: pay seller minus platform commission."""
        order = self.shop_orders[shop_order_id]
        if order["state"] in ("CLOSED", "REFUNDED") or order["escrow"] <= 0:
            return order
        total = order["escrow"]
        commission = int(round(total * self.commission_ratio))
        payout = total - commission
        self.escrow_total -= total
        order["escrow"] = 0
        order["commission"] = commission
        order["seller_payout"] = payout
        order["settled_txns"] = settled_txns
        self.balances[order["seller_id"]] = \
            self.balances.get(order["seller_id"], 0) + payout
        listing = self.listings.get(order["listing_id"])
        if listing and listing.get("active_match_order_id") == shop_order_id:
            listing["active_match_order_id"] = None
        self._transition(order, "SETTLING")
        self._transition(order, "CLOSED")
        return order

    def dispute(self, shop_order_id, reason="buyer_dispute"):
        order = self.shop_orders[shop_order_id]
        if order["state"] in ("CLOSED", "REFUNDED"):
            raise MarketplaceError("order_closed")
        order["dispute_reason"] = reason
        self._transition(order, "DISPUTED")   # escrow stays frozen
        return order

    def refund(self, shop_order_id, reason="refund",
               destination="account_balance"):
        """SPEC 18.8: void/timeout refunds go to buyer account balance for
        next purchase offset. Exceptions (dispute adjudication, fraud,
        platform fault, account closure) use destination='original_payment'."""
        order = self.shop_orders[shop_order_id]
        if order["state"] in ("CLOSED", "REFUNDED"):
            raise MarketplaceError("order_closed")
        amount = order["escrow"]
        self.escrow_total -= amount
        order["escrow"] = 0
        order["refund"] = amount
        order["refund_reason"] = reason
        order["refund_destination"] = destination
        if destination == "original_payment":
            self.balances[order["buyer_id"]] = \
                self.balances.get(order["buyer_id"], 0) + amount
            self._ledger(order["buyer_id"], "original_refund", amount,
                         shop_order_id=shop_order_id, reason=reason,
                         destination=destination)
        else:
            acct = self.accounts[order["buyer_id"]]
            acct["account_balance"] = acct.get("account_balance", 0) + amount
            self._ledger(order["buyer_id"], "refund_credit", amount,
                         shop_order_id=shop_order_id, reason=reason,
                         destination="account_balance")
        order["invalidated"] = True   # topic1/passphrase/creds never reused
        listing = self.listings.get(order["listing_id"])
        if listing:
            listing["seats_available"] += order["qty"]
            if listing.get("active_match_order_id") == shop_order_id:
                listing["active_match_order_id"] = None
        self._transition(order, "REFUNDED")
        return order

    def expire(self, shop_order_id, reason="expired"):
        """EXPIRED branch: escrow returned, entrance invalidated."""
        order = self.shop_orders[shop_order_id]
        if order["state"] in ("CLOSED", "REFUNDED", "EXPIRED"):
            raise MarketplaceError("order_closed")
        amount = order["escrow"]
        self.escrow_total -= amount
        order["escrow"] = 0
        order["refund"] = amount
        order["refund_reason"] = reason
        order["refund_destination"] = "account_balance"
        order["invalidated"] = True
        acct = self.accounts[order["buyer_id"]]
        acct["account_balance"] = acct.get("account_balance", 0) + amount
        self._ledger(order["buyer_id"], "refund_credit", amount,
                     shop_order_id=shop_order_id, reason=reason,
                     destination="account_balance")
        listing = self.listings.get(order["listing_id"])
        if listing:
            listing["seats_available"] += order["qty"]
            if listing.get("active_match_order_id") == shop_order_id:
                listing["active_match_order_id"] = None
        self._transition(order, "EXPIRED")
        return order

    def pending_paid_order(self, buyer_id=None, seller_id=None):
        for order in self.shop_orders.values():
            if order["state"] != "PAID_ESCROW":
                continue
            if buyer_id and order["buyer_id"] != buyer_id:
                continue
            if seller_id and order["seller_id"] != seller_id:
                continue
            return order
        return None

    def deduct_reputation(self, acct_id, points, reason_code):
        acct = self.accounts.get(acct_id)
        if not acct:
            return None
        acct["reputation"] = max(0, acct.get("reputation", 100) - int(points))
        acct.setdefault("reputation_events", []).append(
            {"points": -int(points), "reason": reason_code,
             "ts": int(time.time() * 1000)})
        return acct["reputation"]

    # ---------- custom backup init broker (SPEC 18.10) ----------
    @staticmethod
    def public_custom_backup(rec):
        """Public view: never the probe password; metadata warning explicit."""
        return {"custom_backup_id": rec["custom_backup_id"],
                "proposer_id": rec["proposer_id"],
                "buyer_id": rec["buyer_id"], "seller_id": rec["seller_id"],
                "broker": {"host": rec["broker"].get("host"),
                           "port": rec["broker"].get("port"),
                           "tls": bool(rec["broker"].get("tls", True))},
                "validated": rec["validated"],
                "validation": rec.get("validation"),
                "consents": sorted(rec["consents"]),
                "both_consented": rec["buyer_id"] in rec["consents"]
                and rec["seller_id"] in rec["consents"],
                "enabled": rec["enabled"],
                "metadata_warning": "備援 broker 擁有者可見連線 metadata"
                "（IP/時間/topic），內容仍 sealed/E2E 加密"}

    def propose_custom_backup(self, proposer_id, buyer_id, seller_id, broker,
                              validated=False, validation=None):
        if proposer_id not in (buyer_id, seller_id):
            raise MarketplaceError("not_order_party")
        if not broker or not broker.get("host") or not broker.get("port"):
            raise MarketplaceError("config_invalid")
        if not broker.get("tls", True):
            raise MarketplaceError("tls_required")
        rec = {"custom_backup_id": new_id("cbk-"),
               "proposer_id": proposer_id, "buyer_id": buyer_id,
               "seller_id": seller_id, "broker": dict(broker),
               "validated": bool(validated), "validation": validation,
               "consents": {proposer_id}, "enabled": False,
               "ts": int(time.time() * 1000)}
        self.custom_backups[rec["custom_backup_id"]] = rec
        return rec

    def consent_custom_backup(self, custom_backup_id, account_id):
        rec = self.custom_backups.get(custom_backup_id)
        if not rec:
            raise MarketplaceError("not_found")
        if account_id not in (rec["buyer_id"], rec["seller_id"]):
            raise MarketplaceError("not_order_party")
        rec["consents"] = set(rec["consents"]) | {account_id}
        return rec

    def enable_custom_backup(self, custom_backup_id):
        """Enable only after marketplace validation AND both parties consent:
        one side must not redirect the other to an unagreed broker."""
        rec = self.custom_backups.get(custom_backup_id)
        if not rec:
            raise MarketplaceError("not_found")
        if not rec["validated"]:
            raise MarketplaceError("backup_not_validated")
        if not (rec["buyer_id"] in rec["consents"]
                and rec["seller_id"] in rec["consents"]):
            raise MarketplaceError("backup_consent_required")
        rec["enabled"] = True
        return rec


    def export_state(self):
        """Full persistence incl. hosted private material (runtime only,
        never via API) so backend restart can recover orders (18.7)."""
        return {"balances": dict(self.balances), "accounts": self.accounts,
                "listings": self.listings, "shop_orders": self.shop_orders,
                "escrow_total": self.escrow_total,
                "idempotency": {f"{k[0]}|{k[1]}": v
                                for k, v in self.idempotency.items()},
                "custom_backups": {k: {**v, "consents": sorted(v["consents"])}
                                   for k, v in self.custom_backups.items()}}

    def import_state(self, state):
        self.balances.clear(); self.balances.update(state["balances"])
        self.accounts = state["accounts"]
        self.listings = state["listings"]
        self.shop_orders = state["shop_orders"]
        self.escrow_total = state["escrow_total"]
        self.idempotency = {}
        for k, v in (state.get("idempotency") or {}).items():
            buyer, _, key = k.partition("|")
            self.idempotency[(buyer, key)] = v
        self.custom_backups = {}
        for k, v in (state.get("custom_backups") or {}).items():
            v = dict(v); v["consents"] = set(v.get("consents") or [])
            self.custom_backups[k] = v

    def snapshot(self):
        return {
            "accounts": list(self.accounts.values()),
            "listings": [self.public_listing(l) for l in self.listings.values()],
            "shop_orders": [self.public_order(o)
                            for o in self.shop_orders.values()],
            "escrow_total": self.escrow_total,
            "commission_ratio": self.commission_ratio,
            "custom_backups": [self.public_custom_backup(r)
                               for r in self.custom_backups.values()],
        }


class TamperRisk:
    """SPEC 18.12 marketplace risk handling for verification-failure
    reports: per-identity counts -> flag / quota reduction / suspension,
    same content hash at volume -> forgery-source tracking alert.
    Reports carry hash + failure type only, never plaintext."""

    def __init__(self, flag_threshold=3, suspend_threshold=5,
                 hash_alert_threshold=3):
        self.flag_threshold = flag_threshold
        self.suspend_threshold = suspend_threshold
        self.hash_alert_threshold = hash_alert_threshold
        self.reports = []
        self.by_identity = {}
        self.by_hash = {}
        self.flagged = set()
        self.suspended = set()
        self.hash_alerts = set()

    def record(self, report):
        iid = report.get("peer_id")
        content_hash = report.get("content_hash")
        self.reports.append(report)
        self.by_identity[iid] = self.by_identity.get(iid, 0) + 1
        if content_hash:
            self.by_hash[content_hash] = self.by_hash.get(content_hash, 0) + 1
            if self.by_hash[content_hash] >= self.hash_alert_threshold:
                self.hash_alerts.add(content_hash)
        actions = []
        if self.by_identity[iid] >= self.flag_threshold:
            if iid not in self.flagged:
                actions.append("risk_flagged")
            self.flagged.add(iid)
            actions.append("quota_reduced")
        if self.by_identity[iid] >= self.suspend_threshold:
            if iid not in self.suspended:
                actions.append("suspended_freeze_orders")
            self.suspended.add(iid)
        if content_hash in self.hash_alerts:
            actions.append("hash_source_tracking")
        return {"peer_id": iid, "count": self.by_identity[iid],
                "hash_count": self.by_hash.get(content_hash, 0),
                "flagged": iid in self.flagged,
                "suspended": iid in self.suspended,
                "actions": sorted(set(actions))}

    def snapshot(self):
        return {"reports": self.reports,
                "by_identity": dict(self.by_identity),
                "by_hash": dict(self.by_hash),
                "flagged": sorted(self.flagged),
                "suspended": sorted(self.suspended),
                "hash_alerts": sorted(self.hash_alerts),
                "quota_factor": {i: 0.5 for i in self.flagged}}
