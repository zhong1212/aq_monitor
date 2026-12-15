import json,sys,platform
from pathlib import Path
from model_utils import R,save_json
def read(p):return json.loads((R/p).read_text(encoding='utf-8'))
def main():
    fw=read('reports/firmware_build.json') if (R/'reports/firmware_build.json').exists() else {'status':'Chưa có kết quả build'}
    data={'data':read('data/dalton/data_summary.json'),'exp':read('data/experiment/summary.json'),'forecast':read('reports/forecast_candidates.json'),'fsel':read('reports/forecast_selection.json'),'fcomp':read('reports/forecast_compression.json'),'anomaly':read('reports/anomaly_candidates.json'),'asel':read('reports/anomaly_selection.json'),'acomp':read('reports/anomaly_compression.json'),'compSel':read('reports/compression_selection.json'),'rca':read('reports/rca_candidates.json'),'rsel':read('reports/rca_selection.json'),'rcad':read('reports/rca_distillation.json'),'parity':read('reports/features_c_parity.json'),'fw':fw,'platform':{'os':platform.platform(),'cpu':platform.processor(),'python':sys.version}}
    if (R/'reports/system_info.json').exists():data['platform']=read('reports/system_info.json')
    if (R/'reports/forecast_final_export.json').exists():data['fexport']=read('reports/forecast_final_export.json')
    save_json(R/'docs_source/document_data.json',data);print('DOCUMENT_DATA_READY')
if __name__=='__main__':main()
