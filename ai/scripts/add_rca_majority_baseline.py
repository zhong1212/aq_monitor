"""Add the missing class-imbalance diagnostic without refitting existing models.
No labels, splits or fitted model parameters change. Selection remains val-only.
Future full runs include this baseline directly in train_rca_candidates.py.
"""
import sys,json,joblib,subprocess
import numpy as np,pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.metrics import f1_score,accuracy_score,confusion_matrix
from model_utils import R,save_json
def main():
    records=json.loads((R/'reports/rca_candidates.json').read_text());sel=json.loads((R/'reports/rca_selection.json').read_text());active=sel['active_class_ids'];O=R/'models/stage1_candidates/rca';d=np.load(R/'data/experiment/anomaly_rca.npz');X=d['RC'];y=d['cause'];part=d['part'];masks=[(part==p)&np.isin(y,active) for p in range(3)];enc=np.full(len(y),-1)
    for j,k in enumerate(active):enc[y==k]=j
    m=DummyClassifier(strategy='most_frequent').fit(X[masks[0]],enc[masks[0]]);pred=np.array(active)[m.predict(X)]
    path=O/'majority.joblib';joblib.dump({'kind':'rca','scaler':None,'model':m,'active':active},path)
    r={k:records[0][k] for k in ['active_class_ids','active_classes','class_window_counts','label_scope']};r.update(model='Majority',file=str(path.relative_to(R)),model_bytes=path.stat().st_size,val_macro_f1=float(f1_score(y[masks[1]],pred[masks[1]],labels=active,average='macro',zero_division=0)),test_macro_f1=float(f1_score(y[masks[2]],pred[masks[2]],labels=active,average='macro',zero_division=0)),test_accuracy=float(accuracy_score(y[masks[2]],pred[masks[2]])),test_confusion=confusion_matrix(y[masks[2]],pred[masks[2]],labels=active+[6]).tolist())
    feed=O/'benchmark_input.npy';np.save(feed,X[masks[1]][:1]);out=O/'majority_benchmark.json';subprocess.run([sys.executable,str(R/'scripts/bench_native.py'),'--model',str(path),'--input',str(feed),'--out',str(out)],check=True);r['benchmark']=json.loads(out.read_text())
    records=[r]+[v for v in records if v['model']!='Majority'];save_json(R/'reports/rca_candidates.json',records)
    best=max(records,key=lambda v:v['val_macro_f1']);assert best['model']==sel['winner'],'Diagnostic changed winner; review before compressing.'
    sel['majority_baseline_checked']=True;save_json(R/'reports/rca_selection.json',sel)
    pd.DataFrame([{**{k:v.get(k) for k in ['model','val_macro_f1','test_macro_f1','test_accuracy','model_bytes']},'p95_us':v.get('benchmark',{}).get('p95_us'),'load_rss_delta_bytes':v.get('benchmark',{}).get('load_rss_delta_bytes')} for v in records]).to_csv(R/'reports/rca_candidates.csv',index=False)
    print('MAJORITY_BASELINE',json.dumps(r))
if __name__=='__main__':main()
