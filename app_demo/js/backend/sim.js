/*
 * sim.js - Nguồn dữ liệu MÔ PHỎNG: cùng giao diện với DeviceBackend
 * (get/post/connect), nhưng gọi thiết bị ảo SimDevice trong trình duyệt.
 */
import { SimDevice, TICK_S } from "../sim/device.js";

export class SimBackend {
  constructor({ speed = 12, seed = 7 } = {}) {
    this.kind = "sim";
    this.label = "Mô phỏng trong trình duyệt";
    this.dev = new SimDevice({ seed });
    this.dev.prefill();
    this.speed = speed;
    this._timer = null;
    this._unsub = null;
  }

  _reply([status, body]) {
    /* trả bản sao, trễ nhẹ như gọi mạng */
    const copy = JSON.parse(JSON.stringify(body));
    return new Promise((res) => setTimeout(() => res({ ok: status >= 200 && status < 300, status, body: copy }), 20));
  }

  get(pathWithQuery) {
    const [path, query = ""] = pathWithQuery.split("?");
    return this._reply(this.dev.apiGet(path, query));
  }

  post(path, body) {
    return this._reply(this.dev.apiPost(path, body === undefined ? undefined : JSON.parse(JSON.stringify(body))));
  }

  connect(handlers) {
    this._h = handlers;
    this._unsub = this.dev.bus.subscribe((t, d) => handlers.onMessage(t, d));
    handlers.onLink("sim");
    /* phát lại các bản retain hiện có, như broker gửi khi vừa subscribe */
    for (const [t, d] of Object.entries(this.dev.bus.snapshot())) handlers.onMessage(t, d);
    this.setSpeed(this.speed);
  }

  setSpeed(x) {
    this.speed = x;
    if (this._timer) clearInterval(this._timer);
    this._timer = setInterval(() => this.dev.tick(), (TICK_S * 1000) / x);
  }

  close() {
    if (this._timer) clearInterval(this._timer);
    if (this._unsub) this._unsub();
  }
}
