/*
 * device.js - Thiết bị ESP32-S3 ảo chạy trong trình duyệt (chế độ MÔ PHỎNG).
 *
 * Bắt chước cấu trúc firmware để giao diện dùng chung:
 *  - SimBus  ~ aq_bus_core: giữ bản mới nhất của mỗi topic, chặn bản retain
 *    trùng (AQBUS_UNCHANGED) - lớp chống vòng lặp profile.
 *  - tick() mỗi 5 s mô phỏng ~ sensor_task: aq/sensor/raw; mỗi 12 tick:
 *    aq/sensor/minute, rồi display_task (aq/state), ai_task (aq/forecast, aq/anomaly).
 *  - apiGet/apiPost ~ aq_core/src/aq_api.c: cùng đường dẫn, cùng mã lỗi,
 *    cùng dạng JSON (lịch sử 1440 phút, 16 sự kiện gần nhất, danh sách trắng profile).
 */
import { LEVELS, PROFILES, levelOf } from "../config.js";
import { Environment, makeRng } from "./environment.js";
import { AlertMachine } from "./alert.js";
import { SimAI } from "./ai.js";

export const TICK_S = 5;
export const TICKS_PER_MIN = 12;
const HIST_CAP = 1440;
const EVENTS_CAP = 16;
const HIST_METRICS = ["pm1", "pm25", "pm10", "co2", "temp", "rh"];
const DEVICE = "airguard-e9";

const pad = (n) => String(n).padStart(2, "0");
/** ISO 8601 giờ Việt Nam (+07:00), giống aq_buf_iso_vn. */
export function isoVN(ms) {
  const d = new Date(ms + 7 * 3600 * 1000);
  return `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}T` +
    `${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())}:${pad(d.getUTCSeconds())}+07:00`;
}

export class SimBus {
  constructor() { this.slots = new Map(); this.subs = []; this.n_pub = 0; this.n_dup = 0; }
  publish(topic, data, retain = false) {
    const payload = JSON.stringify(data);
    const cur = this.slots.get(topic);
    if (retain && cur && cur.retain && cur.payload === payload) { this.n_dup += 1; return "UNCHANGED"; }
    this.slots.set(topic, { payload, retain });
    this.n_pub += 1;
    for (const fn of this.subs) fn(topic, JSON.parse(payload));
    return "OK";
  }
  latest(topic) { const s = this.slots.get(topic); return s ? JSON.parse(s.payload) : null; }
  snapshot() {
    const t = {};
    for (const [k, v] of this.slots) t[k] = JSON.parse(v.payload);
    return t;
  }
  subscribe(fn) { this.subs.push(fn); return () => { this.subs = this.subs.filter((f) => f !== fn); }; }
}

export class SimDevice {
  constructor({ seed = 7, startMs = Date.now() } = {}) {
    this.seed = seed;
    this._init(startMs);
  }

  _init(startMs) {
    this.rng = makeRng(this.seed);
    this.env = new Environment(this.rng);
    this.alert = new AlertMachine();
    this.ai = new SimAI();
    this.bus = new SimBus();
    this.hist = [];
    this.events = [];
    this.nextId = 1;
    this.k = 0;
    this.nowMs = startMs;
    this.bootMs = startMs;
    this.bus.subscribe((t, d) => this._sink(t, d));
    this.bus.publish(`aq/sys/${DEVICE}`, { status: "online" }, true);
    this.bus.publish("aq/config/profile", { ts: Math.floor(startMs / 1000), profile: "binh_thuong", source: "nvs" }, true);
    this.bus.publish("aq/ota/status", { ts: isoVN(startMs), status: "ok", version: "sim-1", model: "ae+rca (mô phỏng)", result: "đang dùng" }, true);
  }

  /** Sink của aq_api: lưu lịch sử phút và sự kiện (như aq_api_sink). */
  _sink(topic, d) {
    if (topic === "aq/sensor/minute") {
      const m = { ts: Math.floor(this.nowMs / 1000) };
      for (const k of HIST_METRICS) m[k] = d[k];
      this.hist.push(m);
      if (this.hist.length > HIST_CAP) this.hist.shift();
    } else if (topic === "aq/anomaly") {
      this.events.push({ id: this.nextId++, feedback: null, ...d });
      if (this.events.length > EVENTS_CAP) this.events.shift();
    } else if (topic === "aq/ota/cmd") {
      /* ota_task ảo: chỉ có kiểm tra manifest, không có bản mới */
      this.bus.publish("aq/ota/status", {
        ts: isoVN(this.nowMs), status: "up_to_date", version: "sim-1",
        model: "ae+rca (mô phỏng)", result: "không có bản mới",
      }, true);
    }
  }

  get profile() { return (this.bus.latest("aq/config/profile") || {}).profile || "binh_thuong"; }
  get nowMin() { return Math.floor(this.nowMs / 60000); }

  /** Điền sẵn lịch sử: chạy nhanh `minutes` phút trước thời điểm hiện tại. */
  prefill(minutes = 24 * 60) {
    const endMs = this.nowMs;
    this.nowMs = endMs - minutes * 60000;
    for (let i = 0; i < minutes; i++) {
      const h = new Date(this.nowMs + 7 * 3600 * 1000).getUTCHours();
      const mi = new Date(this.nowMs + 7 * 3600 * 1000).getUTCMinutes();
      /* lịch sinh hoạt giả định: cơm trưa, cơm tối, mở cửa buổi sáng, đông người buổi tối;
       * 90 phút cuối không tạo sự kiện để demo bắt đầu từ trạng thái yên */
      const calm = minutes - i <= 90;
      if (!calm && (h === 11 || h === 18) && mi === 15) this.env.start("nau_an");
      if (!calm && h === 20 && mi === 0) this.env.start("dong_nguoi");
      if (h === 7 && mi === 0) this.env.window = true;
      if (h === 7 && mi === 40) this.env.window = false;
      this.env.step(60);
      this.nowMs += 60000;
      this._minute(this.env.read());
    }
    this.env.window = false;
    this.nowMs = endMs;
    this.alert = new AlertMachine();   /* cảnh báo bắt đầu mới khi bật app */
  }

  /** Một chu kỳ sensor_task (5 s mô phỏng). */
  tick() {
    this.env.step(TICK_S);
    this.nowMs += TICK_S * 1000;
    const raw = this.env.read();
    this.bus.publish("aq/sensor/raw", { ts: isoVN(this.nowMs), ...raw });
    this.k += 1;
    if (this.k % TICKS_PER_MIN === 0) this._minute(raw);
  }

  _minute(raw) {
    const ts = isoVN(this.nowMs);
    this.bus.publish("aq/sensor/minute", { ts, ...raw });
    this._display(ts, raw);
    this.ai.push(raw);
    this.bus.publish("aq/forecast", this.ai.forecast(ts, this.profile));
    const ev = this.ai.anomaly(ts, this.env.window);
    if (ev) this.bus.publish("aq/anomaly", ev);
  }

  /** display_task ảo: cấp độ chung theo chỉ số xấu nhất + máy trạng thái cảnh báo. */
  _display(ts, raw) {
    const lv = { pm25: levelOf("pm25", raw.pm25), pm10: levelOf("pm10", raw.pm10), co2: levelOf("co2", raw.co2) };
    let worst = "co2";
    for (const k of ["pm25", "pm10"]) if (lv[k] > lv[worst]) worst = k;
    const level = Math.max(lv.pm25, lv.pm10, lv.co2, 0) + 1;
    const a = this.alert.step(raw, this.profile, this.nowMin);
    this.bus.publish("aq/state", {
      ts, level, level_name: LEVELS[level - 1].name, worst,
      alert: a.alert, cause_metric: a.cause_metric,
      pending_min: a.pending_min, cooldown_left_min: a.cooldown_left_min,
      profile: this.profile, sensor_fault: !raw.flags.pms_ok,
    }, true);
  }

  /* ---------- điều khiển của bảng Mô phỏng ---------- */
  startSource(kind) { this.env.start(kind); }
  setWindow(open) { this.env.window = !!open; }
  setOutdoor(polluted) { this.env.outdoorPm25 = polluted ? 90 : 12; }
  setPmsFault(on) { this.env.pmsFault = !!on; }
  /** Nút nhấn trên thiết bị: tắt còi khi đang ALERT, phát lại aq/state ngay. */
  pressButton() {
    if (!this.alert.mute(this.nowMin)) return false;
    const s = this.bus.latest("aq/state") || {};
    this.bus.publish("aq/state", { ...s, ts: isoVN(this.nowMs), alert: "MUTED", source: "button" }, true);
    return true;
  }
  reset() { this._init(Date.now()); this.prefill(); }

  /* ---------- REST giống aq_api.c ---------- */
  apiGet(path, query = "") {
    const q = new URLSearchParams(query);
    switch (path) {
      case "/api/latest":
        return [200, { topics: this.bus.snapshot(), broker: true }];
      case "/api/health":
        return [200, {
          broker: true, sim: true, uptime_s: Math.floor((this.nowMs - this.bootMs) / 1000),
          ws_clients: 1, ws_dropped: 0, bus_pub: this.bus.n_pub, bus_drop: 0,
          bus_dup: this.bus.n_dup, hist_points: this.hist.length,
        }];
      case "/api/history": {
        const metric = q.get("metric");
        if (!HIST_METRICS.includes(metric)) return [400, { error: "metric khong hop le" }];
        let hours = 24;
        if (q.has("hours")) {
          const h = q.get("hours");
          if (!/^\d+$/.test(h) || +h < 1 || +h > 168) return [400, { error: "hours phai 1..168" }];
          hours = +h;
        }
        const from = Math.floor(this.nowMs / 1000) - hours * 3600;
        const points = this.hist.filter((m) => m.ts > from && typeof m[metric] === "number")
          .map((m) => [m.ts, m[metric]]);
        return [200, { metric, points }];
      }
      case "/api/anomalies":
        return [200, { events: [...this.events].reverse() }];   /* mới nhất trước */
      case "/api/profile":
        return [200, { profile: this.profile, allowed: [...PROFILES] }];
      default:
        return [404, { error: "khong co duong dan" }];
    }
  }

  apiPost(path, body) {
    switch (path) {
      case "/api/profile": {
        const p = body && body.profile;
        if (!PROFILES.includes(p)) return [400, { error: "profile khong hop le" }];
        this.bus.publish("aq/config/profile", { ts: Math.floor(this.nowMs / 1000), profile: p, source: "web" }, true);
        return [200, { profile: p, published: true }];
      }
      case "/api/anomalies/feedback": {
        if (!body || !Number.isInteger(body.id) || body.id <= 0 || typeof body.correct !== "boolean") {
          return [400, { error: "body khong hop le" }];
        }
        const e = this.events.find((x) => x.id === body.id);
        if (!e) return [404, { error: "khong co su kien" }];
        e.feedback = body.correct;
        return [200, { ok: true }];
      }
      case "/api/ota/check":
        this.bus.publish("aq/ota/cmd", { cmd: "check", source: "web" });
        return [200, { queued: true }];
      default:
        return [404, { error: "khong co duong dan" }];
    }
  }
}
