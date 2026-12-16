# AirGuard-E9 – App giám sát chất lượng không khí (bản demo)

App web (PWA) của AirGuard-E9: xem số đo, cấp độ, cảnh báo, dự báo, sự kiện bất thường và đổi profile. **Hiện chạy ở chế độ MÔ PHỎNG**: một thiết bị ESP32-S3 ảo chạy ngay trong trình duyệt. Khi có bo, cùng giao diện này nối với firmware thật mà không phải viết lại (xem [docs/TICH_HOP_PHAN_CUNG.md](docs/TICH_HOP_PHAN_CUNG.md)).

## Mở app trên điện thoại

Quét mã QR:

<img src="docs/qr.png" width="220" alt="QR mở app">

hoặc mở: <https://qoquetoi666666.github.io/airguard-e9-app/>

Trên điện thoại có thể chọn "Thêm vào màn hình chính" để dùng như một app.

| Nơi | Vai trò |
|---|---|
| [zhong1212/aq_monitor](https://github.com/zhong1212/aq_monitor/tree/nguoi4/app-demo), nhánh `nguoi4/app-demo` | Mã nguồn trong repo nhóm |
| [Qoquetoi666666/airguard-e9-app](https://github.com/Qoquetoi666666/airguard-e9-app), nhánh `main` | Bản sao để chạy GitHub Pages (địa chỉ của QR) |

Hai nơi có cùng nội dung. Sửa ở một nơi thì đẩy lên cả hai:
`git push origin nguoi4/app-demo && git push pages nguoi4/app-demo:main`.
Dự phòng: <https://raw.githack.com/zhong1212/aq_monitor/nguoi4/app-demo/index.html> (lần đầu bấm "Open the page").

## Demo nhanh (tab "Mô phỏng")

1. Chọn tốc độ **x12** (1 phút mô phỏng = 5 giây) hoặc **x60**.
2. Bấm **Nấu ăn**. PM2.5 tăng; sau 3 phút vượt ngưỡng liên tục, trạng thái chuyển PENDING → ALERT. Tab Sự kiện có "Nấu ăn / chiên rán" kèm bằng chứng.
3. Bấm **Nhấn nút trên thiết bị** → MUTED; cùng nguyên nhân chờ 15 phút mới báo lại.
4. Vào **Cài đặt**, đổi profile sang *Hen suyễn*: ngưỡng PM2.5 hạ xuống cấp vàng và dự báo được đưa lên đầu trang.
5. Thử **Đông người** rồi **Mở cửa sổ**, **Quét dọn**, **Lỗi cảm biến bụi PMS**.

## Cái gì thật, cái gì mô phỏng

| | Trong app này |
|---|---|
| Theo thiết kế của nhóm | 6 cấp độ và ngưỡng (US EPA 2024 cho bụi, ngưỡng thực hành cho CO₂), ngưỡng theo 5 profile, máy trạng thái NORMAL → PENDING → ALERT → MUTED/COOLDOWN (debounce 3 phút, cooldown 15 phút, hysteresis 10 %), topic MQTT, REST API |
| Mô phỏng | Số đo cảm biến; dự báo `forecast-sim` (ngoại suy xu hướng); phát hiện bất thường `anomaly-sim` (luật đơn giản). **Không phải** mô hình AE/RCA/LightGBM của nhóm |
| Bản thật (khi nối bo) | Dữ liệu từ firmware ESP32-S3 qua `/api/*` và `/ws` |

## Cấu trúc

```
index.html, css/style.css     giao diện (điện thoại trước, máy tính sau)
js/app.js                     logic hiển thị, chỉ gọi backend.get/post/connect
js/config.js                  ngưỡng, profile, tham số cảnh báo (một chỗ duy nhất)
js/backend/device.js          ESP32-S3 thật: REST + WebSocket, HTTP dự phòng
js/backend/sim.js             thiết bị ảo, cùng giao diện
js/sim/                       mô hình phòng, máy trạng thái, "AI" mô phỏng, REST giống aq_api.c
sw.js, manifest.webmanifest   PWA (cài lên màn hình chính, mở được khi mạng chập chờn)
tests/                        31 kiểm thử chạy trong Chrome headless
tools/run_tests.py            chạy kiểm thử
tools/dev_proxy.py            chạy app trên laptop, nối với aq_sim hoặc bo thật
```

## Chạy trên máy

```bash
python3 -m http.server 8000           # mở http://localhost:8000/?src=sim
python3 tools/run_tests.py            # kiểm thử (cần Google Chrome hoặc Chromium)
python3 tools/dev_proxy.py --device http://127.0.0.1:8080   # nối với aq_sim (esp32_firmware/host_demo)
```

Tham số URL: `?src=sim` | `?src=device` | `?src=device&host=http://<IP>`; `?speed=1|12|60`.

## Trạng thái

- Kiểm thử: 31/31 đạt (`tools/run_tests.py`).
- Chế độ thiết bị đã chạy với `aq_sim` (bản laptop của `aq_core` trong firmware) qua `dev_proxy.py`: hiển thị đủ dữ liệu ở chế độ HTTP dự phòng.
- **Chưa chạy với bo ESP32-S3 thật.** Muốn nạp app vào firmware cần sửa `web_server.c` để phục vụ nhiều tệp (xem tài liệu tích hợp).

Thư viện: Chart.js 4.4.6 (giấy phép MIT), trong `vendor/`.
