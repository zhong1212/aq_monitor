# AI_E9 - Kết quả xử lý anomaly V2

**Đã train/chấm 14 cấu hình, sửa component cảnh báo C và build lại ESP32-S3. Chưa có model mới đạt cổng chất lượng để thay AE V1.**

V2 dùng 8.000 normal proxy cân bằng theo 20 site, 2.000 mẫu dừng sớm nằm trong TRAIN, chia theo thời gian và purge 80 phút. Các nhãn hoạt động cũ được giữ nguyên để đối chiếu. Chọn theo calibration ở ngân sách tối đa 2% quiet bị flag; không chọn bằng test. V2.1 là vòng nghiên cứu tiếp theo đã khai báo trước các biến thể hướng tăng và masked prediction. Test/validation từng được xem ở V1 nên đây là benchmark dùng lại, không phải nghiệm thu độc lập mới.

| Cấu hình | Recall calibration yếu | F1 calibration yếu | KiB |
|---|---:|---:|---:|
| V1 AE INT8 frozen | 16,48% | 0,281 | 10,52 |
| Robust z-score V2 | 11,82% | 0,210 | 0,80 |
| Isolation Forest V2 | 4,67% | 0,089 | 2.131,40 |
| LOF V2 | 10,07% | 0,182 | 2.877,68 |
| One-Class SVM V2 | 10,21% | 0,184 | 161,90 |
| AE balanced 8 | 12,18% | 0,216 | 17,97 |
| AE bottleneck 3 | 7,80% | 0,144 | 12,70 |
| Denoising AE 4 | 14,22% | 0,247 | 16,96 |
| Denoising masked AE 8 | 12,18% | 0,216 | 17,97 |
| Weak MLP reference (supervised) | 15,90% | 0,273 | 4,16 |
| Positive deviation energy | 15,97% | 0,274 | 0,21 |
| V1 AE positive residual | 15,24% | 0,263 | 10,52 |
| Masked AE 2min upward | 8,24% | 0,151 | 17,97 |
| Masked AE 5min upward | 8,46% | 0,155 | 17,97 |

Weak MLP là đối chứng có giám sát, không tham gia xếp hạng không giám sát. Positive deviation energy là phép tính tham chiếu, KiB của JSON cấu hình, không phải mạng neural. File size/runtime khác nhau được ghi đầy đủ trong candidates_measured.csv.

## Quyết định sau thử nghiệm

Bản AE cũ vẫn dẫn đầu calibration khi cùng ngân sách quiet. Ngưỡng thử 0.09167528 cho recall test nhãn yếu 12,13%, so với 6,24% của cấu hình cũ. Tuy nhiên nó flag 12/198 quiet (6,06%) ở validation về sau, vượt cổng 2%. Vì vậy **không thay model hoặc ngưỡng active**. Ngưỡng active vẫn 0.27427977, model INT8 10.776 byte.

Không gộp số test 12,13% này thành thành tích đã nghiệm thu. Đây là sự đánh đổi của ngưỡng trên nhãn yếu. Không tự sửa nhãn hoặc bỏ các mẫu khó để tăng F1.

## Phần nhúng đã sửa và kiểm tra

- aq_alert_policy.c giữ cảnh báo mức PM2.5/PM10, CO2, nhiệt và nhiệt tăng nhanh độc lập với AE, dùng giới hạn do profile/team truyền vào.
- Hysteresis và số mẫu an toàn liên tiếp giúp tránh bật/tắt liên tục. Lỗi cảm biến hoặc timestamp lặp không tự xóa cảnh báo đã chốt.
- AE tạo context_warning riêng; lỗi model, NaN, warm-up, stale hoặc kết quả AI đến trễ không phủ quyết safety_alert.
- Kiểm từng kênh: PMS lỗi vẫn cảnh báo CO2/nhiệt hợp lệ; CO2 NaN vẫn giữ cảnh báo nhiệt hợp lệ. AI dùng timestamp nguồn thay vì thời gian nhận hàng đợi.
- 17 ca C biên dịch và chạy trên host đã đạt. Đây là kiểm chức năng, không phải recall cảm biến thật.
- Build ESP32-S3 đạt; RAM tĩnh linker 89,004 byte, flash linker 273,265 byte. Chưa flash/đo chip, Wi-Fi/TLS/OLED chưa bật trong benchmark.

## Đã rà soát và chuẩn bị sửa nhãn

Danh mục 3,330 cặp sự kiện-cảm biến từ 764 activity events, gồm train/validation và bằng chứng median/peak/delta trước-sau. Tất cả các cặp này có nhiều cảm biến cùng site; annotation nguồn không xác nhận tác động tới từng cảm biến. Không có nhãn pollution-event đã xác nhận được tự thêm.

`data/anomaly_v2/event_review_catalog.csv.gz`: danh mục đầy đủ. `review_starter.csv`: bản nhỏ để điền. `data/team_review/index.html`: 11 cửa sổ train có đồ thị/CSV. Điền nhãn riêng PM/CO2/heat/fault, start/end, reviewer và label_source; nhãn chưa rõ giữ unknown. Script validate_reviewed_events.py kiểm schema và biên thời gian, không tự gán normal từ ô trống.

Đây là đầu vào cần bổ sung trước khi có thể khẳng định chất lượng sự kiện: nhãn theo kênh đúng trên các khoảng tín hiệu, các đoạn normal liên tục có xác nhận, và một đợt dữ liệu mới để nghiệm thu. Lúc đó mới đo event precision/recall, báo nhầm/ngày và độ trễ sau debounce; số quiet windows hiện tại không quy thành báo nhầm/ngày.

## Chạy và ghép với team

```powershell
.\.venv\Scripts\python.exe scripts/train_anomaly_v2.py
.\.venv\Scripts\python.exe scripts/train_anomaly_v21.py
.\.venv\Scripts\python.exe scripts/benchmark_anomaly_v2.py
.\.venv\Scripts\python.exe scripts/verify_alert_policy.py
.\firmware\Build_AI_E9.ps1
```

Gọi aq_alert_step theo nhịp cảm biến (ví dụ 5 giây) và truyền AI.updated chỉ khi có kết quả phút mới, kèm source_monotonic_ms. Đọc safety_alert/context_warning/sensor_fault_bits/ai_degraded rồi gửi qua bus. Component không đọc sensor, không điều khiển GPIO/còi/OLED, không tự publish MQTT. RCA chỉ được kích hoạt khi có trigger; ví dụ replay đã bỏ ép RCA khi idle.

Tài liệu V1 vẫn là snapshot benchmark ban đầu. Báo cáo V2 này và firmware/release là trạng thái phần mềm mới nhất; model V1 active chưa đổi. Các ngưỡng số trong ca kiểm tra là fixture chức năng, không phải tiêu chuẩn sức khỏe.

Nguồn phương pháp: [DALTON metadata/annotation](https://github.com/prasenjit52282/dalton-dataset#attributes), [Keras normal reconstruction AE](https://keras.io/examples/timeseries/timeseries_anomaly_detection/), [scikit-learn chọn ngưỡng](https://scikit-learn.org/stable/modules/classification_threshold.html). Số liệu là kết quả thực thi trong AI_E9.
