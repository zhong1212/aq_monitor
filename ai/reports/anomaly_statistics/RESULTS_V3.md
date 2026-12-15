# AI_E9 - Thống kê và logic cảnh báo V3

**Giữ Autoencoder V1 INT8; không kích hoạt ngưỡng nghiên cứu. Đã thực hiện bootstrap theo site, tách hoạt động, đường recall/quiet, đánh giá liên tục và bổ sung component C. Chưa đạt nghiệm thu cảnh báo nguy hiểm.**

## Quyết định và cách hiểu số liệu

AE active 10.776 byte, ngưỡng 0.27427977, SHA-256 `f075baa544a3a717744c8e94db207ab02835ef5dececd549ba29bcfeb2c51220`. Không train thêm ở V3; 14 cấu hình V2/V2.1 đã đo trước đó. V1 có F1 calibration cao nhất trong nhóm so sánh không giám sát tại operating point đã chọn, nhưng không đủ bằng chứng khẳng định hơn Positive Energy. Giữ V1 để tiếp tục tích hợp; chưa chứng minh lợi ích chất lượng so với công thức đơn giản.

Nhãn dương cũ chỉ gồm nhóm nấu ăn, khói/đốt, đông người và bụi. Quạt/điều hòa, ăn uống, ra/vào được thêm để mô tả ở V3, không phải nguyên nhân đã xác nhận của recall thấp trong bảng cũ. Precision cao trên các nhãn này chỉ là trúng khung có hoạt động, không phải đúng nguy hiểm.

## Bootstrap ghép cặp theo địa điểm

Lấy mẫu lại cả site (20 site) 5.000 lần, giữ chung các cảm biến và khung của site; hai phương pháp dùng cùng lượt lấy mẫu. Khoảng tin cậy có điều kiện trên ngưỡng đã khóa. Calibration có 7 site có nhãn dương, forward có 6; quiet chỉ có H2. Không suy ra độ bất định báo nhầm giữa các nhà từ một nhà.

| Calibration, cùng 1,95% quiet flag | Precision | Recall yếu | F1 | F2 |
|---|---:|---:|---:|---:|
| AE V1 INT8 | 95,36% | 16,48% | 0,281 | 0,198 |
| Positive Energy | 95,22% | 15,97% | 0,274 | 0,192 |
| MLP có giám sát | 95,20% | 15,90% | 0,273 | 0,191 |

Chênh F1 AE - Energy = 0,0075; CI 95% [-0,0755; 0,1648]. Chưa xác lập hơn/kém tại calibration. CI chồng nhau không chứng minh tương đương; chưa định trước biên tương đương hay kiểm TOST.

| Forward, giữ ngưỡng calibration | Precision | Recall yếu | F1 | Quiet flag thực tế |
|---|---:|---:|---:|---:|
| AE V1 INT8 | 92,31% | 14,65% | 0,253 | 6,06% |
| Positive Energy | 83,90% | 20,14% | 0,325 | 19,19% |
| MLP có giám sát | 100,00% | 16,48% | 0,283 | 0,00% |

Forward CI chênh F1 [-0,1140; -0,0062] nghiêng về Energy tại các ngưỡng cố định này. Tuy nhiên Energy flag 19,19% quiet so với AE 6,06%; không phải so sánh tại cùng mức báo nhầm ở forward. Không kết luận Energy/AE thống trị trên mọi operating point. MLP là đối chứng có giám sát, không xếp hạng chung với nhóm không giám sát.

Đã vẽ 1/2/5/10% ngân sách quiet ở calibration, trục X là quiet flag thực đo trên forward. Đường thay đổi theo operating point; tỷ lệ phút bị gắn cờ khác số đợt cảnh báo/ngày. F2 = 5TP/(5TP + 4FN + FP).

## Phân nhóm hoạt động và vị trí

| Nhóm AE, forward | Khung | Site | Tỷ lệ gắn cờ | Có biến động proxy |
|---|---:|---:|---:|---:|
| Chiên/nướng | 276 | 4 | 24,28% | 18,12% |
| Đốt hương | 73 | 1 | 19,18% | 21,92% |
| Nến/khói | 123 | 1 | 6,50% | 13,82% |
| Nấu ăn khác | 763 | 6 | 11,27% | 10,35% |
| Quạt/điều hòa (*) | 156 | 2 | 7,69% | 8,33% |
| Ăn uống (*) | 525 | 5 | 12,19% | 11,62% |
| Ra/vào (*) | 235 | 2 | 8,94% | 2,98% |

(*) Không thuộc nhãn dương gốc. Khung có thể trùng nhóm. Không có đủ mẫu crowd/dust forward để suy ra kết quả riêng.

Proxy biến động: median 3 phút cuối so với median 60..15 phút trước; PM2.5 tăng ít nhất 1,5 lần và 10 µg/m³, hoặc CO2 tăng 150 ppm, hoặc nhiệt tăng 2°C. Đây là quy ước mô tả; không phải ngưỡng sức khỏe, ground truth hay trần recall thật.

Tập con bếp: recall nhãn yếu 39,09%, phòng ngủ 7,95%, cùng ngưỡng toàn cục. Đây là khác biệt mô tả, chưa chứng minh hiệu quả của đổi ngưỡng theo phòng. Chỉ một site có quiet, nên mọi profile vị trí đều fallback toàn cục và deployment_approved=false. Điều kiện nghiên cứu yêu cầu ít nhất 100 quiet frames/3 site ở bảng lấy mẫu; đánh giá liên tục yêu cầu 24 quiet sensor-hours/3 site.

## Đánh giá liên tục 1 / 3 / 5

Chấm 189.846 phút trên 20 site/48 chuỗi cảm biến; 128 vector kiểm feature khớp tuyệt đối với pipeline cũ. Chỉ dùng validation, tách calibration/forward có purge, không dùng TEST. DALTON Processed có nội suy/làm trơn upstream nên chưa chứng minh xử lý raw-online hoàn toàn nhân quả.

Quiet đủ điều kiện: 13,92 giờ-cảm-biến calibration và 9,03 giờ-cảm-biến forward, tất cả ở H2. Quiet phải có annotation ngủ/không sự kiện, dưới mức tham chiếu và ngoài cửa sổ dẫn tới sự kiện. Không coi đó là các khoảng an toàn lâm sàng đã xác nhận.

Mức tham chiếu kỹ thuật PM2.5 ≥75 µg/m³, CO2 ≥1.500 ppm hoặc nhiệt ≥35°C kéo dài 5 phút, chỉ để thử pipeline. Có 223 event onset đủ điều kiện ở forward; 36 run đã cao khi bắt đầu đoạn được ghi riêng. Alarm bật sau 3 phút liên tiếp, xóa sau 2 phút dưới 0,8×ngưỡng. Một onset cảnh báo mới khớp tối đa một event trong cửa sổ -15..+5 phút; coverage ghi riêng, không dùng alarm kéo dài để nhận trúng mọi sự kiện.

| Phương pháp | Mục tiêu calibration /24h | Trúng onset /223 | Recall event tham chiếu | Đợt trong quiet forward | Chuẩn hóa /24 giờ-cảm-biến |
|---|---:|---:|---:|---:|---:|
| AE V1 INT8 | 1 | 54 | 24,22% | 4 | 10,63 |
| AE V1 INT8 | 3 | 60 | 26,91% | 4 | 10,63 |
| AE V1 INT8 | 5 | 60 | 26,91% | 4 | 10,63 |
| Positive Energy | 1 | 72 | 32,29% | 5 | 13,28 |
| Positive Energy | 3 | 72 | 32,29% | 5 | 13,28 |
| Positive Energy | 5 | 75 | 33,63% | 5 | 13,28 |
| MLP có giám sát | 1 | 57 | 25,56% | 1 | 2,66 |
| MLP có giám sát | 3 | 57 | 25,56% | 1 | 2,66 |
| MLP có giám sát | 5 | 57 | 25,56% | 1 | 2,66 |

Chưa phương pháp nào được xác nhận đạt mục tiêu 1/3/5 báo nhầm/ngày. Các số trên là đợt bắt đầu trong annotated quiet, chuẩn hóa theo thời gian quan sát của từng cảm biến; không phải báo nhầm lâm sàng hoặc một ngày lịch thực tế. MLP 1 đợt/9,03 giờ cho điểm 2,66/24h vẫn không đủ để chứng minh đạt 3/5: cận trên Poisson một phía 95% khoảng 12,60, chỉ là tham chiếu có điều kiện trên giả định Poisson. Các cảm biến cùng nhà tương quan; không có CI tổng quát giữa các nhà cho quiet.

CI event recall bootstrap theo site (2.000 lượt) nằm trong CSV. Với ngân sách calibration 1, AE 24,22% [13,68%;34,62%], Energy 32,29% [20,19%;42,11%], MLP 25,56% [12,86%;36,36%]. Đây là recall vượt mức kỹ thuật, không phải recall nguy hiểm đã xác nhận. Quiet duty forward của Energy khoảng 31,37%, AE 5,72%, MLP 5,35%; không chỉ đếm số lần bật mà bỏ qua cảnh báo kéo dài.

## Component C và build

- aq_alert_policy.c: mức PM2.5/PM10/CO2/nhiệt/nhiệt tăng nhanh do team/profile cấp, tách khỏi AI; hysteresis, xử lý từng kênh và lỗi timestamp. Cảm biến lỗi không tự xóa cảnh báo cao đã chốt; AE không phủ quyết đường này.
- aq_ai_levels.c: mức Lưu ý và Cao; debounce/hysteresis, chặn stale/duplicate/future. Tất cả profile nghiên cứu chưa được yêu cầu còi từ AI. alarm_request chỉ được phát với AE, mức cao và profile đã được xác nhận. Caller vẫn quyết định đầu ra qua bus.
- Positive Energy là score tham chiếu/dự phòng trên chip, không phải model mới. Khi AE lỗi, Energy vẫn tạo lưu ý trên màn hình với degraded=true và không yêu cầu còi.
- aq_score_calibration.c: chỉ học score từ giai đoạn bình thường được xác nhận, sensor hợp lệ, không safety_alert. Ring + scratch do caller cấp, có thể đặt PSRAM; đề xuất ngưỡng luôn approved=false, không sửa ngưỡng sức khỏe hay tự đổi profile. Khuyến nghị 4.320 mẫu phút đủ điều kiện, hai mảng float tốn 33,75 KiB; số mẫu này không bảo đảm mục tiêu báo nhầm/ngày.
- Reset ring/calibration khi chuyển chỗ đặt; tăng generation khi đổi profile để reset debounce. Không tự học trạng thái ô nhiễm kéo dài thành bình thường.

38 ca chức năng C host đã đạt (18 policy + 20 levels/calibration). Positive Energy C/Python khớp trên 53 vector, sai lệch tối đa 1.91e-06. Đây là kiểm chức năng và tính đúng tính toán, không phải độ chính xác trên bo.

Build ESP32-S3 thành công: RAM tĩnh linker 89.004 byte, flash linker 276.033 byte; firmware.bin 282.080 byte. Chưa có bo nên chưa đo Invoke/arena/peak RAM thực tế; benchmark chưa bật Wi-Fi/TLS/OLED. Component không đọc sensor, không điều khiển GPIO và không tự publish MQTT. OTA firmware/model, LittleFS và toàn hệ thống vẫn cần ghép và kiểm trên bo.

## Bắt đầu thực chiến

1. Giữ model/config V1 active. Đọc aq_runtime_result, đưa score và thời gian nguồn vào aq_ai_levels_step; aq_alert_step chạy theo nhịp sensor độc lập. Chỉ dùng từng tín hiệu UI/bus đã phân tách.
2. Thu dữ liệu máy nhóm liên tục; log chỗ đặt, chất lượng sensor, lịch sử score và từng đợt cảnh báo. Gắn nhãn PM/CO2/nhiệt/fault theo khoảng start/end và người xác nhận; nhãn chưa rõ giữ unknown. Không tạo thử tình huống nguy hiểm để lấy nhãn.
3. Chốt trước mục tiêu recall/event delay và báo nhầm/ngày; tách ngày/site hiệu chuẩn với ngày/site nghiệm thu mới. Đo cả số đợt và thời gian cảnh báo chiếm dụng. Khi có nhãn đáng tin mới xác nhận profile và đánh giá lại lợi ích AE so với Energy.
4. Khi có bo, thu log BENCH và golden vectors, sau đó đo lại dưới tải Wi-Fi/TLS/OLED/OTA. Chỉ log chip mới xác nhận tài nguyên đích.

## Giới hạn sức khỏe và nguồn

WHO PM2.5 15 µg/m³ là trung bình 24 giờ, không phải nhãn nguy hiểm tức thời. SCD41 đo CO2 (kèm nhiệt/ẩm), không đo CO; dải CO2 có thông số độ chính xác là 400-5.000 ppm, không lấy dải output rộng hơn làm bảo đảm độ chính xác. Thiết bị nghiên cứu chưa thay thế hệ thống báo khói/CO đạt chuẩn. Đường ngưỡng tất định không chứng minh recall nguy hiểm thực tế 100% vì vẫn phụ thuộc sensor, sampling, nguồn điện và bộ ngưỡng phù hợp.

- DALTON: https://github.com/prasenjit52282/dalton-dataset
- WHO: https://www.who.int/teams/environment-climate-change-and-health/air-quality-and-health/health-impacts/types-of-pollutants
- Sensirion: https://sensirion.com/products/catalog/SCD41
- F-beta: https://scikit-learn.org/stable/modules/generated/sklearn.metrics.fbeta_score.html
- Tuning threshold: https://scikit-learn.org/stable/modules/classification_threshold.html

## Tái lập và tệp bàn giao

```powershell
.\Run_AI_E9.ps1 -Stage Statistics
.\.venv\Scripts\python.exe scripts/verify_alert_policy.py
.\firmware\Build_AI_E9.ps1
```

`reports/anomaly_statistics/frame_scores.csv.gz`: 40.000 khung có score/nhãn/site/hoạt động/giá trị sensor. label_known=false và weak_target trống nghĩa là chưa có nhãn, không phải normal. `data/anomaly_continuous/continuous_frame_scores.csv.gz`: chuỗi liên tục đã chấm. Các CSV/JSON bootstrap, curve, event, profile và quyết định ở reports/anomaly_statistics. Dữ liệu đầy đủ và mã chính ở AI_E9; ZIP không nhân đôi raw/venv.

**Kết luận:** đủ để tiếp tục ghép và demo prototype có giới hạn rõ ràng; chưa đủ để nghiệm thu cảnh báo sức khỏe. V1/V2 là snapshot lịch sử, báo cáo V3 là trạng thái thống kê/policy hiện tại.
