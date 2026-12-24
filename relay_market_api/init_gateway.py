"""SPEC 18.13: Init Gateway -- independent module owning all init-broker
MQTT contact for the marketplace backend.

Responsibilities: initial/backup init broker connection management,
topic subscription routing, signed dispatch (match messages, backup-init
offers), ack/completion/tamper-report reception, heartbeat presence,
disconnect/reconnect events (match-timer pause/resume hooks).

The marketplace backend talks to the gateway through this internal
API/event interface only and never touches MQTT directly:
  gateway.provision_accounts() / gateway.connect()
  gateway.publish_init(topic, obj)          (broadcast initial+backup)
  gateway.dispatch_match(topic, sealed)     (sealed match message)
  gateway.issue_backup_init(...)            (sealed backup offer)
  gateway.on_event(kind, handler)           ack/completed/tamper/presence
  gateway.presence()                        registration/heartbeat view

PoC: same process, separate module. Production: independently
deployable/scalable, signing-key isolation, public-init traffic
isolated from the backend; gateway restart does not lose order state
(order state lives in the backend, retained ack/report replay on
resubscribe).
"""
import time

from .camouflage import camouflage_enabled, wrap_obj
from .common import MqttConn, log
from .dynsec import DynsecAdmin
from .cover_traffic import (CoverScheduler, CoverTrafficGenerator,
                            cover_config_from_env, cover_traffic_enabled)
from .init_brokers import backup_offer_payload, seal_backup_offer

INIT_SUBSCRIPTIONS = ("relay/init/register/+", "relay/init/receipt/+",
                      "relay/init/control/+/+", "relay/topic1/+")


class InitGateway:
    def __init__(self, cfg, identity, ca_file=None, on_message=None,
                 on_disconnect=None, on_reconnect=None):
        self.cfg = cfg
        self.identity = identity
        self.ca = ca_file
        self.on_message = on_message
        self.on_disconnect = on_disconnect
        self.on_reconnect = on_reconnect
        self.brokers = [cfg["init_broker"]]
        if cfg.get("backup_init_broker"):
            self.brokers.append(cfg["backup_init_broker"])
        self.conns = []
        self._handlers = {}
        self._presence = {}      # peer_id -> last heartbeat/register ts
        admin = cfg["dynsec_admin"]
        self._admins = [DynsecAdmin(b["host"], b["port"], admin["username"],
                                    admin["password"], ca_file=ca_file,
                                    tag="init" if i == 0 else "backup-init")
                        for i, b in enumerate(self.brokers)]
        self._backup_offer_attempt = 1
        # SPEC 18.16 cover traffic: targets supplied by backend
        # [(topic1, peer_id, enc_pub_b64)]; default off
        self.cover_targets_fn = None
        self.cover_scheduler = None
        self.cover_sent = 0

    # ---------- event interface ----------
    def on_event(self, kind, handler):
        """kind: ack | completed | tamper_report | presence | register"""
        self._handlers.setdefault(kind, []).append(handler)
        return handler

    def _emit(self, kind, *args):
        for handler in self._handlers.get(kind, []):
            handler(*args)

    def presence(self):
        return dict(self._presence)

    # ---------- provisioning (dynsec, default deny, all init brokers) --
    def provision_accounts(self):
        for i, admin in enumerate(self._admins):
            try:
                self._provision_admin(admin)
                if i:
                    log("init-gateway", "backup init broker accounts "
                                        "provisioned")
            except Exception as e:
                if i == 0:
                    raise
                log("init-gateway", f"backup init provisioning failed: {e}")

    def _provision_admin(self, admin):
        admin.connect()
        admin.set_default_deny()
        admin.create_role(
            "role-platform",
            publish_topics=["relay/init/private/+/+", "relay/topic1/+"],
            subscribe_topics=["relay/init/register/+", "relay/init/receipt/+",
                              "relay/init/control/+/+", "relay/topic1/+"])
        plat = self.cfg["platform"]
        admin.create_client(plat["init_username"], plat["init_password"],
                            "platform-signaling", "role-platform")
        for ident in self.cfg["identities"]:
            iid = ident["id"]
            publish = [f"relay/init/register/{iid}",
                       f"relay/init/receipt/{iid}",
                       f"relay/init/control/{iid}/+", "relay/topic1/+"]
            if iid == "eavesdropper":
                # test observer may inject forged backup offers (18.12 e2e)
                publish.append("relay/init/private/+/backup-init")
            admin.create_role(
                f"role-init-{iid}",
                publish_topics=publish,
                subscribe_topics=[f"relay/init/private/{iid}/+",
                                  "relay/topic1/+"])
            admin.create_client(ident["init_username"],
                                ident["init_password"], f"init-{iid}",
                                f"role-init-{iid}")
        log("init-gateway", "init broker accounts provisioned "
                            "(dynsec, default deny)")

    # ---------- connection management ----------
    def connect(self):
        plat = self.cfg["platform"]
        self.conns = []
        for i, broker in enumerate(self.brokers):
            conn = MqttConn("platform-signaling", broker["host"],
                            broker["port"], plat["init_username"],
                            plat["init_password"], ca_file=self.ca,
                            on_message=self._route,
                            on_connect_cb=self._reconnected,
                            on_disconnect_cb=self._disconnected)
            try:
                conn.connect()
            except Exception as e:
                if i == 0:
                    raise
                log("init-gateway",
                    f"backup init signaling connect failed: {e}")
                continue
            for topic in INIT_SUBSCRIPTIONS:
                conn.subscribe(topic)
            self.conns.append(conn)
        log("init-gateway",
            f"signaling connected on {len(self.conns)} init broker(s) "
            "(initial+backup), waiting registrations")
        self.start_cover_traffic()
        return self.conns

    # ---------- SPEC 18.16 cover traffic ----------
    def start_cover_traffic(self):
        """RELAY_COVER_TRAFFIC=1: Poisson decoys on topic1 shapes.
        Default off; real match flow is untouched (peers verify the
        signed decoy marker inside the sealed payload and ignore)."""
        if not cover_traffic_enabled() or self.cover_scheduler:
            return None
        rate, cap = cover_config_from_env()
        gen = CoverTrafficGenerator(self.identity)

        def emit():
            targets = []
            if self.cover_targets_fn:
                try:
                    targets = self.cover_targets_fn() or []
                except Exception:
                    targets = []
            targets = [t for t in targets if t and t[2]]
            if not targets:
                return False
            import random as _random
            topic, peer_id, enc_pub = _random.choice(targets)
            self.publish_init(topic, gen.make_cover(peer_id, enc_pub))
            self.cover_sent += 1
            return True

        self.cover_scheduler = CoverScheduler(
            emit, rate_per_min=rate, max_per_min=cap).start()
        log("init-gateway",
            f"cover traffic ON rate={rate}/min cap={cap}/min (18.16)")
        return self.cover_scheduler

    def stop_cover_traffic(self):
        if self.cover_scheduler:
            self.cover_scheduler.stop()
            self.cover_scheduler = None

    def _disconnected(self):
        if self.on_disconnect:
            self.on_disconnect()

    def _reconnected(self):
        for conn in self.conns:
            for topic in INIT_SUBSCRIPTIONS:
                try:
                    conn.subscribe(topic)
                except Exception:
                    pass
        if self.on_reconnect:
            self.on_reconnect()

    # ---------- topic routing ----------
    def _route(self, topic, payload, props):
        ptype = payload.get("type") if isinstance(payload, dict) else None
        peer_id = (payload.get("peer_id") or payload.get("account_id")
                   or payload.get("id")) if isinstance(payload, dict) else None
        if peer_id and ptype in ("seller-heartbeat", "init-ready",
                                 "match-ack", "completion-report",
                                 "tamper-report"):
            self._presence[peer_id] = int(time.time() * 1000)
            self._emit("presence", peer_id, payload)
        if ptype == "match-ack":
            self._emit("ack", topic, payload)
        elif ptype == "completion-report":
            self._emit("completed", topic, payload)
        elif ptype == "tamper-report":
            self._emit("tamper_report", topic, payload)
        if self.on_message:
            self.on_message(topic, payload, props)

    # ---------- signed dispatch ----------
    def publish_init(self, topic, obj, retain=False):
        """Broadcast on every init broker; peers listen on exactly one."""
        for conn in self.conns:
            try:
                conn.publish(topic, obj, retain=retain)
            except Exception:
                pass

    def dispatch_match(self, topic, sealed):
        """Sealed match message to topic1 (SPEC 18.6).

        RELAY_CAMOUFLAGE=1 wraps the sealed envelope in innocuous
        text for plaintext brokers (SPEC 18.15); default off.
        Camouflage is not encryption -- the sealed AEAD inside is."""
        if camouflage_enabled():
            sealed = wrap_obj(sealed)
        self.publish_init(topic, sealed)

    def dispatch_private(self, peer_id, suffix, obj, retain=False):
        self.publish_init(f"relay/init/private/{peer_id}/{suffix}", obj,
                          retain=retain)

    def issue_backup_init(self, recipients, broker, source="custom",
                          custom_backup_id=None):
        """Sealed+platform-signed backup-init offer to each recipient over
        the initial init private topic (SPEC 18.10/18.11). recipients:
        list of (peer_id, role, enc_pub_b64). Returns offer attempt."""
        self._backup_offer_attempt += 1
        expires_at = int(time.time() * 1000) + 3600_000
        for peer_id, role, enc_pub in recipients:
            if not enc_pub:
                continue
            payload = backup_offer_payload(
                broker, self._backup_offer_attempt, expires_at,
                source=source, custom_backup_id=custom_backup_id,
                account_id=peer_id, role=role,
                passphrase=__import__("secrets").token_urlsafe(24),
                key_id=self.cfg["platform"].get("key_id", "platform-2026-1"),
                tls_fingerprint=broker.get("tls_fingerprint"))
            sealed = seal_backup_offer(self.identity, enc_pub, peer_id,
                                       payload)
            self.dispatch_private(peer_id, "backup-init", sealed)
        return self._backup_offer_attempt
