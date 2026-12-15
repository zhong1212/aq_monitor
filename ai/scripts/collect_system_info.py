import os,sys,platform,importlib.metadata,datetime,json
import psutil
from model_utils import R,save_json
cpu=platform.processor()
if sys.platform=='win32':
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as key:cpu=winreg.QueryValueEx(key,'ProcessorNameString')[0]
versions={}
for name in ['numpy','pandas','scikit-learn','lightgbm','tensorflow-cpu','onnx','onnxruntime','onnxmltools','platformio','ziglang']:
    try:versions[name]=importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:pass
save_json(R/'reports/system_info.json',{'recorded_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'os':platform.platform(),'arch':platform.machine(),'cpu':cpu,'logical_cpus':psutil.cpu_count(),'physical_cpus':psutil.cpu_count(logical=False),'ram_total_bytes':psutil.virtual_memory().total,'python':sys.version,'versions':versions,'train_threads':4,'onnx_inference_threads':1,'cpu_frequency_pinned':False,'gpu_used':False})
print(cpu)
