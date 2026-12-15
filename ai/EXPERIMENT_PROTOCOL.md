# AI_E9: quy trình chốt model

Thứ tự bắt buộc: **so sánh ứng viên → chọn theo validation → giảm nhẹ model được chọn → chuẩn bị nhúng và đo trên ESP32-S3**.

## Stage 1: bảng ứng viên chưa nén

- Forecast: Persistence, Ridge, LightGBM, GRU, LSTM, CNN1D. MAE riêng PM2.5/CO2 ở +30/+60 phút. Các ứng viên dùng chung các mốc dữ liệu/split. Mạng chuỗi dùng 60×6 + giờ sin/cos, cây/Ridge dùng 45 đặc trưng quá khứ.
- Anomaly: Robust z-score, Isolation Forest, LOF, One-Class SVM, Autoencoder MLP, LightGBM classifier. Năm model đầu dùng cùng 4.000 vector tham chiếu train. LightGBM là đối chứng có giám sát và được đánh dấu riêng.
- RCA bổ sung: bộ luật, Logistic Regression, Random Forest, LightGBM, chỉ chấm những lớp có đủ nhãn gần đúng trong train/validation.
- Ghi kích thước file, p50/p95/p99 và RAM process khi nạp trên laptop. Runtime từng loại được ghi rõ. **Không suy diễn RAM hay micro-giây trên ESP từ số laptop.**

## Dữ liệu và cách chia tập đã xác định trước khi fit

- Nguồn official DALTON, commit được pin trong `data/dalton/tree.json` và download manifest.
- Tải toàn bộ tệp `.csv` trong `Processed`, giữ nguyên byte nguồn dưới dạng gzip, kiểm SHA-256 theo Git LFS.
- Tệp nguồn đã nearest-fill khoảng trống và làm trơn ở upstream. Raw SharePoint trả HTTP 401. Vì vậy đây là benchmark **DALTON Processed**, không chứng minh hoàn toàn tính causal của dữ liệu raw online.
- Loại zero placeholder/quality flags sai, phút có <45 giây hợp lệ, timestamp ngoài 2022–2024. Không thêm nội suy tương lai tại local.
- Chia theo ngày 70/15/15 **trong từng site**, tất cả cảm biến cùng site có chung ranh giới. Giữ 15 phút biên và loại nhãn tương lai +60 phút xuyên ranh giới. Đây không phải một lần cắt global trên tất cả site.
- Chọn tối đa 80.000 train / 40.000 val / 40.000 test origins bằng seed cố định, dùng chung cho các ứng viên. Tải đầy đủ release nhưng benchmark dùng tập origins hữu hạn đã lưu để tái lập trên máy 16GB.
- Annotation là giờ bắt đầu hoạt động. Cửa sổ 30 phút là nhãn yếu được khai báo, không phải duration hoặc ground truth bất thường do DALTON cung cấp. Không coi mọi phút không có annotation là bình thường đã xác nhận.

## Stage 2: lựa chọn

- Forecast: giảm trung bình tỷ lệ MAE so Persistence trên validation của bốn đầu ra. Bảng test dùng đánh giá, không đổi winner theo test.
- Anomaly: xếp hạng năm ứng viên không giám sát theo F1 validation trên cửa sổ nhãn yếu và cửa sổ quiet có annotation. Báo phạm vi nhãn và độ phủ. LightGBM có nhãn chỉ là reference.
- RCA: macro-F1 validation trên lớp có đủ dữ liệu. Không tuyên bố đã học nguyên nhân không có nhãn.
- Cần kết hợp chất lượng, file size và khả năng chuyển sang runtime ESP; mọi thay đổi vì giới hạn triển khai phải ghi rõ sau khi xem bảng.

## Stage 3 và 4

Chỉ chạy nén sau khi bảng và quyết định chọn đã được kiểm tra. Nếu chọn AE, thử structured pruning, student từ đầu, KD và INT8 static. Nếu chọn họ khác, thử distill score/decision sang MLP nhỏ rồi so lại với teacher. Không mặc định AE phải thắng.

File .tflite, feature C, golden vectors và component TFLM là bàn giao chuẩn bị nhúng. Chỉ có log build/flash/benchmark trên bo mới được ghi “chạy thật trên ESP32-S3”. Ngưỡng PM/CO2/nhiệt và quality từng kênh vẫn là đường cảnh báo độc lập.
