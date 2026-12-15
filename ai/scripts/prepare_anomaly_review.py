"""Create a small TRAIN-ONLY manual review queue; never auto-assign event truth."""
import json,hashlib,html
from pathlib import Path
import numpy as np,pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
R=Path(__file__).resolve().parents[1];O=R/'data/team_review';O.mkdir(parents=True,exist_ok=True)
V=['pm1','pm25','pm10','co2','temp','rh'];CAUSES=['nau_an','khoi_dot','dong_nguoi','bui_tho']

def main():
    existing=O/'review_queue.csv'
    if existing.exists():
        prior=pd.read_csv(existing,keep_default_na=False)
        cols=[c for c in ['pm_event_label','co2_event_label','heat_event_label','sensor_fault_label','event_start_local','event_end_local','reviewer','notes'] if c in prior]
        if cols and prior[cols].astype(str).apply(lambda s:s.str.strip().ne('')).any().any():
            raise RuntimeError('Existing review labels/notes are preserved. Use a separate output folder before regenerating this queue.')
    d=np.load(R/'data/experiment/anomaly_rca.npz');tr=d['part']==0;meta=pd.read_csv(R/'data/experiment/origins.csv.gz');meta.ts=pd.to_datetime(meta.ts)
    ann=pd.read_csv(R/'data/experiment/annotation_mapping.csv');ann.ts=pd.to_datetime(ann.ts)
    selected=[];used=set()
    def add(i,reason):
        row=meta.iloc[i];a=ann[(ann.base_site==row.site)&(ann.ts<=row.ts)&(ann.ts>row.ts-pd.Timedelta(minutes=30))&(ann.cause_id==int(d['cause'][i]))]
        anchor=a.ts.iloc[-1] if len(a) else row.ts
        hint=a.Label.iloc[-1] if len(a) else ''
        key=(row.site,str(anchor.floor('30min')))
        if key in used:return False
        used.add(key);selected.append((int(i),reason,anchor,hint));return True
    for cid in [0,1,3,2]:
        ids=np.flatnonzero(tr&(d['cause']==cid))
        if not len(ids):continue
        strength=np.max(np.abs(d['AE'][ids]),axis=1);order=ids[np.argsort(strength)]
        for q in ([.25,.9] if cid!=2 else [.5]):
            pos=int(q*(len(order)-1))
            for i in np.r_[order[pos:],order[:pos]]:
                if add(i,'activity_hint_'+CAUSES[cid]):break
    ids=np.flatnonzero(tr&(d['normal']>0))
    for i in ids[np.linspace(0,len(ids)-1,min(2,len(ids)),dtype=int)]:add(i,'annotated_quiet_hint')
    unknown=np.flatnonzero(tr&(d['weak']==0)&(d['normal']==0))
    for col,label in [(9,'high_co2_candidate'),(10,'high_temperature_candidate')]:
        for i in unknown[np.argsort(d['RC'][unknown,col])[::-1]]:
            if add(i,label):break
    raw=pd.read_csv(R/'data/dalton/minute_all.csv.gz',usecols=['site','sensor','ts',*V],dtype={'site':'category','sensor':'category',**{v:'float32' for v in V}});raw.ts=pd.to_datetime(raw.ts)
    groups=raw.groupby(['site','sensor'],observed=True).indices;queue=[];cards=[]
    plt.rcParams.update({'font.family':'Arial','font.size':10})
    for j,(i,reason,anchor,hint) in enumerate(selected,1):
        row=meta.iloc[i];assert d['part'][i]==0
        rid=f'R{j:02d}';g=raw.iloc[groups[(row.site,row.sensor)]];g=g[g.ts.between(row.ts-pd.Timedelta(minutes=79),row.ts+pd.Timedelta(minutes=40))].copy()
        assert len(g)>=80
        g[['ts',*V]].to_csv(O/(rid+'.csv'),index=False)
        x=(g.ts-row.ts).dt.total_seconds()/60;axline=(anchor-row.ts).total_seconds()/60
        fig,axes=plt.subplots(4,1,figsize=(11,9),sharex=True,layout='constrained')
        for v in ['pm1','pm25','pm10']:axes[0].plot(x,g[v],label=v)
        axes[0].set_ylabel('PM (ug/m3)');axes[0].legend(loc='best',ncol=3)
        for a,v,label in zip(axes[1:],['co2','temp','rh'],['CO2 (ppm)','Temperature (C)','RH (%)']):a.plot(x,g[v]);a.set_ylabel(label)
        for a in axes:
            a.axvline(0,color='black',linestyle=':',label='origin');a.axvline(axline,color='#d77615',linestyle='--',label='activity hint');a.grid(alpha=.2)
        axes[-1].set_xlabel('Minutes relative to selected origin (0); dashed orange = annotation hint')
        fig.suptitle(f'{rid} | TRAIN ONLY | {row.site}/{row.sensor} | {row.ts}\n{reason}; activity annotation is not verified pollution truth',fontsize=11)
        fig.savefig(O/(rid+'.png'),dpi=120);plt.close(fig)
        queue.append({'review_id':rid,'partition':'train','site':row.site,'sensor':row.sensor,'origin_local':str(row.ts),'annotation_anchor_local':str(anchor),'selection_reason':reason,'activity_hint':hint,'clock_timezone_assumption':'Asia/Kolkata','pm_event_label':'','co2_event_label':'','heat_event_label':'','sensor_fault_label':'','event_start_local':'','event_end_local':'','reviewer':'','notes':''})
        cards.append(f'<section><h2>{rid} — {html.escape(reason)}</h2><p>{html.escape(hint)} — hint only, labels are blank.</p><img src="{rid}.png" alt="{rid} sensor curves"><p><a href="{rid}.csv">Raw minute window CSV</a></p></section>')
    pd.DataFrame(queue).to_csv(O/'review_queue.csv',index=False,encoding='utf-8-sig')
    (O/'index.html').write_text('<!doctype html><meta charset="utf-8"><title>AI_E9 anomaly review</title><style>body{font:16px Arial;max-width:1100px;margin:36px auto;color:#132e3b}img{width:100%;height:auto}section{margin:50px 0;border-top:1px solid #ddd}</style><h1>TRAIN-ONLY review queue</h1><p>These curves and activity hints are review inputs, not assigned anomaly ground truth. Fill review_queue.csv with per-channel event labels 0, 1 or unknown. Record intervals and reviewer. Future data shown here is for retrospective labeling, never for model input.</p>'+''.join(cards),encoding='utf-8')
    (O/'README.md').write_text('Mở index.html và điền review_queue.csv. Chỉ có mẫu train; chưa tự gán nhãn. Dùng 0/1/unknown riêng cho PM, CO2, nhiệt và lỗi cảm biến; ghi khoảng start/end và người xác nhận. Activity hint chỉ là bối cảnh. Không dùng các nhãn này làm bằng chứng test độc lập. Cần nhiều ngày/site/buổi khác để hiệu chuẩn và đánh giá cuối. Khung có cả tương lai để gán nhãn hồi cứu, không đưa phần tương lai vào feature train/inference.\n',encoding='utf-8')
    print('PREPARED_TRAIN_REVIEW_WINDOWS',len(queue),O)
if __name__=='__main__':main()
