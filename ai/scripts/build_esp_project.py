"""Build the real generated ESP project, record evidence. Never flashes a board."""
import os,sys,subprocess,re,shutil,time,json
from pathlib import Path
from model_utils import R,save_json,sha
def main():
    for name in ['model_assets.h','model_assets.cc','model_config.h']:
        if not (R/'firmware/main'/name).exists():raise RuntimeError('Run export_esp_assets.py with real models before building')
    env=os.environ.copy();env.update(PLATFORMIO_CORE_DIR=str(R/'.cache/platformio'),PLATFORMIO_SETTING_ENABLE_TELEMETRY='no',IDF_TOOLS_PATH=str(R/'.cache/idf_tools'),IDF_COMPONENT_CACHE_PATH=str(R/'.cache/idf_component_cache'),PYTHONIOENCODING='utf-8')
    if shutil.which('git') is None:
        bundled=Path('C:/Users/pc/.cache/codex-runtimes/codex-primary-runtime/dependencies/native/git/cmd')
        if (bundled/'git.exe').exists():env['PATH']=str(bundled)+os.pathsep+env.get('PATH','')
    log=R/'logs/firmware_build.log';t=time.time()
    with log.open('wb') as f:p=subprocess.run([sys.executable,'-m','platformio','run','--project-dir',str(R/'firmware'),'-j','4'],env=env,stdout=f,stderr=subprocess.STDOUT)
    s=log.read_text(encoding='utf-8',errors='replace');s=re.sub(r'\x1b\[[0-9;]*m','',s)
    ram=re.search(r'RAM:.*?used\s+(\d+)\s+bytes',s);flash=re.search(r'Flash:.*?used\s+(\d+)\s+bytes',s)
    report={'status':'Build ESP32-S3 thành công, chưa flash/đo bo' if p.returncode==0 else 'Build ESP32-S3 chưa đạt, xem logs/firmware_build.log','return_code':p.returncode,'elapsed_seconds':time.time()-t,'platform':'espressif32@9.0.0','target':'esp32s3','tflm_commit':(R/'firmware/tflm_commit.txt').read_text().strip(),'linked_static_ram_bytes':int(ram.group(1)) if ram else None,'linked_flash_bytes':int(flash.group(1)) if flash else None,'hardware_measured':False,'note':'Linker/static memory is not measured heap peak, Wi-Fi/TLS/OLED are not enabled in the standalone benchmark.'}
    if p.returncode==0:
        dest=R/'firmware/release';dest.mkdir(exist_ok=True)
        for name in ['firmware.bin','bootloader.bin','partitions.bin']:
            src=R/'firmware/.pio/build/esp32s3'/name
            if src.exists():shutil.copyfile(src,dest/name)
        report['binaries']={p.name:{'size_bytes':p.stat().st_size,'sha256':sha(p)} for p in dest.glob('*.bin')}
    save_json(R/'reports/firmware_build.json',report);print(json.dumps(report,ensure_ascii=True,indent=2))
    if p.returncode:sys.exit(p.returncode)
if __name__=='__main__':main()
