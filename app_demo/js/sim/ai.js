/*
 * ai.js - "AI" của chế độ MÔ PHỎNG. KHÔNG phải mô hình thật của nhóm.
 *
 *  - Dự báo: ngoại suy xu hướng 10 phút gần nhất (model = "forecast-sim").
 *    Bản thật: LightGBM ONNX chạy trên máy chủ, gửi về qua aq/forecast.
 *  - Bất thường + nguyên nhân: luật đơn giản trên mức tăng 3 phút, debounce 3 phút
 *    (model = "anomaly-sim"). Bản thật: AE INT8 + RCA INT8 chạy trên ESP32-S3.
 * Định dạng bản tin giữ đúng hợp đồng topic aq/forecast và aq/anomaly để
 * giao diện dùng chung cho mô phỏng và thiết bị thật.
 */
import { CAUSE_VI, triggerValue } from "../config.js";

const HIST = 20;   /* phút giữ lại để tính xu hướng */

function slope(arr) {
  /* hồi quy tuyến tính theo chỉ số phút, bỏ giá trị null */
  const pts = arr.map((y, x) => [x, y]).filter(([, y]) => typeof y === "number");
  if (pts.length < 3) return 0;
  const n = pts.length;
  const mx = pts.reduce((s, p) => s + p[0], 0) / n;
  const my = pts.reduce((s, p) => s + p[1], 0) / n;
  let num = 0, den = 0;
  for (const [x, y] of pts) { num += (x - mx) * (y - my); den += (x - mx) ** 2; }
  return den ? num / den : 0;
}

const logistic = (z) => 1 / (1 + Math.exp(-z));
const r1 = (x) => Math.round(x * 10) / 10;
const r2 = (x) => Math.round(x * 100) / 100;

export class SimAI {
  constructor() {
    this.win = [];            /* các mẫu phút gần nhất */
    this.run = 0;             /* số phút liên tiếp có điểm bất thường >= 1 */
    this.quiet = 0;           /* số phút liên tiếp yên (để tái kích hoạt) */
    this.armed = true;        /* mỗi đợt chỉ phát 1 sự kiện */
  }

  push(m) {
    this.win.push(m);
    if (this.win.length > HIST) this.win.shift();
  }

  forecast(ts, profile) {
    const last = this.win[this.win.length - 1] || {};
    const tail = this.win.slice(-10);
    const fc = (key, h, dp) => {
      const v = last[key];
      if (typeof v !== "number") return null;
      const s = slope(tail.map((m) => m[key]));
      /* xu hướng giảm dần theo thời gian: hệ số 0.6 cho +30, 0.45 cho +60 phút */
      const y = Math.max(0, v + s * h * (h === 30 ? 0.6 : 0.45));
      return dp ? r1(y) : Math.round(y);
    };
    const pm = [fc("pm25", 30, 1), fc("pm25", 60, 1)];
    const co = [fc("co2", 30, 0), fc("co2", 60, 0)];
    const pex = (key, arr) => {
      const t = triggerValue(profile, key);
      const peak = Math.max(...arr.filter((x) => typeof x === "number"), -Infinity);
      return peak === -Infinity ? null : r2(logistic((peak - t) / (0.12 * t)));
    };
    return {
      ts, model: "forecast-sim", horizon_min: [30, 60],
      pm25: pm, co2: co,
      p_exceed: { pm25: pex("pm25", pm), co2: pex("co2", co) },
    };
  }

  /** Gọi mỗi phút sau push(); trả về bản tin aq/anomaly hoặc null. */
  anomaly(ts, windowOpen) {
    const w = this.win;
    if (w.length < 4) return null;
    const now = w[w.length - 1], ago = w[w.length - 4];
    const d = (k) => (typeof now[k] === "number" && typeof ago[k] === "number" ? now[k] - ago[k] : 0);
    const dpm = d("pm25"), dco2 = d("co2"), dt = d("temp"), drh = d("rh");
    const dcoarse = d("pm10") - dpm;
    const score = Math.max(dpm / 8, dco2 / 90, dcoarse / 35);

    if (score >= 1) { this.run += 1; this.quiet = 0; }
    else { this.run = 0; this.quiet = score < 0.5 ? this.quiet + 1 : 0; }
    if (!this.armed && this.quiet >= 5) this.armed = true;
    if (!this.armed || this.run < 3) return null;   /* debounce 3 phút */
    this.armed = false;

    let cause = "khong_ro";
    const ev = [];
    if (dcoarse / 35 >= Math.max(dpm / 8, dco2 / 90)) {
      cause = "bui_tho";
      ev.push(`pm10 − pm2.5 +${r1(dcoarse)} µg/m³ trong 3 phút`, "bụi thô tăng mạnh hơn bụi mịn");
    } else if (dco2 / 90 >= dpm / 8) {
      cause = "dong_nguoi";
      ev.push(`co2 +${Math.round(dco2)} ppm trong 3 phút`, "pm2.5 ổn định");
    } else if (dt > 0.2 || drh > 0.8) {
      cause = "nau_an";
      ev.push(`pm2.5 +${r1(dpm)} µg/m³ trong 3 phút`, `nhiệt độ +${r1(dt)} °C`, `độ ẩm +${r1(drh)} %`);
    } else if (windowOpen) {
      cause = "ngoai_troi";
      ev.push(`pm2.5 +${r1(dpm)} µg/m³ trong 3 phút`, "cửa sổ đang mở");
    } else {
      cause = "khoi_dot";
      ev.push(`pm2.5 +${r1(dpm)} µg/m³ trong 3 phút`, "nhiệt độ, độ ẩm gần như không đổi");
    }
    return {
      ts, model: "anomaly-sim", score: r2(score), is_anomaly: true,
      cause, cause_vi: CAUSE_VI[cause],
      confidence: r2(Math.min(0.9, 0.45 + 0.1 * score)),
      evidence: ev,
    };
  }
}
