"""Trading/marketplace platform MVP (SPEC 18.6): hosted listings, escrow,
sealed init entrance, topic1 sealed match message, ack gate, broker-real
hello, completion reports + init detach, metering/settlement, revocation."""
import json, os, secrets, sys, threading, time

from .common import (Identity, MqttConn, PhaseTimer, atomic_write_json,
                     init_entrance_payload, load_json, log, match_core,
                     match_msg_hash, message_dedupe_key, new_id, seal_obj,
                     passphrase_hash, sha256_hex, sign_obj,
                     verify_completion_report,
                     verify_heartbeat, verify_match_ack,
                     verify_passphrase_proof, verify_obj)
from .dynsec import DynsecAdmin
from .init_brokers import (export_backup_templates, tls_fingerprint_of,
                           validate_backup_template)
from .init_gateway import InitGateway
from .marketplace import (Marketplace, MarketplaceError, TamperRisk,
                          external_broker_config, public_external_config,
                          seat_template_package, validate_broker_config)

RUNTIME = os.path.join(os.path.dirname(__file__), "..", "runtime")


class Platform:
    def __init__(self, cfg):
        self.cfg = cfg
        self.identity = Identity("platform", cfg["platform"]["priv"])
        self.identities = {i["id"]: i for i in cfg["identities"]}
        self.credits = dict(cfg["credits"])          # id -> credits (client) / earnings (server)
        self.platform_revenue = 0
        self.registrations = {}                      # id -> registration payload
        self.order = None
        self.orders = []
        self.settlements = []
        self.strikes = []          # {identity, direction, failure, match_id, ts}
        self.receipts = {}                           # (txn_id, signer) -> receipt
        self.ready = set()
        self.lock = threading.Lock()
        self.ca = cfg.get("tls_ca")
        # SPEC 18.13: all init-broker MQTT contact lives in InitGateway;
        # backend uses its internal API/events only
        self.gateway = InitGateway(
            cfg, self.identity, ca_file=self.ca,
            on_message=self.on_init_msg,
            on_disconnect=self._on_init_disconnect,
            on_reconnect=self._on_init_reconnect)
        self.real_admin = DynsecAdmin(cfg["real_broker"]["host"], cfg["real_broker"]["port"],
                                      cfg["dynsec_admin"]["username"], cfg["dynsec_admin"]["password"],
                                      ca_file=self.ca, tag="real")
        self.tamper_risk = TamperRisk(
            flag_threshold=int(cfg.get("tamper_flag_threshold", 3)),
            suspend_threshold=int(cfg.get("tamper_suspend_threshold", 5)))
        # SPEC 18: anonymous marketplace + customer-owned broker assignment.
        self.market = Marketplace(self.credits, commission_ratio=0.10)
        self.market.ensure_account("client-1", "anon-buyer-1", "buyer")
        self.market.ensure_account("server-1", "anon-seller-1", "seller")
        self.session_end_from = set()
        self.external_broker, self.external_missing = external_broker_config()
        self.load_recovery()
        if self.external_broker:
            log("platform", "external customer broker configured: "
                            f"{self.external_broker['host']}:{self.external_broker['port']} "
                            f"seat={self.external_broker['seat_id']} (password from env, not logged)")

    # ---------- state / ledger persistence ----------
    def save_state(self):
        atomic_write_json(os.path.join(RUNTIME, "platform-state.json"), {
            "order": self._order_snapshot(self.order), "credits": self.credits,
            "platform_revenue": self.platform_revenue,
            "receipt_count": len(self.receipts),
            "orders": [{k: o.get(k) for k in ("match_id","client_id","server_id","state",
                                               "freeze","end_reason","settlement","real_creds")}
                       for o in self.orders],
            "settlements": self.settlements,
            "strikes": self.strikes,
            "registrations": list(self.registrations.keys()),
            "marketplace": self.market.snapshot(),
            "external_broker": public_external_config(self.external_broker),
        })
        self.save_recovery()

    def transition(self, state):
        self.order["state"] = state
        self.order["history"].append({"state": state, "ts": int(time.time() * 1000)})
        log("platform", f"order {self.order['match_id']} -> {state}")
        self.save_state()

    # ---------- persistence / backend restart recovery (SPEC 18.7) ----------
    def _order_snapshot(self, o):
        if not o:
            return None
        snap = json.loads(json.dumps(
            {k: v for k, v in o.items() if k != "match_ctx"}, default=str))
        ctx = o.get("match_ctx")
        if ctx:
            timer = ctx.get("timer")
            snap["match_ctx"] = {k: v for k, v in ctx.items()
                                 if k not in ("timer", "seen")}
            snap["match_ctx"]["seen"] = [list(x) for x in ctx.get("seen", [])]
            if timer:
                snap["match_ctx"]["timer"] = {
                    "timeout_s": timer.timeout_s,
                    "total_cap_s": timer.total_cap_s, "start": timer.start,
                    "deadline": timer.deadline,
                    "paused_total": timer.paused_total}
        return snap

    def save_recovery(self):
        if not self.market.listings and not self.market.shop_orders:
            return
        try:
            path = os.path.join(RUNTIME, "marketplace-recovery.json")
            atomic_write_json(path, {
                "market": self.market.export_state(),
                "order": self._order_snapshot(self.order),
                "orders": [self._order_snapshot(o) for o in self.orders],
                "settlements": self.settlements, "strikes": self.strikes,
                "receipts": list(self.receipts.values()),
                "platform_revenue": self.platform_revenue,
                "session_end_from": list(self.session_end_from),
            })
            os.chmod(path, 0o600)
        except Exception as e:
            log("platform", f"recovery persist failed: {e}")

    def load_recovery(self):
        path = os.path.join(RUNTIME, "marketplace-recovery.json")
        if not os.path.exists(path):
            return
        try:
            data = load_json(path)
            self.market.import_state(data["market"])
            self.credits = self.market.balances
            def restore(o):
                if not o:
                    return None
                ctx = o.get("match_ctx")
                if ctx:
                    t = ctx.pop("timer", None)
                    ctx["seen"] = {tuple(x) for x in ctx.get("seen", [])}
                    timer = PhaseTimer(t["timeout_s"], t["total_cap_s"],
                                       now=t["start"]) if t else PhaseTimer(20)
                    if t:
                        timer.deadline = t["deadline"]
                        timer.paused_total = t.get("paused_total", 0)
                    ctx["timer"] = timer
                return o
            self.orders = [restore(o) for o in data.get("orders", [])]
            self.order = restore(data.get("order"))
            self.settlements = data.get("settlements", [])
            self.strikes = data.get("strikes", [])
            self.receipts = {(r["txn_id"], r["signer"]): r
                             for r in data.get("receipts", [])}
            self.platform_revenue = data.get("platform_revenue", 0)
            self.session_end_from = set(data.get("session_end_from", []))
            if self.order:
                log("platform", f"recovered marketplace state after restart: "
                                f"order={self.order['match_id']} "
                                f"state={self.order['state']}")
        except Exception as e:
            log("platform", f"recovery load failed (starting fresh): {e}")

    # ---------- seller online / hosted config validity (SPEC 18.7) ----------
    def seller_online_now(self, listing):
        ttl = self.cfg.get("seller_heartbeat_ttl_s", 6)
        ts = listing.get("last_heartbeat_ts")
        online = bool(ts and (time.time() * 1000 - ts) <= ttl * 1000
                      and listing["seller_id"] in self.registrations)
        listing["seller_online"] = online
        return online

    def refresh_seller_online(self):
        for listing in self.market.listings.values():
            self.seller_online_now(listing)

    def validate_hosted_config(self, listing):
        """Trial-connect hosted broker real config at listing/present time.
        Simulated-local PoC config is shape-validated; external customer
        config is actually connected (TLS + pub/sub) before presenting."""
        cfg = listing.get("_broker_real_config") or {}
        valid, code = validate_broker_config(
            cfg, self.cfg["real_broker"]["host"],
            self.cfg["real_broker"]["port"])
        if valid and cfg.get("host") and cfg.get("username") and \
                (cfg["host"], int(cfg.get("port", 0))) != \
                (self.cfg["real_broker"]["host"], self.cfg["real_broker"]["port"]):
            try:
                probe = MqttConn(f"config-probe-{listing['seat_id']}",
                                 cfg["host"], int(cfg["port"]),
                                 cfg["username"], cfg["password"],
                                 tls=cfg.get("tls", True))
                probe.connect(timeout=5)
                probe.subscribe(f"relay/{listing['seat_id']}/ping")
                probe.publish(f"relay/{listing['seat_id']}/ping",
                              {"type": "config-probe"})
                probe.disconnect()
            except Exception as e:
                log("platform", f"hosted config trial-connect failed: {e}")
                valid, code = False, "config_invalid"
        listing["config_valid"] = valid
        return valid, code

    # ---------- init broker via InitGateway (SPEC 18.13) ----------
    def provision_init_accounts(self):
        self.gateway.provision_accounts()

    def publish_init(self, topic, obj, retain=False):
        self.gateway.publish_init(topic, obj, retain=retain)

    def _cover_targets(self):
        """Topic1 cover targets (18.16): active order parties, else
        listed sellers on standby. Enc pubs from registrations."""
        targets = []
        o = self.order
        if o and o.get("shop_order_id") and (o.get("match_ctx") or {}).get("topic1"):
            topic = o["match_ctx"]["topic1"]
            for iid in (o["client_id"], o["server_id"]):
                enc = (self.registrations.get(iid) or {}).get("enc_pub")
                if enc:
                    targets.append((topic, iid, enc))
            return targets
        for listing in self.market.listings.values():
            if listing.get("_topic1"):
                iid = listing["seller_id"]
                enc = (self.registrations.get(iid) or {}).get("enc_pub")
                if enc:
                    targets.append((listing["_topic1"], iid, enc))
        return targets

    def connect_signaling(self):
        self.gateway.cover_targets_fn = self._cover_targets
        self.gateway.connect()
        atomic_write_json(os.path.join(RUNTIME, "platform-ready.json"), {"ready": True})
        if self.order and self.order.get("shop_order_id") and \
                self.order["state"] in ("PAID_ESCROW", "MATCH_SENT", "ACKED",
                                        "HANDSHAKING", "COMPLETED_REPORTED"):
            # retained ack/report replay + resumed timeout watch (18.7)
            threading.Thread(target=self.match_timeout_watch,
                             args=(self.order["match_id"],), daemon=True).start()
            if self.order["state"] == "COMPLETED_REPORTED":
                threading.Thread(target=self.confirm_match_completed,
                                 args=(self.order["match_id"],),
                                 daemon=True).start()

    def _on_init_disconnect(self):
        with self.lock:
            ctx = (self.order or {}).get("match_ctx") or {}
            if ctx.get("timer"):
                ctx["timer"].pause()
                log("platform", "init broker disconnected: match timer paused")

    def _on_init_reconnect(self):
        with self.lock:
            ctx = (self.order or {}).get("match_ctx") or {}
            if ctx.get("timer"):
                ctx["timer"].resume()
                log("platform", "init broker reconnected: match timer resumed, "
                                "continuing from order state")

    # ---------- matching ----------
    def on_init_msg(self, topic, payload, props):
        parts = topic.split("/")
        try:
            if parts[1] == "topic1":
                self.handle_topic1(topic, payload)
                return
            if parts[2] == "register":
                self.handle_register(parts[3], payload)
            elif parts[2] == "receipt":
                self.handle_receipt(parts[3], payload)
            elif parts[2] == "control":
                self.handle_control(parts[3], parts[4], payload)
        except Exception as e:
            log("platform", f"ERROR handling {topic}: {e}")

    def handle_register(self, iid, payload):
        ident = self.identities.get(iid)
        if not ident or payload.get("id") != iid:
            log("platform", f"register rejected unknown {iid}")
            return
        pub = Identity.from_pub(iid, ident["pub"])
        if not verify_obj(pub, payload):
            log("platform", f"register rejected bad sig {iid}")
            return
        with self.lock:
            self.registrations[iid] = payload
            log("platform", f"registered {iid} role={payload.get('role')} "
                            f"service={payload.get('service')} tier={payload.get('tier')}")
            self.save_state()
            for listing in self.market.listings.values():
                if listing["seller_id"] == iid and listing["seats_available"] > 0:
                    self.send_standby_locked(listing)
            self.try_match_locked()

    def try_match_locked(self):
        if self.order and self.order["state"] not in (
                "CLOSED", "CANCELLED", "REFUNDED", "DISPUTED"):
            return
        clients = [r for r in self.registrations.values() if r["role"] == "client"]
        servers = [r for r in self.registrations.values() if r["role"] == "server"]
        for c in clients:
            for s in servers:
                if c["service"] != s["service"]:
                    continue
                if s.get("max_payload_bytes", 0) < c.get("need_payload_bytes", 0):
                    continue
                if s.get("max_concurrent_txns", 0) < c.get("need_concurrent_txns", 0):
                    continue
                shop_order = None
                if self.cfg.get("require_shop_order"):
                    shop_order = self.market.pending_paid_order(c["id"], s["id"])
                    if not shop_order:
                        continue
                self.create_order_locked(c, s, shop_order=shop_order)
                return

    def create_order_locked(self, client_reg, server_reg, shop_order=None):
        pricing = self.cfg["pricing"]
        session = dict(self.cfg["session"])
        freeze = pricing["match_fee"] + session["max_txns"] * pricing["per_txn"] + pricing["freeze_buffer"]
        client_id, server_id = client_reg["id"], server_reg["id"]
        if self.credits.get(client_id, 0) < freeze:
            log("platform", f"match rejected: {client_id} credits {self.credits.get(client_id)} < freeze {freeze}")
            return
        match_id = new_id("m-")
        self.credits[client_id] -= freeze
        self.order = {
            "match_id": match_id, "client_id": client_id, "server_id": server_id,
            "service": client_reg["service"], "state": "CREATED", "history": [],
            "freeze": freeze, "session": session, "pricing": pricing,
            "shop_order_id": shop_order["shop_order_id"] if shop_order else None,
            "seat_id": (shop_order["seat_id"] if shop_order else
                        (self.external_broker or {}).get("seat_id")),
            "created_ts": int(time.time() * 1000),
        }
        self.orders.append(self.order)
        self.ready = set()
        self.session_end_from = set()
        log("platform", f"matched {client_id} <-> {server_id} freeze={freeze} "
                        f"credits_left={self.credits[client_id]}")
        if shop_order:
            # SPEC 18.6: escrow paid; buyer receives sealed init entrance
            # only. Broker real config stays hosted until topic1 match msg.
            self.transition("PAID_ESCROW")
            self.start_match_locked(shop_order)
            return
        self.transition("CREATED")
        self.transition("MATCHED")
        self.provision_real_locked()
        self.send_handshakes_locked()
        threading.Thread(target=self.verify_timeout_watch, daemon=True).start()


    # ---------- SPEC 18.6: entrance -> topic1 match -> ack -> report ----------
    def _sealed_to(self, iid, payload, context):
        enc_pub = self.registrations[iid].get("enc_pub")
        return seal_obj(self.identity, enc_pub, iid, payload, context)

    def send_standby_locked(self, listing):
        """Seller agent stands by on topic1 from listing time (sealed)."""
        seller_id = listing["seller_id"]
        if not self.gateway.conns or seller_id not in self.registrations:
            return
        passphrase = listing.get("_pending_passphrase")
        if not passphrase:
            _topic, passphrase = self.market.new_attempt_entrance(
                listing["listing_id"])
        entrance = init_entrance_payload(
            self.cfg["init_broker"]["host"], self.cfg["init_broker"]["port"],
            listing["_topic1"], passphrase, "server",
            listing_id=listing["listing_id"])
        listing["_pending_passphrase"] = None   # backend keeps hash only
        sealed = self._sealed_to(seller_id, entrance,
                                 {"listing_id": listing["listing_id"],
                                  "kind": "standby"})
        self.publish_init(f"relay/init/private/{seller_id}/init-entrance", sealed)
        log("platform", f"seller {seller_id} standby entrance sent (sealed) "
                        f"listing={listing['listing_id']}")

    def start_match_locked(self, shop_order):
        o = self.order
        listing = self.market.listings[shop_order["listing_id"]]
        # SPEC 18.9: fresh dynamic topic+passphrase per attempt
        topic1, passphrase = self.market.new_attempt_entrance(
            listing["listing_id"])
        shop_order["topic1_hash"] = sha256_hex(topic1.encode())
        timeout_s = self.cfg.get("match_timeout_s",
                                 self.cfg.get("rendezvous_timeout_s", 20))
        expires_at = int(time.time() * 1000) + int(timeout_s) * 1000
        o["match_ctx"] = {
            "topic1": topic1, "passphrase_hash": passphrase_hash(passphrase),
            "expires_at": expires_at, "ready": {}, "acks": {}, "reports": {},
            "match_msg_hash": None, "invalidated": False, "seen": set(),
            "timer": PhaseTimer(timeout_s,
                                self.cfg.get("match_total_timeout_s",
                                             timeout_s * 4)),
            "timeout_s": timeout_s}
        o["broker_real_released"] = False
        for role, iid, peer_id in (("client", o["client_id"], o["server_id"]),
                                   ("server", o["server_id"], o["client_id"])):
            entrance = init_entrance_payload(
                self.cfg["init_broker"]["host"], self.cfg["init_broker"]["port"],
                topic1, passphrase, role,
                shop_order_id=shop_order["shop_order_id"],
                match_id=o["match_id"], peer_id=peer_id,
                peer_pub=self.identities[peer_id]["pub"],
                listing_id=listing["listing_id"], expires_at=expires_at)
            sealed = self._sealed_to(iid, entrance,
                                     {"shop_order_id": shop_order["shop_order_id"],
                                      "match_id": o["match_id"],
                                      "kind": "init-entrance"})
            self.publish_init(f"relay/init/private/{iid}/init-entrance", sealed)
        self.market.mark_init_entrance_delivered(
            shop_order["shop_order_id"], o["match_id"])
        log("platform", "sealed init entrance delivered to both parties "
                        "(init broker+topic1+passphrase; broker real NOT released)")
        self.save_state()
        threading.Thread(target=self.match_timeout_watch,
                         args=(o["match_id"],), daemon=True).start()

    def match_timeout_watch(self, match_id):
        while True:
            time.sleep(0.25)
            with self.lock:
                o = self.order
                if not o or o["match_id"] != match_id or not o.get("shop_order_id"):
                    return
                if o["state"] in ("SESSION_ACTIVE", "SETTLING", "CLOSED",
                                  "REFUNDED", "CANCELLED"):
                    return
                ctx = o.get("match_ctx") or {}
                if ctx.get("timer") and ctx["timer"].expired():
                    phase = o["state"]
                    log("platform", f"match timeout in phase {phase}")
                    ctx = o.get("match_ctx") or {}
                    done = {"PAID_ESCROW": ctx.get("ready", {}),
                            "MATCH_SENT": ctx.get("acks", {}),
                            "HANDSHAKING": ctx.get("reports", {})}.get(phase, {})
                    missing = [i for i in (o["client_id"], o["server_id"])
                               if i not in done]
                    responsible = missing[0] if len(missing) == 1 else None
                    if phase == "PAID_ESCROW" and o["server_id"] in missing:
                        self.fail_match_locked("seller_offline",
                                               responsible=o["server_id"])
                    else:
                        self.fail_match_locked(
                            f"match_timeout_{phase.lower()}",
                            responsible=responsible)
                    return

    def _extend_deadline_locked(self):
        ctx = self.order["match_ctx"]
        ctx["timer"].reset_phase()
        ctx["expires_at"] = int(time.time() * 1000) + int(ctx["timeout_s"]) * 1000

    def handle_topic1(self, topic, payload):
        with self.lock:
            if payload.get("type") == "backup-challenge":
                # SPEC 18.11 connectivity probe: signed response proves the
                # marketplace really listens on this backup broker
                iid = payload.get("account_id")
                ident = self.identities.get(iid)
                if ident and verify_obj(
                        Identity.from_pub(iid, ident["pub"]), payload):
                    log("platform", f"backup challenge from {iid} on "
                                    f"{topic}: signed response")
                    self.publish_init(topic, sign_obj(self.identity, {
                        "type": "backup-challenge-response",
                        "account_id": iid, "nonce": payload.get("nonce"),
                        "ts": int(time.time() * 1000)}))
                return
            if payload.get("type") == "seller-heartbeat":
                for listing in self.market.listings.values():
                    if listing["_topic1"] == topic and \
                            payload.get("listing_id") == listing["listing_id"]:
                        pub = Identity.from_pub(
                            listing["seller_id"],
                            self.identities[listing["seller_id"]]["pub"])
                        if verify_heartbeat(pub, payload,
                                            listing["listing_id"],
                                            listing["_passphrase_hash"],
                                            is_hash=True):
                            listing["last_heartbeat_ts"] = int(time.time() * 1000)
                            listing["seller_online"] = True
                        return
                return
            o = self.order
            if not o or not o.get("shop_order_id"):
                return
            ctx = o.get("match_ctx") or {}
            if topic != ctx.get("topic1") or ctx.get("invalidated"):
                return
            shop_order_id = o["shop_order_id"]
            if self.market.shop_orders[shop_order_id]["state"] in (
                    "REFUNDED", "DISPUTED", "CLOSED", "EXPIRED"):
                return
            peer_id = payload.get("peer_id")
            parties = {o["client_id"]: "client", o["server_id"]: "server"}
            if peer_id not in parties:
                return
            pub = Identity.from_pub(peer_id, self.identities[peer_id]["pub"])
            ptype = payload.get("type")
            dedupe_key = message_dedupe_key(payload)
            if dedupe_key in ctx.setdefault("seen", set()):
                log("platform", f"duplicate {ptype} from {peer_id} deduped "
                                "(idempotent resend)")
                return
            ctx["seen"].add(dedupe_key)
            if ptype == "init-ready" and o["state"] == "PAID_ESCROW":
                if not (payload.get("shop_order_id") == shop_order_id
                        and payload.get("match_id") == o["match_id"]
                        and verify_obj(pub, payload)
                        and verify_passphrase_proof(
                            ctx["passphrase_hash"], payload, "init-ready",
                            is_hash=True)):
                    log("platform", f"init-ready INVALID (passphrase proof/sig) "
                                    f"from {peer_id}")
                    self.fail_match_locked("passphrase_proof_invalid", responsible=peer_id)
                    return
                ctx["ready"][peer_id] = payload
                log("platform", f"init-ready {peer_id} ({len(ctx['ready'])}/2)")
                if len(ctx["ready"]) == 2:
                    # Both hold the entrance: now send topic1 match message
                    # (sealed broker real data) -> MATCH_SENT.
                    self.provision_real_locked(transition=False)
                    self.send_handshakes_locked()
                    self.transition("MATCH_SENT")
                    self.market.mark_match_sent(shop_order_id)
                    self._extend_deadline_locked()
            elif ptype == "match-ack" and o["state"] == "MATCH_SENT":
                if not verify_match_ack(pub, payload, shop_order_id,
                                        o["match_id"], ctx["match_msg_hash"],
                                        ctx["passphrase_hash"], is_hash=True):
                    log("platform", f"match-ack INVALID from {peer_id}")
                    self.fail_match_locked("match_ack_invalid", responsible=peer_id)
                    return
                ctx["acks"][peer_id] = payload
                log("platform", f"match-ack {peer_id} ({len(ctx['acks'])}/2)")
                if len(ctx["acks"]) == 2:
                    self.transition("ACKED")
                    self.market.mark_acked(shop_order_id)
                    proceed = sign_obj(self.identity, {
                        "type": "proceed-handshake", "match_id": o["match_id"],
                        "shop_order_id": shop_order_id,
                        "match_msg_hash": ctx["match_msg_hash"]})
                    self.publish_init(ctx["topic1"], proceed)
                    self.transition("HANDSHAKING")
                    self.market.mark_handshaking(shop_order_id)
                    self._extend_deadline_locked()
                    log("platform", "both acked same match message; "
                                    "proceed to broker real hello")
            elif ptype == "completion-report" and o["state"] == "HANDSHAKING":
                if not verify_completion_report(
                        pub, payload, shop_order_id, o["match_id"],
                        ctx["passphrase_hash"], is_hash=True):
                    log("platform", f"completion report INVALID from {peer_id}")
                    self.fail_match_locked("completion_report_invalid", responsible=peer_id)
                    return
                ctx["reports"][peer_id] = payload
                both = self.market.record_completion_report(shop_order_id, peer_id)
                log("platform", f"completion report {peer_id} "
                                f"({len(ctx['reports'])}/2)")
                if both:
                    hashes = {r["transcript_hash"] for r in ctx["reports"].values()}
                    if len(hashes) != 1:
                        self.dispute_match_locked("transcript_hash_mismatch")
                        return
                    self.transition("COMPLETED_REPORTED")
                    # peers detach init right after reporting; confirm after
                    # a short grace so MATCH_COMPLETED means detached.
                    threading.Thread(target=self.confirm_match_completed,
                                     args=(o["match_id"],), daemon=True).start()
            else:
                return
            self.save_state()

    def confirm_match_completed(self, match_id):
        time.sleep(0.5)
        with self.lock:
            o = self.order
            if not o or o["match_id"] != match_id or o["state"] != "COMPLETED_REPORTED":
                return
            o["active_ts"] = int(time.time() * 1000)
            listing = self.market.listings[
                self.market.shop_orders[o["shop_order_id"]]["listing_id"]]
            self.market.rotate_entrance(listing["listing_id"])
            listing["seller_online"] = False
            log("platform", "passphrase/topic1 consumed and invalidated "
                            "(one-time per transaction)")
            self.transition("MATCH_COMPLETED")
            self.notify_match_result_locked("completed")
            self.market.mark_match_completed(o["shop_order_id"])
            self.transition("SESSION_ACTIVE")
            log("platform", "both completion reports received, parties detached "
                            "from init: MATCH_COMPLETED -> SESSION_ACTIVE")
            self.save_state()

    NEUTRAL_CODES = {
        "seller_offline": "seller_offline",
        "passphrase_proof_invalid": "match_verification_failed",
        "match_ack_invalid": "match_verification_failed",
        "completion_report_invalid": "match_verification_failed",
        "match_timeout_paid_escrow": "match_timeout",
        "match_timeout_match_sent": "match_timeout",
        "match_timeout_acked": "handshake_failed",
        "match_timeout_handshaking": "handshake_failed",
        "config_invalid": "config_invalid",
        "resend_limit_exceeded": "match_timeout",
    }

    def dispute_match_locked(self, reason):
        """Transcript mismatch: escrow frozen in DISPUTED, no payout,
        credentials revoked, entrance invalidated (SPEC 18.7)."""
        o = self.order
        ctx = o.get("match_ctx") or {}
        ctx["invalidated"] = True
        o["end_reason"] = reason
        o["failure_code"] = "disputed"
        shop_order_id = o.get("shop_order_id")
        self.notify_match_result_locked("failed", "disputed")
        time.sleep(0.3)
        self._revoke_real_creds_locked()
        self.transition("DISPUTED")
        if shop_order_id:
            shop = self.market.shop_orders[shop_order_id]
            shop["failure_code"] = "disputed"
            shop["compensation"] = ["escrow_frozen", "entrance_invalidated",
                                    "credentials_revoked", "parties_notified"]
            self.market.dispute(shop_order_id, reason="disputed")
            listing = self.market.listings[shop["listing_id"]]
            self.market.rotate_entrance(listing["listing_id"])
        self.registrations.pop(o["client_id"], None)
        self.registrations.pop(o["server_id"], None)
        for iid in (o["client_id"], o["server_id"]):
            try:
                self.publish_init(f"relay/init/private/{iid}/match-failed",
                                  sign_obj(self.identity, {
                                      "shop_order_id": shop_order_id,
                                      "match_id": o["match_id"],
                                      "reason": "disputed"}), retain=True)
            except Exception:
                pass
        log("platform", f"match disputed ({reason}): escrow frozen")
        self.save_state()

    def _revoke_real_creds_locked(self):
        o = self.order
        if o.get("real_creds") and not self.external_broker and \
                o.get("broker_source") in (None, "customer_broker_simulated_local"):
            self.real_admin.connect()   # after backend restart recovery
            # delete clients before roles (dynsec broker stability)
            usernames = [o["real_creds"][r]["username"]
                         for r in ("client", "server")]
            if o.get("platform_presence"):
                usernames.append(o["platform_presence"]["username"])
            for username in usernames:
                try:
                    self.real_admin.disable_client(username)
                    self.real_admin.delete_client(username)
                except Exception as e:
                    log("platform", f"revoke {username} error: {e}")
            for role in ("client", "server", "platform"):
                try:
                    self.real_admin.delete_role(f"role-{o['match_id']}-{role}")
                except Exception:
                    pass
            log("platform", "per-transaction broker real credentials revoked")
            return True
        if o.get("real_creds"):
            log("platform", "external/hosted broker: seat credential "
                            "disable requested")
            return True
        return False

    def notify_match_result_locked(self, result, neutral_reason=None):
        """SDK-internal match outcome via broker real presence + retained
        init notice. Integrators only see success or timeout-void."""
        o = self.order
        payload = sign_obj(self.identity, {
            "type": "match-result", "result": result,
            "match_id": o["match_id"], "shop_order_id": o.get("shop_order_id"),
            "reason": neutral_reason})
        pp = o.get("platform_presence")
        if pp and o.get("topic_prefix"):
            try:
                conn = MqttConn(pp["username"], o["broker_host"],
                                o["broker_port"], pp["username"],
                                pp["password"], ca_file=self.ca)
                conn.connect(timeout=5)
                for iid in (o["client_id"], o["server_id"]):
                    info = conn.publish(f"{o['topic_prefix']}/{iid}/presence",
                                        payload)
                    info.wait_for_publish(timeout=5)
                conn.disconnect()
                log("platform", f"match-result {result} sent via broker real "
                                "presence (SDK internal)")
            except Exception as e:
                log("platform", f"match-result presence notify failed: {e}")

    def fail_match_locked(self, reason, responsible=None):
        """Ack/hello/report timeout or bad passphrase proof: match fails,
        escrow + freeze refunded, topic1/passphrase invalidated and rotated,
        broker real credentials revoked, nothing reused."""
        o = self.order
        if o["state"] in ("CLOSED", "CANCELLED", "REFUNDED", "SETTLING"):
            return
        ctx = o.get("match_ctx") or {}
        ctx["invalidated"] = True
        o["end_reason"] = reason
        shop_order_id = o.get("shop_order_id")
        listing = self.market.listings.get(
            self.market.shop_orders[shop_order_id]["listing_id"]) \
            if shop_order_id else None
        neutral = self.NEUTRAL_CODES.get(reason, "match_failed")
        self.notify_match_result_locked("failed", neutral)
        time.sleep(0.3)   # let SDK peers receive before creds are revoked
        revoked = self._revoke_real_creds_locked()
        o["failure_code"] = neutral
        compensation = ["escrow_refunded", "seat_released",
                        "entrance_invalidated"]
        if revoked:
            compensation.append("credentials_revoked")
        compensation.append("parties_notified")
        if responsible:
            self.market.deduct_reputation(responsible, 10, neutral)
            compensation.append("reputation_deducted")
        o["compensation"] = compensation
        self.transition("REFUNDED")
        self.credits[o["client_id"]] += o["freeze"]
        if shop_order_id:
            shop = self.market.shop_orders[shop_order_id]
            shop["failure_code"] = neutral
            shop["compensation"] = compensation
            if shop["state"] not in ("REFUNDED", "CLOSED", "EXPIRED"):
                self.market.refund(shop_order_id, reason=neutral)
        if listing:
            self.market.rotate_entrance(listing["listing_id"])
        self.registrations.pop(o["client_id"], None)
        self.registrations.pop(o["server_id"], None)
        for iid in (o["client_id"], o["server_id"]):
            try:
                self.publish_init(f"relay/init/private/{iid}/match-failed",
                                  sign_obj(self.identity, {
                                      "shop_order_id": shop_order_id,
                                      "match_id": o["match_id"],
                                      "reason": neutral}), retain=True)
            except Exception:
                pass
        if listing:
            # seller standby on the fresh topic1 for remaining seats; the
            # seller re-registers first, standby is re-sent on registration.
            pass
        log("platform", f"match failed ({reason}): escrow+freeze refunded, "
                        "topic1/passphrase invalidated+rotated, creds revoked")
        self.save_state()

    # ---------- broker real provisioning ----------
    def real_topics(self, match_id, client_id, server_id, prefix=None):
        p = prefix or f"relay/v1/{match_id}"
        client_pub = [f"{p}/hello/client", f"{p}/{server_id}/prepare/req",
                      f"{p}/{server_id}/process-response/req", f"{p}/{client_id}/presence"]
        client_sub = [f"{p}/hello/server", f"{p}/{client_id}/prepare/resp",
                      f"{p}/{client_id}/process-response/resp", f"{p}/{server_id}/presence"]
        server_pub = [f"{p}/hello/server", f"{p}/{client_id}/prepare/resp",
                      f"{p}/{client_id}/process-response/resp", f"{p}/{server_id}/presence"]
        server_sub = [f"{p}/hello/client", f"{p}/{server_id}/prepare/req",
                      f"{p}/{server_id}/process-response/req", f"{p}/{client_id}/presence"]
        return (client_pub, client_sub), (server_pub, server_sub)

    def provision_real_locked(self, transition=True):
        o = self.order
        o["credential_issued_at"] = int(time.time() * 1000)
        o["credential_expires_at"] = o["credential_issued_at"] + \
            o["session"]["max_duration_ms"]
        o["credential_scope"] = "per-transaction"
        match_id, client_id, server_id = o["match_id"], o["client_id"], o["server_id"]
        if self.external_broker:
            # Customer-owned broker assigned as broker real (SPEC 18.3):
            # seat credentials come from env; ACL is the seat template's
            # topic prefix. Platform does not run a fleet or dynsec here.
            ext = self.external_broker
            o["broker_source"] = "customer_broker_external"
            o["topic_prefix"] = f"relay/{ext['seat_id']}/{match_id}"
            o["broker_host"], o["broker_port"] = ext["host"], ext["port"]
            o["real_creds"] = {
                "client": {"username": ext["client_username"] or ext["username"],
                           "password": ext["client_password"] or ext["password"]},
                "server": {"username": ext["server_username"] or ext["username"],
                           "password": ext["server_password"] or ext["password"]},
            }
            if transition:
                self.transition("PROVISIONED")
            log("platform", f"assigned customer broker {ext['host']}:{ext['port']} "
                            f"as broker real, prefix={o['topic_prefix']}")
            return
        hosted = {}
        if o.get("shop_order_id"):
            listing = self.market.listings[
                self.market.shop_orders[o["shop_order_id"]]["listing_id"]]
            hosted = listing.get("_broker_real_config") or {}
        if hosted.get("host") and hosted.get("username") and \
                (hosted["host"], int(hosted.get("port", 0))) != \
                (self.cfg["real_broker"]["host"], self.cfg["real_broker"]["port"]):
            # Seller-hosted broker real configuration (customer-owned):
            # assign it as-is; platform holds it privately, never publishes.
            o["broker_source"] = hosted.get("source", "customer_broker_hosted")
            o["broker_host"] = hosted["host"]
            o["broker_port"] = int(hosted["port"])
            o["topic_prefix"] = f"relay/{o.get('seat_id')}/{match_id}"
            o["real_creds"] = {
                "client": {"username": hosted.get("client_username") or hosted["username"],
                           "password": hosted.get("client_password") or hosted["password"]},
                "server": {"username": hosted.get("server_username") or hosted["username"],
                           "password": hosted.get("server_password") or hosted["password"]},
            }
            if transition:
                self.transition("PROVISIONED")
            log("platform", "assigned hosted broker real configuration "
                            "(customer-owned, not published)")
            return
        o["broker_source"] = "customer_broker_simulated_local"
        o["broker_host"] = self.cfg["real_broker"]["host"]
        o["broker_port"] = self.cfg["real_broker"]["port"]
        o["topic_prefix"] = f"relay/v1/{match_id}"
        (c_pub, c_sub), (s_pub, s_sub) = self.real_topics(match_id, client_id, server_id)
        self.real_admin.connect()
        self.real_admin.set_default_deny()
        self.real_admin.create_role(f"role-{match_id}-client", c_pub, c_sub)
        self.real_admin.create_role(f"role-{match_id}-server", s_pub, s_sub)
        o["real_creds"] = {}
        for role, iid in (("client", client_id), ("server", server_id)):
            username = f"{match_id}-{role}"
            password = secrets.token_urlsafe(24)
            self.real_admin.create_client(username, password, f"{match_id}-{role}",
                                          f"role-{match_id}-{role}")
            o["real_creds"][role] = {"username": username, "password": password}
        # platform presence account: SDK match-result notice on broker real
        # (peers are detached from init after completion report, SPEC 18.8)
        p_user = f"platform-{match_id}"
        p_pass = secrets.token_urlsafe(24)
        self.real_admin.create_role(
            f"role-{match_id}-platform",
            publish_topics=[f"{o['topic_prefix']}/{client_id}/presence",
                            f"{o['topic_prefix']}/{server_id}/presence"],
            subscribe_topics=[])
        self.real_admin.create_client(p_user, p_pass, p_user,
                                      f"role-{match_id}-platform")
        o["platform_presence"] = {"username": p_user, "password": p_pass}
        if transition:
            self.transition("PROVISIONED")
        log("platform", "broker real accounts provisioned (dynsec, default deny)")

    def send_handshakes_locked(self):
        o = self.order
        expires_at = int(time.time() * 1000) + o["session"]["max_duration_ms"]
        o["expires_at"] = expires_at
        match_nonce = secrets.token_hex(16)  # same for both: hello transcript binding
        broker_host = o.get("broker_host") or \
            (self.external_broker or self.cfg["real_broker"])["host"]
        broker_port = o.get("broker_port") or \
            (self.external_broker or self.cfg["real_broker"])["port"]
        topic_prefix = o.get("topic_prefix") or f"relay/v1/{o['match_id']}"
        if o.get("shop_order_id"):
            core = match_core(o["shop_order_id"], o["match_id"], broker_host,
                              broker_port, topic_prefix, o["session"],
                              expires_at, seat_id=o.get("seat_id"),
                              source=o.get("broker_source"))
            o["match_ctx"]["match_msg_hash"] = match_msg_hash(core)
        for role, iid, peer_id in (("client", o["client_id"], o["server_id"]),
                                   ("server", o["server_id"], o["client_id"])):
            peer = self.identities[peer_id]
            hs = {
                "match_id": o["match_id"], "role": role, "peer_id": peer_id,
                "peer_pub": peer["pub"],
                "peer_fingerprint": Identity.from_pub(peer_id, peer["pub"]).fingerprint,
                "broker_real": {
                    "host": broker_host, "port": broker_port,
                    "username": o["real_creds"][role]["username"],
                    "password": o["real_creds"][role]["password"],
                    "topic_prefix": topic_prefix,
                    "source": o.get("broker_source"),
                    "seat_id": o.get("seat_id"),
                    "tls": self.external_broker["tls"] if self.external_broker else True,
                    "tls_ca": None if self.external_broker else self.ca,
                },
                "nonce": match_nonce,
                "credential_expires_at": o.get("credential_expires_at"),
                "session": o["session"], "expires_at": expires_at,
            }
            if o.get("shop_order_id"):
                hs["shop_order_id"] = o["shop_order_id"]
                hs["match_msg_hash"] = o["match_ctx"]["match_msg_hash"]
            hs = sign_obj(self.identity, hs)
            if o.get("shop_order_id"):
                # SPEC 18.6 step 4: match message on topic1, sealed to each
                # party + platform signature; eavesdroppers see ciphertext,
                # passphrase and broker real never appear in plaintext.
                sealed = self._sealed_to(iid, hs,
                                         {"shop_order_id": o["shop_order_id"],
                                          "match_id": o["match_id"],
                                          "kind": "match-message"})
                self.gateway.dispatch_match(o["match_ctx"]["topic1"], sealed)
                o["broker_real_released"] = True
                log("platform", f"sealed match message sent to {iid} via topic1")
            else:
                self.publish_init(f"relay/init/private/{iid}/handshake", hs)
                log("platform", f"handshake sent to {iid} ({role}) via private topic")
        if not o.get("shop_order_id"):
            self.transition("HANDSHAKE_SENT")
            self.transition("VERIFYING")

    def verify_timeout_watch(self):
        time.sleep(self.cfg.get("verify_timeout_s", 30))
        with self.lock:
            if self.order and self.order["state"] == "VERIFYING":
                log("platform", "verify timeout, cancelling order, refunding freeze")
                self.order["cancel_reason"] = "verify_timeout"
                self.settle_locked(refund_all=True)

    # ---------- control / receipts ----------
    def handle_control(self, iid, action, payload):
        with self.lock:
            if action == "tamper-report":
                try:
                    self.record_tamper_report(payload)
                except Exception as e:
                    log("platform", f"tamper report rejected: {e}")
                return
            if not self.order:
                return
            if action == "ready" and payload.get("match_id") == self.order["match_id"]:
                self.ready.add(iid)
                log("platform", f"ready from {iid} ({len(self.ready)}/2)")
                if len(self.ready) == 2 and self.order["state"] == "VERIFYING":
                    self.order["active_ts"] = int(time.time() * 1000)
                    self.transition("ACTIVE")
            elif action == "crypto-failure" and self.order["state"] in (
                    "ACTIVE", "VERIFYING", "SESSION_ACTIVE", "HANDSHAKING"):
                direction = payload.get("direction")
                culprit = self.order["client_id"] if direction == "client->server" \
                    else self.order["server_id"]
                strike = {"identity": culprit, "direction": direction,
                          "failure": payload.get("failure"), "seq": payload.get("seq"),
                          "txn_id": payload.get("txn_id"),
                          "ciphertext_hash": payload.get("ciphertext_hash"),
                          "match_id": self.order["match_id"],
                          "reporter": iid, "ts": int(time.time() * 1000)}
                self.strikes.append(strike)
                log("platform", f"CRYPTO FAILURE reported by {iid} dir={direction} "
                                f"strike -> {culprit} (total {len(self.strikes)})")
                self.order["end_reason"] = "crypto_failure"
                self.settle_locked(abort_culprit=culprit)
            elif action == "session-end" and self.order["state"] in (
                    "ACTIVE", "SESSION_ACTIVE"):
                log("platform", f"session-end from {iid}: {payload.get('reason')}")
                self.order["end_reason"] = payload.get("reason")
                if self.order.get("shop_order_id"):
                    # both parties reconnect init and flush receipts first;
                    # escrow releases after session end + reconciliation
                    self.session_end_from.add(iid)
                    if len(self.session_end_from) >= 2:
                        self.settle_locked()
                    else:
                        threading.Thread(target=self.session_end_timeout,
                                         args=(self.order["match_id"],),
                                         daemon=True).start()
                else:
                    self.settle_locked()

    def session_end_timeout(self, match_id):
        time.sleep(5)
        with self.lock:
            if self.order and self.order["match_id"] == match_id and \
                    self.order["state"] == "SESSION_ACTIVE":
                log("platform", "session-end from one party only; settling")
                self.settle_locked()

    def handle_receipt(self, iid, payload):
        ident = self.identities.get(iid)
        if not ident or payload.get("signer") != iid:
            return
        pub = Identity.from_pub(iid, ident["pub"])
        if not verify_obj(pub, payload):
            log("platform", f"receipt bad sig from {iid}")
            return
        with self.lock:
            self.receipts[(payload["txn_id"], iid)] = payload
            self.save_state()

    # ---------- settlement / revocation ----------
    def settle_locked(self, refund_all=False, abort_culprit=None):
        o = self.order
        if o["state"] in ("SETTLING", "CLOSED"):
            return
        self.transition("SETTLING")
        pricing = o["pricing"]
        # pair receipts
        txn_ids = sorted({t for (t, _s), r in self.receipts.items()
                          if r.get("match_id") == o["match_id"]})
        settled, disputed = [], []
        for txn in txn_ids:
            c = self.receipts.get((txn, o["client_id"]))
            s = self.receipts.get((txn, o["server_id"]))
            if c and s and c["prepared_hash"] == s["prepared_hash"] \
                    and c["response_hash"] == s["response_hash"]:
                settled.append(txn)
            else:
                disputed.append(txn)
        txn_fees = len(settled) * pricing["per_txn"]
        if refund_all:
            actual = 0
        elif abort_culprit == o["server_id"]:
            # culprit server bears match fee; client pays only completed txn fees
            actual = txn_fees
        else:
            actual = pricing["match_fee"] + txn_fees
        server_share = int(txn_fees * pricing["server_share_ratio"])
        platform_take = actual - server_share
        if abort_culprit == o["server_id"] and not refund_all:
            # match fee taken from server earnings
            self.credits[o["server_id"]] = self.credits.get(o["server_id"], 0) - pricing["match_fee"]
            platform_take += pricing["match_fee"]
        refund = o["freeze"] - actual
        self.credits[o["client_id"]] += refund
        self.credits[o["server_id"]] = self.credits.get(o["server_id"], 0) + server_share
        self.platform_revenue += platform_take
        o["settlement"] = {
            "settled_txns": settled, "disputed_txns": disputed,
            "actual_charge": actual, "refund": refund,
            "server_share": server_share, "platform_take": platform_take,
            "client_balance_after": self.credits[o["client_id"]],
            "server_balance_after": self.credits[o["server_id"]],
            "match_id": o["match_id"], "abort_culprit": abort_culprit,
        }
        self.settlements.append(o["settlement"])
        log("platform", f"settlement settled={len(settled)} disputed={len(disputed)} "
                        f"actual={actual} refund={refund} server_share={server_share} "
                        f"platform={platform_take}")
        # shop escrow: release on delivered txns, refund when nothing delivered
        if o.get("shop_order_id"):
            if refund_all or not settled:
                self.market.refund(o["shop_order_id"],
                                   reason=o.get("end_reason") or "not_delivered")
                log("platform", "shop escrow refunded (no delivered txn)")
            else:
                shop = self.market.release_escrow(o["shop_order_id"],
                                                  settled_txns=len(settled))
                self.platform_revenue += shop["commission"] or 0
                o["settlement"]["shop_commission"] = shop["commission"]
                o["settlement"]["shop_seller_payout"] = shop["seller_payout"]
                log("platform", f"shop escrow released payout={shop['seller_payout']} "
                                f"commission={shop['commission']}")
        if self.external_broker or o.get("broker_source") not in (
                None, "customer_broker_simulated_local"):
            # No fleet/dynsec to revoke: notify seat owner to disable seat
            # credentials; session keys are destroyed peer-side (SPEC 18.3).
            log("platform", "external broker: seat credential disable requested "
                            "(no platform fleet to revoke)")
            self.registrations.pop(o["client_id"], None)
            self.registrations.pop(o["server_id"], None)
            for iid in (o["client_id"], o["server_id"]):
                self.publish_init(f"relay/init/private/{iid}/session-closed",
                                  sign_obj(self.identity, {"match_id": o["match_id"],
                                                           "reason": o.get("end_reason") or "completed",
                                                           "settlement": o["settlement"]}))
            self.transition("CLOSED")
            atomic_write_json(os.path.join(RUNTIME, "settlement.json"), o["settlement"])
            return
        # revoke broker real credentials
        self.real_admin.connect()
        for role in ("client", "server"):
            username = o["real_creds"][role]["username"]
            try:
                self.real_admin.disable_client(username)
                self.real_admin.delete_client(username)
            except Exception as e:
                log("platform", f"revoke {username} error: {e}")
        if o.get("platform_presence"):
            try:
                self.real_admin.disable_client(o["platform_presence"]["username"])
                self.real_admin.delete_client(o["platform_presence"]["username"])
            except Exception:
                pass
        for role in ("client", "server", "platform"):
            try:
                self.real_admin.delete_role(f"role-{o['match_id']}-{role}")
            except Exception as e:
                log("platform", f"delete role error: {e}")
        log("platform", "broker real credentials revoked")
        # clear registrations: re-pairing requires fresh registration from both
        self.registrations.pop(o["client_id"], None)
        self.registrations.pop(o["server_id"], None)
        for iid in (o["client_id"], o["server_id"]):
            self.publish_init(f"relay/init/private/{iid}/session-closed",
                              sign_obj(self.identity, {"match_id": o["match_id"],
                                                       "reason": o.get("end_reason") or "completed",
                                                       "settlement": o["settlement"]}))
        self.transition("CLOSED")
        atomic_write_json(os.path.join(RUNTIME, "settlement.json"), o["settlement"])


    # ---------- marketplace (SPEC 18), called with self.lock held ----------
    def market_create_account(self, pseudonym, role, initial_balance=0):
        acct = self.market.create_account(pseudonym, role, initial_balance)
        self.save_state()
        return acct

    def market_create_listing(self, seller_id, name, price, capability=None,
                              seats=1, service="api-processing", broker_spec=None,
                              region=None, available_window=None,
                              broker_real_config=None, passphrase=None):
        listing = self.market.create_listing(
            seller_id, name, price, capability, seats, service, broker_spec,
            region, available_window, broker_real_config=broker_real_config,
            passphrase=passphrase)
        self.validate_hosted_config(listing)
        self.send_standby_locked(listing)
        self.save_state()
        return listing

    def market_present_listing(self, listing_id, deposit_paid=False):
        listing = self.market.listings.get(listing_id)
        if not listing:
            raise MarketplaceError("listing_unavailable")
        valid, _code = self.validate_hosted_config(listing)
        listing = self.market.present_listing(
            listing_id, deposit_paid,
            seller_online=self.seller_online_now(listing),
            config_valid=valid)
        log("platform", f"listing {listing_id} PRESENTED "
                        "(marketplace payment confirmed)")
        self.send_standby_locked(listing)
        self.save_state()
        return listing

    def market_place_order(self, buyer_id, listing_id, qty=1,
                           idempotency_key=None):
        listing = self.market.listings.get(listing_id)
        existing = None
        if idempotency_key:
            oid = self.market.idempotency.get((buyer_id, idempotency_key))
            existing = self.market.shop_orders.get(oid) if oid else None
        if existing:
            return existing   # idempotent replay: no double escrow/seat
        order = self.market.place_order(
            buyer_id, listing_id, qty, idempotency_key=idempotency_key,
            seller_online=self.seller_online_now(listing) if listing else False)
        log("platform", f"shop order {order['shop_order_id']} PAID_ESCROW "
                        f"total={order['total']} buyer={order['buyer_pseudonym']} "
                        f"seller={order['seller_pseudonym']}")
        self.save_state()
        self.try_match_locked()   # matching happens after escrow payment
        self.save_state()
        return order

    def market_resend(self, shop_order_id, requested_by):
        """SPEC 18.9 resend button: seller offline / not connected ->
        fresh init+topic+passphrase for both SDKs, timer reset, old
        parameters invalidated. Cooldown + limit; over limit the match
        is voided and escrow refunds to account balance."""
        shop = self.market.shop_orders.get(shop_order_id)
        if not shop:
            raise MarketplaceError("listing_unavailable")
        o = self.order
        if not o or o.get("shop_order_id") != shop_order_id or \
                o["state"] not in ("PAID_ESCROW", "MATCH_SENT"):
            raise MarketplaceError("resend_unavailable")
        cooldown = self.cfg.get("resend_cooldown_s", 60)
        limit = self.cfg.get("resend_limit", 3)
        result = self.market.record_resend(shop_order_id, requested_by,
                                           cooldown, limit)
        if result == "limit_exceeded":
            log("platform", f"resend limit exceeded for {shop_order_id}: "
                            "match void, refund to account balance")
            self.fail_match_locked("resend_limit_exceeded",
                                   responsible=requested_by)
            return shop
        listing = self.market.listings[shop["listing_id"]]
        # invalidate old attempt: revoke per-transaction creds, reset ctx
        if o.get("real_creds"):
            self._revoke_real_creds_locked()
            o["real_creds"] = None
            o["platform_presence"] = None
        o["broker_real_released"] = False
        shop["broker_real_released"] = False
        topic1, passphrase = self.market.new_attempt_entrance(
            listing["listing_id"])
        shop["topic1_hash"] = sha256_hex(topic1.encode())
        timeout_s = self.cfg.get("match_timeout_s", 20)
        expires_at = int(time.time() * 1000) + int(timeout_s) * 1000
        o["match_ctx"] = {
            "topic1": topic1, "passphrase_hash": passphrase_hash(passphrase),
            "expires_at": expires_at, "ready": {}, "acks": {}, "reports": {},
            "match_msg_hash": None, "invalidated": False, "seen": set(),
            "timer": PhaseTimer(timeout_s,
                                self.cfg.get("match_total_timeout_s",
                                             timeout_s * 4)),
            "timeout_s": timeout_s}
        self.transition("PAID_ESCROW")
        self.market._transition(shop, "PAID_ESCROW")
        for role, iid, peer_id in (("client", o["client_id"], o["server_id"]),
                                   ("server", o["server_id"], o["client_id"])):
            entrance = init_entrance_payload(
                self.cfg["init_broker"]["host"], self.cfg["init_broker"]["port"],
                topic1, passphrase, role, shop_order_id=shop_order_id,
                match_id=o["match_id"], peer_id=peer_id,
                peer_pub=self.identities[peer_id]["pub"],
                listing_id=listing["listing_id"], expires_at=expires_at)
            sealed = self._sealed_to(iid, entrance,
                                     {"shop_order_id": shop_order_id,
                                      "match_id": o["match_id"],
                                      "kind": "init-entrance-resend",
                                      "attempt": shop["attempt"]})
            self.publish_init(f"relay/init/private/{iid}/init-entrance", sealed)
        log("platform", f"resend attempt {shop['attempt']} for "
                        f"{shop_order_id}: fresh topic+passphrase, timer "
                        "reset, old parameters invalidated")
        self.save_state()
        return shop

    def market_dispute(self, shop_order_id, reason="buyer_dispute"):
        order = self.market.dispute(shop_order_id, reason)
        self.save_state()
        return order

    def market_refund(self, shop_order_id, reason="refund",
                      destination="account_balance"):
        order = self.market.refund(shop_order_id, reason,
                                   destination=destination)
        self.save_state()
        return order

    # ---------- custom backup init broker (SPEC 18.10) ----------
    def probe_custom_backup(self, broker):
        """Marketplace trial-connect: TLS + MQTT5 + topic pub/sub permission.
        Returns (validated, validation_dict). Probe uses supplied creds on
        a relay/topic1 probe topic; password never logged/returned."""
        validation = {"tls": bool(broker.get("tls", True)), "mqtt5": False,
                      "topic_permission": False, "tls_fingerprint": None}
        try:
            validation["tls_fingerprint"] = tls_fingerprint_of(
                broker["host"], int(broker["port"]), ca_file=self.ca)
        except Exception:
            pass
        if not broker.get("tls", True):
            return False, validation
        received = []
        probe_topic = f"relay/topic1/backup-probe-{new_id('')}"
        try:
            # PoC dynsec binds clientid per account; production custom
            # broker probe would use its own issued client id
            probe_cid = ("platform-signaling"
                         if broker.get("username") ==
                         self.cfg["platform"]["init_username"]
                         else broker.get("username") or f"backup-probe-{new_id('')}")
            probe = MqttConn(probe_cid, broker["host"],
                             int(broker["port"]), broker.get("username"),
                             broker.get("password"), ca_file=self.ca,
                             tls=bool(broker.get("tls", True)),
                             on_message=lambda t, pl, pr: received.append(pl))
            probe.connect(timeout=5)
            validation["mqtt5"] = True
            probe.subscribe(probe_topic)
            probe.publish(probe_topic, {"type": "backup-probe"})
            deadline = time.time() + 3
            while time.time() < deadline and not received:
                time.sleep(0.1)
            validation["topic_permission"] = bool(received)
            probe.disconnect()
        except Exception as e:
            log("platform", f"custom backup probe failed: {e}")
            return False, validation
        return validation["topic_permission"], validation

    def market_propose_custom_backup(self, proposer_id, buyer_id, seller_id,
                                     broker):
        validated, validation = self.probe_custom_backup(broker or {})
        if validation.get("tls_fingerprint"):
            broker = dict(broker, tls_fingerprint=validation["tls_fingerprint"])
        rec = self.market.propose_custom_backup(
            proposer_id, buyer_id, seller_id, broker,
            validated=validated, validation=validation)
        log("platform", f"custom backup proposed by {proposer_id} "
                        f"validated={validated} (owner sees metadata, "
                        "content sealed)")
        self.save_state()
        return rec

    def market_consent_custom_backup(self, custom_backup_id, account_id):
        rec = self.market.consent_custom_backup(custom_backup_id, account_id)
        self.save_state()
        return rec

    def market_enable_custom_backup(self, custom_backup_id):
        """Both consented + validated -> gateway issues sealed backup
        offer to both SDKs over initial init (18.10/18.11/18.13)."""
        rec = self.market.enable_custom_backup(custom_backup_id)
        roles = {rec["buyer_id"]: "client", rec["seller_id"]: "server"}
        recipients = [(iid, roles[iid],
                       (self.registrations.get(iid) or {}).get("enc_pub"))
                      for iid in (rec["buyer_id"], rec["seller_id"])]
        self.gateway.issue_backup_init(recipients, rec["broker"],
                                       source="custom",
                                       custom_backup_id=custom_backup_id)
        log("platform", f"custom backup {custom_backup_id} enabled: sealed "
                        "offer sent to both parties via initial init")
        self.save_state()
        return rec

    # ---------- SPEC 18.12 tamper reports / risk ----------
    def record_tamper_report(self, report):
        """Verify device identity signature, count risk, apply actions:
        flag + quota reduction, suspension freezes in-progress orders,
        same-hash volume -> forgery source tracking."""
        iid = report.get("peer_id")
        ident = self.identities.get(iid)
        if not ident or report.get("type") != "tamper-report" or \
                not verify_obj(Identity.from_pub(iid, ident["pub"]), report):
            raise MarketplaceError("tamper_report_invalid")
        result = self.tamper_risk.record(report)
        log("platform", f"tamper report from {iid}: {report.get('failure')} "
                        f"hash={str(report.get('content_hash'))[:12]} "
                        f"count={result['count']} actions={result['actions']}")
        acct = self.market.accounts.get(iid)
        if acct is not None and result["flagged"]:
            acct["risk_flagged"] = True
            acct["quota_factor"] = 0.5
        if result["suspended"]:
            if acct is not None:
                acct["suspended"] = True
            for shop in self.market.shop_orders.values():
                if iid in (shop["buyer_id"], shop["seller_id"]) and \
                        shop["state"] not in ("CLOSED", "REFUNDED",
                                              "DISPUTED", "EXPIRED"):
                    shop["frozen"] = True
        self.save_state()
        return result

    def tamper_risk_snapshot(self):
        return self.tamper_risk.snapshot()


    # ---------- SPEC 18.14 backup template import/export ----------
    def export_backup_templates(self):
        entries = []
        backup = self.cfg.get("backup_init_broker")
        if backup:
            entries.append({"name": "platform-backup", "role": "backup",
                            "host": backup["host"], "port": backup["port"],
                            "transport": "tls",
                            "tls_fingerprint": backup.get("tls_fingerprint"),
                            "priority": 1, "source": "platform"})
        for rec in self.market.custom_backups.values():
            entries.append({"name": rec["custom_backup_id"], "role": "backup",
                            "host": rec["broker"].get("host"),
                            "port": rec["broker"].get("port"),
                            "transport": "tls",
                            "tls_fingerprint": rec["broker"].get(
                                "tls_fingerprint"),
                            "priority": 2, "source": "user"})
        return export_backup_templates(entries)

    def import_backup_templates(self, template_obj, proposer_id, buyer_id,
                                seller_id):
        """Import templates: each entry shape-validated, trial-connect
        probed, then created as custom backup (both-consent rule 18.10
        still applies before enable). public-test entries rejected
        unless allow_public_test_templates (PoC default on)."""
        entries = (template_obj or {}).get("templates") or []
        if not entries:
            raise MarketplaceError("template_invalid")
        results = []
        for entry in entries:
            ok, code = validate_backup_template(entry)
            if not ok:
                results.append({"name": entry.get("name"), "imported": False,
                                "error": code})
                continue
            if entry.get("source") == "public-test" and not self.cfg.get(
                    "allow_public_test_templates", True):
                results.append({"name": entry.get("name"), "imported": False,
                                "error": "public_test_disabled"})
                continue
            broker = {"host": entry["host"], "port": int(entry["port"]),
                      "tls": entry.get("transport", "tls") in ("tls", "wss"),
                      "tls_fingerprint": entry.get("tls_fingerprint"),
                      "username": entry.get("username"),
                      "password": entry.get("password")}
            rec = self.market_propose_custom_backup(
                proposer_id, buyer_id, seller_id, broker)
            results.append({"name": entry.get("name"), "imported": True,
                            "validated": rec["validated"],
                            "custom_backup_id": rec["custom_backup_id"],
                            "source": entry.get("source", "user")})
        return {"results": results}


    def seat_package(self, seat_id, seller_id=None):
        return seat_template_package(seat_id, seller_id)


def main():
    cfg = load_json(os.path.join(RUNTIME, "config.json"))
    platform = Platform(cfg)
    from .platform_api import start_api
    start_api(platform, cfg.get("platform_api_port", 18082))
    platform.provision_init_accounts()
    platform.connect_signaling()
    platform.save_state()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
