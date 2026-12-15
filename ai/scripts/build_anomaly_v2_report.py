"""Write measured V2 results and a compact supplementary PDF. No new fitting."""
import json,hashlib,re
from pathlib import Path
from reportlab.platypus import SimpleDocTemplate,Paragraph,Table,TableStyle,Spacer,PageBreak,Preformatted
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib import colors
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
R=Path(__file__).resolve().parents[1]
def read(p):return json.loads((R/p).read_text(encoding='utf-8'))
def pct(x):return f'{100*x:.2f}%'.replace('.',',')
def num(x,n=2):return 'n/a' if x is None else f'{x:,.{n}f}'.replace(',','X').replace('.',',').replace('X','.')
def main():
    rows=read('reports/anomaly_v21/candidates_measured.json');r=read('reports/anomaly_v2/selected_result.json');fw=read('reports/firmware_build.json');tests=read('reports/anomaly_v2/alert_policy_test.json');audit=read('data/anomaly_v2/label_audit_summary.json')
    assert fw['return_code']==0 and tests['passed'] and not r['forward_guard_passed']
    manifest=read('models/edge_candidate/manifest.json');active=read('models/edge_candidate/anomaly_config.json')
    hashes={}
    for f in ['anomaly_int8.tflite','anomaly_config.json']:
        h=hashlib.sha256((R/'models/edge_candidate'/f).read_bytes()).hexdigest();assert h==manifest['files'][f]['sha256'];hashes[f]=h
    header=(R/'firmware/main/model_config.h').read_text();value=float(re.search(r'AQ_ANOMALY_THRESHOLD\s+([0-9.eE+-]+)f',header).group(1));assert abs(value-active['threshold'])<1e-8
    decision={'promote_new_model':False,'reason':'No new unsupervised candidate beat the frozen V1 on calibration. Retuned V1 failed the forward quiet-flag guard.','active_threshold':active['threshold'],'research_threshold_not_active':r['threshold'],'active_artifact_sha256':hashes,'firmware_embedded_threshold_matches_active_config':True,'functional_policy_cases_passed':tests['functional_cases'],'firmware_build_return_code':fw['return_code'],'pollution_event_ground_truth_verified':False}
    (R/'reports/anomaly_v21/release_decision.json').write_text(json.dumps(decision,indent=2),encoding='utf-8')
    text=['# AI_E9 - Kết quả xử lý anomaly V2', '', '**Đã train/chấm 14 cấu hình, sửa component cảnh báo C và build lại ESP32-S3. Chưa có model mới đạt cổng chất lượng để thay AE V1.**', '',
          'V2 dùng 8.000 normal proxy cân bằng theo 20 site, 2.000 mẫu dừng sớm nằm trong TRAIN, chia theo thời gian và purge 80 phút. Các nhãn hoạt động cũ được giữ nguyên để đối chiếu. Chọn theo calibration ở ngân sách tối đa 2% quiet bị flag; không chọn bằng test. V2.1 là vòng nghiên cứu tiếp theo đã khai báo trước các biến thể hướng tăng và masked prediction. Test/validation từng được xem ở V1 nên đây là benchmark dùng lại, không phải nghiệm thu độc lập mới.', '',
          '| Cấu hình | Recall calibration yếu | F1 calibration yếu | KiB |', '|---|---:|---:|---:|']
    text += [f"| {a['model']} | {pct(a['calibration']['recall'])} | {num(a['calibration']['f1'],3)} | {num(a['model_bytes']/1024)} |" for a in rows]
    text += ['', 'Weak MLP là đối chứng có giám sát, không tham gia xếp hạng không giám sát. Positive deviation energy là phép tính tham chiếu, KiB của JSON cấu hình, không phải mạng neural. File size/runtime khác nhau được ghi đầy đủ trong candidates_measured.csv.', '',
             '## Quyết định sau thử nghiệm', '',
             f"Bản AE cũ vẫn dẫn đầu calibration khi cùng ngân sách quiet. Ngưỡng thử {r['threshold']:.8f} cho recall test nhãn yếu {pct(r['test_reused_benchmark']['recall'])}, so với {pct(r['v1_original_threshold_test']['recall'])} của cấu hình cũ. Tuy nhiên nó flag {r['forward_validation']['quiet_flags']}/{r['forward_validation']['quiet_windows']} quiet ({pct(r['forward_validation']['quiet_flag_rate'])}) ở validation về sau, vượt cổng 2%. Vì vậy **không thay model hoặc ngưỡng active**. Ngưỡng active vẫn {active['threshold']:.8f}, model INT8 10.776 byte.", '',
             'Không gộp số test 12,13% này thành thành tích đã nghiệm thu. Đây là sự đánh đổi của ngưỡng trên nhãn yếu. Không tự sửa nhãn hoặc bỏ các mẫu khó để tăng F1.', '',
             '## Phần nhúng đã sửa và kiểm tra', '',
             '- aq_alert_policy.c giữ cảnh báo mức PM2.5/PM10, CO2, nhiệt và nhiệt tăng nhanh độc lập với AE, dùng giới hạn do profile/team truyền vào.',
             '- Hysteresis và số mẫu an toàn liên tiếp giúp tránh bật/tắt liên tục. Lỗi cảm biến hoặc timestamp lặp không tự xóa cảnh báo đã chốt.',
             '- AE tạo context_warning riêng; lỗi model, NaN, warm-up, stale hoặc kết quả AI đến trễ không phủ quyết safety_alert.',
             '- Kiểm từng kênh: PMS lỗi vẫn cảnh báo CO2/nhiệt hợp lệ; CO2 NaN vẫn giữ cảnh báo nhiệt hợp lệ. AI dùng timestamp nguồn thay vì thời gian nhận hàng đợi.',
             f"- {tests['functional_cases']} ca C biên dịch và chạy trên host đã đạt. Đây là kiểm chức năng, không phải recall cảm biến thật.",
             f"- Build ESP32-S3 đạt; RAM tĩnh linker {fw['linked_static_ram_bytes']:,} byte, flash linker {fw['linked_flash_bytes']:,} byte. Chưa flash/đo chip, Wi-Fi/TLS/OLED chưa bật trong benchmark.", '',
             '## Đã rà soát và chuẩn bị sửa nhãn', '',
             f"Danh mục {audit['sensor_event_rows']:,} cặp sự kiện-cảm biến từ {audit['unique_activity_events']} activity events, gồm train/validation và bằng chứng median/peak/delta trước-sau. Tất cả các cặp này có nhiều cảm biến cùng site; annotation nguồn không xác nhận tác động tới từng cảm biến. Không có nhãn pollution-event đã xác nhận được tự thêm.", '',
             '`data/anomaly_v2/event_review_catalog.csv.gz`: danh mục đầy đủ. `review_starter.csv`: bản nhỏ để điền. `data/team_review/index.html`: 11 cửa sổ train có đồ thị/CSV. Điền nhãn riêng PM/CO2/heat/fault, start/end, reviewer và label_source; nhãn chưa rõ giữ unknown. Script validate_reviewed_events.py kiểm schema và biên thời gian, không tự gán normal từ ô trống.', '',
             'Đây là đầu vào cần bổ sung trước khi có thể khẳng định chất lượng sự kiện: nhãn theo kênh đúng trên các khoảng tín hiệu, các đoạn normal liên tục có xác nhận, và một đợt dữ liệu mới để nghiệm thu. Lúc đó mới đo event precision/recall, báo nhầm/ngày và độ trễ sau debounce; số quiet windows hiện tại không quy thành báo nhầm/ngày.', '',
             '## Chạy và ghép với team', '',
             '```powershell', '.\\.venv\\Scripts\\python.exe scripts/train_anomaly_v2.py', '.\\.venv\\Scripts\\python.exe scripts/train_anomaly_v21.py', '.\\.venv\\Scripts\\python.exe scripts/benchmark_anomaly_v2.py', '.\\.venv\\Scripts\\python.exe scripts/verify_alert_policy.py', '.\\firmware\\Build_AI_E9.ps1', '```', '',
             'Gọi aq_alert_step theo nhịp cảm biến (ví dụ 5 giây) và truyền AI.updated chỉ khi có kết quả phút mới, kèm source_monotonic_ms. Đọc safety_alert/context_warning/sensor_fault_bits/ai_degraded rồi gửi qua bus. Component không đọc sensor, không điều khiển GPIO/còi/OLED, không tự publish MQTT. RCA chỉ được kích hoạt khi có trigger; ví dụ replay đã bỏ ép RCA khi idle.', '',
             'Tài liệu V1 vẫn là snapshot benchmark ban đầu. Báo cáo V2 này và firmware/release là trạng thái phần mềm mới nhất; model V1 active chưa đổi. Các ngưỡng số trong ca kiểm tra là fixture chức năng, không phải tiêu chuẩn sức khỏe.', '',
             'Nguồn phương pháp: [DALTON metadata/annotation](https://github.com/prasenjit52282/dalton-dataset#attributes), [Keras normal reconstruction AE](https://keras.io/examples/timeseries/timeseries_anomaly_detection/), [scikit-learn chọn ngưỡng](https://scikit-learn.org/stable/modules/classification_threshold.html). Số liệu là kết quả thực thi trong AI_E9.', '']
    (R/'reports/anomaly_v21/RESULTS_V2.md').write_text('\n'.join(text),encoding='utf-8')
    for n,f in [('E9Arial','arial.ttf'),('E9Bold','arialbd.ttf')]:pdfmetrics.registerFont(TTFont(n,'C:/Windows/Fonts/'+f))
    pdfmetrics.registerFontFamily('E9Arial',normal='E9Arial',bold='E9Bold')
    ink=colors.HexColor('#132e3b');teal=colors.HexColor('#007f7a');line=colors.HexColor('#d5e2e5')
    st={k:ParagraphStyle(k,fontName='E9Bold' if k in ['title','head','th'] else 'E9Arial',fontSize=z,leading=l,spaceAfter=7,textColor=colors.white if k=='th' else teal if k=='head' else ink) for k,z,l in [('title',21,26),('head',12,16),('body',10,14),('small',8.2,11),('cell',8.2,11),('th',8.2,11)]};story=[]
    def p(t,k='body'):story.append(Paragraph(t,st[k]))
    def h(t):p(t,'head')
    def page(title):
        if story:story.append(PageBreak())
        p(title,'title')
    def table(data,widths):
        t=Table([[Paragraph(str(v),st['th' if i==0 else 'cell']) for v in row] for i,row in enumerate(data)],colWidths=widths,repeatRows=1,hAlign='LEFT');t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),ink),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#f1f7f7')]),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),6),('RIGHTPADDING',(0,0),(-1,-1),6),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5),('INNERGRID',(0,1),(-1,-1),.3,line)]));story.extend([t,Spacer(1,9)])
    page('AI_E9 / Kết quả xử lý anomaly V2')
    p('<b>Đã thực hiện:</b> train/chấm 14 cấu hình, đo artifact/runtime trên laptop, bổ sung cảnh báo C, kiểm trạng thái lỗi và build ESP32-S3. <b>Chưa có model mới qua cổng để thay AE V1.</b>')
    h('Kết quả lựa chọn')
    table([['Hạng mục','Kết quả'],['Train V2','8.000 normal proxy cân bằng 20 site; 2.000 inner-train dừng sớm, purge thời gian'],['Ứng viên','AE thường/tiny/denoising/masked, IF/LOF/SVM, robust và các score tham chiếu; MLP weak supervised ghi riêng'],['Winner calibration','AE V1 frozen, ngưỡng thử 0,09167528 ở cùng ngân sách quiet'],['Test dùng lại',f"Recall nhãn yếu {pct(r['v1_original_threshold_test']['recall'])} -> {pct(r['test_reused_benchmark']['recall'])}, quiet test 0/199 -> 3/199"],['Cổng validation về sau',f"Quiet bị flag {r['forward_validation']['quiet_flags']}/198 = {pct(r['forward_validation']['quiet_flag_rate'])}, vượt 2%: không đạt"],['Bản active','Giữ AE 10.776 byte và ngưỡng 0,27427977. Không kích hoạt ngưỡng nghiên cứu']],[130,381])
    p('Các tập validation/test đã được quan sát ở V1. Kết quả này là nghiên cứu trên benchmark dùng lại, không phải một lần nghiệm thu độc lập mới. Nghiên cứu V2.1 là vòng tiếp theo đã khai báo biến thể trước khi chấm. Không thay nhãn hoạt động thành ground truth ô nhiễm.')
    h('Kết luận thực tế')
    p('Hạ ngưỡng giúp tăng recall nhãn yếu nhưng báo nhiều hơn ở đoạn validation về sau. Các AE train lại chưa thắng mốc cũ theo quy tắc đã khóa. Chất lượng sự kiện của AE vẫn chưa đạt nghiệm thu. Phần mềm cảnh báo mức cao được gia cố độc lập để các lỗi hoặc thiếu sót của AE không chặn cảnh báo PM/CO2/nhiệt.')
    page('Bảng 14 cấu hình đã chạy')
    p('Chọn bằng calibration, tối đa 2% quiet bị flag (thực tế 11/564 = 1,95%). Recall/F1 là theo activity windows, không phải sự kiện ô nhiễm đã xác nhận.','small')
    table([['Cấu hình','Recall %','F1','File KiB','p95 host us','RSS delta MiB'],*[[a['model'],num(a['calibration']['recall']*100),num(a['calibration']['f1'],3),num(a['model_bytes']/1024),num(a['benchmark'].get('p95_us')),num(a['benchmark'].get('load_rss_delta_bytes')/2**20) if a['benchmark'].get('load_rss_delta_bytes') is not None else 'n/a'] for a in rows]],[155,60,50,75,85,86])
    p('Runtime: mạng FP32 dùng ONNX Runtime CPU một luồng; V1 INT8 dùng TFLite host không delegate mặc định, gồm quantize/Invoke/dequantize; cây/LOF/SVM dùng native Python/sklearn. 100 warm-up, 1.000 lần đo. Khác runtime nên không suy ra tốc độ trên ESP. Các score hậu xử lý/feature không nằm trong timing ONNX.','small')
    p('Positive energy là reference đóng, KiB là JSON cấu hình và chưa benchmark như model ML. RSS TFLite chưa được đo riêng, giữ n/a. RSS process không phải arena MCU. MLP supervised không tham gia xếp hạng không giám sát.','small')
    page('Cảnh báo nhúng đã sửa và kiểm chứng')
    table([['Thành phần','Hành vi'],['Mức cao','PM2.5/PM10, CO2, nhiệt và tốc độ tăng nhiệt dùng ngưỡng/profile bên ngoài, độc lập AE'],['Hysteresis','Giữ cảnh báo trong vùng sát ngưỡng; chỉ xóa sau đủ mẫu hợp lệ nằm dưới ngưỡng trừ margin'],['Cảm biến lỗi','Không xóa trạng thái cao đã chốt. PMS lỗi vẫn giữ CO2/nhiệt; một giá trị NaN không tắt kênh khác hợp lệ'],['Model lỗi / stale','ai_degraded và context_warning riêng; safety_alert không bị AE phủ quyết'],['Timestamp AI','Dùng thời gian nguồn; kết quả đến trễ/future timestamp không được coi là mới'],['Nhịp gọi','aq_alert_step mỗi nhịp sensor; AI.updated chỉ cho kết quả phút mới; caller giữ bus/driver/đầu ra']],[121,390])
    p(f"<b>{tests['functional_cases']} ca C host đã đạt</b>: warm-up, từng chỉ số cao, nhiệt tăng nhanh, PMS lỗi kèm CO2/nhiệt cao, hysteresis, mẫu lỗi, timestamp lặp/gap, AI NaN/stale/đến trễ và cảnh báo context. Đây là fixture chức năng, không phải chứng minh độ chính xác AI.")
    p(f"<b>Build ESP32-S3 thành công.</b> RAM tĩnh linker {num(fw['linked_static_ram_bytes'],0)} byte; flash linker {num(fw['linked_flash_bytes'],0)} byte. Chưa có bo để flash/đo p95, arena thực dùng và peak Wi-Fi/TLS/OLED. Project vẫn là benchmark/component AI, không phải firmware sản phẩm đã tích hợp mọi phần.")
    p('Model/config active khớp hash manifest. Threshold nhúng khớp cấu hình active. OTA firmware/LittleFS transaction và web/app vẫn thuộc bước tích hợp theo tài liệu V1; không tuyên bố phần đó đã được nghiệm thu trên bo.','small')
    p('Đã đối chiếu 7 mạng Keras/ONNX trên 32 vector train mỗi mạng, gồm input masked và output sigmoid của MLP reference. Sai lệch tối đa 5,96e-8, đạt tolerance atol/rtol 1e-4. Đây là kiểm tính đúng của export, không phải số đo chất lượng phát hiện.','small')
    page('Nhãn đã rà soát và bước để chốt chất lượng')
    p(f"Đã tạo danh mục <b>{num(audit['sensor_event_rows'],0)} cặp sự kiện-cảm biến</b> từ <b>{audit['unique_activity_events']} activity events</b>: 2.698 train và 632 validation. Có median/peak/delta trước-sau, không có score model để người gán nhãn nhìn theo. Annotation nguồn chỉ ở cấp site; tác động tới từng cảm biến chưa xác nhận.")
    table([['Tệp trong AI_E9','Cách dùng'],['data/anomaly_v2/event_review_catalog.csv.gz','Danh mục đầy đủ, label để trống; không tự gán normal hoặc anomaly'],['data/anomaly_v2/review_starter.csv','Bản nhỏ để điền nhãn theo kênh, interval, reviewer và nguồn nhãn'],['data/team_review/index.html','11 cửa sổ train có đồ thị/CSV để khởi đầu rà soát'],['scripts/validate_reviewed_events.py','Kiểm nhãn 0/1/unknown, biên train/validation/test và người xác nhận'],['reports/anomaly_v21/','CSV/JSON đo được, selection, release decision và RESULTS_V2.md']],[222,289])
    p('Cần nhãn PM-event/CO2-event/heat-event/fault riêng, có start/end; hoạt động chỉ là bối cảnh RCA. Giữ unknown khi không xác nhận được. Đánh giá trên các sự kiện và các đoạn normal liên tục có xác nhận; công bố event precision/recall, báo nhầm/ngày, median/p95 độ trễ và số sự kiện từng loại. Không quy quiet windows lấy mẫu thành báo nhầm/ngày.')
    p('Chưa có nhãn sự kiện đã xác nhận nên pipeline không thể cấp kết luận nghiệm thu tự động. Đây là thiếu đầu vào đánh giá, không được thay bằng số tự gán. Khi có bo, thu một đợt dữ liệu mới để kiểm lại toàn hệ thống; nguồn DALTON Processed có nội suy upstream nên chưa chứng minh raw-online causality.')
    h('Tái lập')
    p('Chạy train_anomaly_v2.py, train_anomaly_v21.py, benchmark_anomaly_v2.py, verify_alert_policy.py rồi firmware/Build_AI_E9.ps1. Số liệu V1 được giữ để đối chiếu. Model active không đổi; firmware/release chứa binary mới có alert policy.')
    p('Nguồn: github.com/prasenjit52282/dalton-dataset; keras.io/examples/timeseries/timeseries_anomaly_detection/; scikit-learn.org/stable/modules/classification_threshold.html. Mọi số trong bảng do script AI_E9 thực thi.','small')
    def chrome(c,doc):c.setFont('E9Arial',8);c.setFillColor(ink);c.drawString(42,28,'AI_E9 / Anomaly V2 / kết quả laptop tách riêng ESP32');c.drawRightString(553,28,str(doc.page))
    out=R/'docs/AI_E9_Anomaly_V2_Ket_qua.pdf';SimpleDocTemplate(str(out),pagesize=(595.276,841.89),leftMargin=42,rightMargin=42,topMargin=45,bottomMargin=43,title='AI_E9 - Kết quả xử lý anomaly V2').build(story,onFirstPage=chrome,onLaterPages=chrome)
    print(out)
if __name__=='__main__':main()
