"""Platform backend HTTP API (SPEC 17/18.6): frontend only talks to this API.
PoC: no auth (production: OAuth/OIDC + RBAC, rate limit, audit log).
Hosted broker real config, passphrase, topic1 and passwords are never
returned; listings expose only spec/region/price/capability/state."""
import json, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from .common import log
from .marketplace import Marketplace, MarketplaceError, public_external_config


def start_api(platform, port=18082):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def _json(self, obj, status=200):
            body = json.dumps(obj, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self):
            self._json({"ok": True})

        def do_GET(self):
            p = platform
            parsed = urlparse(self.path)
            path, qs = parsed.path, parse_qs(parsed.query)
            with p.lock:
                p.refresh_seller_online()
                if path == "/api/health":
                    return self._json({"ok": True, "service": "relay-platform-backend"})
                if path == "/api/orders":
                    return self._json({"orders": [
                        {k: o.get(k) for k in ("match_id", "client_id", "server_id",
                                                "state", "freeze", "end_reason",
                                                "history", "settlement",
                                                "shop_order_id", "seat_id",
                                                "broker_source", "topic_prefix",
                                                "broker_real_released")}
                        for o in p.orders]})
                if path.startswith("/api/orders/"):
                    mid = path.split("/")[-1]
                    for o in p.orders:
                        if o["match_id"] == mid:
                            return self._json({k: o.get(k) for k in
                                               ("match_id", "client_id", "server_id",
                                                "state", "freeze", "end_reason",
                                                "history", "settlement", "session",
                                                "shop_order_id", "seat_id",
                                                "broker_source", "topic_prefix",
                                                "broker_real_released")})
                    return self._json({"error": "not_found"}, 404)
                if path == "/api/credits":
                    return self._json({"credits": p.credits,
                                       "platform_revenue": p.platform_revenue,
                                       "escrow_total": p.market.escrow_total})
                if path == "/api/sessions/current":
                    o = p.order
                    return self._json({"session": None if not o else {
                        "match_id": o["match_id"], "state": o["state"],
                        "client_id": o["client_id"], "server_id": o["server_id"],
                        "shop_order_id": o.get("shop_order_id"),
                        "broker_source": o.get("broker_source")}})
                if path == "/api/settlements":
                    return self._json({"settlements": p.settlements})
                if path == "/api/strikes":
                    return self._json({"strikes": p.strikes})
                if path == "/api/registrations":
                    return self._json({"registrations": list(p.registrations.values())})
                # ---- marketplace (SPEC 18) ----
                if path == "/api/marketplace":
                    snap = p.market.snapshot()
                    snap["external_broker"] = public_external_config(p.external_broker)
                    snap["external_broker_missing_env"] = p.external_missing
                    return self._json(snap)
                if path == "/api/marketplace/listings":
                    return self._json({"listings": [
                        Marketplace.public_listing(l)
                        for l in p.market.listings.values()]})
                if path == "/api/marketplace/orders":
                    return self._json({"shop_orders": [
                        Marketplace.public_order(o)
                        for o in p.market.shop_orders.values()]})
                if path.startswith("/api/marketplace/orders/"):
                    oid = path.split("/")[-1]
                    order = p.market.shop_orders.get(oid)
                    if order:
                        return self._json(Marketplace.public_order(order))
                    return self._json({"error": "not_found"}, 404)
                if path == "/api/marketplace/accounts":
                    return self._json({"accounts": list(p.market.accounts.values()),
                                       "balances": p.credits})
                if path == "/api/marketplace/backup-templates/export":
                    return self._json(p.export_backup_templates())
                if path == "/api/marketplace/tamper-reports":
                    return self._json(p.tamper_risk_snapshot())
                if path == "/api/marketplace/custom-backup":
                    return self._json({"custom_backups": [
                        Marketplace.public_custom_backup(r)
                        for r in p.market.custom_backups.values()]})
                if path == "/api/marketplace/seat-template":
                    seat_id = (qs.get("seat_id") or ["seat-demo-1"])[0]
                    seller_id = (qs.get("seller_id") or [None])[0]
                    return self._json(p.seat_package(seat_id, seller_id))
            return self._json({"error": "not_found"}, 404)

        def do_POST(self):
            p = platform
            path = urlparse(self.path).path
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            try:
                body = json.loads(raw.decode() or "{}")
            except Exception:
                return self._json({"error": "bad_json"}, 400)
            with p.lock:
                try:
                    if path == "/api/marketplace/accounts":
                        acct = p.market_create_account(
                            body["pseudonym"], body["role"],
                            body.get("initial_balance", 0))
                        return self._json(acct, 201)
                    if path == "/api/marketplace/listings":
                        listing = p.market_create_listing(
                            body["seller_id"], body["name"], body["price"],
                            body.get("capability"), body.get("seats", 1),
                            body.get("service", "api-processing"),
                            body.get("broker_spec"), body.get("region"),
                            body.get("available_window"),
                            broker_real_config=body.get("broker_real_config"),
                            passphrase=body.get("passphrase"))
                        if body.get("deposit_paid"):
                            listing = p.market_present_listing(
                                listing["listing_id"], deposit_paid=True)
                        return self._json(
                            Marketplace.public_listing(listing), 201)
                    if path.startswith("/api/marketplace/listings/") \
                            and path.endswith("/present"):
                        lid = path.split("/")[-2]
                        listing = p.market_present_listing(
                            lid, deposit_paid=bool(body.get("deposit_paid")))
                        return self._json(Marketplace.public_listing(listing))
                    if path == "/api/marketplace/orders":
                        order = p.market_place_order(
                            body["buyer_id"], body["listing_id"],
                            body.get("qty", 1),
                            idempotency_key=body.get("idempotency_key"))
                        # buyer bought the init entrance (sealed via MQTT);
                        # API response carries no entrance/broker secrets
                        return self._json(
                            Marketplace.public_order(order), 201)
                    if path.startswith("/api/marketplace/orders/") \
                            and path.endswith("/resend"):
                        oid = path.split("/")[-2]
                        return self._json(Marketplace.public_order(
                            p.market_resend(
                                oid, body.get("requested_by", "buyer"))))
                    if path == "/api/marketplace/custom-backup":
                        rec = p.market_propose_custom_backup(
                            body["proposer_id"], body["buyer_id"],
                            body["seller_id"], body.get("broker") or {})
                        return self._json(
                            Marketplace.public_custom_backup(rec), 201)
                    if path.startswith("/api/marketplace/custom-backup/") \
                            and path.endswith("/consent"):
                        cid = path.split("/")[-2]
                        rec = p.market_consent_custom_backup(
                            cid, body["account_id"])
                        return self._json(
                            Marketplace.public_custom_backup(rec))
                    if path.startswith("/api/marketplace/custom-backup/") \
                            and path.endswith("/enable"):
                        cid = path.split("/")[-2]
                        rec = p.market_enable_custom_backup(cid)
                        return self._json(
                            Marketplace.public_custom_backup(rec))
                    if path == "/api/marketplace/backup-templates/import":
                        return self._json(p.import_backup_templates(
                            body.get("template") or {},
                            body["proposer_id"], body["buyer_id"],
                            body["seller_id"]), 201)
                    if path == "/api/marketplace/tamper-report":
                        return self._json(p.record_tamper_report(body), 201)
                    if path.startswith("/api/marketplace/orders/") \
                            and path.endswith("/dispute"):
                        oid = path.split("/")[-2]
                        return self._json(Marketplace.public_order(
                            p.market_dispute(
                                oid, body.get("reason", "buyer_dispute"))))
                    if path.startswith("/api/marketplace/orders/") \
                            and path.endswith("/refund"):
                        oid = path.split("/")[-2]
                        return self._json(Marketplace.public_order(
                            p.market_refund(
                                oid, body.get("reason", "refund"),
                                destination=body.get(
                                    "destination", "account_balance"))))
                except MarketplaceError as e:
                    # neutral error code only, no counterparty/config detail
                    return self._json({"error": e.code}, 400)
                except KeyError as e:
                    return self._json({"error": f"missing field {e}"}, 400)
            return self._json({"error": "not_found"}, 404)

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    log("platform", f"backend HTTP API 127.0.0.1:{port}")
    return server
