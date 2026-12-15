"""Verify trained Keras vs ONNX on fixed TRAIN vectors, including masked input."""
import os
os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL','2')
import json,numpy as np,tensorflow as tf,onnxruntime as ort
from model_utils import R,save_json
def main():
    d=np.load(R/'data/experiment/anomaly_rca.npz');x=d['AE'][np.flatnonzero(d['part']==0)[:32]];records=[]
    pairs=[('anomaly_v2',n,0) for n in ['ae8','ae3','dae4','dae8mask','weak_mlp']]+[('anomaly_v21','masked_12',12),('anomaly_v21','masked_30',30)]
    for folder,name,tail in pairs:
        p=R/'models'/folder/name;m=tf.keras.models.load_model(p.with_suffix('.keras'),compile=False);z=x.copy()
        if tail:z[:,-tail:]=0
        expected=m.predict(z,batch_size=32,verbose=0);so=ort.SessionOptions();so.intra_op_num_threads=1;s=ort.InferenceSession(str(p.with_suffix('.onnx')),sess_options=so,providers=['CPUExecutionProvider']);actual=s.run(None,{'x':z})[0]
        err=float(np.max(np.abs(expected-actual)));passed=bool(np.allclose(expected,actual,atol=1e-4,rtol=1e-4));assert passed,(name,err)
        records.append({'model':name,'n_train_vectors':32,'mask_tail':tail,'max_absolute_error':err,'passed':passed})
    save_json(R/'reports/anomaly_v21/onnx_parity.json',{'passed':True,'models':records,'tolerance':'atol=1e-4, rtol=1e-4','scope':'numerical export parity, not predictive accuracy'});print(json.dumps(records,indent=2))
if __name__=='__main__':main()
