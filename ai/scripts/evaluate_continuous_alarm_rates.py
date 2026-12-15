"""Episode rates on continuous validation. Reference exceedance != clinical danger.
The quiet denominator is observed eligible sensor-hours, not calendar days.
"""
import json,math
from pathlib import Path
import numpy as np,pandas as pd
from scipy.stats import chi2
from model_utils import R,save_json
O=R/'reports/anomaly_statistics';D=R/'data/anomaly_continuous';METHODS=['AE_V1','Positive_energy','MLP_supervised_reference']
def runs(mask):
    z=np.diff(np.r_[False,mask,False].astype('int8'));return list(zip(np.flatnonzero(z==1),np.flatnonzero(z==-1)))
def sustained(mask,n=5):
    out=np.zeros(len(mask),bool)
    for a,b in runs(mask):
        if b-a>=n:out[a:b]=True
    return out
def alarm_states(score,t):
    out=np.zeros(len(score),bool);starts=[];on=0;clear=0;active=False
    for i,v in enumerate(score):
        if not active:
            on=on+1 if v>t else 0
            if on>=3:active=True;starts.append(i);clear=0
        else:
            clear=clear+1 if v<.8*t else 0
            if clear>=2:active=False;on=0;clear=0
        out[i]=active
    return out,np.array(starts,dtype=int)
def make_blocks(df):
    result=[]
    for _,g in df.groupby(['site','sensor','segment','phase'],sort=False):
        # Defend against any gap in the exported replay.
        for _,h in g.groupby(g.ts.diff().dt.total_seconds().ne(60).cumsum(),sort=False):
            x=h.reset_index(drop=True);pm=sustained(x.pm25.to_numpy()>=75);co=sustained(x.co2.to_numpy()>=1500);hot=sustained(x.temp.to_numpy()>=35);ref=pm|co|hot
            events=[(a,b) for a,b in runs(ref) if a>0 and len(x)-a>=5]
            quiet=x.quiet_annotation.to_numpy(dtype=bool)&(x.pm25.to_numpy()<75)&(x.co2.to_numpy()<1500)&(x.temp.to_numpy()<35)
            # Avoid charging a plausible early warning near a reference event
            # as a quiet nuisance. This is labeling only, never model input.
            for a,b in events:quiet[max(0,a-15):min(len(x),b+5)]=False
            result.append({'site':str(x.site.iloc[0]),'phase':int(x.phase.iloc[0]),'location':str(x.location.iloc[0]),'frame':x,'reference':ref,'events':events,'quiet':quiet,'left_censored':int(bool(ref[0]))})
    return result
def evaluate(blocks,name,thr,detail=False):
    by={};alerts=[]
    for b in blocks:
        s=b['frame']['score_'+name].to_numpy();pred,starts=alarm_states(s,thr);ref=b['reference'];q=b['quiet'];ev=b['events']
        vals=np.zeros(12,dtype=float)
        vals[:4]=[(pred&ref).sum(),(pred&~ref).sum(),(~pred&ref).sum(),(~pred&~ref).sum()]
        vals[4]=q.sum();vals[5]=q[starts].sum() if len(starts) else 0;vals[6]=(pred&q).sum();vals[7]=len(ev);vals[10]=b['left_censored'];vals[11]=len(pred)
        used=set();leads=[]
        for a,z in ev:
            candidates=[int(p) for p in starts if a-15<=p<=a+5 and int(p) not in used]
            if candidates:
                p=candidates[0];used.add(p);vals[8]+=1;leads.append(a-p)
            if pred[a:min(len(pred),a+6)].any() or ((starts>=a-15)&(starts<=a)).any():vals[9]+=1
        by.setdefault(b['site'],np.zeros(12));by[b['site']]+=vals
        if detail:
            for p in starts:alerts.append({'method':name,'site':b['site'],'sensor':str(b['frame'].sensor.iloc[0]),'location':b['location'],'phase':b['phase'],'alarm_start_local':str(b['frame'].ts.iloc[p]),'eligible_quiet_at_start':bool(q[p])})
    sums=sum(by.values(),np.zeros(12));out=summary(sums);out['sites_with_quiet']=sum(v[4]>0 for v in by.values());out['sites_with_reference_events']=sum(v[7]>0 for v in by.values())
    out['per_site']={s:v.tolist() for s,v in by.items()}
    if detail:out['alerts']=alerts
    return out
def summary(v):
    tp,fp,fn,tn,q,qa,qd,ne,nh,ncover,nleft,nframes=map(float,v)
    div=lambda a,b:a/b if b>0 else None
    days=q/1440;upper=float(chi2.ppf(.95,2*(qa+1))/2/days) if days>0 else None
    return {'point_reference_precision':div(tp,tp+fp),'point_reference_recall':div(tp,tp+fn),'point_reference_f2':div(5*tp,5*tp+fp+4*fn),'quiet_sensor_hours':q/60,'quiet_alarm_starts':int(qa),'quiet_proxy_alarm_rate_per24_sensor_hours':div(qa,days),'quiet_alarm_duty_fraction':div(qd,q),'poisson_upper95_rate_conditional_assumption':upper,'reference_events':int(ne),'timely_new_alarm_hits':int(nh),'timely_new_alarm_recall':div(nh,ne),'covered_reference_events':int(ncover),'covered_event_recall':div(ncover,ne),'left_censored_reference_runs':int(nleft),'frames':int(nframes)}
def choose(blocks,name,budget):
    allscore=np.concatenate([b['frame']['score_'+name].to_numpy() for b in blocks]);qscore=np.concatenate([b['frame']['score_'+name].to_numpy()[b['quiet']] for b in blocks]);ref=qscore if len(qscore) else allscore
    qs=[.5,.7,.8,.9,.95,.97,.98,.99,.9925,.995,.9975,.999,1.0];ts=np.unique(np.r_[np.quantile(ref,qs),np.max(allscore)+max(1e-6,abs(float(np.max(allscore)))*1e-6)])
    trials=[]
    for t in ts:
        m=evaluate(blocks,name,float(t));trials.append({'threshold':float(t),**{k:v for k,v in m.items() if k!='per_site'}})
    feasible=[r for r in trials if r['quiet_proxy_alarm_rate_per24_sensor_hours'] is not None and r['quiet_proxy_alarm_rate_per24_sensor_hours']<=budget and r['quiet_alarm_duty_fraction']<=.05]
    if not feasible:return None,trials
    best=sorted(feasible,key=lambda r:(-(r['timely_new_alarm_recall'] or 0),-(r['point_reference_f2'] or 0),r['threshold']))[0]
    return best,trials
def main():
    O.mkdir(exist_ok=True);protocol=json.loads((D/'protocol.json').read_text());protocol.update({'version':'continuous-episodes-1','rates':[1,3,5],'alarm_on':3,'alarm_clear':2,'clear_ratio':.8,'reference_exceedance_sustain':5,'reference_values_are_engineering_fixtures_not_hazard_thresholds':True,'event_matching_window_minutes':[-15,5],'event_metric':'one new alarm onset matched at most once; coverage also reported separately','calibration_quiet_duty_limit':.05,'threshold_sweep_quantiles':[.5,.7,.8,.9,.95,.97,.98,.99,.9925,.995,.9975,.999,1.0],'selection':'calibration only; maximize timely reference-event recall, then point reference F2; no forward tuning','location_min_quiet_sensor_hours':24,'location_min_sites':3,'bootstrap_replicates':2000,'scope_warning':'Eligible quiet is activity-annotated, below engineering references and outside event lead windows. Rates are proxy nuisances, not confirmed clinical false alarms/day.'})
    save_json(O/'continuous_protocol.json',protocol)
    df=pd.read_csv(D/'continuous_frame_scores.csv.gz',dtype={'quiet_annotation':'boolean','weak_activity_positive':'boolean',**{'score_'+n:'float32' for n in METHODS},**{v:'float32' for v in ['pm1','pm25','pm10','co2','temp','rh']}});df.ts=pd.to_datetime(df.ts)
    blocks=make_blocks(df);cal=[b for b in blocks if b['phase']==0];ev=[b for b in blocks if b['phase']==1]
    print('EPISODE_BLOCKS',len(cal),len(ev),flush=True)
    rows=[];trials=[];thresholds={};sites=sorted(df.site.unique());rng=np.random.default_rng(42197);weights=rng.multinomial(len(sites),np.full(len(sites),1/len(sites)),size=2000)
    for name in METHODS:
        thresholds[name]={}
        for budget in [1,3,5]:
            best,sweep=choose(cal,name,budget)
            for r in sweep:trials.append({'method':name,'budget_per24_sensor_hours':budget,**r})
            if best is None:
                rows.append({'method':name,'budget_per24_sensor_hours':budget,'status':'insufficient quiet exposure to calibrate'});continue
            t=best['threshold'];thresholds[name][str(budget)]=t;forward=evaluate(ev,name,t,detail=True)
            per=np.array([forward['per_site'].get(s,[0]*12) for s in sites]);boot=weights@per
            er=np.divide(boot[:,8],boot[:,7],out=np.full(2000,np.nan),where=boot[:,7]>0);finite=er[np.isfinite(er)]
            row={'method':name,'supervised':name==METHODS[2],'budget_per24_sensor_hours':budget,'threshold':t,'cal_quiet_hours':best['quiet_sensor_hours'],'cal_proxy_rate':best['quiet_proxy_alarm_rate_per24_sensor_hours'],'cal_duty':best['quiet_alarm_duty_fraction'],**{k:v for k,v in forward.items() if k not in ['per_site','alerts']},'event_recall_ci_low':float(np.quantile(finite,.025)) if len(finite) else None,'event_recall_ci_high':float(np.quantile(finite,.975)) if len(finite) else None,'status':'research_only; not a verified false-alarm or health acceptance'}
            rows.append(row)
            pd.DataFrame(forward['alerts']).to_csv(O/f'continuous_alerts_{name}_{budget}.csv',index=False)
            print('DAILY_PROXY',name,budget,'cal_hours',round(best['quiet_sensor_hours'],2),'eval_rate',forward['quiet_proxy_alarm_rate_per24_sensor_hours'],'ref_event_recall',forward['timely_new_alarm_recall'],flush=True)
    pd.DataFrame(rows).to_csv(O/'continuous_daily_proxy_results.csv',index=False);pd.DataFrame(trials).to_csv(O/'continuous_threshold_sweep.csv',index=False)
    save_json(O/'continuous_thresholds.json',thresholds)
    placements=[];profiles={}
    for loc in sorted(df.location.unique()):
        cb=[b for b in cal if b['location']==loc];eb=[b for b in ev if b['location']==loc]
        hours=sum(int(b['quiet'].sum()) for b in cb)/60;ns=len({b['site'] for b in cb if b['quiet'].any()});eligible=hours>=24 and ns>=3
        profiles[loc]={'cal_quiet_sensor_hours':hours,'cal_quiet_sites':ns,'location_specific_supported':eligible,'deployment_approved':False,'thresholds':{}}
        for budget in [1,3,5]:
            if eligible:best,_=choose(cb,'AE_V1',budget);t=best['threshold'] if best else thresholds.get('AE_V1',{}).get(str(budget))
            else:t=thresholds.get('AE_V1',{}).get(str(budget))
            profiles[loc]['thresholds'][str(budget)]=t
            if t is not None:
                m=evaluate(eb,'AE_V1',t);placements.append({'location':loc,'budget':budget,'cal_quiet_sensor_hours':hours,'cal_quiet_sites':ns,'fallback_global':not eligible,'threshold':t,**{k:v for k,v in m.items() if k!='per_site'}})
    pd.DataFrame(placements).to_csv(O/'continuous_location_trials.csv',index=False);save_json(O/'location_profiles_research.json',profiles)
    save_json(O/'continuous_summary.json',{'frames':len(df),'sites':len(sites),'calibration_blocks':len(cal),'evaluation_blocks':len(ev),'cal_quiet_sensor_hours':sum(b['quiet'].sum() for b in cal)/60,'eval_quiet_sensor_hours':sum(b['quiet'].sum() for b in ev)/60,'cal_quiet_sites':sorted({b['site'] for b in cal if b['quiet'].any()}),'eval_quiet_sites':sorted({b['site'] for b in ev if b['quiet'].any()}),'reference_profile':protocol['reference_profile'],'medical_hazard_labels_available':False,'weights_changed':False,'all_location_profiles_approved':False})
    print('CONTINUOUS_EVALUATION_DONE',flush=True)
if __name__=='__main__':main()
