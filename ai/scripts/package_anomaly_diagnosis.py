"""Publish a supplementary diagnostic, not a new deployment model."""
import json,zipfile,shutil,hashlib
from pathlib import Path
R=Path(__file__).resolve().parents[1];D=R/'reports/anomaly_recovery'
O=Path(r'C:\Users\pc\Documents\Codex\2026-12-15\ph-n-c-ng-edge-esp32\outputs')
def pct(v):return f'{100*v:.2f}%'.replace('.',',')
def main():
    x=json.loads((D/'diagnosis.json').read_text(encoding='utf-8'));a,b=x['forward_comparison']
    text=f'''# AI_E9: xử lý recall Autoencoder thấp

Đã làm thêm một phép thử chẩn đoán trên validation. Chưa thay model, threshold, manifest hay firmware đang bàn giao. Tập test cũ không được chấm lại trong lần thử này.

## Kết quả thực nghiệm mới

3 cách tính score × 5 mức ngưỡng đã được khai báo trước khi chạy: MSE trung bình, MSE lớn nhất theo kênh, MSE theo kênh có chuẩn hóa từ train. Dùng 4.000 normal proxy train và 40.000 origins validation. Chia validation theo thời gian trong từng site thành calibration và phần đánh giá về sau; bỏ 30 phút trước biên và purge 80 phút sau biên. Các cảm biến cùng site dùng chung biên.

Chỉ chọn phương án bằng calibration, với ngân sách thử nghiệm <=2% cửa sổ quiet bị flag. Phương án được chọn là MSE trung bình, phân vị 99% của quiet calibration. Hai cách score theo kênh chưa thắng ở bước chọn này.

| Trên cùng phần validation về sau | Mốc 99,5% | Phương án 99% |
|---|---:|---:|
| Recall nhãn hoạt động | {pct(a['recall'])} | {pct(b['recall'])} |
| Precision nhãn hoạt động | {pct(a['precision'])} | {pct(b['precision'])} |
| F1 nhãn hoạt động | {a['f1']:.3f} | {b['f1']:.3f} |
| Quiet bị flag | {a['quiet_flags']}/{a['quiet_windows']} | {b['quiet_flags']}/{b['quiet_windows']} |
| Tỷ lệ quiet bị flag | {pct(a['quiet_flag_rate'])} | {pct(b['quiet_flag_rate'])} |

**Kết luận: hạ ngưỡng có tăng recall nhưng chưa giải quyết được chất lượng; phương án thử còn vượt ngân sách quiet 2% khi đi tới đoạn sau. Không kích hoạt ngưỡng này trong bản nhúng.**

Các số trên là validation của một phép thử mới. Không so 9,26% ở đây với 6,24% test cũ như thể đã cải thiện test. Validation này từng tham gia chọn model V1; split nội bộ giúp kiểm tra theo thời gian nhưng chưa tạo ra test độc lập mới. Chỉ có 198 quiet windows ở phần đánh giá, không đủ để chứng minh báo nhầm/ngày của sản phẩm. Origins được lấy mẫu nên không dùng lần này để chấm debounce, event F1 hay độ trễ.

## Vì sao chưa thể sửa bằng một nút tăng recall

1. **Mục tiêu nhãn chưa đúng với mục tiêu cảnh báo.** Positive hiện là 30 phút sau một hoạt động được map. Nấu ăn, đốt nến hoặc quét nhà không bảo đảm mọi phút trong khoảng đó đều có bất thường ở cảm biến đang xét. Quiet cũng chỉ là annotation hoạt động, chưa phải không khí sạch đã xác nhận.
2. **Ngưỡng rất chặt.** Mốc 99,5% ưu tiên ít flag trên quiet. Thử hạ ngưỡng cho thấy sự đánh đổi, chưa cho thấy một điểm vận hành đủ tốt.
3. **Feature AE đo độ lệch so baseline thích nghi.** Mức PM/CO2/nhiệt cao nhưng ổn định có thể dần trở thành baseline. Vì vậy đường ngưỡng mức tuyệt đối phải giữ độc lập và không bị AE phủ quyết.
4. **Không thể dùng F1 đơn lẻ để chốt.** Trong các cửa sổ validation có nhãn, positive chiếm {pct(x['known_validation_positive_fraction'])}. Một bộ báo liên tục sẽ có F1 nhãn yếu {x['always_alarm_weak_validation_f1']:.3f}, dù quiet bị báo 100%. Đây là kiểm tra sự lệch của phép chấm, không phải một model để triển khai.

## Cách xử lý cho sản phẩm

### A. Giữ đường cảnh báo đủ ba loại

- PM, CO2 và nhiệt có ngưỡng mức cao/cấu hình riêng; kiểm chất lượng từng cảm biến. Chỉ số hợp lệ vẫn được cảnh báo khi cảm biến khác lỗi. Không đợi AE warm-up, Internet hay score AI.
- AE bổ sung việc nhận diện thay đổi khác thường theo ngữ cảnh. Score/threshold ratio là evidence, chưa phải xác suất được hiệu chuẩn.
- Lỗi CRC, timeout, stale và giá trị không hợp lệ đi vào nhánh lỗi cảm biến, không gán thành khói/nấu ăn. RCA chỉ phỏng đoán nguyên nhân sau khi có trigger, thiếu bằng chứng thì khong_ro.

### B. Sửa dữ liệu trước khi train V2

- Gắn nhãn riêng PM-event, CO2-event, heat-event và sensor-fault; ghi start/end, kênh bị ảnh hưởng, bằng chứng và người xác nhận. Nhãn hoạt động giữ làm bối cảnh RCA.
- Người gán nhãn không xem prediction/score. Dùng 0/1/unknown; không tự biến thiếu annotation thành normal. Giữ cả các hoạt động không gây tăng chỉ số để tránh model học nhãn hoạt động thay vì bất thường.
- Kiểm lại tập normal cho AE, có nhiều thời điểm/site/chế độ thông gió; loại lỗi và sự kiện đã xác nhận. Hiện 4.000 mẫu chỉ là normal proxy.
- Tôi đã chuẩn bị **11 cửa sổ TRAIN** có đồ thị, CSV và hàng đợi gán nhãn ở `data/team_review/`. Nhãn để trống, chưa coi là ground truth. Chúng dùng để khởi đầu quy trình rà soát, không đủ để nghiệm thu.

Ví dụ cần rà soát: một cửa sổ có annotation đốt nến nhưng bụi đã cao trước marker và đang giảm tại marker. Không thể tự coi toàn bộ 30 phút sau marker là một đợt tăng bụi mới.

![R04: tín hiệu và annotation cần rà soát](../../data/team_review/R04.png)

Một cửa sổ nhiệt cao nhưng biến động chậm minh họa lý do cần giữ nhánh ngưỡng mức tuyệt đối bên cạnh AE.

![R11: mức nhiệt và diễn biến theo thời gian](../../data/team_review/R11.png)

### C. Chạy lại bảng ứng viên V2 rồi mới chọn và nén

So bộ lệch robust theo kênh, AE hiện tại, AE bottleneck nhỏ hơn và denoising AE trên cùng dữ liệu đã rà soát. So riêng PM/CO2/nhiệt và gộp toàn hệ thống; chỉ chọn bằng calibration/validation theo thời gian. Nếu cần loss/score ưu tiên một kênh thì khai báo trước và kiểm lại, không mặc định max-channel sẽ tốt hơn vì lần thử hiện tại chưa chứng minh điều đó.

Tiêu chí chính: event recall/precision, số báo nhầm/ngày trên đoạn normal liên tục có nhãn, và median/p95 độ trễ sau debounce. Công bố số sự kiện từng loại và độ phủ. Giữ point/window metrics để đối chiếu; không biến một điểm bắt đúng thành toàn bộ điểm trong sự kiện đều đúng khi chấm point F1.

Chốt cấu hình theo ngân sách báo nhầm và độ trễ của sản phẩm, sau đó kiểm trên một đợt dữ liệu/buổi/ngày mới chưa dùng để tinh chỉnh. Dữ liệu Processed đã nội suy ở upstream vẫn có giới hạn; khi có bo phải thu và đánh giá luồng thật. Chỉ nén/export lại bản thắng và kiểm feature C/golden/build sau khi đạt cổng chất lượng đó.

## Tệp và cách chạy

Mọi mã và dữ liệu mới nằm trong `C:/Users/pc/Documents/AI_E9`:

- `scripts/diagnose_anomaly_quality.py`: chẩn đoán score/ngưỡng, không chấm test, không đổi artifact active.
- `reports/anomaly_recovery/`: protocol đóng băng, 15 cấu hình calibration, kết quả forward validation và audit hoạt động.
- `scripts/prepare_anomaly_review.py` và `data/team_review/`: 11 đồ thị TRAIN, CSV từng cửa sổ, index.html và review_queue.csv để trống nhãn.

```powershell
.\\.venv\\Scripts\\python.exe scripts/diagnose_anomaly_quality.py
.\\.venv\\Scripts\\python.exe scripts/prepare_anomaly_review.py
```

Model/config cũ được kiểm hash trước và sau: không thay đổi. Đây là bản chẩn đoán và chuẩn bị sửa dữ liệu, chưa có model V2 được nghiệm thu.

Nguồn phương pháp: [scikit-learn: tách học model và chọn ngưỡng](https://scikit-learn.org/stable/modules/classification_threshold.html); [Huet và cộng sự: giới hạn của các phép chấm anomaly theo thời gian](https://arxiv.org/abs/2206.13167). Số liệu trong báo cáo này do script AI_E9 chạy ra.
'''
    (D/'RECOVERY.md').write_text(text,encoding='utf-8')
    O.mkdir(exist_ok=True);review=O/'AI_E9_Anomaly_Review';shutil.copytree(R/'data/team_review',review,dirs_exist_ok=True)
    (O/'AI_E9_Anomaly_Cach_xu_ly.md').write_text(text.replace('../../data/team_review/','AI_E9_Anomaly_Review/'),encoding='utf-8')
    archive=O/'AI_E9_Anomaly_Diagnosis.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        paths=list(D.rglob('*'))+list((R/'data/team_review').rglob('*'))
        paths += [R/'scripts'/n for n in ['diagnose_anomaly_quality.py','prepare_anomaly_review.py','package_anomaly_diagnosis.py']]
        paths += [R/'logs/anomaly_recovery.log',R/'logs/anomaly_review.log']
        for p in paths:
            if p.is_file():z.write(p,'AI_E9/'+p.relative_to(R).as_posix())
    with zipfile.ZipFile(archive) as z:assert z.testzip() is None
    print(json.dumps({'guide':str(O/'AI_E9_Anomaly_Cach_xu_ly.md'),'review_html':str(review/'index.html'),'archive_bytes':archive.stat().st_size,'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest()},indent=2))
if __name__=='__main__':main()
