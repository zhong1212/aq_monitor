# AI_E9 - Đã nạp và đo trên ESP32-S3

**Firmware kiểm tra AI đã nạp qua COM5 và chạy thành công trên ESP32-S3 thật. Hai model giữ nguyên trọng số.**

## Phần cứng và phương pháp

- Nhận diện thực tế: ESP32-S3 QFN56 revision v0.2, flash 16 MB, embedded PSRAM 8 MB. CPU ghi trong log: 240 MHz.
- Sao lưu vùng flash 0x0..0x5ffff trước lần nạp đầu. Không erase toàn bộ flash, không ghi eFuse. Hash sau ghi của bootloader/partition/app đều được esptool xác nhận.
- Ba lần reset bo. Mỗi lần/model: 20 golden vectors, 100 warm-up, 1.000 Invoke được đo. Có 3.000 lần đo/model; 20 vector là cùng tập lặp lại, không phải 60 vector độc lập.
- Timing là aq_model_invoke INT8, gồm copy vào/ra và Invoke; không gồm load model, tính feature, đọc sensor, Wi-Fi/TLS/OLED.
- PSRAM chưa bật trong firmware benchmark; PSRAM free=0 không phải bo thiếu PSRAM. Wi-Fi/TLS/OLED chưa bật.

## Kết quả trực tiếp trên chip

| Model | File byte | p50 µs | p95 µs | p99 µs | Arena dùng byte | Sai lệch golden tối đa LSB |
|---|---:|---:|---:|---:|---:|---:|
| Autoencoder INT8 | 10776 | 308 | 315 | 315 | 1996 | 0 |
| MLP RCA INT8 | 3088 | 69 | 75 | 76 | 924 | 0 |

Các khoảng trên là min-max của thống kê từng boot, không phải khoảng tin cậy. Mỗi boot, cả hai model đều smoke_pass=1 với giới hạn sai lệch tối đa 2 LSB; RCA không đổi argmax trên 20 vector.

## RAM và phạm vi đo

- Hai model dùng **chung một arena tĩnh 65.536 byte**, nạp/chạy tuần tự. Arena-used là phần allocator sử dụng trong vùng đã dành; không được gọi arena-used là toàn bộ RAM của AI.
- Linker: RAM tĩnh 88,972 byte; flash 264,221 byte; firmware.bin 264,640 byte.
- Heap nội thấp nhất ghi tại các checkpoint benchmark: 317,156 byte. Đây không phải đo peak toàn hệ thống dưới Wi-Fi/TLS/OLED/OTA.
- Recorded DALTON replay trả err=0 cả ba lần; fixture PMS lỗi + CO2/nhiệt cao vẫn safety=1, ai_degraded=1. Đây là dữ liệu ghi sẵn và fixture chức năng, chưa phải cảm biến đang đo môi trường.

## Sai lệch số đã xử lý

Bản ESP-NN ban đầu: AE lệch tối đa 1 LSB, RCA 5 LSB, RCA không đạt giới hạn 2 LSB. Chỉ đổi Softmax rồi chỉ dùng reference FC/Softmax vẫn còn sai lệch. Không sửa golden hoặc hạ yêu cầu để coi là đạt.
Đã tái hiện scalar requantization trên 20 RCA inputs: single-rounding khớp hoàn toàn mọi FC intermediate của TensorFlow BUILTIN_REF; double-rounding làm khác 5 đầu ra tầng (tối đa 1 LSB ở FC), sau Softmax thành sai lệch 5 LSB ở output.
Cấu hình được giữ: TFLM reference FC/Softmax và TFLITE_SINGLE_ROUNDING=1 PUBLIC cho component cùng consumer. Trọng số/model/config active giữ nguyên. Kết quả runtime cuối cùng bên trên đã kiểm lại trên bo. Số đo này không được gắn nhãn là tốc độ FC/Softmax ESP-NN tối ưu.

## Tệp bằng chứng và chạy lại

- `reports/hardware/esp32s3_benchmark.csv` và `.json`: sáu dòng benchmark, ba boot × hai model.
- `reports/hardware/rounding_diagnosis.json`: kiểm số học trung gian; `flash_session.json`: hash/offset/backup.
- Raw UART logs: `logs\hardware\20261215_182224\boot_1.log`, `logs\hardware\20261215_182224\boot_2.log`, `logs\hardware\20261215_182224\boot_3.log`.
- `scripts/capture_esp_benchmark.py --port COM5 --runs 3`: reset và đo lại firmware đang nạp; script không ghi flash.
- Firmware hiện tại nằm trong `firmware/release/`. Model vẫn ở `models/edge_candidate/`.

## Trạng thái chất lượng giữ nguyên

Đã hoàn tất bước nạp/chạy/đo model thật. Chưa tích hợp sensor/OLED, Wi-Fi/TLS, LittleFS model slots hoặc OTA/rollback sản phẩm. Việc smoke test đạt chứng minh triển khai tính toán theo chuẩn kiểm, không chứng minh recall nguy hiểm, độ chính xác RCA hay mục tiêu 1/3/5 báo nhầm/ngày đã đạt. Các giới hạn chất lượng V3 tiếp tục áp dụng.

## SHA-256

Firmware: `de3997711ca0ed8a147b6d85f0815ac3daa1a2bd6cab9b00a509caf0e706066a`

anomaly_int8.tflite: `f075baa544a3a717744c8e94db207ab02835ef5dececd549ba29bcfeb2c51220`
rca_int8.tflite: `7b2838e7942e7c080108de9b0040427ab6666bd76baa60ef4dad8e208fe56b68`
