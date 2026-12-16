/*
 * device.js - Nguồn dữ liệu là ESP32-S3 thật (aq_net/web_server.c + aq_core/aq_api.c).
 *
 * Dùng đúng giao diện firmware đang phục vụ:
 *   REST  GET  /api/latest | /api/health | /api/history?metric=&hours= | /api/anomalies?limit= | /api/profile
 *         POST /api/profile | /api/anomalies/feedback | /api/ota/check
 *   WS    /ws  khung {"topic": "...", "data": {...}}
 * Khi WebSocket mất: hỏi GET /api/latest mỗi 3 s (giống app.js trong firmware).
 *
 * base = "" khi trang do chính ESP32 phục vụ (cùng origin).
 * base = "http://192.168.x.y" khi mở trang từ máy khác: trình duyệt CHẶN nếu trang
 * đang chạy https (GitHub Pages) mà thiết bị là http (mixed content).
 */

export class DeviceBackend {
  constructor(base = "") {
    this.kind = "device";
    this.base = base.replace(/\/+$/, "");
    this.label = this.base ? `ESP32-S3 (${this.base})` : "ESP32-S3";
    this._ws = null;
    this._poll = null;
    this._seen = {};
    this._backoff = 1000;
    this._closed = false;
  }

  async _req(path, init) {
    try {
      const r = await fetch(this.base + path, init);
      let body = null;
      try { body = await r.json(); } catch (_) { body = { error: `HTTP ${r.status}` }; }
      return { ok: r.ok, status: r.status, body };
    } catch (e) {
      return { ok: false, status: 0, body: { error: "Không kết nối được thiết bị: " + e.message } };
    }
  }

  get(path) { return this._req(path); }

  post(path, body) {
    return this._req(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  }

  /** handlers: { onMessage(topic, data), onLink(state) } với state = "ws" | "poll" | "down". */
  connect(handlers) {
    this._h = handlers;
    this._open();
  }

  close() {
    this._closed = true;
    if (this._ws) this._ws.close();
    this._stopPoll();
  }

  _wsUrl() {
    if (this.base) return this.base.replace(/^http/, "ws") + "/ws";
    return `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`;
  }

  _open() {
    if (this._closed) return;
    let ws;
    try { ws = new WebSocket(this._wsUrl()); } catch (_) { this._retry(); return; }
    this._ws = ws;
    ws.onopen = () => { this._backoff = 1000; this._stopPoll(); this._h.onLink("ws"); };
    ws.onclose = () => { this._ws = null; this._startPoll(); this._retry(); };
    ws.onmessage = (ev) => {
      try { const m = JSON.parse(ev.data); this._h.onMessage(m.topic, m.data); } catch (_) { /* bỏ khung hỏng */ }
    };
  }

  _retry() {
    if (this._closed) return;
    setTimeout(() => this._open(), this._backoff);
    this._backoff = Math.min(this._backoff * 2, 15000);
  }

  async _pollOnce() {
    const r = await this.get("/api/latest");
    if (!r.ok || !r.body || !r.body.topics) { this._h.onLink("down"); return; }
    this._h.onLink("poll");
    for (const [t, d] of Object.entries(r.body.topics)) {
      const k = JSON.stringify(d);
      if (this._seen[t] !== k) { this._seen[t] = k; this._h.onMessage(t, d); }
    }
  }

  _startPoll() {
    if (this._poll || this._closed) return;
    this._pollOnce();
    this._poll = setInterval(() => this._pollOnce(), 3000);
  }

  _stopPoll() {
    if (this._poll) { clearInterval(this._poll); this._poll = null; }
  }
}
