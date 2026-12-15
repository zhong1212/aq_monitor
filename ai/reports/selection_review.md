# Review sau bảng ứng viên, trước giảm nhẹ

Các bảng `forecast_candidates.csv`, `anomaly_candidates.csv`, `rca_candidates.csv` đã được đọc trước khi chạy compression. Tên model không được chốt từ kiến trúc tham khảo.

- **Forecast:** chọn LightGBM. Tỷ lệ MAE validation trung bình so Persistence 0,7980, nhỏ hơn GRU 0,8505, LSTM 0,8568, CNN1D 0,8828, Ridge 0,9744 và Persistence 1,0. LightGBM cũng dẫn đầu validation ở từng đầu ra. Test được giữ riêng để báo chất lượng và cổng baseline, không đổi winner theo test.
- **Anomaly:** AE dẫn đầu nhóm không giám sát theo protocol nhãn yếu: F1 validation 0,1339 so z-score 0,0883, LOF 0,0779, Isolation Forest 0,0327, SVM 0. LightGBM có nhãn 0,1423 là đối chứng có giám sát nên không gộp vào ranking không giám sát.
- **Chưa chốt chất lượng sản phẩm anomaly:** F1/recall hiện thấp. Nhãn hoạt động 30 phút và quiet không phải ground truth ô nhiễm đầy đủ, nhất là hoạt động ở phòng khác hoặc nấu không phát thải. AE được chọn để thử nén và chuẩn bị nhúng, không được tuyên bố đã nghiệm thu cảnh báo thật. Ngưỡng PM/CO2/nhiệt phải giữ độc lập.
- **RCA:** chọn teacher LightGBM theo macro-F1 validation 0,3733, trên Random Forest 0,3628 và Logistic Regression 0,2640. Majority baseline được bổ sung để không dùng accuracy lớp nấu ăn áp đảo làm bằng chứng sai. Lựa chọn validation không thay đổi. Chỉ ba lớp nấu ăn, khói đốt và bụi thô đủ train/validation; không có đủ chứng cứ cho cả bảy nguyên nhân.

Giai đoạn kế tiếp chỉ nén các teacher đã chọn. Mỗi bản nén phải báo lại chất lượng, kích thước, runtime. Cổng nén chỉ kiểm mức suy giảm so teacher, **không đồng nghĩa đạt tiêu chuẩn sản phẩm**.

Không có bo ESP32 được kết nối. Người dùng đã xác nhận chuẩn bị đủ model và project trước, chưa flash hay đo trên chip.
