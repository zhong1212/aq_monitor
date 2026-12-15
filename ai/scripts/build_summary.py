"""Summarize measured artifacts without fitting or changing selection."""
import json
from model_utils import R

def read(p):return json.loads((R/p).read_text(encoding='utf-8'))
def f(x,n=3):return f'{x:.{n}f}'
def main():
    F=read('reports/forecast_candidates.json');A=read('reports/anomaly_candidates.json')
    C=read('reports/forecast_compression.json');E=read('reports/forecast_final_export.json')
    AC=read('reports/anomaly_compression.json');RC=read('reports/rca_candidates.json')
    RD=read('reports/rca_distillation.json');P=read('reports/features_c_parity.json');FW=read('reports/firmware_build.json')
    T=['pm25_d30','pm25_d60','co2_d30','co2_d60']
    rows=['# AI_E9: kết quả đã chạy',
          '', 'Đã tải 1.335 CSV DALTON Processed từ Git LFS và xác minh hash. Benchmark có 20 site đủ điều kiện; split thời gian trong từng site, 80k/40k/40k origins dùng chung. Nguồn đã nội suy/làm trơn upstream. Không phải raw online hoặc unseen-site benchmark.',
          '', '## 1. So sánh trước khi chọn', '',
          'MAE test; PM µg/m³, CO2 ppm. Ratio dùng validation để chọn, không dùng test xếp hạng.', '',
          '| Forecast | PM +30 | PM +60 | CO2 +30 | CO2 +60 | Ratio val |',
          '|---|---:|---:|---:|---:|---:|']
    rows += ['| '+r['model']+' | '+' | '.join([*[f(r['test_mae'][t]) for t in T],f(r['selection_val_mean_ratio'])])+' |' for r in F]
    rows += ['', '| Anomaly | Supervised | F1 val yếu | F1 test yếu | Recall test |', '|---|---|---:|---:|---:|']
    rows += ['| '+r['model']+' | '+str(r['supervised'])+' | '+' | '.join(f(v) for v in [r['val']['f1'],r['test']['f1'],r['test']['recall']])+' |' for r in A]
    rows += ['', 'LightGBM thắng dự báo. Autoencoder dẫn đầu 5 model không giám sát nhưng chất lượng thấp, chỉ chọn để thử nén/nhúng, chưa đạt nghiệm thu sản phẩm. LightGBM classifier anomaly dùng nhãn là đối chứng riêng.',
             '', '## 2. Nén teacher đã chọn', '',
             f"LightGBM: {C['stages'][0]['model_bytes']} → {E['benchmark']['model_bytes']} byte ONNX, 45→39 feature, 1.100 cây/15 lá. p95 CPU 1 thread: 950,03→{f(E['benchmark']['p95_us'],2)} µs. Max parity ONNX/native {E['max_abs_output_error']:.7f} trên 512 vector.",
             '', 'MAE test sau nén: '+', '.join(f(C['config']['metrics']['test_mae'][t],2) for t in T)+'. Cả 4 vẫn thắng Persistence.', '',
             '| Bước AE | Byte TFLite | F1 val yếu | F1 test yếu | p95 host µs |', '|---|---:|---:|---:|---:|']
    rows += ['| '+r['stage']+' | '+' | '.join([str(r['size_bytes']),f(r['val']['f1']),f(r['test']['f1']),f(r['p95_us'],2)])+' |' for r in AC]
    rows += ['', 'Pruning đơn lẻ giảm chất lượng. KD cải thiện validation nhưng test bằng student train từ đầu. INT8 nhỏ hơn nhưng chậm hơn FP32 trên host reference kernel. Cổng nén tương đối đạt không có nghĩa chất lượng anomaly đạt.', '',
             '## 3. RCA', '', '| Model | Macro F1 val | Macro F1 test | Accuracy test |', '|---|---:|---:|---:|']
    rows += ['| '+r['model']+' | '+' | '.join(f(r[k]) for k in ['val_macro_f1','test_macro_f1','test_accuracy'])+' |' for r in RC]
    rows += ['', f"LightGBM teacher được chọn bằng validation. Student INT8 {RD['params']} tham số, {RD['size_bytes']} byte, F1 val/test {f(RD['val_macro_f1_weak'])}/{f(RD['test_macro_f1_weak'])}. Accuracy đọc cùng Majority baseline; chưa hiệu chuẩn confidence. Chỉ nau_an/khoi_dot/bui_tho có đủ nhãn benchmark. Các mã còn lại chưa được học/kiểm chứng đầy đủ.", '',
             '## 4. Nhúng', '', FW['status']+'.', '',
             f"C/Python: {P['ae']['n_rings']} ring từ 20 site, max sai lệch AE={P['ae']['max_abs_error']}, RCA={P['rca']['max_abs_error']:.8g}. Fault PMS không chặn cảnh báo CO2/nhiệt hợp lệ. Ring giá trị 1.920 byte, arena capacity 64 KiB (chưa đo used trên bo).",
             '', f"Linker: RAM tĩnh {FW.get('linked_static_ram_bytes')} byte, flash {FW.get('linked_flash_bytes')} byte. Đây là build benchmark độc lập, chưa Wi-Fi/TLS/OLED. Chưa flash/đo runtime trên chip vì chưa có bo.", '',
             'OTA hiện có bundle/hash/config/golden và thiết kế tích hợp; chưa có ota_agent C hoàn chỉnh hoặc log OTA trên bo. Firmware sản phẩm, LittleFS slot transaction, web/history và push cần ghép với team. Không coi build benchmark là toàn bộ sản phẩm đã hoàn tất.', '',
             '## 5. Bắt đầu trên máy hiện tại', '',
             'Mở `docs/AI_E9_So_sanh_Chon_Nen_Nhung.pptx` và `docs/AI_E9_Bao_cao_Thuc_nghiem.pdf`; xem `reports/*_candidates.csv`, `*_selection.json`, `*_compression.json`.', '',
             'Build lại: `.\\firmware\\Build_AI_E9.ps1`. Khi có bo làm theo `firmware/README.md`. Mọi data/main code ở AI_E9. ZIP bàn giao không chứa bản sao raw data/venv/cache; các phần đó vẫn giữ trên máy và có script tải lại.', '']
    (R/'reports/RESULTS.md').write_text('\n'.join(rows),encoding='utf-8')
    print('WROTE reports/RESULTS.md')
if __name__=='__main__':main()
