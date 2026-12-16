/*
 * config.js - Hằng số dùng chung cho giao diện và bộ mô phỏng.
 *
 * Nguồn:
 *  - 6 cấp độ và ngưỡng: báo cáo Nhóm 5 mục 4 (US EPA AQI 2024 cho bụi, ngưỡng
 *    thực hành cho CO2), trùng với PM_BOUNDS/CO2_BOUNDS trong
 *    aq_monitor/esp32_firmware/main/fake_sensor.c.
 *  - 5 profile: danh sách trắng trong aq_core/src/aq_validate.c.
 *  - Tham số cảnh báo (debounce 3 phút, cooldown 15 phút, hysteresis 10 %):
 *    tham số thiết kế của khối hiển thị – cảnh báo (display_task).
 * Đổi ngưỡng: chỉ sửa ở file này (NFR07).
 */

export const LEVELS = [
  { name: "Tốt",                 color: "#2e9e44" },
  { name: "Trung bình",          color: "#e6b800" },
  { name: "Kém (nhóm nhạy cảm)", color: "#f07f13" },
  { name: "Xấu",                 color: "#d62b2b" },
  { name: "Rất xấu",             color: "#7b3fa0" },
  { name: "Nguy hại",            color: "#7e1f2a" },
];

/* Cận trên của cấp 1..5; vượt cận cuối là cấp 6. */
export const BOUNDS = {
  pm25: [9.0, 35.4, 55.4, 125.4, 225.4],
  pm10: [54, 154, 254, 354, 424],
  co2:  [799, 1000, 1500, 2000, 5000],
};

export const METRICS = [
  { key: "pm25", label: "PM2.5",    unit: "µg/m³", dp: 1 },
  { key: "pm10", label: "PM10",     unit: "µg/m³", dp: 1 },
  { key: "co2",  label: "CO₂",      unit: "ppm",   dp: 0 },
  { key: "temp", label: "Nhiệt độ", unit: "°C",    dp: 1 },
  { key: "rh",   label: "Độ ẩm",    unit: "%RH",   dp: 1 },
];

/* Thứ tự giống aqv_profile_at() trong firmware. */
export const PROFILES = ["binh_thuong", "tre_em", "nguoi_cao_tuoi", "hen_suyen", "phong_hoc"];
export const PROFILE_VI = {
  binh_thuong: "Bình thường",
  tre_em: "Trẻ em / phụ nữ mang thai",
  nguoi_cao_tuoi: "Người cao tuổi",
  hen_suyen: "Hen suyễn / dị ứng",
  phong_hoc: "Phòng làm việc / lớp học",
};

/* Cấp bắt đầu cảnh báo theo profile (bảng "Năm profile và tác động").
 * Giá trị là cấp 1..6: vượt cận trên của cấp (giá trị - 1) thì tính là vượt ngưỡng. */
export const PROFILE_TRIGGER = {
  binh_thuong:    { pm25: 3, pm10: 3, co2: 3 },
  tre_em:         { pm25: 2, pm10: 2, co2: 3 },  /* từ vàng; CO2 từ 1000 ppm */
  nguoi_cao_tuoi: { pm25: 2, pm10: 2, co2: 2 },  /* từ vàng */
  hen_suyen:      { pm25: 2, pm10: 3, co2: 3 },  /* PM2.5 từ vàng */
  phong_hoc:      { pm25: 3, pm10: 3, co2: 3 },  /* tập trung CO2, nhắc mở cửa > 1000 ppm */
};

export const ALERT_PARAMS = { debounce_min: 3, cooldown_min: 15, hysteresis: 0.10 };

/* 7 mã nguyên nhân của hợp đồng MQTT (topic aq/anomaly). */
export const CAUSE_VI = {
  nau_an: "Nấu ăn / chiên rán",
  khoi_dot: "Khói, đốt hương / nến",
  dong_nguoi: "Đông người / thiếu thông gió",
  bui_tho: "Bụi thô, quét dọn",
  ngoai_troi: "Ô nhiễm từ ngoài trời",
  loi_cam_bien: "Lỗi cảm biến",
  khong_ro: "Không rõ",
};

export const ALERT_VI = {
  NORMAL: "Bình thường",
  PENDING: "Đang xác nhận",
  ALERT: "Đang cảnh báo",
  MUTED: "Đã tắt còi",
  COOLDOWN: "Chờ báo lại",
};

/** Cấp 0..5 của một chỉ số (-1 nếu chỉ số không có bảng cấp hoặc không phải số). */
export function levelOf(key, v) {
  const b = BOUNDS[key];
  if (!b || typeof v !== "number" || Number.isNaN(v)) return -1;
  const i = b.findIndex((x) => v <= x);
  return i === -1 ? 5 : i;
}

/** Giá trị ngưỡng vượt (lớn hơn giá trị này là vượt) của chỉ số theo profile. */
export function triggerValue(profile, key) {
  const rule = PROFILE_TRIGGER[profile] || PROFILE_TRIGGER.binh_thuong;
  const lv = rule[key];
  return BOUNDS[key][lv - 2];
}

export function rhLabel(v) { return v < 40 ? "Khô" : v > 60 ? "Ẩm" : "Dễ chịu"; }
