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

Đã nạp bản kiểm tra AI lên ESP32-S3 COM5 và đo ba boot. P95: AE 315 µs, RCA 75 µs; golden error 0 LSB cả hai. Arena dùng lần lượt 1.996/924 byte trong vùng tĩnh chung 65.536 byte. Xem `reports/hardware/` và `docs/AI_E9_Ket_qua_do_ESP32S3.md`; đây là dữ liệu ghi sẵn, không phải sensor đang đo. Cấu hình đã kiểm: reference FC/Softmax cùng `TFLITE_SINGLE_ROUNDING=1` cho toàn TFLM/consumer, giữ trong CMakeLists.txt; model weights không đổi. Không dùng các số này để tuyên bố tốc độ ESP-NN FC/Softmax.

Đo lại firmware đang nạp (chỉ reset bo, không ghi flash): `.\.venv\Scripts\python.exe scripts/capture_esp_benchmark.py --port COM5 --runs 3` từ gốc AI_E9.

`BENCH` ghi bytes model, thời gian load, p50/p95/p99 Invoke sau warm-up, arena đã dùng/capacity, free/min-free SRAM nội, PSRAM free và sai số golden vector theo LSB. Hai model dùng chung arena 64 KiB, AI task phải tuần tự hóa việc load/infer.

Benchmark mặc định **không bật Wi-Fi/TLS/OLED**. Sau đó ghép component vào firmware thật, đo lại khi cả các phần đó và OTA chạy. Không dùng số desktop hay kích thước file để điền RAM chip.

## Giao tiếp

- V3: `aq_ai_result_t` có `positive_energy`/`energy_valid`; score này tính trước bước nạp AE nên AE lỗi vẫn có đường lưu ý dự phòng. Đưa score phút mới vào `aq_ai_levels_step`, kèm `source_ms` của phút cảm biến. Kết quả gồm level NONE/NOTICE/HIGH, source, degraded và alarm_request. Score ratio không phải xác suất.
- `aq_ai_levels_config_t` có hai ngưỡng cho AE/Energy, debounce, hysteresis và generation. Profile nghiên cứu đều có `alarm_profile_approved=false`: chỉ tạo thông tin UI; không yêu cầu còi. Energy fallback luôn degraded và không yêu cầu còi. Đường mức cao `aq_alert_step` chạy riêng, không chờ AI.
- `aq_score_calibration_observe` chỉ nhận giai đoạn normal được xác nhận, sensor hợp lệ và không safety_alert. Caller cấp ring + scratch riêng (khuyến nghị 4.320 mẫu phút đủ điều kiện, hai mảng float = 33,75 KiB trong PSRAM). `aq_score_calibration_propose` trả đề xuất luôn `approved=false`, không tự sửa ngưỡng/profile. Quantile không bảo đảm số đợt báo/ngày; vẫn cần nghiệm thu trên dữ liệu mới. Reset calibration khi chuyển chỗ đặt; tăng generation khi đổi profile để reset debounce. Benchmark chỉ dùng buffer fixture, chưa bật PSRAM.
- Đã đạt 18 ca C host cho policy và 20 ca cho levels/calibration; Energy C/Python 53 vector sai lệch tối đa 1,91e-6. Build thành công không phải đo chip; báo cáo ở `reports/anomaly_statistics/`.
- Mới: gọi `aq_alert_step` theo nhịp cảm biến với `aq_alert_config_t` do team/profile cấp, dùng thời gian monotonic. `safety_alert` từ mức cao và `context_warning` từ AI là hai trường riêng; AE không tắt cảnh báo mức cao. `sensor_fault_bits` và `ai_degraded` được chuyển tới bus để UI xử lý.
- Truyền `AI.updated` chỉ cho kết quả mới, `source_monotonic_ms` là thời điểm phút cảm biến đã được model chấm, không phải lúc nhận hàng đợi. Model stale/NaN/lỗi và timestamp lặp không được làm mất cảnh báo mức cao. Hysteresis và clear_samples phải chọn cùng profile. Các giá trị số trong benchmark/test chỉ là fixture chức năng.

- Người 2 đưa ring 80×6 float liên tục, đủ quality/timestamp. `aq_features_ae` và `aq_features_rca` tính đặc trưng; thứ tự sáu chỉ số ghi trong header.
- `aq_fast_check` xử lý ngưỡng theo từng cảm biến hợp lệ và trả bit trigger, không bật GPIO. Ngưỡng do config/profile của team cấp.
- Đọc `anomaly_config.json`: nếu kind=`reconstruction`, tính MSE giữa feature và output sau dequantize; nếu `distilled_score`, dùng output duy nhất. Không mặc định mọi model được chọn là AE.
- Với RCA, chuẩn hóa 21 feature theo mean/std, clip [-8,8], chạy model và chỉ sử dụng các lớp được khai báo supported. Confidence hiện là đầu ra chưa hiệu chuẩn, không phải độ chắc về nguyên nhân vật lý.
- Kiểm model/schema/size/hash và smoke test trước khi đổi model slot. Model bytes phải còn sống khi interpreter đang dùng. Thành phần này cần caller bảo vệ bằng khóa khi OTA chuyển slot.

## Giới hạn

`partitions_n16r8_ota.csv` là layout tham khảo để ghép firmware sản phẩm: hai slot app 6 MiB và vùng `models` 3,875 MiB dùng LittleFS (subtype data/spiffs). Benchmark hiện dùng single-app và chưa mount LittleFS. Khi tích hợp, chọn custom partition, bật rollback bootloader, dùng component LittleFS phù hợp và kiểm lại kích thước file/flash trước khi flash. Các thay đổi partition cần flash lại partition table theo quy trình của team.

Đã có số đo model trên bo trong `reports/hardware/`; `reports/firmware_build.json` chỉ ghi pha build. Model RCA thiếu nhãn cho lớp nào thì chưa hỗ trợ lớp đó. Phần OTA transaction/network và tải Wi-Fi/TLS/OLED của firmware nhóm vẫn phải tích hợp và kiểm thử riêng.
