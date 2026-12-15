"""Download the official complete Processed release, hash original bytes, aggregate causally.

Upstream has nearest interpolation. We do not claim original raw online causality.
No remote code is executed. Source commit is pinned in tree.json.
"""
import os,sys,json,time,hashlib,gzip,io,urllib.request,concurrent.futures,traceback
from pathlib import Path
import pandas as pd
import numpy as np
ROOT=Path(__file__).resolve().parents[1]/'data'/'dalton'
TREE=json.loads((ROOT/'tree.json').read_text())
SHA=TREE['sha']
RAW=f'https://raw.githubusercontent.com/prasenjit52282/dalton-dataset/{SHA}/'
MEDIA=f'https://media.githubusercontent.com/media/prasenjit52282/dalton-dataset/{SHA}/'
ROOT.mkdir(exist_ok=True)
COLS=['T','H','PMS1','PMS2_5','PMS10','CO2']
NAMES=['temp','rh','pm1','pm25','pm10','co2']
def fetch(url):
    for k in range(5):
        try:
            req=urllib.request.Request(url,headers={'User-Agent':'aq-esp32-research/1.0'})
            with urllib.request.urlopen(req,timeout=90) as r:return r.read()
        except Exception:
            if k==4:raise
            time.sleep(min(2**k,8))
def one(path):
    target=ROOT/'official'/path
    compressed=Path(str(target)+'.gz')
    meta=Path(str(target)+'.meta.json')
    agg=ROOT/'minute_parts'/path
    agg=Path(str(agg)+'.gz')
    if meta.exists() and compressed.exists() and agg.exists():
        return json.loads(meta.read_text())
    pointer=fetch(RAW+path).decode()
    expected=next(s.split(':',1)[1] for s in pointer.splitlines() if s.startswith('oid '))
    size=int(next(s.split()[1] for s in pointer.splitlines() if s.startswith('size ')))
    if compressed.exists():
        with gzip.open(compressed,'rb') as r:data=r.read()
    else:data=fetch(MEDIA+path)
    got=hashlib.sha256(data).hexdigest()
    if got!=expected or len(data)!=size:raise ValueError('Hash/size mismatch '+path)
    target.parent.mkdir(parents=True,exist_ok=True)
    if not compressed.exists():
        with gzip.open(compressed,'wb',compresslevel=2) as f:f.write(data)
    d=pd.read_csv(io.BytesIO(data),usecols=['ts',*COLS,'Valid','Valid_CO2'])
    d['ts']=pd.to_datetime(d.ts,errors='coerce')
    d=d.dropna(subset=['ts']).drop_duplicates('ts').set_index('ts').sort_index()
    for c in COLS:d[c]=pd.to_numeric(d[c],errors='coerce')
    ok=(d.Valid==1)&(d.Valid_CO2==1)&d[COLS].notna().all(axis=1)
    ok&=d['T'].between(-10,60)
    ok&=d.H.between(1,100)&d.CO2.between(250,10000)
    ok&=(d.PMS1>=0)&(d.PMS1<=d.PMS2_5+0.01)&(d.PMS2_5<=d.PMS10+0.01)&(d.PMS10<=2000)
    x=d[COLS].rename(columns=dict(zip(COLS,NAMES))).where(ok)
    sums=x.resample('1min',closed='right',label='right').sum(min_count=1).add_suffix('_sum')
    count=ok.astype(int).resample('1min',closed='right',label='right').sum().rename('n_valid')
    a=pd.concat([sums,count],axis=1).reset_index()
    a['site']=path.split('/')[1]
    a['sensor']=Path(path).stem
    agg.parent.mkdir(parents=True,exist_ok=True)
    a.to_csv(agg,index=False,compression='gzip')
    rec={'path':path,'sha256':got,'size_bytes':size,'raw_rows':len(d),'valid_seconds':int(ok.sum()),'minute_part':str(agg.relative_to(ROOT))}
    meta.write_text(json.dumps(rec),encoding='utf-8')
    return rec
def main():
    for path in ['Metadata/Annotations.csv','Metadata/Annotations_cleaned.csv','Metadata/Site_wise_details.csv','Metadata/Occupants.csv','LICENSE','README.md','library/preprocess.py']:
        p=ROOT/'official'/path;p.parent.mkdir(parents=True,exist_ok=True)
        if not p.exists():p.write_bytes(fetch(MEDIA+path) if path.endswith('.csv') else fetch(RAW+path))
    paths=[x['path'] for x in TREE['tree'] if x['path'].startswith('Processed/') and x['path'].endswith('.csv')]
    print('DOWNLOAD files',len(paths),'commit',SHA,flush=True)
    results=[];errors=[];t=time.time()
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        futures={pool.submit(one,p):p for p in paths}
        for i,f in enumerate(concurrent.futures.as_completed(futures),1):
            try:results.append(f.result())
            except Exception as e:
                errors.append({'path':futures[f],'error':str(e)})
                print('FAILED',errors[-1],flush=True)
            if i%10==0 or i==len(paths):
                print('PROGRESS',i,'/',len(paths),'GB',round(sum(r['size_bytes'] for r in results)/1e9,3),'elapsed_s',round(time.time()-t),flush=True)
                (ROOT/'download_progress.json').write_text(json.dumps({'done':len(results),'total':len(paths),'errors':errors,'elapsed_s':time.time()-t}),encoding='utf-8')
    manifest={'repository':'https://github.com/prasenjit52282/dalton-dataset','commit':SHA,'source_variant':'official Processed (upstream nearest imputation + trailing smooth)','raw_link_status':'HTTP 401 on 2026-12-15','files':sorted(results,key=lambda r:r['path']),'errors':errors,'elapsed_s':time.time()-t}
    (ROOT/'download_manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    if errors:raise RuntimeError(f'{len(errors)} download errors; rerun resumes')
    print('AGGREGATING',flush=True)
    a=pd.concat([pd.read_csv(ROOT/r['minute_part'],parse_dates=['ts']) for r in results],ignore_index=True)
    sums=[n+'_sum' for n in NAMES]
    a=a.groupby(['site','sensor','ts'],as_index=False)[sums+['n_valid']].sum(min_count=1)
    for n in NAMES:a[n]=a[n+'_sum']/a.n_valid.replace(0,np.nan)
    a.loc[a.n_valid<45,NAMES]=np.nan
    a['ts_utc']=a.ts.dt.tz_localize('Asia/Kolkata').dt.tz_convert('UTC')
    a=a[['site','sensor','ts','ts_utc','n_valid',*NAMES]].sort_values(['site','sensor','ts'])
    a.to_csv(ROOT/'minute_all.csv.gz',index=False,compression='gzip')
    summary={'files':len(results),'download_bytes':sum(r['size_bytes'] for r in results),'rows_before_minutes':sum(r['raw_rows'] for r in results),'minute_rows':len(a),'valid_minutes':int(a[NAMES].notna().all(axis=1).sum()),'sites':int(a.site.nunique()),'sensors':int(a.groupby(['site','sensor']).ngroups),'start':str(a.ts.min()),'end':str(a.ts.max()),'by_site':a.groupby('site').agg(minutes=('ts','size'),valid=('co2','count')).to_dict('index'),'timezone_assumption':'Asia/Kolkata, sites in India, naive original timestamps'}
    (ROOT/'data_summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    print(json.dumps(summary,indent=2),flush=True)
if __name__=='__main__':main()
