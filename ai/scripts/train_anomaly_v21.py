"""Predeclared second recovery round: upward deviations and masked prediction.
Keeps all original weak labels and the same calibration budget. Does not reuse
test results to select the winner. This is iterative research, not fresh testing.
"""
import os
os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL','2');os.environ.setdefault('OMP_NUM_THREADS','4')
import json,time,shutil
import numpy as np,pandas as pd,tensorflow as tf
from model_utils import R,save_json,sha,dense_onnx
from compress_selected import net,representative,convert,infer_file
from train_anomaly_v2 import metric,threshold_budget

O=R/'models/anomaly_v21';P=R/'reports/anomaly_v21';O.mkdir(parents=True,exist_ok=True);P.mkdir(parents=True,exist_ok=True)
W=np.array([.1,.3,.1,.3,.2,0],dtype='float32')
def up_score(x,pred,tail=60):return (np.maximum(x[:,-tail:]-pred[:,-tail:],0).reshape(-1,tail//6,6)**2*W).sum(axis=2).mean(axis=1)
def main():
    start=time.time();tf.keras.utils.set_random_seed(209)
    protocol={'round':'V2.1 iterative recovery','changes':['positive residual score, ignores RH for upward pollution/heat objective','masked last 2 or 5 minutes to prevent direct reconstruction copying'],'weights':W.tolist(),'normal_fit':'same 8000 balanced normal proxies as V2','threshold_quiet_budget':.02,'max_epochs':45,'selection':'same calibration weak recall, lower all-origin flags and bytes tie-break as V2','test_is_reused_benchmark_not_fresh':True,'labels_unchanged':True,'product_ground_truth_available':False}
    save_json(P/'protocol.json',protocol)
    d=np.load(R/'data/experiment/anomaly_rca.npz');X=d['AE'];part=d['part'];y=d['weak'];quiet=d['normal'];vi=np.flatnonzero(part==1);te=part==2
    split=np.load(R/'reports/anomaly_recovery/validation_scores.npz');cal=split['calibration'];ev=split['forward_eval'];fitidx=np.load(R/'models/anomaly_v2/fit_indices.npz');fit=fitidx['fit'];stop=fitidx['stop']
    old=R/'models/edge_candidate/anomaly_int8.tflite';pred,_,_=infer_file(old,X[vi],bench=False)
    records=json.loads((R/'reports/anomaly_v2/candidates_calibration.json').read_text());scoremap={};modelmap={}
    # Preserve V2 candidate scores deterministically, but do not select by forward metrics.
    records=[{k:v for k,v in r.items() if k!='forward_validation'} for r in records]
    def add(name,kind,score,path,**extra):
        thr=threshold_budget(score[cal],quiet[vi][cal]);r={'model':name,'kind':kind,'supervised':False,'threshold':thr,'calibration':metric(score[cal],thr,y[vi][cal],quiet[vi][cal]),'file':str(path.relative_to(R)),'model_bytes':path.stat().st_size,**extra};records.append(r);scoremap[name]=score;print('V21_CANDIDATE',json.dumps(r),flush=True)
    marker=O/'positive_energy.json';save_json(marker,{'weights':W.tolist(),'kind':'positive_energy','params':0})
    add('Positive deviation energy','positive_energy',up_score(X[vi],np.zeros_like(X[vi])),marker,params=0,mask_tail=0,score_tail=60)
    add('V1 AE positive residual','positive_reconstruction',up_score(X[vi],pred),old,params=4484,mask_tail=0,score_tail=60)
    for tail in [12,30]:
        tf.keras.utils.set_random_seed(300+tail);m=net([60,32,8,32,60]);xt=X[fit].copy();xs=X[stop].copy();xt[:,-tail:]=0;xs[:,-tail:]=0
        m.compile(optimizer=tf.keras.optimizers.Adam(.001),loss='mse')
        hist=m.fit(xt,X[fit],validation_data=(xs,X[stop]),epochs=45,batch_size=256,verbose=2,callbacks=[tf.keras.callbacks.EarlyStopping(patience=6,restore_best_weights=True)])
        name=f'Masked AE {tail//6}min upward';p=O/f'masked_{tail}.onnx';m.save(O/f'masked_{tail}.keras');dense_onnx(m,p);modelmap[name]=m
        xv=X[vi].copy();xv[:,-tail:]=0;pv=m.predict(xv,batch_size=1024,verbose=0)
        add(name,'positive_reconstruction',up_score(X[vi],pv,tail),p,params=m.count_params(),mask_tail=tail,score_tail=tail,epochs=len(hist.history['loss']))
    ranked=sorted([r for r in records if not r['supervised']],key=lambda r:(-r['calibration']['recall'],r['calibration']['flag_fraction_all_origins'],r['model_bytes']))
    win=ranked[0];save_json(P/'selection_frozen.json',{'winner':win,'ranking':[r['model'] for r in ranked],'test_used_for_selection':False,'forward_used_for_selection':False})
    # Only after freeze, evaluate the selected candidate on later validation/test.
    selected=O/'selected';selected.mkdir(exist_ok=True);name=win['model'];kind=win['kind'];tail=win.get('mask_tail',0);stail=win.get('score_tail',60)
    if name in modelmap:
        path=selected/'anomaly_int8.tflite';ct=X[part==0].copy();ct[:,-tail:]=0;convert(modelmap[name],path,representative(ct))
        xv=X[vi].copy();xv[:,-tail:]=0;pv,info,q=infer_file(path,xv);score=up_score(X[vi],pv,stail)
        xtest=X[te].copy();xtest[:,-tail:]=0;pt,_,_=infer_file(path,xtest,bench=False);testscore=up_score(X[te],pt,stail)
        picks=np.flatnonzero(cal)[:20];sc,zp=info['output_quantization'];np.savez(selected/'anomaly_smoke_vectors.npz',input=q(xv[picks]),output=np.clip(np.rint(pv[picks]/sc)+zp,-128,127).astype('int8'),features=X[vi][picks])
    elif name=='V1 AE positive residual':
        path=selected/'anomaly_int8.tflite';shutil.copy2(old,path);shutil.copy2(R/'models/edge_candidate/anomaly_smoke_vectors.npz',selected/'anomaly_smoke_vectors.npz');score=scoremap[name];pt,info,_=infer_file(path,X[te],bench=False);testscore=up_score(X[te],pt)
    elif kind=='positive_energy':
        path=selected/'positive_energy.json';shutil.copy2(marker,path);score=scoremap[name];testscore=up_score(X[te],np.zeros_like(X[te]));info={'size_bytes':path.stat().st_size}
    else:
        # V2 incumbent won; its locked result is retained, not re-selected using test.
        old_result=json.loads((R/'reports/anomaly_v2/selected_result.json').read_text());save_json(P/'selected_result.json',{'incumbent_v2_retained':True,'selection':win,'v2_result':old_result,'product_quality_accepted':False});save_json(P/'candidates_calibration.json',records);print('V21_INCUMBENT_RETAINED',name,flush=True);return
    threshold=threshold_budget(score[cal],quiet[vi][cal]);cm=metric(score[cal],threshold,y[vi][cal],quiet[vi][cal]);fm=metric(score[ev],threshold,y[vi][ev],quiet[vi][ev]);tm=metric(testscore,threshold,y[te],quiet[te])
    original=json.loads((R/'reports/anomaly_v2/selected_result.json').read_text())['v1_original_threshold_test']
    guard=bool(fm['quiet_flag_rate']<=.02 and fm['recall']>json.loads((R/'reports/anomaly_v2/candidates_with_forward_validation.json').read_text())[0]['forward_validation']['recall'])
    result={'winner':name,'kind':kind,'mask_tail':tail,'score_tail':stail,'weights':W.tolist(),'threshold':threshold,'calibration':cm,'forward_validation':fm,'test_reused_benchmark':tm,'original_v1_test':original,'forward_guard_passed':guard,'product_quality_accepted':False,'artifact':info,'elapsed_seconds':time.time()-start}
    cfg={'version':'0.2.1+dalton.proxy','kind':kind,'feature_version':'ae-feat-1','mask_tail':tail,'score_tail':stail,'score_weights':W.tolist(),'threshold':threshold,'forward_guard_passed':guard,'status':'experimental, verified pollution event labels still required','product_quality_accepted':False,'sha256':sha(path)}
    save_json(selected/'anomaly_config.json',cfg);save_json(P/'selected_result.json',result);save_json(P/'candidates_calibration.json',records)
    pd.DataFrame([{'model':r['model'],'supervised':r['supervised'],'cal_weak_recall':r['calibration']['recall'],'cal_weak_f1':r['calibration']['f1'],'cal_quiet_flag_rate':r['calibration']['quiet_flag_rate'],'bytes':r['model_bytes']} for r in records]).to_csv(P/'candidates_calibration.csv',index=False)
    print('V21_SELECTED_RESULT',json.dumps(result),flush=True)
if __name__=='__main__':main()
