# AI_E9: project kiểm tra model trên ESP32-S3

Đây là project benchmark độc lập và component AI để ghép vào firmware nhóm. Không đọc cảm biến hay điều khiển OLED/còi. Không phải toàn bộ firmware sản phẩm.

Build dùng `MINIMAL_BUILD` để chỉ kéo các dependency cần thiết và tránh dòng lệnh link quá dài trên Windows, theo [ESP-IDF build system](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-guides/build-system.html). ESP-IDF 6.1.1 và ESP-NN 1.6.0 được ghi trong `dependencies.lock`. Board profile DevKitC-1 được override flash 16 MB; PSRAM chưa bật trong benchmark. Phải xác nhận biến thể bo trước khi flash.

## Chuẩn bị

1. Chạy so sánh ứng viên, xem bảng và quyết định chọn trước khi chạy nén.
2. Chạy `scripts/compress_selected.py`, `scripts/compress_forecast_selected.py` rồi `scripts/export_esp_assets.py`.
3. `main/model_assets.cc` chứa đúng byte `.tflite` đã xuất và 20 golden vectors. Bản file rời trong `models/edge_candidate` dành cho LittleFS khi tích hợp OTA.
4. Từ gốc AI_E9 chạy `.\firmware\Build_AI_E9.ps1` để dùng đúng venv và cache công cụ đã tải. Phiên bản TFLM được pin trong `main/idf_component.yml`; PlatformIO pin platform trong `platformio.ini`. Không flash ở bước build.
5. Khi có bo, xác nhận đúng biến thể flash/PSRAM, rồi chạy từ gốc AI_E9:

```powershell
$env:PLATFORMIO_CORE_DIR = Join-Path $PWD '.cache\platformio'
.\.venv\Scripts\python.exe -m platformio run --project-dir firmware -t upload --upload-port COMx
.\.venv\Scripts\python.exe -m platformio device monitor --port COMx
```

## Log cần thu

Bản benchmark trước đo Autoencoder p95 315 µs, dùng 1.996 byte arena và khớp golden vector với sai lệch 0 LSB. Xem [log đo cũ](../docs/AI_E9_Ket_qua_do_ESP32S3.md). Bản này giữ trọng số và cấu hình reference FC/Softmax với `TFLITE_SINGLE_ROUNDING=1`, chạy lại phép đo riêng khi flash benchmark mới.

Đo lại firmware đang nạp (chỉ reset bo, không ghi flash): `.\.venv\Scripts\python.exe scripts/capture_esp_benchmark.py --port COM5 --runs 3` từ gốc AI_E9.

`BENCH` ghi kích thước model, thời gian load, p50/p95/p99 Invoke, bộ nhớ arena và sai số golden vector. `[ai]` ghi điểm, ngưỡng và trạng thái sau mỗi tick 5 giây. `source=DALTON_PM25_SIM` là kịch bản bụi giả lập của chương trình thử.

Benchmark mặc định **không bật Wi-Fi/TLS/OLED**. Sau đó ghép component vào firmware thật, đo lại khi cả các phần đó và OTA chạy. Không dùng số desktop hay kích thước file để điền RAM chip.

## Giao tiếp

- Gọi `aq_fast_ai_step` với `aq_ai_score_features` mỗi 5 giây. `slot` tăng một đơn vị cho mỗi tick, dùng đồng hồ monotonic. Tại tick chia hết cho 12, truyền thêm trung bình của phút vừa kết thúc. Thứ tự dữ liệu là PM1, PM2.5, PM10, CO₂, nhiệt độ, độ ẩm.
- Bộ đệm giữ 80 phút và 12 mẫu gần nhất. `scored` cho biết có điểm hợp lệ. Cờ `minute_score` đánh dấu điểm ở mốc phút. Chỉ 3 mốc phút liên tiếp vượt P97 mới bật `XAC_NHAN`. Dùng `new_confirmation` để phát một sự kiện khi chuyển trạng thái.
- Khi phát lại dữ liệu ghi sẵn, `aq_fast_ai_seed` nạp bộ đệm 80 phút. Nếu ghép tiếp với máy đo thật, gọi `aq_fast_ai_step_guarded` với `allow_confirmation=false` trong 10 phút đầu của đoạn đo hợp lệ. Khi bật xác nhận, bộ đếm bắt đầu lại.
- Bộ đếm xác nhận dựa trên điểm của cửa sổ dữ liệu. Trong phép thử trên laptop, một đỉnh bụi mạnh dài 20 giây vẫn làm điểm vượt ngưỡng qua ba mốc phút. `XAC_NHAN` xác nhận điểm model cao qua ba mốc.
- `aq_alert_step` vẫn xử lý cảnh báo ngưỡng cứng theo cấu hình của nhóm. Nếu ghép kết quả AI vào `aq_alert_step`, dùng tick có `scored` và timestamp monotonic của mẫu. Đường báo ngưỡng cứng vẫn hoạt động khi AE lỗi.
- Giữ byte model còn sống khi interpreter đang dùng. Khi ghép OTA, khóa vùng nạp và suy luận, rồi kiểm manifest, hash và golden vector trước khi đổi model.

## Giới hạn

`partitions_n16r8_ota.csv` là layout tham khảo để ghép firmware sản phẩm: hai slot app 6 MiB và vùng `models` 3,875 MiB dùng LittleFS (subtype data/spiffs). Benchmark hiện dùng single-app và chưa mount LittleFS. Khi tích hợp, chọn custom partition, bật rollback bootloader, dùng component LittleFS phù hợp và kiểm lại kích thước file/flash trước khi flash. Các thay đổi partition cần flash lại partition table theo quy trình của team.

Manifest hiện mô tả gói model cục bộ. Phần tải qua mạng, LittleFS và rollback cần tích hợp riêng vào firmware sản phẩm.
