# Nguồn dữ liệu và phạm vi kiểm chứng

- DALTON official: https://github.com/prasenjit52282/dalton-dataset
- Source commit: `f3baa2536056c3a193de547d3797afdec62ecbaf`.
- Biến thể: official **Processed**, có xử lý thiếu/làm trơn upstream. Các CSV nguồn tải qua Git LFS và kiểm SHA-256; xem `data/dalton/download_manifest.json`.
- 1.335 CSV nguồn đã tải trên laptop. Git repo không chứa bản sao toàn bộ dữ liệu.
- `data/replay/` và `data/experiment/golden_feature_rings.npz` là phần trích nhỏ dùng kiểm tính đúng code, không phải tập test mới. Có fixture được biến đổi nhân tạo và ghi rõ scenario/simulated.
- Giữ văn bản LICENSE gốc của nguồn ở `data/dalton/official/LICENSE`; giữ trích dẫn nguồn khi dùng lại dữ liệu/tài liệu.
- Không biến annotation hoạt động thành ground truth nguy hiểm. Quiet không có đủ độ phủ nhiều nhà để nghiệm thu báo nhầm/ngày.
- TFLM/ESP-NN được tải qua dependency manager, không vendor vào thư mục này. Commit TFLM trong `firmware/tflm_commit.txt`; dependency lock và metadata license theo gói upstream.
- Các model/joblib trong repo do pipeline AI_E9 tạo. Chỉ load artifact từ nguồn đã kiểm soát; manifest hiện là bundle nội bộ chưa ký, chưa có OTA mạng hoàn chỉnh.
