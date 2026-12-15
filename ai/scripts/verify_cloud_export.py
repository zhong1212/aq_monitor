import sys,json,importlib.util
import numpy as np
from model_utils import R,save_json
sys.path.insert(0,str(R/'cloud'))
from forecast_worker import ForecastRuntime
from rca_runtime import RcaRuntime
def main():
    import pandas as pd
    d=np.load(R/'data/experiment/golden_feature_rings.npz');ring=d['rings'][0]
    meta=pd.read_csv(R/'data/experiment/origins.csv.gz');t=pd.Timestamp(meta[meta.part==1].iloc[0].ts).tz_localize('Asia/Kolkata')
    records=[];V=['pm1','pm25','pm10','co2','temp','rh']
    for i,v in enumerate(ring):records.append({'ts':int(t.timestamp())-(79-i)*60,**dict(zip(V,map(float,v))),'ok':{'pms':True,'scd':True},'seq':i,'replay':True})
    f=ForecastRuntime().predict(records,tz='Asia/Kolkata');rc=RcaRuntime().predict(records,active_alert=False)
    assert f is not None and np.isfinite(f['pm25']+f['co2']).all() and f['horizon_min']==[30,60]
    assert rc['ready'] and 0<=rc['confidence']<=1 and rc['cause']=='khong_ro'
    out=R/'data/replay';out.mkdir(parents=True,exist_ok=True)
    (out/'dalton_minute_fixture.jsonl').write_text('\n'.join(json.dumps(v,allow_nan=False) for v in records),encoding='utf-8')
    save_json(R/'reports/cloud_runtime_smoke.json',{'passed':True,'source':'recorded DALTON validation ring, no broker used','forecast':f,'rca':rc,'note':'Historical replay forecast is intentionally expired relative to current time. This verifies schema/finite inference, not new model accuracy.'})
    print(json.dumps({'passed':True,'forecast':f,'rca':rc},ensure_ascii=False))
if __name__=='__main__':main()
