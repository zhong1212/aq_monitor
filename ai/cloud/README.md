# Cloud/laptop runtime AI_E9

Không chạy Python trên ESP32. `forecast_worker.py` là worker MQTT riêng, nhận `aq/+/minute`, giữ 80 mốc liên tục và phát `aq/{device}/forecast`. Model đã được chọn/nén, không fit lại trong worker. Không dùng FastAPI hay SQLite.

```powershell
.\.venv\Scripts\python.exe cloud/forecast_worker.py --broker localhost --timezone Asia/Ho_Chi_Minh
```

Đây là lệnh thử với broker nội bộ. Tích hợp broker cloud có TLS/xác thực theo hạ tầng team trước khi triển khai. Worker hiện không ghi storage dài hạn hay gửi push; các dịch vụ đó thuộc bước tích hợp cloud/app.

Replay DALTON dùng `--timezone Asia/Kolkata` để giữ cách diễn giải timestamp và giờ sin/cos của benchmark. Thiết bị ở Việt Nam dùng giờ địa phương `Asia/Ho_Chi_Minh`, cần đánh giá lại trên dữ liệu máy nhóm. Không thay giờ UNIX bằng giờ máy tính khi replay. Dữ liệu lịch sử phát forecast đã hết TTL là điều bình thường; UI phải kiểm `valid_until`, kể cả message MQTT retained.

`rca_runtime.py` là callable cloud. Chỉ gọi với `active_alert=True` khi đã có bất thường/trigger thực sự; lúc idle trả `khong_ro`, confidence 0. Chặn các lớp chưa có đủ dữ liệu bằng mask, giữ evidence có đơn vị. Softmax/confidence hiện chưa hiệu chuẩn, không gọi là xác suất nguyên nhân vật lý chắc chắn.

Chạy `scripts/verify_cloud_export.py` để kiểm schema/finite trên fixture ghi nhận, không publish broker. `scripts/verify_selected_cloud_onnx.py` chấm parity ONNX/native trên 512 vector. Kết quả chất lượng vẫn lấy từ split đã khóa, không dùng smoke test thay MAE/F1.
