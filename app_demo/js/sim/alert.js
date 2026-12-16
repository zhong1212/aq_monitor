/*
 * alert.js - Máy trạng thái cảnh báo NORMAL -> PENDING -> ALERT -> MUTED, có COOLDOWN.
 *
 * Mô phỏng theo THAM SỐ THIẾT KẾ của display_task (báo cáo mục 4 và 6):
 *  - debounce: vượt ngưỡng liên tục đủ 3 phút mới ALERT;
 *  - hysteresis: chỉ hết cảnh báo khi mọi chỉ số < ngưỡng x (1 - 10 %);
 *  - cooldown: sau mỗi lần báo, cùng nguyên nhân chờ 15 phút mới báo lại;
 *  - nút trên thiết bị: ALERT -> MUTED (tắt còi, vẫn hiển thị).
 * Ngưỡng vượt lấy theo profile (config.js). Gọi step() mỗi phút.
 */
import { ALERT_PARAMS, triggerValue } from "../config.js";

const ALERT_KEYS = ["pm25", "pm10", "co2"];

/** Chỉ số vượt ngưỡng mạnh nhất (theo tỉ số giá trị/ngưỡng), hoặc null. */
export function worstExceed(values, profile) {
  let best = null;
  for (const k of ALERT_KEYS) {
    const v = values[k];
    if (typeof v !== "number") continue;
    const t = triggerValue(profile, k);
    if (v > t && (!best || v / t > best.ratio)) best = { key: k, ratio: v / t };
  }
  return best ? best.key : null;
}

/** true khi mọi chỉ số đã xuống dưới ngưỡng x (1 - hysteresis). */
export function allClear(values, profile, hyst = ALERT_PARAMS.hysteresis) {
  return ALERT_KEYS.every((k) => {
    const v = values[k];
    return typeof v !== "number" || v < triggerValue(profile, k) * (1 - hyst);
  });
}

export class AlertMachine {
  constructor(params = ALERT_PARAMS) {
    this.p = params;
    this.state = "NORMAL";
    this.pending = 0;
    this.cause = null;          /* chỉ số gây cảnh báo hiện tại */
    this.cooldown = {};         /* chỉ số -> phút hết cooldown */
  }

  _end(nowMin) {
    if (this.cause) this.cooldown[this.cause] = nowMin + this.p.cooldown_min;
    this.state = "NORMAL";
    this.pending = 0;
    this.cause = null;
  }

  /** Nút bấm trên thiết bị: tắt còi khi đang ALERT. Trả về true nếu có tác dụng. */
  mute(nowMin) {
    if (this.state !== "ALERT") return false;
    this.state = "MUTED";
    this.cooldown[this.cause] = nowMin + this.p.cooldown_min;
    return true;
  }

  /** Một bước mỗi phút. values: {pm25, pm10, co2}; nowMin: phút (số nguyên tăng dần). */
  step(values, profile, nowMin) {
    const ex = worstExceed(values, profile);
    switch (this.state) {
      case "ALERT":
      case "MUTED":
        if (allClear(values, profile, this.p.hysteresis)) this._end(nowMin);
        break;
      case "PENDING":
        if (ex) {
          this.pending += 1;
          this.cause = ex;
          if (this.pending >= this.p.debounce_min) this.state = "ALERT";
        } else {
          this.state = "NORMAL";
          this.pending = 0;
          this.cause = null;
        }
        break;
      default: /* NORMAL, COOLDOWN */
        if (ex && (this.cooldown[ex] || -Infinity) > nowMin) {
          this.state = "COOLDOWN";
          this.cause = ex;
        } else if (ex) {
          this.state = this.p.debounce_min <= 1 ? "ALERT" : "PENDING";
          this.pending = 1;
          this.cause = ex;
        } else {
          this.state = "NORMAL";
          this.cause = null;
        }
    }
    const cd = this.cause && this.cooldown[this.cause] ? Math.max(0, this.cooldown[this.cause] - nowMin) : 0;
    return {
      alert: this.state,
      cause_metric: this.cause,
      pending_min: this.state === "PENDING" ? this.pending : 0,
      cooldown_left_min: this.state === "COOLDOWN" ? cd : 0,
    };
  }
}
