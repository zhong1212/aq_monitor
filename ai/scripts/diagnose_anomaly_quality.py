"""Validation-only recovery experiment. Never updates active models or scores test.

Compare score aggregation and quiet-reference threshold budgets on a forward
calibration/evaluation split INSIDE the old validation set. Activity labels remain
weak; evaluation quiet flags are not false alarms/day. No point adjustment.
"""
import os
os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL','2')
os.environ.setdefault('OMP_NUM_THREADS','4')
import json,hashlib
from pathlib import Path
import numpy as np,pandas as pd
import tensorflow as tf
from sklearn.metrics import precision_recall_fscore_support

R=Path(__file__).resolve().parents[1]
O=R/'reports/anomaly_recovery';O.mkdir(parents=True,exist_ok=True)
V=['pm1','pm25','pm10','co2','temp','rh']
CAUSES=['nau_an','khoi_dot','dong_nguoi','bui_tho','ngoai_troi','loi_cam_bien','khong_ro']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8')

def metrics(score,thr,y,quiet,mask):
    known=mask&((y>0)|(quiet>0));pred=score>thr
    if not known.any():return {'n_known':0,'precision':None,'recall':None,'f1':None,'quiet_flag_rate':None}
    p,r,f,_=precision_recall_fscore_support(y[known],pred[known],average='binary',zero_division=0)
    q=mask&(quiet>0)
    return {'n_known':int(known.sum()),'positive_windows':int((mask&(y>0)).sum()),'quiet_windows':int(q.sum()),'precision':float(p),'recall':float(r),'f1':float(f),'quiet_flag_rate':float(pred[q].mean()) if q.any() else None,'flag_rate_all_sampled_origins':float(pred[mask].mean()),'true_positive_windows':int((pred&mask&(y>0)).sum()),'quiet_flags':int((pred&q).sum())}

def predict_residuals(path,x):
    it=tf.lite.Interpreter(model_path=str(path),num_threads=1,experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_WITHOUT_DEFAULT_DELEGATES)
    it.allocate_tensors();a=it.get_input_details()[0];b=it.get_output_details()[0]
    ins,inz=a['quantization'];outs,outz=b['quantization'];result=np.empty_like(x)
    for k,row in enumerate(x):
        q=np.clip(np.rint(row/ins)+inz,-128,127).astype('int8')[None]
        it.set_tensor(a['index'],q);it.invoke()
        result[k]=(it.get_tensor(b['index'])[0].astype('float32')-outz)*outs
    assert np.isfinite(result).all()
    return ((result-x).reshape(-1,10,6)**2).mean(axis=1)

def forward_validation_split(origins):
    meta=origins.reset_index(drop=True).assign(ts=lambda frame:pd.to_datetime(frame.ts))
    cal=np.zeros(len(meta),bool);ev=np.zeros(len(meta),bool);boundaries=[]
    for site,g in meta.groupby('site',sort=True):
        # Shared cutoff for all sensors. 30 minutes for weak activity windows,
        # then 80 minutes forward purge to avoid overlapping feature histories.
        cut=g.ts.sort_values().iloc[len(g)//2]
        ci=g.index[g.ts<cut-pd.Timedelta(minutes=30)];ei=g.index[g.ts>=cut+pd.Timedelta(minutes=80)]
        cal[ci]=True;ev[ei]=True
        boundaries.append({'site':site,'cut':str(cut),'cal_origins':len(ci),'eval_origins':len(ei)})
    return cal,ev,boundaries


def main():
    model=R/'models/edge_candidate/anomaly_int8.tflite';config=R/'models/edge_candidate/anomaly_config.json'
    before={str(p.relative_to(R)):sha(p) for p in [model,config]}
    d=np.load(R/'data/experiment/anomaly_rca.npz');part=d['part'];vi=np.flatnonzero(part==1)
    ti=np.load(R/'models/stage1_candidates/anomaly/normal_train_indices.npy');assert np.all(part[ti]==0)
    x=d['AE'][vi];tx=d['AE'][ti];weak=d['weak'][vi];quiet=d['normal'][vi];cause=d['cause'][vi];raw=d['RC'][vi]
    meta=pd.read_csv(R/'data/experiment/origins.csv.gz').iloc[vi].reset_index(drop=True);meta.ts=pd.to_datetime(meta.ts)
    cal,ev,boundaries=forward_validation_split(meta)
    assert not (cal&ev).any() and (quiet[cal]>0).sum()>=50 and (quiet[ev]>0).sum()>=50
    protocol={'phase':'validation-only recovery; original test not scored','original_split_sha256':json.loads((R/'data/experiment/summary.json').read_text())['split_sha256'],'selection':'maximize weak recall on calibration subject to quiet flagged fraction <=2%; tie: precision, then fewer quiet flags','score_variants':['mse_mean','mse_max_channel','mse_max_channel_train_normalized'],'quiet_quantiles':[.995,.99,.98,.95,.90],'quiet_budget':.02,'selection_uses_forward_evaluation':False,'feature_purge_minutes':80,'cal_label_margin_minutes':30,'site_cutoffs':boundaries,'limitations':['Same public validation data was observed in earlier model selection. This internal forward split is a diagnostic, not a fresh independent test.','Activity labels are not verified pollution events; quiet annotations are not certified clean air.','Threshold budget is a fraction of sampled quiet windows, not false alarms/day.','No debounce/event-level results: original benchmark origins are sampled and not every minute.','Do not promote a deployment policy from these weak labels alone.']}
    # Freeze the candidate set and calibration-only rule before scoring.
    save(O/'protocol.json',protocol)
    channels=predict_residuals(model,x);train_channels=predict_residuals(model,tx)
    scale=np.maximum(np.quantile(train_channels,.99,axis=0),1e-4)
    scores={'mse_mean':channels.mean(axis=1),'mse_max_channel':channels.max(axis=1),'mse_max_channel_train_normalized':(channels/scale).max(axis=1)}
    rows=[]
    for name,score in scores.items():
        for q in protocol['quiet_quantiles']:
            threshold=float(np.quantile(score[cal&(quiet>0)],q));m=metrics(score,threshold,weak,quiet,cal)
            rows.append({'score':name,'quantile':q,'threshold':threshold,**m})
    pd.DataFrame(rows).to_csv(O/'calibration_tradeoffs.csv',index=False)
    feasible=[r for r in rows if r['quiet_flag_rate']<=protocol['quiet_budget']]
    chosen=sorted(feasible,key=lambda r:(-r['recall'],-r['precision'],r['quiet_flag_rate'],r['score'],r['quantile']))[0]
    baseline=next(r for r in rows if r['score']=='mse_mean' and r['quantile']==.995)
    save(O/'frozen_trial_choice.json',{'chosen':chosen,'baseline_recalibrated_on_same_calibration_only':baseline,'channel_train_error_q99':scale.tolist(),'deployment_policy_changed':False})
    # First score the forward evaluation only after the choice is frozen.
    comparison=[]
    for label,row in [('baseline_cal_only',baseline),('trial_selected_cal_only',chosen)]:
        comparison.append({'policy':label,'score':row['score'],'quantile':row['quantile'],'threshold':row['threshold'],**metrics(scores[row['score']],row['threshold'],weak,quiet,ev)})
    pd.DataFrame(comparison).to_csv(O/'forward_validation_comparison.csv',index=False)
    current=json.loads(config.read_text(encoding='utf-8'))
    old=metrics(scores['mse_mean'],current['threshold'],weak,quiet,np.ones(len(vi),bool))
    per_cause=[]
    for cid in sorted(set(cause[cause>=0])):
        mask=ev&(cause==cid);score=scores[chosen['score']]
        if mask.any():per_cause.append({'cause':CAUSES[int(cid)],'n_forward_eval':int(mask.sum()),'trial_flagged_fraction':float((score[mask]>chosen['threshold']).mean()),'median_current_pm25':float(np.median(raw[mask,7])),'median_current_co2':float(np.median(raw[mask,9])),'median_current_temp':float(np.median(raw[mask,10])),'fraction_abs_deviation_input_below_one_scale_all_channels':float((np.abs(x[mask]).max(axis=1)<1).mean())})
    pd.DataFrame(per_cause).to_csv(O/'activity_audit.csv',index=False)
    prevalence=float(weak[(weak>0)|(quiet>0)].mean());always_f1=2*prevalence/(1+prevalence)
    report={'protocol':protocol,'model_sha256':before[str(model.relative_to(R))],'n_train_reference':len(ti),'n_validation_origins':len(vi),'calibration_quiet_windows':int((cal&(quiet>0)).sum()),'forward_eval_quiet_windows':int((ev&(quiet>0)).sum()),'old_config_full_validation_diagnostic':old,'calibration_choice':chosen,'forward_comparison':comparison,'activity_audit':per_cause,'known_validation_positive_fraction':prevalence,'always_alarm_weak_validation_f1':always_f1,'test_scored':False,'active_model_or_config_changed':False}
    after={str(p.relative_to(R)):sha(p) for p in [model,config]};assert before==after
    report['active_artifact_hashes_unchanged']=True
    save(O/'diagnosis.json',report)
    np.savez_compressed(O/'validation_scores.npz',origin_indices=vi,calibration=cal,forward_eval=ev,channel_mse=channels,weak=weak,quiet=quiet,**scores)
    print(json.dumps({k:report[k] for k in ['n_train_reference','n_validation_origins','calibration_quiet_windows','forward_eval_quiet_windows','old_config_full_validation_diagnostic','calibration_choice','forward_comparison','always_alarm_weak_validation_f1','test_scored','active_artifact_hashes_unchanged']},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
