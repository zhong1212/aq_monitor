"""Add requested retrospective calibration comparison and reference-coverage flags.
Separate-CI overlap is never treated as equivalence. One quiet site cannot
identify between-site variation in nuisance rates.
"""
import json,numpy as np,pandas as pd
from model_utils import R,save_json
from evaluate_anomaly_statistics import conf,metrics,ci,METHODS
def main():
    O=R/'reports/anomaly_statistics';d=pd.read_csv(O/'frame_scores.csv.gz');thr=json.loads((O/'thresholds.json').read_text());sites=sorted(d.site.unique());codes=pd.Categorical(d.site,categories=sites).codes
    rng=np.random.default_rng(40217);draw=rng.multinomial(len(sites),np.full(len(sites),1/len(sites)),size=5000);out={}
    for phase in ['calibration','forward_validation']:
        mask=d.phase.eq(phase).to_numpy();y=d.weak_activity_positive.to_numpy(dtype=bool);q=d.quiet_annotation.to_numpy(dtype=bool);bm={};point={}
        for m in METHODS:
            score=d['score_'+m].to_numpy(dtype='float32');c=conf(y[mask],q[mask],score[mask]>thr[m]['0.02'],codes[mask],len(sites));bm[m]=metrics(draw@c);point[m]={k:float(v) for k,v in metrics(c.sum(axis=0)).items()}
        qs=d.loc[mask&q].site.nunique();ps=d.loc[mask&y].site.nunique()
        out[phase]={'point':point,'sites_with_positive_labels':int(ps),'sites_with_quiet_labels':int(qs),'paired_AE_minus_energy':{k:ci(bm['AE_V1'][k]-bm['Positive_energy'][k]) for k in ['f1','f2','recall','precision']},'interval_scope':'conditional on fixed thresholds and observed weak labels; calibration is not independent of threshold/model selection','population_false_alarm_generalization_supported':qs>=3,'equivalence_established':False,'actual_forward_quiet_budgets_differ':phase=='forward_validation'}
    save_json(O/'bootstrap_interpretation.json',out)
    table=pd.read_csv(O/'bootstrap_operating_points.csv')
    if out['forward_validation']['sites_with_quiet_labels']<2:
        table['quiet_flag_rate_ci_low']=np.nan;table['quiet_flag_rate_ci_high']=np.nan;table['quiet_rate_ci_status']='not identifiable across sites: only one quiet-reference site'
    table.to_csv(O/'bootstrap_operating_points.csv',index=False)
    print(json.dumps(out,indent=2))
if __name__=='__main__':main()
