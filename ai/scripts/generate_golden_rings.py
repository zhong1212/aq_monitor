"""Expand C parity fixtures across sites and observed validation extremes.
Does not change training data, labels, split, model selection or model metrics.
"""
import json
import numpy as np,pandas as pd
from model_utils import R,save_json
E=R/'data/experiment';V=['pm1','pm25','pm10','co2','temp','rh']
def main():
    meta=pd.read_csv(E/'origins.csv.gz');d=np.load(E/'anomaly_rca.npz');va=np.flatnonzero(d['part']==1);ae=d['AE'];rc=d['RC'];picked=[]
    for _,g in meta.loc[va].groupby('site'):picked.append(int(g.index[len(g)//2]))
    # Preserve site coverage, add observed feature extrema, then spread in time.
    for j in [0,1,2,3,4,5,9,10,11,18,19,20]:
        for f in [np.argmin,np.argmax]:picked.append(int(va[f(rc[va,j])]))
    for j in [0,1,2,3,4,5,54,55,56,57,58,59]:picked.append(int(va[np.argmax(np.abs(ae[va,j]))]))
    picked=list(dict.fromkeys(picked))[:64]
    df=pd.read_csv(R/'data/dalton/minute_all.csv.gz',usecols=['site','sensor','ts',*V],dtype={'site':'category','sensor':'category',**{v:'float32' for v in V}});df.ts=pd.to_datetime(df.ts)
    groups=df.groupby(['site','sensor'],observed=True).indices;rings=[]
    for i in picked:
        row=meta.loc[i];g=df.iloc[groups[(row.site,row.sensor)]];t=pd.Timestamp(row.ts);pos=int(g.ts.searchsorted(t,side='right'))
        window=g.iloc[pos-80:pos];assert len(window)==80 and window.ts.iloc[-1]==t and window.ts.diff().iloc[1:].eq(pd.Timedelta(minutes=1)).all()
        ring=window[V].to_numpy('float32');assert np.isfinite(ring).all();rings.append(ring)
    np.savez_compressed(E/'golden_feature_rings.npz',rings=np.array(rings),ae_features=ae[picked],rca_features=rc[picked])
    save_json(E/'golden_fixture_selection.json',{'origin_indices':picked,'n_rings':len(picked),'sites':sorted(meta.loc[picked].site.unique().tolist()),'selection':'site coverage and observed validation feature extrema, never fit a model with these tests'})
    print('GOLDEN_RINGS',len(picked),'sites',meta.loc[picked].site.nunique())
if __name__=='__main__':main()
