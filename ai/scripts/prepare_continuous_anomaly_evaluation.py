"""Continuous VALIDATION replay for frozen AE/energy/supervised reference.
No test data, no refitting, no invented dangerous-event ground truth.
"""
import os
os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL','2')
import json,hashlib
from pathlib import Path
import numpy as np,pandas as pd,onnxruntime as ort
from model_utils import R,save_json,sha
from compress_selected import infer_file
from evaluate_anomaly_statistics import location,subtype,W
O=R/'data/anomaly_continuous';O.mkdir(parents=True,exist_ok=True)
V=['pm1','pm25','pm10','co2','temp','rh']
def main():
    source=json.loads((R/'data/experiment/split_manifest.json').read_text());splits=source['sites'];cuts={r['site']:pd.Timestamp(r['cut']) for r in json.loads((R/'reports/anomaly_recovery/protocol.json').read_text())['site_cutoffs']}
    protocol={'source':'pinned DALTON Processed; upstream interpolation limitation remains','source_commit':source['source_commit'],'period':'original validation only, same site boundaries; needs past 80 valid consecutive minutes','calibration':'ts < cut-30min','evaluation':'ts >= cut+80min','future_data_not_used_for_features':True,'models_frozen':True,'AE_sha256':sha(R/'models/edge_candidate/anomaly_int8.tflite'),'MLP_sha256':sha(R/'models/anomaly_v2/weak_mlp.onnx'),'reference_profile':{'pm25':75,'co2':1500,'temperature':35,'sustain_minutes':5,'status':'engineering test references, NOT clinical hazard limits or WHO 24h limits'},'alarm_policy':{'consecutive_on':3,'consecutive_clear':2,'clear_ratio':.8},'daily_budgets':[1,3,5],'daily_rate_scope':'alarm episode starts per 24 observed sensor-hours of eligible annotated quiet; not verified false alarms per calendar day','bootstrap_cluster':'site, not frame or sensor','health_claims_accepted':False}
    save_json(O/'protocol.json',protocol)
    df=pd.read_csv(R/'data/dalton/minute_all.csv.gz',usecols=['site','sensor','ts','n_valid',*V],dtype={'site':'category','sensor':'category',**{v:'float32' for v in V}});df.ts=pd.to_datetime(df.ts)
    df=df[df.ts.between('2022-01-01','2024-12-31')&(df.n_valid>=45)&df[V].notna().all(axis=1)&df.site.isin(splits)].copy();df=df.sort_values(['site','sensor','ts'])
    ann=pd.read_csv(R/'data/experiment/annotation_mapping.csv');ann.ts=pd.to_datetime(ann.ts)
    arrays=[];frames=[];segment=0
    scales=np.array([.35,.35,.35,120,.8,4],dtype='float32')
    for (site,sensor),g0 in df.groupby(['site','sensor'],observed=True,sort=True):
        b1=pd.Timestamp(splits[site]['b1']);b2=pd.Timestamp(splits[site]['b2']);cut=cuts[site]
        if g0.ts.iloc[-1]<b1 or g0.ts.iloc[0]>=b2:continue
        for _,g in g0.groupby(g0.ts.diff().dt.total_seconds().ne(60).cumsum(),sort=False):
            if len(g)<80:continue
            ts=g.ts.to_numpy();pos=np.arange(79,len(g));tspos=g.ts.iloc[pos]
            mask=(tspos>=b1+pd.Timedelta(minutes=15))&(tspos+pd.Timedelta(minutes=75)<b2)
            pos=pos[mask];t=g.ts.iloc[pos].to_numpy()
            phase=np.full(len(pos),-1,dtype='int8');phase[t<(cut-pd.Timedelta(minutes=30)).to_datetime64()]=0;phase[t>=(cut+pd.Timedelta(minutes=80)).to_datetime64()]=1
            keep=phase>=0;pos=pos[keep];phase=phase[keep];t=t[keep]
            if not len(pos):continue
            values=g[V].to_numpy('float32');z=values.copy();z[:,:3]=np.log1p(np.maximum(z[:,:3],0));base=pd.DataFrame(z).rolling(60).median().shift(10).to_numpy('float32');dev=np.clip((z-base)/scales,-8,8)
            windows=np.lib.stride_tricks.sliding_window_view(dev,10,axis=0).transpose(0,2,1);x=windows[pos-9].reshape(-1,60).copy();assert np.isfinite(x).all()
            weak=np.zeros(len(pos),bool);quiet=np.zeros(len(pos),bool);bits=np.zeros(len(pos),dtype='uint16');cid=np.full(len(pos),-1,dtype='int8');amb=np.zeros(len(pos),bool)
            for a in ann[ann.base_site==site].itertuples():
                dt=(t-a.ts.to_datetime64())/np.timedelta64(1,'m');inside=(dt>=0)&(dt<30)
                if a.cause_id>=0:amb|=inside&(cid>=0)&(cid!=a.cause_id);cid[inside]=a.cause_id
                if a.normal_reference:quiet[(dt>=0)&(dt<60)]=True
                for j in subtype(a.Label):bits[inside]|=1<<j
            cid[amb]=-1;weak=cid>=0;quiet[weak]=False
            f=pd.DataFrame({'site':str(site),'sensor':str(sensor),'location':location(sensor),'ts':t,'phase':phase,'segment':segment,'weak_activity_positive':weak,'quiet_annotation':quiet,'activity_bits':bits,**{v:values[pos,j] for j,v in enumerate(V)}})
            arrays.append(x);frames.append(f);segment+=1
    x=np.concatenate(arrays);meta=pd.concat(frames,ignore_index=True);print('CONTINUOUS_FEATURES',len(x),'segments',segment,flush=True)
    pred,_,_=infer_file(R/'models/edge_candidate/anomaly_int8.tflite',x,bench=False);ae=((pred-x)**2).mean(axis=1);energy=(np.maximum(x,0).reshape(-1,10,6)**2*W).sum(axis=2).mean(axis=1)
    so=ort.SessionOptions();so.intra_op_num_threads=1;s=ort.InferenceSession(str(R/'models/anomaly_v2/weak_mlp.onnx'),sess_options=so,providers=['CPUExecutionProvider']);mlp=s.run(None,{'x':x})[0][:,0]
    for name,score in [('AE_V1',ae),('Positive_energy',energy),('MLP_supervised_reference',mlp)]:meta['score_'+name]=score
    # Verify that continuous extraction agrees with the original sampled features.
    old_meta=pd.read_csv(R/'data/experiment/origins.csv.gz');old_meta.ts=pd.to_datetime(old_meta.ts);d=np.load(R/'data/experiment/anomaly_rca.npz');old_meta['original_index']=np.arange(len(old_meta));old_meta=old_meta[d['part']==1]
    indexed=meta[['site','sensor','ts']].copy();indexed['continuous_index']=np.arange(len(indexed));matched=old_meta.merge(indexed,on=['site','sensor','ts']);picks=matched.iloc[np.linspace(0,len(matched)-1,min(128,len(matched)),dtype=int)]
    error=float(np.max(np.abs(x[picks.continuous_index.to_numpy()]-d['AE'][picks.original_index.to_numpy()])));assert error<=1e-5,error
    meta.to_csv(O/'continuous_frame_scores.csv.gz',index=False,compression='gzip')
    save_json(O/'summary.json',{'frames':len(meta),'sites':meta.site.nunique(),'sensor_series':meta.groupby(['site','sensor']).ngroups,'segments':segment,'calibration_frames':int((meta.phase==0).sum()),'forward_frames':int((meta.phase==1).sum()),'cal_quiet_frames':int(((meta.phase==0)&meta.quiet_annotation).sum()),'forward_quiet_frames':int(((meta.phase==1)&meta.quiet_annotation).sum()),'sites_with_cal_quiet':meta.loc[(meta.phase==0)&meta.quiet_annotation].site.unique().tolist(),'sites_with_forward_quiet':meta.loc[(meta.phase==1)&meta.quiet_annotation].site.unique().tolist(),'feature_parity_vectors':len(picks),'max_feature_error':error,'test_used':False})
    print('CONTINUOUS_SCORES_SAVED',len(meta),flush=True)
if __name__=='__main__':main()
