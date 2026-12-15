# Ghi chú các lần thử

Ghi lại các lần so sánh, nén và đo model. Đường dẫn trong phần mô tả tính từ thư mục `ai/`. Một số dữ liệu lớn chỉ giữ trên laptop.

**V4 - đã nạp và đo bo thật:** ESP32-S3 revision v0.2 trên COM5, flash 16 MB/PSRAM 8 MB, CPU 240 MHz. Hai model qua 20 golden vectors mỗi lần trong 3 boot, sai lệch 0 LSB; 1.000 Invoke/model/boot cho p95 AE **315 µs**, RCA **75 µs**. Đã đồng bộ single-rounding với TensorFlow và dùng reference FC/Softmax. Đây là benchmark chưa bật Wi-Fi/TLS/OLED/PSRAM, chưa đọc sensor thật. Chất lượng ML và giới hạn nghiệm thu V3 giữ nguyên. Xem [kết quả đo chip](AI_E9_Ket_qua_do_ESP32S3.md), [CSV](../reports/hardware/esp32s3_benchmark.csv) và [log/metadata](../reports/hardware/esp32s3_benchmark.json).

Quy trình bắt buộc: **so sánh ứng viên → chọn bằng validation → giảm nhẹ teacher đã chọn → chuẩn bị nhúng ESP32-S3**. Không chốt trước LightGBM/Autoencoder chỉ để khớp kiến trúc tham khảo.

Đã chạy đủ **6 forecast + 6 anomaly** và 5 mốc RCA. Xem [kết quả và giới hạn](../reports/RESULTS.md). LightGBM dự báo thắng validation và sau nén vẫn thắng Persistence cả bốn đầu ra. AE INT8 10.776 byte và RCA INT8 3.088 byte đã xuất; **anomaly/RCA vẫn cần dữ liệu sự kiện máy nhóm để đạt nghiệm thu**, không coi nhãn hoạt động DALTON là ground truth đầy đủ.

**Cập nhật V3 (thống kê):** giữ AE V1 INT8 và ngưỡng active. Đã bootstrap ghép cặp theo site, tách hoạt động, vẽ đường 1/2/5/10%, chấm 189.846 phút liên tục và bổ sung hai mức AI/Positive Energy dự phòng/đề xuất ngưỡng cá nhân bằng C. **38 ca C host đạt**, build ESP32-S3 thành công. Chưa đủ bằng chứng AE hơn Energy hoặc hai cách tương đương; chưa chứng minh mục tiêu 1/3/5 báo nhầm/ngày. Xem [kết quả V3](../reports/anomaly_statistics/RESULTS_V3.md), [PDF V3](AI_E9_Thong_ke_Canh_bao_V3.pdf) và [quyết định phát hành](../reports/anomaly_statistics/release_decision_v3.json). Profile nghiên cứu chưa bật quyền yêu cầu còi từ AI; đường ngưỡng cao chạy độc lập.

**Lịch sử V2:** đã chạy thêm 14 cấu hình/score, gồm AE thường/tiny/denoising/masked và các baseline. Không AE mới nào thắng V1 tại calibration đã chọn; hạ ngưỡng tăng recall test yếu lên 12,13% nhưng vượt quiet budget ở validation về sau nên không promote. Xem [kết quả V2](../reports/anomaly_v21/RESULTS_V2.md) và [PDF V2](AI_E9_Anomaly_V2_Ket_qua.pdf). Tài liệu V1/V2 giữ làm snapshot; V3 giữ kết quả thống kê/policy; V4 bổ sung kiểm và đo trên bo và `firmware/release/` chứa binary mới nhất.

Danh mục 3.330 cặp activity-sensor để rà nhãn nằm trong `data/anomaly_v2/`. Đó là bằng chứng trước/sau và ô nhãn chưa xác nhận, không phải 3.330 nhãn ground truth. Script V2 hiện vẫn chấm các nhãn yếu cũ để đối chiếu, chưa được mô tả là đã train trên nhãn sự kiện thật.

## Cấu trúc

- `data/dalton`: toàn bộ CSV official Processed tải từ DALTON, nén lossless, hash Git LFS, annotation, metadata và bản tổng hợp phút.
- `data/experiment`: split/origins đã khóa, feature/sequence arrays dùng chung giữa ứng viên và golden feature rings.
- `reports/anomaly_statistics`: bảng bootstrap/nhóm hoạt động/đường recall, 40.000 frame score có nhãn/site/hoạt động; ô weak_target trống là chưa có nhãn, không phải normal.
- `data/anomaly_continuous`: 189.846 bản ghi liên tục đã chấm, protocol và kiểm parity feature; nguồn cho đánh giá đợt cảnh báo.
- `scripts`: download, prepare, train/compare, select, compress, export, benchmark và kiểm tra C/Python.
- `models/stage1_candidates`: các ứng viên chưa nén; `models/cloud_selected`: bản cloud sau lựa chọn; `models/stage3_compression`: ablation nén; `models/edge_candidate`: TFLite INT8, config, golden vectors và manifest.
- `reports`, `logs`: CSV/JSON số đo, quyết định và log thực thi.
- `firmware`: project ESP-IDF/PlatformIO và component AI. Không sửa driver/còi/OLED của các thành viên khác.
- `cloud`: callable inference/RCA và worker MQTT, không FastAPI/SQLite.
- `docs`, `docs_source`: slide/báo cáo và mã tạo tài liệu.

## Chạy lại

Môi trường Python 3.12 được lưu trong `.venv`. `requirements-lock.txt` pin các thư viện. Khi chuyển máy, tạo venv mới và cài lock file.

```powershell
.\Run_AI_E9.ps1 -Stage Download
.\Run_AI_E9.ps1 -Stage Compare
# Xem reports/*_candidates.csv và *_selection.json trước khi tiếp tục
.\Run_AI_E9.ps1 -Stage Compress
.\Run_AI_E9.ps1 -Stage Verify
.\Run_AI_E9.ps1 -Stage ESPAssets
.\Run_AI_E9.ps1 -Stage Statistics
```

Các lệnh Python tương ứng cũng chạy độc lập, ví dụ `.\.venv\Scripts\python.exe scripts/train_forecast_candidates.py`.

## Các ứng viên được đo

Forecast: Persistence, Ridge, LightGBM, GRU, LSTM, CNN1D.

Anomaly: Robust z-score (median/MAD), Isolation Forest, LOF, One-Class SVM, Autoencoder MLP, LightGBM classifier. LightGBM dùng nhãn và được đánh dấu đối chứng có giám sát.

RCA bổ sung: Majority, bộ luật, Logistic Regression, Random Forest, LightGBM. Student edge chỉ distill sau khi có bảng và teacher đã chọn.

## Phạm vi và giới hạn

- Nguồn là DALTON **Processed**. Liên kết raw SharePoint trả HTTP 401; nguồn Processed đã nearest-fill/làm trơn. Không gọi đây là raw online causal benchmark.
- Chia thời gian trong từng site, chung ranh giới cho các cảm biến; 60 phút purge nhãn + 15 phút biên. Benchmark tối đa 80k/40k/40k origins, không phải fit mọi giây nguồn. Xem `EXPERIMENT_PROTOCOL.md`.
- Annotation chỉ có giờ hoạt động. Cửa sổ 30 phút và quiet là nhãn yếu, không phải ground truth mọi bất thường. Không gọi F1 này là F1 sự kiện đã nghiệm thu trên sản phẩm.
- Lớp RCA thiếu dữ liệu validation được ghi unsupported. Bảy output của student không chứng minh bảy nguyên nhân đã học đủ.
- p50/p95/p99/RSS laptop tách khỏi số chip. File model không phải arena/RAM hệ thống. Đã đo benchmark trên bo ở V4; số chip tách khỏi số laptop và chưa gồm tải firmware toàn hệ thống.
- Ngưỡng PM/CO2/nhiệt và kiểm chất lượng từng kênh phải chạy độc lập với model, không chờ warm-up hay Wi-Fi.
- Quiet đủ điều kiện liên tục chỉ 13,92 giờ-cảm-biến calibration và 9,03 giờ forward, đều một site. Chuẩn hóa đợt cảnh báo theo 24 giờ-cảm-biến không phải báo nhầm đã xác nhận/ngày lịch. Mức vượt PM/CO2/nhiệt trong đánh giá V3 là reference kỹ thuật, không phải nhãn nguy hiểm lâm sàng.
- Ngưỡng theo phòng chưa đủ dữ liệu để xác nhận. Bộ tự hiệu chuẩn chỉ nhận giai đoạn normal được xác nhận, trả đề xuất approved=false, không tự đổi profile hay hard limits. Cần nghiệm thu bằng dữ liệu máy nhóm mới trước khi bật quyền yêu cầu còi từ AI.

Model, CSV, lựa chọn, trạng thái build và log đã lưu. Không dùng con số mô phỏng trong ZIP tham khảo làm kết quả DALTON mới. Build lại bằng `.\firmware\Build_AI_E9.ps1`. Project nhúng hiện là benchmark/component AI; OTA transaction, web/history, push và firmware toàn hệ thống cần tích hợp với team.

## Nguồn

DALTON official: https://github.com/prasenjit52282/dalton-dataset. Giữ LICENSE và trích dẫn tác giả theo README nguồn. Mã/tài liệu cũ do người dùng cung cấp giữ trong `reference/` để đối chiếu.
