# Phần AI

Dự báo PM2.5, CO2 sau 30 và 60 phút bằng LightGBM. Trên ESP32-S3 dùng Autoencoder để phát hiện bất thường và MLP nhỏ để gợi ý nguyên nhân. Code train viết bằng Python, phần chạy trên bo viết bằng C/C++.

## Các thư mục

- `scripts/`: tải DALTON, xử lý dữ liệu, so sánh model, nén và xuất model.
- `cloud/`: chạy dự báo trên máy tính và gửi kết quả qua MQTT.
- `firmware/`: code thử hai model trên ESP32-S3.
- `models/`: model đã train và cấu hình đi kèm.
- `reports/`, `docs/`: bảng so sánh, kết quả đo và ghi chú.
- `data/replay/`: dữ liệu ngắn để chạy thử. Dữ liệu train đầy đủ không đưa lên Git.

## Chạy thử

Dùng Python 3.12, mở terminal trong thư mục `ai/`:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-forecast.txt
.\.venv\Scripts\python.exe cloud/team_forecast_worker.py --offline-replay data/replay/team_recorded_minute.jsonl --timezone Asia/Kolkata
```

Chương trình đọc 80 phút DALTON đã lưu và in dự báo, không cần broker. Mỗi mảng `pm25`, `co2` có hai số theo thứ tự +30, +60 phút. Đây là dữ liệu lịch sử, không phải dữ liệu đang đo trong phòng.

Kiểm tra schema và buffer:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Để train/nén lại thì cài `requirements-lock.txt`. Lệnh MQTT, train và build bo nằm trong [hướng dẫn chạy](docs/chay_va_ghep_nhom.md).

## Kết quả hiện tại

MAE trên tập test sau khi giảm nhẹ LightGBM:

| Dự báo | Giữ nguyên giá trị hiện tại | LightGBM |
|---|---:|---:|
| PM2.5 +30 phút (ug/m3) | 12,77 | 10,33 |
| PM2.5 +60 phút (ug/m3) | 17,28 | 13,94 |
| CO2 +30 phút (ppm) | 50,64 | 45,21 |
| CO2 +60 phút (ppm) | 72,56 | 61,48 |



## Việc còn lại

- Ghép dữ liệu cảm biến và phần hiển thị của nhóm, thử MQTT trên hệ thống chung.
- Hoàn thiện OTA firmware/model và rollback trên bo. Hiện mới có bundle, hash và cấu hình mẫu.
- Thu thêm dữ liệu máy nhóm để kiểm lại anomaly và nguyên nhân.

Nguồn dữ liệu: [DALTON](DATA_PROVENANCE.md). Chi tiết các lần thử ở [ghi chú thực nghiệm](docs/lich_su_thu_nghiem.md); cách chia tập ở [EXPERIMENT_PROTOCOL.md](EXPERIMENT_PROTOCOL.md).
