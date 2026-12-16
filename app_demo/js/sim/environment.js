/*
 * environment.js - Mô hình không khí trong phòng cho chế độ MÔ PHỎNG.
 *
 * KHÔNG phải số đo thật. Mô hình bậc nhất đơn giản: mỗi đại lượng hồi phục về
 * mức nền với hằng số thời gian phụ thuộc thông gió, cộng thêm các "nguồn"
 * (nấu ăn, đốt hương, đông người, quét dọn) đang hoạt động. Tham số chọn để
 * diễn biến trông hợp lý khi demo, không hiệu chỉnh theo dữ liệu đo.
 */

/** PRNG có hạt giống (mulberry32) để kiểm thử lặp lại được. */
export function makeRng(seed = 1) {
  let a = seed >>> 0;
  const next = () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  /* Phân phối gần chuẩn (tổng 3 biến đều), trung bình 0, độ lệch ~1. */
  next.gauss = () => (next() + next() + next() - 1.5) * 2;
  return next;
}

/* Nguồn ô nhiễm: tốc độ phát mỗi giây và thời lượng (giây mô phỏng). */
export const SOURCES = {
  nau_an:     { label: "Nấu ăn / chiên rán",  dur: 15 * 60, pm25: 0.15, coarse: 0.04, heat: 0.0025, moist: 0.010 },
  khoi_dot:   { label: "Đốt hương / nến",     dur: 20 * 60, pm25: 0.08, coarse: 0.004 },
  dong_nguoi: { label: "Đông người vào phòng", dur: 40 * 60, people: 14, heat: 0.0008, moist: 0.002 },
  bui_tho:    { label: "Quét dọn",             dur: 6 * 60,  pm25: 0.025, coarse: 0.55 },
};

const OUT_CO2 = 420;          /* ppm ngoài trời */
const CO2_PER_PERSON = 0.1;   /* ppm/s mỗi người, cho mức nền ~600 ppm khi 1 người, cửa đóng */

export class Environment {
  constructor(rng = makeRng(1)) {
    this.rng = rng;
    this.reset();
  }

  reset() {
    this.pm25 = 8;
    this.coarse = 10;         /* PM10 - PM2.5 */
    this.co2 = 600;
    this.temp = 27;
    this.rh = 58;
    this.people = 1;
    this.window = false;      /* cửa sổ mở */
    this.outdoorPm25 = 12;    /* ngoài trời */
    this.pmsFault = false;    /* lỗi cảm biến bụi */
    this.active = [];         /* nguồn đang chạy: { kind, left } */
  }

  start(kind) {
    if (!SOURCES[kind]) throw new Error("nguồn không hợp lệ: " + kind);
    const cur = this.active.find((s) => s.kind === kind);
    if (cur) cur.left = SOURCES[kind].dur;
    else this.active.push({ kind, left: SOURCES[kind].dur });
  }

  stop(kind) { this.active = this.active.filter((s) => s.kind !== kind); }

  /** Tiến dt giây mô phỏng. */
  step(dt) {
    const tauAir = this.window ? 300 : 1800;      /* s: thay khí */
    const tauPm = this.window ? 300 : 1200;       /* s: lắng + thay khí */
    const infil = this.window ? 1.0 : 0.5;        /* tỉ lệ bụi ngoài vào trong */
    let pm = 0, coarse = 0, heat = 0, moist = 0, people = this.people;
    for (const s of this.active) {
      const src = SOURCES[s.kind];
      pm += src.pm25 || 0;
      coarse += src.coarse || 0;
      heat += src.heat || 0;
      moist += src.moist || 0;
      people += src.people || 0;
      s.left -= dt;
    }
    this.active = this.active.filter((s) => s.left > 0);

    const kPm = Math.min(dt / tauPm, 1);
    const kAir = Math.min(dt / tauAir, 1);
    this.pm25 += pm * dt - kPm * (this.pm25 - this.outdoorPm25 * infil);
    this.coarse += coarse * dt - Math.min(dt / 600, 1) * (this.coarse - 10);
    this.co2 += people * CO2_PER_PERSON * dt - kAir * (this.co2 - OUT_CO2);
    this.temp += heat * dt - Math.min(dt / 1800, 1) * (this.temp - 27);
    this.rh += moist * dt - Math.min(dt / 1800, 1) * (this.rh - 58);
    this.pm25 = Math.max(this.pm25, 0.5);
    this.coarse = Math.max(this.coarse, 0);
  }

  /** Một mẫu đọc cảm biến (có nhiễu); giống trường của aq/sensor/raw. */
  read() {
    const g = this.rng.gauss;
    const r1 = (x) => Math.round(x * 10) / 10;
    const pm25 = Math.max(0, this.pm25 * (1 + 0.03 * g()));
    const pm10 = pm25 + Math.max(0, this.coarse * (1 + 0.05 * g()));
    const out = {
      pm1: this.pmsFault ? null : r1(pm25 * 0.7),
      pm25: this.pmsFault ? null : r1(pm25),
      pm10: this.pmsFault ? null : r1(pm10),
      co2: Math.round(this.co2 + 6 * g()),
      temp: r1(this.temp + 0.05 * g()),
      rh: r1(Math.min(99, this.rh + 0.2 * g())),
      flags: { pms_ok: !this.pmsFault, scd_ok: true },
    };
    return out;
  }
}
