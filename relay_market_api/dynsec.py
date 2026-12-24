"""Mosquitto Dynamic Security admin client ($CONTROL/dynamic-security/v1)."""
import threading

from .common import MqttConn, log

CONTROL = "$CONTROL/dynamic-security/v1"
RESPONSE = "$CONTROL/dynamic-security/v1/response"
ACL_TYPES = ["publishClientSend", "publishClientReceive", "subscribePattern", "unsubscribePattern"]


class DynsecAdmin:
    def __init__(self, host, port, username, password, ca_file=None, tag="dynsec"):
        self.tag = tag
        self._lock = threading.Lock()
        self._responses = []
        self._event = threading.Event()
        self.conn = MqttConn(f"dynsec-admin-{tag}", host, port, username, password,
                             ca_file=ca_file, on_message=self._on_msg)

    def _on_msg(self, topic, payload, props):
        if topic == RESPONSE:
            self._responses.append(payload)
            self._event.set()

    def connect(self):
        if self.conn.is_connected:
            return self   # idempotent: same client_id must not flap
        self.conn.connect()
        self.conn.subscribe(RESPONSE)
        return self

    def commands(self, cmds, timeout=10):
        """Send a batch of dynsec commands, return list of per-command responses."""
        with self._lock:
            self._responses.clear()
            self._event.clear()
            self.conn.publish(CONTROL, {"commands": cmds})
            if not self._event.wait(timeout):
                raise TimeoutError(f"dynsec no response for {[c['command'] for c in cmds]}")
            resp = self._responses[-1].get("responses", [])
            # idempotent provisioning: backend restart re-creates roles/
            # clients that already exist in the broker (SPEC 18.7 recovery)
            errors = [r for r in resp if r.get("error")
                      and "already exists" not in str(r.get("error")).lower()]
            if errors:
                raise RuntimeError(f"dynsec errors: {errors} (cmds={[c['command'] for c in cmds]})")
            return resp

    def set_default_deny(self):
        return self.commands([{
            "command": "setDefaultACLAccess",
            "acls": [{"acltype": t, "allow": False} for t in ACL_TYPES],
        }])

    def create_role(self, rolename, publish_topics=(), subscribe_topics=()):
        acls = []
        for t in publish_topics:
            acls.append({"acltype": "publishClientSend", "topic": t, "allow": True, "priority": 1})
        for t in subscribe_topics:
            acls.append({"acltype": "subscribePattern", "topic": t, "allow": True, "priority": 1})
            acls.append({"acltype": "publishClientReceive", "topic": t, "allow": True, "priority": 1})
            acls.append({"acltype": "unsubscribePattern", "topic": t, "allow": True, "priority": 1})
        return self.commands([{"command": "createRole", "rolename": rolename, "acls": acls}])

    def create_client(self, username, password, clientid, rolename):
        return self.commands([{
            "command": "createClient", "username": username, "password": password,
            "clientid": clientid, "roles": [{"rolename": rolename, "priority": 1}],
        }])

    def disable_client(self, username):
        return self.commands([{"command": "disableClient", "username": username}])

    def delete_client(self, username):
        return self.commands([{"command": "deleteClient", "username": username}])

    def delete_role(self, rolename):
        return self.commands([{"command": "deleteRole", "rolename": rolename}])

    def disconnect(self):
        self.conn.disconnect()
