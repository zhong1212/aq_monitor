# Chạy dự báo

`team_forecast_worker.py` nhận dữ liệu phút ở `aq/sensor/minute`, chạy bốn model ONNX và gửi kết quả vào `aq/forecast`. Topic và payload theo [hợp đồng của nhóm](../../docs/mqtt_contract.md).

Từ thư mục `ai/`:

```powershell
.\.venv\Scripts\python.exe cloud/team_forecast_worker.py --broker 127.0.0.1 --port 1883
```

Cần 80 phút hợp lệ liên tục. Dữ liệu thiếu hoặc sensor báo lỗi thì buffer tích lũy lại. Phần này chạy trên máy tính, không chạy Python trên ESP.

Chạy thử bằng dữ liệu có sẵn, không dùng MQTT:

```powershell
.\.venv\Scripts\python.exe cloud/team_forecast_worker.py --offline-replay data/replay/team_recorded_minute.jsonl --timezone Asia/Kolkata
```

Replay DALTON dùng `Asia/Kolkata`; dữ liệu máy nhóm ở Việt Nam dùng mặc định `Asia/Ho_Chi_Minh`. Kết quả replay có thời gian cũ nên TTL đã hết hạn.

`forecast_worker.py` chứa `ForecastRuntime` và worker cũ với topic `aq/<device>/minute`. Khi nối theo topic chung thì dùng `team_forecast_worker.py`.

`rca_runtime.py` là phần gợi ý nguyên nhân. Chỉ gọi với `active_alert=True` khi đã có trigger; lúc bình thường trả `khong_ro`. Confidence chưa hiệu chuẩn và các lớp thiếu nhãn chưa được hỗ trợ đầy đủ.

Worker chưa lưu lịch sử hoặc gửi push. Kết nối broker/Pi/dashboard vẫn cần thử khi ghép hệ thống. Xem thêm [hướng dẫn chạy và ghép](../docs/chay_va_ghep_nhom.md).
