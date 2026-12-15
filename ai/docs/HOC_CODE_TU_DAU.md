# Học phần Người 3 từ đầu

Mục tiêu: tự giải thích đầu vào/đầu ra, chạy lại mô phỏng, sửa một tham số và giải thích tác động. Không cần thuộc toàn bộ thư viện.

## Lộ trình theo buổi

1. Luồng dữ liệu, sáu chỉ số, phút dữ liệu, forecast/anomaly/RCA khác nhau thế nào.
2. DALTON, time split, leakage, Persistence và cách đọc MAE.
3. Đọc `prepare_experiment.py:fcast`, lag/rolling/sin-cos; dự đoán độ lệch rồi cộng giá trị hiện tại trong `ForecastRuntime.predict`.
4. Đọc bảng 6 ứng viên; lý do chọn LightGBM; không chọn lại bằng test.
5. AE học tái tạo, MSE, ngưỡng/debounce; giới hạn nhãn yếu, precision/recall và Energy baseline.
6. Nén/INT8, scale/zero-point, ring 80x6, feature C khớp Python; đọc `aq_infer.cc` và `app_main.cc`.
7. MQTT/schema, lỗi sensor/gap/timestamp, ngưỡng độc lập, cảnh báo hai mức; không gọi confidence là xác suất nguyên nhân đã xác nhận.
8. OTA firmware và OTA model là hai đường; manifest/compatibility/staging/hash/smoke/commit/rollback. Phần này mới có chuẩn bị, chưa hoàn thiện trên bo.

Khảo sát sản phẩm và vỏ 3D thuộc vai trò rộng hơn trong ảnh phân công, chưa được triển khai trong thư mục AI này. Thiết kế vỏ phải chờ chốt bo/sensor, luồng khí, vị trí cổng và kích thước lắp.

## Bài 1: dữ liệu đi đâu?

Mỗi phút một hàng: `pm1, pm25, pm10, co2, temp, rh` + timestamp + cờ chất lượng. Dự báo hỏi tương lai; anomaly hỏi hiện tại có khác thói quen không; RCA chỉ phỏng đoán nguyên nhân khi đã có trigger. Ngưỡng cao chạy độc lập với AE.

Ví dụ giả định: PM2.5 hiện tại 20. Persistence dự báo +30 phút vẫn 20. Model dự báo 28. Nếu đo thật sau 30 phút là 30, sai số tuyệt đối lần lượt 10 và 2; nhiều mẫu lấy trung bình thành MAE. Một ví dụ tốt chưa chứng minh model tốt, cần bảng trên tập test theo thời gian.

## Bài thực hành đầu tiên, không train và không ghi flash

Từ thư mục `ai/`, dùng venv đã cài theo README:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe cloud/team_forecast_worker.py --offline-replay data/replay/team_recorded_minute.jsonl --timezone Asia/Kolkata
```

Đọc đầu ra: `horizon_min=[30,60]`, `pm25` hai số và `co2` hai số. `published=false` xác nhận không publish. Đây là replay lịch sử; không đem dự báo cũ áp vào không khí phòng hiện tại.

Mở `cloud/team_contract.py`, tìm `MinuteBuffer.push`:

- `delta <= 0`: timestamp lặp/cũ, không tăng số phút.
- `delta != 60`: bị hổng phút, xóa ring và warm-up lại.
- `deque(maxlen=80)`: đủ 80 phần tử thì phút mới đẩy phút cũ ra.

Đừng sửa `80` thành `10` để làm model chạy sớm: đặc trưng cần lịch sử, model đã train theo feature contract. Sửa một con số không đồng nghĩa thay đổi hợp lệ đầu vào model.

## Câu hỏi cần tự trả lời

1. Forecast khác anomaly thế nào? Tại sao máy vẫn phải cảnh báo khi AE lỗi?
2. Mảng `pm25=[a,b]` ứng với phút nào?
3. Thiếu một bản tin phút thì buffer phải làm gì?
4. Vì sao test code đạt không có nghĩa recall nguy hiểm đạt?
5. Vì sao không dùng thời gian inference laptop làm số đo ESP?

Sau khi trả lời được, buổi tiếp theo đọc từng dòng `fcast()` và tự tính lag/rolling trên một chuỗi nhỏ trước khi đọc LightGBM.
