"""Prepare a frozen, reproducible DALTON experiment before model fitting.

Primary split is chronological WITHIN SITE, shared by all sensors of that site.
60-min forecast purge + 15-min boundary margin for upstream interpolation.
DALTON annotations are activity start points, NOT complete anomaly ground truth.
"""
import json,hashlib,re,sys,os
from pathlib import Path
import numpy as np
import pandas as pd
R=Path(__file__).resolve().parents[1]
D=R/'data'/'dalton'; E=R/'data'/'experiment';E.mkdir(parents=True,exist_ok=True)
V=['pm1','pm25','pm10','co2','temp','rh']
CAUSES=['nau_an','khoi_dot','dong_nguoi','bui_tho','ngoai_troi','loi_cam_bien','khong_ro']
def cause(label):
    s=str(label).lower()
    if re.search(r'complet|finish|turn.*off.*(stove|gas)|stop.*cook',s):return -1
    if re.search(r'dhup|incense|candle|smok|burning',s):return 1
    if re.search(r'cook|fry|frying|boil|making (tea|roti|rice|dal|curry)|heating (rice|food|milk)',s):return 0
    if re.search(r'gathering|crowd|meeting|many people',s):return 2
    if re.search(r'sweep|dusting|vacuum',s):return 3
    return -1
def fcast(g):
    f={}
    for v in ['pm25','co2']:
        s=g[v]
        for lag in [0,1,2,5,10,15,30,45,60]:f[f'{v}_lag{lag}']=s.shift(lag)
        for w in [10,30,60]:f[f'{v}_mean{w}']=s.rolling(w).mean();f[f'{v}_std{w}']=s.rolling(w).std()
        for w in [5,15,30]:f[f'{v}_diff{w}']=s-s.shift(w)
    f.update(pm10_lag0=g.pm10,ratio_25_10=g.pm25/(g.pm10+1),temp=g.temp,rh=g.rh,temp_diff15=g.temp-g.temp.shift(15),rh_diff15=g.rh-g.rh.shift(15))
    hour=g.ts.dt.hour+g.ts.dt.minute/60
    f.update(hour_sin=np.sin(2*np.pi*hour/24),hour_cos=np.cos(2*np.pi*hour/24),dow=g.ts.dt.dayofweek)
    return pd.DataFrame(f,index=g.index)
def rca(g):
    f={}
    med25=g.pm25.rolling(45).median().shift(15).clip(lower=1)
    med10=g.pm10.rolling(45).median().shift(15).clip(lower=1)
    now25=g.pm25.rolling(3).median();now10=g.pm10.rolling(3).median()
    f['pm25_factor']=now25/med25;f['pm10_factor']=now10/med10
    f['ratio_25_10']=now25/now10.clip(lower=1)
    weights=np.arange(15,dtype=float)-7
    f['co2_slope']=g.co2.rolling(15).apply(lambda x:np.dot(weights,x)/280,raw=True)
    f['temp_d15']=g.temp.rolling(3).mean()-g.temp.rolling(10).mean().shift(15)
    f['rh_d15']=g.rh.rolling(3).mean()-g.rh.rolling(10).mean().shift(15)
    for v in V:f[v]=g[v]
    for v in ['pm25','co2']:
        for w in [5,15,30]:f[f'{v}_diff{w}']=g[v]-g[v].shift(w)
    for v in ['temp','rh','pm25']:f[f'{v}_std15']=g[v].rolling(15).std()
    return pd.DataFrame(f,index=g.index)
def main():
    print('READING minute release',flush=True)
    df=pd.read_csv(D/'minute_all.csv.gz',usecols=['site','sensor','ts','n_valid',*V],dtype={'site':'category','sensor':'category',**{v:'float32' for v in V}})
    df.ts=pd.to_datetime(df.ts)
    before=len(df)
    df=df[df.ts.between('2022-01-01','2024-12-31')&df[V].notna().all(axis=1)&(df.n_valid>=45)].copy()
    df=df.sort_values(['site','sensor','ts']).reset_index(drop=True)
    df['date']=df.ts.dt.normalize()
    splits={}
    for site,g in df.groupby('site',observed=True):
        days=sorted(g.groupby('date').ts.nunique().loc[lambda s:s>=120].index)
        if len(days)<5:continue
        i=min(max(1,int(len(days)*.70)),len(days)-2);j=min(max(i+1,int(len(days)*.85)),len(days)-1)
        splits[str(site)]={'b1':str(days[i]),'b2':str(days[j]),'eligible_days':len(days),'train_days':i,'val_days':j-i,'test_days':len(days)-j}
    split={'method':'chronological within each site; all sensors share site cutoffs','ratio_days':[.70,.15,.15],'purge_forecast_minutes':60,'boundary_margin_minutes':15,'max_train_origins':80000,'max_val_origins':40000,'max_test_origins':40000,'sampling_seed':20261215,'source_commit':json.loads((D/'tree.json').read_text())['sha'],'source_variant':'official Processed, nearest imputation upstream, not raw','bad_clock_policy':'exclude timestamps outside 2022..2024','sites':splits}
    # Freeze this before fitting or looking at model metrics.
    blob=json.dumps(split,sort_keys=True,indent=2);(E/'split_manifest.json').write_text(blob,encoding='utf-8')
    split_hash=hashlib.sha256(blob.encode()).hexdigest()
    print('SPLIT_FROZEN',split_hash,flush=True)
    ann=pd.read_csv(D/'official/Metadata/Annotations_cleaned.csv')
    ann['ts']=pd.to_datetime(ann.ts,errors='coerce');ann['base_site']=ann.Site.str.extract(r'^([A-Z]+\d+)')[0]
    ann['cause_id']=ann.Label.map(cause)
    ann['normal_reference']=ann.Label.str.contains(r'going to sleep|sleeping|no major event',case=False,regex=True,na=False)
    ann.to_csv(E/'annotation_mapping.csv',index=False)
    all_candidates=[];segments=[];group_info=[]
    for (site,sensor),g in df.groupby(['site','sensor'],observed=True,sort=False):
        site=str(site);sensor=str(sensor)
        if site not in splits:continue
        b1=pd.Timestamp(splits[site]['b1']);b2=pd.Timestamp(splits[site]['b2'])
        for _,seg in g.groupby(g.ts.diff().dt.total_seconds().ne(60).cumsum(),sort=False):
            if len(seg)<140:continue
            idx=seg.index.to_numpy();pos=np.arange(79,len(seg)-60)
            ts=seg.ts.iloc[pos];end=ts+pd.Timedelta(minutes=75)
            part=np.full(len(pos),-1,dtype='int8')
            part[(ts<b1)&(end<b1)]=0
            part[(ts>=b1+pd.Timedelta(minutes=15))&(ts<b2)&(end<b2)]=1
            part[ts>=b2+pd.Timedelta(minutes=15)]=2
            keep=part>=0
            if not keep.any():continue
            sid=len(segments);segments.append(idx)
            all_candidates.append(pd.DataFrame({'segment':sid,'row':idx[pos[keep]],'part':part[keep]}))
            group_info.append({'segment':sid,'site':site,'sensor':sensor,'start':str(seg.ts.iloc[0]),'end':str(seg.ts.iloc[-1])})
    cand=pd.concat(all_candidates,ignore_index=True)
    counts=cand.part.value_counts().to_dict();rng=np.random.default_rng(20261215)
    selected=[]
    for part,cap in [(0,80000),(1,40000),(2,40000)]:
        c=cand[cand.part==part]
        if len(c)>cap:c=c.iloc[np.sort(rng.choice(len(c),cap,replace=False))]
        selected.append(c)
    chosen=pd.concat(selected).sort_values('row').reset_index(drop=True)
    print('ORIGINS total',counts,'sampled',chosen.part.value_counts().to_dict(),flush=True)
    n=len(chosen);X=np.empty((n,45),dtype='float32');SEQ=np.empty((n,60,6),dtype='float32');AE=np.empty((n,60),dtype='float32');RC=np.empty((n,21),dtype='float32');Y=np.empty((n,4),dtype='float32')
    current=np.empty((n,4),dtype='float32');weak=np.zeros(n,dtype='int8');normal=np.zeros(n,dtype='int8');train_eligible=np.ones(n,dtype='int8');y_cause=np.full(n,-1,dtype='int8')
    meta=pd.DataFrame(index=np.arange(n),columns=['site','sensor','ts','part','segment'])
    feature_names=None;rca_names=None;clock=np.empty((n,2),dtype='float32')
    scales=np.array([.35,.35,.35,120,.8,4],dtype='float32')
    for k,(sid,c) in enumerate(chosen.groupby('segment',sort=False)):
        ind=c.index.to_numpy();g=df.loc[segments[sid]].copy();rel=c.row.to_numpy()-g.index[0]
        f=fcast(g);rc=rca(g)
        feature_names=list(f);rca_names=list(rc)
        X[ind]=f.iloc[rel].to_numpy('float32');RC[ind]=rc.iloc[rel].to_numpy('float32')
        vals=g[V].to_numpy('float32');SEQ[ind]=vals[rel[:,None]+np.arange(-59,1)]
        z=vals.copy();z[:,:3]=np.log1p(np.maximum(z[:,:3],0))
        base=pd.DataFrame(z).rolling(60).median().shift(10).to_numpy('float32')
        dev=np.clip((z-base)/scales,-8,8)
        AE[ind]=dev[rel[:,None]+np.arange(-9,1)].reshape(-1,60)
        y=np.column_stack([vals[rel+30,1],vals[rel+60,1],vals[rel+30,3],vals[rel+60,3]])
        current[ind]=np.column_stack([vals[rel,1],vals[rel,1],vals[rel,3],vals[rel,3]])
        Y[ind]=y-current[ind]
        clock[ind]=f[['hour_sin','hour_cos']].iloc[rel]
        site=str(g.site.iloc[0]);sensor=str(g.sensor.iloc[0]);t=g.ts.iloc[rel].to_numpy()
        cause_here=np.full(len(rel),-1,dtype='int8');amb=np.zeros(len(rel),bool)
        for a in ann[(ann.base_site==site)&(ann.ts>=g.ts.iloc[0]-pd.Timedelta(minutes=110))&(ann.ts<=g.ts.iloc[-1])].itertuples():
            dt=(t-a.ts.to_datetime64())/np.timedelta64(1,'m')
            if a.cause_id>=0:
                inside=(dt>=0)&(dt<30)
                amb|=inside&(cause_here>=0)&(cause_here!=a.cause_id)
                cause_here[inside]=a.cause_id
                train_eligible[ind[(dt>=-10)&(dt<110)]]=0
            if a.normal_reference:normal[ind[(dt>=0)&(dt<60)]]=1
        cause_here[amb]=-1
        y_cause[ind]=cause_here;weak[ind]=(cause_here>=0).astype('int8')
        normal[ind[weak[ind]>0]]=0
        meta.loc[ind]=np.column_stack([np.repeat(site,len(ind)),np.repeat(sensor,len(ind)),g.ts.iloc[rel].astype(str),c.part.to_numpy(),np.repeat(sid,len(ind))])
        if k%100==0:print('FEATURES',k,'/',chosen.segment.nunique(),flush=True)
    assert X.shape[1]==len(feature_names)==45 and RC.shape[1]==len(rca_names)==21
    assert all(np.isfinite(a).all() for a in [X,SEQ,AE,RC,Y,current,clock])
    part=chosen.part.to_numpy('int8')
    np.savez_compressed(E/'forecast.npz',X=X,seq=SEQ,Y=Y,current=current,clock=clock,part=part)
    np.savez_compressed(E/'anomaly_rca.npz',AE=AE,RC=RC,weak=weak,normal=normal,train_eligible=train_eligible,cause=y_cause,part=part)
    meta.to_csv(E/'origins.csv.gz',index=False,compression='gzip')
    (E/'feature_names.json').write_text(json.dumps({'forecast':feature_names,'rca':rca_names,'vars':V,'causes':CAUSES},indent=2))
    # Ring inputs for C/Python parity, only validation origins, independent of fitted weights.
    picks=np.flatnonzero(part==1)[:32];rings=[]
    for i in picks:
        row=int(chosen.loc[i,'row']);rings.append(df.loc[row-79:row,V].to_numpy('float32'))
    np.savez_compressed(E/'golden_feature_rings.npz',rings=np.array(rings),ae_features=AE[picks],rca_features=RC[picks])
    summary={'minute_rows_input':before,'valid_rows_after_clock_filter':len(df),'split_sha256':split_hash,'eligible_sites':len(splits),'available_origins':{str(k):int(v) for k,v in counts.items()},'sampled_origins':{str(k):int((part==k).sum()) for k in range(3)},'annotation_rows':len(ann),'mapped_annotations':ann[ann.cause_id>=0].groupby('cause_id').size().to_dict(),'weak_positive_by_partition':{str(k):int(weak[part==k].sum()) for k in range(3)},'quiet_reference_by_partition':{str(k):int(normal[part==k].sum()) for k in range(3)},'cause_rows_by_partition':{str(k):{CAUSES[int(c)]:int(n) for c,n in pd.Series(y_cause[(part==k)&(y_cause>=0)]).value_counts().items()} for k in range(3)},'limitations':['Official Processed source already uses nearest interpolation; cannot claim raw-online causality.','Annotation windows are fixed 30-minute weak activity labels, not exact anomaly episodes.','Unannotated is not certified normal.','Missing source classes cannot be claimed trained.','Original timestamp timezone assumed Asia/Kolkata.']}
    (E/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    print(json.dumps(summary,indent=2),flush=True)
if __name__=='__main__':main()
