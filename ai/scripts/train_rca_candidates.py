import os
os.environ.setdefault('OMP_NUM_THREADS','4')
import sys,json,time,joblib,subprocess
import numpy as np,pandas as pd
import lightgbm as lgb
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.dummy import DummyClassifier
from sklearn.metrics import f1_score,accuracy_score,confusion_matrix
from model_utils import R,save_json
E=R/'data/experiment';O=R/'models/stage1_candidates/rca';O.mkdir(parents=True,exist_ok=True)
NAMES=['nau_an','khoi_dot','dong_nguoi','bui_tho','ngoai_troi','loi_cam_bien','khong_ro']
def rules(X):
    # Same evidence rules as original, without pretending CRC/stale is in the 21 features.
    out=np.full(len(X),6,int)
    for i,e in enumerate(X):
        if e[1]>=2.5 and e[2]<.5:out[i]=3
        elif e[0]>=2 and (e[4]>=.35 or e[5]>=1.5):out[i]=0
        elif e[0]>=2 and e[2]>=.85:out[i]=1
        elif e[3]>=4 and e[0]<1.5:out[i]=2
        elif e[0]>=1.3 and e[3]<0:out[i]=4
    return out
def main():
    d=np.load(E/'anomaly_rca.npz');X=d['RC'];y=d['cause'];part=d['part'];tr=part==0;va=part==1;te=part==2
    counts={k:[int(np.sum((part==p)&(y==k))) for p in range(3)] for k in range(7)}
    active=[k for k,c in counts.items() if c[0]>=30 and c[1]>=10]
    if len(active)<2:
        save_json(R/'reports/rca_candidates.json',{'status':'insufficient supervised classes','counts':counts,'active':active});return
    masks=[(part==p)&np.isin(y,active) for p in range(3)]
    y_enc=np.full(len(y),-1,int)
    for j,k in enumerate(active):y_enc[y==k]=j
    records=[]
    def record(name,pred,model=None):
        r={'model':name,'active_class_ids':active,'active_classes':[NAMES[k] for k in active],'class_window_counts':{NAMES[k]:v for k,v in counts.items()},'val_macro_f1':float(f1_score(y[masks[1]],pred[masks[1]],labels=active,average='macro',zero_division=0)),'test_macro_f1':float(f1_score(y[masks[2]],pred[masks[2]],labels=active,average='macro',zero_division=0)),'test_accuracy':float(accuracy_score(y[masks[2]],pred[masks[2]])),'test_confusion':confusion_matrix(y[masks[2]],pred[masks[2]],labels=active+[6]).tolist(),'label_scope':'30-minute weak activity labels, not validated physical root causes'}
        if model is not None:
            p=O/(name.lower()+'.joblib');joblib.dump({'kind':'rca','scaler':None,'model':model,'active':active,'feature_names':json.loads((E/'feature_names.json').read_text())['rca']},p);r['file']=str(p.relative_to(R));r['model_bytes']=p.stat().st_size
        records.append(r);save_json(R/'reports/rca_candidates.json',records);print('RCA_RESULT',json.dumps(r),flush=True)
    majority=DummyClassifier(strategy='most_frequent').fit(X[masks[0]],y_enc[masks[0]])
    record('Majority',np.array(active)[majority.predict(X)],majority)
    record('Rules',rules(X))
    log=make_pipeline(StandardScaler(),LogisticRegression(max_iter=1500,class_weight='balanced',random_state=42)).fit(X[masks[0]],y_enc[masks[0]])
    record('LogisticRegression',np.array(active)[log.predict(X)],log)
    rf=RandomForestClassifier(n_estimators=150,max_depth=12,min_samples_leaf=10,class_weight='balanced',n_jobs=4,random_state=42).fit(X[masks[0]],y_enc[masks[0]])
    record('RandomForest',np.array(active)[rf.predict(X)],rf)
    gb=lgb.LGBMClassifier(n_estimators=1000,num_leaves=15,learning_rate=.03,min_child_samples=25,class_weight='balanced',n_jobs=4,random_state=42,verbosity=-1)
    gb.fit(X[masks[0]],y_enc[masks[0]],eval_set=[(X[masks[1]],y_enc[masks[1]])],callbacks=[lgb.early_stopping(70,verbose=False)])
    gb.booster_.save_model(str(O/'lightgbm_model.txt'));record('LightGBM',np.array(active)[gb.predict(X)],gb)
    # Explanations are feature contributions in the fitted model, not proof of causation.
    sample=np.flatnonzero(masks[2])[:5]
    contrib=gb.booster_.predict(X[sample],pred_contrib=True)
    save_json(R/'reports/rca_lightgbm_explanation_examples.json',{'feature_names':json.loads((E/'feature_names.json').read_text())['rca'],'row_indices':sample.tolist(),'contributions':contrib.tolist(),'note':'LightGBM TreeSHAP-style raw-score contributions, class blocks include bias. Weak labels only.'})
    feed=O/'benchmark_input.npy';np.save(feed,X[masks[1]][:1])
    for r in records:
        if 'file' not in r:continue
        out=O/(r['model'].lower()+'_benchmark.json')
        subprocess.run([sys.executable,str(R/'scripts/bench_native.py'),'--model',str(R/r['file']),'--input',str(feed),'--out',str(out)],check=True)
        r['benchmark']=json.loads(out.read_text())
    save_json(R/'reports/rca_candidates.json',records)
    pd.DataFrame([{**{k:r.get(k) for k in ['model','val_macro_f1','test_macro_f1','test_accuracy','model_bytes']},'p95_us':r.get('benchmark',{}).get('p95_us'),'load_rss_delta_bytes':r.get('benchmark',{}).get('load_rss_delta_bytes')} for r in records]).to_csv(R/'reports/rca_candidates.csv',index=False)
    best=max(records,key=lambda r:r['val_macro_f1'])
    save_json(R/'reports/rca_selection.json',{'stage':2,'winner':best['model'],'criterion':'highest validation macro F1 on supported weak activity classes','test_used_for_selection':False,'active_class_ids':active,'unsupported_classes':[NAMES[k] for k in range(7) if k not in active],'confidence':'raw model probabilities, not calibrated health/cause certainty','provisional':True})
if __name__=='__main__':main()
