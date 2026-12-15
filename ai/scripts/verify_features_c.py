"""Compile and compare actual frozen DALTON feature rings against the Python pipeline."""
import sys,subprocess,ctypes,json
from pathlib import Path
import numpy as np
from model_utils import R,save_json
O=R/'.cache/c_feature_test';O.mkdir(parents=True,exist_ok=True)
src=R/'firmware/components/aq_ai';dll=O/'aq_features.dll'
subprocess.run([sys.executable,'-m','ziglang','cc','-shared','-O2',str(src/'aq_features.c'),'-I'+str(src/'include'),'-lm','-o',str(dll)],check=True)
lib=ctypes.CDLL(str(dll));P=ctypes.POINTER(ctypes.c_float)
data=np.load(R/'data/experiment/golden_feature_rings.npz');rings=data['rings'];results={}
for name,key,width in [('ae','ae_features',60),('rca','rca_features',21)]:
    f=getattr(lib,'aq_features_'+name);f.argtypes=[P,P];f.restype=ctypes.c_bool
    got=[]
    for ring in rings:
        ring=np.ascontiguousarray(ring,dtype='float32');out=np.empty(width,dtype='float32')
        assert f(ring.ctypes.data_as(P),out.ctypes.data_as(P));got.append(out)
    ref=data[key];got=np.array(got);diff=np.abs(got-ref);tol=1e-5+1e-4*np.abs(ref)
    passed=bool(np.all(diff<=tol));results[name]={'n_rings':len(rings),'n_features':width,'max_abs_error':float(diff.max()),'passed':passed,'tolerance':'1e-5 + 1e-4 * abs(reference)'}
    if not passed:
        i,j=np.unravel_index(np.argmax(diff/tol),diff.shape);raise AssertionError(f'{name} mismatch [{i},{j}] C={got[i,j]} Python={ref[i,j]}')
# A bad PMS flag must not suppress valid CO2/temperature warnings.
class T(ctypes.Structure):_fields_=[('pm25',ctypes.c_float),('pm10',ctypes.c_float),('co2',ctypes.c_float),('temp',ctypes.c_float),('rise',ctypes.c_float)]
fast=lib.aq_fast_check;fast.argtypes=[P,ctypes.c_bool,ctypes.c_bool,ctypes.c_float,ctypes.c_float,ctypes.POINTER(T)];fast.restype=ctypes.c_uint32
cfg=T(75,150,1500,35,2);now=np.array([10,12,20,1800,37,50],dtype='float32');bits=fast(now.ctypes.data_as(P),False,True,36,5,ctypes.byref(cfg));assert bits&4 and bits&8 and bits&16 and not bits&1
results['fast_check']={'pms_fault_does_not_suppress_scd_alert':True,'thresholds':'functional test only, not health thresholds','trigger_bits':int(bits)}
save_json(R/'reports/features_c_parity.json',results);print(json.dumps(results,indent=2))
