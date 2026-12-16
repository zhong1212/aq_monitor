/*
 * main.js - Chọn nguồn dữ liệu rồi khởi động giao diện.
 *
 *   ?src=sim                          mô phỏng trong trình duyệt
 *   ?src=device                       ESP32 cùng origin (trang do chính bo phục vụ)
 *   ?src=device&host=http://<IP>      ESP32 ở địa chỉ khác (trang phải là http)
 *   không có src                      trên GitHub Pages: mô phỏng;
 *                                     nơi khác: thử GET /api/health, có thiết bị thì dùng thiết bị
 *   ?speed=1|12|60                    tốc độ mô phỏng (mặc định 12: 1 phút = 5 giây)
 */
import { SimBackend } from "./backend/sim.js";
import { DeviceBackend } from "./backend/device.js";
import { startApp } from "./app.js";

async function looksLikeDevice() {
  if (/(github\.io|githack\.com)$/.test(location.hostname) || !location.protocol.startsWith("http")) return false;
  try {
    const ctl = new AbortController();
    const t = setTimeout(() => ctl.abort(), 1500);
    const r = await fetch("/api/health", { signal: ctl.signal, cache: "no-store" });
    clearTimeout(t);
    if (!r.ok) return false;
    const j = await r.json();
    return typeof j.uptime_s === "number" && !j.sim;
  } catch (_) {
    return false;
  }
}

async function pickBackend() {
  const q = new URLSearchParams(location.search);
  const src = q.get("src");
  const speed = [1, 12, 60].includes(+q.get("speed")) ? +q.get("speed") : 12;
  if (src === "device") return new DeviceBackend(q.get("host") || "");
  if (src !== "sim" && (await looksLikeDevice())) return new DeviceBackend("");
  return new SimBackend({ speed });
}

pickBackend().then((b) => { window.airguard = startApp(b); window.airguard.backend = b; });

if ("serviceWorker" in navigator && location.protocol === "https:") {
  navigator.serviceWorker.register("sw.js").catch(() => { /* không bắt buộc */ });
}
