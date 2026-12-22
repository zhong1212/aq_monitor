# Phần AI

Dự báo PM2.5, CO2 sau 30 và 60 phút bằng LightGBM. ESP32-S3 dùng Autoencoder INT8 để theo dõi bất thường. Code train viết bằng Python, phần chạy trên bo viết bằng C/C++.

## Các thư mục

- `scripts/`: tải DALTON, xử lý dữ liệu, so sánh model, nén và xuất model.
- `cloud/`: chạy dự báo trên máy tính và gửi kết quả qua MQTT.
- `firmware/`: component Autoencoder và chương trình phát lại DALTON trên ESP32-S3.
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
### Autoencoder phát hiện bất thường

Ngưỡng đang cấu hình là **P97 = 0,07039236**, lấy từ điểm MSE của 564 cửa sổ yên tĩnh dùng để hiệu chỉnh trên DALTON. Model chấm mỗi **5 giây** khi đủ dữ liệu. Vượt ngưỡng một lần thì vào `THEO_DOI`. Ba mốc phút liên tiếp vượt ngưỡng thì vào `XAC_NHAN`. Luồng chạy hiện tại chỉ dùng Autoencoder để phát hiện bất thường. Mã và kết quả thử mô hình nguyên nhân vẫn có trong thư mục huấn luyện để tra cứu.

Bảng nén dưới đây là kết quả thử nghiệm trước đây ở **P99,5**, trên 1.764 cửa sổ có hoạt động và 199 cửa sổ yên tĩnh. Các số này ghi lại lúc so sánh ứng viên.

| Bước nén | Kích thước | Tham số | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|
| Teacher FP32 (60-256-128-16-128-256-60) | 398,3 KiB | 101.196 | 1,00 | 6,63% | 0,124 |
| Cắt tỉa 3 lần, giữ 60% nơ-ron | 42,7 KiB | 10.134 | 1,00 | 4,42% | 0,085 |
| Student 60-32-8-32-60, train từ đầu | 19,8 KiB | 4.484 | 1,00 | 6,24% | 0,117 |
| Student chưng cất (KD) FP32 | 19,8 KiB | 4.484 | 1,00 | 6,24% | 0,117 |
| **Student KD + INT8** | **10,5 KiB** | **4.484** | **1,00** | **6,24%** | **0,117** |

So với các model không giám sát khác (cùng dữ liệu, cùng cách đặt ngưỡng):

| Model | Kích thước | Recall test | F1 test |
|---|---:|---:|---:|
| Robust z-score | 0,8 KiB | 4,76% | 0,091 |
| Isolation Forest | 2.382 KiB | 1,19% | 0,024 |
| LOF | 1.440 KiB | 3,00% | 0,058 |
| One-Class SVM | 107 KiB | 0,00% | 0,000 |
| Autoencoder MLP | 396 KiB | 6,63% | 0,124 |

Đo trên ESP32-S3 (model INT8, 3 lần boot, mỗi lần 1.000 lần chạy):

| Chỉ số | Giá trị |
|---|---:|
| p50 / p95 thời gian chạy | 308 / 315 µs |
| Thời gian nạp model | 2.793 µs |
| RAM arena đã dùng | 1.996 / 65.536 byte |
| Sai lệch golden vector so với Python | 0 LSB |

Nén giảm kích thước từ 398 KiB còn 10,5 KiB (khoảng 38 lần), F1 giảm 0,007. Precision 1,00 nghĩa là không báo nhầm cửa sổ yên tĩnh nào. Recall thấp vì nhãn DALTON là nhãn yếu (cửa sổ 30 phút sau mỗi hoạt động), không phải mọi sự kiện ô nhiễm.



