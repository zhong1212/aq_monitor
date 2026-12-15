"""Validate reviewer-supplied channel events, reject missing/ambiguous labels.
Does not fill blanks, convert activity hints, or claim model acceptance.
"""
import argparse,json
from pathlib import Path
import pandas as pd
R=Path(__file__).resolve().parents[1]
LABELS=['pm_event_label','co2_event_label','heat_event_label','sensor_fault_label']
def main():
    ap=argparse.ArgumentParser();ap.add_argument('csv');a=ap.parse_args();d=pd.read_csv(a.csv,keep_default_na=False)
    required=['event_id','site','sensor','partition','event_start_local','event_end_local','label_source','reviewer',*LABELS]
    missing=set(required)-set(d);assert not missing,'Missing columns '+str(missing)
    rows=[];errors=[];splits=json.loads((R/'data/experiment/split_manifest.json').read_text())['sites']
    for eid,g in d.groupby('event_id'):
        if g.partition.nunique()>1:errors.append({'event_id':str(eid),'reasons':['same event assigned to multiple partitions']})
    for i,row in d.iterrows():
        labels=[str(row[c]).strip().lower() for c in LABELS]
        if not any(v in ['0','1'] for v in labels):continue
        reasons=[]
        if any(v not in ['0','1','unknown',''] for v in labels):reasons.append('invalid label')
        if not str(row.reviewer).strip() or not str(row.label_source).strip():reasons.append('reviewer/source required')
        start=pd.to_datetime(row.event_start_local,errors='coerce');end=pd.to_datetime(row.event_end_local,errors='coerce')
        if not pd.isna(start) and start.tzinfo is not None:start=start.tz_convert('Asia/Kolkata').tz_localize(None)
        if not pd.isna(end) and end.tzinfo is not None:end=end.tz_convert('Asia/Kolkata').tz_localize(None)
        if pd.isna(start) or pd.isna(end) or end<=start:reasons.append('valid start/end required')
        if row.partition not in ['train','validation','test']:reasons.append('invalid partition')
        if row.site not in splits:reasons.append('site absent from frozen split')
        elif not pd.isna(start) and not pd.isna(end):
            b1=pd.Timestamp(splits[row.site]['b1']);b2=pd.Timestamp(splits[row.site]['b2'])
            actual='train' if end<b1 else 'validation' if start>=b1+pd.Timedelta(minutes=15) and end<b2 else 'test' if start>=b2+pd.Timedelta(minutes=15) else 'boundary'
            if actual!=row.partition:reasons.append('interval crosses or contradicts frozen time split')
        if reasons:errors.append({'csv_row':i+2,'reasons':reasons})
        else:
            record=row.to_dict();record['event_start_local']=str(start);record['event_end_local']=str(end);rows.append(record)
    out=R/'reports/anomaly_v2/review_validation.json';report={'reviewed_sensor_events':len(rows),'errors':errors,'ready_for_supervised_event_evaluation':len(rows)>0 and not errors,'no_automatic_labels_generated':True,'product_quality_accepted':False}
    out.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report,indent=2))
    if errors:raise SystemExit(1)
    if rows:pd.DataFrame(rows).to_csv(R/'data/anomaly_v2/reviewed_events.csv',index=False)
if __name__=='__main__':main()
