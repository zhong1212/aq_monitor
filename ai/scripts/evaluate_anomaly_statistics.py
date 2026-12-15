"""Frozen V1 weights: paired site bootstrap, activity/placement audit, curves.
Only original validation is used. Daily rates require a separate continuous run.
"""
import json,re,hashlib
from pathlib import Path
import numpy as np,pandas as pd,onnxruntime as ort
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from model_utils import sha
R=Path(__file__).resolve().parents[1];O=R/'reports/anomaly_statistics';O.mkdir(parents=True,exist_ok=True)
METHODS=['AE_V1','Positive_energy','MLP_supervised_reference'];W=np.array([.1,.3,.1,.3,.2,0],dtype='float32')
SUBTYPES=['frying_grilling','incense','candle_smoke','cooking_other','crowd','dust','fan_ac','eating','entry_exit']
def subtype(label):
    s=str(label).lower();out=[]
    if re.search(r'\bfry|frying|fried|roast|grill',s):out.append(0)
    elif re.search(r'dhup|dhoop|agarbatti|incense',s):out.append(1)
    elif re.search(r'candle|smok|burn',s):out.append(2)
    elif re.search(r'cook|boil|making (tea|roti|rice|dal|curry)|heating (rice|food|milk)',s):out.append(3)
    if re.search(r'gathering|crowd|meeting|many people',s):out.append(4)
    if re.search(r'sweep|dusting|vacuum',s):out.append(5)
    if re.search(r'\b(ac|a/c|fan)\b|air.?condition',s):out.append(6)
    if re.search(r'\beat|eating|breakfast|dinner|lunch',s):out.append(7)
    if re.search(r'came|coming|return|going (out|outside)|leaving|enter',s):out.append(8)
    return out
def location(sensor):
    s=str(sensor).lower()
    for name,pattern in [('kitchen',r'kitchen'),('bedroom',r'bedroom|bed_room'),('dining',r'dining|dinning'),('living_hall',r'hall|living|drawing'),('work_study',r'lab|class|study|desk|office')]:
        if re.search(pattern,s):return name
    return 'other'
def threshold(s,quiet,budget):
    z=np.sort(s[quiet]);n=int(np.floor(len(z)*budget));return float(z[-n-1] if n else z[-1])
def conf(y,q,p,site,nsite):
    return np.array([np.bincount(site,weights=v,minlength=nsite) for v in [p&y,p&q,(~p)&y,(~p)&q]]).T
def metrics(c):
    tp,fp,fn,tn=np.moveaxis(np.asarray(c,dtype=float),-1,0)
    def div(a,b):return np.divide(a,b,out=np.full(np.shape(a),np.nan,dtype=float),where=b>0)
    return {'precision':div(tp,tp+fp),'recall':div(tp,tp+fn),'f1':div(2*tp,2*tp+fp+fn),'f2':div(5*tp,5*tp+fp+4*fn),'quiet_flag_rate':div(fp,fp+tn)}
def ci(x):
    z=np.asarray(x);z=z[np.isfinite(z)]
    return {'low':float(np.quantile(z,.025)),'high':float(np.quantile(z,.975)),'valid_bootstrap':len(z)} if len(z) else {'low':None,'high':None,'valid_bootstrap':0}
def main():
    protocol={'weights_changed':False,'split':'earlier validation calibration, later validation evaluation with existing 30/80-min purge','budgets_quiet_frame_fraction':[.01,.02,.05,.10],'bootstrap_unit':'site; all sensors/frames within a sampled site stay together','bootstrap_replicates':5000,'bootstrap_seed':40217,'primary_comparison':'paired F1 difference AE minus Positive energy at 2% calibration quiet budget','equivalence':'Not established by overlapping separate intervals; no equivalence margin/TOST preregistered','subgroups':'raw annotation keyword mapping; fan/AC/eating/entry were NOT positive classes in original benchmark','signal_change_proxy':{'pm25_factor':1.5,'pm25_delta_ug_m3':10,'co2_delta_ppm':150,'temp_delta_C':2,'baseline':'median previous 60..15 min','current':'median last 3 min','not_true_ceiling_or_health_label':True},'placement_min_cal_quiet':100,'placement_min_sites':3,'not_a_new_independent_test':True}
    diag=json.loads((R/'reports/anomaly_recovery/diagnosis.json').read_text(encoding='utf-8'))
    assert sha(R/'models/edge_candidate/anomaly_int8.tflite')==diag['model_sha256'],'V1 score cache/model hash mismatch'
    protocol['AE_sha256']=diag['model_sha256'];protocol['MLP_reference_sha256']=sha(R/'models/anomaly_v2/weak_mlp.onnx')
    (O/'protocol.json').write_text(json.dumps(protocol,indent=2),encoding='utf-8')
    d=np.load(R/'data/experiment/anomaly_rca.npz');vi=np.flatnonzero(d['part']==1);x=d['AE'][vi];y=d['weak'][vi]>0;q=d['normal'][vi]>0
    old=np.load(R/'reports/anomaly_recovery/validation_scores.npz');assert np.array_equal(old['origin_indices'],vi);cal=old['calibration'];ev=old['forward_eval']
    meta=pd.read_csv(R/'data/experiment/origins.csv.gz').iloc[vi].reset_index(drop=True);meta.ts=pd.to_datetime(meta.ts);meta['location']=meta.sensor.map(location)
    so=ort.SessionOptions();so.intra_op_num_threads=1;session=ort.InferenceSession(str(R/'models/anomaly_v2/weak_mlp.onnx'),sess_options=so,providers=['CPUExecutionProvider'])
    scores={'AE_V1':old['mse_mean'],'Positive_energy':(np.maximum(x,0).reshape(-1,10,6)**2*W).sum(axis=2).mean(axis=1),'MLP_supervised_reference':session.run(None,{'x':x})[0][:,0]}
    seq=np.load(R/'data/experiment/forecast.npz')['seq'][vi];base=np.median(seq[:,:45],axis=1);now=np.median(seq[:,-3:],axis=1)
    pm=(now[:,1]>=1.5*np.maximum(base[:,1],1))&(now[:,1]-base[:,1]>=10);co=now[:,3]-base[:,3]>=150;hot=now[:,4]-base[:,4]>=2;rise=pm|co|hot
    ann=pd.read_csv(R/'data/experiment/annotation_mapping.csv');ann.ts=pd.to_datetime(ann.ts);bits=np.zeros(len(vi),dtype='uint16')
    for site,g in meta.groupby('site',sort=False):
        ts=g.ts.to_numpy();idx=g.index.to_numpy()
        for a in ann[ann.base_site==site].itertuples():
            cats=subtype(a.Label)
            if not cats:continue
            dt=(ts-a.ts.to_datetime64())/np.timedelta64(1,'m');inside=(dt>=0)&(dt<30)
            for c in cats:bits[idx[inside]]|=1<<c
    site_names=sorted(meta.site.unique());site=pd.Categorical(meta.site,categories=site_names).codes;nsite=len(site_names)
    rng=np.random.default_rng(40217);boot=rng.multinomial(nsite,np.full(nsite,1/nsite),size=5000)
    rows=[];bootstrap={};thresholds={};subrows=[];place=[]
    for name,s in scores.items():
        thresholds[name]={}
        for budget in protocol['budgets_quiet_frame_fraction']:
            t=threshold(s[cal],q[cal],budget);thresholds[name][str(budget)]=t
            c=conf(y[ev],q[ev],s[ev]>t,site[ev],nsite);point=metrics(c.sum(axis=0));bm=metrics(boot@c);bootstrap[(name,budget)]=bm
            row={'method':name,'supervised':name==METHODS[2],'calibration_quiet_budget':budget,'threshold':t,'eval_positive_frames':int(y[ev].sum()),'eval_quiet_frames':int(q[ev].sum())}
            for k,v in point.items():row[k]=float(v);bounds=ci(bm[k]);row[k+'_ci_low']=bounds['low'];row[k+'_ci_high']=bounds['high']
            rows.append(row)
        t=thresholds[name]['0.02']
        for j,group in enumerate(SUBTYPES):
            mask=ev&((bits&(1<<j))>0)
            if mask.any():subrows.append({'method':name,'activity_subtype':group,'frames':int(mask.sum()),'sites':int(meta.loc[mask].site.nunique()),'flag_fraction_activity':float((s[mask]>t).mean()),'observable_rise_proxy_fraction':float(rise[mask].mean()),'pm_rise_proxy_fraction':float(pm[mask].mean()),'co2_rise_proxy_fraction':float(co[mask].mean()),'heat_rise_proxy_fraction':float(hot[mask].mean()),'is_original_positive_family':j<6,'label_scope':'activity match, NOT hazard recall'})
        # Calibrate placement only when enough sites and quiet frames exist.
        pred=np.zeros(len(x),bool)
        for loc,g in meta.groupby('location'):
            ids=g.index.to_numpy();cq=cal[ids]&q[ids];ns=int(meta.iloc[ids[cq]].site.nunique());eligible=cq.sum()>=100 and ns>=3
            lt=threshold(s[ids][cal[ids]],q[ids][cal[ids]],.02) if eligible else t
            pred[ids]=s[ids]>lt;em=ev[ids];c=conf(y[ids][em],q[ids][em],pred[ids][em],site[ids][em],nsite);m=metrics(c.sum(axis=0))
            place.append({'method':name,'location':loc,'cal_quiet_frames':int(cq.sum()),'cal_quiet_sites':ns,'location_threshold':lt,'fallback_global':not eligible,**{k:float(v) for k,v in m.items()}})
    pairs={}
    for k in ['f1','f2','recall','precision']:
        a=bootstrap[('AE_V1',.02)][k];b=bootstrap[('Positive_energy',.02)][k];pairs[k]={'AE_minus_energy':ci(a-b),'separate_AE':ci(a),'separate_energy':ci(b)}
    delta=pairs['f1']['AE_minus_energy'];conclusion='conditional evidence AE higher on this metric' if delta['low'] is not None and delta['low']>0 else 'conditional evidence energy higher' if delta['high'] is not None and delta['high']<0 else 'difference unresolved; overlapping intervals do not establish equivalence'
    pd.DataFrame(rows).to_csv(O/'bootstrap_operating_points.csv',index=False);pd.DataFrame(subrows).to_csv(O/'activity_subgroups.csv',index=False);pd.DataFrame(place).to_csv(O/'placement_threshold_trial.csv',index=False)
    (O/'paired_bootstrap.json').write_text(json.dumps({'sites':site_names,'n_sites_with_known_eval_labels':int(meta.loc[ev&(y|q)].site.nunique()),'replicates':5000,'comparison':'paired by same site draws, fixed calibration thresholds','metrics':pairs,'conclusion':conclusion,'equivalence_proven':False},indent=2),encoding='utf-8')
    (O/'thresholds.json').write_text(json.dumps(thresholds,indent=2),encoding='utf-8')
    frames=meta.copy();frames['phase']=np.where(cal,'calibration',np.where(ev,'forward_validation','purged'));frames['weak_activity_positive']=y;frames['quiet_annotation']=q;frames['activity_bits']=bits;frames['rise_proxy']=rise
    for j,v in enumerate(['pm1','pm25','pm10','co2','temp','rh']):frames[v]=d['RC'][vi,6+j]
    for name,s in scores.items():frames['score_'+name]=s
    frames['activity_subtypes']=['|'.join(SUBTYPES[j] for j in range(len(SUBTYPES)) if int(b)&(1<<j)) for b in bits]
    frames['label_known']=y|q
    frames['weak_target']=pd.array(np.where(y,1,np.where(q,0,np.nan)),dtype='Int64')
    frames['clock_timezone_assumption']='Asia/Kolkata';frames['label_scope']='weak activity / quiet annotation, not clinical danger'
    frames.to_csv(O/'frame_scores.csv.gz',index=False,compression='gzip')
    plt.rcParams.update({'font.family':'Arial','font.size':10});fig,ax=plt.subplots(figsize=(8,4.8),layout='constrained')
    for name in METHODS:
        a=pd.DataFrame(rows);a=a[a.method==name];ax.plot(100*a.quiet_flag_rate,100*a.recall,'o-',label={'AE_V1':'AE V1 INT8','Positive_energy':'Positive energy','MLP_supervised_reference':'MLP supervised reference'}[name])
        for row in a.itertuples():
            dy=-14 if (name=='AE_V1' and row.calibration_quiet_budget==.01) or (name=='Positive_energy' and row.calibration_quiet_budget==.02) else 5
            ax.annotate(f'cal {100*row.calibration_quiet_budget:g}%',(100*row.quiet_flag_rate,100*row.recall),fontsize=8,xytext=(4,dy),textcoords='offset points')
    ax.set_xlim(-2,53)
    ax.set_xlabel('Forward validation quiet frames flagged (%)');ax.set_ylabel('Weak activity recall (%)');ax.set_title('Fixed calibration budgets 1/2/5/10%; not daily false alarms');ax.grid(alpha=.25);ax.legend();fig.savefig(O/'recall_quiet_curve.png',dpi=150);plt.close(fig)
    print(json.dumps({'conclusion':conclusion,'paired_f1_difference_ci':delta,'labeled_eval_sites':int(meta.loc[ev&(y|q)].site.nunique()),'frame_file':str(O/'frame_scores.csv.gz'),'rows':len(frames)},indent=2))
if __name__=='__main__':main()
