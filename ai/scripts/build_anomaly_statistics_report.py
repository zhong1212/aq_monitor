"""Publish frozen-model statistics, integration status and a six-page PDF.

No training or threshold activation occurs here. Every result comes from saved
execution records; engineering exceedances are never renamed medical hazards.
"""
import hashlib
import json
from pathlib import Path
from xml.sax.saxutils import escape

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)
from pypdf import PdfReader

R = Path(__file__).resolve().parents[1]
O = R / 'reports/anomaly_statistics'


def read(path):
    return json.loads((R / path).read_text(encoding='utf-8'))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def n(value, digits=2):
    return f'{value:,.{digits}f}'.replace(',', 'X').replace('.', ',').replace('X', '.')


def pct(value):
    return n(100 * value) + '%'


def main():
    bs = read('reports/anomaly_statistics/bootstrap_interpretation.json')
    cs = read('reports/anomaly_statistics/continuous_summary.json')
    fw = read('reports/firmware_build.json')
    c1 = read('reports/anomaly_v2/alert_policy_test.json')
    c2 = read('reports/anomaly_statistics/c_levels_test.json')
    active = read('models/edge_candidate/anomaly_config.json')
    manifest = read('models/edge_candidate/manifest.json')
    cont = pd.read_csv(O / 'continuous_daily_proxy_results.csv')
    subs = pd.read_csv(O / 'activity_subgroups.csv')
    rooms = read('reports/anomaly_statistics/location_profiles_research.json')
    assert fw['return_code'] == 0 and c1['passed'] and c2['passed']
    hashes = {name: sha(R / 'models/edge_candidate' / name)
              for name in ['anomaly_int8.tflite', 'anomaly_config.json']}
    for name, digest in hashes.items():
        assert digest == manifest['files'][name]['sha256']
    assert not any(p['deployment_approved'] for p in rooms.values())
    assert not cs['medical_hazard_labels_available'] and not cs['weights_changed']
    total_cases = c1['functional_cases'] + c2['functional_cases']
    ci = bs['calibration']['paired_AE_minus_energy']['f1']
    delta = (bs['calibration']['point']['AE_V1']['f1'] -
             bs['calibration']['point']['Positive_energy']['f1'])
    forward_ci = bs['forward_validation']['paired_AE_minus_energy']['f1']
    names = {'AE_V1': 'AE V1 INT8', 'Positive_energy': 'Positive Energy',
             'MLP_supervised_reference': 'MLP có giám sát'}
    decision = {
        'version': 'V3-statistics-and-policy',
        'active_model_changed': False, 'active_threshold_changed': False,
        'active_threshold': active['threshold'], 'active_sha256': hashes,
        'AE_superiority_over_energy_established': False,
        'AE_energy_equivalence_established': False,
        'verified_medical_hazard_recall_available': False,
        'daily_false_alarm_budget_certified': False,
        'research_profiles_approved_for_ai_sound': False,
        'functional_host_C_cases': total_cases,
        'firmware_build': fw,
        'acceptance_scope': 'Research prototype ready for team integration; not product safety acceptance',
    }
    (O / 'release_decision_v3.json').write_text(json.dumps(decision, indent=2, ensure_ascii=False), encoding='utf-8')

    md = [
        '# AI_E9 - Thống kê và logic cảnh báo V3', '',
        '**Giữ Autoencoder V1 INT8; không kích hoạt ngưỡng nghiên cứu. Đã thực hiện bootstrap theo site, tách hoạt động, đường recall/quiet, đánh giá liên tục và bổ sung component C. Chưa đạt nghiệm thu cảnh báo nguy hiểm.**', '',
        '## Quyết định và cách hiểu số liệu', '',
        f"AE active {n(10776,0)} byte, ngưỡng {active['threshold']:.8f}, SHA-256 `{hashes['anomaly_int8.tflite']}`. Không train thêm ở V3; 14 cấu hình V2/V2.1 đã đo trước đó. V1 có F1 calibration cao nhất trong nhóm so sánh không giám sát tại operating point đã chọn, nhưng không đủ bằng chứng khẳng định hơn Positive Energy. Giữ V1 để tiếp tục tích hợp; chưa chứng minh lợi ích chất lượng so với công thức đơn giản.", '',
        'Nhãn dương cũ chỉ gồm nhóm nấu ăn, khói/đốt, đông người và bụi. Quạt/điều hòa, ăn uống, ra/vào được thêm để mô tả ở V3, không phải nguyên nhân đã xác nhận của recall thấp trong bảng cũ. Precision cao trên các nhãn này chỉ là trúng khung có hoạt động, không phải đúng nguy hiểm.', '',
        '## Bootstrap ghép cặp theo địa điểm', '',
        'Lấy mẫu lại cả site (20 site) 5.000 lần, giữ chung các cảm biến và khung của site; hai phương pháp dùng cùng lượt lấy mẫu. Khoảng tin cậy có điều kiện trên ngưỡng đã khóa. Calibration có 7 site có nhãn dương, forward có 6; quiet chỉ có H2. Không suy ra độ bất định báo nhầm giữa các nhà từ một nhà.', '',
        '| Calibration, cùng 1,95% quiet flag | Precision | Recall yếu | F1 | F2 |',
        '|---|---:|---:|---:|---:|',
    ]
    for method, values in bs['calibration']['point'].items():
        md.append(f"| {names[method]} | {pct(values['precision'])} | {pct(values['recall'])} | {n(values['f1'],3)} | {n(values['f2'],3)} |")
    md += [
        '', f"Chênh F1 AE - Energy = {n(delta,4)}; CI 95% [{n(ci['low'],4)}; {n(ci['high'],4)}]. Chưa xác lập hơn/kém tại calibration. CI chồng nhau không chứng minh tương đương; chưa định trước biên tương đương hay kiểm TOST.", '',
        '| Forward, giữ ngưỡng calibration | Precision | Recall yếu | F1 | Quiet flag thực tế |',
        '|---|---:|---:|---:|---:|',
    ]
    for method, values in bs['forward_validation']['point'].items():
        md.append(f"| {names[method]} | {pct(values['precision'])} | {pct(values['recall'])} | {n(values['f1'],3)} | {pct(values['quiet_flag_rate'])} |")
    md += [
        '', f"Forward CI chênh F1 [{n(forward_ci['low'],4)}; {n(forward_ci['high'],4)}] nghiêng về Energy tại các ngưỡng cố định này. Tuy nhiên Energy flag 19,19% quiet so với AE 6,06%; không phải so sánh tại cùng mức báo nhầm ở forward. Không kết luận Energy/AE thống trị trên mọi operating point. MLP là đối chứng có giám sát, không xếp hạng chung với nhóm không giám sát.", '',
        'Đã vẽ 1/2/5/10% ngân sách quiet ở calibration, trục X là quiet flag thực đo trên forward. Đường thay đổi theo operating point; tỷ lệ phút bị gắn cờ khác số đợt cảnh báo/ngày. F2 = 5TP/(5TP + 4FN + FP).', '',
        '## Phân nhóm hoạt động và vị trí', '',
        '| Nhóm AE, forward | Khung | Site | Tỷ lệ gắn cờ | Có biến động proxy |',
        '|---|---:|---:|---:|---:|',
    ]
    labels = {'frying_grilling': 'Chiên/nướng', 'incense': 'Đốt hương', 'candle_smoke': 'Nến/khói',
              'cooking_other': 'Nấu ăn khác', 'fan_ac': 'Quạt/điều hòa (*)', 'eating': 'Ăn uống (*)', 'entry_exit': 'Ra/vào (*)'}
    ae_subs = subs[subs.method == 'AE_V1']
    for row in ae_subs.itertuples():
        md.append(f"| {labels.get(row.activity_subtype,row.activity_subtype)} | {row.frames} | {row.sites} | {pct(row.flag_fraction_activity)} | {pct(row.observable_rise_proxy_fraction)} |")
    md += [
        '', '(*) Không thuộc nhãn dương gốc. Khung có thể trùng nhóm. Không có đủ mẫu crowd/dust forward để suy ra kết quả riêng.', '',
        'Proxy biến động: median 3 phút cuối so với median 60..15 phút trước; PM2.5 tăng ít nhất 1,5 lần và 10 µg/m³, hoặc CO2 tăng 150 ppm, hoặc nhiệt tăng 2°C. Đây là quy ước mô tả; không phải ngưỡng sức khỏe, ground truth hay trần recall thật.', '',
        'Tập con bếp: recall nhãn yếu 39,09%, phòng ngủ 7,95%, cùng ngưỡng toàn cục. Đây là khác biệt mô tả, chưa chứng minh hiệu quả của đổi ngưỡng theo phòng. Chỉ một site có quiet, nên mọi profile vị trí đều fallback toàn cục và deployment_approved=false. Điều kiện nghiên cứu yêu cầu ít nhất 100 quiet frames/3 site ở bảng lấy mẫu; đánh giá liên tục yêu cầu 24 quiet sensor-hours/3 site.', '',
        '## Đánh giá liên tục 1 / 3 / 5', '',
        f"Chấm {n(cs['frames'],0)} phút trên 20 site/48 chuỗi cảm biến; 128 vector kiểm feature khớp tuyệt đối với pipeline cũ. Chỉ dùng validation, tách calibration/forward có purge, không dùng TEST. DALTON Processed có nội suy/làm trơn upstream nên chưa chứng minh xử lý raw-online hoàn toàn nhân quả.", '',
        f"Quiet đủ điều kiện: {n(cs['cal_quiet_sensor_hours'])} giờ-cảm-biến calibration và {n(cs['eval_quiet_sensor_hours'])} giờ-cảm-biến forward, tất cả ở H2. Quiet phải có annotation ngủ/không sự kiện, dưới mức tham chiếu và ngoài cửa sổ dẫn tới sự kiện. Không coi đó là các khoảng an toàn lâm sàng đã xác nhận.", '',
        'Mức tham chiếu kỹ thuật PM2.5 ≥75 µg/m³, CO2 ≥1.500 ppm hoặc nhiệt ≥35°C kéo dài 5 phút, chỉ để thử pipeline. Có 223 event onset đủ điều kiện ở forward; 36 run đã cao khi bắt đầu đoạn được ghi riêng. Alarm bật sau 3 phút liên tiếp, xóa sau 2 phút dưới 0,8×ngưỡng. Một onset cảnh báo mới khớp tối đa một event trong cửa sổ -15..+5 phút; coverage ghi riêng, không dùng alarm kéo dài để nhận trúng mọi sự kiện.', '',
        '| Phương pháp | Mục tiêu calibration /24h | Trúng onset /223 | Recall event tham chiếu | Đợt trong quiet forward | Chuẩn hóa /24 giờ-cảm-biến |',
        '|---|---:|---:|---:|---:|---:|',
    ]
    for row in cont.itertuples():
        md.append(f"| {names[row.method]} | {row.budget_per24_sensor_hours} | {row.timely_new_alarm_hits} | {pct(row.timely_new_alarm_recall)} | {row.quiet_alarm_starts} | {n(row.quiet_proxy_alarm_rate_per24_sensor_hours)} |")
    md += [
        '', 'Chưa phương pháp nào được xác nhận đạt mục tiêu 1/3/5 báo nhầm/ngày. Các số trên là đợt bắt đầu trong annotated quiet, chuẩn hóa theo thời gian quan sát của từng cảm biến; không phải báo nhầm lâm sàng hoặc một ngày lịch thực tế. MLP 1 đợt/9,03 giờ cho điểm 2,66/24h vẫn không đủ để chứng minh đạt 3/5: cận trên Poisson một phía 95% khoảng 12,60, chỉ là tham chiếu có điều kiện trên giả định Poisson. Các cảm biến cùng nhà tương quan; không có CI tổng quát giữa các nhà cho quiet.', '',
        'CI event recall bootstrap theo site (2.000 lượt) nằm trong CSV. Với ngân sách calibration 1, AE 24,22% [13,68%;34,62%], Energy 32,29% [20,19%;42,11%], MLP 25,56% [12,86%;36,36%]. Đây là recall vượt mức kỹ thuật, không phải recall nguy hiểm đã xác nhận. Quiet duty forward của Energy khoảng 31,37%, AE 5,72%, MLP 5,35%; không chỉ đếm số lần bật mà bỏ qua cảnh báo kéo dài.', '',
        '## Component C và build', '',
        '- aq_alert_policy.c: mức PM2.5/PM10/CO2/nhiệt/nhiệt tăng nhanh do team/profile cấp, tách khỏi AI; hysteresis, xử lý từng kênh và lỗi timestamp. Cảm biến lỗi không tự xóa cảnh báo cao đã chốt; AE không phủ quyết đường này.',
        '- aq_ai_levels.c: mức Lưu ý và Cao; debounce/hysteresis, chặn stale/duplicate/future. Tất cả profile nghiên cứu chưa được yêu cầu còi từ AI. alarm_request chỉ được phát với AE, mức cao và profile đã được xác nhận. Caller vẫn quyết định đầu ra qua bus.',
        '- Positive Energy là score tham chiếu/dự phòng trên chip, không phải model mới. Khi AE lỗi, Energy vẫn tạo lưu ý trên màn hình với degraded=true và không yêu cầu còi.',
        '- aq_score_calibration.c: chỉ học score từ giai đoạn bình thường được xác nhận, sensor hợp lệ, không safety_alert. Ring + scratch do caller cấp, có thể đặt PSRAM; đề xuất ngưỡng luôn approved=false, không sửa ngưỡng sức khỏe hay tự đổi profile. Khuyến nghị 4.320 mẫu phút đủ điều kiện, hai mảng float tốn 33,75 KiB; số mẫu này không bảo đảm mục tiêu báo nhầm/ngày.',
        '- Reset ring/calibration khi chuyển chỗ đặt; tăng generation khi đổi profile để reset debounce. Không tự học trạng thái ô nhiễm kéo dài thành bình thường.', '',
        f"{total_cases} ca chức năng C host đã đạt ({c1['functional_cases']} policy + {c2['functional_cases']} levels/calibration). Positive Energy C/Python khớp trên {c2['energy_parity_vectors']} vector, sai lệch tối đa {c2['energy_max_abs_error']:.3g}. Đây là kiểm chức năng và tính đúng tính toán, không phải độ chính xác trên bo.", '',
        f"Build ESP32-S3 thành công: RAM tĩnh linker {n(fw['linked_static_ram_bytes'],0)} byte, flash linker {n(fw['linked_flash_bytes'],0)} byte; firmware.bin {n(fw['binaries']['firmware.bin']['size_bytes'],0)} byte. Chưa có bo nên chưa đo Invoke/arena/peak RAM thực tế; benchmark chưa bật Wi-Fi/TLS/OLED. Component không đọc sensor, không điều khiển GPIO và không tự publish MQTT. OTA firmware/model, LittleFS và toàn hệ thống vẫn cần ghép và kiểm trên bo.", '',
        '## Bắt đầu thực chiến', '',
        '1. Giữ model/config V1 active. Đọc aq_runtime_result, đưa score và thời gian nguồn vào aq_ai_levels_step; aq_alert_step chạy theo nhịp sensor độc lập. Chỉ dùng từng tín hiệu UI/bus đã phân tách.',
        '2. Thu dữ liệu máy nhóm liên tục; log chỗ đặt, chất lượng sensor, lịch sử score và từng đợt cảnh báo. Gắn nhãn PM/CO2/nhiệt/fault theo khoảng start/end và người xác nhận; nhãn chưa rõ giữ unknown. Không tạo thử tình huống nguy hiểm để lấy nhãn.',
        '3. Chốt trước mục tiêu recall/event delay và báo nhầm/ngày; tách ngày/site hiệu chuẩn với ngày/site nghiệm thu mới. Đo cả số đợt và thời gian cảnh báo chiếm dụng. Khi có nhãn đáng tin mới xác nhận profile và đánh giá lại lợi ích AE so với Energy.',
        '4. Khi có bo, thu log BENCH và golden vectors, sau đó đo lại dưới tải Wi-Fi/TLS/OLED/OTA. Chỉ log chip mới xác nhận tài nguyên đích.', '',
        '## Giới hạn sức khỏe và nguồn', '',
        'WHO PM2.5 15 µg/m³ là trung bình 24 giờ, không phải nhãn nguy hiểm tức thời. SCD41 đo CO2 (kèm nhiệt/ẩm), không đo CO; dải CO2 có thông số độ chính xác là 400-5.000 ppm, không lấy dải output rộng hơn làm bảo đảm độ chính xác. Thiết bị nghiên cứu chưa thay thế hệ thống báo khói/CO đạt chuẩn. Đường ngưỡng tất định không chứng minh recall nguy hiểm thực tế 100% vì vẫn phụ thuộc sensor, sampling, nguồn điện và bộ ngưỡng phù hợp.', '',
        '- DALTON: https://github.com/prasenjit52282/dalton-dataset',
        '- WHO: https://www.who.int/teams/environment-climate-change-and-health/air-quality-and-health/health-impacts/types-of-pollutants',
        '- Sensirion: https://sensirion.com/products/catalog/SCD41',
        '- F-beta: https://scikit-learn.org/stable/modules/generated/sklearn.metrics.fbeta_score.html',
        '- Tuning threshold: https://scikit-learn.org/stable/modules/classification_threshold.html', '',
        '## Tái lập và tệp bàn giao', '',
        '```powershell', '.\\Run_AI_E9.ps1 -Stage Statistics', '.\\.venv\\Scripts\\python.exe scripts/verify_alert_policy.py', '.\\firmware\\Build_AI_E9.ps1', '```', '',
        '`reports/anomaly_statistics/frame_scores.csv.gz`: 40.000 khung có score/nhãn/site/hoạt động/giá trị sensor. label_known=false và weak_target trống nghĩa là chưa có nhãn, không phải normal. `data/anomaly_continuous/continuous_frame_scores.csv.gz`: chuỗi liên tục đã chấm. Các CSV/JSON bootstrap, curve, event, profile và quyết định ở reports/anomaly_statistics. Dữ liệu đầy đủ và mã chính ở AI_E9; ZIP không nhân đôi raw/venv.', '',
        '**Kết luận:** đủ để tiếp tục ghép và demo prototype có giới hạn rõ ràng; chưa đủ để nghiệm thu cảnh báo sức khỏe. V1/V2 là snapshot lịch sử, báo cáo V3 là trạng thái thống kê/policy hiện tại.', '',
    ]
    (O / 'RESULTS_V3.md').write_text('\n'.join(md), encoding='utf-8')

    for name, filename in [('E9Arial', 'arial.ttf'), ('E9Bold', 'arialbd.ttf')]:
        pdfmetrics.registerFont(TTFont(name, 'C:/Windows/Fonts/' + filename))
    pdfmetrics.registerFontFamily('E9Arial', normal='E9Arial', bold='E9Bold')
    ink, teal = colors.HexColor('#17323d'), colors.HexColor('#007f79')
    styles = {
        key: ParagraphStyle(key, fontName='E9Bold' if key in ['title','head','th'] else 'E9Arial',
                            fontSize=size, leading=leading, spaceAfter=7,
                            textColor=colors.white if key == 'th' else teal if key == 'head' else ink)
        for key, size, leading in [('title',20,25),('head',11.5,16),('body',9.6,13.6),
                                   ('small',8.1,11.1),('cell',8.1,11.1),('th',8.1,11.1)]
    }
    story = []

    def p(text, style='body'):
        story.append(Paragraph(text, styles[style]))

    def h(text):
        p(text, 'head')

    def page(title):
        if story:
            story.append(PageBreak())
        p(title, 'title')

    def table(data, widths):
        cells = [[Paragraph(escape(str(value)), styles['th' if i == 0 else 'cell'])
                  for value in row] for i, row in enumerate(data)]
        t = Table(cells, colWidths=widths, repeatRows=1, hAlign='LEFT')
        t.setStyle(TableStyle([
            ('BACKGROUND',(0,0),(-1,0),ink), ('VALIGN',(0,0),(-1,-1),'TOP'),
            ('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#eff6f5')]),
            ('LEFTPADDING',(0,0),(-1,-1),6),('RIGHTPADDING',(0,0),(-1,-1),6),
            ('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5),
            ('LINEBELOW',(0,0),(-1,0),0.5,teal),
        ]))
        story.extend([t, Spacer(1,9)])

    page('AI_E9 / Thống kê & cảnh báo V3')
    p('<b>Giữ Autoencoder V1 INT8.</b> Đã kiểm lại thống kê và logic nhúng; chưa có bằng chứng đủ để khẳng định AE tốt hơn Positive Energy hoặc đạt nghiệm thu cảnh báo nguy hiểm.')
    table([['Hạng mục','Trạng thái'],
           ['Model active','10.776 byte (10,52 KiB), INT8; ngưỡng 0,27427977; weights/config giữ nguyên'],
           ['Đã chạy V3','Bootstrap site; nhóm hoạt động; đường 1/2/5/10%; chuỗi liên tục cho mục tiêu 1/3/5; component C'],
           ['Kết luận chất lượng','Chưa chứng minh AE hơn Energy; cũng chưa chứng minh tương đương. Profile nghiên cứu chưa kích hoạt yêu cầu còi từ AI'],
           ['Phần nhúng',f'{total_cases} ca C host đạt; build ESP32-S3 thành công. Chưa có số đo chip'],
           ['Phạm vi bàn giao','Prototype/component để ghép team, có code và dữ liệu kiểm; chưa nghiệm thu sản phẩm sức khỏe']],[122,389])
    h('Ba loại số đo cần phân biệt')
    p('<b>Activity recall:</b> tỷ lệ khung có hoạt động được gắn cờ. Nhãn dương cũ gồm nấu ăn, khói/đốt, đông người, bụi. Quạt/điều hòa, ăn uống, ra/vào là nhóm mô tả mới; không nằm trong nhãn dương cũ.')
    p('<b>Quiet frame flag:</b> phần trăm phút quiet bị gắn cờ. Một đợt kéo dài có thể gắn cờ nhiều phút; vì thế 2% quiet flag không quy trực tiếp thành báo nhầm/ngày.')
    p('<b>Reference-event recall:</b> bắt onset vượt mức kỹ thuật theo quy ước đánh giá. Chưa có nhãn nguy hiểm được xác nhận nên không gọi đây là recall nguy hiểm.')
    h('Vì sao vẫn giữ V1?')
    p('Trong 14 cấu hình/score V2/V2.1, AE V1 có F1 calibration cao nhất trong nhóm không giám sát tại operating point đã chọn; các biến thể train lại chưa cải thiện. V3 giữ artifact để tiếp tục tích hợp, đồng thời duy trì Energy làm baseline và dự phòng. Khả năng học tương quan/OTA không tự chứng minh lợi ích chất lượng.')
    p('Nguồn Processed DALTON có nội suy/làm trơn upstream. Validation/test từng được quan sát trước đây; V3 là nghiên cứu trên benchmark dùng lại, chưa phải một đợt nghiệm thu độc lập.','small')

    page('Bootstrap và đường operating point')
    p('5.000 lượt lấy mẫu lại theo site, dùng cùng lượt cho AE và Energy. 20 site trong bootstrap; calibration chỉ 7 site có nhãn dương, forward 6; quiet chỉ một site H2. CI có điều kiện trên ngưỡng cố định, chưa phản ánh sai số chọn ngưỡng hay quần thể nhà mới.','small')
    table([['Calibration\nquiet 1,95%','Precision','Recall yếu','F1','F2'],
           *[[names[k],pct(v['precision']),pct(v['recall']),n(v['f1'],3),n(v['f2'],3)]
             for k,v in bs['calibration']['point'].items()]],[159,88,88,88,88])
    p(f"<b>Chênh F1 AE - Energy {n(delta,4)}; CI 95% [{n(ci['low'],4)}; {n(ci['high'],4)}].</b> Chưa kết luận hơn/kém tại calibration. CI chồng nhau không phải bằng chứng tương đương; chưa kiểm định với biên tương đương định trước.")
    story.append(Image(str(O/'recall_quiet_curve.png'), width=511, height=306.6))
    p('Ngưỡng khóa ở calibration, trục X là quiet flag thực đo ở forward. Tại cal 2%: AE recall 14,65% / quiet 6,06%; Energy 20,14% / quiet 19,19%; MLP supervised 16,48% / quiet 0%.','small')
    p('Forward CI chênh F1 AE - Energy [-0,1140; -0,0062] nghiêng về Energy ở các ngưỡng này, nhưng quiet thực tế khác nhau. Không kết luận thống trị ở cùng báo nhầm; MLP là đối chứng có giám sát. F2 = 5TP/(5TP + 4FN + FP).','small')

    page('Hoạt động và ngưỡng theo vị trí')
    p('Forward, AE tại ngưỡng nghiên cứu khóa từ cal 2%. Tỷ lệ bên dưới là activity flag, không phải recall nguy hiểm. Nhóm có thể trùng; có nhóm chỉ một site.')
    table([['Nhóm','Khung / site','AE flag','Biến động proxy'],
           *[[labels.get(r.activity_subtype,r.activity_subtype),f'{r.frames} / {r.sites}',
              pct(r.flag_fraction_activity),pct(r.observable_rise_proxy_fraction)] for r in ae_subs.itertuples()]],[185,100,105,121])
    p('(*) Quạt/điều hòa, ăn uống, ra/vào không thuộc nhãn dương gốc. Không đủ mẫu riêng crowd/dust forward. Không thể lấy các nhóm này để giải thích chắc chắn vì sao recall cũ thấp.','small')
    h('Proxy tín hiệu thay đổi chỉ để mô tả')
    p('Median 3 phút cuối so với median 60..15 phút trước: PM2.5 tăng ≥1,5 lần và ≥10 µg/m³; hoặc CO2 tăng ≥150 ppm; hoặc nhiệt tăng ≥2°C. Proxy không phải ground truth, tiêu chuẩn sức khỏe hay trần recall. Hoạt động không làm tín hiệu đổi cũng không thể tự gán là an toàn.')
    h('Chưa có profile vị trí được xác nhận')
    p('AE ở bếp: recall yếu 39,09%; phòng ngủ: 7,95%, cùng ngưỡng toàn cục. Khác biệt này mô tả tập con, chưa chứng minh lợi ích đổi ngưỡng. Quiet chỉ từ H2; tất cả profile bếp/phòng ngủ/... đều fallback toàn cục, deployment_approved=false.')
    p('Cổng nghiên cứu theo phòng: ≥100 quiet frames và ≥3 site ở bảng lấy mẫu; với chuỗi liên tục: ≥24 quiet sensor-hours và ≥3 site. Chưa phòng nào đủ. Trên thiết bị, code chỉ đề xuất ngưỡng từ giai đoạn normal được xác nhận, không tự kích hoạt sau vài ngày bất kỳ.')

    page('Đánh giá liên tục: mục tiêu 1 / 3 / 5')
    p(f"{n(cs['frames'],0)} phút, 20 site/48 chuỗi cảm biến; 128 vector feature khớp pipeline cũ, không dùng TEST. Quiet đủ điều kiện chỉ {n(cs['cal_quiet_sensor_hours'])} giờ-cảm-biến cal và {n(cs['eval_quiet_sensor_hours'])} giờ-cảm-biến forward, cùng một site H2.")
    p('<b>Chỉ là tham chiếu kỹ thuật:</b> PM2.5 ≥75 µg/m³, CO2 ≥1.500 ppm hoặc nhiệt ≥35°C liên tục 5 phút. 223 onset đủ điều kiện; 36 run cao từ đầu đoạn được tách riêng. Không coi các mức này là ngưỡng nguy hiểm lâm sàng.','small')
    p('Alarm: 3 phút bật, 2 phút dưới 0,8×ngưỡng để xóa. Một onset cảnh báo mới khớp tối đa một event trong -15..+5 phút. Ngưỡng chọn bằng cal; bảng là forward. Quiet phải có annotation, dưới reference và ngoài cửa sổ dẫn sự kiện.','small')
    table([['Phương pháp','Mục tiêu cal /24h','Trúng /223','Recall event','Đợt quiet','Quy /24h (*)'],
           *[[names[r.method],r.budget_per24_sensor_hours,r.timely_new_alarm_hits,
              pct(r.timely_new_alarm_recall),r.quiet_alarm_starts,n(r.quiet_proxy_alarm_rate_per24_sensor_hours)] for r in cont.itertuples()]],[136,78,67,80,64,86])
    p('(*) Theo 9,03 giờ-cảm-biến quiet quan sát, không phải báo nhầm đã xác nhận/ngày lịch. Một nhà, nhiều sensor tương quan. Chưa xác nhận phương pháp nào đạt mục tiêu 1/3/5. MLP 1 đợt vẫn có cận Poisson một phía 95% khoảng 12,60/24h (chỉ đúng dưới giả định Poisson).','small')
    p('CI recall event theo site, mục tiêu cal 1: AE 24,22% [13,68%;34,62%], Energy 32,29% [20,19%;42,11%], MLP 25,56% [12,86%;36,36%]. Quiet duty forward: 5,72% / 31,37% / 5,35%. Cần đo cả thời gian cảnh báo chiếm dụng, không chỉ số đợt.','small')

    page('Logic C đã hoàn thành và build đạt')
    table([['Component','Hành vi đã có'],
           ['aq_alert_policy','Ngưỡng PM2.5/PM10/CO2/nhiệt/nhiệt tăng nhanh do team cấp. Từng kênh độc lập, hysteresis, xử lý NaN/timestamp. AE không phủ quyết; lỗi sensor không xóa latch mức cao'],
           ['aq_ai_levels','Lưu ý / Cao; debounce/hysteresis; source timestamp. Profile nghiên cứu không được yêu cầu còi. AE mức cao chỉ yêu cầu khi profile đã xác nhận; caller xử lý bus/đầu ra'],
           ['Positive Energy','Score C trước bước nạp AE. AE lỗi vẫn có lưu ý dự phòng, degraded=true; Energy không yêu cầu còi'],
           ['aq_score_calibration','Caller cấp ring/scratch, ưu tiên PSRAM. Chỉ nhận normal được xác nhận, sensor tốt, không safety_alert. Đề xuất luôn approved=false; không đổi hard limits hay tự active profile']],[132,379])
    p('Khuyến nghị 4.320 mẫu phút normal đủ điều kiện, ring + scratch float = 33,75 KiB. Mẫu từ những ngày chưa xác nhận không được tự coi là normal. Chuyển chỗ đặt: reset calibration; đổi profile: tăng generation để reset debounce. Quantile không bảo đảm số đợt báo/ngày.')
    h('Bằng chứng phần mềm')
    p(f"<b>{total_cases} ca C host đạt</b> = 18 policy + 20 levels/calibration. Energy C/Python: 53 vector, sai lệch tối đa 1,91e-6. Các ca dùng fixture chức năng; không thay cho đánh giá chất lượng AI hay cảm biến thật.")
    table([['Build ESP32-S3','Kết quả'],['RAM tĩnh linker',f"{n(fw['linked_static_ram_bytes'],0)} byte"],
           ['Flash linker',f"{n(fw['linked_flash_bytes'],0)} byte"],['firmware.bin',f"{n(fw['binaries']['firmware.bin']['size_bytes'],0)} byte"],
           ['Đo trên bo','Chưa có bo; chưa đo arena dùng thực tế, Invoke p95, peak SRAM/PSRAM'],
           ['Tải hệ thống','Benchmark chưa bật Wi-Fi/TLS/OLED; không phải firmware sản phẩm tích hợp']],[158,353])
    p('Không can thiệp driver/GPIO/còi/OLED. Caller đưa dữ liệu/monotonic time, nhận kết quả và chuyển qua bus. OTA firmware/model, LittleFS và kiểm rollback phải ghép vào firmware nhóm rồi kiểm trên bo.','small')

    page('Bắt đầu ghép team và chốt nghiệm thu')
    h('Các bước có thể làm ngay')
    p('1. Giữ model/config V1 active. aq_alert_step chạy theo nhịp sensor; aq_ai_levels_step chỉ nhận AI phút mới với timestamp nguồn. Tách safety_alert, context level, sensor_fault và ai_degraded trên bus/UI.')
    p('2. Thu dữ liệu máy nhóm liên tục; log vị trí, sensor quality, score và từng đợt cảnh báo. Gắn nhãn PM/CO2/nhiệt/fault theo start/end, reviewer, nguồn nhãn; chưa rõ giữ unknown. Dùng sự kiện sinh hoạt bình thường, tránh tạo điều kiện nguy hiểm để thử máy.')
    p('3. Khóa mục tiêu recall/event delay và báo nhầm/ngày trước khi chấm. Dùng ngày/site mới cho nghiệm thu; đo số đợt và thời gian cảnh báo chiếm dụng. Khi đủ nhãn đáng tin, mới xác nhận profile và kiểm lại giá trị AE so với Energy.')
    p('4. Khi có bo: chạy golden vectors/BENCH, rồi đo lại dưới Wi-Fi/TLS/OLED/OTA. Chỉ log chip mới xác nhận tài nguyên phần cứng đích.')
    h('Giới hạn diễn giải sức khỏe')
    p('WHO PM2.5 15 µg/m³ là <b>trung bình 24 giờ</b>, không dùng làm nhãn nguy hiểm tức thời. SCD41 đo CO2 (kèm nhiệt/ẩm), không đo CO; dải CO2 có thông số độ chính xác 400-5.000 ppm. Thiết bị nghiên cứu chưa thay thế hệ thống báo khói/CO đạt chuẩn. Ngưỡng tất định không chứng minh recall thực tế 100% vì còn sensor, sampling, nguồn điện và bộ ngưỡng phù hợp.','small')
    h('Tái lập / bàn giao')
    p('Run_AI_E9.ps1 -Stage Statistics; verify_alert_policy.py; firmware/Build_AI_E9.ps1. Mã/dữ liệu chính ở AI_E9. frame_scores.csv.gz có 40.000 khung, score/nhãn/site/hoạt động/PM/CO2/nhiệt. label_known=false, weak_target trống = chưa có nhãn. Chuỗi liên tục và mọi CSV/JSON nằm trong gói mã.','small')
    p('V1/V2 giữ làm snapshot lịch sử; V3 là thống kê/policy mới nhất. Đủ tiếp tục prototype và ghép team; chưa đủ nghiệm thu cảnh báo sức khỏe.','small')
    h('Nguồn phương pháp và thông số')
    sources = [
        ('DALTON official', 'https://github.com/prasenjit52282/dalton-dataset'),
        ('WHO: PM và thời gian trung bình', 'https://www.who.int/teams/environment-climate-change-and-health/air-quality-and-health/health-impacts/types-of-pollutants'),
        ('Sensirion SCD41', 'https://sensirion.com/products/catalog/SCD41'),
        ('scikit-learn: F-beta', 'https://scikit-learn.org/stable/modules/generated/sklearn.metrics.fbeta_score.html'),
        ('scikit-learn: tuning threshold', 'https://scikit-learn.org/stable/modules/classification_threshold.html'),
    ]
    for label, url in sources:
        p(f'<link href="{url}" color="#007f79">{escape(label)}</link>', 'small')
    p('Các số thực nghiệm lấy từ CSV/JSON đã chạy trong AI_E9, không phải số liệu mô phỏng hay số đo chip ước tính.','small')

    def chrome(canvas, doc):
        canvas.setFont('E9Arial', 8)
        canvas.setFillColor(ink)
        canvas.drawString(42, 28, 'AI_E9 / Anomaly V3 / frozen weights, measured evidence')
        canvas.drawRightString(553, 28, str(doc.page))

    output = R / 'docs/AI_E9_Thong_ke_Canh_bao_V3.pdf'
    SimpleDocTemplate(str(output), pagesize=(595.276,841.89), leftMargin=42, rightMargin=42,
                      topMargin=44, bottomMargin=43, title='AI_E9 - Thống kê và logic cảnh báo V3',
                      author='AI_E9').build(story, onFirstPage=chrome, onLaterPages=chrome)
    reader = PdfReader(output)
    text = '\n'.join(page.extract_text() or '' for page in reader.pages)
    assert len(reader.pages) == 6, f'Expected 6 pages, got {len(reader.pages)}'
    assert '\x00' not in text
    result = {'pdf':str(output),'pages':len(reader.pages),'sha256':sha(output),
              'nul_characters':text.count('\x00'),'visual_review_pending':True}
    (O/'document_validation_v3.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result, indent=2, ensure_ascii=True))


if __name__ == '__main__':
    main()
