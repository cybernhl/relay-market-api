// 節點配置後端複檢與 demo 試連。單一職責：不存密鑰、不建立上架。
const HOST_RE = /^(?=.{1,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$/i;
const PROVIDERS = new Set(['aws-iot', 'hivemq', 'emqx', 'mosquitto', 'custom']);

export class NodeConfigService {
  validate(input) {
    const config = (input && typeof input === 'object') ? input : {};
    const errors = [];
    const warnings = [];
    const host = String(config.host || '').trim().toLowerCase();
    const port = Number(config.port || (config.tls === false ? 1883 : 8883));
    const tls = config.tls !== false;
    const provider = String(config.provider || 'custom').trim().toLowerCase();
    const username = String(config.username || '');
    const password = String(config.password || '');

    if (!HOST_RE.test(host)) errors.push('host 格式不正確');
    if (!Number.isInteger(port) || port < 1 || port > 65535) errors.push('port 須為 1-65535');
    if (!PROVIDERS.has(provider)) errors.push('provider 不支援');
    if (!!username !== !!password) errors.push('username 與 password 須同時提供');
    if (password && password.length < 8) errors.push('password 長度至少 8');
    if (!tls) warnings.push('未啟用 TLS，正式環境不建議');
    if (tls && port === 1883) warnings.push('TLS 常用 port 為 8883，請確認');

    return {
      ok: errors.length === 0,
      errors,
      warnings,
      preview: { provider, host, port, tls, username: username || null, password: password ? '••••••••' : null },
    };
  }

  testConnection(input) {
    const result = this.validate(input);
    if (!result.ok) return { ...result, ok: false, message: '試連失敗：' + result.errors.join('；') };
    const { host, port, tls } = result.preview;
    if (/(^|\.)(fail|invalid)(\.|$)/i.test(host)) {
      return { ...result, ok: false, message: `試連失敗：無法連線到 ${host}:${port}（demo 模擬）` };
    }
    return {
      ...result,
      ok: true,
      message: `試連成功：${host}:${port}${tls ? '（TLS）' : '（明文）'}（demo 後端檢查；正式版由 gateway 實際試連）`,
    };
  }
}
