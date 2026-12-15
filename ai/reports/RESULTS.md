# AI_E9: kết quả đã chạy

Đã tải 1.335 CSV DALTON Processed từ Git LFS và xác minh hash. Benchmark có 20 site đủ điều kiện; split thời gian trong từng site, 80k/40k/40k origins dùng chung. Nguồn đã nội suy/làm trơn upstream. Không phải raw online hoặc unseen-site benchmark.

## 1. So sánh trước khi chọn

MAE test; PM µg/m³, CO2 ppm. Ratio dùng validation để chọn, không dùng test xếp hạng.

| Forecast | PM +30 | PM +60 | CO2 +30 | CO2 +60 | Ratio val |
|---|---:|---:|---:|---:|---:|
| Persistence | 12.767 | 17.283 | 50.641 | 72.559 | 1.000 |
| Ridge | 12.263 | 16.528 | 51.234 | 70.050 | 0.974 |
| LightGBM | 10.299 | 13.688 | 44.916 | 61.052 | 0.798 |
| GRU | 11.262 | 15.125 | 48.172 | 64.920 | 0.851 |
| LSTM | 11.677 | 15.170 | 47.507 | 64.925 | 0.857 |
| CNN1D | 11.782 | 15.764 | 46.575 | 64.108 | 0.883 |

| Anomaly | Supervised | F1 val yếu | F1 test yếu | Recall test |
|---|---|---:|---:|---:|
| Robust z-score | False | 0.088 | 0.091 | 0.048 |
| Isolation Forest | False | 0.033 | 0.024 | 0.012 |
| LOF | False | 0.078 | 0.058 | 0.030 |
| One-Class SVM | False | 0.000 | 0.000 | 0.000 |
| Autoencoder MLP | False | 0.134 | 0.124 | 0.066 |
| LightGBM classifier | True | 0.142 | 0.109 | 0.058 |

LightGBM thắng dự báo. Autoencoder dẫn đầu 5 model không giám sát nhưng chất lượng thấp, chỉ chọn để thử nén/nhúng, chưa đạt nghiệm thu sản phẩm. LightGBM classifier anomaly dùng nhãn là đối chứng riêng.

## 2. Nén teacher đã chọn

LightGBM: 11493017 → 1195367 byte ONNX, 45→39 feature, 1.100 cây/15 lá. p95 CPU 1 thread: 950,03→80.20 µs. Max parity ONNX/native 0.0006999 trên 512 vector.

MAE test sau nén: 10.33, 13.94, 45.21, 61.48. Cả 4 vẫn thắng Persistence.

| Bước AE | Byte TFLite | F1 val yếu | F1 test yếu | p95 host µs |
|---|---:|---:|---:|---:|
| s0_teacher_fp32 | 407888 | 0.134 | 0.124 | 14.60 |
| s1_pruned_fp32 | 43744 | 0.099 | 0.085 | 6.50 |
| s2_student_scratch_fp32 | 20304 | 0.125 | 0.117 | 5.60 |
| s3_student_kd_fp32 | 20304 | 0.138 | 0.117 | 5.40 |
| s4_student_kd_int8 | 10776 | 0.139 | 0.117 | 45.80 |

Pruning đơn lẻ giảm chất lượng. KD cải thiện validation nhưng test bằng student train từ đầu. INT8 nhỏ hơn nhưng chậm hơn FP32 trên host reference kernel. Cổng nén tương đối đạt không có nghĩa chất lượng anomaly đạt.

## 3. RCA

| Model | Macro F1 val | Macro F1 test | Accuracy test |
|---|---:|---:|---:|
| Majority | 0.310 | 0.309 | 0.865 |
| Rules | 0.022 | 0.009 | 0.012 |
| LogisticRegression | 0.264 | 0.274 | 0.401 |
| RandomForest | 0.363 | 0.366 | 0.789 |
| LightGBM | 0.373 | 0.323 | 0.792 |

LightGBM teacher được chọn bằng validation. Student INT8 471 tham số, 3088 byte, F1 val/test 0.339/0.312. Accuracy đọc cùng Majority baseline; chưa hiệu chuẩn confidence. Chỉ nau_an/khoi_dot/bui_tho có đủ nhãn benchmark. Các mã còn lại chưa được học/kiểm chứng đầy đủ.

## 4. Nhúng

Build ESP32-S3 thành công, chưa flash/đo bo.

C/Python: 53 ring từ 20 site, max sai lệch AE=0.0, RCA=1.4661948e-06. Fault PMS không chặn cảnh báo CO2/nhiệt hợp lệ. Ring giá trị 1.920 byte, arena capacity 64 KiB (chưa đo used trên bo).

Linker: RAM tĩnh 89004 byte, flash 270877 byte. Đây là build benchmark độc lập, chưa Wi-Fi/TLS/OLED. Chưa flash/đo runtime trên chip vì chưa có bo.

OTA hiện có bundle/hash/config/golden và thiết kế tích hợp; chưa có ota_agent C hoàn chỉnh hoặc log OTA trên bo. Firmware sản phẩm, LittleFS slot transaction, web/history và push cần ghép với team. Không coi build benchmark là toàn bộ sản phẩm đã hoàn tất.

## 5. Bắt đầu trên máy hiện tại

Mở `docs/AI_E9_So_sanh_Chon_Nen_Nhung.pptx` và `docs/AI_E9_Bao_cao_Thuc_nghiem.pdf`; xem `reports/*_candidates.csv`, `*_selection.json`, `*_compression.json`.

Build lại: `.\firmware\Build_AI_E9.ps1`. Khi có bo làm theo `firmware/README.md`. Mọi data/main code ở AI_E9. ZIP bàn giao không chứa bản sao raw data/venv/cache; các phần đó vẫn giữ trên máy và có script tải lại.
