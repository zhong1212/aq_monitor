# Người 3 - AI, model nhúng và chuẩn bị OTA

Phụ trách: Trần Bá Anh Hào. Thư mục này chứa phần AI_E9 để làm việc cùng repo nhóm; mã web, driver, deploy và hợp đồng topic của Người 4 được giữ nguyên.

## Trạng thái đã kiểm chứng

| Khối | Mô hình/triển khai | Kết quả và giới hạn |
|---|---|---|
| Dự báo | LightGBM giảm nhẹ, 4 ONNX cho PM2.5/CO2 +30/+60 phút | Thắng Persistence cả 4 đầu ra; chạy laptop/cloud. Chưa đo runtime trên Pi |
| Anomaly edge | Autoencoder V1 INT8, 10.776 byte | Đã chạy ESP32-S3; p95 315 us. Chất lượng sự kiện chưa đạt nghiệm thu |
| RCA edge | MLP INT8, 471 tham số, 3.088 byte | Đã chạy ESP32-S3; p95 75 us. Chỉ 3 nhóm có nhãn benchmark; confidence chưa hiệu chuẩn |
| Cảnh báo | Ngưỡng theo kênh độc lập AI, hai mức context, Energy dự phòng | 38 ca C host đạt. Profile AI nghiên cứu chưa được yêu cầu còi |
| OTA | Bundle, manifest, SHA-256, golden vectors, layout tham khảo | **Chưa có OTA C/esp_https_ota/LittleFS transaction/rollback chạy trên bo** |

Ba boot bo thật, 1.000 Invoke/model/boot, 20 golden vectors/model/boot: đầu ra khớp 0 LSB. Reference FC/Softmax + single-rounding, không gọi số này là tốc độ FC/Softmax ESP-NN. Benchmark chưa bật Wi-Fi/TLS/OLED/PSRAM và chưa đọc sensor trực tiếp. Hai model dùng chung arena tĩnh 64 KiB.

Chất lượng dự báo sau giảm nhẹ (MAE test):

| Đầu ra | Persistence | LightGBM |
|---|---:|---:|
| PM2.5 +30 phút, ug/m3 | 12,77 | 10,33 |
| PM2.5 +60 phút, ug/m3 | 17,28 | 13,94 |
| CO2 +30 phút, ppm | 50,64 | 45,21 |
| CO2 +60 phút, ppm | 72,56 | 61,48 |

AE active giữ ngưỡng 0,27427977: recall test trên nhãn hoạt động yếu 6,24%. Các ngưỡng nghiên cứu tăng recall nhưng chưa qua cổng quiet về sau; chưa chứng minh AE hơn Positive Energy hoặc đạt 1/3/5 báo nhầm/ngày. RCA student macro-F1 test 0,312. Không gọi các số nhãn hoạt động là recall nguy hiểm.

## Đọc code từ đâu

| Nhiệm vụ | File chính |
|---|---|
| Tải dữ liệu / chia thời gian / đặc trưng | `scripts/download_dalton.py`, `scripts/prepare_experiment.py` |
| So sánh ứng viên | `scripts/train_forecast_candidates.py`, `train_anomaly_candidates.py`, `train_rca_candidates.py` |
| Giảm nhẹ và xuất | `scripts/compress_forecast_selected.py`, `compress_selected.py`, `export_esp_assets.py` |
| Runtime dự báo dùng chung | `cloud/forecast_worker.py:ForecastRuntime` |
| Cầu nối MQTT đúng topic nhóm | `cloud/team_forecast_worker.py`, `cloud/team_contract.py` |
| RCA callable | `cloud/rca_runtime.py` |
| Đặc trưng / runtime ESP | `firmware/components/aq_ai/aq_features.c`, `aq_infer.cc`, `aq_runtime.cc` |
| Chính sách cảnh báo | `aq_alert_policy.c`, `aq_ai_levels.c`, `aq_score_calibration.c` trong component trên |
| Điểm bắt đầu firmware benchmark | `firmware/main/app_main.cc` |
| Kết quả thực nghiệm | `reports/`, `docs/AI_E9_Ket_qua_do_ESP32S3.md` |

[Học từ đầu và chuẩn bị thầy yêu cầu sửa code](docs/HOC_CODE_TU_DAU.md).

## Chạy nhanh, không cần broker hoặc tải DALTON

Python đã dùng: 3.12. Mọi lệnh dưới đây chạy trong thư mục `ai/`.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-forecast.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe cloud/team_forecast_worker.py --offline-replay data/replay/team_recorded_minute.jsonl --timezone Asia/Kolkata
```

Linux dùng `.venv/bin/python` thay cho `.venv\Scripts\python.exe`. Replay là 80 phút DALTON ghi sẵn; timestamp cũ và TTL đã hết là chủ ý. Lệnh trên không mở kết nối MQTT, không publish, không chấm lại MAE. Múi giờ `Asia/Kolkata` giữ cách tính giờ của benchmark. Thiết bị Việt Nam mặc định `Asia/Ho_Chi_Minh`, phải đánh giá bằng dữ liệu máy nhóm.

`requirements-forecast.txt` chỉ đủ chạy dự báo. Để train, nén, kiểm C/TFLite và xuất tài liệu, cài `requirements-lock.txt` (môi trường đầy đủ đã chạy trên laptop Windows).

## Ghép với MQTT hiện tại của repo

Hợp đồng gốc: [`../common/include/aq_topics.h`](../common/include/aq_topics.h) và [`../docs/mqtt_contract.md`](../docs/mqtt_contract.md).

Adapter mới nhận `aq/sensor/minute` với `ts` ISO có múi giờ và `flags.pms_ok/scd_ok`, chuyển sang dữ liệu nội bộ UNIX/`ok`, chạy model thật rồi phát `aq/forecast` QoS 1, **không retain**. Có Last Will `aq/sys/ai_service`. Dữ liệu lỗi/gap reset warm-up; timestamp lặp/cũ không được tính thêm. Cần 80 phút hợp lệ liên tục để runtime sẵn sàng.

```powershell
.\.venv\Scripts\python.exe cloud/team_forecast_worker.py --broker 127.0.0.1 --port 1883
```

LAN có xác thực: thêm `--username <ten>` và đặt mật khẩu bằng biến môi trường `AQ_MQTT_PASSWORD`; không đưa mật khẩu vào Git. Có `--tls-ca <tep-ca>` cho broker TLS. Đã kiểm codec + inference offline; chưa chạy thử kết nối broker/Pi/dashboard trong lần bàn giao này.

Model chỉ hồi quy điểm nên adapter không tạo `p_exceed` giả. Dashboard hiện xử lý trường thiếu bằng dấu trống. Adapter không phát `aq/state`, không điều khiển còi và không giả lập `aq/anomaly`.

`cloud/forecast_worker.py` giữ worker độc lập cũ với topic `aq/<device>/minute`; khi ghép repo nhóm dùng **team_forecast_worker.py**. `tools/fake_publisher.c` của nhóm phát cả forecast giả, nên không dùng bản tin forecast đó làm bằng chứng model thật.

File `../deploy/aq-ai.service` hiện trỏ tới chương trình C `build/bin/aq-ai`. Worker Python mới chưa được tự thay vào service đó. Cần chọn service khởi chạy khi tích hợp; phần đọc sensor/hiển thị vẫn thuộc thành viên phụ trách.

## Build và kiểm trên ESP

```powershell
.\firmware\Build_AI_E9.ps1
.\.venv\Scripts\python.exe scripts/capture_esp_benchmark.py --port COM5 --runs 3
```

Lệnh thứ hai chỉ reset/đọc firmware đã nạp, không ghi flash. Hướng dẫn nạp: [`firmware/README.md`](firmware/README.md). `firmware/release/` có binary benchmark đã đo, không phải firmware sản phẩm hoàn chỉnh. Khi ghép component, giữ cấu hình single-rounding/reference kernels trong CMake hoặc kiểm lại golden trước khi đổi runtime.

## Train lại và dữ liệu

Quy trình: **so sánh -> chọn bằng validation -> giảm nhẹ -> kiểm export/C -> đo chip**.

```powershell
.\Run_AI_E9.ps1 -Stage Download
.\Run_AI_E9.ps1 -Stage Compare
# Đọc bảng và quyết định trước bước nén
.\Run_AI_E9.ps1 -Stage Compress
.\Run_AI_E9.ps1 -Stage Verify
```

Download/Compare là pipeline đầy đủ, cần nhiều dung lượng/thời gian và tạo lại artifact trong thư mục AI. Không chạy lại toàn bộ chỉ để trình diễn một dự báo. Các model ứng viên chưa chọn có thể tái tạo bằng Compare; repo chỉ giữ model triển khai, teacher RCA và một số artifact nén/đối chứng cần thiết.

DALTON Processed commit `f3baa2536056c3a193de547d3797afdec62ecbaf`; split thời gian trong từng site, purge +60 phút và biên 15 phút. Nguồn đã nội suy/làm trơn upstream, không phải raw-online benchmark. Xem [`DATA_PROVENANCE.md`](DATA_PROVENANCE.md) và [`EXPERIMENT_PROTOCOL.md`](EXPERIMENT_PROTOCOL.md).

Raw DALTON, full training arrays, venv/cache và backup flash vẫn ở AI_E9 trên laptop; không đưa vào repo. Repo có replay/golden nhỏ cùng manifest tải lại. Báo cáo V1/V2/V3 là snapshot lịch sử; số đo chip mới nhất ở `reports/hardware/`. `README_AI_E9.md` giữ lịch sử gói cũ.
