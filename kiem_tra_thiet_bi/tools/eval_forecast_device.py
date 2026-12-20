import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

DALTON_TEST_MAE = {
    "pm25_+30": (12.77, 10.33),
    "pm25_+60": (17.28, 13.94),
    "co2_+30": (50.64, 45.21),
    "co2_+60": (72.56, 61.48),
}


def main():
    ap = argparse.ArgumentParser(description="Chấm model dự báo LightGBM trên dữ liệu đo của thiết bị")
    ap.add_argument("minutes", help="reports/phut.jsonl do report_sensors.py tạo")
    ap.add_argument("--ai-dir", required=True, help="thư mục ai/ của nhánh nguoi3/ai-ota")
    ap.add_argument("--step", type=int, default=5, help="cứ bao nhiêu phút chấm một lần")
    ap.add_argument("--out", default="reports/du_bao_tren_thiet_bi.csv")
    a = ap.parse_args()
    sys.path.insert(0, os.path.join(os.path.abspath(a.ai_dir), "cloud"))
    from forecast_worker import ForecastRuntime
    from team_contract import normalize_minute

    recs = {}
    with open(a.minutes, encoding="utf-8") as f:
        for line in f:
            try:
                r = normalize_minute(line)
            except (ValueError, KeyError, TypeError):
                continue
            recs[r["ts"]] = r
    if not recs:
        sys.exit("Không có phút hợp lệ nào")
    times = sorted(recs)
    runtime = ForecastRuntime()
    rows = []
    run = 0
    prev = None
    for t in times:
        run = run + 1 if prev is not None and t - prev == 60 else 1
        prev = t
        if run < 80 or (t // 60) % a.step:
            continue
        if t + 1800 not in recs or t + 3600 not in recs:
            continue
        window = [recs[t - 60 * k] for k in range(79, -1, -1)]
        p = runtime.predict(window, tz="Asia/Ho_Chi_Minh")
        if p is None:
            continue
        now = recs[t]
        rows.append({
            "ts": pd.Timestamp(t, unit="s", tz="Asia/Ho_Chi_Minh").isoformat(),
            "pm25_now": now["pm25"], "co2_now": now["co2"],
            "pm25_pred_30": p["pm25"][0], "pm25_pred_60": p["pm25"][1],
            "co2_pred_30": p["co2"][0], "co2_pred_60": p["co2"][1],
            "pm25_true_30": recs[t + 1800]["pm25"], "pm25_true_60": recs[t + 3600]["pm25"],
            "co2_true_30": recs[t + 1800]["co2"], "co2_true_60": recs[t + 3600]["co2"],
        })
    if not rows:
        sys.exit("Chưa đủ dữ liệu: cần ít nhất 80 phút liên tục trước và 60 phút liên tục sau một thời điểm (tổng khoảng 140 phút không đứt)")
    d = pd.DataFrame(rows)
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    d.to_csv(a.out, index=False)
    print(f"Số thời điểm chấm: {len(d)} (từ {d.ts.iloc[0]} đến {d.ts.iloc[-1]})\n")
    print(f"{'Mục tiêu':<10}{'MAE giữ nguyên':>16}{'MAE LightGBM':>14}{'Cải thiện':>11}   | DALTON test: giữ nguyên / LightGBM")
    result = {}
    for v in ["pm25", "co2"]:
        for h in [30, 60]:
            true = d[f"{v}_true_{h}"]
            mae_m = float(np.abs(d[f"{v}_pred_{h}"] - true).mean())
            mae_p = float(np.abs(d[f"{v}_now"] - true).mean())
            gain = 100 * (1 - mae_m / mae_p) if mae_p > 0 else float("nan")
            key = f"{v}_+{h}"
            ref = DALTON_TEST_MAE[key]
            result[key] = {"MAE_giu_nguyen": round(mae_p, 2), "MAE_LightGBM": round(mae_m, 2), "cai_thien_%": round(gain, 1)}
            print(f"{key:<10}{mae_p:>16.2f}{mae_m:>14.2f}{gain:>10.1f}%   | {ref[0]} / {ref[1]}")
    with open(a.out.replace(".csv", ".json"), "w", encoding="utf-8") as f:
        json.dump({"so_thoi_diem": len(d), "ket_qua": result}, f, ensure_ascii=False, indent=2)
    print(f"\nĐã lưu {a.out}")


if __name__ == "__main__":
    main()
