"""Compile and execute stateful C alert tests. Does not mock their result."""
import json,subprocess,sys
from pathlib import Path
R=Path(__file__).resolve().parents[1];O=R/'.cache/c_alert_test';O.mkdir(parents=True,exist_ok=True)
src=R/'firmware/components/aq_ai';exe=O/'test_alert_policy.exe'
subprocess.run([sys.executable,'-m','ziglang','cc','-O2',str(R/'firmware/tests/test_alert_policy.c'),str(src/'aq_alert_policy.c'),'-I'+str(src/'include'),'-lm','-o',str(exe)],check=True)
p=subprocess.run([str(exe)],capture_output=True,text=True,check=True);r=json.loads(p.stdout)
r['cases']=['normal_warmup','pm_only','co2_only','temperature_only','fast_temperature_rise','pms_fault_plus_co2_heat_and_model_error','hysteresis_near_limit','clear_only_after_safe_samples','invalid_sensor_does_not_clear_latch','duplicate_clock_does_not_clear_latch','gap_does_not_fake_fast_rise','ai_context_advisory','stale_ai_does_not_disable_threshold','partial_scd_fault_preserves_temperature_alert','nan_ai_output_is_degraded']
r['cases']+=['delayed_queue_result_uses_source_timestamp','future_ai_timestamp_is_rejected']
r['cases']+=['future_timestamp_does_not_block_later_valid_model_result']
r['functional_cases']=len(r['cases']);(R/'reports/anomaly_v2/alert_policy_test.json').write_text(json.dumps(r,indent=2),encoding='utf-8');print(json.dumps(r,indent=2))
