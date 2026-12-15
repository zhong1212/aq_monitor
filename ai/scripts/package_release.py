"""Package source, model artifacts and key provenance, never cache/venv/raw 13GB."""
import json,zipfile,hashlib,datetime
from pathlib import Path
from model_utils import R,save_json,sha
def main(output_name='AI_E9_Model_Code.zip'):
    if Path(output_name).name!=output_name:raise ValueError('Output must be a filename within AI_E9')
    required=['reports/forecast_candidates.csv','reports/anomaly_candidates.csv','reports/rca_candidates.csv','reports/features_c_parity.json','models/edge_candidate/anomaly_int8.tflite','models/edge_candidate/rca_int8.tflite','models/edge_candidate/manifest.json','firmware/main/model_assets.cc']
    for p in required:
        if not (R/p).exists():raise RuntimeError('Missing release input '+p)
    fw=json.loads((R/'reports/firmware_build.json').read_text(encoding='utf-8'))
    if fw['return_code']!=0:raise RuntimeError('Do not release a project whose latest ESP build failed')
    source_hashes={str(p.relative_to(R)).replace('\\','/'):sha(p) for folder in ['scripts','cloud','firmware/components','firmware/main','firmware/tests','docs_source'] for p in (R/folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix in ['.py','.ps1','.c','.cc','.h','.mjs','.json','.yml','.txt']}
    save_json(R/'reports/source_hashes.json',source_hashes)
    paths=[]
    for folder in ['scripts','cloud','models','reports','logs','docs','docs_source','firmware/components','firmware/main','firmware/tests','firmware/release','data/replay','data/anomaly_v2','data/team_review','data/anomaly_continuous']:
        if (R/folder).exists():
            paths.extend(p for p in (R/folder).rglob('*') if p.is_file() and not p.name.startswith('release_package') and not any(x in p.parts for x in ['__pycache__','node_modules','.pio','.cache','.venv']) and '/archive/' not in p.as_posix())
    for p in ['README.md','EXPERIMENT_PROTOCOL.md','requirements-lock.txt','Run_AI_E9.ps1','.gitignore','firmware/CMakeLists.txt','firmware/platformio.ini','firmware/sdkconfig.defaults','firmware/Build_AI_E9.ps1','firmware/tflm_commit.txt','firmware/README.md','firmware/dependencies.lock','data/dalton/download_manifest.json','data/dalton/data_summary.json','data/dalton/official/LICENSE','data/experiment/split_manifest.json','data/experiment/summary.json','data/experiment/annotation_mapping.csv','data/experiment/feature_names.json','data/experiment/golden_fixture_selection.json']:
        if (R/p).exists():paths.append(R/p)
    paths.append(R/'data/experiment/golden_feature_rings.npz')
    paths.append(R/'data/team_events_template.csv')
    paths.append(R/'firmware/partitions_n16r8_ota.csv')
    paths.extend(p for p in (R/'data/dalton/official/Metadata').glob('*.csv'))
    # Frozen full benchmark arrays stay in AI_E9/data/experiment for local replay.
    # Archive includes source/download recipe and manifests, not another 13GB copy.
    out=R/output_name
    with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in sorted(set(paths)):z.write(p,'AI_E9/'+str(p.relative_to(R)).replace('\\','/'))
    save_json(R/'reports/release_package.json',{'file':out.name,'size_bytes':out.stat().st_size,'sha256':sha(out),'raw_data_location':str(R/'data/dalton'),'benchmark_arrays_location':str(R/'data/experiment'),'raw_and_venv_excluded':True,'created_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat()})
    print(out,out.stat().st_size)
if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser();ap.add_argument('--output',default='AI_E9_Model_Code.zip');main(ap.parse_args().output)
