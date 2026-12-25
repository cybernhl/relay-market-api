// Init Gateway dispatch（初代簡化版）：Workers 以 MQTT over WSS 向公開 init
// broker 發媒合通知。手機 SDK 內建 init broker、已訂閱等待 topic。
// 正式版由 relay-init-gateway 常駐服務 dispatch（sealed+簽章，SPEC §18.6）；
// 本模組只負責「連線+publish」單一職責，訊息內容由 dispatchService 組裝。
const enc = new TextEncoder();
function varint(n) { const out = []; do { let b = n % 128; n = Math.floor(n / 128); if (n > 0) b |= 128; out.push(b); } while (n > 0); return out; }
function utf8(s) { const b = enc.encode(s); return [(b.length >> 8) & 255, b.length & 255, ...b]; }
function packet(type, body) { return new Uint8Array([type, ...varint(body.length), ...body]); }
export function mqttConnectPacket(clientId) {
  return packet(0x10, [...utf8('MQTT'), 4, 0x02, 0, 60, ...utf8(clientId)]);
}
export function mqttPublishPacket(topic, payload) {
  return packet(0x30, [...utf8(topic), ...enc.encode(payload)]);
}
const WS_URL = 'wss://broker.emqx.io:8084/mqtt';
// 發一則 QoS0 訊息後斷線。Workers 用 fetch upgrade，Node 測試用全域 WebSocket。
export async function mqttPublish(topic, payload, url = WS_URL) {
  let ws;
  if (globalThis.process?.versions?.node) {
    ws = new WebSocket(url, 'mqtt'); ws.binaryType = 'arraybuffer';
    await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
  } else {
    const resp = await fetch(url.replace('wss://', 'https://'), { headers: { Upgrade: 'websocket', 'Sec-WebSocket-Protocol': 'mqtt' } });
    ws = resp.webSocket;
    if (!ws) throw new Error('init broker websocket upgrade failed: ' + resp.status);
    ws.accept();
  }
  const clientId = 'gw-' + Math.random().toString(36).slice(2, 12);
  ws.send(mqttConnectPacket(clientId));
  await new Promise((resolve) => {
    const timer = setTimeout(resolve, 3000);
    ws.addEventListener('message', (ev) => {
      const b = new Uint8Array(ev.data);
      if (b[0] >> 4 === 2) { clearTimeout(timer); resolve(); } // CONNACK
    });
  });
  ws.send(mqttPublishPacket(topic, payload));
  await new Promise((r) => setTimeout(r, 300));
  try { ws.send(new Uint8Array([0xe0, 0x00])); ws.close(); } catch { /* ignore */ }
}
