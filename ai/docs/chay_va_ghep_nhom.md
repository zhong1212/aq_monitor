# Chạy và ghép phần AI

Các lệnh dưới đây chạy từ thư mục `ai/`. Dùng Python 3.12; Windows dùng `.venv\Scripts\python.exe`, Linux dùng `.venv/bin/python`.

## Chạy dự báo với dữ liệu có sẵn

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-forecast.txt
.\.venv\Scripts\python.exe cloud/team_forecast_worker.py --offline-replay data/replay/team_recorded_minute.jsonl --timezone Asia/Kolkata
```

File replay có 80 phút dữ liệu DALTON. Kết quả gồm PM2.5 và CO2 ở +30, +60 phút. Timestamp là thời gian của dữ liệu cũ nên `valid_until` cũng đã hết hạn. Khi chạy cách này chương trình chỉ in kết quả, không gửi MQTT.

DALTON dùng giờ Ấn Độ nên replay để `Asia/Kolkata`. Với dữ liệu máy nhóm ở Việt Nam, worker mặc định dùng `Asia/Ho_Chi_Minh`.

## Nối với broker của nhóm

```powershell
.\.venv\Scripts\python.exe cloud/team_forecast_worker.py --broker 127.0.0.1 --port 1883
```

Topic theo [hợp đồng chung](../../docs/mqtt_contract.md):

- Nhận `aq/sensor/minute`: `ts` dạng ISO có múi giờ, sáu chỉ số và `flags.pms_ok/scd_ok`.
- Phát `aq/forecast`: QoS 1, không retain.
- Trạng thái dịch vụ ở `aq/sys/ai_service`, có Last Will.

Worker cần 80 phút hợp lệ liên tục. Mất phút hoặc sensor báo lỗi thì tích lũy lại; bản tin trùng/cũ được bỏ qua. Hiện mới kiểm codec và dự báo offline, chưa test kết nối với Pi/dashboard.

Broker có mật khẩu: thêm `--username` và đặt biến môi trường `AQ_MQTT_PASSWORD`. Nếu dùng TLS thì thêm `--tls-ca` trỏ tới CA của broker.

`forecast_worker.py` là worker cũ dùng topic `aq/<device>/minute`. Bản ghép theo topic chung là `team_forecast_worker.py`. File `deploy/aq-ai.service` ở gốc repo vẫn trỏ tới chương trình C; chưa đổi service đó sang worker Python này.

Model đang dự báo giá trị, chưa có xác suất vượt ngưỡng đã hiệu chuẩn nên chưa gửi `p_exceed`. Worker cũng không phát trạng thái còi hay tạo sự kiện bất thường giả.

## Kiểm code và train lại

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Muốn chạy toàn bộ pipeline thì cài `requirements-lock.txt` thay cho bản requirements dự báo. Các bước:

```powershell
.\Run_AI_E9.ps1 -Stage Download
.\Run_AI_E9.ps1 -Stage Compare
# Xem các bảng *_candidates.csv và quyết định chọn trong reports trước khi nén
.\Run_AI_E9.ps1 -Stage Compress
.\Run_AI_E9.ps1 -Stage Verify
```

Download/Compare cần nhiều dung lượng và sẽ tạo lại dữ liệu/model. Chỉ demo dự báo thì dùng replay ở trên.

## Bản thử trên ESP32-S3

```powershell
.\firmware\Build_AI_E9.ps1
.\.venv\Scripts\python.exe scripts/capture_esp_benchmark.py --port COM5 --runs 3
```

Lệnh capture chỉ reset và đọc bo đã nạp. Cách nạp nằm trong [README firmware](../firmware/README.md).

Bản đã đo dùng reference FC/Softmax và `TFLITE_SINGLE_ROUNDING=1` để khớp đầu ra với laptop. Giữ cấu hình này trong CMake khi ghép, hoặc kiểm lại golden vectors nếu đổi kernel.

Chương trình kiểm 20 golden vector và đo Autoencoder sau 100 lượt làm nóng, mỗi lần đo có 1.000 lượt Invoke. Sau đó phát lại DALTON theo nhịp 5 giây, ghi `THEO_DOI` khi vượt P97 và `XAC_NHAN` ở mốc phút thứ ba liên tiếp vượt ngưỡng. Đây là firmware thử với dữ liệu ghi sẵn. Wi-Fi/TLS/OLED và PSRAM chưa bật.

## OTA

Hiện đã có file model rời, manifest, SHA-256, golden vectors và partition mẫu. Phần `esp_https_ota`, LittleFS staging và tự rollback chưa triển khai trên bo. Firmware hiện tại vẫn nạp qua USB, model được biên dịch cùng app.
