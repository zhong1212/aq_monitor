"""Verify the local candidate bundle and golden outputs on host, not ESP OTA."""
import os
os.environ.setdefault('TF_CPP_MIN_LOG_LEVEL','2')
import json,hashlib,struct,time
import numpy as np
import tensorflow as tf
from model_utils import R,save_json

def main():
    root=R/'models/edge_candidate';manifest=json.loads((root/'manifest.json').read_text())
    assert manifest['manifest_schema']==2 and manifest['input_schema']=='aq-v2'
    assert manifest['runtime_abi']=='TFLM-131773e6' and manifest['target']=='esp32s3'
    config=json.loads((root/'anomaly_config.json').read_text())
    assert config['version']==manifest['version']
    assert set(manifest['files'])=={'anomaly_config.json','anomaly_int8.tflite','anomaly_smoke_vectors.bin','anomaly_smoke_vectors.npz'}
    checks={}
    for name,info in manifest['files'].items():
        assert '/' not in name and '\\' not in name and name not in ['.','..']
        blob=(root/name).read_bytes()
        assert len(blob)==info['size_bytes'] and hashlib.sha256(blob).hexdigest()==info['sha256']
        checks[name]={'sha256_passed':True,'bytes':len(blob)}
    smoke={}
    for name,width,outwidth in [('anomaly',60,60)]:
        raw=(root/(name+'_smoke_vectors.bin')).read_bytes()
        assert raw[:4]==b'AQE1';count,n,m=struct.unpack('<HHH',raw[4:10])
        assert (count,n,m)==(20,width,outwidth) and len(raw)==10+count*(n+m)
        x=np.frombuffer(raw[10:10+count*n],np.int8).reshape(count,n)
        expected=np.frombuffer(raw[10+count*n:],np.int8).reshape(count,m)
        engine=tf.lite.Interpreter(model_path=str(root/(name+'_int8.tflite')),num_threads=1,experimental_op_resolver_type=tf.lite.experimental.OpResolverType.BUILTIN_WITHOUT_DEFAULT_DELEGATES)
        engine.allocate_tensors();i=engine.get_input_details()[0];o=engine.get_output_details()[0]
        assert tuple(i['shape'])==(1,n) and tuple(o['shape'])==(1,m)
        assert i['dtype']==np.int8 and o['dtype']==np.int8
        assert i['quantization'][0]>0 and o['quantization'][0]>0
        outputs=[];lat=[]
        for row in x:
            engine.set_tensor(i['index'],row[None]);t=time.perf_counter_ns();engine.invoke();lat.append((time.perf_counter_ns()-t)/1000)
            y=engine.get_tensor(o['index'])[0];outputs.append(y)
            assert np.isfinite((y.astype('float32')-o['quantization'][1])*o['quantization'][0]).all()
        err=int(np.abs(np.array(outputs,dtype='int16')-expected.astype('int16')).max());assert err<=2
        smoke[name]={'vectors':count,'max_lsb_error':err,'passed':True,'max_host_invoke_us_cold_included':max(lat),'hardware':'local x86 Windows, not ESP32'}
    key='anomaly_int8.tflite';bad=bytearray((root/key).read_bytes());bad[-1]^=1
    corrupt_rejected=hashlib.sha256(bad).hexdigest()!=manifest['files'][key]['sha256'];assert corrupt_rejected
    report={'passed':True,'manifest_compatibility':True,'files':checks,'smoke':smoke,'corrupt_payload_rejected':corrupt_rejected,'scope':'Local bundle validation only. No network, active pointer switch or post-activation rollback was executed.'}
    save_json(R/'reports/edge_bundle_validation.json',report);print(json.dumps(report,indent=2))
if __name__=='__main__':main()
