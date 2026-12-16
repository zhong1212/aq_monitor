/*
 * app.js - Giao diện AirGuard-E9. Không biết dữ liệu đến từ đâu: mọi thứ đi qua
 * backend.get/post/connect (DeviceBackend = ESP32 thật, SimBackend = mô phỏng).
 * Logic hiển thị kế thừa từ aq_net/web/app.js của firmware.
 */
import {
  LEVELS, METRICS, PROFILE_VI, ALERT_VI, CAUSE_VI, ALERT_PARAMS,
  levelOf, rhLabel, triggerValue,
} from "./config.js";

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const METRIC_VI = { pm25: "PM2.5", pm10: "PM10", co2: "CO₂" };

const PROFILE_NOTE = {
  binh_thuong: "Cảnh báo từ cấp 3 (cam). Bố cục mặc định.",
  tre_em: "Cảnh báo sớm hơn một cấp (từ vàng); CO₂ từ 1000 ppm. Ít số liệu, nhấn màu.",
  nguoi_cao_tuoi: "Cảnh báo từ vàng. Chữ lớn.",
  hen_suyen: "PM2.5 cảnh báo từ vàng; dự báo hiện đầu tiên.",
  phong_hoc: "Tập trung CO₂, nhắc mở cửa khi trên 1000 ppm.",
};

export function startApp(backend) {
  const st = { raw: null, state: null, forecast: null, sys: {}, ota: null, profile: "binh_thuong", lastEvent: null, unseen: 0 };
  const isSim = backend.kind === "sim";

  /* ---------- Thanh trạng thái ---------- */
  function setLink(s) {
    const p = $("srcPill");
    if (s === "sim") { p.className = "pill sim"; p.textContent = "MÔ PHỎNG"; }
    else if (s === "ws") { p.className = "pill ok"; p.textContent = "ESP32 · WebSocket"; }
    else if (s === "poll") { p.className = "pill ok"; p.textContent = "ESP32 · HTTP dự phòng"; }
    else { p.className = "pill bad"; p.textContent = "ESP32 · mất kết nối"; }
  }
  async function health() {
    const r = await backend.get("/api/health");
    const b = $("brokerPill");
    if (r.ok) {
      b.className = "pill " + (r.body.broker ? "ok" : "bad");
      b.textContent = "MQTT";
      st.health = r.body;
      renderServices();
    } else { b.className = "pill bad"; }
  }

  /* ---------- Tổng quan ---------- */
  function visibleMetrics() {
    let ms = METRICS;
    if (st.profile === "tre_em") ms = METRICS.filter((m) => m.key === "pm25" || m.key === "co2");
    if (st.profile === "phong_hoc") ms = [METRICS[2], ...METRICS.filter((m) => m.key !== "co2")];
    return ms;
  }
  function renderCards() {
    const d = st.raw || {};
    const ms = visibleMetrics();
    $("cards").innerHTML = ms.map((m, i) => {
      const v = d[m.key];
      const lv = levelOf(m.key, v);
      const color = lv >= 0 ? LEVELS[lv].color : "#9aa7b4";
      let note = lv >= 0 ? LEVELS[lv].name : m.key === "rh" && typeof v === "number" ? rhLabel(v) : "";
      if (v === null && (m.key === "pm25" || m.key === "pm10")) note = "Lỗi cảm biến";
      const main = (st.profile === "phong_hoc" || st.profile === "tre_em") && i === 0 ? " main" : "";
      return `<div class="card${main}" style="border-top-color:${color}">
        <div class="k">${m.label}</div>
        <div class="v">${typeof v === "number" ? v.toFixed(m.dp) : "–"} <span class="u">${m.unit}</span></div>
        <div class="lv" style="color:${color}">${esc(note)}</div></div>`;
    }).join("");
  }
  function renderState() {
    const s = st.state;
    if (!s) return;
    const lv = Math.min(Math.max((s.level | 0) - 1, 0), 5);
    $("banner").style.background = LEVELS[lv].color;
    $("lvName").textContent = `Cấp ${lv + 1} · ${s.level_name || LEVELS[lv].name}`;
    $("lvWorst").textContent = s.worst ? `Chỉ số xấu nhất: ${METRIC_VI[s.worst] || s.worst}` : "";
    const a = s.alert || "—";
    let sub = "";
    if (a === "PENDING") sub = `${s.pending_min || "?"}/${ALERT_PARAMS.debounce_min} phút`;
    else if (a === "COOLDOWN") sub = `còn ${s.cooldown_left_min} phút`;
    else if ((a === "ALERT" || a === "MUTED") && s.cause_metric) sub = METRIC_VI[s.cause_metric] || s.cause_metric;
    $("lvAlert").className = "alert-chip " + a;
    $("lvAlert").innerHTML = `${esc(ALERT_VI[a] || a)}${sub ? `<small>${esc(sub)}</small>` : ""}`;
    renderAdvice();
  }
  function renderAdvice() {
    const s = st.state || {};
    const f = st.forecast;
    const recent = st.lastEvent && st.lastEvent.cause;
    let t = "";
    if (s.sensor_fault) t = "Cảm biến bụi báo lỗi: kiểm tra cảm biến PMS. Cảnh báo CO₂ vẫn hoạt động.";
    else if (["ALERT", "MUTED", "PENDING"].includes(s.alert)) {
      if (s.cause_metric === "co2") t = "Mở cửa sổ hoặc bật quạt thông gió; giảm số người trong phòng.";
      else if (recent === "nau_an") t = "Bật máy hút mùi, mở cửa bếp; bật máy lọc không khí.";
      else if (recent === "bui_tho") t = "Tạm dừng quét dọn; dùng máy hút bụi có lọc HEPA.";
      else if (recent === "ngoai_troi") t = "Đóng cửa sổ và bật máy lọc không khí.";
      else t = "Bật máy lọc không khí; hạn chế hoạt động gây bụi, khói.";
    } else if (f && f.p_exceed && f.p_exceed.pm25 >= 0.5) {
      t = "Cảnh báo sớm: PM2.5 có thể vượt ngưỡng trong 60 phút tới – nên chuẩn bị bật máy lọc.";
    } else if (f && f.p_exceed && f.p_exceed.co2 >= 0.5) {
      t = "Cảnh báo sớm: CO₂ có thể vượt ngưỡng trong 60 phút tới – nên mở cửa thông gió sớm.";
    } else if (st.state) {
      t = "Không khí trong ngưỡng an toàn theo profile hiện tại.";
    }
    $("advice").textContent = t ? "Gợi ý: " + t : "";
  }
  function renderForecast() {
    const f = st.forecast;
    if (!f) return;
    const h = f.horizon_min || [30, 60];
    const pct = (x) => (typeof x === "number" ? Math.round(x * 100) + "%" : "–");
    const cell = (v) => `<td>${v ?? "–"}</td>`;
    $("forecast").innerHTML = `<table><tr><th>Chỉ số</th>${h.map((m) => `<th>+${m} phút</th>`).join("")}<th>Khả năng vượt ngưỡng</th></tr>
      <tr><td>PM2.5</td>${(f.pm25 || []).map(cell).join("")}<td>${pct(f.p_exceed?.pm25)}</td></tr>
      <tr><td>CO₂</td>${(f.co2 || []).map(cell).join("")}<td>${pct(f.p_exceed?.co2)}</td></tr></table>
      <div class="muted">Mô hình: ${esc(f.model)}${f.model === "forecast-sim" ? " (ngoại suy xu hướng – mô phỏng)" : ""} · ${esc(String(f.ts).slice(11, 16))}</div>`;
    renderAdvice();
  }
  function renderServices() {
    const sv = Object.entries(st.sys).map(([k, v]) => `<span class="chip ${v === "online" ? "ok" : "bad"}">${esc(k)}</span>`).join("");
    const fl = st.raw && st.raw.flags ? Object.entries(st.raw.flags).map(([k, v]) => `<span class="chip ${v ? "ok" : "bad"}">${esc(k)}</span>`).join("") : "";
    const o = st.ota || {};
    const h = st.health || {};
    const up = typeof h.uptime_s === "number" ? `${Math.floor(h.uptime_s / 3600)} h ${Math.floor((h.uptime_s % 3600) / 60)} ph` : "–";
    $("services").innerHTML = `<div class="chips">${sv}${fl}</div>
      <div class="kv">
        <span>Mô hình AI</span><span>${esc(o.model || "–")} · ${esc(o.version || "")} (${esc(o.result || o.status || "")})</span>
        <span>Profile</span><span>${esc(PROFILE_VI[st.profile] || st.profile)}</span>
        <span>Thời gian chạy</span><span>${up}</span>
        <span>Lịch sử trong RAM</span><span>${h.hist_points ?? "–"} phút</span>
        <span>Bản tin trên bus</span><span>${h.bus_pub ?? "–"} (bỏ trùng ${h.bus_dup ?? "–"})</span>
      </div>`;
  }
  function applyProfileLayout() {
    document.body.classList.toggle("big", st.profile === "nguoi_cao_tuoi");
    $("fcBox").classList.toggle("first", st.profile === "hen_suyen");
    $("profileNote").textContent = PROFILE_NOTE[st.profile] || "";
    renderCards();
    renderServices();
  }

  /* ---------- Biểu đồ ---------- */
  const pad = (n) => String(n).padStart(2, "0");
  const hhmm = (sec) => { const d = new Date(sec * 1000); return `${pad(d.getHours())}:${pad(d.getMinutes())}`; };
  let chart = null, loadingHist = false;
  async function loadHistory() {
    if (loadingHist) return;
    loadingHist = true;
    const metric = $("metric").value, hours = $("hours").value;
    try {
      const r = await backend.get(`/api/history?metric=${metric}&hours=${hours}`);
      if (!r.ok) throw new Error(r.body?.error || r.status);
      const pts = r.body.points;
      const labels = pts.map(([t]) => hhmm(t));
      const series = pts.map(([, v]) => v);
      const fc = new Array(pts.length).fill(null);
      const f = st.forecast;
      if (f && Array.isArray(f[metric]) && pts.length) {
        const t0 = pts[pts.length - 1][0];
        fc[pts.length - 1] = series[series.length - 1];
        (f.horizon_min || [30, 60]).forEach((m, i) => { labels.push(hhmm(t0 + m * 60)); series.push(null); fc.push(f[metric][i]); });
      }
      const thr = ["pm25", "pm10", "co2"].includes(metric) ? triggerValue(st.profile, metric) : null;
      drawChart(labels, series, fc, thr, metric);
      $("histInfo").textContent = `${pts.length} điểm`;
    } catch (e) {
      $("histInfo").textContent = "Không tải được lịch sử: " + e.message;
    } finally { loadingHist = false; }
  }
  function drawChart(labels, series, fc, thr, metric) {
    if (typeof Chart === "undefined") return;
    const label = METRICS.find((m) => m.key === metric)?.label || metric;
    const ds = [
      { label, data: series, borderColor: "#003466", pointRadius: 0, borderWidth: 2, spanGaps: false },
      { label: "Dự báo", data: fc, borderColor: "#c01f32", borderDash: [6, 4], pointRadius: 3, borderWidth: 2, spanGaps: true },
    ];
    if (thr !== null) ds.push({ label: "Ngưỡng cảnh báo", data: labels.map(() => thr), borderColor: "#f07f13", borderWidth: 1, pointRadius: 0, borderDash: [2, 3] });
    const data = { labels, datasets: ds };
    if (chart) { chart.data = data; chart.update("none"); return; }
    chart = new Chart($("chart"), {
      type: "line", data,
      options: {
        animation: false, maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
        plugins: { legend: { labels: { boxWidth: 14 } } },
        scales: { x: { ticks: { maxTicksLimit: 6, maxRotation: 0 } } },
      },
    });
  }

  /* ---------- Sự kiện ---------- */
  async function loadEvents() {
    const r = await backend.get("/api/anomalies?limit=50");
    const evs = r.ok ? r.body.events || [] : [];
    if (!evs.length) { $("events").innerHTML = "Chưa có sự kiện."; return; }
    st.lastEvent = evs[0];
    $("events").innerHTML = evs.map((e) => `<div class="ev">
      <div class="ev-h"><b>${esc(e.cause_vi || CAUSE_VI[e.cause] || e.cause)}</b><span class="muted">${esc(String(e.ts).replace("T", " ").slice(5, 16))}</span></div>
      <div class="muted">${esc(e.cause)} · điểm ${Number(e.score).toFixed(2)} · tin cậy ${Math.round(e.confidence * 100)}% · ${esc(e.model)}</div>
      <ul>${(e.evidence || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>
      <div class="fb">Đúng nguyên nhân?
        <button data-id="${e.id}" data-ok="1" class="${e.feedback === true ? "on" : ""}">Đúng</button>
        <button data-id="${e.id}" data-ok="0" class="${e.feedback === false ? "on" : ""}">Sai</button></div></div>`).join("");
  }
  $("events").addEventListener("click", async (ev) => {
    const b = ev.target.closest("button[data-id]");
    if (!b) return;
    await backend.post("/api/anomalies/feedback", { id: +b.dataset.id, correct: b.dataset.ok === "1" });
    loadEvents();
  });

  /* ---------- Cài đặt ---------- */
  async function loadProfile() {
    const r = await backend.get("/api/profile");
    if (!r.ok) return;
    st.profile = r.body.profile;
    $("profile").innerHTML = r.body.allowed.map((p) => `<option value="${esc(p)}" ${p === r.body.profile ? "selected" : ""}>${esc(PROFILE_VI[p] || p)}</option>`).join("");
    applyProfileLayout();
  }
  $("saveProfile").onclick = async () => {
    const r = await backend.post("/api/profile", { profile: $("profile").value });
    $("profileMsg").textContent = r.ok ? `Đã publish aq/config/profile = ${r.body.profile} (retain)` : `Lỗi: ${r.body?.error}`;
  };
  $("otaCheck").onclick = async () => {
    const r = await backend.post("/api/ota/check");
    $("otaMsg").textContent = r.ok ? "Đã gửi lệnh tới ota_task (aq/ota/cmd)" : "Không gửi được lệnh";
  };
  const base = location.href.split(/[?#]/)[0];
  $("appUrl").textContent = base;
  $("srcInfo").innerHTML = `Đang dùng: <b>${esc(backend.label)}</b>`;
  $("useDevice").onclick = () => {
    const h = $("hostIn").value.trim();
    location.href = `${base}?src=device${h ? "&host=" + encodeURIComponent(h) : ""}`;
  };
  $("useSim").onclick = () => { location.href = `${base}?src=sim`; };
  $("qrBtn").onclick = () => { $("qrModal").hidden = false; };
  $("qrClose").onclick = () => { $("qrModal").hidden = true; };
  $("qrModal").onclick = (e) => { if (e.target.id === "qrModal") $("qrModal").hidden = true; };

  /* ---------- Bản tin realtime ---------- */
  function log(topic, data) {
    const el = $("log");
    const line = document.createElement("div");
    line.textContent = `${new Date().toLocaleTimeString()}  ${topic}  ${JSON.stringify(data)}`;
    el.prepend(line);
    while (el.childNodes.length > 60) el.lastChild.remove();
  }
  let histTimer = null;
  function onMessage(topic, data) {
    log(topic, data);
    if (topic === "aq/sensor/raw" || (topic === "aq/sensor/minute" && !st.raw)) {
      st.raw = data; renderCards();
      if (isSim) $("simClock").textContent = "giờ mô phỏng " + String(data.ts).slice(11, 19);
    }
    if (topic === "aq/sensor/minute" && $("bieu-do").classList.contains("active")) {
      clearTimeout(histTimer); histTimer = setTimeout(loadHistory, 300);
    } else if (topic === "aq/state") {
      const prev = st.state && st.state.alert;
      st.state = data; renderState();
      if (data.alert === "ALERT" && prev !== "ALERT") onAlertStart();
    } else if (topic === "aq/forecast") { st.forecast = data; renderForecast(); }
    else if (topic === "aq/anomaly") {
      st.lastEvent = data;
      if (!$("bat-thuong").classList.contains("active")) { st.unseen += 1; $("evBadge").textContent = st.unseen; $("evBadge").hidden = false; }
      loadEvents(); renderAdvice();
    } else if (topic === "aq/ota/status") { st.ota = data; renderServices(); }
    else if (topic === "aq/config/profile") {
      if (data.profile && data.profile !== st.profile) { st.profile = data.profile; $("profile").value = data.profile; applyProfileLayout(); }
    } else if (topic.startsWith("aq/sys/")) { st.sys[topic.slice(7)] = data.status || data; renderServices(); }
  }

  /* Còi ảo: chỉ khi người dùng bật ở tab Mô phỏng (trình duyệt cần thao tác trước khi phát âm). */
  let audio = null;
  function onAlertStart() {
    if (!$("tgSound").checked) return;
    try {
      audio = audio || new (window.AudioContext || window.webkitAudioContext)();
      [0, 0.35, 0.7].forEach((t) => {
        const o = audio.createOscillator(), g = audio.createGain();
        o.frequency.value = 2300; g.gain.value = 0.08;
        o.connect(g); g.connect(audio.destination);
        o.start(audio.currentTime + t); o.stop(audio.currentTime + t + 0.2);
      });
    } catch (_) { /* không có âm thanh */ }
    if (navigator.vibrate) navigator.vibrate([200, 120, 200]);
  }

  /* ---------- Tab Mô phỏng ---------- */
  if (isSim) {
    $("simStrip").hidden = false;
    $("simTabBtn").hidden = false;
    const dev = backend.dev;
    const markSpeed = () => {
      document.querySelectorAll("#speedSeg button").forEach((b) => b.classList.toggle("on", +b.dataset.x === backend.speed));
      $("simSpeed").textContent = `x${backend.speed}`;
    };
    document.querySelectorAll("#speedSeg button").forEach((b) => (b.onclick = () => { backend.setSpeed(+b.dataset.x); markSpeed(); }));
    markSpeed();
    const showActive = () => {
      const a = dev.env.active;
      document.querySelectorAll(".sc").forEach((b) => b.classList.toggle("running", a.some((s) => s.kind === b.dataset.src)));
      $("simActive").textContent = a.length ? "Đang diễn ra: " + a.map((s) => `${s.kind} (còn ${Math.ceil(s.left / 60)} phút)`).join(", ") : "";
    };
    setInterval(showActive, 1000);
    document.querySelectorAll(".sc").forEach((b) => (b.onclick = () => {
      dev.startSource(b.dataset.src); showActive();
      $("simMsg").textContent = `Đã tạo tình huống "${b.textContent.trim()}". Cảnh báo cần vượt ngưỡng liên tục ${ALERT_PARAMS.debounce_min} phút.`;
    }));
    $("tgWindow").onchange = (e) => dev.setWindow(e.target.checked);
    $("tgOutdoor").onchange = (e) => dev.setOutdoor(e.target.checked);
    $("tgFault").onchange = (e) => dev.setPmsFault(e.target.checked);
    $("tgSound").onchange = (e) => { if (e.target.checked) onAlertStart(); };
    $("btnPress").onclick = () => {
      $("simMsg").textContent = dev.pressButton() ? "Đã tắt còi (MUTED). Cùng nguyên nhân chờ 15 phút mới báo lại." : "Nút chỉ có tác dụng khi đang cảnh báo (ALERT).";
    };
    $("btnReset").onclick = () => {
      dev.reset();
      ["tgWindow", "tgOutdoor", "tgFault"].forEach((id) => { $(id).checked = false; });
      st.raw = null; st.state = null; st.forecast = null; st.lastEvent = null;
      for (const [t, d] of Object.entries(dev.bus.snapshot())) onMessage(t, d);
      loadEvents(); loadProfile();
      $("simMsg").textContent = "Đã đặt lại thiết bị ảo (lịch sử 24 h mới).";
    };
  }

  /* ---------- Tabs ---------- */
  function showTab(tab) {
    const b = document.querySelector(`nav button[data-tab="${tab}"]`);
    if (!b || b.hidden) return;
    document.querySelectorAll("nav button, section").forEach((x) => x.classList.remove("active"));
    b.classList.add("active");
    $(tab).classList.add("active");
    if (tab === "bieu-do") loadHistory();
    if (tab === "bat-thuong") { loadEvents(); st.unseen = 0; $("evBadge").hidden = true; }
    window.scrollTo(0, 0);
  }
  document.querySelectorAll("nav button").forEach((b) => (b.onclick = () => { history.replaceState(null, "", location.search + "#" + b.dataset.tab); showTab(b.dataset.tab); }));
  $("metric").onchange = loadHistory;
  $("hours").onchange = loadHistory;

  renderCards();
  loadProfile();
  loadEvents();
  health();
  setInterval(health, 5000);
  backend.connect({ onMessage, onLink: setLink });
  if (location.hash) showTab(location.hash.slice(1));
  return { state: st, showTab };
}
