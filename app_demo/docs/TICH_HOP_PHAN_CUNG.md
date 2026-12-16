# Chuyển app từ mô phỏng sang ESP32-S3 thật

App được viết để **không phải viết lại giao diện** khi có phần cứng. Mọi dữ liệu đi qua một lớp nguồn dữ liệu (backend) có 3 hàm `get(path)`, `post(path, body)`, `connect({onMessage, onLink})`:

| Backend | Tệp | Dùng khi |
|---|---|---|
| `SimBackend` | `js/backend/sim.js` → `js/sim/*` | Chưa có bo: thiết bị ảo chạy trong trình duyệt |
| `DeviceBackend` | `js/backend/device.js` | Có bo: gọi REST `/api/*` và WebSocket `/ws` của firmware |

`js/app.js` (giao diện) chỉ gọi 3 hàm trên nên giống hệt nhau ở hai chế độ. Thiết bị ảo bắt chước đúng đường dẫn, mã lỗi và dạng JSON của `aq_core/src/aq_api.c`. Phần kiểm thử `tests/tests.js` kiểm tra điều này.

## Đã kiểm chứng

- Chế độ thiết bị đã chạy với `aq_sim`, tức bản chạy trên laptop của chính `aq_core` (C) trong firmware: `make -C esp32_firmware/host_demo`, sau đó `python3 tools/dev_proxy.py --device http://127.0.0.1:8080`. App hiển thị số đo, cấp độ, cảnh báo, dự báo và sự kiện qua đường HTTP dự phòng (`/api/latest`).
- **Chưa chạy trên bo ESP32-S3 thật.**

## Ba cách nối với bo (theo thứ tự nên làm)

### 1. Thử nhanh không sửa firmware: chạy app trên laptop, chuyển `/api` sang bo

```bash
python3 tools/dev_proxy.py --device http://<IP của bo>
# điện thoại cùng Wi-Fi mở http://<IP laptop>:8000/
```

App tự nhận ra thiết bị thật (`GET /api/health` có `uptime_s`, không có `sim`). WebSocket không đi qua proxy, nên app dùng chế độ "HTTP dự phòng" (3 giây một lần).

### 2. Nạp app vào ESP32 (bản chính thức, có WebSocket)

Firmware hiện chỉ phục vụ 3 tệp: `/`, `/app.js`, `/vendor/chart.umd.min.js` (`aq_net/src/web_server.c`). Cần làm thêm:

1. Chép các tệp của app vào `esp32_firmware/components/aq_net/web/`, giữ nguyên cấu trúc thư mục `css/`, `js/`, `icons/`, `vendor/`.
2. Trong `web_assets.cmake` và `CMakeLists.txt`, thêm các tệp mới vào danh sách nhúng (`DEPENDS`).
3. Trong `web_server.c`, thay 3 handler cố định bằng một handler `/*` (GET) tra bảng `đường dẫn → mảng byte, Content-Type`. Nhớ `.js` → `text/javascript`, vì trình duyệt từ chối ES module nếu sai kiểu; `.css` → `text/css`; `.webmanifest` → `application/manifest+json`; `.svg` → `image/svg+xml`; `.png` → `image/png`.
4. Có thể bỏ thư mục `js/sim/` và `tests/` để tiết kiệm flash. Khi đó `main.js` không còn nạp được `SimBackend`: sửa `main.js` để chỉ tạo `DeviceBackend("")`.
5. Mở `http://<IP của bo>/` hoặc `http://airguard.local/` (mDNS). App tự dùng `DeviceBackend` vì `/api/health` trả về dữ liệu thật.

Dung lượng: phần web hiện tại khoảng 224 KB. App thêm khoảng 60 KB mã và CSS, chưa tính `js/sim/` và `tests/`. Cần build lại để xem phân vùng `factory` còn đủ chỗ (hiện dùng 29 % của 4 MB).

### 3. Mở từ xa qua QR trên Internet (GitHub Pages)

Trang GitHub Pages chạy `https`. Trình duyệt **chặn** trang `https` gọi tới `http://192.168.x.y` (mixed content), nên QR trên Pages chỉ dùng được cho mô phỏng. Muốn xem bo thật từ xa thì cần thêm một trong hai cách:

- Bo publish lên broker MQTT có cổng **WebSocket bảo mật (wss)**, rồi thêm `MqttBackend` cho app, subscribe `aq/#`. Cách này chỉ có dữ liệu realtime; lịch sử và sự kiện cần thêm topic hoặc máy chủ.
- Đặt một máy chủ trung gian có `https` (ví dụ máy chủ dự báo) và chuyển `/api/*` về bo.

## Những phần đang là mô phỏng và bản thật tương ứng

| Phần | Mô phỏng (`js/sim/`) | Bản thật |
|---|---|---|
| Số đo | `environment.js`: mô hình phòng bậc nhất, có nhiễu | PMS7003 + SCD41 (sensor_task) |
| Cấp độ, cảnh báo | `alert.js`: máy trạng thái theo tham số thiết kế (debounce 3 phút, cooldown 15 phút, hysteresis 10 %) | display_task |
| Dự báo | `ai.js`: ngoại suy xu hướng 10 phút (`forecast-sim`) | LightGBM ONNX trên máy chủ → `aq/forecast` |
| Bất thường, nguyên nhân | `ai.js`: luật trên mức tăng 3 phút (`anomaly-sim`) | AE INT8 + RCA INT8 trên ESP32-S3 → `aq/anomaly` |
| Nút bấm | nút "Nhấn nút trên thiết bị" | nút GPIO (display_task) |

Các ngưỡng, profile và tham số cảnh báo nằm ở một chỗ: `js/config.js`. Phải giữ đồng bộ với firmware.
