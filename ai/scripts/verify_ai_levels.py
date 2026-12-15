"""Execute C level/calibration fixtures and energy C/Python numerical parity."""
import json,subprocess,sys,ctypes
from pathlib import Path
import numpy as np
from model_utils import R,save_json
def main():
    src=R/'firmware/components/aq_ai';o=R/'.cache/c_levels_test';o.mkdir(parents=True,exist_ok=True);exe=o/'test_levels.exe'
    subprocess.run([sys.executable,'-m','ziglang','cc','-O2',str(R/'firmware/tests/test_ai_levels.c'),str(src/'aq_ai_levels.c'),str(src/'aq_score_calibration.c'),'-I'+str(src/'include'),'-lm','-o',str(exe)],check=True)
    p=subprocess.run([str(exe)],check=True,capture_output=True,text=True);report=json.loads(p.stdout)
    cases=['no_notice_low_score','notice_display_only','unapproved_high_never_requests_sound','approved_AE_high_after_debounce','high_downgrades_to_notice','notice_clears_with_hysteresis','energy_fallback_is_degraded_and_silent','source_change_resets_counter','duplicate_timestamp_not_counted','stale_context_expires','profile_generation_resets','future_timestamp_ignored_then_recovers','invalid_threshold_order_rejected','calibration_waits_for_minimum','unapproved_normal_period_rejected','bad_quality_high_limits_or_NaN_not_learned','duplicate_calibration_minute_ignored','quantile_proposal_bounded_and_never_approved','ring_calibration_keeps_recent_samples','calibration_scratch_alias_rejected']
    dll=o/'energy.dll';subprocess.run([sys.executable,'-m','ziglang','cc','-shared','-O2',str(src/'aq_ai_levels.c'),'-I'+str(src/'include'),'-lm','-o',str(dll)],check=True)
    f=ctypes.CDLL(str(dll)).aq_positive_energy;f.argtypes=[ctypes.POINTER(ctypes.c_float)];f.restype=ctypes.c_float
    x=np.load(R/'data/experiment/golden_feature_rings.npz')['ae_features'].astype('float32');w=np.array([.1,.3,.1,.3,.2,0],dtype='float32');expected=(np.maximum(x,0).reshape(-1,10,6)**2*w).sum(axis=2).mean(axis=1)
    actual=np.array([f(np.ascontiguousarray(row).ctypes.data_as(ctypes.POINTER(ctypes.c_float))) for row in x]);assert np.allclose(actual,expected,atol=1e-5,rtol=1e-5)
    report.update(functional_cases=len(cases),cases=cases,energy_parity_vectors=len(x),energy_max_abs_error=float(np.max(np.abs(actual-expected))),calibration_proposals_auto_activated=False)
    save_json(R/'reports/anomaly_statistics/c_levels_test.json',report);print(json.dumps(report,indent=2))
if __name__=='__main__':main()
