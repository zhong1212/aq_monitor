"""Build an evidence-first event review catalog; never invent anomaly truth.
Activity annotations are attached to a SITE, so each sensor needs its own review.
Only original train/validation periods are included in this repair catalog.
"""
import json,hashlib
from pathlib import Path
import numpy as np,pandas as pd
R=Path(__file__).resolve().parents[1];O=R/'data/anomaly_v2';O.mkdir(parents=True,exist_ok=True)
V=['pm1','pm25','pm10','co2','temp','rh']
def main():
    for target in [O/'review_starter.csv',O/'event_review_catalog.csv.gz']:
        if target.exists():
            prior=pd.read_csv(target,keep_default_na=False)
            cols=[c for c in ['pm_event_label','co2_event_label','heat_event_label','sensor_fault_label','event_start_local','event_end_local','reviewer','review_notes'] if c in prior]
            if cols and prior[cols].astype(str).apply(lambda s:s.str.strip().ne('')).any().any():
                raise RuntimeError('Existing reviewed labels are preserved: '+str(target))
    ann=pd.read_csv(R/'data/experiment/annotation_mapping.csv');ann.ts=pd.to_datetime(ann.ts)
    splits=json.loads((R/'data/experiment/split_manifest.json').read_text())['sites']
    raw=pd.read_csv(R/'data/dalton/minute_all.csv.gz',usecols=['site','sensor','ts','n_valid',*V],dtype={'site':'category','sensor':'category',**{v:'float32' for v in V}});raw.ts=pd.to_datetime(raw.ts)
    groups={key:g.sort_values('ts').reset_index(drop=True) for key,g in raw.groupby(['site','sensor'],observed=True)}
    site_sensors={s:sorted(k[1] for k in groups if k[0]==s) for s in splits};rows=[]
    for a in ann.itertuples():
        site=a.base_site
        if site not in splits or pd.isna(a.ts) or not (a.cause_id>=0 or a.normal_reference):continue
        b1=pd.Timestamp(splits[site]['b1']);b2=pd.Timestamp(splits[site]['b2']);t=a.ts
        if t+pd.Timedelta(minutes=75)<b1:partition='train'
        elif t>=b1+pd.Timedelta(minutes=80) and t+pd.Timedelta(minutes=75)<b2:partition='validation'
        else:continue
        eid=hashlib.sha256(f'{site}|{t}|{a.Label}|{a.Customer}'.encode()).hexdigest()[:16]
        for sensor in site_sensors[site]:
            g=groups[(site,sensor)];l=int(g.ts.searchsorted(t-pd.Timedelta(minutes=60)));r=int(g.ts.searchsorted(t+pd.Timedelta(minutes=30),side='right'));w=g.iloc[l:r]
            if w.empty:continue
            valid=(w.n_valid>=45)&w[V].notna().all(axis=1);w=w[valid]
            base=w[w.ts<t-pd.Timedelta(minutes=10)];after=w[(w.ts>=t)&(w.ts<t+pd.Timedelta(minutes=30))]
            if len(base)<30 or len(after)<15:continue
            row={'event_id':eid,'site':site,'sensor':sensor,'partition':partition,'annotation_start_local':str(t),'activity_hint':a.Label,'weak_cause_id':int(a.cause_id),'quiet_hint':bool(a.normal_reference),'site_sensor_count':len(site_sensors[site]),'locality_status':'site_annotation_only; exact sensor impact unverified' if len(site_sensors[site])>1 else 'single_sensor_site; physical impact still unverified','baseline_valid_minutes':len(base),'after_valid_minutes':len(after),'pm_event_label':'','co2_event_label':'','heat_event_label':'','sensor_fault_label':'','event_start_local':'','event_end_local':'','label_source':'','reviewer':'','review_notes':''}
            for v in ['pm25','co2','temp','rh']:
                b=float(base[v].median());row[v+'_baseline_median']=b;row[v+'_after_median']=float(after[v].median());row[v+'_after_peak']=float(after[v].max());row[v+'_median_delta']=float(after[v].median()-b)
            rows.append(row)
    result=pd.DataFrame(rows);result.to_csv(O/'event_review_catalog.csv.gz',index=False,compression='gzip')
    # A compact editable starter, selected by source metadata only, never model output.
    q=result.groupby(['partition','weak_cause_id'],group_keys=False).head(10)
    q.to_csv(O/'review_starter.csv',index=False,encoding='utf-8-sig')
    summary={'sensor_event_rows':len(result),'unique_activity_events':int(result.event_id.nunique()),'by_partition':result.partition.value_counts().to_dict(),'multi_sensor_rows_with_unverified_locality':int((result.site_sensor_count>1).sum()),'verified_pollution_labels_added':0,'labels_are_blank':True,'source_clock_timezone_assumption':'Asia/Kolkata','test_periods_included':False,'evidence':'raw signal medians/peaks and deltas, not model predictions','instruction':'Fill channel labels 0/1/unknown and intervals, reviewer and label_source. Activity hints are not anomaly truth. Do not change V1 frozen labels to inflate a metric.'}
    (O/'label_audit_summary.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps(summary,indent=2,ensure_ascii=False))
if __name__=='__main__':main()
