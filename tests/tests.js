/*
 * tests.js - Kiểm thử bộ mô phỏng và hợp đồng API (chạy trong trình duyệt).
 * Chạy: python3 tools/run_tests.py  (mở tests/index.html bằng Chrome headless).
 */
import { BOUNDS, PROFILES, levelOf, triggerValue } from "../js/config.js";
import { AlertMachine } from "../js/sim/alert.js";
import { SimDevice } from "../js/sim/device.js";

const results = [];
function test(name, fn) {
  try { fn(); results.push([true, name]); }
  catch (e) { results.push([false, `${name}: ${e.message}`]); }
}
function eq(a, b, msg = "") {
  const A = JSON.stringify(a), B = JSON.stringify(b);
  if (A !== B) throw new Error(`${msg} mong đợi ${B}, nhận ${A}`);
}
function ok(c, msg) { if (!c) throw new Error(msg || "điều kiện sai"); }

/* ---------- Ngưỡng: khớp bảng 6 cấp và fake_sensor.c ---------- */
test("Cận cấp PM2.5 theo bảng (9.0/35.4/55.4/125.4/225.4)", () => {
  eq([9.0, 9.1, 35.4, 35.5, 55.4, 55.5, 125.4, 125.5, 225.4, 225.5].map((v) => levelOf("pm25", v)),
    [0, 1, 1, 2, 2, 3, 3, 4, 4, 5]);
});
test("Cận cấp CO2 (799/1000/1500/2000/5000)", () => {
  eq([799, 800, 1000, 1001, 1500, 1501, 2000, 2001, 5000, 5001].map((v) => levelOf("co2", v)),
    [0, 1, 1, 2, 2, 3, 3, 4, 4, 5]);
});
test("Cận cấp PM10", () => eq(BOUNDS.pm10, [54, 154, 254, 354, 424]));
test("levelOf không phải số -> -1", () => eq([levelOf("pm25", null), levelOf("temp", 30)], [-1, -1]));
test("Ngưỡng profile: bình thường từ cấp 3, trẻ em/hen suyễn PM2.5 từ vàng", () => {
  eq(triggerValue("binh_thuong", "pm25"), 35.4);
  eq(triggerValue("tre_em", "pm25"), 9.0);
  eq(triggerValue("tre_em", "co2"), 1000);
  eq(triggerValue("hen_suyen", "pm25"), 9.0);
  eq(triggerValue("hen_suyen", "co2"), 1000);
  eq(triggerValue("phong_hoc", "co2"), 1000);
  eq(triggerValue("nguoi_cao_tuoi", "co2"), 799);
});

/* ---------- Máy trạng thái cảnh báo ---------- */
const HI = { pm25: 60, pm10: 70, co2: 600 };     /* vượt 35.4 */
const LO = { pm25: 10, pm10: 20, co2: 600 };
const MID = { pm25: 33, pm10: 40, co2: 600 };    /* dưới 35.4 nhưng trên 35.4 x 0.9 = 31.9 */
test("Debounce: 2 phút vượt -> PENDING, phút thứ 3 -> ALERT", () => {
  const m = new AlertMachine();
  eq([m.step(HI, "binh_thuong", 0).alert, m.step(HI, "binh_thuong", 1).alert, m.step(HI, "binh_thuong", 2).alert],
    ["PENDING", "PENDING", "ALERT"]);
});
test("Debounce: dao động quanh ngưỡng không gây ALERT", () => {
  const m = new AlertMachine();
  const seq = [HI, HI, LO, HI, HI, LO, HI].map((v, i) => m.step(v, "binh_thuong", i).alert);
  ok(!seq.includes("ALERT"), "không được ALERT: " + seq.join(","));
});
test("Hysteresis: giữ ALERT khi ở giữa ngưỡng và ngưỡng - 10 %", () => {
  const m = new AlertMachine();
  for (let i = 0; i < 3; i++) m.step(HI, "binh_thuong", i);
  eq(m.step(MID, "binh_thuong", 3).alert, "ALERT");
  eq(m.step(LO, "binh_thuong", 4).alert, "NORMAL");
});
test("Cooldown 15 phút cho cùng nguyên nhân sau khi hết cảnh báo", () => {
  const m = new AlertMachine();
  for (let i = 0; i < 3; i++) m.step(HI, "binh_thuong", i);
  m.step(LO, "binh_thuong", 3);                        /* hết ALERT ở phút 3 -> cooldown tới 18 */
  const r = m.step(HI, "binh_thuong", 10);
  eq([r.alert, r.cooldown_left_min], ["COOLDOWN", 8]);
  eq(m.step(HI, "binh_thuong", 18).alert, "PENDING");  /* hết cooldown */
});
test("Cooldown không chặn nguyên nhân khác (CO2)", () => {
  const m = new AlertMachine();
  for (let i = 0; i < 3; i++) m.step(HI, "binh_thuong", i);
  m.step(LO, "binh_thuong", 3);
  eq(m.step({ pm25: 10, pm10: 20, co2: 1600 }, "binh_thuong", 5).alert, "PENDING");
});
test("Nút bấm: ALERT -> MUTED, chỉ có tác dụng khi ALERT", () => {
  const m = new AlertMachine();
  eq(m.mute(0), false);
  for (let i = 0; i < 3; i++) m.step(HI, "binh_thuong", i);
  eq(m.mute(3), true);
  eq(m.step(HI, "binh_thuong", 4).alert, "MUTED");
  eq(m.step(LO, "binh_thuong", 5).alert, "NORMAL");
});
test("Profile đổi ngưỡng: PM2.5 = 20 chỉ cảnh báo với hen_suyen", () => {
  const v = { pm25: 20, pm10: 30, co2: 600 };
  const a = new AlertMachine(), b = new AlertMachine();
  for (let i = 0; i < 3; i++) { a.step(v, "binh_thuong", i); b.step(v, "hen_suyen", i); }
  eq([a.state, b.state], ["NORMAL", "ALERT"]);
});
test("Lỗi cảm biến bụi (null) không gây cảnh báo PM", () => {
  const m = new AlertMachine();
  for (let i = 0; i < 4; i++) m.step({ pm25: null, pm10: null, co2: 600 }, "binh_thuong", i);
  eq(m.state, "NORMAL");
});

/* ---------- REST giống aq_api.c ---------- */
const T0 = Date.UTC(2026, 11, 16, 5, 0, 0);
function dev() { const d = new SimDevice({ seed: 3, startMs: T0 }); d.prefill(); return d; }
test("Lịch sử điền sẵn 1440 phút, kết thúc ở thời điểm hiện tại", () => {
  const d = dev();
  const [s, b] = d.apiGet("/api/history", "metric=pm25&hours=24");
  eq(s, 200);
  ok(b.points.length >= 1439 && b.points.length <= 1440, "số điểm " + b.points.length);
  eq(b.points[b.points.length - 1][0], T0 / 1000);
});
test("history: metric sai -> 400, hours 0/169/abc -> 400, hours 1 -> 60 điểm", () => {
  const d = dev();
  eq(d.apiGet("/api/history", "metric=xyz")[0], 400);
  eq(d.apiGet("/api/history", "metric=pm25&hours=0"), [400, { error: "hours phai 1..168" }]);
  eq(d.apiGet("/api/history", "metric=pm25&hours=169")[0], 400);
  eq(d.apiGet("/api/history", "metric=pm25&hours=abc")[0], 400);
  eq(d.apiGet("/api/history", "metric=co2&hours=1")[1].points.length, 60);
});
test("Ring lịch sử giữ tối đa 1440 phút", () => {
  const d = dev();
  for (let i = 0; i < 12 * 30; i++) d.tick();
  eq(d.hist.length, 1440);
});
test("profile: danh sách trắng 5 giá trị, sai -> 400", () => {
  const d = dev();
  eq(d.apiGet("/api/profile")[1], { profile: "binh_thuong", allowed: PROFILES });
  eq(d.apiPost("/api/profile", { profile: "hacker" }), [400, { error: "profile khong hop le" }]);
  eq(d.apiPost("/api/profile", { profile: "tre_em" }), [200, { profile: "tre_em", published: true }]);
  eq(d.apiGet("/api/profile")[1].profile, "tre_em");
});
test("Chống vòng lặp: bản retain trùng bị bỏ (UNCHANGED)", () => {
  const d = dev();
  const msg = { ts: 1, profile: "phong_hoc", source: "web" };
  eq(d.bus.publish("aq/config/profile", msg, true), "OK");
  eq(d.bus.publish("aq/config/profile", msg, true), "UNCHANGED");
});
test("Đường dẫn lạ -> 404", () => {
  const d = dev();
  eq(d.apiGet("/api/abc")[0], 404);
  eq(d.apiPost("/api/abc", {})[0], 404);
});
test("/api/latest có các topic chính", () => {
  const d = dev();
  d.tick();
  const t = d.apiGet("/api/latest")[1].topics;
  for (const k of ["aq/sensor/raw", "aq/sensor/minute", "aq/state", "aq/forecast", "aq/config/profile", "aq/ota/status", "aq/sys/airguard-e9"]) {
    ok(k in t, "thiếu " + k);
  }
});
test("OTA: POST /api/ota/check -> aq/ota/cmd -> aq/ota/status", () => {
  const d = dev();
  eq(d.apiPost("/api/ota/check")[1], { queued: true });
  eq(d.bus.latest("aq/ota/status").status, "up_to_date");
});

/* ---------- Kịch bản ---------- */
function runMinutes(d, n) { for (let i = 0; i < n * 12; i++) d.tick(); }
function settle(d) { runMinutes(d, 60); d.events.length = 0; d.alert.cooldown = {}; }
test("Nấu ăn: ALERT trong 15 phút và sự kiện nau_an", () => {
  const d = dev(); settle(d);
  d.startSource("nau_an");
  const seen = [];
  for (let m = 0; m < 15; m++) { runMinutes(d, 1); seen.push(d.bus.latest("aq/state").alert); }
  ok(seen.includes("ALERT"), "trạng thái: " + seen.join(","));
  ok(d.events.some((e) => e.cause === "nau_an"), "sự kiện: " + JSON.stringify(d.events.map((e) => e.cause)));
  eq(d.bus.latest("aq/state").worst, "pm25");
});
test("Đông người: CO2 cảnh báo và sự kiện dong_nguoi", () => {
  const d = dev(); settle(d);
  d.startSource("dong_nguoi");
  runMinutes(d, 20);
  const s = d.bus.latest("aq/state");
  ok(["ALERT", "PENDING"].includes(s.alert) && s.cause_metric === "co2", JSON.stringify(s));
  ok(d.events.some((e) => e.cause === "dong_nguoi"), JSON.stringify(d.events.map((e) => e.cause)));
});
test("Quét dọn: sự kiện bui_tho", () => {
  const d = dev(); settle(d);
  d.startSource("bui_tho");
  runMinutes(d, 8);
  ok(d.events.some((e) => e.cause === "bui_tho"), JSON.stringify(d.events.map((e) => e.cause)));
});
test("Đốt hương: sự kiện khoi_dot", () => {
  const d = dev(); settle(d);
  d.startSource("khoi_dot");
  runMinutes(d, 15);
  ok(d.events.some((e) => e.cause === "khoi_dot"), JSON.stringify(d.events.map((e) => e.cause)));
});
test("Mở cửa sổ sau khi đông người: CO2 giảm, hết cảnh báo", () => {
  const d = dev(); settle(d);
  d.startSource("dong_nguoi"); runMinutes(d, 20);
  d.env.stop("dong_nguoi"); d.setWindow(true); runMinutes(d, 25);
  const s = d.bus.latest("aq/state");
  ok(s.alert === "NORMAL" || s.alert === "COOLDOWN", JSON.stringify(s));
  ok(d.env.co2 < 700, "co2 " + d.env.co2);
});
test("Lỗi cảm biến PMS: pm = null, cờ pms_ok=false, sensor_fault", () => {
  const d = dev(); d.setPmsFault(true); runMinutes(d, 1);
  const r = d.bus.latest("aq/sensor/raw");
  eq([r.pm25, r.flags.pms_ok, d.bus.latest("aq/state").sensor_fault], [null, false, true]);
});
test("Nút trên thiết bị khi đang ALERT -> MUTED", () => {
  const d = dev(); settle(d);
  d.startSource("nau_an"); runMinutes(d, 12);
  eq(d.bus.latest("aq/state").alert, "ALERT");
  eq(d.pressButton(), true);
  eq(d.bus.latest("aq/state").alert, "MUTED");
});
test("Phản hồi sự kiện: đúng id -> 200, id lạ -> 404, body sai -> 400", () => {
  const d = dev(); settle(d);
  d.startSource("nau_an"); runMinutes(d, 10);
  const id = d.apiGet("/api/anomalies")[1].events[0].id;
  eq(d.apiPost("/api/anomalies/feedback", { id, correct: false }), [200, { ok: true }]);
  eq(d.apiGet("/api/anomalies")[1].events[0].feedback, false);
  eq(d.apiPost("/api/anomalies/feedback", { id: 9999, correct: true })[0], 404);
  eq(d.apiPost("/api/anomalies/feedback", { id: "x" })[0], 400);
});
test("Danh sách sự kiện giữ 16 cái gần nhất, mới nhất trước", () => {
  const d = dev();
  for (let i = 0; i < 20; i++) d.bus.publish("aq/anomaly", { ts: String(i), cause: "khong_ro" });
  const ev = d.apiGet("/api/anomalies")[1].events;
  eq([ev.length, ev[0].ts, ev[15].ts], [16, "19", "4"]);
});
test("Mô phỏng tất định với cùng seed", () => {
  const a = dev(), b = dev();
  runMinutes(a, 5); runMinutes(b, 5);
  eq(a.bus.latest("aq/sensor/raw"), b.bus.latest("aq/sensor/raw"));
});

const pass = results.filter((r) => r[0]).length;
document.getElementById("out").textContent =
  `RESULT ${pass}/${results.length}\n` + results.map(([p, n]) => `${p ? "PASS" : "FAIL"}  ${n}`).join("\n");
document.title = `RESULT ${pass}/${results.length}`;
