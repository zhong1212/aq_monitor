import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

TZ = "Asia/Ho_Chi_Minh"
MIN_SAMPLES = 8
MIN_MINUTES_PER_HOUR = 45
MIN_HOURS_PER_DAY = 18


def load_raw(path):
    df = pd.read_csv(path)
    df["host_time"] = pd.to_datetime(df["host_time"], utc=True).dt.tz_convert(TZ)
    df = df.sort_values("host_time").reset_index(drop=True)
    df["boot"] = (df["uptime_s"].diff() < 0).cumsum()
    for c in ["pms_ok", "scd_ok", "sht_ok"]:
        df[c] = df[c].astype(int).astype(bool)
    return df


def quality(df):
    n = len(df)
    span_h = (df.host_time.iloc[-1] - df.host_time.iloc[0]).total_seconds() / 3600 if n > 1 else 0
    last = df.groupby("boot")[["pms_frames", "pms_bad", "scd_crc_bad"]].max().sum()
    gaps = df.host_time.diff().dt.total_seconds()
    q = {
        "so_dong": n,
        "thoi_gian_gio": round(span_h, 2),
        "so_lan_khoi_dong": int(df.boot.max() + 1),
        "pms_ok_%": round(100 * df.pms_ok.mean(), 1),
        "scd_ok_%": round(100 * df.scd_ok.mean(), 1),
        "sht_ok_%": round(100 * df.sht_ok.mean(), 1),
        "pms_khung_loi_%": round(100 * last.pms_bad / max(1, last.pms_frames + last.pms_bad), 2),
        "scd_loi_crc": int(last.scd_crc_bad),
        "khoang_mat_du_lieu_>30s": int((gaps > 30).sum()),
    }
    return q


def to_minutes(df, warmup_s):
    d = df[df.uptime_s >= warmup_s].copy()
    d["minute"] = d.host_time.dt.floor("min")
    g = d.groupby("minute")
    pms = d[d.pms_ok].groupby("minute")[["pm1", "pm25", "pm10", "pm25_cf1"]].mean()
    scd = d[d.scd_ok].groupby("minute")[["co2", "temp_scd", "rh_scd"]].mean()
    sht = d[d.sht_ok].groupby("minute")[["temp_sht", "rh_sht"]].mean()
    cnt = pd.DataFrame({
        "n": g.size(),
        "n_pms": g.pms_ok.sum(),
        "n_scd": g.scd_ok.sum(),
        "n_sht": g.sht_ok.sum(),
    })
    m = cnt.join(pms).join(scd).join(sht)
    m["pms_ok"] = m.n_pms >= MIN_SAMPLES
    m["scd_ok"] = m.n_scd >= MIN_SAMPLES
    m["sht_ok"] = m.n_sht >= MIN_SAMPLES
    m["temp"] = np.where(m.sht_ok, m.temp_sht, m.temp_scd)
    m["rh"] = np.where(m.sht_ok, m.rh_sht, m.rh_scd)
    return m


def write_jsonl(m, path):
    with open(path, "w", encoding="utf-8") as f:
        for ts, r in m.iterrows():
            ok = bool(r.pms_ok and r.scd_ok and np.isfinite(r.temp) and np.isfinite(r.rh))
            rec = {"ts": ts.isoformat(), "flags": {"pms_ok": bool(r.pms_ok), "scd_ok": bool(r.scd_ok)}}
            for k in ["pm1", "pm25", "pm10", "co2", "temp", "rh"]:
                v = r[k]
                rec[k] = round(float(v), 2) if ok and np.isfinite(v) else None
            f.write(json.dumps(rec) + "\n")


def sanity(m):
    v = m[m.pms_ok & m.scd_ok]
    out = {}
    if len(v):
        out["pm25_trung_vi"] = round(float(v.pm25.median()), 1)
        out["pm25_cao_nhat"] = round(float(v.pm25.max()), 1)
        out["phut_pm1>pm25_hoac_pm25>pm10_%"] = round(100 * float(((v.pm1 > v.pm25 + 1) | (v.pm25 > v.pm10 + 1)).mean()), 2)
        out["co2_phan_vi_2%"] = round(float(v.co2.quantile(0.02)), 0)
        out["co2_trung_vi"] = round(float(v.co2.median()), 0)
    b = m[m.sht_ok & m.scd_ok]
    if len(b):
        out["chenh_nhiet_scd_tru_sht_C"] = round(float((b.temp_scd - b.temp_sht).median()), 2)
        out["chenh_am_scd_tru_sht_%"] = round(float((b.rh_scd - b.rh_sht).median()), 1)
        out["do_am_sht_trung_vi_%"] = round(float(b.rh_sht.median()), 1)
    return out


def load_station(path, hour_mark):
    s = pd.read_csv(path)
    cols = {c.lower().strip(): c for c in s.columns}
    if "date (lt)" in cols:
        t = pd.to_datetime(s[cols["date (lt)"]], format="mixed")
        vcol = cols.get("raw conc.") or cols.get("nowcast conc.")
        v = pd.to_numeric(s[vcol], errors="coerce")
    else:
        tcol = cols.get("time") or cols.get("thoi_gian") or s.columns[0]
        vcol = cols.get("pm25") or cols.get("pm2.5") or s.columns[1]
        t = pd.to_datetime(s[tcol], format="mixed")
        v = pd.to_numeric(s[vcol], errors="coerce")
    if getattr(t.dt, "tz", None) is None:
        t = t.dt.tz_localize(TZ)
    else:
        t = t.dt.tz_convert(TZ)
    if hour_mark == "end":
        t = t - pd.Timedelta(hours=1)
    st = pd.Series(v.values, index=t.dt.floor("h")).where(lambda x: x >= 0)
    return st[~st.index.duplicated()].dropna()


def stats(dev, ref):
    x = ref.values.astype(float)
    y = dev.values.astype(float)
    n = len(x)
    if n < 3:
        return {"n": n}
    a, b = np.polyfit(x, y, 1)
    r = np.corrcoef(x, y)[0, 1]
    rmse = float(np.sqrt(np.mean((y - x) ** 2)))
    return {
        "n": n,
        "tb_thiet_bi": round(float(y.mean()), 1),
        "tb_tram": round(float(x.mean()), 1),
        "lech_tb": round(float((y - x).mean()), 1),
        "MAE": round(float(np.abs(y - x).mean()), 1),
        "RMSE": round(rmse, 1),
        "NRMSE_%": round(100 * rmse / max(1e-9, float(x.mean())), 0),
        "R2": round(float(r * r), 3),
        "do_doc": round(float(a), 2),
        "he_so_chan": round(float(b), 1),
    }


def epa_check(s):
    if s.get("n", 0) < 3:
        return {}
    return {
        "R2>=0.70": s["R2"] >= 0.70,
        "do_doc_1±0.35": 0.65 <= s["do_doc"] <= 1.35,
        "he_so_chan_-5..5": -5 <= s["he_so_chan"] <= 5,
        "RMSE<=7_hoac_NRMSE<=30%": s["RMSE"] <= 7 or s["NRMSE_%"] <= 30,
    }


def compare(m, station, out_dir, col):
    v = m[m.pms_ok]
    h = v.groupby(v.index.floor("h")).agg(pm=(col, "mean"), n=(col, "size"), rh=("rh", "mean"))
    h = h[h.n >= MIN_MINUTES_PER_HOUR]
    res = {"cot_thiet_bi": col}
    lags = {}
    for lag in (-1, 0, 1):
        st = station.copy()
        st.index = st.index + pd.Timedelta(hours=lag)
        j = h.join(st.rename("ref"), how="inner")
        if len(j) >= 3:
            lags[lag] = round(float(np.corrcoef(j.pm, j.ref)[0, 1]), 3)
    res["R_theo_do_lech_gio"] = lags
    j = h.join(station.rename("ref"), how="inner")
    res["theo_gio"] = stats(j.pm, j.ref)
    for name, mask in [("gio_RH<80", j.rh < 80), ("gio_RH>=80", j.rh >= 80)]:
        res[name] = stats(j.pm[mask], j.ref[mask])
    jd = j.copy()
    jd["day"] = jd.index.floor("D")
    d = jd.groupby("day").agg(pm=("pm", "mean"), ref=("ref", "mean"), n=("pm", "size"))
    d = d[d.n >= MIN_HOURS_PER_DAY]
    res["theo_ngay"] = stats(d.pm, d.ref)
    res["muc_tieu_EPA_theo_ngay"] = epa_check(res["theo_ngay"])
    s = res["theo_gio"]
    if s.get("n", 0) >= 3 and s["do_doc"] > 0.1:
        corr = (j.pm - s["he_so_chan"]) / s["do_doc"]
        res["cong_thuc_hieu_chinh"] = f"pm25_dung = ({col} - {s['he_so_chan']}) / {s['do_doc']}"
        res["MAE_sau_hieu_chinh_tren_chinh_du_lieu_nay"] = round(float(np.abs(corr - j.ref).mean()), 1)
    j.to_csv(os.path.join(out_dir, f"so_sanh_theo_gio_{col}.csv"))
    plot(j, d, out_dir, col)
    return res


def plot(j, d, out_dir, col):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return
    fig, ax = plt.subplots(1, 2, figsize=(13, 4.5), gridspec_kw={"width_ratios": [2.2, 1]})
    ax[0].plot(j.index, j.ref, label="Trạm", color="#444444")
    ax[0].plot(j.index, j.pm, label="Thiết bị", color="#d9480f")
    ax[0].set_ylabel("PM2.5 (µg/m³), trung bình giờ")
    ax[0].legend()
    ax[0].grid(alpha=0.3)
    lim = float(max(j.ref.max(), j.pm.max())) * 1.05
    ax[1].scatter(j.ref, j.pm, s=12, alpha=0.6, color="#d9480f")
    ax[1].plot([0, lim], [0, lim], "--", color="#888888", label="1:1")
    ax[1].set_xlim(0, lim)
    ax[1].set_ylim(0, lim)
    ax[1].set_xlabel("Trạm (µg/m³)")
    ax[1].set_ylabel("Thiết bị (µg/m³)")
    ax[1].legend()
    ax[1].grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, f"so_sanh_tram_{col}.png"), dpi=130)
    plt.close(fig)


def print_block(title, d):
    print(f"\n== {title}")
    print(json.dumps(d, ensure_ascii=False, indent=2, default=str))


def main():
    ap = argparse.ArgumentParser(description="Đánh giá số đo của AirGuard-E9")
    ap.add_argument("log", nargs="+", help="một hay nhiều file CSV do log_serial.py ghi")
    ap.add_argument("--station", help="CSV PM2.5 theo giờ của trạm")
    ap.add_argument("--station-hour", choices=["start", "end"], default="start",
                    help="giờ ghi trong file trạm là đầu giờ (start) hay cuối giờ (end)")
    ap.add_argument("--warmup", type=float, default=60, help="bỏ số giây đầu sau mỗi lần khởi động")
    ap.add_argument("--out-dir", default="reports")
    a = ap.parse_args()
    os.makedirs(a.out_dir, exist_ok=True)
    df = pd.concat([load_raw(p) for p in a.log]).sort_values("host_time").reset_index(drop=True)
    df["boot"] = (df["uptime_s"].diff() < 0).cumsum()
    q = quality(df)
    m = to_minutes(df, a.warmup)
    m.to_csv(os.path.join(a.out_dir, "phut.csv"))
    write_jsonl(m, os.path.join(a.out_dir, "phut.jsonl"))
    s = sanity(m)
    report = {"chat_luong_du_lieu": q, "kiem_tra_hop_ly": s}
    print_block("Chất lượng dữ liệu", q)
    print_block("Kiểm tra hợp lý (không cần trạm)", s)
    if a.station:
        st = load_station(a.station, a.station_hour)
        for col in ["pm25", "pm25_cf1"]:
            r = compare(m, st, a.out_dir, col)
            report[f"so_voi_tram_{col}"] = r
            print_block(f"So với trạm ({col})", r)
    with open(os.path.join(a.out_dir, "bao_cao.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2, default=str)
    print(f"\nĐã lưu: {a.out_dir}/bao_cao.json, phut.csv, phut.jsonl" + (", ảnh so_sanh_tram_*.png" if a.station else ""))


if __name__ == "__main__":
    sys.exit(main())
